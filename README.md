# SmartAgri — Multi-Crop Plant Health & IoT Monitoring Platform

SmartAgri combines real-time ESP32 field telemetry (soil moisture raw ADC, soil/air temperature, humidity, light intensity, and rain sensing) with a **dual-mode AI diagnostics platform**:
1. **Leaf Disease Detection (`plant_disease_ood_savedmodel`)** — **14-crop / 38-class** PlantVillage MobileNetV2 pipeline
2. **Fruit & Vegetable Detection (`produce_ood_savedmodel`)** — **14-produce / 28-class** Healthy vs. Rotten surface condition pipeline (`CC0: Public Domain`)

Both connect through a Node.js/Express backend, FastAPI inference service, React + Tailwind web dashboard, and Capacitor Android app.

---

## Architecture

```
React + Tailwind + Capacitor UI (frontend/)
        │
        ├──► Node.js / Express + Socket.IO + MongoDB + Cloudinary (backend/)
        │         └──► POST /api/crop/upload, GET /api/crop/history, PATCH /api/crop/history/:imageId
        │         └──► /api/predict/* proxy ──┐
        │                                     ▼
        └──────────────────────────────► Python FastAPI AI Service (ai-service/)
                                              ├── Image validation & quality gates (image_quality.py)
                                              ├── Leaf Disease: MobileNetV2 SavedModel + cos1280 OOD (38 classes, 14 crops)
                                              ├── Fruit & Veg: Transfer MobileNetV2 + cos1280 OOD (28 classes, 14 produce)
                                              ├── Hierarchical crop/produce → condition gates + quality validation
                                              └── Structured disease & handling guides (data/disease_info.json, data/produce_info.json)
```

---

## Supported Crops & Classes (38 Classes across 14 Crops)

Authoritative class mapping: [`ai-service/models/plant_disease_class_names.json`](ai-service/models/plant_disease_class_names.json)

| Crop | Supported Classes | Dataset Coverage Note |
|---|---|---|
| **Apple** | Apple scab, Black rot, Cedar apple rust, Healthy | Full |
| **Blueberry** | Healthy | Healthy only — cannot detect blueberry diseases |
| **Cherry** | Powdery mildew, Healthy | Full |
| **Corn (Maize)** | Cercospora/Gray leaf spot, Common rust, Northern Leaf Blight, Healthy | Full |
| **Grape** | Black rot, Esca (Black Measles), Leaf blight (Isariopsis), Healthy | Full |
| **Orange** | Huanglongbing (Citrus greening) | Disease only — no healthy orange class |
| **Peach** | Bacterial spot, Healthy | Full |
| **Bell Pepper** | Bacterial spot, Healthy | Full |
| **Potato** | Early blight, Late blight, Healthy | Full |
| **Raspberry** | Healthy | Healthy only — cannot detect raspberry diseases |
| **Soybean** | Healthy | Healthy only — cannot detect soybean diseases |
| **Squash** | Powdery mildew | Disease only — no healthy squash class |
| **Strawberry** | Leaf scorch, Healthy | Full |
| **Tomato** | Bacterial spot, Early blight, Late blight, Leaf Mold, Septoria leaf spot, Spider mites, Target Spot, Yellow Leaf Curl Virus, Mosaic virus, Healthy | Full |

---

## Model Evaluation Summary (Leakage-Safe Splits)

Evaluated on the existing Phase 3 MobileNetV2 SavedModel (`ai-service/models/plant_disease_savedmodel`) using leaf-group-isolated splits (`datasets/plant_disease_splits/`):

- **Dataset Audit (`ai-service/training/audit_dataset.py --decode`):** `PASS` — 43,353 train / 5,474 validation / 5,478 test images; 0 missing files; 0 undecodable images; 0 leaf-group leakage across splits.
- **Test Split (5,478 images):**
  - **Accuracy:** `93.23%`
  - **Macro F1:** `91.18%` | **Weighted F1:** `93.31%`
  - **Macro Precision:** `90.44%` | **Macro Recall:** `92.78%`
  - **14-Crop Identification Accuracy:** `98.47%`
- **Validation Split (5,474 images):** `92.80%` accuracy, `91.15%` macro F1, `98.41%` crop accuracy (`96.42%` accuracy when accepted by calibrated gates `crop_min=0.75, conf_min=0.65, margin_min=0.15`), **`100%` (`5,474/5,474`)** validation and **`100%` (`5,478/5,478`)** test pass rate on updated quality gates (`blur=4.0, dark=6.0`).
- **Out-of-Distribution (`cos1280`) Gate:** 1280-D GAP cosine similarity vs 38 train class centroids (`ood_cos_min=0.58`) achieved **`0.9998` AUROC** and blocked **`46/46` (`100%`)** probed OOD samples (Rice, Wheat, screenshots, user smartphone orange fruit photo).
- Full testing & readiness reports: [`reports/multicrop/`](reports/multicrop/), [`FINAL_TESTING_REPORT.md`](reports/multicrop/FINAL_TESTING_REPORT.md), [`DEPLOYMENT_READINESS_REPORT.md`](reports/multicrop/DEPLOYMENT_READINESS_REPORT.md)

