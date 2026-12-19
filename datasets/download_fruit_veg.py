"""
Download Fruit and Vegetable Disease (Healthy vs Rotten) from https://www.kaggle.com/dsv/8463025
into c:/Projects/SmartAgri/datasets/fruit_veg_raw without fabricated data.
"""
import os
import re
import sys
import zipfile
import requests

TARGET_URL = "https://www.kaggle.com/dsv/8463025"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATASETS_DIR = os.path.join(ROOT, "datasets")
ZIP_PATH = os.path.join(DATASETS_DIR, "fruit_veg_dataset.zip")
EXTRACT_DIR = os.path.join(DATASETS_DIR, "fruit_veg_raw")
CACHE_DIR = os.path.join(DATASETS_DIR, ".kagglehub_cache")


def resolve_slug(url: str) -> str:
    r = requests.get(url, allow_redirects=True, timeout=20, stream=True)
    final_url = r.url
    r.close()
    print(f"[Resolve] {url} -> {final_url} (HTTP {r.status_code})", flush=True)
    m = re.search(r"kaggle\.com/datasets/([^/?#]+/[^/?#]+)", final_url)
    if not m:
        raise RuntimeError(f"Could not extract dataset slug from {final_url}")
    return m.group(1)


def try_direct_zip(slug: str) -> bool:
    api_url = f"https://www.kaggle.com/api/v1/datasets/download/{slug}"
    print(f"[Direct] GET {api_url}", flush=True)
    with requests.get(api_url, stream=True, timeout=60, allow_redirects=True) as r:
        print(f"[Direct] HTTP {r.status_code} content-type={r.headers.get('content-type')} content-length={r.headers.get('content-length')}", flush=True)
        if r.status_code != 200:
            print(f"[Direct] body={r.text[:400]}", flush=True)
            return False
        ct = (r.headers.get("content-type") or "").lower()
        if "html" in ct:
            print(f"[Direct] Received HTML instead of archive: {r.text[:300]}", flush=True)
            return False
        total = int(r.headers.get("content-length") or 0)
        written = 0
        last_pct = -10
        with open(ZIP_PATH, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if not chunk:
                    continue
                f.write(chunk)
                written += len(chunk)
                if total > 0:
                    pct = int(written * 100 / total)
                    if pct >= last_pct + 10:
                        last_pct = pct
                        print(f"[Direct] Downloaded {written / (1024*1024):.1f} / {total / (1024*1024):.1f} MB ({pct}%)", flush=True)
        print(f"[Direct] Saved {ZIP_PATH} ({written} bytes)", flush=True)
        return zipfile.is_zipfile(ZIP_PATH)


def main():
    os.makedirs(DATASETS_DIR, exist_ok=True)
    slug = resolve_slug(TARGET_URL)
    print(f"[Slug] {slug}", flush=True)

    # First try public direct Kaggle dataset zip download
    ok = try_direct_zip(slug)
    if ok:
        print(f"[Extract] Extracting {ZIP_PATH} -> {EXTRACT_DIR}", flush=True)
        os.makedirs(EXTRACT_DIR, exist_ok=True)
        with zipfile.ZipFile(ZIP_PATH, "r") as zf:
            zf.extractall(EXTRACT_DIR)
        print("[Extract] Done.", flush=True)
        return

    # Fallback: try kagglehub (works unauthenticated on public datasets on modern kagglehub)
    print(f"[KaggleHub] Trying kagglehub.dataset_download('{slug}')...", flush=True)
    os.environ["KAGGLEHUB_CACHE"] = CACHE_DIR
    import kagglehub
    path = kagglehub.dataset_download(slug)
    print(f"[KaggleHub] Downloaded to: {path}", flush=True)


if __name__ == "__main__":
    main()
