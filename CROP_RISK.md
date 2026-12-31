# Combined Crop Risk Analysis

This feature is an educational field-checking guide. The rule is deterministic,
versioned, and independent of the disease model. It does not diagnose disease,
estimate incidence or yield loss, or prescribe treatment. The thresholds below
are product conventions, with no scientific validation or field calibration.

## Rule 1.0

Inputs are the farmer's answers at submission, the latest available Open-Meteo
model values for the account's saved city, and the newest prediction in that
account. The API retrieves the latter two inputs at submission. The counts shown
cover the trailing seven days, and have no influence on the result. Repeated
scans may feature the same plant. Notes are stored as plain text and have no
influence on the result. The form assumes that observations describe current
conditions. A saved city is not a verified field location.

1. **Insufficient information** overrides the other categories when any sign is
   marked Yes and the affected portion is None, or when the portion is Few,
   Some, or Many and every listed sign is marked No. Review the answers. Serious
   or worsening symptoms should still be discussed with an extension expert.
2. **High concern** means Many plants and at least one listed sign were reported.
   This prioritizes field inspection based on reported spread alone. Weather and
   AI results cannot produce High concern.
3. **Elevated concern** means Few or Some plants and at least one sign were
   reported, soil was reported Dry or Waterlogged, or the latest saved scan
   flagged a supported disease at a score of at least 0.70 within the past
   seven days. The AI signal is a prompt to inspect a field, even when no
   symptoms were reported. One scan does not establish the extent of disease.
4. **Low concern** requires all five signs marked No, None affected, Normal
   soil, a latest Healthy scan with a score of at least 0.70 within the past
   seven days, and complete current weather with zero modeled precipitation.
   These conditions avoid issuing reassurance when evidence is missing. A
   Healthy leaf prediction still leaves open the possibility of crop problems.
5. Every other combination is **Insufficient information**.

The four weather fields are temperature, relative humidity, precipitation and
wind at 10 m. The rule accepts model times no more than three hours old and no
more than 15 minutes ahead, to tolerate clock and model intervals. Missing
measurements remain missing. Fresh modeled precipitation above zero adds a
moisture and drainage check and prevents Low concern. Weather alone cannot raise
the indicator. Temperature, humidity and wind have no disease-specific rules.
Open-Meteo values are model output for the city, not field sensor readings.
See [Open-Meteo documentation](https://open-meteo.com/en/docs).

The 0.70 score cutoff is the existing demo convention, not a calibrated
probability. Seven days, three hours, and 24 hours are review intervals chosen to
keep older information from becoming ongoing advice, not agronomic thresholds.
An indicator applies for up to 24 hours. Low expires when either required
external input ages out, whichever is earlier. Elevated based solely on AI also
expires when its supporting scan ages out. Insufficient has no active lifetime.
The dashboard uses only the newest saved assessment, and returns to Not assessed
when it is expired, insufficient or from a different rule version. An assessment
is a historical snapshot. Record another assessment when conditions change.

## API and retention

- GET /auth/crop-risk/inputs reads the current account snapshots.
- POST /auth/crop-risk evaluates observations and saves a record. Provide a UUID
  as Idempotency-Key. Retry with the same UUID and answers. A retained retry
  returns the original record; different answers for that key return 409.
- GET /auth/crop-risk lists the account's latest 30 saved assessments.
- GET /auth/crop-risk/{assessment_id} retrieves one record belonging to the
  current account. Inaccessible IDs return 404.

MongoDB stores one bounded array per farmer in crop_risk_assessments, keyed by
the session-derived farmer ID. The atomic write keeps the last 30 records and
discards older entries along with their retry keys. Stored data includes validated
observations, weather and prediction snapshots, reasons, rule version, UTC
timestamps and next steps. It contains no images or credentials. The configured
database user needs read, insert, and update access to crop_risk_assessments.
The API uses a bounded response read and short timeout to Open-Meteo. If weather
is unavailable, this is recorded explicitly. A MongoDB failure returns an error
and does not confirm a save.

For local development, restart FastAPI and Vite after installing this change.
For deployment, proxy /auth/crop-risk and its child routes to FastAPI on the same
HTTPS origin. The implementation uses the public Open-Meteo service, which is
intended for non-commercial use under its [terms](https://open-meteo.com/en/terms).
