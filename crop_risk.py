'''Private crop risk API and trusted snapshots.'''

import json
import math
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pymongo import ReadPreference
from pymongo.errors import DuplicateKeyError
from pymongo.write_concern import WriteConcern

from crop_risk_rules import PREDICTION_AGE, RULE_VERSION, WEATHER_AGE, WEATHER_FIELDS, assess, fresh, utc
from database import get_database
from farmer_auth import DATABASE_ERRORS, NO_STORE, auth_error, require_farmer, require_same_origin
from prediction_history import NEWEST_FIRST, prediction_collection
from weather_location import WeatherLocation

HISTORY_LIMIT = 30
Farmer = Annotated[dict, Depends(require_farmer)]
Answer = Literal['yes', 'no', 'unsure']


class Observations(BaseModel):
    model_config = ConfigDict(extra='forbid')

    yellowing: Answer = 'unsure'
    curling: Answer = 'unsure'
    wilting: Answer = 'unsure'
    spots: Answer = 'unsure'
    pests: Answer = 'unsure'
    extent: Literal['none', 'few', 'some', 'many', 'unknown'] = 'unknown'
    soil: Literal['normal', 'waterlogged', 'dry', 'unknown'] = 'unknown'
    notes: str = Field(default='', max_length=500)

    @field_validator('notes')
    @classmethod
    def sanitize_notes(cls, value: str) -> str:
        if any(unicodedata.category(char) == 'Cc' and char not in '\t\r\n' for char in value):
            raise ValueError('Invalid control character')
        return ' '.join(unicodedata.normalize('NFC', value).split())


class RiskRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request):
            try:
                return await handler(request)
            except RequestValidationError:
                return JSONResponse(status_code=422, content={'detail': 'invalid_assessment'}, headers=NO_STORE)

        return handle


router = APIRouter(prefix='/auth/crop-risk', route_class=RiskRoute)


def unavailable():
    return auth_error(503, 'crop_risk_unavailable')


def assessment_collection():
    return get_database().get_collection(
        'crop_risk_assessments', read_preference=ReadPreference.PRIMARY,
        write_concern=WriteConcern(w='majority'),
    )


def utc_now():
    return datetime.now(timezone.utc)


def fetch_weather(location):
    params = urlencode({
        'latitude': location.latitude, 'longitude': location.longitude,
        'current': ','.join(WEATHER_FIELDS), 'timezone': 'auto', 'timeformat': 'unixtime',
        'temperature_unit': 'celsius', 'wind_speed_unit': 'kmh', 'precipitation_unit': 'mm',
    })
    with urlopen('https://api.open-meteo.com/v1/forecast?' + params, timeout=5) as response:
        return json.loads(response.read(65537))


def weather_snapshot(saved_location, now):
    if saved_location is None:
        return {'status': 'noCity', 'source': 'Open-Meteo'}

    snapshot = {'status': 'unavailable', 'source': 'Open-Meteo', 'checked_at': now}
    try:
        location = WeatherLocation.model_validate(saved_location)
        snapshot['location'] = location.model_dump()
        data = fetch_weather(location)
        if not isinstance(data, dict) or data.get('error'):
            return snapshot
        current = data['current']
        timestamp = current['time']
        if type(timestamp) is not int:
            return snapshot
        model_time = datetime.fromtimestamp(timestamp, timezone.utc)
        values = {}
        for field in WEATHER_FIELDS:
            value = current.get(field)
            values[field] = value if type(value) in (int, float) and math.isfinite(value) else None
        humidity = values['relative_humidity_2m']
        if humidity is not None and not 0 <= humidity <= 100:
            values['relative_humidity_2m'] = None
        for field in ('precipitation', 'wind_speed_10m'):
            if values[field] is not None and values[field] < 0:
                values[field] = None
        return {
            **snapshot, 'status': 'ready' if fresh(model_time, now, WEATHER_AGE, timedelta(minutes=15)) else 'stale',
            'values': values, 'model_time': model_time,
            'interval_seconds': current['interval'] if type(current.get('interval')) is int and 0 < current['interval'] <= 3600 else None,
        }
    except (OSError, ValueError, TypeError, KeyError, OverflowError, ValidationError):
        return snapshot


