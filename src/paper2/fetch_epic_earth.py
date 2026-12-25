"""Download and downsample a compact open NASA DSCOVR/EPIC Earth dataset.

Source: NASA Earth Polychromatic Imaging Camera (EPIC) aboard NOAA DSCOVR
(public domain, https://epic.gsfc.nasa.gov/api/natural/date/2026-03-20).
Saves compact 128x128 RGB full-disk frames plus centroid metadata and SHA-256
digest to results/paper2/earth_epic_20260320.{npz,json} for Paper II real-Earth
validation (clouds, bright deserts, continents, oceans, specular glint).
"""

import hashlib
import io
import json
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

DATE_STR = "2026-03-20"
API_URL = f"https://epic.gsfc.nasa.gov/api/natural/date/{DATE_STR}"
OUT_DIR = Path(__file__).resolve().parent.parent.parent / "results" / "paper2"


def fetch(target_size=128):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(API_URL, timeout=20) as r:
        meta = json.loads(r.read().decode())
    y, m, d = DATE_STR.split("-")
    frames = []
    centroids = []
    dates = []
    hashes = []
    img_names = []
    for entry in meta:
        name = entry["image"]
        url = f"https://epic.gsfc.nasa.gov/archive/natural/{y}/{m}/{d}/jpg/{name}.jpg"
        with urllib.request.urlopen(url, timeout=30) as r:
            raw = r.read()
        hashes.append(hashlib.sha256(raw).hexdigest()[:16])
        im = Image.open(io.BytesIO(raw)).convert("RGB").resize((target_size, target_size), Image.BICUBIC)
        arr = np.asarray(im, dtype=np.float32) / 255.0
        frames.append(arr)
        cc = entry["centroid_coordinates"]
        centroids.append([float(cc["lat"]), float(cc["lon"])])
        dates.append(entry["date"])
        img_names.append(name)
        print(f"fetched {name} ({entry['date']}) lat={cc['lat']:+5.1f} lon={cc['lon']:+6.1f} ({len(raw)//1024} KB)")

    cube = np.stack(frames, axis=0)  # (T, H, W, 3)
    npz_path = OUT_DIR / f"earth_epic_{DATE_STR.replace('-', '')}.npz"
    np.savez_compressed(
        npz_path,
        frames_rgb=cube,
        centroid_latlon=np.asarray(centroids, dtype=np.float64),
    )
    info = dict(
        source="NASA DSCOVR/EPIC Natural Color (public domain)",
        api_url=API_URL,
        date=DATE_STR,
        n_frames=len(frames),
        image_size=target_size,
        dates=dates,
        images=img_names,
        centroid_latlon=centroids,
        raw_sha256_prefix=hashes,
        npz_file=npz_path.name,
        npz_bytes=int(npz_path.stat().st_size),
    )
    jpath = OUT_DIR / f"earth_epic_{DATE_STR.replace('-', '')}.json"
    jpath.write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(f"saved {npz_path} ({npz_path.stat().st_size/1024:.1f} KB)")
    return info


if __name__ == "__main__":
    fetch(128)
