# SmartAgri — Cloud, Database, Cloudinary & Deployment Report

**Date:** 2026-12-14  
**Configured Git Remote:** `https://github.com/Susruta18/SmartAgri.git` (`master`)  
**Configured Render URLs (`frontend/.env.production`):**
- Backend API: `https://smartagri-o2gw.onrender.com/api` (health: `/api/health`)
- Python AI Service: `https://smartagri-ai-78su.onrender.com`

> Credentials, secrets (`backend/.env`, `serviceAccountKey.json`), connection strings, and API keys are intentionally omitted from all reports and code.

---

## 1. Phase 3 — MongoDB Atlas Integration (Live Verified)

Verified via compiled Express backend (`node dist/index.js`) connected to configured **MongoDB Atlas** + local AI service (`http://127.0.0.1:8015`) using a temporary user cleaned up immediately after assertions (`reports/phase3_4_5_6_cloud_verification.json`):

| Check | Status | Details |
|---|---|---|
| MongoDB Atlas startup connectivity | **PASS** | `[MongoDB] Connected successfully` |
| Unauthenticated history protection (`GET /api/crop/history`) | **PASS** | HTTP `401` |
| User auth (`POST /api/auth/register`, `login`, `me`, invalid pw) | **PASS** | Register `201`, Login `200`, `/me` `200`, Wrong password `400` |
| Leaf pipeline (`POST /api/crop/upload`, `detectionMode: "leaf"`) | **PASS** | HTTP `200`, `Tomato` / `Tomato early blight` (`96.3%`), `modelConfigured: true`, `19.91s` (incl. cold AI load) |
| Produce pipeline (`POST /api/crop/upload`, `detectionMode: "produce"`) | **PASS** | HTTP `200`, `Orange` / `Rotten` (`95.5%`), `condition: "Rotten"`, `modelConfigured: true`, `7.39s` |
| Separate mode history persistence (`GET /api/crop/history`) | **PASS** | Retrieved `2` records with distinct `detectionMode` (`["leaf", "produce"]`) and Cloudinary HTTPS URLs |
| Analysis update (`PATCH /api/crop/history/:imageId`) | **PASS** | HTTP `200`; updated fields verified on subsequent `GET /api/crop/history` |
| Error handling (`missing body`, `unknown imageId`) | **PASS** | Missing image `400`, Unknown `PATCH` imageId `404` |
| Ephemeral test cleanup | **PASS** | Deleted `1` temp User, `2` `CropImage` docs, `2` `DiseaseAnalysis` docs from MongoDB Atlas |

---

## 2. Phase 4 — Cloudinary Integration (Live Verified)

| Check | Status | Details |
|---|---|---|
| Cloudinary account configuration | **PASS** | `[Env] Cloudinary configured: true` |
| Real Leaf image upload & HTTPS retrieval | **PASS** | Secure URL returned (`https://res.cloudinary.com/...`), retrieved over HTTPS `200` (`18,746` bytes) |
| Real Produce image upload & HTTPS retrieval | **PASS** | Secure URL returned (`https://res.cloudinary.com/...`), retrieved over HTTPS `200` (`13,963` bytes) |
| Invalid type & file size restriction enforcement | **PASS** | `text/plain` → `400`; `> 12 MB` AI upload → `413` |
| Ephemeral Cloudinary cleanup | **PASS** | `cloudinary.uploader.destroy` removed both temporary test uploads (`deletedCloudinary: 2`) |

---

## 3. Phase 5 — Render Cloud Deployment Status & Artifact Audit

### A. Required Local Deployment Assets Verified Ready

- `ai-service/models/plant_disease_ood_savedmodel` (`~11.9 MB`) + `ood_prototypes.npz` (`6.7 MB`) + `plant_disease_class_names.json` + `inference_thresholds.json`
- `ai-service/models/produce_ood_savedmodel` (`~14.7 MB`) + `produce_ood_prototypes.npz` (`144 KB`) + `produce_class_names.json` + `produce_thresholds.json`
- Databases: `ai-service/data/disease_info.json` and `ai-service/data/produce_info.json`
- Deployment manifests updated: `ai-service/Dockerfile`, `ai-service/.dockerignore` (excludes unused `.keras`/`.joblib` weights), `.gitignore` (excludes `5.1 GB` raw Kaggle ZIP/images & training caches), and `render.yaml`.
- Loopback proxy safeguard added in `backend/src/controllers/cropController.ts` (`proxy: false` for local `127.0.0.1`/`localhost` `AI_SERVICE_URL` calls).

