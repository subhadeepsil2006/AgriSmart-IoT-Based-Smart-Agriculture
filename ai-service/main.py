"""
AgriSmart AI Disease Detection Service
======================================
Production-ready FastAPI service for 14-crop / 38-class plant disease prediction.

Endpoints:
  GET  /health, /healthz      - Service + model health check
  GET  /                      - Root service info
  GET  /crops                 - Supported 14 crops and dataset coverage limitations
  GET  /diseases              - Structured disease info for all 38 classes
  POST /predict               - URL-based prediction (Node.js backend)
  POST /predict/plant-disease - File upload prediction (with quality + confidence gates)
"""

import gc
import json
import logging
import os
import threading
from contextlib import asynccontextmanager
from typing import Optional

os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MALLOC_ARENA_MAX", "2")

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from image_quality import MAX_BYTES
from plant_disease_predictor import PlantDiseasePredictor
from produce_predictor import ProducePredictor

# ── Structured Logging ──────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("agrismart.ai")

# ── Model Paths (resolved relative to this file) ────────────────────────────────
_SERVICE_DIR = os.path.dirname(os.path.abspath(__file__))
_OOD_MODEL_PATH = os.path.join(_SERVICE_DIR, "models", "plant_disease_ood_savedmodel")
_BASE_MODEL_PATH = os.path.join(_SERVICE_DIR, "models", "plant_disease_savedmodel")
PHASE3_MODEL_PATH = _OOD_MODEL_PATH if os.path.exists(_OOD_MODEL_PATH) else _BASE_MODEL_PATH
CLASS_NAMES_PATH = os.path.join(_SERVICE_DIR, "models", "plant_disease_class_names.json")
DISEASE_INFO_PATH = os.path.join(_SERVICE_DIR, "data", "disease_info.json")
PHASE3_MODEL_NAME = "plant_disease_mobilenetv2_phase3"

PRODUCE_MODEL_PATH = os.path.join(_SERVICE_DIR, "models", "produce_ood_savedmodel")
PRODUCE_CLASS_NAMES_PATH = os.path.join(_SERVICE_DIR, "models", "produce_class_names.json")
PRODUCE_INFO_PATH = os.path.join(_SERVICE_DIR, "data", "produce_info.json")
PRODUCE_MODEL_NAME = "produce_mobilenetv2_healthy_rotten"

plant_disease_predictor: PlantDiseasePredictor | None = None
model_load_error: str | None = None
_model_lock = threading.Lock()

produce_predictor: ProducePredictor | None = None
produce_load_error: str | None = None
_produce_lock = threading.Lock()
_infer_lock = threading.Lock()
_infer_count = 0


def _run_serialized_inference(predictor, image_bytes: bytes, **kwargs) -> dict:
    """Serialize TensorFlow inference calls to keep peak RSS bounded on Render 512MB instances."""
    global _infer_count
    with _infer_lock:
        result = predictor.analyze(image_bytes, **kwargs)
        _infer_count += 1
        if _infer_count % 10 == 0:
            gc.collect()
        return result


def _get_or_load_model() -> PlantDiseasePredictor | None:
    """Lazy loads the Phase 3 MobileNetV2 SavedModel under a lock."""
    global plant_disease_predictor, model_load_error

    if plant_disease_predictor is not None and plant_disease_predictor._is_loaded:
        return plant_disease_predictor

    with _model_lock:
        if plant_disease_predictor is not None and plant_disease_predictor._is_loaded:
            return plant_disease_predictor

        logger.info("[Model] Lazy loading model. This may take up to 60-90 seconds...")
        if not os.path.exists(PHASE3_MODEL_PATH):
            model_load_error = f"Model directory not found at: {PHASE3_MODEL_PATH}"
            logger.error(f"[Model] CRITICAL — {model_load_error}")
            return None

        if not os.path.exists(CLASS_NAMES_PATH):
            model_load_error = f"Class names file not found at: {CLASS_NAMES_PATH}"
            logger.error(f"[Model] CRITICAL — {model_load_error}")
            return None

        try:
            predictor = PlantDiseasePredictor(
                model_path=PHASE3_MODEL_PATH,
                class_names_path=CLASS_NAMES_PATH,
                info_path=DISEASE_INFO_PATH,
            )
            predictor.load()
            plant_disease_predictor = predictor
            model_load_error = None
            gc.collect()
            logger.info(f"[Model] Model '{PHASE3_MODEL_NAME}' loaded successfully.")
            return plant_disease_predictor
        except Exception as e:
            model_load_error = str(e)
            plant_disease_predictor = None
            logger.error(f"[Model] CRITICAL — Failed to load model: {e}", exc_info=True)
            return None


