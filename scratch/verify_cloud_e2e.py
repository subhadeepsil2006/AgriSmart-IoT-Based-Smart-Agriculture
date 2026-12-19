"""
Phase 3, 4, 5, 6 Live Integration Verification:
  - Starts local AI Service (:8015) and compiled Node Backend (:5055) connected to real MongoDB Atlas + Cloudinary
  - Tests Auth, Cloudinary upload & HTTPS retrieval, Leaf & Produce /api/crop/upload (live AI URL flow),
    GET /api/crop/history (detectionMode separation), PATCH /api/crop/history/:imageId,
    file size / invalid payload error handling, and live Render CORS/endpoints
  - Cleans up ALL temporary test user/records/Cloudinary assets on completion
  - NEVER prints or stores secrets/URIs
Writes sanitized report -> reports/phase3_4_5_6_cloud_verification.json
"""
import base64
import json
import os
import re
import subprocess
import sys
import time

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
AI_DIR = os.path.join(ROOT, "ai-service")
BACKEND_DIR = os.path.join(ROOT, "backend")
DATASETS = os.path.join(ROOT, "datasets")
REPORT_OUT = os.path.join(ROOT, "reports", "phase3_4_5_6_cloud_verification.json")
LOG_OUT = os.path.join(ROOT, "reports", "cloud_e2e_backend.log")
AI_LOG = os.path.join(ROOT, "reports", "cloud_e2e_ai.log")

HTTP = requests.Session()
HTTP.trust_env = False  # direct loopback to local servers


def wait_for(url: str, proc, timeout: int = 45):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"Process exited early ({proc.returncode}) for {url}")
        try:
            r = HTTP.get(url, timeout=3)
            if r.status_code == 200:
                return r
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Timeout waiting for {url}")


def sanitize_cloudinary_host(url: str) -> str:
    # Return structure proof without exposing full account folder paths unnecessarily; keep safe HTTPS host/resource check
    return re.sub(r"https://res\.cloudinary\.com/[^/]+/", "https://res.cloudinary.com/<configured>/", url)


