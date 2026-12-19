"""
Evaluate the CURRENTLY DEPLOYED model (ai-service/models/plant_disease_savedmodel)
on the leakage-safe TEST split, so any replacement is compared against a real
measured baseline (nothing is assumed from older reports).

The deployed model was trained with rescale=1/255 and signature input `input_layer`.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *  # noqa
import tensorflow as tf


def main(split="test"):
    names, _ = load_class_map()
    df = load_split(split)
    model = tf.saved_model.load(os.path.join(MODELS_DIR, "plant_disease_savedmodel"))
    infer = model.signatures["serving_default"]
    print("signature inputs:", infer.structured_input_signature)

    ds = make_dataset(df, 224, 64, training=False)
    probs = []
    t0 = time.time()
    for i, (x, _) in enumerate(ds):
        out = infer(input_layer=x / 255.0)["output_0"].numpy()
        probs.append(out)
        if i % 10 == 0:
            print(f"batch {i}  {time.time()-t0:.0f}s", flush=True)
    probs = np.concatenate(probs)
    y = df["label"].values
    m = compute_metrics(y, probs, names)
    m["crop_level"] = crop_level_metrics(y, probs, names)
    m["split"] = split
    m["n_images"] = int(len(df))
    m["eval_seconds"] = time.time() - t0
    save_json(m, os.path.join(REPORTS_DIR, f"baseline_existing_model_{split}.json"))
    plot_confusion_matrix(m["confusion_matrix"], names,
                          os.path.join(REPORTS_DIR, f"baseline_existing_model_confusion_{split}.png"),
                          title=f"BASELINE (existing deployed model) — {split}")
    print({k: v for k, v in m.items() if k in ("accuracy", "macro_f1", "weighted_f1", "macro_precision", "macro_recall", "crop_level")})
    worst = sorted(m["per_class"].items(), key=lambda kv: kv[1]["recall"])[:8]
    print("lowest-recall classes:")
    for k, v in worst:
        print(f"  {k:55s} recall={v['recall']:.3f} precision={v['precision']:.3f} n={v['support']}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "test")
