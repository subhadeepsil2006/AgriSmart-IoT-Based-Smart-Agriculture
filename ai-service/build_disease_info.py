"""
Builds the shipped disease-information JSON for all 38 classes and validates that it
covers EXACTLY the classes in plant_disease_class_names.json (no more, no fewer).

Outputs (identical content, single source of truth = disease_info_source.py):
  ai-service/data/disease_info.json
  frontend/src/data/diseaseInfo.json
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import disease_info_source as src  # noqa

ROOT = os.path.abspath(os.path.join(HERE, ".."))
CLASS_JSON = os.path.join(HERE, "models", "plant_disease_class_names.json")


def build():
    with open(CLASS_JSON) as f:
        class_map = json.load(f)
    classes = sorted(class_map, key=class_map.get)

    entries = {}
    for name in classes:
        crop_key, disease_raw = name.split("___")
        crop = src.CROP_DISPLAY[crop_key]
        if disease_raw.lower() == "healthy":
            entries[name] = {
                "class_name": name, "crop_key": crop_key, "crop": crop,
                "disease": "Healthy", "is_healthy": True,
                "summary": src.HEALTHY_MESSAGE,
                "symptoms": [], "causes": [], "prevention": [src.HEALTHY_CARE[crop_key]],
                "treatment": [], "advice": src.HEALTHY_CARE[crop_key],
            }
        else:
            d = src.DISEASES[name]
            entries[name] = {
                "class_name": name, "crop_key": crop_key, "crop": crop,
                "disease": d["disease"], "is_healthy": False,
                "summary": f"{d['disease']} detected on {crop}.",
                "symptoms": d["symptoms"], "causes": d["causes"],
                "prevention": d["prevention"], "treatment": d["treatment"],
                "advice": d["advice"],
            }
        if crop_key in src.CROP_LIMITATIONS:
            entries[name]["limitation"] = src.CROP_LIMITATIONS[crop_key]

    extra = set(src.DISEASES) - set(classes)
    missing_disease = [c for c in classes if not c.lower().endswith("___healthy") and c not in src.DISEASES]
    assert not extra, f"disease info for unknown classes: {extra}"
    assert not missing_disease, f"classes missing disease info: {missing_disease}"
    assert len(entries) == 38, len(entries)
    crops = sorted({e["crop_key"] for e in entries.values()})
    assert len(crops) == 14, crops
    assert set(src.CROP_DISPLAY) == set(crops)

    return {
        "version": 1,
        "healthy_message": src.HEALTHY_MESSAGE,
        "disclaimer": src.DISCLAIMER,
        "crops": {k: {"display": src.CROP_DISPLAY[k], "limitation": src.CROP_LIMITATIONS.get(k)} for k in crops},
        "classes": entries,
    }


def main():
    data = build()
    outs = [
        os.path.join(HERE, "data", "disease_info.json"),
        os.path.join(ROOT, "frontend", "src", "data", "diseaseInfo.json"),
    ]
    for p in outs:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print("wrote", p)
    print(f"OK: {len(data['classes'])} classes, {len(data['crops'])} crops")


if __name__ == "__main__":
    main()
