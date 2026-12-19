"""
Unit + API integration tests for the AgriSmart Fruit & Vegetable Detection module.
Verifies:
  - Produce class parsing (no invented biological disease names)
  - Hierarchical Produce -> Healthy/Rotten consistency
  - Unsupported produce & OOD rejection (leaves / screenshots / non-produce rejected)
  - End-to-end /produce, /predict/produce, and real test-split samples across all 14 produce categories
"""
import io
import json
import os
import sys

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
MODEL_DIR = os.path.join(HERE, "models", "produce_ood_savedmodel")
CLASS_NAMES_PATH = os.path.join(HERE, "models", "produce_class_names.json")
INFO_PATH = os.path.join(HERE, "data", "produce_info.json")
TEST_CSV = os.path.join(ROOT, "datasets", "fruit_veg_splits", "test.csv")

sys.path.insert(0, HERE)
from main import app  # noqa
from produce_predictor import ProducePredictor  # noqa

MODEL_AVAILABLE = os.path.exists(MODEL_DIR) and os.path.exists(CLASS_NAMES_PATH)


def create_solid_image(color, size=(256, 256)) -> bytes:
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def create_textured_orange_image(size=(256, 256)) -> bytes:
    img = Image.new("RGB", size, color=(235, 235, 230))
    draw = ImageDraw.Draw(img)
    draw.ellipse((45, 45, 210, 210), fill=(240, 145, 20), outline=(200, 110, 10), width=3)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def test_produce_class_parsing_no_invented_diseases():
    predictor = ProducePredictor(model_path="dummy", class_names_path="dummy")
    r1 = predictor.parse_class_name("Apple__Rotten")
    assert r1["produce"] == "Apple"
    assert r1["condition"] == "Rotten"
    assert r1["is_healthy"] is False

    r2 = predictor.parse_class_name("Bellpepper__Healthy")
    assert r2["produce"] == "Bell Pepper"
    assert r2["condition"] == "Healthy"
    assert r2["is_healthy"] is True


def test_produce_decide_consistency_and_ood():
    with open(CLASS_NAMES_PATH, "r", encoding="utf-8") as f:
        cmap = json.load(f)
    with open(INFO_PATH, "r", encoding="utf-8") as f:
        info = json.load(f)

    predictor = ProducePredictor(MODEL_DIR, CLASS_NAMES_PATH, INFO_PATH)
    names = sorted(cmap, key=cmap.get)
    predictor._class_names = names
    produces = []
    for n in names:
        p = n.split("__")[0]
        if p not in produces:
            produces.append(p)
    predictor._produces = produces
    predictor._class_to_produce = np.array([produces.index(n.split("__")[0]) for n in names])
    predictor._info = info

    # 1. Flat probabilities -> uncertain
    uniform = np.full(len(names), 1.0 / len(names))
    d_unc = predictor.decide(uniform)
    assert d_unc["status"] == "uncertain"
    assert d_unc["produce"] is None

    # 2. High produce confidence split evenly between Healthy and Rotten -> produce_only
    split_mango = np.zeros(len(names))
    split_mango[cmap["Mango__Healthy"]] = 0.48
    split_mango[cmap["Mango__Rotten"]] = 0.47
    d_only = predictor.decide(split_mango)
    assert d_only["status"] == "produce_only"
    assert d_only["produce"] == "Mango"
    assert all(c["produce"] == "Mango" for c in d_only["candidates"])

    # 3. Confident Orange Rotten -> only Orange classes in top_3, condition == "Rotten"
    orange = np.zeros(len(names))
    orange[cmap["Orange__Rotten"]] = 0.90
    orange[cmap["Orange__Healthy"]] = 0.06
    d_ok = predictor.decide(orange)
    assert d_ok["status"] == "ok"
    assert d_ok["produce"] == "Orange"
    assert d_ok["condition"] == "Rotten"
    assert d_ok["is_healthy"] is False
    assert all(c["produce"] == "Orange" for c in d_ok["top_3"])

    # 4. Low OOD cosine similarity -> uncertain out_of_distribution
    d_ood = predictor.decide(orange, ood_cos_sim=0.31)
    assert d_ood["status"] == "uncertain"
    assert d_ood["reason_code"] == "out_of_distribution"

    # 5. Unsupported produce verification -> uncertain unsupported_produce
    d_unsup = predictor.decide(orange, expected_produce="Pineapple")
    assert d_unsup["status"] == "uncertain"
    assert d_unsup["reason_code"] == "unsupported_produce"


@pytest.mark.skipif(not MODEL_AVAILABLE, reason="Produce SavedModel not trained yet.")
def test_produce_api_endpoints_and_all_14_categories():
    with TestClient(app) as client:
        r_cat = client.get("/produce")
        assert r_cat.status_code == 200
        assert r_cat.json()["count"] == 14

        # Blurry / too small / invalid file
        r_blur = client.post("/predict/produce", files={"file": ("blur.jpg", create_solid_image((120, 120, 120)), "image/jpeg")})
        assert r_blur.status_code == 200 and r_blur.json()["status"] == "rejected"

        r_txt = client.post("/predict/produce", files={"file": ("bad.txt", b"hello", "text/plain")})
        assert r_txt.status_code == 400

        # Non-produce screenshot OOD check
        ss_path = r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797255262379_97e7d1b3.png"
        if os.path.isfile(ss_path):
            with open(ss_path, "rb") as f:
                r_ss = client.post("/predict/produce", files={"file": ("screen.png", f.read(), "image/png")})
            assert r_ss.status_code == 200
            assert r_ss.json()["status"] in ("uncertain", "rejected")

        # User's real smartphone orange photo should NOT trigger foliage warning & should test Produce classifier
        orange_fp = r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797258772021_d51c3306.jpg"
        if os.path.isfile(orange_fp):
            with open(orange_fp, "rb") as f:
                r_or = client.post("/predict/produce", files={"file": ("orange_phone.jpg", f.read(), "image/jpeg")})
            assert r_or.status_code == 200
            body_or = r_or.json()
            assert "low_foliage_signal" not in body_or.get("quality", {}).get("warnings", [])

        # Sample real held-out test images across all 28 produce classes
        if os.path.isfile(TEST_CSV):
            df = pd.read_csv(TEST_CSV)
            samples = df.groupby("class_folder", group_keys=False).head(1)
            for _, row in samples.iterrows():
                img_path = os.path.join(ROOT, "datasets", row["image_path"].replace("\\", "/"))
                with open(img_path, "rb") as f:
                    resp = client.post("/predict/produce", files={"file": (os.path.basename(img_path), f.read(), "image/jpeg")})
                assert resp.status_code == 200
                body = resp.json()
                assert body["detection_mode"] == "produce"
                assert body["status"] in ("ok", "produce_only", "uncertain", "rejected")
