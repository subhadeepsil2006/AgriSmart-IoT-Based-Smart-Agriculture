"""
API + Unit tests for the AgriSmart Multi-Crop Plant Disease Service.
Covers class mapping, quality gates, confidence/uncertainty decisions,
optional crop verification, error handling, and real endpoint responses.
"""
import io
import json
import os
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from main import app
from plant_disease_predictor import PlantDiseasePredictor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(HERE, "models", "plant_disease_savedmodel")
CLASS_NAMES_PATH = os.path.join(HERE, "models", "plant_disease_class_names.json")
INFO_PATH = os.path.join(HERE, "data", "disease_info.json")

MODEL_AVAILABLE = os.path.exists(MODEL_DIR) and os.path.exists(CLASS_NAMES_PATH)


def create_textured_leaf_image(size=(256, 256)) -> bytes:
    """Creates a sharp, textured RGB JPEG (passes blur/exposure quality gates)."""
    img = Image.new("RGB", size, color=(215, 220, 212))
    draw = ImageDraw.Draw(img)
    draw.ellipse((40, 30, 216, 226), fill=(48, 132, 54), outline=(30, 90, 34), width=3)
    for y in range(55, 210, 18):
        draw.line((128, y, 75, y - 15), fill=(85, 165, 72), width=2)
        draw.line((128, y, 181, y - 15), fill=(85, 165, 72), width=2)
    draw.line((128, 35, 128, 220), fill=(95, 175, 80), width=3)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def create_solid_image(color, size=(256, 256)) -> bytes:
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


# ── Unit tests (no TF model load required) ───────────────────────────────────

def test_class_name_parsing():
    predictor = PlantDiseasePredictor(model_path="dummy", class_names_path="dummy")

    res = predictor.parse_class_name("Tomato___Early_blight")
    assert res["crop"] == "Tomato"
    assert res["disease"] == "Early blight"
    assert res["is_healthy"] is False

    res2 = predictor.parse_class_name("Potato___healthy")
    assert res2["crop"] == "Potato"
    assert res2["disease"] == "healthy"
    assert res2["is_healthy"] is True


def test_model_loading_missing_file():
    predictor = PlantDiseasePredictor(model_path="nonexistent_dir", class_names_path="dummy.json")
    with pytest.raises(FileNotFoundError):
        predictor.load()


def test_decide_uncertainty_and_crop_consistency():
    with open(CLASS_NAMES_PATH, "r", encoding="utf-8") as f:
        cmap = json.load(f)
    with open(INFO_PATH, "r", encoding="utf-8") as f:
        info = json.load(f)

    predictor = PlantDiseasePredictor(MODEL_DIR, CLASS_NAMES_PATH, INFO_PATH)
    names = sorted(cmap, key=cmap.get)
    predictor._class_names = names
    crops = []
    for n in names:
        c = n.split("___")[0]
        if c not in crops:
            crops.append(c)
    predictor._crops = crops
    predictor._class_to_crop = np.array([crops.index(n.split("___")[0]) for n in names])
    predictor._info = info

    # 1. Flat uniform distribution -> uncertain
    uniform = np.full(len(names), 1.0 / len(names))
    d_uncertain = predictor.decide(uniform)
    assert d_uncertain["status"] == "uncertain"
    assert d_uncertain["crop"] is None

    # 2. High crop probability split across two Tomato diseases -> crop_only
    split_tomato = np.zeros(len(names))
    split_tomato[cmap["Tomato___Early_blight"]] = 0.45
    split_tomato[cmap["Tomato___Target_Spot"]] = 0.44
    split_tomato[cmap["Potato___Early_blight"]] = 0.11
    d_crop_only = predictor.decide(split_tomato)
    assert d_crop_only["status"] == "crop_only"
    assert d_crop_only["crop"] == "Tomato"
    assert all(c["crop"] == "Tomato" for c in d_crop_only["candidates"])

    # 3. Confident Potato prediction -> only Potato classes in top_3
    potato = np.zeros(len(names))
    potato[cmap["Potato___Late_blight"]] = 0.88
    potato[cmap["Tomato___Late_blight"]] = 0.10
    potato[cmap["Potato___Early_blight"]] = 0.02
    d_ok = predictor.decide(potato)
    assert d_ok["status"] == "ok"
    assert d_ok["crop"] == "Potato"
    assert d_ok["predicted_class"] == "Potato___Late_blight"
    assert all(c["crop"] == "Potato" for c in d_ok["top_3"])

    # 4. Unsupported crop verification -> uncertain with unsupported_crop
    d_unsup = predictor.decide(potato, expected_crop="Wheat")
    assert d_unsup["status"] == "uncertain"
    assert d_unsup["reason_code"] == "unsupported_crop"


