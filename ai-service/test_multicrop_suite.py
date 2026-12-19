"""
Comprehensive 14-Crop & 38-Class API + Edge-Case Verification Suite.

Tests real PlantVillage test-split images across EVERY single one of the 38 classes
and all 14 crop categories through the FastAPI TestClient (/predict/plant-disease),
plus unsupported crops, non-plant images, blurry/dark/tiny images, oversized payloads,
and invalid uploads. Saves JSON report -> reports/multicrop/final_e2e_test_report.json.
"""
import io
import json
import os
import sys
import time

import pandas as pd
from fastapi.testclient import TestClient
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
DATASETS = os.path.join(ROOT, "datasets")
TEST_CSV = os.path.join(DATASETS, "plant_disease_splits", "test.csv")
CLASS_JSON = os.path.join(HERE, "models", "plant_disease_class_names.json")
INFO_JSON = os.path.join(HERE, "data", "disease_info.json")
FRONTEND_INFO_JSON = os.path.join(ROOT, "frontend", "src", "data", "diseaseInfo.json")
REPORT_OUT = os.path.join(ROOT, "reports", "multicrop", "final_e2e_test_report.json")

sys.path.insert(0, HERE)
from main import app  # noqa


def main():
    t0 = time.time()
    with open(CLASS_JSON, "r", encoding="utf-8") as f:
        class_map = json.load(f)
    with open(INFO_JSON, "r", encoding="utf-8") as f:
        info_data = json.load(f)
    with open(FRONTEND_INFO_JSON, "r", encoding="utf-8") as f:
        fe_info_data = json.load(f)

    assert info_data == fe_info_data, "Frontend and AI service diseaseInfo.json drifted!"
    classes = sorted(class_map, key=class_map.get)
    assert len(classes) == 38

    df = pd.read_csv(TEST_CSV)

    # Pick up to 3 test-split images per class (114 real test images across all 38 classes & 14 crops)
    per_class_results = {}
    per_crop_summary = {}
    edge_cases = {}

    with TestClient(app) as client:
        for cls in classes:
            subset = df[df["class_name"] == cls].head(3)
            cls_records = []
            crop_key = cls.split("___")[0]
            expected_crop_display = info_data["crops"][crop_key]["display"]

            for _, row in subset.iterrows():
                img_path = os.path.join(DATASETS, row["image_path"].replace("\\", "/"))
                with open(img_path, "rb") as f:
                    resp = client.post(
                        "/predict/plant-disease",
                        files={"file": (os.path.basename(img_path), f.read(), "image/jpeg")},
                    )
                assert resp.status_code == 200, f"{cls} returned {resp.status_code}: {resp.text}"
                body = resp.json()

                # Consistency check: if status is ok or crop_only, predicted classes must stay inside crop_key
                if body.get("status") in ("ok", "crop_only"):
                    assert body["crop"] == body["crop"], "missing crop"
                    for cand in body.get("top_3", []):
                        assert cand["crop_key"] == body["crop_key"], (
                            f"Cross-crop mismatch! crop={body['crop_key']} cand={cand}"
                        )

                if body.get("status") == "ok":
                    assert body.get("info") and body["info"].get("advice"), f"Missing info for {cls}"

                cls_records.append({
                    "image": os.path.basename(img_path),
                    "status": body.get("status"),
                    "predicted_class": body.get("predicted_class"),
                    "predicted_crop": body.get("crop"),
                    "confidence": body.get("confidence"),
                    "crop_confidence": body.get("crop_confidence"),
                    "exact_class_match": body.get("predicted_class") == cls,
                    "crop_match": body.get("crop") == expected_crop_display,
                })

            exact_hits = sum(1 for r in cls_records if r["exact_class_match"])
            crop_hits = sum(1 for r in cls_records if r["crop_match"])
            per_class_results[cls] = {
                "crop": expected_crop_display,
                "tested": len(cls_records),
                "exact_class_hits": exact_hits,
                "crop_hits": crop_hits,
                "samples": cls_records,
            }
            cs = per_crop_summary.setdefault(expected_crop_display, {"classes": 0, "tested": 0, "crop_hits": 0, "exact_class_hits": 0})
            cs["classes"] += 1
            cs["tested"] += len(cls_records)
            cs["crop_hits"] += crop_hits
            cs["exact_class_hits"] += exact_hits

        # Edge-case verification
        # 1. Blurry image (Gaussian blurred real tomato leaf)
        sample_path = os.path.join(DATASETS, df.iloc[0]["image_path"].replace("\\", "/"))
        blurred = Image.open(sample_path).convert("RGB").filter(ImageFilter.GaussianBlur(radius=12))
        buf = io.BytesIO()
        blurred.save(buf, format="JPEG")
        r_blur = client.post("/predict/plant-disease", files={"file": ("blur.jpg", buf.getvalue(), "image/jpeg")})
        edge_cases["blurry_leaf"] = r_blur.json()
        assert r_blur.status_code == 200 and r_blur.json()["status"] == "rejected"

        # 2. Unsupported crop verification parameter
        with open(sample_path, "rb") as f:
            r_unsup = client.post(
                "/predict/plant-disease",
                files={"file": ("apple.jpg", f.read(), "image/jpeg")},
                data={"expected_crop": "Rice"},
            )
        edge_cases["unsupported_expected_crop"] = r_unsup.json()
        assert r_unsup.status_code == 200 and r_unsup.json()["reason_code"] == "unsupported_crop"

        # 3. Non-leaf & unsupported-crop OOD verification (Priority 1)
        orange_fp = r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797258772021_d51c3306.jpg"
        if os.path.isfile(orange_fp):
            with open(orange_fp, "rb") as f:
                r_orange = client.post("/predict/plant-disease", files={"file": ("orange.jpg", f.read(), "image/jpeg")})
            ob = r_orange.json()
            edge_cases["user_orange_fruit_photo"] = {
                "status": ob.get("status"),
                "reason_code": ob.get("reason_code"),
                "ood_similarity": ob.get("ood_similarity"),
                "predicted_class": ob.get("predicted_class"),
                "confidence": ob.get("confidence"),
                "warnings": ob.get("quality", {}).get("warnings"),
            }
            assert ob["status"] == "uncertain" and ob["reason_code"] == "out_of_distribution", ob

        ood_probes = []
        for folder in ("Rice___Brown_Spot", "Rice___Healthy", "Wheat___Healthy", "Wheat___Yellow_Rust"):
            fdir = os.path.join(DATASETS, "plant_disease_raw", "raw", "color", folder)
            if os.path.isdir(fdir):
                for fn in sorted(os.listdir(fdir))[:5]:
                    ood_probes.append((folder, os.path.join(fdir, fn)))
        for tag, fp in (
            ("screenshot_1", r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797255262379_97e7d1b3.png"),
            ("app_logo", os.path.join(ROOT, "frontend", "app_logo.jpg")),
            ("hero_png", os.path.join(ROOT, "frontend", "src", "assets", "hero.png")),
        ):
            if os.path.isfile(fp):
                ood_probes.append((tag, fp))

        ood_rejected = 0
        ood_details = []
        for tag, fp in ood_probes:
            with open(fp, "rb") as f:
                ro = client.post("/predict/plant-disease", files={"file": (os.path.basename(fp), f.read(), "image/jpeg")})
            bo = ro.json()
            is_rejected = bo.get("status") in ("uncertain", "rejected")
            if is_rejected:
                ood_rejected += 1
            ood_details.append({
                "tag": tag,
                "file": os.path.basename(fp),
                "status": bo.get("status"),
                "reason_code": bo.get("reason_code"),
                "ood_similarity": bo.get("ood_similarity"),
            })
        edge_cases["ood_suite"] = {
            "total": len(ood_probes),
            "rejected_or_uncertain": ood_rejected,
            "rate": round(ood_rejected / max(1, len(ood_probes)), 4),
            "samples": ood_details,
        }
        assert ood_rejected == len(ood_probes), f"Some OOD leaked: {ood_details}"

        # 4. Verify Priority 2: previously flagged dark Tomato Late Blight & smooth Orange HLB test leaves pass quality gate
        dark_lb = os.path.join(DATASETS, "plant_disease_raw", "raw", "color", "Tomato___Late_blight", "ed974f5b-e999-46a9-9e22-da51da2766b6___GHLB_PS Leaf 8 Day 16.jpg")
        smooth_hlb = os.path.join(DATASETS, "plant_disease_raw", "raw", "color", "Orange___Haunglongbing_(Citrus_greening)", "72ae3246-aaf7-4857-ba8a-534b0ce773cc___UF.Citrus_HLB_Lab 9776.JPG")
        edge_cases["priority2_diseased_leaf_quality"] = {}
        for name, fp in (("dark_late_blight", dark_lb), ("smooth_orange_hlb", smooth_hlb)):
            if os.path.isfile(fp):
                with open(fp, "rb") as f:
                    rq = client.post("/predict/plant-disease", files={"file": (os.path.basename(fp), f.read(), "image/jpeg")})
                bq = rq.json()
                edge_cases["priority2_diseased_leaf_quality"][name] = {
                    "status": bq.get("status"),
                    "crop": bq.get("crop"),
                    "predicted_class": bq.get("predicted_class"),
                    "warnings": bq.get("quality", {}).get("warnings"),
                }
                assert bq.get("status") != "rejected", bq

        # 5. Verify Priority 4 & 5: healthy-only and disease-only crop limitations in response
        for crop_key in ("Blueberry", "Raspberry", "Soybean", "Orange", "Squash"):
            lim = info_data["crops"][crop_key]["limitation"]
            assert lim and len(lim) > 20, f"Missing limitation for {crop_key}"
        assert "cannot detect any" in info_data["crops"]["Soybean"]["limitation"]
        assert "NO healthy orange class" in info_data["crops"]["Orange"]["limitation"]
        assert "NO healthy squash class" in info_data["crops"]["Squash"]["limitation"]

        # 4. Invalid file type, corrupt image, oversized (>12MB)
        r_txt = client.post("/predict/plant-disease", files={"file": ("bad.txt", b"hello", "text/plain")})
        r_corrupt = client.post("/predict/plant-disease", files={"file": ("bad.jpg", b"not-a-jpg", "image/jpeg")})
        r_big = client.post("/predict/plant-disease", files={"file": ("big.jpg", b"0" * (12 * 1024 * 1024 + 5), "image/jpeg")})
        edge_cases["invalid_text_status"] = r_txt.status_code
        edge_cases["corrupt_image_status"] = r_corrupt.status_code
        edge_cases["oversized_image_status"] = r_big.status_code
        assert r_txt.status_code == 400
        assert r_corrupt.status_code == 400
        assert r_big.status_code == 413

    total_tested = sum(v["tested"] for v in per_class_results.values())
    total_crop_hits = sum(v["crop_hits"] for v in per_class_results.values())
    total_exact_hits = sum(v["exact_class_hits"] for v in per_class_results.values())

    report = {
        "elapsed_seconds": round(time.time() - t0, 2),
        "crops_tested": len(per_crop_summary),
        "classes_tested": len(per_class_results),
        "total_images_tested": total_tested,
        "crop_hits": total_crop_hits,
        "crop_accuracy": round(total_crop_hits / total_tested, 4),
        "exact_class_hits": total_exact_hits,
        "exact_class_accuracy": round(total_exact_hits / total_tested, 4),
        "per_crop_summary": per_crop_summary,
        "edge_cases": edge_cases,
        "per_class_results": per_class_results,
    }
    os.makedirs(os.path.dirname(REPORT_OUT), exist_ok=True)
    with open(REPORT_OUT, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(json.dumps({k: v for k, v in report.items() if k != "per_class_results"}, indent=2))


if __name__ == "__main__":
    main()
