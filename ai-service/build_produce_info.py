"""
Builds ai-service/data/produce_info.json and frontend/src/data/produceInfo.json
from produce_info_source.py and ai-service/models/produce_class_names.json.
"""
import json
import os
from produce_info_source import build_produce_database

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
CLASS_JSON = os.path.join(HERE, "models", "produce_class_names.json")
AI_OUT = os.path.join(HERE, "data", "produce_info.json")
FE_OUT = os.path.join(ROOT, "frontend", "src", "data", "produceInfo.json")


def main():
    with open(CLASS_JSON, "r", encoding="utf-8") as f:
        cmap = json.load(f)
    db = build_produce_database(cmap)
    for out in (AI_OUT, FE_OUT):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(db, f, indent=2)
        print(f"Wrote {out} ({len(db['produces'])} produce, {len(db['classes'])} classes)")


if __name__ == "__main__":
    main()
