# SmartAgri — Render Cloud Deployment & Android Verification Report

**Date:** 2026-12-14 (`2026-12-14T17:52Z` / `23:22 IST`)
**Repository:** `https://github.com/Susruta18/SmartAgri.git`
**Branch:** `master`
**Deployed Git Commit Hash:** `8b7f08cf16c396990812df6b341a926f6ea02a4e` (`8b7f08c`)

---

## 1. Git Cleanup & Commit Safety Summary

- **Safety exclusions verified:**
  - `ai-service/models/yield_model.joblib` (`140,560,634` bytes / `134.05 MB`) and `scratch/download_indian_crops.py` were unstaged via `git reset HEAD -- ...` and preserved intact on local disk.
  - Raw dataset folders (`datasets/plant_disease_raw`, `datasets/fruit_veg_raw/`, `datasets/fruit_veg_dataset.zip`), intermediate checkpoint `ai-service/models/produce_mobilenetv2.keras` (`13.09 MB`), `ai-service/training/.cache/produce_gap1280.npz` (`134.45 MB`), and `ai-service/__pycache__/*.pyc` edits were excluded from the commit.
  - Secret-pattern and filename scan across all `111` staged files (`75,663+` insertions, `1,389-` deletions) verified `0` `.env`, `serviceAccountKey.json`, Kaggle credential, keystore, or secret token leaks.
- **Fast-forward push:** Pushed `c7b21f2..8b7f08c` to `origin/master` with no force push; preserved prior ESP32 firmware (`firmware/esp32/`), sensor/device backend updates, and `.env.example` templates.
- **Deployed AI inference assets verified in commit `8b7f08c`:**
  - `ai-service/models/plant_disease_ood_savedmodel` (`11.35 MB`)
  - `ai-service/models/produce_ood_savedmodel` (`14.06 MB`)
  - `ai-service/models/ood_prototypes.npz` (`6.39 MB`) & `ai-service/models/produce_ood_prototypes.npz` (`143,634` bytes)
  - `ai-service/models/inference_thresholds.json` & `ai-service/models/produce_thresholds.json`
  - `ai-service/models/plant_disease_class_names.json` & `ai-service/models/produce_class_names.json`
  - `ai-service/data/disease_info.json` & `ai-service/data/produce_info.json`

---

## 2. Cloud Deployment Status & Infrastructure Verification

| Service | Live URL | Deployment Status | Auto-Deploy Behavior | Runtime & Env Verification |
| :--- | :--- | :--- | :--- | :--- |
| **SmartAgri AI Service** (`smartagri-ai`) | `https://smartagri-ai-78su.onrender.com` | **LIVE (v3.1.0)** | Verified **Auto-Deploy ON** (updated from `404` on `/crops` & `/produce` to `200` within ~3 minutes of pushing `8b7f08c`) | Both `plant_disease_mobilenetv2_phase3` (14 crops / 38 classes) and `produce_mobilenetv2_healthy_rotten` (14 produce / 28 classes) loaded concurrently in RAM without OOM (`model_loaded: true`, `produce_model_loaded: true`). |
| **SmartAgri Backend API** (`smartagri-o2gw`) | `https://smartagri-o2gw.onrender.com` | **LIVE** | Verified **Auto-Deploy ON** (proxied `/api/predict/produce` and persisted `detectionMode: "produce"` + `condition` fields in `/api/crop/upload` & `/api/crop/history`) | Verified live working env vars without exposing secrets: `AI_SERVICE_URL`, `MONGODB_URI`, `JWT_SECRET`, `CLOUDINARY_*`, and `CORS` (`204 ACAO=*` for `capacitor://localhost` & `http://localhost`). |
| **Web Frontend (Static Site)** | N/A (not deployed) | **Not applicable** | Configured per `render.yaml` & user scope as native Android APK only | Built into Capacitor APK with production URLs from `frontend/.env.production`. |

### RAM & Cold-Start Observations
- **Local simultaneous model footprint:** Measured at `508.26 MB` Python `WorkingSet64` for both TensorFlow SavedModels (`render.yaml` configures `plan: standard` with `2 GB` RAM for `smartagri-ai`). On Render live testing, both models remained resident cleanly after loading (`GET /healthz` returned `model_loaded: true`, `produce_model_loaded: true`, `error: null`, `produce_error: null`).
- **Lazy-load cold-start latency:** Because both models lazy-load on first inference, the first cold Leaf prediction through the backend proxy took `44.23s`, and the first Produce prediction took `11.22s`. Warm requests completed in `0.73s - 1.39s` (well inside the backend `120s` proxy timeout).

