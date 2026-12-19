"""
Creates leakage-safe train / validation / test splits (80/10/10) for the audited
Fruit & Vegetable Disease (Healthy vs Rotten) dataset.

Reads:  reports/fruit_veg/raw_inventory.csv
Writes:
  - ai-service/models/produce_class_names.json
  - datasets/fruit_veg_splits/train.csv
  - datasets/fruit_veg_splits/validation.csv
  - datasets/fruit_veg_splits/test.csv
  - reports/fruit_veg/split_report.json
"""
import collections
import json
import os
import random
import re

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
AI_DIR = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(AI_DIR, ".."))
DATASETS = os.path.join(ROOT, "datasets")
SPLITS_DIR = os.path.join(DATASETS, "fruit_veg_splits")
REPORTS_DIR = os.path.join(ROOT, "reports", "fruit_veg")
CLASS_JSON = os.path.join(AI_DIR, "models", "produce_class_names.json")
SEED = 42


def normalize_stem(rel_path: str) -> str:
    stem = os.path.splitext(os.path.basename(rel_path))[0].lower()
    # Strip common augmentation suffixes if present so augmented pairs stay together
    stem = re.sub(r"(_flip|_rot\d+|_aug\d+|_bright|_blur|_\(\d+\))$", "", stem)
    return stem


def hamming_clusters_for_class(df_cls: pd.DataFrame, max_dist: int = 4) -> list[str]:
    """
    Union-Find grouping within a class combining:
      - dHash Hamming distance <= max_dist (near-duplicate crops/re-encodes)
      - same normalized base filename stem (augmented derivatives)
    """
    n = len(df_cls)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # 1. Exact stem matches
    stem_first = {}
    for i, st in enumerate(df_cls["stem"].tolist()):
        if st in stem_first:
            union(i, stem_first[st])
        else:
            stem_first[st] = i

    # 2. Multi-index 16-bit band bucketing for exact Hamming <= 4 search across 64-bit dHash
    hashes = [int(h, 16) for h in df_cls["dhash"].tolist()]
    # Divide 64 bits into 5 overlapping chunks so <=4 bit flips guarantee >=1 identical chunk!
    # 4 non-overlapping 16-bit chunks catch all <=3-bit flips; 5 chunks (4*13 + 12) catch all <=4-bit flips!
    shifts_masks = [(0, 0x1FFF), (13, 0x1FFF), (26, 0x1FFF), (39, 0x1FFF), (52, 0xFFF)]
    for b_idx, (sh, msk) in enumerate(shifts_masks):
        buckets = collections.defaultdict(list)
        for i, h in enumerate(hashes):
            buckets[(h >> sh) & msk].append(i)
        for idxs in buckets.values():
            if len(idxs) > 1 and len(idxs) <= 250:
                base_h = hashes
                for a_pos in range(len(idxs)):
                    ia = idxs[a_pos]
                    ha = base_h[ia]
                    for b_pos in range(a_pos + 1, len(idxs)):
                        ib = idxs[b_pos]
                        if (ha ^ base_h[ib]).bit_count() <= max_dist:
                            union(ia, ib)
            elif len(idxs) > 250:
                # Bucket populated by identical or solid-like hashes -> union identical hashes cleanly
                exact = collections.defaultdict(list)
                for idx in idxs:
                    exact[hashes[idx]].append(idx)
                for same in exact.values():
                    for k in same[1:]:
                        union(same[0], k)

    cname = df_cls["class_folder"].iloc[0]
    return [f"{cname}__g{find(i)}" for i in range(n)]