def main():
    ai_port = 8015
    be_port = 5055
    env_ai = {**os.environ, "KERAS_HOME": os.path.join(ROOT, ".keras_home"), "TF_CPP_MIN_LOG_LEVEL": "2", "PYTHONUNBUFFERED": "1"}
    env_be = {**os.environ, "NODE_ENV": "development", "PORT": str(be_port), "AI_SERVICE_URL": f"http://127.0.0.1:{ai_port}"}

    f_ai = open(AI_LOG, "w", encoding="utf-8")
    f_be = open(LOG_OUT, "w", encoding="utf-8")
    procs = []
    cleanup_email = f"__e2e_verify_{int(time.time())}@smartagri.local"
    created_token = None
    uploaded_image_ids = []
    report = {"mongodb_atlas": {}, "auth": {}, "leaf_pipeline": {}, "produce_pipeline": {}, "history_and_patch": {}, "cloudinary": {}, "error_handling": {}, "render_live": {}, "cleanup": {}}

    try:
        p_ai = subprocess.Popen(
            [sys.executable, "-u", "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(ai_port)],
            cwd=AI_DIR, env=env_ai, stdout=f_ai, stderr=subprocess.STDOUT,
        )
        procs.append(p_ai)
        p_be = subprocess.Popen(
            ["node", "dist/index.js"],
            cwd=BACKEND_DIR, env=env_be, stdout=f_be, stderr=subprocess.STDOUT,
        )
        procs.append(p_be)

        wait_for(f"http://127.0.0.1:{ai_port}/healthz", p_ai, 45)
        wait_for(f"http://127.0.0.1:{be_port}/api/health", p_be, 30)

        # Wait briefly for async mongoose.connect() to finish connecting to Atlas
        time.sleep(3)
        f_be.flush()
        with open(LOG_OUT, "r", encoding="utf-8", errors="ignore") as lf:
            be_log_txt = lf.read()
        mongo_connected = "[MongoDB] Connected successfully" in be_log_txt
        cloud_configured = "[Env] Cloudinary configured: true" in be_log_txt
        report["mongodb_atlas"]["connected_on_boot"] = mongo_connected
        report["cloudinary"]["configured_on_boot"] = cloud_configured
        print(f"[Boot] MongoDB connected={mongo_connected}, Cloudinary configured={cloud_configured}", flush=True)
        assert mongo_connected, f"MongoDB Atlas did not connect! Log tail: {be_log_txt[-400:]}"

        base_be = f"http://127.0.0.1:{be_port}/api"

        # 1. Auth checks
        r_unauth = HTTP.get(f"{base_be}/crop/history", timeout=10)
        report["auth"]["unauth_history_status"] = r_unauth.status_code
        assert r_unauth.status_code == 401

        r_reg = HTTP.post(f"{base_be}/auth/register", json={
            "name": "E2E Verification",
            "email": cleanup_email,
            "password": "TempVerify#2026!",
            "farmName": "Verify Plot",
        }, timeout=15)
        assert r_reg.status_code == 201, r_reg.text

        r_bad_pw = HTTP.post(f"{base_be}/auth/login", json={"email": cleanup_email, "password": "wrong"}, timeout=10)
        r_login = HTTP.post(f"{base_be}/auth/login", json={"email": cleanup_email, "password": "TempVerify#2026!"}, timeout=15)
        assert r_login.status_code == 200
        created_token = r_login.json()["token"]
        headers = {"Authorization": f"Bearer {created_token}"}
        r_me = HTTP.get(f"{base_be}/auth/me", headers=headers, timeout=10)
        report["auth"].update({
            "register_status": r_reg.status_code,
            "bad_password_status": r_bad_pw.status_code,
            "login_status": r_login.status_code,
            "me_status": r_me.status_code,
        })
        print("[Auth] Register + Login + BadPW(400) + Unauth(401) + /me OK", flush=True)

        # 2. Full Leaf E2E via /api/crop/upload -> Cloudinary -> MongoDB -> AI /predict -> MongoDB
        pv_df = pd.read_csv(os.path.join(DATASETS, "plant_disease_splits", "test.csv"))
        leaf_fp = os.path.join(DATASETS, pv_df[pv_df["class_name"] == "Tomato___Early_blight"].iloc[0]["image_path"].replace("\\", "/"))
        with open(leaf_fp, "rb") as f:
            leaf_b64 = base64.b64encode(f.read()).decode("ascii")

        t_leaf0 = time.time()
        r_leaf = HTTP.post(f"{base_be}/crop/upload", headers=headers, json={
            "imageBase64": f"data:image/jpeg;base64,{leaf_b64}",
            "detectionMode": "leaf",
            "capturedAt": "2026-12-14T17:00:00.000Z",
        }, timeout=120)
        assert r_leaf.status_code == 200, r_leaf.text
        dl = r_leaf.json()
        uploaded_image_ids.append(dl["imageId"])
        # Retrieve stored Cloudinary image with real HTTPS request
        img_get_leaf = requests.get(dl["imageUrl"], timeout=20)
        report["leaf_pipeline"] = {
            "http_status": r_leaf.status_code,
            "elapsed_sec": round(time.time() - t_leaf0, 2),
            "detectionMode": dl.get("detectionMode"),
            "status": dl.get("status"),
            "crop": dl.get("crop"),
            "disease": dl.get("disease"),
            "confidence": dl.get("confidence"),
            "modelConfigured": dl.get("modelConfigured"),
            "cloudinary_https": dl["imageUrl"].startswith("https://res.cloudinary.com/"),
            "cloudinary_get_status": img_get_leaf.status_code,
            "cloudinary_get_bytes": len(img_get_leaf.content),
        }
        assert dl["detectionMode"] == "leaf" and dl["status"] == "ok" and dl["crop"] == "Tomato"
        assert img_get_leaf.status_code == 200 and len(img_get_leaf.content) > 1000
        print(f"[Leaf E2E] {dl['crop']} / {dl['disease']} ({dl['confidence']}%) -> Cloudinary HTTP {img_get_leaf.status_code}", flush=True)

        # 3. Full Produce E2E via /api/crop/upload -> Cloudinary -> MongoDB -> AI /predict/produce-url -> MongoDB
        fv_df = pd.read_csv(os.path.join(DATASETS, "fruit_veg_splits", "test.csv"))
        prod_fp = os.path.join(DATASETS, fv_df[fv_df["class_folder"] == "Orange__Rotten"].iloc[0]["image_path"].replace("\\", "/"))
        with open(prod_fp, "rb") as f:
            prod_b64 = base64.b64encode(f.read()).decode("ascii")

        t_prod0 = time.time()
        r_prod = HTTP.post(f"{base_be}/crop/upload", headers=headers, json={
            "imageBase64": f"data:image/png;base64,{prod_b64}",
            "detectionMode": "produce",
            "capturedAt": "2026-12-14T17:01:00.000Z",
        }, timeout=120)
        assert r_prod.status_code == 200, r_prod.text
        dp = r_prod.json()
        uploaded_image_ids.append(dp["imageId"])
        img_get_prod = requests.get(dp["imageUrl"], timeout=20)
        report["produce_pipeline"] = {
            "http_status": r_prod.status_code,
            "elapsed_sec": round(time.time() - t_prod0, 2),
            "detectionMode": dp.get("detectionMode"),
            "status": dp.get("status"),
            "crop": dp.get("crop"),
            "condition": dp.get("condition"),
            "disease": dp.get("disease"),
            "confidence": dp.get("confidence"),
            "modelConfigured": dp.get("modelConfigured"),
            "cloudinary_https": dp["imageUrl"].startswith("https://res.cloudinary.com/"),
            "cloudinary_get_status": img_get_prod.status_code,
            "cloudinary_get_bytes": len(img_get_prod.content),
        }
        assert dp["detectionMode"] == "produce" and dp["status"] == "ok" and dp["crop"] == "Orange" and dp["condition"] == "Rotten"
        assert img_get_prod.status_code == 200 and len(img_get_prod.content) > 1000
        print(f"[Produce E2E] {dp['crop']} / {dp['condition']} ({dp['confidence']}%) -> Cloudinary HTTP {img_get_prod.status_code}", flush=True)

        # 4. History & PATCH verification
        r_hist = HTTP.get(f"{base_be}/crop/history", headers=headers, params={"limit": 10}, timeout=15)
        assert r_hist.status_code == 200
        recs = r_hist.json()["records"]
        modes_found = sorted({r["analysis"].get("detectionMode") for r in recs if r.get("analysis")})
        assert len(recs) == 2 and modes_found == ["leaf", "produce"], f"Unexpected history: {recs}"

        r_patch = HTTP.patch(f"{base_be}/crop/history/{dp['imageId']}", headers=headers, json={
            "detectionMode": "produce",
            "status": "ok",
            "crop": "Orange",
            "cropConfidence": 98.5,
            "condition": "Rotten",
            "disease": "Rotten",
            "confidence": 96.8,
            "severity": "High",
            "recommendation": "Verified via PATCH test.",
            "isHealthy": False,
        }, timeout=15)
        assert r_patch.status_code == 200, r_patch.text
        r_hist2 = HTTP.get(f"{base_be}/crop/history", headers=headers, params={"limit": 10}, timeout=15)
        patched_rec = next(r for r in r_hist2.json()["records"] if r["imageId"] == dp["imageId"])
        assert patched_rec["analysis"]["recommendation"] == "Verified via PATCH test."
        report["history_and_patch"] = {
            "history_count": len(recs),
            "modes_persisted": modes_found,
            "patch_status": r_patch.status_code,
            "patch_persisted": True,
        }
        report["cloudinary"]["leaf_url_retrieved"] = True
        report["cloudinary"]["produce_url_retrieved"] = True

        # 5. Error handling & file-size limits
        r_missing = HTTP.post(f"{base_be}/crop/upload", headers=headers, json={}, timeout=10)
        r_patch_404 = HTTP.patch(f"{base_be}/crop/history/nonexistent-id-000", headers=headers, json={
            "disease": "Healthy", "confidence": 90, "severity": "None", "recommendation": "Ok"
        }, timeout=10)
        r_ai_txt = HTTP.post(f"{base_be}/predict/produce", files={"file": ("bad.txt", b"not-an-image", "text/plain")}, timeout=15)
        r_ai_big = HTTP.post(f"{base_be}/predict/produce", files={"file": ("huge.jpg", b"0" * (12 * 1024 * 1024 + 100), "image/jpeg")}, timeout=15)
        report["error_handling"] = {
            "missing_image_status": r_missing.status_code,
            "patch_unknown_id_status": r_patch_404.status_code,
            "proxy_invalid_type_status": r_ai_txt.status_code,
            "proxy_oversized_12mb_status": r_ai_big.status_code,
        }
        assert r_missing.status_code == 400 and r_patch_404.status_code == 404
        assert r_ai_txt.status_code == 400 and r_ai_big.status_code == 413

        # 6. Phase 5: Probe currently deployed Render endpoints + CORS headers
        for tag, url, origin in (
            ("render_backend_health_capacitor_cors", "https://smartagri-o2gw.onrender.com/api/health", "capacitor://localhost"),
            ("render_backend_health_local_cors", "https://smartagri-o2gw.onrender.com/api/health", "http://localhost"),
            ("render_ai_healthz", "https://smartagri-ai-78su.onrender.com/healthz", "capacitor://localhost"),
            ("render_ai_crops", "https://smartagri-ai-78su.onrender.com/crops", "capacitor://localhost"),
            ("render_ai_produce", "https://smartagri-ai-78su.onrender.com/produce", "capacitor://localhost"),
        ):
            try:
                rr = requests.get(url, headers={"Origin": origin}, timeout=30)
                report["render_live"][tag] = {
                    "status": rr.status_code,
                    "acao": rr.headers.get("access-control-allow-origin"),
                    "body_preview": rr.text[:200],
                }
            except Exception as ex:
                report["render_live"][tag] = {"error": repr(ex)}

    finally:
        for p in procs:
            try:
                p.terminate()
                p.wait(timeout=4)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        for fh in (f_ai, f_be):
            try:
                fh.close()
            except Exception:
                pass

        # Clean up ephemeral test records & Cloudinary assets cleanly inside backend
        cleanup_js = r"""
require('dotenv').config();
const mongoose = require('mongoose');
const { v2: cloudinary } = require('cloudinary');
(async () => {
  cloudinary.config({
    cloud_name: process.env.CLOUDINARY_CLOUD_NAME,
    api_key: process.env.CLOUDINARY_API_KEY,
    api_secret: process.env.CLOUDINARY_API_SECRET,
  });
  await mongoose.connect(process.env.MONGODB_URI);
  const User = mongoose.model('User', new mongoose.Schema({ email: String }));
  const CropImage = mongoose.model('CropImage', new mongoose.Schema({ ownerId: mongoose.Schema.Types.ObjectId, publicId: String }));
  const DiseaseAnalysis = mongoose.model('DiseaseAnalysis', new mongoose.Schema({ ownerId: mongoose.Schema.Types.ObjectId }));
  const u = await User.findOne({ email: process.env.CLEANUP_EMAIL });
  let delImgs = 0, delAnal = 0, delCloud = 0;
  if (u) {
    const imgs = await CropImage.find({ ownerId: u._id });
    for (const img of imgs) {
      if (img.publicId) {
        const res = await cloudinary.uploader.destroy(img.publicId);
        if (res && res.result === 'ok') delCloud++;
      }
    }
    delAnal = (await DiseaseAnalysis.deleteMany({ ownerId: u._id })).deletedCount || 0;
    delImgs = (await CropImage.deleteMany({ ownerId: u._id })).deletedCount || 0;
    await User.deleteOne({ _id: u._id });
  }
  await mongoose.disconnect();
  console.log(JSON.stringify({ deletedUsers: u ? 1 : 0, deletedCropImages: delImgs, deletedAnalyses: delAnal, deletedCloudinary: delCloud }));
})();
"""
        cp = subprocess.run(
            ["node", "-e", cleanup_js],
            cwd=BACKEND_DIR,
            env={**os.environ, "CLEANUP_EMAIL": cleanup_email},
            capture_output=True, text=True, timeout=30,
        )
        try:
            report["cleanup"] = json.loads(cp.stdout.strip().splitlines()[-1]) if cp.stdout.strip() else {"rc": cp.returncode, "err": cp.stderr[:200]}
        except Exception:
            report["cleanup"] = {"rc": cp.returncode, "out": cp.stdout[:200], "err": cp.stderr[:200]}

        os.makedirs(os.path.dirname(REPORT_OUT), exist_ok=True)
        with open(REPORT_OUT, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print("Report saved ->", REPORT_OUT, flush=True)


if __name__ == "__main__":
    main()
