"""Download the front-end libraries into app/static/vendor/ so the app works fully offline.

Run once with internet access:   python scripts/vendor_assets.py
The map TILES still need internet (or your own offline tile server); everything else becomes local.
"""
import os
import urllib.request

ROOT = os.path.join(os.path.dirname(__file__), "..", "app", "static", "vendor")
FILES = {
    "leaflet/leaflet.js": "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js",
    "leaflet/leaflet.css": "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
    "leaflet/images/marker-icon.png": "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png",
    "leaflet/images/marker-icon-2x.png": "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png",
    "leaflet/images/marker-shadow.png": "https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png",
    "leaflet/images/layers.png": "https://unpkg.com/leaflet@1.9.4/dist/images/layers.png",
    "leaflet/images/layers-2x.png": "https://unpkg.com/leaflet@1.9.4/dist/images/layers-2x.png",
    "leaflet-heat.js": "https://unpkg.com/leaflet.heat@0.2.0/dist/leaflet-heat.js",
    "chart.umd.min.js": "https://cdn.jsdelivr.net/npm/chart.js@4.4.3/dist/chart.umd.min.js",
}

for rel, url in FILES.items():
    dest = os.path.abspath(os.path.join(ROOT, rel))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    print(f"downloading {url}")
    urllib.request.urlretrieve(url, dest)
print("Done. Restart the app: pages now load libraries from /static/vendor/.")