---

## Fruit & Vegetable Detection Module (Healthy vs Rotten)

Trained on the CC0 Public Domain Kaggle dataset [`muhammad0subhan/fruit-and-vegetable-disease-healthy-vs-rotten`](https://www.kaggle.com/dsv/8463025) across **14 produce categories** (`Apple`, `Banana`, `Bell Pepper`, `Carrot`, `Cucumber`, `Grape`, `Guava`, `Jujube`, `Mango`, `Orange`, `Pomegranate`, `Potato`, `Strawberry`, `Tomato`) with separate **Healthy vs Rotten** visual classes (`28` classes total) in [`ai-service/models/produce_class_names.json`](ai-service/models/produce_class_names.json):

- **Audit & Leakage-Safe Splits (`train` / `validation` / `test`):** `29,291` raw files audited (`0` corrupted, `5` cross-class conflict rows & `1,773` exact duplicates removed) → `27,513` unique images grouped by perceptual dHash similarity (`21,619` / `2,784` / `3,110`; `0` group/dHash/SHA-256 leakage).
- **Independent Test Split (`3,110` images):** **`97.40%`** 28-class accuracy, **`95.76%`** macro F1, **`98.52%`** produce-category accuracy, **`98.65%`** Healthy-vs-Rotten accuracy (`99.45%` exact accuracy on `2,913/3,110` accepted predictions under calibrated thresholds `produce_min=0.70, conf_min=0.60, ood_cos_min=0.54`).
- **OOD & White-Background Quality Gates:** `cos1280` `AUROC = 0.9918`; `bright_saturated_frac_max=0.92` accepts `100%` (`3,110/3,110`) of test produce images; FastAPI routes `/produce`, `/predict/produce`, `/predict/produce-url` verified end-to-end.
- **Full Produce Report:** [`FINAL_FRUIT_VEG_REPORT.md`](reports/fruit_veg/FINAL_FRUIT_VEG_REPORT.md)

---

## Setup Instructions

### 1. Python AI Service (`ai-service/`)
```powershell
cd c:\Projects\SmartAgri\ai-service
pip install -r requirements.txt
python build_disease_info.py          # Syncs disease_info.json & frontend/src/data/diseaseInfo.json
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

Run AI & Full-Stack tests:
```powershell
cd c:\Projects\SmartAgri\ai-service
pytest -v test_plant_disease_api.py test_produce_api.py
python test_multicrop_suite.py
python -u training/e2e_fullstack_smoke.py
```

### 2. Node.js Backend (`backend/`)
Configure `backend/.env` based on `backend/.env.example` (`MONGODB_URI`, `JWT_SECRET`, `CLOUDINARY_*`, `AI_SERVICE_URL`, `FIREBASE_SERVICE_ACCOUNT_PATH`).
```powershell
cd c:\Projects\SmartAgri\backend
npm install
npm run build
npm run dev     # or: npm start
```

### 3. Frontend & Android APK (`frontend/`)
Configure `frontend/.env` / `frontend/.env.production`:
```powershell
cd c:\Projects\SmartAgri\frontend
npm install
npm run build
npm run lint
npx cap sync android
cd c:\Projects\SmartAgri\frontend\android
.\gradlew.bat assembleDebug --no-daemon
# Output APK: frontend/android/app/build/outputs/apk/debug/app-debug.apk
# Install on connected phone: adb install -r app/build/outputs/apk/debug/app-debug.apk
```
Or open `frontend/android` in Android Studio (`npx cap open android`) to build or install the APK on a connected Android device.

---

## Known Limitations

1. **Lab-style training domain:** PlantVillage photos are controlled-background leaf close-ups. `cos1280` (`ood_cos_min=0.58`) blocks probed non-leaf images and unsupported species (`Rice`, `Wheat`, hand-held orange fruit, UI screenshots), but has not yet been benchmarked on outdoor smartphone field-leaf photos where cluttered backgrounds may reduce cosine similarity.
2. **Partial crop coverage:** `Blueberry`, `Raspberry`, and `Soybean` contain only healthy classes; `Orange` and `Squash` contain only disease classes (`Orange` HLB, `Squash` Powdery mildew) with no healthy class. UI notices surface these dataset limits automatically.
3. **Decision support only:** Predictions are assistive guidance, not a replacement for laboratory pathology confirmation.
