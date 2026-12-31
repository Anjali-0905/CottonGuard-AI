'''Conservative educational triage. See CROP_RISK.md for the complete rule.'''

from datetime import datetime, timedelta, timezone

RULE_VERSION = '1.0'
WEATHER_AGE = timedelta(hours=3)
PREDICTION_AGE = timedelta(days=7)
ASSESSMENT_AGE = timedelta(hours=24)
DEMO_SCORE = 0.70
SIGNS = ('yellowing', 'curling', 'wilting', 'spots', 'pests')
WEATHER_FIELDS = ('temperature_2m', 'relative_humidity_2m', 'precipitation', 'wind_speed_10m')
DISEASES = {'bacterial_blight', 'curl_virus', 'fussarium_wilt'}


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def fresh(timestamp, now, max_age, future_allowance=timedelta(0)):
    return bool(timestamp and now - max_age <= utc(timestamp) <= now + future_allowance)


def assess(observations, weather, prediction, now):
    answers = [observations[sign] for sign in SIGNS]
    yes = 'yes' in answers
    all_no = all(value == 'no' for value in answers)
    extent = observations['extent']
    soil = observations['soil']
    conflict = (extent == 'none' and yes) or (extent in {'few', 'some', 'many'} and all_no)

    usable_weather = weather['status'] == 'ready'
    precipitation = weather.get('values', {}).get('precipitation')
    wet = usable_weather and precipitation is not None and precipitation > 0
    recent = prediction['status'] == 'recent'
    strong = recent and prediction['score'] >= DEMO_SCORE
    disease = strong and prediction['class'] in DISEASES
    healthy = strong and prediction['class'] == 'healthy'
    complete_weather = usable_weather and all(weather['values'][field] is not None for field in WEATHER_FIELDS)
    drainage = soil in {'dry', 'waterlogged'}

    factors = {
        'field': (['conflict'] if conflict else []) + (['signsReported'] if yes else [])
        + (['manyAffected'] if extent == 'many' and yes else [])
        + ([soil] if drainage else []),
        'weather': ['modeledPrecipitation'] if wet else [],
        'ai': ['aiDisease'] if disease else ['aiHealthy'] if healthy else [],
    }
    missing = []
    if not usable_weather:
        missing.append({'noCity': 'noCity', 'stale': 'weatherStale', 'unavailable': 'weatherUnavailable'}[weather['status']])
    elif not complete_weather:
        missing.append('weatherPartial')
    if not recent:
        missing.append({'none': 'noPredictions', 'old': 'oldPrediction'}[prediction['status']])
    elif not (disease or healthy):
        missing.append('weakPrediction')
    if 'unknown' in (extent, soil) or 'unsure' in answers or (extent == 'unknown' and yes):
        missing.append('fieldIncomplete')

    valid_until = now + ASSESSMENT_AGE
    if conflict:
        indicator = 'insufficient'
    elif extent == 'many' and yes:
        indicator = 'high'
    elif (extent in {'few', 'some'} and yes) or drainage or disease:
        indicator = 'elevated'
        if disease and not ((extent in {'few', 'some'} and yes) or drainage):
            valid_until = min(valid_until, utc(prediction['created_at']) + PREDICTION_AGE)
    elif all_no and extent == 'none' and soil == 'normal' and complete_weather and not wet and healthy:
        indicator = 'low'
        valid_until = min(valid_until, utc(weather['model_time']) + WEATHER_AGE,
                          utc(prediction['created_at']) + PREDICTION_AGE)
        factors['field'].append('noSigns')
    else:
        indicator = 'insufficient'

    next_steps = ['monitor' if indicator == 'low' else 'inspect']
    if wet or drainage:
        next_steps.append('checkDrainage')
    if conflict:
        next_steps.append('reviewAnswers')
    if indicator == 'insufficient':
        next_steps.append('fillGaps')
    next_steps.append('contactExpert')
    return dict(indicator=indicator, factors=factors, missing=missing, next_steps=next_steps,
                valid_until=valid_until if indicator != 'insufficient' else None)
