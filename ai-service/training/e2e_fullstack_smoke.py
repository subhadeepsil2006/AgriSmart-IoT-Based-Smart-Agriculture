"""
Live 3-tier full-stack integration test (Priority 6 & Priority 7):
Starts Python FastAPI AI Service (:8000), Node.js/Express Backend (:5000), and
built React Frontend preview (:4173) with log files (no pipe deadlock), probes all
endpoints including the Express -> FastAPI proxy chain, tests real PlantVillage
diseased/healthy leaves + real smartphone OOD photo + blurry image, saves JSON report
-> reports/multicrop/fullstack_live_smoke.json, and terminates all 3 servers cleanly.
"""
import io
import json
import os
import socket
import subprocess
import sys
import time

import pandas as pd
import requests
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
AI_DIR = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(AI_DIR, ".."))
BACKEND_DIR = os.path.join(ROOT, "backend")
FRONTEND_DIR = os.path.join(ROOT, "frontend")
DATASETS = os.path.join(ROOT, "datasets")
LOG_DIR = os.path.join(ROOT, "reports", "multicrop")
REPORT_OUT = os.path.join(LOG_DIR, "fullstack_live_smoke.json")


LOG_FILE = os.path.join(LOG_DIR, "smoke_progress.log")
HTTP = requests.Session()
HTTP.trust_env = False  # direct loopback to local child servers (skip proxy env for 127.0.0.1)


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as pf:
        pf.write(line + "\n")


def wait_for(name, url, proc, timeout=30):
    deadline = time.time() + timeout
    last_err = None
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"{name} exited early with code {proc.returncode}")
        try:
            r = HTTP.get(url, timeout=3)
            if r.status_code == 200:
                log(f"[READY] {name} -> {url} ({r.status_code})")
                return r
            last_err = f"HTTP {r.status_code}"
        except Exception as e:
            last_err = repr(e)
        time.sleep(0.5)
    raise RuntimeError(f"{name} did not become ready at {url}: {last_err}")


def post_image(url, filename, raw_bytes):
    r = HTTP.post(url, files={"file": (filename, raw_bytes, "image/jpeg")}, timeout=30)
    try:
        return r.status_code, r.json()
    except Exception:
        return r.status_code, {"raw": r.text[:300]}


