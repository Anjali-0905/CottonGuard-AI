"""A farmer's saved city for the dashboard weather panel."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from pymongo.write_concern import WriteConcern

from database import get_database
from farmer_auth import DATABASE_ERRORS, NO_STORE, auth_error, require_farmer, require_same_origin

router = APIRouter(prefix="/auth/weather-location")
Farmer = Annotated[dict, Depends(require_farmer)]
PlaceName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class WeatherLocation(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: int = Field(gt=0, le=2**53 - 1)
    name: PlaceName
    region: PlaceName | None = None
    country: PlaceName | None = None
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


@router.get("", response_model=WeatherLocation | None)
def weather_location(farmer: Farmer, response: Response) -> WeatherLocation | None:
    try:
        record = get_database()["farmers"].find_one({"_id": farmer["_id"]}, {"weather_location": 1})
    except DATABASE_ERRORS:
        raise auth_error(503, "weather_location_unavailable") from None
    if record is None:
        raise auth_error(401, "sign_in_required")
    response.headers.update(NO_STORE)
    location = record.get("weather_location")
    try:
        return WeatherLocation.model_validate(location) if location is not None else None
    except ValidationError:
        raise auth_error(503, "weather_location_unavailable") from None


@router.put("", response_model=WeatherLocation, dependencies=[Depends(require_same_origin)])
def save_weather_location(location: WeatherLocation, farmer: Farmer, response: Response) -> WeatherLocation:
    try:
        farmers = get_database().get_collection("farmers", write_concern=WriteConcern(w="majority"))
        result = farmers.update_one(
            {"_id": farmer["_id"]}, {"$set": {"weather_location": location.model_dump()}},
        )
    except DATABASE_ERRORS:
        raise auth_error(503, "weather_location_unavailable") from None
    if not result.matched_count:
        raise auth_error(401, "sign_in_required")
    response.headers.update(NO_STORE)
    return location
