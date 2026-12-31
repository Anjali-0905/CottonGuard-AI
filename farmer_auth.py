"""Farmer sign-in and revocable, server-side sessions."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re
from secrets import token_hex

from argon2.exceptions import InvalidHashError, VerificationError
from bson import ObjectId
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr
from pymongo import ReadPreference
from pymongo.errors import PyMongoError
from pymongo.write_concern import WriteConcern

from database import DatabaseUnavailable, get_database
from registration import password_hasher


COOKIE_NAME = "cottonguard_session"
COOKIE_PATH = "/auth"
SESSION_SECONDS = 8 * 60 * 60
NO_STORE = {"Cache-Control": "no-store"}
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
LOCAL_VITE_ORIGINS = {
    "http://localhost:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
}
DATABASE_ERRORS = (DatabaseUnavailable, PyMongoError)
# Spend comparable verification time when there is no matching farmer.
DUMMY_HASH = password_hasher.hash(token_hex(32))


class LoginPayload(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)


class FarmerIdentity(BaseModel):
    id: str
    full_name: str
    email: str


class PrivateAuthRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request):
            try:
                return await handler(request)
            except RequestValidationError:
                return JSONResponse(status_code=401, content={"detail": "invalid_credentials"}, headers=NO_STORE)

        return handle


router = APIRouter(prefix="/auth", route_class=PrivateAuthRoute)


def auth_error(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail, headers=NO_STORE)


def require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    expected_origin = f"{request.url.scheme}://{request.url.netloc}"
    if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
        raise auth_error(403, "auth_origin_denied")
    if origin is None or origin == expected_origin:
        return

    # A local proxy can replace Host with its upstream address while preserving Origin.
    if (
        origin in LOCAL_VITE_ORIGINS
        and request.url.scheme == "http"
        and request.url.hostname in LOOPBACK_HOSTS
        and request.client is not None
        and request.client.host in LOOPBACK_HOSTS
    ):
        return
    raise auth_error(403, "auth_origin_denied")


def secure_cookie(request: Request) -> bool:
    return request.url.scheme == "https" or request.url.hostname not in LOOPBACK_HOSTS


def token_digest(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


def request_session_id(request: Request) -> str | None:
    token = request.cookies.get(COOKIE_NAME, "")
    return token_digest(token) if re.fullmatch(r"[0-9a-f]{64}", token) else None


def sessions(database):
    return database.get_collection(
        "farmer_sessions",
        read_preference=ReadPreference.PRIMARY,
        write_concern=WriteConcern(w="majority"),
    )


@router.post("/login", status_code=204)
def login(credentials: LoginPayload, request: Request) -> Response:
    require_same_origin(request)
    try:
        database = get_database()
        farmer = database["farmers"].find_one(
            {"email": credentials.email.lower()}, {"password_hash": 1},
        )
        stored_hash = farmer.get("password_hash") if farmer is not None else None
        try:
            verified = password_hasher.verify(stored_hash or DUMMY_HASH, credentials.password.get_secret_value())
        except (VerificationError, InvalidHashError, UnicodeError):
            verified = False
        if not (verified and farmer is not None and stored_hash):
            raise auth_error(401, "invalid_credentials")

        collection = sessions(database)
        collection.create_index("expires_at", expireAfterSeconds=0)
        previous_id = request_session_id(request)
        if previous_id:
            collection.delete_one({"_id": previous_id})

        token = token_hex(32)
        collection.insert_one({
            "_id": token_digest(token),
            "farmer_id": farmer["_id"],
            "expires_at": datetime.now(timezone.utc) + timedelta(seconds=SESSION_SECONDS),
        })
    except DATABASE_ERRORS:
        raise auth_error(503, "auth_unavailable") from None

    response = Response(status_code=204, headers=NO_STORE)
    response.set_cookie(COOKIE_NAME, token, max_age=SESSION_SECONDS, path=COOKIE_PATH,
                        secure=secure_cookie(request), httponly=True, samesite="lax")
    return response


def require_farmer(request: Request) -> dict:
    session_id = request_session_id(request)
    if session_id is None:
        raise auth_error(401, "sign_in_required")
    try:
        database = get_database()
        session = sessions(database).find_one({
            "_id": session_id,
            "expires_at": {"$gt": datetime.now(timezone.utc)},
        })
        farmer_id = session.get("farmer_id") if session else None
        farmer = database["farmers"].find_one(
            {"_id": farmer_id}, {"full_name": 1, "email": 1},
        ) if isinstance(farmer_id, ObjectId) else None
    except DATABASE_ERRORS:
        raise auth_error(503, "auth_unavailable") from None
    if not farmer:
        raise auth_error(401, "sign_in_required")
    return farmer


@router.get("/me", response_model=FarmerIdentity)
def me(request: Request, response: Response) -> FarmerIdentity:
    farmer = require_farmer(request)
    response.headers.update(NO_STORE)
    return FarmerIdentity(id=str(farmer["_id"]), full_name=farmer["full_name"], email=farmer["email"])


@router.post("/logout", status_code=204)
def logout(request: Request) -> Response:
    require_same_origin(request)
    session_id = request_session_id(request)
    if session_id:
        try:
            sessions(get_database()).delete_one({"_id": session_id})
        except DATABASE_ERRORS:
            raise auth_error(503, "auth_unavailable") from None
    response = Response(status_code=204, headers=NO_STORE)
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, secure=secure_cookie(request),
                           httponly=True, samesite="lax")
    return response