def pick_port(preferred):
    for p in (preferred, preferred + 10, preferred + 20, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return s.getsockname()[1]
            except OSError:
                continue
    return preferred


def main():
    os.makedirs(LOG_DIR, exist_ok=True)
    open(LOG_FILE, "w", encoding="utf-8").close()
    ai_port = pick_port(8000)
    be_port = pick_port(5000)
    fe_port = pick_port(4173)
    log(f"Starting AI(:{ai_port}), Backend(:{be_port}), and Frontend(:{fe_port})...")
    env_ai = {**os.environ, "KERAS_HOME": os.path.join(ROOT, ".keras_home"), "TF_CPP_MIN_LOG_LEVEL": "2", "PYTHONUNBUFFERED": "1"}
    env_be = {**os.environ, "NODE_ENV": "development", "PORT": str(be_port), "AI_SERVICE_URL": f"http://127.0.0.1:{ai_port}"}

    log_handles = []
    procs = []
    try:
        f_ai = open(os.path.join(LOG_DIR, "smoke_ai.log"), "w", encoding="utf-8")
        f_be = open(os.path.join(LOG_DIR, "smoke_be.log"), "w", encoding="utf-8")
        f_fe = open(os.path.join(LOG_DIR, "smoke_fe.log"), "w", encoding="utf-8")
        log_handles.extend([f_ai, f_be, f_fe])

        p_ai = subprocess.Popen(
            [sys.executable, "-u", "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(ai_port)],
            cwd=AI_DIR, env=env_ai, stdout=f_ai, stderr=subprocess.STDOUT,
        )
        procs.append(("ai-service", p_ai))

        p_be = subprocess.Popen(
            ["node", "dist/index.js"],
            cwd=BACKEND_DIR, env=env_be, stdout=f_be, stderr=subprocess.STDOUT,
        )
        procs.append(("backend", p_be))

        vite_bin = os.path.join(FRONTEND_DIR, "node_modules", "vite", "bin", "vite.js")
        p_fe = subprocess.Popen(
            ["node", vite_bin, "preview", "--host", "127.0.0.1", "--port", str(fe_port), "--strictPort"],
            cwd=FRONTEND_DIR, env=os.environ, stdout=f_fe, stderr=subprocess.STDOUT,
        )
        procs.append(("frontend", p_fe))

        r_ai = wait_for("ai-service", f"http://127.0.0.1:{ai_port}/healthz", p_ai, 45)
        r_be = wait_for("backend", f"http://127.0.0.1:{be_port}/api/health", p_be, 30)
        r_fe = wait_for("frontend", f"http://127.0.0.1:{fe_port}/", p_fe, 30)

        results = {
            "ports": {"ai_service": ai_port, "backend": be_port, "frontend": fe_port},
            "health": {
                "ai_service": r_ai.json(),
                "backend": r_be.json(),
                "frontend_status": r_fe.status_code,
                "frontend_has_root": '<div id="root">' in r_fe.text,
            },
            "proxy_predictions": {},
        }

        proxy_url = f"http://127.0.0.1:{be_port}/api/predict/plant-disease"
        tdf = pd.read_csv(os.path.join(DATASETS, "plant_disease_splits", "test.csv"))

        samples = [
            ("tomato_early_blight", os.path.join(DATASETS, tdf[tdf["class_name"] == "Tomato___Early_blight"].iloc[0]["image_path"].replace("\\", "/"))),
            ("orange_hlb", os.path.join(DATASETS, tdf[tdf["class_name"] == "Orange___Haunglongbing_(Citrus_greening)"].iloc[0]["image_path"].replace("\\", "/"))),
            ("soybean_healthy", os.path.join(DATASETS, tdf[tdf["class_name"] == "Soybean___healthy"].iloc[0]["image_path"].replace("\\", "/"))),
            ("wheat_ood", os.path.join(DATASETS, "plant_disease_raw/raw/color/Wheat___Yellow_Rust/Image_1.jpg")),
            ("rice_ood", os.path.join(DATASETS, "plant_disease_raw/raw/color/Rice___Brown_Spot/Image_1.jpg")),
            ("smartphone_orange_fruit", r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797258772021_d51c3306.jpg"),
        ]

        for label, fp in samples:
            if not os.path.isfile(fp):
                log(f"[SKIP] missing {fp}")
                continue
            log(f"[TEST] POST proxy {label} ({os.path.basename(fp)})...")
            with open(fp, "rb") as f:
                code, body = post_image(proxy_url, os.path.basename(fp), f.read())
            log(f"       -> http={code} status={body.get('status')} crop={body.get('crop')} disease={body.get('disease')} conf={body.get('confidence')} ood={body.get('ood_similarity')}")
            results["proxy_predictions"][label] = {
                "http_status": code,
                "status": body.get("status"),
                "reason_code": body.get("reason_code"),
                "crop": body.get("crop"),
                "disease": body.get("disease"),
                "confidence": body.get("confidence"),
                "ood_similarity": body.get("ood_similarity"),
                "limitation": body.get("limitation"),
            }
            assert code == 200, f"{label} failed with {code}: {body}"

        with Image.open(samples[0][1]) as im:
            blurred = im.convert("RGB").filter(ImageFilter.GaussianBlur(radius=12))
            buf = io.BytesIO()
            blurred.save(buf, format="JPEG")
            code, body = post_image(proxy_url, "blurry.jpg", buf.getvalue())
            results["proxy_predictions"]["blurry_through_proxy"] = {
                "http_status": code,
                "status": body.get("status"),
                "reason_code": body.get("reason_code"),
            }
            assert code == 200 and body["status"] == "rejected"

        for ood_key in ("wheat_ood", "rice_ood", "smartphone_orange_fruit"):
            if ood_key in results["proxy_predictions"]:
                assert results["proxy_predictions"][ood_key]["status"] == "uncertain", results["proxy_predictions"][ood_key]

        # Test dedicated Fruit & Vegetable Detection proxy route (/api/predict/produce)
        produce_csv = os.path.join(DATASETS, "fruit_veg_splits", "test.csv")
        results["produce_proxy_predictions"] = {}
        if os.path.isfile(produce_csv):
            pdf = pd.read_csv(produce_csv)
            prod_proxy_url = f"http://127.0.0.1:{be_port}/api/predict/produce"
            prod_samples = [
                ("apple_healthy", os.path.join(DATASETS, pdf[pdf["class_folder"] == "Apple__Healthy"].iloc[0]["image_path"].replace("\\", "/"))),
                ("orange_rotten", os.path.join(DATASETS, pdf[pdf["class_folder"] == "Orange__Rotten"].iloc[0]["image_path"].replace("\\", "/"))),
                ("smartphone_orange_produce", r"C:\Users\susru\.gemini\antigravity\brain\58f22dad-b39e-4028-a7f2-65e16308b808\.user_uploaded\media_1797258772021_d51c3306.jpg"),
                ("leaf_sent_to_produce_ood", samples[0][1]),
            ]
            for label, fp in prod_samples:
                if not os.path.isfile(fp):
                    continue
                log(f"[TEST] POST produce proxy {label} ({os.path.basename(fp)})...")
                with open(fp, "rb") as f:
                    code, body = post_image(prod_proxy_url, os.path.basename(fp), f.read())
                log(f"       -> http={code} mode={body.get('detection_mode')} status={body.get('status')} produce={body.get('produce')} cond={body.get('condition')} conf={body.get('confidence')} ood={body.get('ood_similarity')}")
                results["produce_proxy_predictions"][label] = {
                    "http_status": code,
                    "detection_mode": body.get("detection_mode"),
                    "status": body.get("status"),
                    "reason_code": body.get("reason_code"),
                    "produce": body.get("produce"),
                    "condition": body.get("condition"),
                    "confidence": body.get("confidence"),
                    "ood_similarity": body.get("ood_similarity"),
                }
                assert code == 200, f"{label} failed with {code}: {body}"

        with open(REPORT_OUT, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
        log(f"FULLSTACK SMOKE PASS -> {REPORT_OUT}")
    except Exception as exc:
        log(f"FULLSTACK SMOKE FAILED: {exc!r}")
        raise
    finally:
        log("Terminating child processes...")
        for name, p in procs:
            try:
                p.terminate()
            except Exception:
                pass
        for name, p in procs:
            try:
                p.wait(timeout=3)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        for fh in log_handles:
            try:
                fh.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