### B. Live Render Endpoint Probe Results (Observed)

| Deployed Service URL | Endpoint | Status | Finding |
|---|---|---|---|
| `https://smartagri-o2gw.onrender.com` | `GET /api/health` | `200` (`ACAO: *`) | Live & healthy (CORS allows `capacitor://localhost` and `http://localhost`) |
| `https://smartagri-ai-78su.onrender.com` | `GET /healthz` | `200` (`ACAO: *`) | Live on **OLD** pre-rebuild code (`{"status":"ok","model_loaded":false,"model":"plant_disease_mobilenetv2_phase3","error":null}`) |
| `https://smartagri-ai-78su.onrender.com` | `GET /crops` | **`404 Not Found`** | Confirms new multi-crop endpoints are **not yet deployed** on Render |
| `https://smartagri-ai-78su.onrender.com` | `GET /produce` | **`404 Not Found`** | Confirms new Fruit & Vegetable module is **not yet deployed** on Render |

**Deployment Blocker Explanation:** Automated deployment cannot authenticate to your GitHub push credentials or Render Dashboard (`https://dashboard.render.com`) without user authorization/credentials. Pushing the updated repository and triggering Render redeploys for both `smartagri-ai` and `smartagri-backend` is required to bring `/crops`, `/produce`, `/predict/produce`, and the new backend `detectionMode` fields live on Render.

---

## 4. Exact Steps to Complete Cloud Redeploy & Run Locally

### Push & Redeploy to Render
1. Review `git status` under `c:\Projects\SmartAgri` (ensuring raw datasets under `datasets/fruit_veg_raw/`, `datasets/plant_disease_raw/`, and `datasets/fruit_veg_dataset.zip` remain ignored by `.gitignore`), commit your code + required SavedModels/JSONs/data under `ai-service/`, `backend/`, and `frontend/`, and push to `origin master`.
2. In Render Dashboard (`smartagri-ai` & `smartagri-backend`):
   - Trigger **Manual Deploy → Deploy latest commit** on **`smartagri-ai`** (ensure `requirements.txt` or `Dockerfile` includes `plant_disease_ood_savedmodel`, `produce_ood_savedmodel`, `*.npz`, `*_thresholds.json`, `data/`).
   - Verify `https://smartagri-ai-78su.onrender.com/healthz` returns both `model_loaded`/`num_crops` and `produce_model`, and `GET /crops` + `GET /produce` return `200` (`14` crops, `14` produce).
   - Confirm **`smartagri-backend`** env vars include `AI_SERVICE_URL=https://smartagri-ai-78su.onrender.com`, `MONGODB_URI`, `JWT_SECRET`, `CLOUDINARY_*`, `CORS_ORIGINS=capacitor://localhost,http://localhost`, and `serviceAccountKey.json`, then deploy latest commit.

### Exact Commands to Run All Services Locally
- **Terminal 1 — Python AI Service (`:8000`):**
  ```powershell
  cd c:\Projects\SmartAgri\ai-service
  $env:KERAS_HOME = "c:\Projects\SmartAgri\.keras_home"
  python -m uvicorn main:app --host 0.0.0.0 --port 8000
  ```
- **Terminal 2 — Node.js / Express Backend (`:5000`):**
  ```powershell
  cd c:\Projects\SmartAgri\backend
  npm run build
  npm start        # or: npm run dev
  ```
- **Terminal 3 — React Frontend (`:5173` dev or `:4173` preview):**
  ```powershell
  cd c:\Projects\SmartAgri\frontend
  npm run dev      # or: npm run build; npm run preview -- --host 0.0.0.0 --port 4173
  ```
