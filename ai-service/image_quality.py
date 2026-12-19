"""
Image quality validation for the SmartAgri AI service (numpy + Pillow only,
so it runs on the slim Render image without OpenCV).

Each check returns a reason code that the API / frontend map to a message.
Thresholds are calibrated on PlantVillage validation images (see
training/calibrate_thresholds.py -> reports/multicrop/calibration.json).
"""
from dataclasses import dataclass, field
from io import BytesIO
from typing import Optional

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_BYTES = 12 * 1024 * 1024          # 12 MB upload cap
MAX_PIXELS = 50_000_000               # decompression-bomb guard (~7000x7000)
DECODE_MAX_SIDE = 640                 # bound decoded RGB bitmap size (inference uses 224, quality uses 256)
MIN_SIDE = 96                         # px, below this we refuse
WARN_SIDE = 160

# Calibrated defaults (overridden by calibration.json when present)
DEFAULT_THRESHOLDS = {
    "blur_laplacian_var_min": 4.0,    # calibrated so real smooth/diseased PV leaves pass (>=4.5) while blur/solid fail
    "dark_mean_max": 6.0,             # calibrated so dark Tomato Late Blight leaves pass (>=8.2) while pitch-black fail
    "bright_saturated_frac_max": 0.45,
}


@dataclass
class QualityReport:
    ok: bool
    reason_code: Optional[str] = None
    message: Optional[str] = None
    metrics: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)


MESSAGES = {
    "empty_file": "The uploaded file is empty.",
    "file_too_large": "The image is too large. Please upload an image under 12 MB.",
    "invalid_image": "This file is not a valid image. Please upload a JPG, PNG or WEBP photo.",
    "unsupported_format": "Unsupported image format. Please upload a JPG, PNG or WEBP photo.",
    "too_many_pixels": "The image dimensions are too large to process. Please upload a smaller photo.",
    "too_small": "The image resolution is too low. Please capture a larger, closer photo of the leaf.",
    "too_blurry": "The image is too blurry. Please hold the camera steady and retake a sharp, close-up photo of the leaf.",
    "too_dark": "The image is too dark. Please retake the photo in better lighting.",
    "overexposed": "The image is overexposed. Please retake the photo away from direct glare.",
}


def laplacian_variance(gray: np.ndarray) -> float:
    g = gray.astype(np.float32)
    lap = (-4.0 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:])
    return float(lap.var())


def decode_image(data: bytes):
    """Validate + decode raw bytes with bounded resolution. Returns (PIL.Image RGB or None, QualityReport)."""
    if not data:
        return None, QualityReport(False, "empty_file", MESSAGES["empty_file"])
    if len(data) > MAX_BYTES:
        return None, QualityReport(False, "file_too_large", MESSAGES["file_too_large"])
    try:
        with Image.open(BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            w, h = img.size
            if fmt not in ALLOWED_FORMATS:
                return None, QualityReport(False, "unsupported_format", MESSAGES["unsupported_format"], {"format": fmt})
            if w * h > MAX_PIXELS:
                return None, QualityReport(False, "too_many_pixels", MESSAGES["too_many_pixels"], {"width": w, "height": h})
            short = max(1, min(w, h))
            max_side = max(DECODE_MAX_SIDE, int(round(WARN_SIDE * max(w, h) / short))) if short >= WARN_SIDE else DECODE_MAX_SIDE
            if fmt == "JPEG" and max(w, h) > max_side:
                img.draft("RGB", (max_side, max_side))
            transposed = ImageOps.exif_transpose(img)
            if max(transposed.size) > max_side:
                transposed.thumbnail((max_side, max_side), Image.Resampling.BILINEAR)
            rgb = transposed if transposed.mode == "RGB" else transposed.convert("RGB")
            rgb.load()
            out = rgb.copy()
            return out, QualityReport(
                True,
                metrics={"format": fmt, "original_width": w, "original_height": h, "width": out.size[0], "height": out.size[1]},
            )
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        return None, QualityReport(False, "invalid_image", MESSAGES["invalid_image"])
    except Exception:
        return None, QualityReport(False, "invalid_image", MESSAGES["invalid_image"])


def assess_quality(
    img: Image.Image,
    thresholds: Optional[dict] = None,
    require_foliage_warning: bool = True,
) -> QualityReport:
    t = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    w, h = img.size
    metrics = {"width": w, "height": h}
    warnings = []

    if min(w, h) < MIN_SIDE:
        return QualityReport(False, "too_small", MESSAGES["too_small"], metrics)
    if min(w, h) < WARN_SIDE:
        warnings.append("low_resolution")

    # work on a 256px (long side) copy so metrics are resolution-independent
    scale = 256.0 / max(w, h)
    small = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.BILINEAR) if scale < 1 else img
    arr = np.asarray(small, dtype=np.float32)
    gray = arr @ np.array([0.299, 0.587, 0.114], dtype=np.float32)

    lap = laplacian_variance(gray)
    mean_lum = float(gray.mean())
    sat_frac = float((arr.min(axis=2) >= 250).mean())

    # vegetation-ish pixel fraction (diagnostic: green dominant OR warm leaf tones)
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    green = (g > r * 1.03) & (g > b * 1.10)
    metrics.update({
        "laplacian_variance": round(lap, 2),
        "mean_luminance": round(mean_lum, 1),
        "saturated_fraction": round(sat_frac, 3),
        "green_fraction": round(float(green.mean()), 3),
    })

    if mean_lum < t["dark_mean_max"]:
        return QualityReport(False, "too_dark", MESSAGES["too_dark"], metrics)
    if sat_frac > t["bright_saturated_frac_max"]:
        return QualityReport(False, "overexposed", MESSAGES["overexposed"], metrics)
    if lap < t["blur_laplacian_var_min"]:
        return QualityReport(False, "too_blurry", MESSAGES["too_blurry"], metrics)
    if mean_lum < 22.0:
        warnings.append("low_light")
    if lap < 20.0:
        warnings.append("soft_focus")
    if require_foliage_warning and float(green.mean()) < 0.03:
        warnings.append("low_foliage_signal")
    return QualityReport(True, metrics=metrics, warnings=warnings)


