"""
Dataset integrity audit for SmartAgri plant disease training.

Checks (all real, nothing fabricated):
  1. plant_disease_class_names.json has exactly 38 classes with contiguous ids 0..37
  2. Every row of train/validation/test.csv points to an existing image file
  3. Every class_name in the splits exists in the class mapping (and vice versa)
  4. No leaf_group_id appears in more than one split  (leakage check)
  5. No image path appears in more than one split
  6. Images decode with PIL (optional --decode, slower)
  7. Per-split / per-class counts and the 14-crop coverage

Usage:
  python training/audit_dataset.py [--decode] [--out ../reports/dataset_audit.json]
"""
import argparse
import json
import os
import sys
from collections import Counter

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DATASETS = os.path.join(ROOT, "datasets")
SPLITS = os.path.join(DATASETS, "plant_disease_splits")
CLASS_JSON = os.path.join(ROOT, "ai-service", "models", "plant_disease_class_names.json")

EXPECTED_CROPS = {
    "Apple", "Blueberry", "Cherry_(including_sour)", "Corn_(maize)", "Grape", "Orange",
    "Peach", "Pepper,_bell", "Potato", "Raspberry", "Soybean", "Squash", "Strawberry", "Tomato",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--decode", action="store_true", help="also decode every image with PIL")
    ap.add_argument("--out", default=os.path.join(ROOT, "reports", "dataset_audit.json"))
    args = ap.parse_args()

    problems = []
    report = {}

    with open(CLASS_JSON, "r") as f:
        class_map = json.load(f)
    ids = sorted(class_map.values())
    report["num_classes_in_mapping"] = len(class_map)
    if len(class_map) != 38:
        problems.append(f"mapping has {len(class_map)} classes, expected 38")
    if ids != list(range(len(class_map))):
        problems.append("class ids are not contiguous 0..N-1")

    splits = {}
    for name in ("train", "validation", "test"):
        splits[name] = pd.read_csv(os.path.join(SPLITS, f"{name}.csv"))
    report["split_sizes"] = {k: int(len(v)) for k, v in splits.items()}

    # --- file existence ---
    missing = {}
    for name, df in splits.items():
        miss = [p for p in df["image_path"] if not os.path.isfile(os.path.join(DATASETS, p.replace("\\", "/")))]
        missing[name] = len(miss)
        if miss:
            problems.append(f"{name}: {len(miss)} missing files, e.g. {miss[:3]}")
    report["missing_files"] = missing

    # --- class consistency ---
    split_classes = set()
    for df in splits.values():
        split_classes |= set(df["class_name"])
    only_in_splits = sorted(split_classes - set(class_map))
    only_in_map = sorted(set(class_map) - split_classes)
    if only_in_splits:
        problems.append(f"classes in splits but not in mapping: {only_in_splits}")
    if only_in_map:
        problems.append(f"classes in mapping but absent from splits: {only_in_map}")
    report["classes_only_in_splits"] = only_in_splits
    report["classes_only_in_mapping"] = only_in_map

    # --- leakage ---
    groups = {n: set(df["leaf_group_id"]) for n, df in splits.items()}
    paths = {n: set(df["image_path"]) for n, df in splits.items()}
    leak = {}
    for a, b in (("train", "validation"), ("train", "test"), ("validation", "test")):
        leak[f"{a}&{b}_leaf_groups"] = len(groups[a] & groups[b])
        leak[f"{a}&{b}_paths"] = len(paths[a] & paths[b])
    report["leakage"] = leak
    if any(v for v in leak.values()):
        problems.append(f"LEAKAGE detected: {leak}")

    # --- per class counts ---
    per_class = {}
    for name, df in splits.items():
        for cls, n in Counter(df["class_name"]).items():
            per_class.setdefault(cls, {})[name] = n
    report["per_class_counts"] = per_class
    for cls, d in per_class.items():
        for s in ("train", "validation", "test"):
            if d.get(s, 0) == 0:
                problems.append(f"class {cls} has 0 images in {s}")

    crops = set()
    for df in splits.values():
        crops |= set(df["crop"])
    report["crops_found"] = sorted(crops)
    if crops != EXPECTED_CROPS:
        problems.append(f"crop set mismatch: extra={sorted(crops-EXPECTED_CROPS)} missing={sorted(EXPECTED_CROPS-crops)}")

    # healthy / disease-only crops
    crop_has_disease = {}
    for cls in class_map:
        crop, disease = cls.split("___")
        crop_has_disease.setdefault(crop, {"healthy": False, "disease": False})
        crop_has_disease[crop]["healthy" if disease.lower() == "healthy" else "disease"] = True
    report["healthy_only_crops"] = sorted(c for c, v in crop_has_disease.items() if not v["disease"])
    report["disease_only_crops"] = sorted(c for c, v in crop_has_disease.items() if not v["healthy"])

    # --- decode check ---
    if args.decode:
        from PIL import Image
        bad = []
        for name, df in splits.items():
            for p in df["image_path"]:
                full = os.path.join(DATASETS, p.replace("\\", "/"))
                try:
                    with Image.open(full) as im:
                        im.verify()
                except Exception as e:  # noqa
                    bad.append((p, str(e)))
        report["undecodable_images"] = len(bad)
        if bad:
            problems.append(f"{len(bad)} undecodable images, e.g. {bad[:3]}")

    # extra folders on disk that are NOT part of the 38-class dataset
    color_dir = os.path.join(DATASETS, "plant_disease_raw", "raw", "color")
    on_disk = sorted(d for d in os.listdir(color_dir) if os.path.isdir(os.path.join(color_dir, d)))
    report["extra_folders_on_disk_not_in_mapping"] = [d for d in on_disk if d not in class_map]

    report["problems"] = problems
    report["status"] = "PASS" if not problems else "FAIL"

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(report, f, indent=2)

    print(json.dumps({k: v for k, v in report.items() if k != "per_class_counts"}, indent=2))
    print(f"\nAudit {report['status']}  ->  {args.out}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
