"""
Evaluate and calibrate training-free OOD detection signals using the existing
Phase 3 MobileNetV2 model (NO retraining).

First checks numerical equivalence between plant_disease_mobilenetv2_phase3.keras
and plant_disease_savedmodel on a validation sample, then computes:
  - max_prob (baseline softmax)
  - max_logit & energy (pre-softmax logits of dense_1)
  - max cosine similarity & min Euclidean/Mahalanobis distance to 38 class centroids
    in both 1280-D GAP space and 256-D dense space.

Compares all 5,474 validation images (ID) against:
  - Rice & Wheat leaf photos (unsupported crops on disk)
  - Non-leaf images (orange fruit photo, app UI assets, screenshots, plots, noise)
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import tensorflow as tf
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
AI_DIR = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(AI_DIR, ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, AI_DIR)

from common import *  # noqa
from image_quality import center_square_crop


def l2_norm(x, axis=-1, eps=1e-8):
    return x / np.maximum(np.linalg.norm(x, axis=axis, keepdims=True), eps)


def main():
    t0 = time.time()
    names, cmap = load_class_map()

    km = tf.keras.models.load_model(os.path.join(MODELS_DIR, "plant_disease_mobilenetv2_phase3.keras"), compile=False)
    sm = tf.saved_model.load(os.path.join(MODELS_DIR, "plant_disease_savedmodel"))
    infer_sm = sm.signatures["serving_default"]

    # Build a single multi-output Keras model extracting:
    #   gap (1280-D), emb256 (256-D), probs (38-D)
    # Plus get dense_1 W, b to compute exact pre-softmax logits = emb256 @ W + b (Wait: check dropout=False)
    gap_layer = km.get_layer("global_average_pooling2d").output
    dense_layer = km.get_layer("dense").output
    probs_layer = km.get_layer("dense_1").output
    probe_model = tf.keras.Model(inputs=km.input, outputs=[gap_layer, dense_layer, probs_layer])
    W, b = km.get_layer("dense_1").get_weights()  # (256, 38), (38,)

    # Verify numerical equivalence with SavedModel
    val_df = load_split("validation")
    ds_check = make_dataset(val_df.head(64), 224, 64, training=False)
    for x, _ in ds_check:
        p_sm = infer_sm(input_layer=x / 255.0)["output_0"].numpy()
        _, emb, p_km = probe_model(x / 255.0, training=False)
        p_km = p_km.numpy()
        logits_manual = emb.numpy() @ W + b
        p_from_logits = tf.nn.softmax(logits_manual, axis=-1).numpy()
        print("SavedModel vs Keras max diff:", float(np.max(np.abs(p_sm - p_km))))
        print("Keras probs vs manual logits softmax max diff:", float(np.max(np.abs(p_km - p_from_logits))))
        break

    # Extract embeddings + logits for all 5,474 validation images (or train sample + all val)
    # Wait: compute class centroids on TRAIN (150 per class max -> ~5,500 images, fast ~2 min!) so validation remains unbiased!
    tr_df = load_split("train")
    tr_sample = tr_df.groupby("label", group_keys=False).head(150).reset_index(drop=True)
    print(f"Computing 38 class centroids on {len(tr_sample)} train images...", flush=True)
    ds_tr = make_dataset(tr_sample, 224, 64, training=False)
    tr_gaps, tr_embs = [], []
    for x, _ in ds_tr:
        g, e, _ = probe_model(x / 255.0, training=False)
        tr_gaps.append(g.numpy().astype(np.float32))
        tr_embs.append(e.numpy().astype(np.float32))
    tr_gaps = np.concatenate(tr_gaps)
    tr_embs = np.concatenate(tr_embs)
    y_tr = tr_sample["label"].values

    # Class prototypes (L2-normalized mean per class)
    proto_1280 = np.zeros((len(names), tr_gaps.shape[1]), dtype=np.float32)
    proto_256 = np.zeros((len(names), tr_embs.shape[1]), dtype=np.float32)
    for c in range(len(names)):
        mask = y_tr == c
        proto_1280[c] = l2_norm(l2_norm(tr_gaps[mask]).mean(axis=0))
        proto_256[c] = l2_norm(l2_norm(tr_embs[mask]).mean(axis=0))

    # Also compute Mahalanobis precision matrix on 256-D or 1280-D (shrunk covariance)
    # Compute within-class residuals in 256-D
    class_means_256 = np.array([tr_embs[y_tr == c].mean(axis=0) for c in range(len(names))], dtype=np.float32)
    res_256 = tr_embs - class_means_256[y_tr]
    cov_256 = np.cov(res_256, rowvar=False) + 1e-2 * np.eye(tr_embs.shape[1], dtype=np.float32)
    prec_256 = np.linalg.inv(cov_256).astype(np.float32)

    class_means_1280 = np.array([tr_gaps[y_tr == c].mean(axis=0) for c in range(len(names))], dtype=np.float32)
    res_1280 = tr_gaps - class_means_1280[y_tr]
    cov_1280 = np.cov(res_1280, rowvar=False) + 0.05 * np.eye(tr_gaps.shape[1], dtype=np.float32)
    prec_1280 = np.linalg.inv(cov_1280).astype(np.float32)

    def score_batch(gaps, embs, probs):
        logits = embs @ W + b
        max_logit = logits.max(axis=1)
        # LogSumExp energy (higher = more in-distribution)
        lse = np.log(np.exp(logits - max_logit[:, None]).sum(axis=1)) + max_logit
        cos1280 = (l2_norm(gaps) @ proto_1280.T).max(axis=1)
        cos256 = (l2_norm(embs) @ proto_256.T).max(axis=1)
        # Mahalanobis distance to nearest class mean (256-D)
        # d^2(x, mu_c) = (x - mu_c)^T P (x - mu_c)
        # Efficiently: x^T P x - 2 x^T (P mu_c) + mu_c^T P mu_c
        Pmu = prec_256 @ class_means_256.T  # (256, 38)
        muPmu = np.sum(class_means_256.T * Pmu, axis=0)  # (38,)
        xPx = np.sum((embs @ prec_256) * embs, axis=1)  # (N,)
        d2_256 = xPx[:, None] - 2.0 * (embs @ Pmu) + muPmu[None, :]
        maha_256 = np.sqrt(np.maximum(d2_256.min(axis=1), 0.0))

        Pmu1 = prec_1280 @ class_means_1280.T
        muPmu1 = np.sum(class_means_1280.T * Pmu1, axis=0)
        xPx1 = np.sum((gaps @ prec_1280) * gaps, axis=1)
        d2_1280 = xPx1[:, None] - 2.0 * (gaps @ Pmu1) + muPmu1[None, :]
        maha_1280 = np.sqrt(np.maximum(d2_1280.min(axis=1), 0.0))

        return {
            "max_prob": probs.max(axis=1),
            "max_logit": max_logit,
            "energy": lse,
            "cos1280": cos1280,
            "cos256": cos256,
            "maha256": maha_256,
            "maha1280": maha_1280,
        }

    # Evaluate on VALIDATION split (5,474 images)
    print(f"Scoring {len(val_df)} validation images...", flush=True)
    ds_va = make_dataset(val_df, 224, 64, training=False)
    va_gaps, va_embs, va_probs = [], [], []
    for x, _ in ds_va:
        g, e, p = probe_model(x / 255.0, training=False)
        va_gaps.append(g.numpy())
        va_embs.append(e.numpy())
        va_probs.append(p.numpy())
    va_gaps = np.concatenate(va_gaps)
    va_embs = np.concatenate(va_embs)
    va_probs = np.concatenate(va_probs)
    id_scores = score_batch(va_gaps, va_embs, va_probs)

    # Collect OOD samples
    ood_items = []
    # 1. All Rice & Wheat images
    for folder in ("Rice___Brown_Spot", "Rice___Healthy", "Wheat___Healthy", "Wheat___Yellow_Rust"):
        fdir = os.path.join(DATASETS, "plant_disease_raw", "raw", "color", folder)
        if os.path.isdir(fdir):
            for fn in sorted(os.listdir(fdir)):
                ood_items.append((folder, os.path.join(fdir, fn)))

    # 2. Non-leaf real images in repo & uploaded screenshots/fruit
    extra_non_leaf = [
        ("orange_fruit", r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797258772021_d51c3306.jpg"),
        ("screenshot_1", r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797255262379_97e7d1b3.png"),
        ("screenshot_2", r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797255298782_c5cd337b.png"),
        ("hero_png", os.path.join(ROOT, "frontend", "src", "assets", "hero.png")),
        ("app_logo", os.path.join(ROOT, "frontend", "app_logo.jpg")),
        ("yield_plot", os.path.join(ROOT, "reports", "crop_yield_feature_importance.png")),
    ]
    for tag, fp in extra_non_leaf:
        if os.path.isfile(fp):
            ood_items.append((tag, fp))

    ood_imgs, ood_meta = [], []
    for tag, fp in ood_items:
        try:
            with Image.open(fp) as im:
                im_sq = center_square_crop(im.convert("RGB")).resize((224, 224), Image.BILINEAR)
                ood_imgs.append(np.asarray(im_sq, dtype=np.float32) / 255.0)
                ood_meta.append((tag, os.path.basename(fp)))
        except Exception:
            pass

    # Add 3 synthetic non-plant images (noise, checkerboard, sky-blue)
    rng = np.random.default_rng(42)
    ood_imgs.append(rng.uniform(0, 1, (224, 224, 3)).astype(np.float32))
    ood_meta.append(("synthetic_noise", "noise"))
    grad = np.tile(np.linspace(0, 1, 224, dtype=np.float32)[None, :, None], (224, 1, 3))
    ood_imgs.append(grad)
    ood_meta.append(("synthetic_gradient", "grad"))

    x_ood = tf.constant(np.stack(ood_imgs), dtype=tf.float32)
    og, oe, op = probe_model(x_ood, training=False)
    ood_scores = score_batch(og.numpy(), oe.numpy(), op.numpy())

    # Print quantiles and AUROC for each OOD signal
    from sklearn.metrics import roc_auc_score
    summary = {}
    for metric, higher_is_id in (
        ("max_prob", True),
        ("max_logit", True),
        ("energy", True),
        ("cos1280", True),
        ("cos256", True),
        ("maha256", False),
        ("maha1280", False),
    ):
        v_id = id_scores[metric]
        v_ood = ood_scores[metric]
        y_bin = np.concatenate([np.ones(len(v_id)), np.zeros(len(v_ood))])
        scores_auc = np.concatenate([v_id, v_ood]) * (1 if higher_is_id else -1)
        auc = float(roc_auc_score(y_bin, scores_auc))

        # Check at 95% ID TPR (i.e. keep 95% of validation leaves!) how much OOD is rejected
        if higher_is_id:
            thr95 = float(np.percentile(v_id, 5))
            ood_caught_95 = float((v_ood < thr95).mean())
            thr98 = float(np.percentile(v_id, 2))
            ood_caught_98 = float((v_ood < thr98).mean())
        else:
            thr95 = float(np.percentile(v_id, 95))
            ood_caught_95 = float((v_ood > thr95).mean())
            thr98 = float(np.percentile(v_id, 98))
            ood_caught_98 = float((v_ood > thr98).mean())

        summary[metric] = {
            "auroc": round(auc, 4),
            "id_p01": round(float(np.percentile(v_id, 1)), 4),
            "id_p05": round(float(np.percentile(v_id, 5)), 4),
            "id_median": round(float(np.percentile(v_id, 50)), 4),
            "id_p95": round(float(np.percentile(v_id, 95)), 4),
            "id_p99": round(float(np.percentile(v_id, 99)), 4),
            "ood_median": round(float(np.percentile(v_ood, 50)), 4),
            "thr_at_95pct_id_keep": round(thr95, 4),
            "ood_caught_at_95pct_id_keep": round(ood_caught_95, 4),
            "thr_at_98pct_id_keep": round(thr98, 4),
            "ood_caught_at_98pct_id_keep": round(ood_caught_98, 4),
        }

    print(json.dumps(summary, indent=2))
    # Print orange_fruit & non-leaf specifics
    print("\nSpecific OOD probes:")
    for i, (tag, fn) in enumerate(ood_meta):
        if not tag.startswith(("Rice", "Wheat")) or i % 10 == 0:
            print(
                f"  {tag:20s} prob={ood_scores['max_prob'][i]:.3f} logit={ood_scores['max_logit'][i]:.2f} "
                f"energy={ood_scores['energy'][i]:.2f} cos1280={ood_scores['cos1280'][i]:.3f} "
                f"maha1280={ood_scores['maha1280'][i]:.1f} top={names[int(op.numpy()[i].argmax())]}"
            )

    # Save prototypes for runtime if beneficial
    np.savez_compressed(
        os.path.join(MODELS_DIR, "ood_prototypes.npz"),
        proto_1280=proto_1280,
        proto_256=proto_256,
        class_means_1280=class_means_1280,
        prec_1280=prec_1280,
        class_means_256=class_means_256,
        prec_256=prec_256,
        W=W,
        b=b,
    )
    save_json({"elapsed_seconds": round(time.time() - t0, 1), "summary": summary},
              os.path.join(REPORTS_DIR, "ood_benchmark.json"))


if __name__ == "__main__":
    main()
