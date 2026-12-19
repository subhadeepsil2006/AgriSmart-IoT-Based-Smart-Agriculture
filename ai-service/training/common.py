"""
Shared utilities for SmartAgri plant-disease training / evaluation.

Everything here is deterministic given a seed and uses ONLY the leakage-safe
split manifests in datasets/plant_disease_splits/{train,validation,test}.csv.
"""
import json
import os
import random
import time

os.environ.setdefault("KERAS_HOME", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".keras_home")))
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
AI_DIR = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(AI_DIR, ".."))
DATASETS = os.path.join(ROOT, "datasets")
SPLITS = os.path.join(DATASETS, "plant_disease_splits")
CLASS_JSON = os.path.join(AI_DIR, "models", "plant_disease_class_names.json")
MODELS_DIR = os.path.join(AI_DIR, "models")
REPORTS_DIR = os.path.join(ROOT, "reports", "multicrop")
CACHE_DIR = os.path.join(AI_DIR, "training", ".cache")
for _d in (REPORTS_DIR, CACHE_DIR):
    os.makedirs(_d, exist_ok=True)

SEED = 42


def set_seed(seed: int = SEED):
    random.seed(seed)
    np.random.seed(seed)
    import tensorflow as tf
    tf.random.set_seed(seed)


# --------------------------------------------------------------------------- classes
def load_class_map():
    """Authoritative mapping: ai-service/models/plant_disease_class_names.json"""
    with open(CLASS_JSON, "r") as f:
        m = json.load(f)
    names = [None] * len(m)
    for name, idx in m.items():
        names[idx] = name
    assert all(n is not None for n in names), "class ids must be contiguous"
    return names, m


def parse_class(name: str):
    """'Tomato___Early_blight' -> ('Tomato', 'Early blight', is_healthy)"""
    crop_raw, disease_raw = name.split("___")
    crop = crop_raw.replace("_", " ").strip()
    disease = disease_raw.replace("_", " ").strip()
    return crop, disease, disease_raw.lower() == "healthy"


def crop_index_map(class_names):
    """crop name (raw prefix) -> list of class indices ; plus class->crop id."""
    crops = []
    for n in class_names:
        c = n.split("___")[0]
        if c not in crops:
            crops.append(c)
    class_to_crop = np.array([crops.index(n.split("___")[0]) for n in class_names])
    return crops, class_to_crop


# --------------------------------------------------------------------------- data
def load_split(name: str):
    names, cmap = load_class_map()
    df = pd.read_csv(os.path.join(SPLITS, f"{name}.csv"))
    df["abs_path"] = df["image_path"].apply(lambda p: os.path.join(DATASETS, p.replace("\\", "/")))
    df["label"] = df["class_name"].map(cmap)
    assert df["label"].notna().all(), "label not in class mapping"
    df["label"] = df["label"].astype(int)
    return df


def make_dataset(df, img_size=224, batch_size=32, training=False, seed=SEED):
    """
    Returns a tf.data.Dataset of (image float32 in [0,255], label int).
    Models consume RAW [0,255] RGB; preprocessing is inside the model.
    """
    import tensorflow as tf

    paths = df["abs_path"].values.astype(str)
    labels = df["label"].values.astype(np.int32)
    ds = tf.data.Dataset.from_tensor_slices((paths, labels))
    if training:
        ds = ds.shuffle(min(len(df), 8192), seed=seed, reshuffle_each_iteration=True)

    def _load(path, label):
        raw = tf.io.read_file(path)
        img = tf.io.decode_image(raw, channels=3, expand_animations=False)
        img.set_shape([None, None, 3])
        img = tf.image.resize(img, (img_size, img_size), method="bilinear")
        return tf.cast(img, tf.float32), label

    ds = ds.map(_load, num_parallel_calls=tf.data.AUTOTUNE, deterministic=not training)
    ds = ds.batch(batch_size).prefetch(tf.data.AUTOTUNE)
    return ds


