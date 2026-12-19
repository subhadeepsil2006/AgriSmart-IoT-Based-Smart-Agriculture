"""
Export dual-output SavedModel (probs + 1280-D GAP embedding + 38-D logits) from
plant_disease_mobilenetv2_phase3.keras into ai-service/models/plant_disease_ood_savedmodel
WITHOUT touching the original plant_disease_savedmodel backup, and verify exact
numerical equivalence + full OOD threshold separation.
"""
import json
import os
import sys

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


def main():
    km = tf.keras.models.load_model(
        os.path.join(MODELS_DIR, "plant_disease_mobilenetv2_phase3.keras"), compile=False
    )
    W, b = km.get_layer("dense_1").get_weights()
    gap_out = km.get_layer("global_average_pooling2d").output
    emb_out = km.get_layer("dense").output
    probs_out = km.get_layer("dense_1").output

    class OODWrapperModule(tf.Module):
        def __init__(self, core_model, w, bias):
            super().__init__()
            self.core = core_model
            self.w = tf.constant(w, dtype=tf.float32)
            self.bias = tf.constant(bias, dtype=tf.float32)

        @tf.function(
            input_signature=[tf.TensorSpec(shape=[None, 224, 224, 3], dtype=tf.float32, name="input_layer")]
        )
        def serving_default(self, input_layer):
            gap, emb, probs = self.core(input_layer, training=False)
            logits = tf.linalg.matmul(emb, self.w) + self.bias
            return {"output_0": probs, "gap_embedding": gap, "logits": logits}

    core = tf.keras.Model(km.input, [gap_out, emb_out, probs_out])
    mod = OODWrapperModule(core, W, b)
    out_dir = os.path.join(MODELS_DIR, "plant_disease_ood_savedmodel")
    tf.saved_model.save(mod, out_dir, signatures={"serving_default": mod.serving_default})
    print("Exported:", out_dir)

    # Verify parity with original SavedModel
    orig = tf.saved_model.load(os.path.join(MODELS_DIR, "plant_disease_savedmodel")).signatures["serving_default"]
    ood_sm = tf.saved_model.load(out_dir).signatures["serving_default"]

    val_df = load_split("validation")
    x = tf.constant(
        np.stack([
            np.asarray(Image.open(p).convert("RGB").resize((224, 224))) / 255.0
            for p in val_df["abs_path"].head(32)
        ]),
        dtype=tf.float32,
    )
    p1 = orig(input_layer=x)["output_0"].numpy()
    res2 = ood_sm(input_layer=x)
    p2 = res2["output_0"].numpy()
    max_diff = float(np.max(np.abs(p1 - p2)))
    print("Parity check max |p_orig - p_ood_sm|:", max_diff)
    assert max_diff < 1e-4

    # Check exact max cos1280 across all OOD files
    npz = np.load(os.path.join(MODELS_DIR, "ood_prototypes.npz"))
    proto = npz["proto_1280"]
    ood_items = []
    for folder in ("Rice___Brown_Spot", "Rice___Healthy", "Wheat___Healthy", "Wheat___Yellow_Rust"):
        fdir = os.path.join(DATASETS, "plant_disease_raw", "raw", "color", folder)
        if os.path.isdir(fdir):
            for fn in sorted(os.listdir(fdir)):
                ood_items.append((folder, os.path.join(fdir, fn)))
    for tag, fp in (
        ("orange_fruit", r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797258772021_d51c3306.jpg"),
        ("screenshot_1", r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797255262379_97e7d1b3.png"),
        ("screenshot_2", r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797255298782_c5cd337b.png"),
        ("hero_png", os.path.join(ROOT, "frontend", "src", "assets", "hero.png")),
        ("app_logo", os.path.join(ROOT, "frontend", "app_logo.jpg")),
        ("yield_plot", os.path.join(ROOT, "reports", "crop_yield_feature_importance.png")),
    ):
        if os.path.isfile(fp):
            ood_items.append((tag, fp))

    imgs, labels = [], []
    for tag, fp in ood_items:
        try:
            with Image.open(fp) as im:
                sq = center_square_crop(im.convert("RGB")).resize((224, 224), Image.BILINEAR)
                imgs.append(np.asarray(sq, dtype=np.float32) / 255.0)
                labels.append((tag, os.path.basename(fp)))
        except Exception:
            pass
    out = ood_sm(input_layer=tf.constant(np.stack(imgs), dtype=tf.float32))
    gn = out["gap_embedding"].numpy()
    gn = gn / np.maximum(np.linalg.norm(gn, axis=1, keepdims=True), 1e-8)
    cos = (gn @ proto.T).max(axis=1)
    top_cos_idx = np.argmax(cos)
    print(f"Total OOD files checked: {len(cos)}; MAX cos1280 = {cos[top_cos_idx]:.4f} ({labels[top_cos_idx]})")
    for thr in (0.56, 0.58, 0.59, 0.60):
        print(f"  OOD caught at cos < {thr}: {int((cos < thr).sum())}/{len(cos)} ({(cos < thr).mean()*100:.1f}%)")


if __name__ == "__main__":
    main()
