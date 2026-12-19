import requests, time

url = "https://smartagri-ai.onrender.com/predict/plant-disease"
file_path = r"C:\Projects\SmartAgri\datasets\plant_disease_raw\raw\color\Tomato___Early_blight\0012b9d2-2130-4a06-a834-b1f3af34f57e___RS_Erly.B 8389.JPG"

print(f"Testing {url}...")
start = time.time()
try:
    with open(file_path, "rb") as f:
        files = {"file": f}
        res = requests.post(url, files=files)
        print(f"Status: {res.status_code}")
        print(f"Time: {time.time() - start:.2f}s")
        print(f"Response: {res.text}")
except Exception as e:
    print(f"Error: {e}")
