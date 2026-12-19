# SmartAgri — Deployment Readiness Report

**Date:** 2026-12-14  
**Overall Readiness Status:** **NOT YET PRODUCTION-READY (Staging / Pre-Production Verified; Pending Field-Leaf Camera Testing & Live Cloud/Device Install)**

> Production readiness is intentionally withheld until real smartphone field-leaf testing, live cloud deployment/persistence checks, and physical Android APK installation are completed on target hardware.

---

## 1. Readiness Matrix

| Component | Verification State | Evidence | Blocking Gap for Production? |
|---|---|---|---|
| **AI Service (`ai-service/`)** | Verified locally (`9/9` pytest, `114` E2E class suite, `10,952` quality sweep, `46/46` OOD probes) | `reports/multicrop/final_e2e_test_report.json` | Requires real smartphone outdoor leaf testing to confirm `ood_cos_min = 0.58` doesn't over-reject real field leaves with natural backgrounds; needs redeploy to Render |
| **OOD & Quality Guards** | Verified (`AUROC = 0.9998`, `0` PV quality rejections across `10,952` val+test leaves) | `reports/multicrop/ood_benchmark.json` | Unbenchmarked on outdoor phone leaf photos with cluttered backgrounds / shadows |
| **Backend (`backend/`)** | TypeScript compiles (`0` errors); `/api/health` and `/api/predict/plant-disease` proxy verified live with AI service | `reports/multicrop/fullstack_live_smoke.json` | Offline sandbox blocked MongoDB Atlas & Cloudinary; `cropHealth.test.ts` and authenticated `/api/crop/upload` persistence not tested against live DB |
| **Frontend (`frontend/`)** | Build (`vite build`), lint (`oxlint` 0 errors), Capacitor sync, and Vite preview HTTP `200` verified | `reports/multicrop/fullstack_live_smoke.json` | Live ESP32/MQTT/Socket.IO & authenticated Android camera upload need live server + phone verification |
| **Android APK (`frontend/android/`)** | Debug APK built (`10,619,154` bytes) at `frontend/android/app/build/outputs/apk/debug/app-debug.apk` | `gradlew.bat assembleDebug` | `adb devices` showed no connected device; on-device installation and camera capture test pending |

---

## 2. Remaining Known Limitations

