"""Account-scoped prediction metadata and history endpoints."""

from datetime import datetime, timezone
from typing import Annotated

from bson import ObjectId
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from pymongo import ASCENDING, DESCENDING, ReadPreference, ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.write_concern import WriteConcern

from database import get_database
from farmer_auth import DATABASE_ERRORS, NO_STORE, auth_error, require_farmer, require_same_origin

router = APIRouter(prefix="/auth/predictions")
Farmer = Annotated[dict, Depends(require_farmer)]
NEWEST_FIRST = [("created_at", DESCENDING), ("_id", DESCENDING)]
DISEASE_CLASSES = {"bacterial_blight", "curl_virus", "fussarium_wilt"}


class PredictionStats(BaseModel):
    total_scans: int
    healthy_scans: int
    disease_alerts: int


class PredictionRecord(BaseModel):
    id: str
    disease_class: str
    display_name: str
    prediction_score: float
    created_at: datetime


def public_record(document: dict) -> PredictionRecord:
    return PredictionRecord(
        id=str(document["_id"]),
        disease_class=document["disease_class"],
        display_name=document["display_name"],
        prediction_score=document["prediction_score"],
        created_at=document["created_at"].replace(tzinfo=timezone.utc),
    )


def prediction_collection():
    return get_database().get_collection(
        "predictions",
        read_preference=ReadPreference.PRIMARY,
        write_concern=WriteConcern(w="majority"),
    )


def history_unavailable():
    return auth_error(503, "prediction_history_unavailable")


def persist_prediction(collection, key: dict, result: dict) -> dict:
    document = {
        **key,
        "disease_class": result["disease_class"],
        "display_name": result["display_name"],
        "prediction_score": result["prediction_score"],
        "created_at": datetime.now(timezone.utc),
    }
    try:
        return collection.find_one_and_update(
            key, {"$setOnInsert": document}, upsert=True, return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        # A simultaneous retry may have inserted this request first.
        existing = collection.find_one(key)
        if existing is None:
            raise
        return existing


@router.get("", response_model=list[PredictionRecord])
def list_predictions(farmer: Farmer, response: Response) -> list[PredictionRecord]:
    try:
        records = [
            public_record(document)
            for document in prediction_collection().find({"farmer_id": farmer["_id"]}).sort(NEWEST_FIRST)
        ]
    except DATABASE_ERRORS:
        raise history_unavailable() from None
    response.headers.update(NO_STORE)
    return records


@router.get("/stats", response_model=PredictionStats)
def prediction_stats(farmer: Farmer, response: Response) -> PredictionStats:
    try:
        counts = {
            group["_id"]: group["count"]
            for group in prediction_collection().aggregate([
                {"$match": {"farmer_id": farmer["_id"]}},
                {"$group": {"_id": "$disease_class", "count": {"$sum": 1}}},
            ])
        }
    except DATABASE_ERRORS:
        raise history_unavailable() from None

    response.headers.update(NO_STORE)
    return PredictionStats(
        total_scans=sum(counts.values()),
        healthy_scans=counts.get("healthy", 0),
        disease_alerts=sum(counts.get(disease_class, 0) for disease_class in DISEASE_CLASSES),
    )


@router.delete("/{prediction_id}", status_code=204, dependencies=[Depends(require_same_origin)])
def delete_prediction(prediction_id: str, farmer: Farmer) -> Response:
    if not ObjectId.is_valid(prediction_id):
        raise auth_error(400, "invalid_prediction_id")
    try:
        result = prediction_collection().delete_one({
            "_id": ObjectId(prediction_id), "farmer_id": farmer["_id"],
        })
    except DATABASE_ERRORS:
        raise history_unavailable() from None
    if not result.deleted_count:
        raise auth_error(404, "prediction_not_found")
    return Response(status_code=204, headers=NO_STORE)


@router.delete("", status_code=204, dependencies=[Depends(require_same_origin)])
def clear_predictions(farmer: Farmer) -> Response:
    try:
        prediction_collection().delete_many({"farmer_id": farmer["_id"]})
    except DATABASE_ERRORS:
        raise history_unavailable() from None
    return Response(status_code=204, headers=NO_STORE)


def prepare_prediction_collection():
    collection = prediction_collection()
    collection.create_index([("farmer_id", ASCENDING), ("request_id", ASCENDING)], unique=True)
    collection.create_index([("farmer_id", ASCENDING), *NEWEST_FIRST])
    return collection
