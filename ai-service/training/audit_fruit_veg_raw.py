"""
Audit extracted Fruit & Vegetable Disease (Healthy vs Rotten) dataset:
- Discovers all image folders on disk and any README/LICENSE files
- Verifies full image decoding with Pillow (identifies corrupted/truncated files)
- Computes SHA-256 exact byte hash + 64-bit dHash perceptual hash
- Quantifies class balance, dimensions, exact duplicates, and cross-class duplicates
- Writes reports/fruit_veg/raw_audit.json and per-image inventory CSV
"""
import collections
import concurrent.futures
import hashlib
import json
import os
import time

import numpy as np
import pandas as pd
from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
AI_DIR = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(AI_DIR, ".."))
DATASETS = os.path.join(ROOT, "datasets")
RAW_DIR = os.path.join(DATASETS, "fruit_veg_raw")
META_JSON = os.path.join(DATASETS, "fruit_veg_kaggle_metadata.json")
OUT_DIR = os.path.join(ROOT, "reports", "fruit_veg")
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def compute_dhash(img: Image.Image) -> str:
    gray = img.convert("L").resize((9, 8), Image.BILINEAR)
    arr = np.asarray(gray, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = diff.flatten()
    val = 0
    for b in bits:
        val = (val << 1) | int(b)
    return f"{val:016x}"


def inspect_one(item):
    class_folder, full_path, rel_path = item
    try:
        file_size = os.path.getsize(full_path)
        with open(full_path, "rb") as f:
            raw = f.read()
        sha256 = hashlib.sha256(raw).hexdigest()
        with Image.open(full_path) as im:
            fmt = (im.format or "").upper()
            im.verify()
        with Image.open(full_path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            w, h = im.size
            dhash = compute_dhash(im)
        return {
            "ok": True,
            "class_folder": class_folder,
            "rel_path": rel_path.replace("\\", "/"),
            "file_size": file_size,
            "format": fmt,
            "width": w,
            "height": h,
            "sha256": sha256,
            "dhash": dhash,
            "error": None,
        }
    except Exception as e:
        return {
            "ok": False,
            "class_folder": class_folder,
            "rel_path": rel_path.replace("\\", "/"),
            "file_size": os.path.getsize(full_path) if os.path.exists(full_path) else 0,
            "format": None,
            "width": 0,
            "height": 0,
            "sha256": None,
            "dhash": None,
            "error": repr(e),
        }


def main():
    t0 = time.time()
    os.makedirs(OUT_DIR, exist_ok=True)
    if not os.path.isdir(RAW_DIR):
        raise FileNotFoundError(f"Missing extracted directory: {RAW_DIR}")

    non_image_files = []
    class_dirs = {}
    for root_dir, dirs, files in os.walk(RAW_DIR):
        img_files = [fn for fn in files if os.path.splitext(fn)[1].lower() in IMG_EXTS]
        other_files = [fn for fn in files if os.path.splitext(fn)[1].lower() not in IMG_EXTS]
        for fn in other_files:
            non_image_files.append(os.path.relpath(os.path.join(root_dir, fn), DATASETS).replace("\\", "/"))
        if img_files:
            cname = os.path.basename(root_dir)
            class_dirs.setdefault(cname, [])
            for fn in sorted(img_files):
                full = os.path.join(root_dir, fn)
                rel = os.path.relpath(full, DATASETS)
                class_dirs[cname].append((cname, full, rel))

    items = [x for cname in sorted(class_dirs) for x in class_dirs[cname]]
    print(f"[Audit] Found {len(class_dirs)} class folders and {len(items)} image files.", flush=True)

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for i, res in enumerate(pool.map(inspect_one, items, chunksize=64), 1):
            results.append(res)
            if i % 5000 == 0 or i == len(items):
                print(f"[Audit] Verified {i}/{len(items)} images...", flush=True)

    df = pd.DataFrame(results)
    df.to_csv(os.path.join(OUT_DIR, "raw_inventory.csv"), index=False)

    valid_df = df[df["ok"]].copy()
    bad_df = df[~df["ok"]].copy()

    # Exact SHA-256 duplicates
    sha_counts = valid_df["sha256"].value_counts()
    dup_sha_rows = int((sha_counts > 1).sum())
    dup_sha_extra_images = int((sha_counts - 1).clip(lower=0).sum())

    # Cross-class SHA-256 duplicates (same exact image in >1 class folder)
    cross_class_sha = valid_df.groupby("sha256")["class_folder"].nunique()
    cross_class_sha_count = int((cross_class_sha > 1).sum())

    # Exact dHash collisions
    dhash_counts = valid_df["dhash"].value_counts()
    dup_dhash_extra = int((dhash_counts - 1).clip(lower=0).sum())

    # License metadata check
    license_info = {}
    if os.path.isfile(META_JSON):
        with open(META_JSON, "r", encoding="utf-8") as f:
            meta = json.load(f)
        license_info = {
            "source": "https://www.kaggle.com/dsv/8463025",
            "kaggle_ref": meta.get("ref"),
            "title": meta.get("title"),
            "owner": meta.get("ownerName"),
            "license": meta.get("licenseName"),
            "last_updated": meta.get("lastUpdated"),
            "usability_rating": meta.get("usabilityRating"),
        }

    per_class = []
    for cname in sorted(class_dirs):
        sub = valid_df[valid_df["class_folder"] == cname]
        bsub = bad_df[bad_df["class_folder"] == cname]
        per_class.append({
            "class_folder": cname,
            "total_files": len(class_dirs[cname]),
            "valid_images": int(len(sub)),
            "corrupted_images": int(len(bsub)),
            "unique_sha256": int(sub["sha256"].nunique()),
            "unique_dhash": int(sub["dhash"].nunique()),
            "min_width": int(sub["width"].min()) if len(sub) else 0,
            "min_height": int(sub["height"].min()) if len(sub) else 0,
        })

    audit = {
        "elapsed_seconds": round(time.time() - t0, 2),
        "license_metadata": license_info,
        "non_image_files": non_image_files,
        "num_class_folders": len(class_dirs),
        "class_folders": sorted(class_dirs.keys()),
        "total_files": int(len(df)),
        "valid_images": int(len(valid_df)),
        "corrupted_images": int(len(bad_df)),
        "corrupted_samples": bad_df[["class_folder", "rel_path", "error"]].head(20).to_dict("records"),
        "exact_sha256_duplicate_groups": dup_sha_rows,
        "exact_sha256_redundant_copies": dup_sha_extra_images,
        "cross_class_sha256_conflicts": cross_class_sha_count,
        "exact_dhash_redundant_copies": dup_dhash_extra,
        "formats": valid_df["format"].value_counts().to_dict(),
        "per_class": per_class,
    }
    audit_path = os.path.join(OUT_DIR, "raw_audit.json")
    with open(audit_path, "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2)
    print(json.dumps({k: v for k, v in audit.items() if k != "per_class"}, indent=2))
    print(f"[Audit] Full table written -> {audit_path}")


if __name__ == "__main__":
    main()
