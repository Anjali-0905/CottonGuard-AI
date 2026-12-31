"""Load the local model once per server process and run image inference."""

import json
import logging
from pathlib import Path
from threading import Lock
import zipfile

import numpy as np
from PIL import Image

MODEL_PATH = Path(__file__).resolve().parent / "models" / "cottonguard_clean_model.keras"
LABELS_PATH = MODEL_PATH.with_name("clean_class_names.json")
logger = logging.getLogger("uvicorn.error")


class ModelUnavailable(Exception):
    """A safe explanation of why inference is unavailable."""


class PredictionFailed(Exception):
    """Inference did not return valid class probabilities."""


def _load_keras_model(path):
    # Keep ordinary API routes usable even if TensorFlow is not installed.
    from tensorflow.keras.models import load_model
    return load_model(path, compile=False, safe_mode=True)


class Predictor:
    def __init__(self, model_path=MODEL_PATH, labels_path=LABELS_PATH):
        self.model_path = Path(model_path)
        self.labels_path = Path(labels_path)
        self._model = None
        self._labels = None
        self._error = None
        self._attempted = False
        self._load_lock = Lock()
        self._inference_lock = Lock()

    def load(self):
        """Cache both success and failure; restart the server after fixing files."""
        with self._load_lock:
            if self._attempted:
                return
            self._attempted = True
            try:
                if not self.model_path.is_file():
                    raise ModelUnavailable("AI model file is missing. Restore the model and restart the server.")
                if not self.labels_path.is_file():
                    raise ModelUnavailable("AI class labels file is missing. Restore the labels and restart the server.")
                try:
                    labels = json.loads(self.labels_path.read_text(encoding="utf-8-sig"))
                except (OSError, ValueError):
                    raise ModelUnavailable("AI class labels could not be read as JSON.") from None
                if not isinstance(labels, list) or not labels or any(not isinstance(label, str) or not label.strip() for label in labels) or len(set(labels)) != len(labels):
                    raise ModelUnavailable("AI class labels must be a nonempty ordered list of unique class names.")
                try:
                    with zipfile.ZipFile(self.model_path) as archive:
                        if archive.testzip() is not None:
                            raise zipfile.BadZipFile()
                except (zipfile.BadZipFile, OSError):
                    raise ModelUnavailable("AI model archive is invalid or corrupted. Replace it with an intact binary .keras file and restart the server.") from None
                model = _load_keras_model(self.model_path)
                if tuple(model.input_shape) != (None, 224, 224, 3):
                    raise ModelUnavailable("AI model must accept batches of 224x224 RGB images.")
                if tuple(model.output_shape) != (None, len(labels)):
                    raise ModelUnavailable("AI model output count does not match the class labels.")
                self._labels, self._model = labels, model
            except ModelUnavailable as error:
                self._error = str(error)
                logger.error("AI model unavailable: %s", self._error)
            except Exception as error:
                # Do not return arbitrary loader exceptions or filesystem details.
                self._error = "AI model could not load. Check TensorFlow compatibility and model integrity, then restart the server."
                logger.error("AI model load failed (exception type: %s).", type(error).__name__)

    def predict(self, image: Image.Image) -> dict:
        self.load()
        if self._error:
            raise ModelUnavailable(self._error)
        # The saved model already includes MobileNetV2 preprocessing.
        # Do NOT divide by 255 or call preprocess_input here.
        resized = image.convert("RGB").resize((224, 224), Image.Resampling.BILINEAR)
        batch = np.asarray(resized, dtype=np.float32)[np.newaxis, ...]
        try:
            with self._inference_lock:
                output = np.asarray(self._model(batch, training=False), dtype=np.float32)
            if output.shape != (1, len(self._labels)) or not np.isfinite(output).all():
                raise ValueError("Invalid output shape or nonfinite values")
            if (output < 0).any() or (output > 1).any() or not np.isclose(output.sum(), 1.0, atol=1e-3):
                raise ValueError("Expected softmax probabilities")
            index = int(np.argmax(output[0]))
            disease_class = self._labels[index]
            display_name = {"fussarium_wilt": "Fusarium Wilt"}.get(
                disease_class, disease_class.replace("_", " ").title()
            )
            return {"disease_class": disease_class, "display_name": display_name, "prediction_score": float(output[0, index])}
        except Exception as error:
            logger.error("AI inference failed (exception type: %s).", type(error).__name__)
            raise PredictionFailed("AI prediction failed. Please try again or contact the application maintainer.") from None


predictor = Predictor()
