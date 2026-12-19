import requests, sys, time

url = "https://smartagri-ai.onrender.com/healthz"
print(f"Pinging {url}...")
start = time.time()
try:
    res = requests.get(url, timeout=180)
    print(f"Status: {res.status_code}")
    print(f"Time: {time.time() - start:.2f}s")
    print(f"Response: {res.text}")
except Exception as e:
    print(f"Error: {e}")
    sys.exit(1)