def _load_static_metadata(path: str = DISEASE_INFO_PATH) -> dict:
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def _get_or_load_produce_model() -> ProducePredictor | None:
    """Lazy loads the dedicated Fruit & Vegetable SavedModel under a lock."""
    global produce_predictor, produce_load_error

    if produce_predictor is not None and produce_predictor._is_loaded:
        return produce_predictor

    with _produce_lock:
        if produce_predictor is not None and produce_predictor._is_loaded:
            return produce_predictor

        if not os.path.exists(PRODUCE_MODEL_PATH):
            produce_load_error = f"Produce model directory not found at: {PRODUCE_MODEL_PATH}"
            logger.error(f"[ProduceModel] CRITICAL — {produce_load_error}")
            return None
        if not os.path.exists(PRODUCE_CLASS_NAMES_PATH):
            produce_load_error = f"Produce class names not found at: {PRODUCE_CLASS_NAMES_PATH}"
            logger.error(f"[ProduceModel] CRITICAL — {produce_load_error}")
            return None

        try:
            predictor = ProducePredictor(
                model_path=PRODUCE_MODEL_PATH,
                class_names_path=PRODUCE_CLASS_NAMES_PATH,
                info_path=PRODUCE_INFO_PATH,
            )
            predictor.load()
            produce_predictor = predictor
            produce_load_error = None
            gc.collect()
            logger.info(f"[ProduceModel] Model '{PRODUCE_MODEL_NAME}' loaded successfully.")
            return produce_predictor
        except Exception as e:
            produce_load_error = str(e)
            produce_predictor = None
            logger.error(f"[ProduceModel] CRITICAL — Failed to load produce model: {e}", exc_info=True)
            return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("[Startup] AgriSmart AI Service starting...")
    logger.info("[Startup] Service is READY. Model will load lazily on first request.")
    yield
    logger.info("[Shutdown] AgriSmart AI Service shutting down.")