1. **Unverified Real-World Field-Leaf Generalization:**
   - The classifier (`plant_disease_savedmodel`) and 38 normalized prototypes (`ood_prototypes.npz`) were derived exclusively from PlantVillage lab-style leaf close-ups.
   - While `ood_cos_min = 0.58` blocked `100%` (`46/46`) of tested OOD inputs (Rice, Wheat, screenshots, user's smartphone orange fruit photo) while retaining `99.66%` of PlantVillage validation leaves, real smartphone photographs of *in-scope* crops taken outdoors over soil/hands/sky may score lower `cos1280` due to domain shift and could be flagged as `out_of_distribution`. Field validation on real farmer phone photos is required before locking production thresholds.
2. **Dataset Class Coverage Gaps (Cannot Detect Missing Categories):**
   - **Healthy-only crops:** `Blueberry`, `Raspberry`, and `Soybean` have NO disease classes in the dataset. The UI and API surface explicit warnings so healthy predictions are never mistaken for comprehensive disease screening.
   - **Disease-only crops:** `Orange` (`Huanglongbing / citrus greening` only) and `Squash` (`Powdery mildew` only) have NO healthy class in the dataset.
   - **Unsupported crops:** Crops outside the 14 supported PlantVillage species (e.g., Rice, Wheat, Mango, Tomato varieties under poor lighting) are outside the model's 38-class space and must be rejected/held back rather than forced into a wrong crop.
3. **Single Backbone Architecture Used:**
   - Per the 2-hour rapid completion directive and CPU-only native Windows TensorFlow constraints, only the existing MobileNetV2 SavedModel (wrapped with `cos1280` OOD output) was evaluated; EfficientNetB0 and MobileNetV3 comparative retraining was not run.
4. **Offline Sandbox Gaps:**
   - Live MongoDB Atlas persistence, Cloudinary upload, FCM push notification dispatch, and `backend/tests/cropHealth.test.ts` (which expects local MongoDB at `127.0.0.1:27017`) were not executed in the network-restricted sandbox.
   - `frontend` production builds point to the deployed Render backend/AI URLs (`https://smartagri-ai-78su.onrender.com`), which must receive the updated code, `models/plant_disease_ood_savedmodel`, `models/ood_prototypes.npz`, and `models/inference_thresholds.json`.
5. **Advisory Decision Support Only:**
   - Confidence (`%`) measures classifier certainty, not biological disease severity. Results are decision support, not laboratory pathology diagnoses.

---

## 3. Exact Commands to Run All Services

Open **3 separate terminals** from `c:\Projects\SmartAgri`:

### Terminal 1 — Python AI Service (`:8000`)
```powershell
cd c:\Projects\SmartAgri\ai-service
pip install -r requirements.txt
python build_disease_info.py
$env:KERAS_HOME = "c:\Projects\SmartAgri\.keras_home"   # optional on Windows if ~/.keras is read-only
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

### Terminal 2 — Node.js / Express Backend (`:5000`)
Ensure `c:\Projects\SmartAgri\backend\.env` is configured from `backend/.env.example` (set `MONGODB_URI`, `JWT_SECRET`, `CLOUDINARY_*`, `FIREBASE_SERVICE_ACCOUNT_PATH`, and set `AI_SERVICE_URL=http://127.0.0.1:8000` for local testing):
```powershell
cd c:\Projects\SmartAgri\backend
npm install
npm run build
npm run dev      # development auto-reload via tsx watch
# OR for compiled production server:
# npm start      # runs node dist/index.js
```

### Terminal 3 — React Frontend (`:5173` dev or `:4173` preview)
```powershell
cd c:\Projects\SmartAgri\frontend
npm install
npm run dev
# OR built static preview:
# npm run build
# npm run preview -- --host 0.0.0.0 --port 4173
```

### Automated Verification Commands
```powershell
# AI unit & API contract tests
cd c:\Projects\SmartAgri\ai-service
pytest -v test_plant_disease_api.py

# Full 14-crop / 38-class / OOD / quality-gate / edge-case suite
python test_multicrop_suite.py

# Live 3-tier smoke test (:8000 + :5000 + :4173)
python -u training/e2e_fullstack_smoke.py

# Backend TypeScript check & tests (requires MongoDB on 127.0.0.1:27017 for npm test)
cd c:\Projects\SmartAgri\backend
npm run build

# Frontend TypeScript, Vite bundle & oxlint
cd c:\Projects\SmartAgri\frontend
npm run build
npm run lint
```

---

## 4. Android APK Generation & Installation Instructions

### A. Build Debug APK (Command Line — Recommended)
```powershell
cd c:\Projects\SmartAgri\frontend
npm install
npm run build
npx cap sync android
cd c:\Projects\SmartAgri\frontend\android
.\gradlew.bat assembleDebug --no-daemon
```
Output APK path:
- `c:\Projects\SmartAgri\frontend\android\app\build\outputs\apk\debug\app-debug.apk`

### B. Build Signed Release APK (Android Studio UI)
1. Run `npm run build` and `npx cap sync android` inside `c:\Projects\SmartAgri\frontend`.
2. Open the `c:\Projects\SmartAgri\frontend\android` folder directly in Android Studio (`npx cap open android`).
3. Wait for Gradle Sync, then choose **Build → Generate Signed App Bundle / APK → APK** (or **Build → Build Bundle(s) / APK(s) → Build APK(s)** for debug testing).

### C. Install & Test on a Physical Android Phone
1. Enable **Developer Options** and **USB Debugging** on your Android phone, and connect it via USB (or start an Android Emulator in Android Studio).
2. Verify connection and install:
   ```powershell
   adb devices
   adb install -r "c:\Projects\SmartAgri\frontend\android\app\build\outputs\apk\debug\app-debug.apk"
   ```
3. Before declaring production readiness, test on the physical phone with live camera captures of:
   - At least 3–5 real in-scope crop leaves outdoors (checking whether outdoor lighting/background drops `cos1280` below `0.58`),
   - Healthy vs diseased leaves,
   - Unsupported crops (e.g., Rice/Wheat) and non-leaf objects (confirming `Unable to identify this plant reliably` / OOD handling),
   - Authenticated crop scan save (`POST /api/crop/upload`), clickable `Recent Scans` history inspection, and IoT `Soil Moisture (Raw)` ADC live telemetry.