# --------------------------------------------------------------------------- metrics
def compute_metrics(y_true, probs, class_names):
    from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix,
                                 f1_score, precision_recall_fscore_support)
    y_pred = probs.argmax(1)
    out = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", labels=range(len(class_names)), zero_division=0)),
        "weighted_f1": float(f1_score(y_true, y_pred, average="weighted", labels=range(len(class_names)), zero_division=0)),
    }
    p, r, f, s = precision_recall_fscore_support(
        y_true, y_pred, labels=range(len(class_names)), zero_division=0)
    out["macro_precision"] = float(p.mean())
    out["macro_recall"] = float(r.mean())
    out["per_class"] = {
        class_names[i]: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i]), "support": int(s[i])}
        for i in range(len(class_names))
    }
    out["confusion_matrix"] = confusion_matrix(y_true, y_pred, labels=range(len(class_names))).tolist()
    return out


def crop_level_metrics(y_true, probs, class_names):
    """Crop identification accuracy using (a) flat argmax and (b) crop-marginal decode."""
    crops, class_to_crop = crop_index_map(class_names)
    true_crop = class_to_crop[y_true]
    flat_pred_cls = probs.argmax(1)
    flat_crop = class_to_crop[flat_pred_cls]
    crop_probs = np.zeros((len(probs), len(crops)))
    for c in range(len(crops)):
        crop_probs[:, c] = probs[:, class_to_crop == c].sum(1)
    marg_crop = crop_probs.argmax(1)
    # hierarchical disease decode: argmax within the marginal crop's classes
    hier_cls = np.empty(len(probs), dtype=int)
    for i in range(len(probs)):
        mask = class_to_crop == marg_crop[i]
        idx = np.where(mask)[0]
        hier_cls[i] = idx[probs[i, idx].argmax()]
    return {
        "crop_accuracy_flat": float((flat_crop == true_crop).mean()),
        "crop_accuracy_marginal": float((marg_crop == true_crop).mean()),
        "class_accuracy_flat": float((flat_pred_cls == y_true).mean()),
        "class_accuracy_hierarchical": float((hier_cls == y_true).mean()),
        "crops": crops,
    }


def save_json(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)


def plot_confusion_matrix(cm, class_names, path, title="Confusion matrix (test)"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cm = np.asarray(cm)
    norm = cm / np.maximum(cm.sum(1, keepdims=True), 1)
    fig, ax = plt.subplots(figsize=(18, 15))
    im = ax.imshow(norm, cmap="Greens", vmin=0, vmax=1)
    ax.set_xticks(range(len(class_names)))
    ax.set_yticks(range(len(class_names)))
    short = [n.replace("___", " | ").replace("_", " ") for n in class_names]
    ax.set_xticklabels(short, rotation=90, fontsize=7)
    ax.set_yticklabels(short, fontsize=7)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    ax.set_title(title + " — row-normalised (cell text = raw count)")
    for i in range(len(class_names)):
        for j in range(len(class_names)):
            if cm[i, j] > 0:
                ax.text(j, i, int(cm[i, j]), ha="center", va="center", fontsize=5,
                        color="white" if norm[i, j] > 0.6 else "black")
    fig.colorbar(im, fraction=0.03)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_history(hist: dict, outdir: str, prefix: str = ""):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    for key, title in (("accuracy", "Accuracy"), ("loss", "Loss")):
        if key not in hist:
            continue
        fig, ax = plt.subplots(figsize=(7, 4.5))
        ax.plot(hist[key], label=f"train {key}")
        if f"val_{key}" in hist:
            ax.plot(hist[f"val_{key}"], label=f"validation {key}")
        ax.set_xlabel("epoch")
        ax.set_ylabel(title)
        ax.set_title(f"{prefix} {title}".strip())
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(os.path.join(outdir, f"{prefix}{key}_curve.png".replace(" ", "_")), dpi=130)
        plt.close(fig)


class Timer:
    def __enter__(self):
        self.t = time.time()
        return self

    def __exit__(self, *a):
        self.dt = time.time() - self.t