# ── Integration tests (require SavedModel) ───────────────────────────────────

@pytest.mark.skipif(not MODEL_AVAILABLE, reason="SavedModel files not found.")
def test_health_and_metadata_endpoints():
    with TestClient(app) as client:
        r = client.get("/healthz")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ok"
        assert data["num_classes"] == 38
        assert data["num_crops"] == 14

        crops_res = client.get("/crops")
        assert crops_res.status_code == 200
        assert crops_res.json()["count"] == 14

        dis_res = client.get("/diseases")
        assert dis_res.status_code == 200
        assert len(dis_res.json()["classes"]) == 38


@pytest.mark.skipif(not MODEL_AVAILABLE, reason="SavedModel files not found.")
def test_predict_plant_disease_valid_image():
    test_image_bytes = create_textured_leaf_image()
    with TestClient(app) as client:
        response = client.post(
            "/predict/plant-disease",
            files={"file": ("leaf.jpg", test_image_bytes, "image/jpeg")},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ("ok", "crop_only", "uncertain")
    assert "confidence" in data
    assert "crop" in data
    assert "disease" in data
    assert "is_healthy" in data
    assert "top_3" in data
    assert isinstance(data["confidence"], float)
    assert len(data["top_3"]) <= 3


@pytest.mark.skipif(not MODEL_AVAILABLE, reason="SavedModel files not found.")
def test_quality_gate_rejections():
    with TestClient(app) as client:
        # Blurry / featureless solid green
        blur_res = client.post(
            "/predict/plant-disease",
            files={"file": ("blur.jpg", create_solid_image((34, 139, 34)), "image/jpeg")},
        )
        assert blur_res.status_code == 200
        assert blur_res.json()["status"] == "rejected"
        assert blur_res.json()["reason_code"] == "too_blurry"

        # Pitch dark image
        dark_res = client.post(
            "/predict/plant-disease",
            files={"file": ("dark.jpg", create_solid_image((5, 5, 5)), "image/jpeg")},
        )
        assert dark_res.status_code == 200
        assert dark_res.json()["status"] == "rejected"
        assert dark_res.json()["reason_code"] == "too_dark"

        # Tiny resolution image
        tiny_res = client.post(
            "/predict/plant-disease",
            files={"file": ("tiny.jpg", create_solid_image((100, 180, 100), size=(40, 40)), "image/jpeg")},
        )
        assert tiny_res.status_code == 200
        assert tiny_res.json()["status"] == "rejected"
        assert tiny_res.json()["reason_code"] == "too_small"


def test_predict_plant_disease_missing_image():
    with TestClient(app) as client:
        response = client.post("/predict/plant-disease")
    assert response.status_code == 422


def test_predict_plant_disease_invalid_file_type():
    with TestClient(app) as client:
        response = client.post(
            "/predict/plant-disease",
            files={"file": ("test.txt", b"this is text, not an image", "text/plain")},
        )
    assert response.status_code == 400
    assert "File must be an image" in response.json()["detail"]


def test_predict_plant_disease_empty_and_corrupt_image():
    with TestClient(app) as client:
        empty = client.post(
            "/predict/plant-disease",
            files={"file": ("empty.jpg", b"", "image/jpeg")},
        )
        assert empty.status_code == 400

        corrupt = client.post(
            "/predict/plant-disease",
            files={"file": ("corrupt.jpg", b"corrupted random bytes", "image/jpeg")},
        )
        assert corrupt.status_code == 400
        assert "Failed to process image" in corrupt.json()["detail"]
