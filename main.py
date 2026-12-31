"""FastAPI entry point for CottonGuard AI."""

from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from typing import Annotated
from uuid import UUID
import warnings

from fastapi import Depends, FastAPI, File, Header, HTTPException, Response, UploadFile
from PIL import Image, UnidentifiedImageError

from crop_risk import router as crop_risk_router
from database import DatabaseUnavailable, close_database, ping_database
from farmer_auth import DATABASE_ERRORS, NO_STORE, require_same_origin, router as farmer_auth_router
from prediction import ModelUnavailable, PredictionFailed, predictor
from prediction_history import (
    Farmer, PredictionRecord, history_unavailable, persist_prediction, prepare_prediction_collection,
    public_record, router as prediction_history_router,
)
from registration import router as registration_router
from weather_location import router as weather_location_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    predictor.load()
    try:
        yield
    finally:
        close_database()


app = FastAPI(title="CottonGuard AI", lifespan=lifespan)
app.include_router(registration_router)
app.include_router(farmer_auth_router)
app.include_router(prediction_history_router)
app.include_router(weather_location_router)
app.include_router(crop_risk_router)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
# Bound decoded memory usage as well as compressed upload size.
MAX_IMAGE_PIXELS = 20_000_000


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "Welcome to CottonGuard AI"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/db-health")
def db_health() -> dict[str, str]:
    try:
        ping_database()
    except DatabaseUnavailable:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ok", "database": "connected"}


@app.post("/predict")
def predict(file: UploadFile = File(...)) -> dict:
    """Validate the upload before running the locally configured AI model."""
    try:
        # Read at most one byte beyond the limit, never the entire oversized file.
        content = file.file.read(MAX_IMAGE_BYTES + 1)
        if len(content) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Image must be no larger than 5 MB.")

        if Path(file.filename or "").suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            raise HTTPException(status_code=400, detail="Upload a valid JPG, JPEG or PNG image.")

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(BytesIO(content)) as image:
                    if image.format not in {"JPEG", "PNG"}:
                        raise ValueError("Unsupported image format")
                    if image.width * image.height > MAX_IMAGE_PIXELS:
                        raise ValueError("Image dimensions exceed safe decoding limit")
                    image.verify()
                # verify() checks structure; load() also catches broken pixel data.
                with Image.open(BytesIO(content)) as image:
                    image.load()
                    rgb_image = image.convert("RGB")
        except (
            UnidentifiedImageError, OSError, ValueError, SyntaxError,
            Image.DecompressionBombError, Image.DecompressionBombWarning,
        ):
            raise HTTPException(
                status_code=400,
                detail="Invalid image. Use a readable JPG, JPEG or PNG with at most 20 million pixels.",
            ) from None

        try:
            return predictor.predict(rgb_image)
        except ModelUnavailable as error:
            raise HTTPException(status_code=503, detail=str(error)) from None
        except PredictionFailed as error:
            raise HTTPException(status_code=500, detail=str(error)) from None
    finally:
        file.file.close()


@app.post("/auth/predictions", response_model=PredictionRecord, dependencies=[Depends(require_same_origin)])
def predict_and_save(
    farmer: Farmer, response: Response, idempotency_key: Annotated[UUID, Header()], file: UploadFile = File(...),
) -> PredictionRecord:
    key = {"farmer_id": farmer["_id"], "request_id": str(idempotency_key)}
    try:
        collection = prepare_prediction_collection()
        document = collection.find_one(key)
        if document is None:
            document = persist_prediction(collection, key, predict(file))
    except DATABASE_ERRORS:
        raise history_unavailable() from None
    response.headers.update(NO_STORE)
    return public_record(document)