def center_square_crop(img: Image.Image) -> Image.Image:
    """Training images are square leaf close-ups; avoid aspect-ratio distortion from phone photos."""
    w, h = img.size
    s = min(w, h)
    left, top = (w - s) // 2, (h - s) // 2
    return img.crop((left, top, left + s, top + s))


def build_diagnostics(
    *,
    mode: str,
    status: str,
    reason_code: Optional[str],
    message: str,
    ood_similarity: Optional[float] = None,
    ood_threshold: Optional[float] = None,
    category_confidence: Optional[float] = None,
    category_threshold: Optional[float] = None,
    condition_confidence: Optional[float] = None,
    condition_threshold: Optional[float] = None,
) -> dict:
    """Structured explanation of classification or rejection outcome across Leaf and Produce predictors."""
    item_word = "produce item" if mode == "produce" else "crop leaf"
    domain_word = "14 supported produce categories" if mode == "produce" else "14 supported crop species"
    ood_passed = (
        bool(ood_similarity >= ood_threshold)
        if (ood_similarity is not None and ood_threshold is not None)
        else None
    )

    if status == "rejected":
        cause = "poor_image_quality"
        cause_label = "Poor Image Quality"
        next_step = f"Capture a sharp, well-lit close-up of a single {item_word} and avoid blur, darkness, or glare."
    elif reason_code in {"unsupported_produce", "unsupported_crop"}:
        cause = reason_code
        cause_label = "Unsupported Category Selected"
        next_step = f"Switch selector to Auto-detect or upload one of the {domain_word}."
    elif reason_code == "out_of_distribution":
        cause = "out_of_distribution"
        cause_label = "Out-of-Distribution / Unrecognized Subject"
        next_step = (
            f"Verify the subject is among the {domain_word} and retake a tight single-item close-up "
            "against a simple, contrasting surface."
        )
    elif reason_code in {"low_produce_confidence", "low_crop_confidence"}:
        cause = "low_confidence"
        cause_label = "Low Identification Confidence"
        next_step = (
            f"Fill more of the frame with the single {item_word} in bright, even lighting on a plain surface."
        )
    elif reason_code in {"low_condition_confidence", "low_disease_confidence"}:
        cause = reason_code
        cause_label = "Condition Uncertain" if mode == "produce" else "Disease Uncertain"
        next_step = f"Photograph the affected area closer under steady, clear lighting."
    else:
        cause = "confirmed"
        cause_label = "High-Confidence Match"
        next_step = "Inspect guidance below; remember AI visual checks do not replace lab verification."

    return {
        "cause": cause,
        "cause_label": cause_label,
        "explanation": message,
        "next_step": next_step,
        "quality_ok": status != "rejected",
        **({"ood_passed": ood_passed} if ood_passed is not None else {}),
        **({"ood_similarity": round(float(ood_similarity), 4)} if ood_similarity is not None else {}),
        **({"ood_threshold": round(float(ood_threshold), 4)} if ood_threshold is not None else {}),
        **({"category_confidence": round(float(category_confidence), 2)} if category_confidence is not None else {}),
        **({"category_threshold": round(float(category_threshold) * 100.0, 1)} if category_threshold is not None else {}),
        **({"condition_confidence": round(float(condition_confidence), 2)} if condition_confidence is not None else {}),
        **({"condition_threshold": round(float(condition_threshold) * 100.0, 1)} if condition_threshold is not None else {}),
    }


def apply_verification_note(
    verification: Optional[dict],
    *,
    uncertain: bool,
    predicted_label: str,
    predicted_conf_pct: float,
    min_threshold_pct: float,
    item_word: str,
) -> None:
    """Populate user-facing crop_verification note across uncertain, partial, and confirmed paths."""
    if not verification or not verification.get("supported") or verification.get("matches_prediction"):
        return
    if uncertain:
        verification["note"] = (
            f"Verification ({verification['expected_crop']}): visual match for "
            f"{verification['expected_crop']} was {verification['expected_crop_confidence']}%, "
            f"below the {round(min_threshold_pct)}% automatic reliability threshold. Result remains Uncertain."
        )
    else:
        verification["note"] = (
            f"Selected {item_word} ({verification['expected_crop']}) differs from visual identification "
            f"({predicted_label}, {round(predicted_conf_pct, 1)}%). Please verify the photo."
        )