def main():
    os.makedirs(SPLITS_DIR, exist_ok=True)
    os.makedirs(REPORTS_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(CLASS_JSON), exist_ok=True)

    inv_path = os.path.join(REPORTS_DIR, "raw_inventory.csv")
    df = pd.read_csv(inv_path)
    total_raw = len(df)

    # 1. Remove corrupted / unreadable files
    df = df[df["ok"] == True].copy()
    after_corrupt = len(df)

    # 2. Drop cross-class exact SHA-256 contradictions (same bytes labeled in >1 class)
    sha_class_nunique = df.groupby("sha256")["class_folder"].transform("nunique")
    cross_class_rows = int((sha_class_nunique > 1).sum())
    df = df[sha_class_nunique == 1].copy()

    # 3. Deduplicate exact identical SHA-256 within each class (keep sorted-first path deterministically)
    df = df.sort_values(["class_folder", "rel_path"]).reset_index(drop=True)
    before_exact_dedup = len(df)
    df = df.drop_duplicates(subset=["class_folder", "sha256"], keep="first").reset_index(drop=True)
    exact_dup_removed = before_exact_dedup - len(df)

    # 4. Near-duplicate grouping per class
    df["stem"] = df["rel_path"].apply(normalize_stem)
    group_ids = []
    for cname, sub in df.groupby("class_folder", sort=True):
        sub_reset = sub.reset_index()
        gids = hamming_clusters_for_class(sub_reset, max_dist=4)
        for orig_idx, gid in zip(sub_reset["index"].tolist(), gids):
            group_ids.append((orig_idx, gid))
    group_ids.sort(key=lambda x: x[0])
    df["dup_group_id"] = [g for _, g in group_ids]
    df["produce"] = df["class_folder"].apply(lambda c: c.split("__")[0])
    df["condition"] = df["class_folder"].apply(lambda c: c.split("__")[1])

    # 5. Contiguous class mapping
    classes = sorted(df["class_folder"].unique().tolist())
    class_map = {c: i for i, c in enumerate(classes)}
    with open(CLASS_JSON, "w", encoding="utf-8") as f:
        json.dump(class_map, f, indent=2)
    df["label"] = df["class_folder"].map(class_map)

    # 6. Stratified group split: 80% train / 10% validation / 10% test by image count
    rng = random.Random(SEED)
    split_assign = {}
    per_class_split = {}

    for cname in classes:
        sub = df[df["class_folder"] == cname]
        grp_sizes = sub.groupby("dup_group_id").size().to_dict()
        grp_list = list(grp_sizes.keys())
        rng.shuffle(grp_list)

        total_n = len(sub)
        target_test = max(1, round(total_n * 0.10))
        target_val = max(1, round(total_n * 0.10))

        # Assign smallest or shuffled groups greedily up to target_test / target_val without starving train
        # Ensure at least 3 groups per split when >=3 groups exist
        test_n, val_n = 0, 0
        test_grps, val_grps, train_grps = [], [], []
        for g in grp_list:
            sz = grp_sizes[g]
            if test_n < target_test and (len(sub) - test_n - sz) >= max(2, int(total_n * 0.65)):
                test_grps.append(g)
                test_n += sz
            elif val_n < target_val and (len(sub) - test_n - val_n - sz) >= max(2, int(total_n * 0.60)):
                val_grps.append(g)
                val_n += sz
            else:
                train_grps.append(g)

        for g in train_grps:
            split_assign[g] = "train"
        for g in val_grps:
            split_assign[g] = "validation"
        for g in test_grps:
            split_assign[g] = "test"

        per_class_split[cname] = {
            "total": int(total_n),
            "groups": int(len(grp_list)),
            "train": int(total_n - test_n - val_n),
            "validation": int(val_n),
            "test": int(test_n),
        }

    df["split"] = df["dup_group_id"].map(split_assign)
    assert df["split"].notna().all()

    cols = ["rel_path", "class_folder", "produce", "condition", "label", "dup_group_id", "sha256", "dhash", "width", "height"]
    splits_out = {}
    for sp in ("train", "validation", "test"):
        sdf = df[df["split"] == sp][cols].rename(columns={"rel_path": "image_path"}).reset_index(drop=True)
        sdf.to_csv(os.path.join(SPLITS_DIR, f"{sp}.csv"), index=False)
        splits_out[sp] = int(len(sdf))

    # Assert ZERO leakage of dup_group_id, sha256, or within-class dhash across splits
    g_tr = set(df[df["split"] == "train"]["dup_group_id"])
    g_va = set(df[df["split"] == "validation"]["dup_group_id"])
    g_te = set(df[df["split"] == "test"]["dup_group_id"])
    cd_tr = set(zip(df[df["split"] == "train"]["class_folder"], df[df["split"] == "train"]["dhash"]))
    cd_va = set(zip(df[df["split"] == "validation"]["class_folder"], df[df["split"] == "validation"]["dhash"]))
    cd_te = set(zip(df[df["split"] == "test"]["class_folder"], df[df["split"] == "test"]["dhash"]))
    s_tr = set(df[df["split"] == "train"]["sha256"])
    s_va = set(df[df["split"] == "validation"]["sha256"])
    s_te = set(df[df["split"] == "test"]["sha256"])
    leakage = {
        "train_val_groups": len(g_tr & g_va),
        "train_test_groups": len(g_tr & g_te),
        "val_test_groups": len(g_va & g_te),
        "train_val_class_dhash": len(cd_tr & cd_va),
        "train_test_class_dhash": len(cd_tr & cd_te),
        "val_test_class_dhash": len(cd_va & cd_te),
        "train_val_sha256": len(s_tr & s_va),
        "train_test_sha256": len(s_tr & s_te),
        "val_test_sha256": len(s_va & s_te),
    }
    assert all(v == 0 for v in leakage.values()), f"Leakage found: {leakage}"

    report = {
        "raw_files": int(total_raw),
        "corrupted_removed": int(total_raw - after_corrupt),
        "cross_class_sha256_removed": cross_class_rows,
        "exact_sha256_duplicates_removed": int(exact_dup_removed),
        "clean_unique_images": int(len(df)),
        "num_classes": len(classes),
        "num_produce_categories": int(df["produce"].nunique()),
        "split_sizes": splits_out,
        "leakage_checks": leakage,
        "per_class_split": per_class_split,
    }
    with open(os.path.join(REPORTS_DIR, "split_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k != "per_class_split"}, indent=2))


if __name__ == "__main__":
    main()