---

## 3. Live Cloud Endpoint Test Results

### A. AI Service Catalog & Health (`https://smartagri-ai-78su.onrender.com`)

| Method & Endpoint | HTTP Status | Latency | Verified Result |
| :--- | :--- | :--- | :--- |
| `GET /healthz` (cold, pre-inference) | `200` | `0.79s` | `status="ok"`, `model_loaded=false`, `num_classes=38`, `num_crops=14`, `produce_model_loaded=false`, `produce_model="produce_mobilenetv2_healthy_rotten"` |
| `GET /crops` | `200` | `0.35s` | `count=14` (Apple, Blueberry, Cherry, Corn (Maize), Grape, Orange, Peach, Bell Pepper, Potato, Raspberry, Soybean, Squash, Strawberry, Tomato) |
| `GET /diseases` | `200` | `0.34s` | `version=1`, `classes_count=38`, includes clinical/diagnostic disclaimer |
| `GET /produce` | `200` | `0.77s` | `count=14` (Apple, Banana, Bell Pepper, Carrot, Cucumber, Grape, Guava, Jujube, Mango, Orange, Pomegranate, Potato, Strawberry, Tomato) |
| `GET /produce/categories` | `200` | `0.34s` | `count=14`, matching produce metadata categories & condition limitations |
| `GET /healthz` (post dual-model load) | `200` | `0.55s` | `model_loaded=true`, `produce_model_loaded=true`, `thresholds={"conf_min":0.65,"margin_min":0.15,"crop_min":0.75,"ood_cos_min":0.58}`, `error=null`, `produce_error=null` |

### B. Live Backend & AI Predictions (`https://smartagri-o2gw.onrender.com`)

| Test Case & Endpoint | HTTP Status | Latency | Response Summary |
| :--- | :--- | :--- | :--- |
| `GET /api/health` | `200` | `1.17s` | `status="ok"`, `message="Backend is running"` |
| **Potato leaf** (`POST /api/predict/plant-disease`) | `200` | `44.23s` (cold load) | `status="ok"`, `crop="Potato"`, `predicted_class="Potato___healthy"`, `disease="Healthy"`, `confidence=81.22`, `ood_similarity=0.8204` |
| **Tomato leaf disease** (`POST /api/predict/plant-disease`) | `200` | `0.87s` | `status="ok"`, `crop="Tomato"`, `predicted_class="Tomato___Tomato_Yellow_Leaf_Curl_Virus"`, `disease="Tomato yellow leaf curl virus"`, `confidence=99.96`, `ood_similarity=0.6925` |
| **Unsupported orange photo in Leaf mode** (`POST /api/predict/plant-disease`) | `200` | `1.08s` | Rejected safely: `status="uncertain"`, `reason_code="out_of_distribution"`, `crop=null`, `disease=null`, `ood_similarity=0.4731` |
| **Non-plant geometric pattern in Leaf mode** (`POST /api/predict/plant-disease`) | `200` | `0.79s` | Rejected safely: `status="uncertain"`, `reason_code="out_of_distribution"`, `ood_similarity=0.3286` |
| **Fresh Potato** (`POST /api/predict/produce`) | `200` | `11.22s` (produce load) | `status="ok"`, `detection_mode="produce"`, `produce="Potato"`, `condition="Healthy"`, `predicted_class="Potato__Healthy"`, `confidence=92.1`, `ood_similarity=0.7754` |
| **Rotten Tomato** (`POST /api/predict/produce`) | `200` | `1.39s` | `status="ok"`, `detection_mode="produce"`, `produce="Tomato"`, `condition="Rotten"`, `predicted_class="Tomato__Rotten"`, `confidence=99.18`, `ood_similarity=0.7207` |
| **Non-plant geometric pattern in Produce mode** (`POST /api/predict/produce`) | `200` | `0.73s` | Rejected safely: `status="uncertain"`, `reason_code="out_of_distribution"`, `ood_similarity=0.316` |
| **Tomato leaf sent to Produce mode** (`POST /api/predict/produce`) | `200` | — | Rejected safely: `status="uncertain"`, `reason_code="low_produce_confidence"`, `produce=null`, `confidence=28.13` |

### C. Authenticated Upload, Cloudinary, MongoDB Atlas History & CORS

