# SmartAgri Multi-Crop Production-Readiness — Final Testing Report

**Date:** 2026-12-14  
**Environment:** Windows (CPU-only TensorFlow `2.21.0`, Keras `3.15.1`, Python `3.12.9`, Node.js/TypeScript)  
**Model Under Test:** Existing Phase 3 MobileNetV2 (`ai-service/models/plant_disease_savedmodel`, untouched backup) wrapped with 1280-D GAP feature output (`ai-service/models/plant_disease_ood_savedmodel` + `ai-service/models/ood_prototypes.npz`).

---

## 1. Priority 1: Out-of-Distribution (OOD) Detection (Training-Free `cos1280`)

Closed-set softmax confidence alone failed to reject out-of-distribution inputs (e.g., user's smartphone orange fruit photo reached `81.94%`, `Wheat___Yellow_Rust` reached `97.75%`). Without retraining or altering classifier weights (`max |p_orig - p_ood_sm| = 0.0`), 7 training-free OOD scores were benchmarked (`ai-service/training/build_ood_detector.py` → `reports/multicrop/ood_benchmark.json`) using `5,670` training class centroids and `5,474` PlantVillage validation images vs OOD probes:

| Signal | AUROC | OOD Caught @ 95% ID Keep | OOD Caught @ 98% ID Keep |
|---|---:|---:|---:|
| `max_prob` (baseline softmax) | `0.8732` | `35.42%` | `27.08%` |
| `max_logit` | `0.9805` | `89.58%` | `68.75%` |
| `energy` | `0.9850` | `91.67%` | `83.33%` |
| `cos256` | `0.9819` | `91.67%` | `79.17%` |
| `maha256` | `0.9715` | `83.33%` | `75.00%` |
| `maha1280` | `0.9991` | `100.00%` | `97.92%` |
| **`cos1280` (Selected)** | **`0.9998`** | **`100.00%`** (`thr=0.6484`) | **`100.00%`** (`thr=0.6244`) |

- **Calibrated threshold (`ai-service/models/inference_thresholds.json`):** `ood_cos_min = 0.58` (`99.66%` validation leaf retention; `id_p01 = 0.6081`, `id_median = 0.7435`, `ood_median = 0.502`).
- **OOD probe verification:**
  - Across `46` probed OOD files (`export_ood_model.py` check), **`46 / 46` (`100.0%`)** scored `< 0.58` (maximum observed: `0.5762` on `Rice___Brown_Spot/Image_2.jpg`).
  - Inside `test_multicrop_suite.py`, **`13 / 13` (`100.0%`)** OOD samples (`Rice___Brown_Spot`, `Wheat___Yellow_Rust`, `screenshot_1`, `app_logo.jpg`, `hero.png`) plus the user's real smartphone orange fruit JPEG (`media_1797258772021_d51c3306.jpg`, `ood_similarity = 0.4731`) returned `status="uncertain"`, `reason_code="out_of_distribution"`.

---

## 2. Priority 2: Image Quality Filter Calibration Across All 38 Classes

Earlier thresholds (`blur_laplacian_var_min = 20.0`, `dark_mean_max = 20.0`) falsely rejected dark `Tomato___Late_blight` leaves (`mean_luminance` `8.2`–`19.3`) and smooth `Orange___Haunglongbing` / `Corn___healthy` / `Tomato___TYLCV` leaves (`laplacian_variance` `4.56`–`19.25`).

- **Updated settings (`ai-service/image_quality.py` & `ai-service/models/inference_thresholds.json`):**
  - `blur_laplacian_var_min = 4.0` (emits non-blocking `soft_focus` warning below `20.0`)
  - `dark_mean_max = 6.0` (emits non-blocking `low_light` warning below `22.0`)
  - `bright_saturated_frac_max = 0.45`
- **Full held-out split verification (`10,952` images total across all 38 classes):**
  - **Validation split (`5,474` images):** **`5,474 / 5,474` (`100.0%`)** passed quality gates (`0` rejected; warnings: `low_foliage_signal: 94`, `soft_focus: 13`, `low_light: 4`).
  - **Test split (`5,478` images):** **`5,478 / 5,478` (`100.0%`)** passed quality gates (`0` rejected; warnings: `low_foliage_signal: 63`, `soft_focus: 14`, `low_light: 8`).
- **Previously rejected edge cases (`test_multicrop_suite.py`):**
  - `dark_late_blight` (`Tomato___Late_blight`) → `status="ok"`, `warnings: ["low_light"]`.
  - `smooth_orange_hlb` (`Orange___Haunglongbing_(Citrus_greening)`) → `status="ok"`, `warnings: ["soft_focus"]`.
  - Synthetic Gaussian blur (`radius=12`, `laplacian_variance = 1.95`) → still `status="rejected"`, `reason_code="too_blurry"`.

---

## 3. Priorities 3, 4 & 5: Dataset Integrity, 14-Crop / 38-Class Model & Dataset Limitations

- **Dataset Audit (`ai-service/training/audit_dataset.py --decode` → `reports/dataset_audit.json`):** `PASS` — `43,353` train / `5,474` val / `5,478` test (`54,305` total), `38` classes (`0..37`), `14` crops, `0` missing or undecodable images, `0` leaf-group leakage.
- **Full Test Split Benchmark (`5,478` images → `reports/multicrop/baseline_existing_model_test.json`):**
  - Accuracy: **`93.23%`** (`0.93227`)
  - Macro F1: **`91.18%`** (`0.91180`) | Weighted F1: **`93.31%`** (`0.93313`)
  - Macro Precision: **`90.44%`** (`0.90437`) | Macro Recall: **`92.78%`** (`0.92781`)
  - 14-Crop Identification Accuracy: **`98.47%`** (`0.98467`)
- **`pytest -v test_plant_disease_api.py`:** **`9 / 9 PASSED`** (`22.32s`).
- **`python test_multicrop_suite.py` (`reports/multicrop/final_e2e_test_report.json`):**
  - `114` sampled test-split images (`3` per class across all `38` classes & `14` crops):
    - Crop match: **`109 / 114` (`95.61%`)**
    - Exact class match: **`103 / 114` (`90.35%`)**
    - Decision statuses: `ok: 105`, `crop_only: 5`, `uncertain: 4`, `rejected: 0`
    - Accepted (`status="ok"`) exact class accuracy: **`103 / 105` (`98.10%`)**
    - Cross-crop disease mismatches: **`0`**
  - Per-crop hits (`crop_hits / tested` and `exact_class_hits / tested`): Apple (`11/12`, `11/12`), Blueberry (`3/3`, `3/3`), Cherry (`6/6`, `6/6`), Corn (Maize) (`12/12`, `12/12`), Grape (`12/12`, `12/12`), Orange (`3/3`, `3/3`), Peach (`6/6`, `6/6`), Bell Pepper (`6/6`, `6/6`), Potato (`7/9`, `7/9`), Raspberry (`3/3`, `3/3`), Soybean (`3/3`, `3/3`), Squash (`2/3`, `2/3`), Strawberry (`6/6`, `6/6`), Tomato (`29/30`, `23/30`).
  - **Healthy-only limitation checks (Priority 4):** Verified `Blueberry`, `Raspberry`, and `Soybean` metadata explicitly warn that only healthy leaves exist in training data (`"cannot detect any ... disease"`).
  - **Disease-only limitation checks (Priority 5):** Verified `Orange` and `Squash` metadata explicitly warn that NO healthy class exists in training data (`"NO healthy orange class"` / `"NO healthy squash class"`).
  - **Invalid inputs:** Text upload (`400`), corrupt JPEG (`400`), payload `>12 MB` (`413`), unsupported `expected_crop="Rice"` (`status="uncertain"`, `reason_code="unsupported_crop"`).

---

## 4. Priorities 6 & 7: Live 3-Tier Full-Stack Smoke Test & Smartphone Photographs

Executed `ai-service/training/e2e_fullstack_smoke.py` (`reports/multicrop/fullstack_live_smoke.json`) running the live **FastAPI AI service (`:8000`)**, **Node.js/Express backend (`:5000`)**, and **Vite React frontend preview (`:4173`)** together:

- **Service health checks:**
  - `GET http://127.0.0.1:8000/healthz` → `200` (`num_classes: 38`, `num_crops: 14`)
  - `GET http://127.0.0.1:5000/api/health` → `200` (`status: "ok"`)
  - `GET http://127.0.0.1:4173/` → `200` (`frontend_has_root: true`)
- **Live Express → `http-proxy-middleware` → FastAPI predictions (`POST /api/predict/plant-disease`):**
  - `Tomato___Early_blight` → `200`, `status="ok"`, `Tomato` / `Tomato early blight`, `96.13%`, `ood=0.6995`
  - `Orange___Haunglongbing_(Citrus_greening)` → `200`, `status="ok"`, `Orange` / `Huanglongbing (citrus greening)`, `99.92%`, `ood=0.7245`, disease-only limitation surfaced
  - `Soybean___healthy` → `200`, `status="ok"`, `Soybean` / `Healthy`, `99.99%`, `ood=0.8227`, healthy-only limitation surfaced
  - `Wheat___Yellow_Rust/Image_1.jpg` → `200`, `status="uncertain"`, `reason_code="out_of_distribution"`, `ood=0.4733` (closed-set softmax `97.75%` blocked by `cos1280`)
  - `Rice___Brown_Spot/Image_1.jpg` → `200`, `status="uncertain"`, `reason_code="out_of_distribution"`, `ood=0.5263`
  - Real smartphone photo (`media_1797258772021_d51c3306.jpg`, hand-held orange fruit) → `200`, `status="uncertain"`, `reason_code="out_of_distribution"`, `ood=0.4731` (closed-set softmax `81.94%` blocked by `cos1280`)
  - Blurred leaf JPEG → `200`, `status="rejected"`, `reason_code="too_blurry"`
- **Offline / Unexecuted Full-Stack Scope:** External MongoDB Atlas DNS (`_mongodb._tcp.smartassistant-cluster.wgghe0y.mongodb.net`) and Cloudinary are blocked in the offline sandbox, so `backend/tests/cropHealth.test.ts` (requires `127.0.0.1:27017`) and live authenticated `POST /api/crop/upload` MongoDB+Cloudinary persistence did not execute. No new real smartphone leaf captures from live field plants were available for `cos1280` field-retention testing.

---

## 5. Priority 8: Backend, Frontend & Android APK Verification

- **Backend build (`cd backend && npm run build`):** `tsc` exited **`0`**.
- **Frontend build & lint (`cd frontend && npm run build && npm run lint && npx cap sync android`):**
  - `tsc -b && vite build` exited **`0`**.
  - `oxlint` exited **`0`** (`0` errors; `6` pre-existing warnings).
  - `npx cap sync android` exited **`0`** (`0.71s`).
- **Android APK build (`frontend/android/gradlew.bat assembleDebug --no-daemon`):** `BUILD SUCCESSFUL in 1m 34s`, produced `frontend/android/app/build/outputs/apk/debug/app-debug.apk` (`10,619,154` bytes).
- **Android device installation (`adb devices`):** Empty device list — APK was NOT installed or tested on a physical phone/emulator in this session.
