"""
SmartAgri Fruit & Vegetable Detector (MobileNetV2 transfer model, Healthy vs Rotten).

Pipeline:
  bytes -> decode_image -> quality gate (without foliage-green bias)
        -> center-square crop -> 224x224 RGB [-1, 1] -> produce_ood_savedmodel
        -> cos1280 OOD rejection (leaves, non-produce, unsupported produce)
        -> Stage 1: Produce Category identification (sum Healthy + Rotten probs)
        -> Stage 2: Healthy vs Rotten classification within that produce category
        -> ok | produce_only | uncertain | rejected

IMPORTANT: This model classifies general visual Healthy/Fresh vs. Rotten condition ONLY.
It never invents biological pathogen/disease names.
"""
import json
import os
from typing import Optional

import numpy as np
from PIL import Image

from image_quality import (
    apply_verification_note,
    assess_quality,
    build_diagnostics,
    center_square_crop,
    decode_image,
    DEFAULT_THRESHOLDS,
)

_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_INFO_PATH = os.path.join(_HERE, "data", "produce_info.json")
DEFAULT_THRESH_PATH = os.path.join(_HERE, "models", "produce_thresholds.json")
DEFAULT_PROTOTYPES_PATH = os.path.join(_HERE, "models", "produce_ood_prototypes.npz")

UNCERTAIN_MESSAGE = (
    "Unable to identify this fruit or vegetable reliably. "
    "Please upload a clearer close-up photo of a supported produce item."
)
OOD_MESSAGE = (
    "Unable to identify this item as a supported fruit or vegetable. "
    "Leaves, non-food objects, or unsupported produce are outside this detector."
)
PRODUCE_ONLY_MESSAGE = (
    "The produce item was identified, but Fresh/Healthy vs. Rotten condition could not be "
    "determined reliably. Please capture a clearer, well-lit close-up."
)

DEFAULT_DECISION = {"conf_min": 0.60, "margin_min": 0.15, "produce_min": 0.70, "ood_cos_min": 0.54}


