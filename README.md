# CottonGuard AI backend

## Start on Windows PowerShell

From the project root:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

Python 3.11 is supported by the pinned TensorFlow 2.21 dependency. Keras and its
compatible support libraries are installed by TensorFlow; do not install legacy
`tf-keras`. Native Windows uses CPU inference. No MongoDB connection is needed
for `/predict`. `/`, `/health`, and `/db-health` remain available independently.

## Model files

The loader resolves these paths relative to `prediction.py`, regardless of the
terminal's current directory:

- `models/cottonguard_clean_model.keras`
- `models/clean_class_names.json`

The JSON must be an ordered list matching the model's output indices. Existing
class keys, including `fussarium_wilt`, are preserved exactly; that class has the
readable display name `Fusarium Wilt`.

The model loads once per server process at startup. A load failure is cached too,
so restart Uvicorn after replacing a missing/damaged model or fixing dependencies.
With multiple workers, each worker has its own model. Archive integrity, input
shape `(None, 224, 224, 3)` and output/label count are checked before inference.
Keras loads with `compile=False` and `safe_mode=True`.

**Current artifact issue:** inspection found an invalid ZIP central directory in
the supplied `.keras` file (`zipfile.BadZipFile`). Its binary header also contains
UTF-8 replacement sequences consistent with a binary file being rewritten as text.
The model and labels have not been modified. Replace the model locally with an
intact binary download/copy of the original trained artifact, without using text
editing or PowerShell text-output commands. No retraining is required.

## Test a prediction

Open http://127.0.0.1:8000/docs, select POST `/predict`, choose **Try it out**, and
upload one JPG/JPEG/PNG using field `file`. Or run in a second PowerShell terminal:

```powershell
curl.exe -i -F "file=@C:\path\to\cotton-leaf.jpg" http://127.0.0.1:8000/predict
```

A successfully loaded model returns HTTP 200 with:

- `disease_class`: exact JSON class key
- `display_name`: readable disease name
- `prediction_score`: selected class softmax score, between 0 and 1

The score is model output, not a calibrated guarantee of diagnosis. No model
outputs are invented, no images are stored, and no database history is written.

Images are validated by Pillow, converted to RGB, resized to 224x224 using bilinear
resampling and passed as a `(1, 224, 224, 3)` float32 batch with raw 0–255 pixels.
The saved model already preprocesses MobileNetV2 inputs; the API does not divide
by 255 or call `preprocess_input`. Inference uses `training=False`.

- HTTP 400: invalid, corrupt, unsupported image, or over 20 million decoded pixels.
- HTTP 413: upload over 5 MiB (5,242,880 bytes).
- HTTP 422: required multipart `file` missing.
- HTTP 503: model or labels could not load, with a safe corrective explanation.
- HTTP 500: inference failed or output was not valid softmax probabilities.

## Farmer registration

Start FastAPI on port 8000 using the command above, then run `npm run dev` in
`frontend` and open `/register`. Vite proxies `POST /auth/register` to the local
backend. In a deployed frontend, route this path to FastAPI on the same HTTPS
origin.

The endpoint accepts JSON with `full_name`, `email`, `phone`, `password`, and
`password_confirmation`. On HTTP 201 it returns only the new account ID.
Farmer records are stored in MongoDB's `farmers` collection using the existing
environment configuration. The database user needs permission to create the
unique email index and insert records. Email is normalized before storage.
Duplicate registrations return 409, invalid requests return 422, and unavailable
MongoDB returns 503. Registration does not start a session.

## Farmer sign-in and sign-out

With FastAPI running locally on port 8000, restart the Vite development server
from `frontend` using `npm run dev`. Open the Vite URL in your browser and use
the same hostname throughout the test so the browser keeps the same cookie.

1. Open `/dashboard` while signed out. It should send you to `/login`.
2. Try a wrong password and confirm that the form shows the generic credentials
   error. Switch languages to verify the error translates.
3. Sign in with an existing registered farmer account, or create your own account
   on `/register` first. Login returns HTTP 204 and opens `/dashboard`.
   Refresh it and check that `GET /auth/me` returns HTTP 200.
4. Use **Sign out** on the dashboard. Confirm `POST /auth/logout` returns HTTP 204
   and opening `/dashboard` again redirects to login.

Vite proxies the registration and session endpoints to FastAPI. For a deployment,
serve these paths on the same HTTPS origin as the frontend and preserve the
public host and scheme through the reverse proxy. Sessions last eight hours.
MongoDB stores a digest of the cookie token in `farmer_sessions`, with a TTL index
for cleanup. The existing database user needs read, insert, delete, and index
creation permissions for the session collection. Logout revokes the session
server-side.

## Account prediction history

The signed-in frontend posts multipart field `file` to `POST /auth/predictions`
with a UUID in `Idempotency-Key`. Retrying the same key returns the same saved
record while it exists. The API saves only prediction metadata, the session's
farmer ID, and the request ID. FastAPI also exposes `GET /auth/predictions`,
`DELETE /auth/predictions/{id}`, and `DELETE /auth/predictions` for account history.
The standalone `POST /predict` keeps its existing stateless response.

The application uses MongoDB's `predictions` collection. The database user needs
permission to read, create indexes, insert/update, and delete its records. For
deployment, proxy `/auth/predictions` and its child paths on the same HTTPS
origin as the frontend. Old browser-local records are ignored.

`GET /auth/predictions/stats` returns the signed-in farmer's total saved scans,
healthy scans, and disease alerts. Only the three supported disease classes
qualify as alerts. Crop Risk is displayed as Not assessed.

## Automated checks

Run from `backend`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

HTTP tests start a temporary loopback server and cover validation, errors, success
response shape and the existing API routes. Model contract tests use explicit test
doubles to check raw float32 pixels, resizing, grayscale conversion, class mapping,
one-time loading and invalid output handling. Test doubles are never used by the
application. The tests do not contact Atlas or require a usable trained model.
The production model is not proven to load until the damaged archive is replaced
and an actual `/predict` request succeeds with TensorFlow installed.