def collect_inputs(farmer_id, now):
    account = get_database()['farmers'].find_one({'_id': farmer_id}, {'weather_location': 1})
    if account is None:
        raise auth_error(401, 'sign_in_required')
    predictions = prediction_collection()
    owner = {'farmer_id': farmer_id}
    latest = predictions.find_one(owner, sort=NEWEST_FIRST)
    recent_count = predictions.count_documents({**owner, 'created_at': {'$gte': now - PREDICTION_AGE, '$lte': now}})
    prediction = {'status': 'none', 'recent_count': recent_count, 'source': 'prediction_history'}
    if latest is not None:
        prediction.update(
            status='recent' if fresh(latest['created_at'], now, PREDICTION_AGE) else 'old',
            id=str(latest['_id']), created_at=utc(latest['created_at']),
            **{'class': latest['disease_class'], 'score': latest['prediction_score']},
        )
    return {'weather': weather_snapshot(account.get('weather_location'), now), 'prediction': prediction}


def records_for(collection, farmer_id):
    document = collection.find_one({'_id': farmer_id}, {'records': 1})
    return document.get('records', []) if document else []


def public_record(record):
    expires = record['result']['valid_until']
    exported = {
        **record, 'created_at': utc(record['created_at']),
        'result': {**record['result'], 'valid_until': utc(expires) if expires else None},
        'applicable': bool(expires and utc(expires) > utc_now() and record['rule_version'] == RULE_VERSION),
    }
    exported['inputs'] = {
        source: {key: utc(value) if isinstance(value, datetime) else value for key, value in snapshot.items()}
        for source, snapshot in record['inputs'].items()
    }
    return exported


@router.get('/inputs')
def assessment_inputs(farmer: Farmer, response: Response):
    response.headers.update(NO_STORE)
    try:
        return collect_inputs(farmer['_id'], utc_now())
    except DATABASE_ERRORS:
        raise unavailable() from None


@router.post('', dependencies=[Depends(require_same_origin)])
def create_assessment(
    observations: Observations, farmer: Farmer, response: Response,
    idempotency_key: Annotated[UUID, Header()],
):
    farmer_id = farmer['_id']
    assessment_id = str(idempotency_key)
    sanitized = observations.model_dump()
    response.headers.update(NO_STORE)
    try:
        collection = assessment_collection()
        existing = next((row for row in records_for(collection, farmer_id) if row['id'] == assessment_id), None)
        if existing is None:
            now = utc_now()
            inputs = collect_inputs(farmer_id, now)
            record = dict(id=assessment_id, created_at=now, rule_version=RULE_VERSION,
                          observations=sanitized, inputs=inputs,
                          result=assess(sanitized, inputs['weather'], inputs['prediction'], now))
            try:
                # Embedded records make the retention limit and retry check atomic.
                write = collection.update_one(
                    {'_id': farmer_id, 'records.id': {'$ne': assessment_id}},
                    {'$setOnInsert': {'farmer_id': farmer_id},
                     '$push': {'records': {'$each': [record], '$position': 0, '$slice': HISTORY_LIMIT}}},
                    upsert=True,
                )
                if not write.acknowledged or not (write.matched_count or write.upserted_id is not None):
                    raise unavailable()
                return public_record(record)
            except DuplicateKeyError:
                existing = next((row for row in records_for(collection, farmer_id) if row['id'] == assessment_id), None)
                if existing is None:
                    raise
        if existing['observations'] != sanitized:
            raise auth_error(409, 'assessment_retry_conflict')
        return public_record(existing)
    except DATABASE_ERRORS:
        raise unavailable() from None


@router.get('')
def list_assessments(farmer: Farmer, response: Response):
    response.headers.update(NO_STORE)
    try:
        return [public_record(row) for row in records_for(assessment_collection(), farmer['_id'])]
    except DATABASE_ERRORS:
        raise unavailable() from None


@router.get('/{assessment_id}')
def get_assessment(assessment_id: UUID, farmer: Farmer, response: Response):
    response.headers.update(NO_STORE)
    try:
        record = next((row for row in records_for(assessment_collection(), farmer['_id'])
                       if row['id'] == str(assessment_id)), None)
    except DATABASE_ERRORS:
        raise unavailable() from None
    if record is None:
        raise auth_error(404, 'assessment_not_found')
    return public_record(record)