class ProducePredictor:
    def __init__(
        self,
        model_path: str,
        class_names_path: str,
        info_path: str = DEFAULT_INFO_PATH,
        thresholds_path: str = DEFAULT_THRESH_PATH,
        prototypes_path: str = DEFAULT_PROTOTYPES_PATH,
    ):
        self.model_path = model_path
        self.class_names_path = class_names_path
        self.info_path = info_path
        self.thresholds_path = thresholds_path
        self.prototypes_path = prototypes_path
        self._model = None
        self._infer_fn = None
        self._class_names = []
        self._info = {}
        self._produces = []
        self._class_to_produce = None
        self._proto_1280 = None
        self.decision = dict(DEFAULT_DECISION)
        self.quality_thresholds = dict(DEFAULT_THRESHOLDS)
        self._is_loaded = False

    def load(self):
        if self._is_loaded:
            return
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(f"Produce model not found: {self.model_path}")
        if not os.path.exists(self.class_names_path):
            raise FileNotFoundError(f"Produce class names not found: {self.class_names_path}")

        import tensorflow as tf
        try:
            tf.config.threading.set_intra_op_parallelism_threads(1)
            tf.config.threading.set_inter_op_parallelism_threads(1)
        except RuntimeError:
            pass

        with open(self.class_names_path, "r", encoding="utf-8") as f:
            class_dict = json.load(f)
        names = [None] * len(class_dict)
        for name, idx in class_dict.items():
            names[idx] = name
        if any(n is None for n in names):
            raise ValueError("produce class id mapping is not contiguous")
        self._class_names = names

        produces = []
        for n in names:
            p = n.split("__")[0]
            if p not in produces:
                produces.append(p)
        self._produces = produces
        self._class_to_produce = np.array([produces.index(n.split("__")[0]) for n in names])

        if os.path.exists(self.info_path):
            with open(self.info_path, "r", encoding="utf-8") as f:
                self._info = json.load(f)

        if os.path.exists(self.thresholds_path):
            with open(self.thresholds_path, "r", encoding="utf-8") as f:
                t = json.load(f)
            self.decision.update({k: t[k] for k in DEFAULT_DECISION if k in t})
            self.quality_thresholds.update(t.get("quality", {}))

        if os.path.exists(self.prototypes_path):
            npz = np.load(self.prototypes_path)
            if "proto_1280" in npz:
                self._proto_1280 = np.asarray(npz["proto_1280"], dtype=np.float32)

        self._model = tf.saved_model.load(self.model_path)
        self._infer_fn = self._model.signatures["serving_default"]
        out_dim = int(self._infer_fn.structured_outputs["output_0"].shape[-1])
        if out_dim != len(names):
            raise ValueError(f"produce model outputs {out_dim} classes, mapping has {len(names)}")
        self._is_loaded = True
        print(
            f"[ProducePredictor] loaded model, {len(names)} classes, {len(produces)} categories, "
            f"thresholds={self.decision}"
        )

    @property
    def class_names(self):
        return self._class_names

    @property
    def supported_produces(self):
        meta = self._info.get("produces", {})
        return [
            {
                "key": k,
                "display": meta.get(k, {}).get("display", "Bell Pepper" if k == "Bellpepper" else k),
                "limitation": meta.get(k, {}).get("limitation"),
            }
            for k in self._produces
        ]

    def parse_class_name(self, class_name: str) -> dict:
        parts = class_name.split("__")
        raw_p = parts[0]
        display = self._info.get("produces", {}).get(raw_p, {}).get(
            "display", "Bell Pepper" if raw_p == "Bellpepper" else raw_p
        )
        raw_cond = parts[1] if len(parts) > 1 else "Unknown"
        is_healthy = raw_cond.lower() == "healthy"
        return {
            "produce_key": raw_p,
            "produce": display,
            "condition": "Healthy" if is_healthy else "Rotten",
            "is_healthy": is_healthy,
        }

    def resolve_produce_key(self, produce_input: Optional[str]) -> Optional[str]:
        if not produce_input:
            return None
        norm = produce_input.strip().lower().replace("_", " ")
        if not norm or norm in {"auto", "all", "none"}:
            return None
        meta = self._info.get("produces", {})
        for k in self._produces:
            display = meta.get(k, {}).get("display", k).lower()
            if norm in {k.lower(), display, k.lower().replace("pepper", " pepper")}:
                return k
        return "__unsupported__"

    def preprocess(self, img: Image.Image) -> np.ndarray:
        rgb = img if img.mode == "RGB" else img.convert("RGB")
        sq = center_square_crop(rgb).resize((224, 224), Image.BILINEAR)
        arr = np.asarray(sq, dtype=np.float32)
        return ((arr / 127.5) - 1.0)[None, ...]

    def predict_with_features(self, img: Image.Image) -> tuple[np.ndarray, Optional[float]]:
        import tensorflow as tf
        self.load()
        x = tf.constant(self.preprocess(img), dtype=tf.float32)
        outputs = self._infer_fn(input_layer=x)
        probs = outputs["output_0"].numpy()[0]
        ood_cos = None
        if self._proto_1280 is not None and "gap_embedding" in outputs:
            gap = outputs["gap_embedding"].numpy()[0]
            norm = float(np.linalg.norm(gap))
            if norm > 1e-8:
                ood_cos = float((gap / norm @ self._proto_1280.T).max())
        return probs, ood_cos

    def _class_entry(self, idx: int, prob: float) -> dict:
        name = self._class_names[idx]
        parsed = self.parse_class_name(name)
        return {
            "predicted_class": name,
            "produce_key": parsed["produce_key"],
            "produce": parsed["produce"],
            "crop_key": parsed["produce_key"],
            "crop": parsed["produce"],
            "condition": parsed["condition"],
            "disease": parsed["condition"],
            "is_healthy": parsed["is_healthy"],
            "confidence": round(float(prob) * 100.0, 2),
        }

    def decide(
        self,
        probs: np.ndarray,
        expected_produce: Optional[str] = None,
        ood_cos_sim: Optional[float] = None,
    ) -> dict:
        t = self.decision
        probs = np.asarray(probs, dtype=np.float64)
        n_prod = len(self._produces)
        prod_probs = np.array([probs[self._class_to_produce == c].sum() for c in range(n_prod)])
        prod_idx = int(prod_probs.argmax())
        prod_conf = float(prod_probs[prod_idx])

        in_prod = np.where(self._class_to_produce == prod_idx)[0]
        order = in_prod[np.argsort(-probs[in_prod])]
        best = int(order[0])
        p1 = float(probs[best])
        p2 = float(probs[order[1]]) if len(order) > 1 else 0.0

        prod_key = self._produces[prod_idx]
        prod_display = self._info.get("produces", {}).get(prod_key, {}).get(
            "display", "Bell Pepper" if prod_key == "Bellpepper" else prod_key
        )
        alternatives = [self._class_entry(int(i), probs[i]) for i in order[:2]]

        expected_key = self.resolve_produce_key(expected_produce)
        verification = None
        supported_list = ", ".join(p["display"] for p in self.supported_produces)
        if expected_key == "__unsupported__":
            verification = {
                "expected_crop": expected_produce,
                "supported": False,
                "matches_prediction": False,
                "note": f"'{expected_produce}' is not among the supported fruit and vegetable categories.",
            }
        elif expected_key is not None:
            exp_idx = self._produces.index(expected_key)
            exp_display = self._info.get("produces", {}).get(expected_key, {}).get("display", expected_key)
            verification = {
                "expected_crop": exp_display,
                "expected_crop_key": expected_key,
                "expected_crop_confidence": round(float(prod_probs[exp_idx]) * 100.0, 2),
                "supported": True,
                "matches_prediction": expected_key == prod_key and prod_conf >= t["produce_min"],
            }

        base = {
            "detection_mode": "produce",
            "produce_key": prod_key,
            "produce": prod_display,
            "produce_confidence": round(prod_conf * 100.0, 2),
            "crop_key": prod_key,
            "crop": prod_display,
            "crop_confidence": round(prod_conf * 100.0, 2),
            "disclaimer": self._info.get("disclaimer"),
            "thresholds": {k: t[k] for k in DEFAULT_DECISION},
            **({"ood_similarity": round(float(ood_cos_sim), 4)} if ood_cos_sim is not None else {}),
            **({"crop_verification": verification} if verification else {}),
        }

        if expected_key == "__unsupported__":
            msg = f"'{expected_produce}' is not supported. Supported produce: {supported_list}."
            return {
                **base,
                "status": "uncertain",
                "reason_code": "unsupported_produce",
                "message": msg,
                "produce": None,
                "produce_key": None,
                "crop": None,
                "crop_key": None,
                "predicted_class": None,
                "condition": None,
                "disease": None,
                "is_healthy": False,
                "confidence": round(float(probs.max()) * 100.0, 2),
                "top_3": [],
                "diagnostics": build_diagnostics(
                    mode="produce",
                    status="uncertain",
                    reason_code="unsupported_produce",
                    message=msg,
                    ood_similarity=ood_cos_sim,
                    ood_threshold=t.get("ood_cos_min"),
                    category_confidence=prod_conf * 100.0,
                    category_threshold=t["produce_min"],
                ),
            }

        if ood_cos_sim is not None and ood_cos_sim < t.get("ood_cos_min", 0.52):
            apply_verification_note(
                verification,
                uncertain=True,
                predicted_label=prod_display,
                predicted_conf_pct=prod_conf * 100.0,
                min_threshold_pct=t["produce_min"] * 100.0,
                item_word="produce",
            )
            ood_min = t.get("ood_cos_min", 0.52)
            diag_msg = (
                f"{OOD_MESSAGE} (Visual similarity {ood_cos_sim:.2f} is below the {ood_min:.2f} in-domain gate.)"
            )
            return {
                **base,
                "status": "uncertain",
                "reason_code": "out_of_distribution",
                "message": OOD_MESSAGE,
                "produce": None,
                "produce_key": None,
                "crop": None,
                "crop_key": None,
                "predicted_class": None,
                "condition": None,
                "disease": None,
                "is_healthy": False,
                "confidence": round(float(probs.max()) * 100.0, 2),
                "top_3": [],
                "diagnostics": build_diagnostics(
                    mode="produce",
                    status="uncertain",
                    reason_code="out_of_distribution",
                    message=diag_msg,
                    ood_similarity=ood_cos_sim,
                    ood_threshold=ood_min,
                    category_confidence=prod_conf * 100.0,
                    category_threshold=t["produce_min"],
                ),
            }

        if prod_conf < t["produce_min"]:
            apply_verification_note(
                verification,
                uncertain=True,
                predicted_label=prod_display,
                predicted_conf_pct=prod_conf * 100.0,
                min_threshold_pct=t["produce_min"] * 100.0,
                item_word="produce",
            )
            diag_msg = (
                f"{UNCERTAIN_MESSAGE} (Top produce category confidence {round(prod_conf * 100.0, 1)}% is below "
                f"the {round(t['produce_min'] * 100.0)}% requirement, so no produce category was assigned.)"
            )
            return {
                **base,
                "status": "uncertain",
                "reason_code": "low_produce_confidence",
                "message": UNCERTAIN_MESSAGE,
                "produce": None,
                "produce_key": None,
                "crop": None,
                "crop_key": None,
                "predicted_class": None,
                "condition": None,
                "disease": None,
                "is_healthy": False,
                "confidence": round(float(probs.max()) * 100.0, 2),
                "best_guess_crop": prod_display,
                "best_guess_confidence": round(float(probs.max()) * 100.0, 2),
                "top_3": [],
                "diagnostics": build_diagnostics(
                    mode="produce",
                    status="uncertain",
                    reason_code="low_produce_confidence",
                    message=diag_msg,
                    ood_similarity=ood_cos_sim,
                    ood_threshold=t.get("ood_cos_min"),
                    category_confidence=prod_conf * 100.0,
                    category_threshold=t["produce_min"],
                ),
            }

        if p1 < t["conf_min"] or (len(order) > 1 and (p1 - p2) < t["margin_min"]):
            apply_verification_note(
                verification,
                uncertain=False,
                predicted_label=prod_display,
                predicted_conf_pct=prod_conf * 100.0,
                min_threshold_pct=t["produce_min"] * 100.0,
                item_word="produce",
            )
            diag_msg = (
                f"Identified as {prod_display} ({round(prod_conf * 100.0, 1)}%), but Healthy vs. Rotten scores are "
                f"too close or low ({round(p1 * 100.0, 1)}% vs {round(p2 * 100.0, 1)}%)."
            )
            return {
                **base,
                "status": "produce_only",
                "reason_code": "low_condition_confidence",
                "message": PRODUCE_ONLY_MESSAGE,
                "predicted_class": None,
                "condition": "Uncertain",
                "disease": "Uncertain",
                "is_healthy": False,
                "confidence": round(p1 * 100.0, 2),
                "top_3": alternatives,
                "candidates": alternatives,
                "limitation": self._info.get("produces", {}).get(prod_key, {}).get("limitation"),
                "diagnostics": build_diagnostics(
                    mode="produce",
                    status="produce_only",
                    reason_code="low_condition_confidence",
                    message=diag_msg,
                    ood_similarity=ood_cos_sim,
                    ood_threshold=t.get("ood_cos_min"),
                    category_confidence=prod_conf * 100.0,
                    category_threshold=t["produce_min"],
                    condition_confidence=p1 * 100.0,
                    condition_threshold=t["conf_min"],
                ),
            }

        entry = self._class_entry(best, p1)
        info = self._info.get("classes", {}).get(self._class_names[best], {})
        message = self._info.get("healthy_message") if entry["is_healthy"] else info.get("summary")
        apply_verification_note(
            verification,
            uncertain=False,
            predicted_label=prod_display,
            predicted_conf_pct=prod_conf * 100.0,
            min_threshold_pct=t["produce_min"] * 100.0,
            item_word="produce",
        )

        return {
            **base,
            **entry,
            "status": "ok",
            "reason_code": None,
            "message": message,
            "top_3": alternatives,
            "info": info,
            "limitation": info.get("limitation"),
            "diagnostics": build_diagnostics(
                mode="produce",
                status="ok",
                reason_code=None,
                message=f"Confirmed {prod_display} ({entry['condition']}) at {round(p1 * 100.0, 1)}% confidence.",
                ood_similarity=ood_cos_sim,
                ood_threshold=t.get("ood_cos_min"),
                category_confidence=prod_conf * 100.0,
                category_threshold=t["produce_min"],
                condition_confidence=p1 * 100.0,
                condition_threshold=t["conf_min"],
            ),
        }

    def analyze(self, image_bytes: bytes, expected_produce: Optional[str] = None) -> dict:
        img, rep = decode_image(image_bytes)
        if not rep.ok:
            err = ValueError(rep.message)
            err.reason_code = rep.reason_code
            raise err

        q = assess_quality(img, self.quality_thresholds, require_foliage_warning=False)
        quality = {**rep.metrics, **q.metrics, "warnings": q.warnings}
        if not q.ok:
            return {
                "detection_mode": "produce",
                "status": "rejected",
                "reason_code": q.reason_code,
                "message": q.message,
                "produce": None,
                "produce_key": None,
                "crop": None,
                "crop_key": None,
                "predicted_class": None,
                "condition": None,
                "disease": None,
                "is_healthy": False,
                "confidence": 0.0,
                "top_3": [],
                "quality": quality,
                "diagnostics": build_diagnostics(
                    mode="produce",
                    status="rejected",
                    reason_code=q.reason_code,
                    message=q.message,
                ),
            }

        probs, ood_cos = self.predict_with_features(img)
        out = self.decide(probs, expected_produce=expected_produce, ood_cos_sim=ood_cos)
        out["quality"] = quality
        return out
