"""
Source definitions for Fruit & Vegetable Detection (Healthy vs Rotten, 14 produce / 28 classes).
IMPORTANT: Strictly describes visual surface condition (Healthy / Fresh vs Rotten / Spoiled)
and post-harvest sorting/storage guidance — NEVER invents biological pathogen diagnoses.
"""

PRODUCE_DISCLAIMER = (
    "This result comes from a visual AI classifier trained to distinguish Fresh/Healthy vs. Rotten "
    "surface appearance on produce images. It assesses visible condition only and is not a laboratory "
    "pathogen or food-safety test."
)

HEALTHY_PRODUCE_MESSAGE = (
    "This produce item appears healthy and fresh based on visible surface features."
)

PRODUCE_META = {
    "Apple": ("Apple", "Firm, smooth skin without dark sunken rot spots or mold growth.", "Inspect calyx/stem end for hidden bruising before cold storage at 1-4 C."),
    "Banana": ("Banana", "Even peel color with natural ripening speckles only; no wet blackening or split fungal mats.", "Store above 13 C to prevent chill browning; keep separate from ethylene-sensitive produce."),
    "Bellpepper": ("Bell Pepper", "Glossy, taut skin and green firm calyx without water-soaked soft lesions.", "Keep refrigerated dry; remove any pepper showing sunken soft watery patches."),
    "Carrot": ("Carrot", "Bright orange firm root surface without slimy bacterial soft rot or white mold.", "Trim tops, brush off soil, and keep cool at high humidity in perforated bags."),
    "Cucumber": ("Cucumber", "Firm green rind without mushy ends, yellowing decay, or water-soaked spots.", "Keep at 10-12 C dry; do not store sealed wet cucumbers with ripening tomatoes/apples."),
    "Grape": ("Grape", "Plump berries securely attached to green stems without shriveled moldy clusters.", "Remove split or mold-spotted berries immediately so decay does not spread across the bunch."),
    "Guava": ("Guava", "Intact green-to-yellow skin without bruised brown sunken rot or fruit-fly punctures.", "Sort ripe fruits gently into single layers; refrigerate promptly after ripening."),
    "Jujube": ("Jujube", "Smooth glossy skin (green to reddish-brown) without wrinkled fermentation or dark mold.", "Keep clean and dry; discard bruised or split jujubes early during sorting."),
    "Mango": ("Mango", "Smooth taut skin without weeping anthracnose-like black ooze, sour odor, or sunken decay.", "Sort out bruised fruit before packing; store ripe fruit chilled and inspect stem ends."),
    "Orange": ("Orange", "Firm citrus peel without blue-green powdery mold, soft mushy collapse, or sour exudate.", "Isolate any moldy orange immediately because Penicillium spores spread rapidly in crates."),
    "Pomegranate": ("Pomegranate", "Intact leathery rind without cracked blackened core rot or fungal fuzz on crowns.", "Inspect splits and crown cavities carefully; store dry in well-ventilated cool conditions."),
    "Potato": ("Potato", "Dry firm tuber skin without wet foul-smelling soft rot, shriveled dry rot, or greening.", "Store in a cool, dark, airy place; immediately discard wet rotting tubers to protect the bin."),
    "Strawberry": ("Strawberry", "Bright intact berries with fresh green caps and no gray fuzzy mold or bruised leakage.", "Sort before cooling and discard crushed/moldy berries immediately; wash only just before use."),
    "Tomato": ("Tomato", "Smooth taut skin without cracked weeping rot, dark sunken lesions, or white/gray mold.", "Keep stems dry and sort out bruised or leaking tomatoes to prevent cross-contamination."),
}


def build_produce_database(class_map: dict) -> dict:
    crops = {}
    classes = {}

    for class_name in sorted(class_map, key=class_map.get):
        produce_key, state_raw = class_name.split("__")
        display, healthy_visual, handling_tip = PRODUCE_META[produce_key]
        is_healthy = state_raw.lower() == "healthy"
        condition = "Healthy" if is_healthy else "Rotten"

        if produce_key not in crops:
            crops[produce_key] = {
                "key": produce_key,
                "display": display,
                "limitation": (
                    f"{display} classification checks general Healthy/Fresh vs. Rotten visual surface "
                    "condition only — it does not diagnose specific biological pathogens."
                ),
            }

        if is_healthy:
            classes[class_name] = {
                "class_name": class_name,
                "produce_key": produce_key,
                "produce": display,
                "condition": "Healthy",
                "is_healthy": True,
                "summary": f"{display} shows healthy, fresh surface characteristics with no obvious rot.",
                "visible_indicators": [
                    healthy_visual,
                    "No prominent dark, water-soaked, slimy, or fuzzy mold areas visible on captured side.",
                ],
                "handling_guidance": [
                    handling_tip,
                    "Inspect all sides visually because internal decay or opposite-side bruising may not appear in one photo.",
                ],
                "advice": f"Fresh visual condition for {display}. {handling_tip}",
                "limitation": crops[produce_key]["limitation"],
            }
        else:
            classes[class_name] = {
                "class_name": class_name,
                "produce_key": produce_key,
                "produce": display,
                "condition": "Rotten",
                "is_healthy": False,
                "summary": (
                    f"Visible spoilage / rotten condition detected on {display} "
                    "(general visual condition only, not a pathogen diagnosis)."
                ),
                "visible_indicators": [
                    "Visual surface discoloration, bruising, sunken tissue softening, or mold-like decay patterns.",
                    f"Differs from fresh standard: {healthy_visual}",
                ],
                "handling_guidance": [
                    "Separate this item from healthy produce immediately to reduce spoilage spread during storage or transport.",
                    handling_tip,
                    "Do not consume produce with extensive rot or mold; trim or discard affected items per food-safety practice.",
                ],
                "advice": (
                    f"Visible rot/spoilage indicators detected on {display}. Isolate from healthy produce to prevent "
                    f"spoilage spread. {handling_tip}"
                ),
                "limitation": crops[produce_key]["limitation"],
            }

    return {
        "disclaimer": PRODUCE_DISCLAIMER,
        "healthy_message": HEALTHY_PRODUCE_MESSAGE,
        "produces": crops,
        "classes": classes,
    }