app = FastAPI(
    title="AgriSmart AI Disease Detection Service",
    version="3.1.0",
    description="Multi-crop (14 crops, 38 classes) MobileNetV2 plant disease detection API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class PredictByUrlRequest(BaseModel):
    imageUrl: str
    expectedCrop: Optional[str] = None


def _health_payload() -> dict:
    model_loaded = plant_disease_predictor is not None and plant_disease_predictor._is_loaded
    produce_loaded = produce_predictor is not None and produce_predictor._is_loaded
    return {
        "status": "ok",
        "model_loaded": model_loaded,
        "model": PHASE3_MODEL_NAME,
        "num_classes": len(plant_disease_predictor.class_names) if model_loaded else 38,
        "num_crops": 14,
        "thresholds": plant_disease_predictor.decision if model_loaded else None,
        "error": model_load_error,
        "produce_model_loaded": produce_loaded,
        "produce_model": PRODUCE_MODEL_NAME,
        "produce_error": produce_load_error,
    }


@app.get("/healthz")
@app.get("/health")
def health_check():
    return _health_payload()


@app.get("/")
def read_root():
    return {
        "message": "AgriSmart AI Disease Detection Service",
        "version": "3.1.0",
        **_health_payload(),
    }


@app.get("/crops")
def list_supported_crops():
    meta = _load_static_metadata()
    crops = meta.get("crops", {})
    classes = meta.get("classes", {})
    grouped = []
    for crop_key, cmeta in crops.items():
        crop_classes = [
            {
                "class_name": cname,
                "disease": cinfo["disease"],
                "is_healthy": cinfo["is_healthy"],
            }
            for cname, cinfo in classes.items()
            if cinfo.get("crop_key") == crop_key
        ]
        grouped.append({
            "crop_key": crop_key,
            "display": cmeta.get("display", crop_key),
            "limitation": cmeta.get("limitation"),
            "classes": crop_classes,
        })
    return {"count": len(grouped), "crops": grouped, "disclaimer": meta.get("disclaimer")}


@app.get("/diseases")
def list_diseases():
    return _load_static_metadata()


@app.get("/produce")
@app.get("/produce/categories")
def list_supported_produce():
    meta = _load_static_metadata(PRODUCE_INFO_PATH)
    produces = meta.get("produces", {})
    classes = meta.get("classes", {})
    grouped = []
    for pkey, pmeta in produces.items():
        pclasses = [
            {
                "class_name": cname,
                "condition": cinfo["condition"],
                "is_healthy": cinfo["is_healthy"],
            }
            for cname, cinfo in classes.items()
            if cinfo.get("produce_key") == pkey
        ]
        grouped.append({
            "produce_key": pkey,
            "display": pmeta.get("display", pkey),
            "limitation": pmeta.get("limitation"),
            "classes": pclasses,
        })
    return {"count": len(grouped), "categories": grouped, "disclaimer": meta.get("disclaimer")}


def _format_legacy_from_analysis(result: dict) -> dict:
    """Maps rich predictor.analyze() output into Node backend's /predict contract."""
    status = result.get("status", "ok")
    if status == "ok":
        disease_label = "Healthy" if result["is_healthy"] else result["disease"]
        confidence = float(result["confidence"])
        if result["is_healthy"]:
            severity = "None"
        elif confidence >= 85:
            severity = "High"
        elif confidence >= 60:
            severity = "Moderate"
        else:
            severity = "Low"
        recommendation = result.get("message") or ""
        info = result.get("info") or {}
        if not result["is_healthy"] and info.get("advice"):
            recommendation = f"{recommendation} {info['advice']}".strip()
        return {
            **result,
            "disease": disease_label,
            "confidence": round(confidence, 1),
            "severity": severity,
            "recommendation": recommendation,
        }

    if status == "crop_only":
        return {
            **result,
            "disease": "Uncertain",
            "confidence": round(float(result.get("confidence", 0.0)), 1),
            "severity": "None",
            "recommendation": result.get("message", ""),
        }

    # status in ("rejected", "uncertain")
    return {
        **result,
        "disease": "Unknown",
        "confidence": round(float(result.get("confidence", 0.0)), 1),
        "severity": "None",
        "recommendation": result.get("message", "Unable to identify this plant reliably."),
    }


def _format_legacy_from_produce(result: dict) -> dict:
    """Maps ProducePredictor.analyze() output into Node backend's shared response shape."""
    status = result.get("status", "ok")
    if status == "ok":
        cond = result.get("condition") or ("Healthy" if result["is_healthy"] else "Rotten")
        confidence = float(result["confidence"])
        severity = "None" if result["is_healthy"] else ("High" if confidence >= 85 else "Moderate" if confidence >= 60 else "Low")
        info = result.get("info") or {}
        recommendation = result.get("message") or ""
        if not result["is_healthy"] and info.get("advice"):
            recommendation = f"{recommendation} {info['advice']}".strip()
        return {
            **result,
            "condition": cond,
            "disease": cond,
            "confidence": round(confidence, 1),
            "severity": severity,
            "recommendation": recommendation,
        }
    if status == "produce_only":
        return {
            **result,
            "condition": "Uncertain",
            "disease": "Uncertain",
            "confidence": round(float(result.get("confidence", 0.0)), 1),
            "severity": "None",
            "recommendation": result.get("message", ""),
        }
    return {
        **result,
        "condition": "Unknown",
        "disease": "Unknown",
        "confidence": round(float(result.get("confidence", 0.0)), 1),
        "severity": "None",
        "recommendation": result.get("message", "Unable to identify this fruit or vegetable reliably."),
    }


async def _read_validated_upload(file: UploadFile) -> bytes:
    if not file:
        raise HTTPException(status_code=400, detail="No file uploaded")
    content_type = (file.content_type or "").lower()
    if not (content_type.startswith("image/") or content_type == "application/octet-stream"):
        raise HTTPException(status_code=400, detail="File must be an image")
    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Empty file uploaded")
    if len(image_bytes) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Image file is too large (max 12 MB)")
    return image_bytes


@app.post("/predict")
async def predict_disease_by_url(request: PredictByUrlRequest):
    predictor = _get_or_load_model()
    if predictor is None:
        logger.error(f"[/predict] Request received but model failed to load. Error: {model_load_error}")
        raise HTTPException(
            status_code=503,
            detail={
                "error": "AI model is not configured",
                "message": (
                    f"The Phase 3 plant disease model failed to load at startup. "
                    f"Reason: {model_load_error or 'Unknown'}."
                ),
            },
        )

    try:
        import requests as req_lib

        logger.info(f"[/predict] Downloading image from URL: {request.imageUrl[:80]}...")
        response = req_lib.get(request.imageUrl, timeout=20)
        response.raise_for_status()
        image_bytes = response.content
    except Exception as e:
        logger.error(f"[/predict] Failed to download image: {e}")
        raise HTTPException(
            status_code=400,
            detail={"error": "Failed to download image", "message": str(e)},
        )

    try:
        result = _run_serialized_inference(predictor, image_bytes, expected_crop=request.expectedCrop)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail={"error": "Invalid image", "message": str(ve)})
    except Exception as e:
        logger.error(f"[/predict] Inference error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail={"error": "Prediction failed", "message": str(e)})

    formatted = _format_legacy_from_analysis(result)
    logger.info(
        f"[/predict] status={formatted.get('status')} crop={formatted.get('crop')} "
        f"disease={formatted.get('disease')} conf={formatted.get('confidence')}%"
    )
    return formatted


@app.post("/predict/plant-disease")
async def predict_plant_disease(
    file: UploadFile = File(...),
    expected_crop: Optional[str] = Form(None),
):
    image_bytes = await _read_validated_upload(file)

    predictor = _get_or_load_model()
    if predictor is None:
        logger.error(f"[/predict/plant-disease] Model failed to load: {model_load_error}")
        raise HTTPException(
            status_code=503,
            detail=(
                f"AI model is not available. "
                f"Reason: {model_load_error or 'Unknown startup error'}. Check service logs."
            ),
        )

    try:
        result = _run_serialized_inference(predictor, image_bytes, expected_crop=expected_crop)
        logger.info(
            f"[/predict/plant-disease] status={result.get('status')} "
            f"crop={result.get('crop')} class={result.get('predicted_class')} "
            f"conf={result.get('confidence')}%"
        )
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=f"Failed to process image: {str(ve)}")
    except FileNotFoundError as fne:
        raise HTTPException(status_code=503, detail=str(fne))
    except Exception as e:
        logger.error(f"[/predict/plant-disease] Inference error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.post("/predict/produce-url")
async def predict_produce_by_url(request: PredictByUrlRequest):
    predictor = _get_or_load_produce_model()
    if predictor is None:
        raise HTTPException(
            status_code=503,
            detail={"error": "Produce AI model is not configured", "message": produce_load_error or "Unknown"},
        )
    try:
        import requests as req_lib
        response = req_lib.get(request.imageUrl, timeout=20)
        response.raise_for_status()
        image_bytes = response.content
    except Exception as e:
        raise HTTPException(status_code=400, detail={"error": "Failed to download image", "message": str(e)})

    try:
        result = _run_serialized_inference(predictor, image_bytes, expected_produce=request.expectedCrop)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail={"error": "Invalid image", "message": str(ve)})
    except Exception as e:
        logger.error(f"[/predict/produce-url] Inference error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail={"error": "Prediction failed", "message": str(e)})
    return _format_legacy_from_produce(result)


@app.post("/predict/produce")
async def predict_produce(
    file: UploadFile = File(...),
    expected_produce: Optional[str] = Form(None),
    expected_crop: Optional[str] = Form(None),
):
    image_bytes = await _read_validated_upload(file)
    predictor = _get_or_load_produce_model()
    if predictor is None:
        logger.error(f"[/predict/produce] Produce model failed to load: {produce_load_error}")
        raise HTTPException(
            status_code=503,
            detail=f"Produce AI model is not available. Reason: {produce_load_error or 'Unknown'}.",
        )
    try:
        result = _run_serialized_inference(predictor, image_bytes, expected_produce=expected_produce or expected_crop)
        logger.info(
            f"[/predict/produce] status={result.get('status')} "
            f"produce={result.get('produce')} condition={result.get('condition')} "
            f"conf={result.get('confidence')}%"
        )
        return result
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=f"Failed to process image: {str(ve)}")
    except FileNotFoundError as fne:
        raise HTTPException(status_code=503, detail=str(fne))
    except Exception as e:
        logger.error(f"[/predict/produce] Inference error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")
