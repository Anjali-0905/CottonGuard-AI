"""Farmer registration with private validation and race-safe email uniqueness."""

from datetime import datetime, timezone
import re
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import HashingError
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints, ValidationInfo, field_validator
from pymongo.errors import DuplicateKeyError, PyMongoError
from pymongo.write_concern import WriteConcern

from database import DatabaseUnavailable, get_database


class Registration(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    email: EmailStr
    phone: Annotated[str, StringConstraints(max_length=64)]
    password: SecretStr = Field(min_length=8, max_length=128)
    password_confirmation: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        phone = re.sub(r"[\s()-]", "", value)
        if not re.fullmatch(r"\+?[1-9][0-9]{6,14}", phone):
            raise ValueError("Invalid phone number")
        return phone

    @field_validator("password")
    @classmethod
    def require_nonblank_password(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("Blank password")
        return value

    @field_validator("password_confirmation")
    @classmethod
    def match_password(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        if "password" in info.data and value != info.data["password"]:
            raise ValueError("Passwords do not match")
        return value


class RegistrationRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def validate_safely(request: Request):
            try:
                return await handler(request)
            except RequestValidationError as error:
                # FastAPI's default validation response can include submitted values.
                fields = sorted({
                    item["loc"][1]
                    for item in error.errors()
                    if len(item["loc"]) == 2
                    and item["loc"][0] == "body"
                    and item["loc"][1] in Registration.model_fields
                })
                return JSONResponse(status_code=422, content={"detail": "invalid_registration", "fields": fields})

        return validate_safely


class RegistrationResult(BaseModel):
    id: str


router = APIRouter(prefix="/auth", route_class=RegistrationRoute)
password_hasher = PasswordHasher()


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=RegistrationResult)
def register_farmer(registration: Registration) -> RegistrationResult:
    try:
        farmers = get_database().get_collection("farmers", write_concern=WriteConcern(w="majority"))
        farmers.create_index("email", unique=True)
    except (DatabaseUnavailable, PyMongoError):
        raise HTTPException(status_code=503, detail="registration_unavailable") from None

    try:
        password_hash = password_hasher.hash(registration.password.get_secret_value())
    except HashingError:
        raise HTTPException(status_code=500, detail="registration_unavailable") from None

    try:
        result = farmers.insert_one({
            "full_name": registration.full_name,
            "email": registration.email,
            "phone": registration.phone,
            "password_hash": password_hash,
            "created_at": datetime.now(timezone.utc),
        })
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="registration_conflict") from None
    except PyMongoError:
        raise HTTPException(status_code=503, detail="registration_unavailable") from None

    return RegistrationResult(id=str(result.inserted_id))