Temporary test account `deploy_smoke_1797270493@smartagri.test` tested live on `https://smartagri-o2gw.onrender.com` and afterward completely deleted from Atlas (`delUsers: 1`, `delImages: 2`, `delAnalyses: 2`) and Cloudinary (`destroy: ok`):

- `OPTIONS /api/crop/upload` (`Origin: capacitor://localhost` and `Origin: http://localhost`): `204`, `Access-Control-Allow-Origin: *`.
- `POST /api/auth/register`: `201 Created`, JWT issued.
- `POST /api/crop/upload` (Leaf base64 `Potato___Early_blight`, `detectionMode="leaf"`): `200` (`2.50s`), `crop="Potato"`, `disease="Potato early blight"`, `confidence=100`, stored on Cloudinary (`HTTP 200`, `19,043` bytes).
- `POST /api/crop/crop-images` (Produce multipart `Tomato__Rotten`, `detectionMode="produce"`): `200` (`3.38s`), `crop="Tomato"`, `condition="Rotten"`, `confidence=99.4`, stored on Cloudinary (`HTTP 200`, `16,621` bytes).
- `GET /api/crop/history`: `200`, `count=2`, both `detectionMode: "leaf"` and `detectionMode: "produce"` persisted separately and returned cleanly.
- `PATCH /api/crop/history/:imageId`: `200`, updated produce analysis persisted cleanly.

---

## 4. Android Capacitor APK Rebuild & Device Test (`Motorola Edge 60 Fusion`)

- **Frontend Production Build:** Ran `npm run build` (`tsc -b && vite build`) in `frontend/`, followed by `npx cap sync android` and `./gradlew.bat assembleDebug` in `frontend/android/`.
- **APK Path:** `c:\Projects\SmartAgri\frontend\android\app\build\outputs\apk\debug\app-debug.apk` (`11,093,667` bytes, `versionName=1.0`, `versionCode=1`, `minSdk=24`, `targetSdk=36`).
- **Bundle URL Verification (inspected directly inside `app-debug.apk`):**
  - `assets/public/assets/index-DtacOjKy.js` (`1,380,385` bytes): contains `smartagri-o2gw.onrender.com` (`True`), `smartagri-ai-78su.onrender.com` (`True`), dual-mode assets (`True`), and NO local LAN IP `192.168.1.103` (`False`).
- **Device Installation & Runtime Verification (`ZA223HZ4WP`, `motorola edge 60 fusion`):**
  - `adb install -r` -> `Performing Streamed Install / Success`.
  - Launched `com.agrismart.app/.MainActivity` (`PID=30698`), granted permissions `CAMERA`, `INTERNET`, `POST_NOTIFICATIONS` verified.
  - Verified live Android WebView logcat: `[FCM] Push notification service initialized.`, `[Socket.IO] Connected to backend`, `[FCM] Token registered with backend successfully.`, 60 fps UI render with zero fatal exceptions.
  - Visual screenshot inspection verified Farm Overview screen rendered with `ESP32 Live`, `Leaf & Produce AI Ready`, `Scan Leaf or Produce`, and `Soil Moisture (Raw)` + telemetry cards.

---

## 5. Remaining Limitations & Blockers

1. **No direct Render Dashboard / CLI access:** Auto-Deploy and runtime capacity were proved empirically via HTTP responses and dual-model loading after `git push`; direct Render billing/plan settings in the Render Dashboard remain visible only under your Render account.
2. **Cold-start latency (`~44s`) after Render sleep/restart:** If the Render service scales down due to inactivity, the first prediction after wake-up experiences model lazy-load delay (`~44s` leaf + `~11s` produce) before stabilizing to `<1.5s`.
3. **Interactive on-device camera shutter testing:** On-device launch, Socket.IO connection, FCM registration, UI render, and cloud AI/upload pipelines are verified, whereas physical handheld camera shutter testing of live fruits/leaves inside the phone screen requires interactive confirmation on the phone.
4. **Local untracked/non-pushed artifacts:** `reports/RENDER_DEPLOYMENT_FINAL_REPORT.md` is newly created locally after commit `8b7f08c` (not pushed so `origin/master` stays pinned to the exact verified Render commit `8b7f08c`). `ai-service/models/yield_model.joblib`, `ai-service/models/produce_mobilenetv2.keras`, `scratch/download_indian_crops.py`, and raw datasets remain preserved safely on local disk.
