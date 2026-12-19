import requests
import time
import sys

ai_health = "https://smartagri-ai.onrender.com/healthz"
ai_predict = "https://smartagri-ai.onrender.com/predict/plant-disease"
proxy_predict = "https://smartagri-o2gw.onrender.com/api/predict/plant-disease"

image_path = r"C:\Projects\SmartAgri\datasets\plant_disease_raw\raw\color\Tomato___Early_blight\0012b9d2-2130-4a06-a834-b1f3af34f57e___RS_Erly.B 8389.JPG"

print(f"Waiting for Render deployment (polling healthz up to 5 minutes)...")
start = time.time()
deployed = False
for _ in range(60):
    try:
        res = requests.get(ai_health, timeout=10)
        if res.status_code == 200:
            print(f"Healthz returned 200 OK after {time.time() - start:.1f}s")
            print(res.text)
            deployed = True
            break
        print(f"Healthz status {res.status_code}, retrying...")
    except Exception as e:
        print(f"Healthz error {type(e).__name__}, retrying...")
    time.sleep(5)

if not deployed:
    print("Deployment timed out.")
    sys.exit(1)

def test_predict(url):
    print(f"\nTesting Prediction Endpoint: {url}")
    start_time = time.time()
    try:
        with open(image_path, "rb") as f:
            res = requests.post(url, files={"file": f}, timeout=120)
            duration = time.time() - start_time
            print(f"Status: {res.status_code}, Time: {duration:.2f}s")
            print(f"Response: {res.text}")
    except Exception as e:
        print(f"Error: {e}")

test_predict(ai_predict)
test_predict(proxy_predict)
