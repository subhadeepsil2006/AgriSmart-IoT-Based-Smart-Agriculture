"""
SmartAgri plant disease predictor (MobileNetV2, 38 PlantVillage classes / 14 crops).

Pipeline:
  bytes -> validate/decode -> quality gate (size, blur, exposure)
        -> centre-square crop -> 224x224 RGB /255 -> MobileNetV2 SavedModel
        -> crop decision (sum of class probabilities per crop)
        -> disease decision restricted to that crop (crop/disease can never disagree)
        -> confidence gates -> ok | crop_only | uncertain | rejected

The model was trained with rescale=1/255 on 224x224 RGB (see train_phase3_targeted.py);
preprocessing here matches that exactly. Class order comes ONLY from
models/plant_disease_class_names.json. Thresholds come from
models/inference_thresholds.json (calibrated on validation split), with safe defaults.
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
DEFAULT_INFO_PATH = os.path.join(_HERE, "data", "disease_info.json")
DEFAULT_THRESH_PATH = os.path.join(_HERE, "models", "inference_thresholds.json")
DEFAULT_PROTOTYPES_PATH = os.path.join(_HERE, "models", "ood_prototypes.npz")

UNCERTAIN_MESSAGE = "Unable to identify this plant reliably. Please upload a clearer image."
OOD_MESSAGE = (
    "Unable to identify this plant reliably. The photo does not closely match any of the 14 "
    "supported crop leaf categories — please upload a clear close-up of a supported crop leaf."
)
CROP_ONLY_MESSAGE = (
    "The crop was identified, but the disease could not be determined reliably. "
    "Please upload a clearer close-up of a single affected leaf."
)

DEFAULT_DECISION = {"conf_min": 0.65, "margin_min": 0.15, "crop_min": 0.75, "ood_cos_min": 0.58}


class PlantDiseasePredictor:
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
        self._crops = []
        self._class_to_crop = None
        self._proto_1280 = None
        self.decision = dict(DEFAULT_DECISION)
        self.quality_thresholds = dict(DEFAULT_THRESHOLDS)
        self._is_loaded = False

    # ------------------------------------------------------------------ loading
    def load(self):
        if self._is_loaded:
            return
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(f"Model file not found: {self.model_path}")
        if not os.path.exists(self.class_names_path):
            raise FileNotFoundError(f"Class names file not found: {self.class_names_path}")

        import tensorflow as tf  # lazy import to keep startup fast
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
            raise ValueError("class id mapping is not contiguous")
        self._class_names = names

        crops = []
        for n in names:
            c = n.split("___")[0]
            if c not in crops:
                crops.append(c)
        self._crops = crops
        self._class_to_crop = np.array([crops.index(n.split("___")[0]) for n in names])

        if os.path.exists(self.info_path):
            with open(self.info_path, "r", encoding="utf-8") as f:
                self._info = json.load(f)
            missing = [n for n in names if n not in self._info.get("classes", {})]
            if missing:
                raise ValueError(f"disease_info.json is missing classes: {missing}")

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
            raise ValueError(f"model outputs {out_dim} classes but mapping has {len(names)}")
        self._is_loaded = True
        print(
            f"[PlantDiseasePredictor] loaded model, {len(names)} classes, {len(crops)} crops, "
            f"thresholds={self.decision}"
        )

    # ------------------------------------------------------------------ helpers
    @property
    def class_names(self):
        return self._class_names

    @property
    def supported_crops(self):
        crops_meta = self._info.get("crops", {})
        return [
            {
                "key": k,
                "display": crops_meta.get(k, {}).get("display", k.replace("_", " ")),
                "limitation": crops_meta.get(k, {}).get("limitation"),
            }
            for k in self._crops
        ]

    def parse_class_name(self, class_name: str) -> dict:
        parts = class_name.split("___")
        crop = parts[0].replace("_", " ").strip()
        disease_raw = parts[1] if len(parts) > 1 else "Unknown"
        return {
            "crop": crop,
            "disease": disease_raw.replace("_", " ").strip(),
            "is_healthy": "healthy" in disease_raw.lower(),
        }

    def resolve_crop_key(self, crop_input: Optional[str]) -> Optional[str]:
        """Normalizes an optional user-supplied crop string to a known crop key, or None."""
        if not crop_input:
            return None
        norm = crop_input.strip().lower()
        if not norm or norm in {"auto", "all", "none"}:
            return None
        crops_meta = self._info.get("crops", {})
        for k in self._crops:
            display = crops_meta.get(k, {}).get("display", k.replace("_", " ")).lower()
            simplified = k.split("_(")[0].replace(",", "").replace("_", " ").strip().lower()
            if norm in {k.lower(), display, simplified}:
                return k
        return "__unsupported__"

    def preprocess(self, img: Image.Image) -> np.ndarray:
        rgb = img if img.mode == "RGB" else img.convert("RGB")
        sq = center_square_crop(rgb).resize((224, 224), Image.BILINEAR)
        return (np.asarray(sq, dtype=np.float32) / 255.0)[None, ...]

    def predict_probs(self, img: Image.Image) -> np.ndarray:
        probs, _ = self.predict_with_features(img)
        return probs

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
        crop_key = name.split("___")[0]
        info = self._info.get("classes", {}).get(name, {})
        parsed = self.parse_class_name(name)
        return {
            "predicted_class": name,
            "crop_key": crop_key,
            "crop": info.get("crop", parsed["crop"]),
            "disease": info.get("disease", parsed["disease"]),
            "is_healthy": parsed["is_healthy"],
            "confidence": round(float(prob) * 100.0, 2),
        }

    # ------------------------------------------------------------------ decision
    def decide(
        self,
        probs: np.ndarray,
        expected_crop: Optional[str] = None,
        ood_cos_sim: Optional[float] = None,
    ) -> dict:
        """
        Pure decision function on a 38-class probability vector + optional OOD cosine score.
        Stage 1: OOD embedding similarity check (rejects non-leaf / Rice / Wheat / unrelated objects).
        Stage 2: Crop identification by summing probabilities per crop.
        Stage 3: Disease classification restricted strictly to classes belonging to that crop.
        """
        t = self.decision
        probs = np.asarray(probs, dtype=np.float64)
        n_crops = len(self._crops)
        crop_probs = np.array([probs[self._class_to_crop == c].sum() for c in range(n_crops)])
        crop_idx = int(crop_probs.argmax())
        crop_conf = float(crop_probs[crop_idx])

        in_crop = np.where(self._class_to_crop == crop_idx)[0]
        order = in_crop[np.argsort(-probs[in_crop])]
        best = int(order[0])
        p1 = float(probs[best])
        p2 = float(probs[order[1]]) if len(order) > 1 else 0.0

        crop_key = self._crops[crop_idx]
        crop_display = self._info.get("crops", {}).get(crop_key, {}).get("display", crop_key.replace("_", " "))
        alternatives = [self._class_entry(int(i), probs[i]) for i in order[:3]]

        expected_key = self.resolve_crop_key(expected_crop)
        verification = None
        if expected_key == "__unsupported__":
            verification = {
                "expected_crop": expected_crop,
                "supported": False,
                "matches_prediction": False,
                "note": f"'{expected_crop}' is not among the 14 supported PlantVillage crops.",
            }
        elif expected_key is not None:
            exp_idx = self._crops.index(expected_key)
            exp_display = self._info.get("crops", {}).get(expected_key, {}).get("display", expected_key)
            verification = {
                "expected_crop": exp_display,
                "expected_crop_key": expected_key,
                "expected_crop_confidence": round(float(crop_probs[exp_idx]) * 100.0, 2),
                "supported": True,
                "matches_prediction": expected_key == crop_key and crop_conf >= t["crop_min"],
            }

        base = {
            "crop_key": crop_key,
            "crop": crop_display,
            "crop_confidence": round(crop_conf * 100.0, 2),
            "disclaimer": self._info.get("disclaimer"),
            "thresholds": {k: t[k] for k in DEFAULT_DECISION},
            **({"ood_similarity": round(float(ood_cos_sim), 4)} if ood_cos_sim is not None else {}),
            **({"crop_verification": verification} if verification else {}),
        }

        if expected_key == "__unsupported__":
            msg = (
                f"'{expected_crop}' is not supported by the current model. "
                "Supported crops: Apple, Blueberry, Cherry, Corn, Grape, Orange, Peach, "
                "Bell Pepper, Potato, Raspberry, Soybean, Squash, Strawberry, Tomato."
            )
            return {
                **base,
                "status": "uncertain",
                "reason_code": "unsupported_crop",
                "message": msg,
                "crop": None,
                "crop_key": None,
                "predicted_class": None,
                "disease": None,
                "is_healthy": False,
                "confidence": round(float(probs.max()) * 100.0, 2),
                "top_3": [],
                "diagnostics": build_diagnostics(
                    mode="leaf",
                    status="uncertain",
                    reason_code="unsupported_crop",
                    message=msg,
                    ood_similarity=ood_cos_sim,
                    ood_threshold=t.get("ood_cos_min"),
                    category_confidence=crop_conf * 100.0,
                    category_threshold=t["crop_min"],
                ),
            }

        if ood_cos_sim is not None and ood_cos_sim < t.get("ood_cos_min", 0.58):
            apply_verification_note(
                verification,
                uncertain=True,
                predicted_label=crop_display,
                predicted_conf_pct=crop_conf * 100.0,
                min_threshold_pct=t["crop_min"] * 100.0,
                item_word="crop",
            )
            ood_min = t.get("ood_cos_min", 0.58)
            diag_msg = (
                f"{OOD_MESSAGE} (Visual similarity {ood_cos_sim:.2f} is below the {ood_min:.2f} in-domain gate.)"
            )
            return {
                **base,
                "status": "uncertain",
                "reason_code": "out_of_distribution",
                "message": OOD_MESSAGE,
                "crop": None,
                "crop_key": None,
                "predicted_class": None,
                "disease": None,
                "is_healthy": False,
                "confidence": round(float(probs.max()) * 100.0, 2),
                "top_3": [],
                "diagnostics": build_diagnostics(
                    mode="leaf",
                    status="uncertain",
                    reason_code="out_of_distribution",
                    message=diag_msg,
                    ood_similarity=ood_cos_sim,
                    ood_threshold=ood_min,
                    category_confidence=crop_conf * 100.0,
                    category_threshold=t["crop_min"],
                ),
            }

        if crop_conf < t["crop_min"]:
            apply_verification_note(
                verification,
                uncertain=True,
                predicted_label=crop_display,
                predicted_conf_pct=crop_conf * 100.0,
                min_threshold_pct=t["crop_min"] * 100.0,
                item_word="crop",
            )
            diag_msg = (
                f"{UNCERTAIN_MESSAGE} (Crop confidence {round(crop_conf * 100.0, 1)}% is below the "
                f"{round(t['crop_min'] * 100.0)}% threshold.)"
            )
            return {
                **base,
                "status": "uncertain",
                "reason_code": "low_crop_confidence",
                "message": UNCERTAIN_MESSAGE,
                "crop": None,
                "crop_key": None,
                "predicted_class": None,
                "disease": None,
                "is_healthy": False,
                "confidence": round(float(probs.max()) * 100.0, 2),
                "best_guess_crop": crop_display,
                "best_guess_confidence": round(float(probs.max()) * 100.0, 2),
                "top_3": [],
                "diagnostics": build_diagnostics(
                    mode="leaf",
                    status="uncertain",
                    reason_code="low_crop_confidence",
                    message=diag_msg,
                    ood_similarity=ood_cos_sim,
                    ood_threshold=t.get("ood_cos_min"),
                    category_confidence=crop_conf * 100.0,
                    category_threshold=t["crop_min"],
                ),
            }

        if p1 < t["conf_min"] or (len(order) > 1 and (p1 - p2) < t["margin_min"]):
            apply_verification_note(
                verification,
                uncertain=False,
                predicted_label=crop_display,
                predicted_conf_pct=crop_conf * 100.0,
                min_threshold_pct=t["crop_min"] * 100.0,
                item_word="crop",
            )
            diag_msg = (
                f"Identified crop {crop_display} ({round(crop_conf * 100.0, 1)}%), but disease evidence is split "
                f"({round(p1 * 100.0, 1)}% vs {round(p2 * 100.0, 1)}%)."
            )
            return {
                **base,
                "status": "crop_only",
                "reason_code": "low_disease_confidence",
                "message": CROP_ONLY_MESSAGE,
                "predicted_class": None,
                "disease": "Uncertain",
                "is_healthy": False,
                "confidence": round(p1 * 100.0, 2),
                "top_3": alternatives,
                "candidates": alternatives,
                "limitation": self._info.get("crops", {}).get(crop_key, {}).get("limitation"),
                "diagnostics": build_diagnostics(
                    mode="leaf",
                    status="crop_only",
                    reason_code="low_disease_confidence",
                    message=diag_msg,
                    ood_similarity=ood_cos_sim,
                    ood_threshold=t.get("ood_cos_min"),
                    category_confidence=crop_conf * 100.0,
                    category_threshold=t["crop_min"],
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
            predicted_label=crop_display,
            predicted_conf_pct=crop_conf * 100.0,
            min_threshold_pct=t["crop_min"] * 100.0,
            item_word="crop",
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
                mode="leaf",
                status="ok",
                reason_code=None,
                message=f"Confirmed {crop_display} ({entry['disease']}) at {round(p1 * 100.0, 1)}% confidence.",
                ood_similarity=ood_cos_sim,
                ood_threshold=t.get("ood_cos_min"),
                category_confidence=crop_conf * 100.0,
                category_threshold=t["crop_min"],
                condition_confidence=p1 * 100.0,
                condition_threshold=t["conf_min"],
            ),
        }

    # ------------------------------------------------------------------ public API
    def analyze(self, image_bytes: bytes, expected_crop: Optional[str] = None) -> dict:
        """Full pipeline: decode -> quality gate -> inference -> hierarchical crop/disease decision."""
        img, rep = decode_image(image_bytes)
        if not rep.ok:
            err = ValueError(rep.message)
            err.reason_code = rep.reason_code
            raise err

        q = assess_quality(img, self.quality_thresholds)
        quality = {**rep.metrics, **q.metrics, "warnings": q.warnings}
        if not q.ok:
            return {
                "status": "rejected",
                "reason_code": q.reason_code,
                "message": q.message,
                "crop": None,
                "crop_key": None,
                "predicted_class": None,
                "disease": None,
                "is_healthy": False,
                "confidence": 0.0,
                "top_3": [],
                "quality": quality,
                "diagnostics": build_diagnostics(
                    mode="leaf",
                    status="rejected",
                    reason_code=q.reason_code,
                    message=q.message,
                ),
            }

        probs, ood_cos = self.predict_with_features(img)
        out = self.decide(probs, expected_crop=expected_crop, ood_cos_sim=ood_cos)
        out["quality"] = quality
        return out

    def predict(self, image_bytes: bytes, expected_crop: Optional[str] = None) -> dict:
        """Backward-compatible entry point."""
        return self.analyze(image_bytes, expected_crop=expected_crop)
