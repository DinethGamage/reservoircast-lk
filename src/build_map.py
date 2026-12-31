"""
Extra step: build the 3D shape of Sri Lanka for the app's map.

  - Real ground height: AWS Terrain Tiles (public elevation data)
  - Coastline: Natural Earth (public domain)

The result, app/map3d/terrain.json, is already in the project.
You only need this script if you want to build the map again.

Run it from the project folder:
    python src/build_map.py
"""

import base64
import json
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "map"
OUT = ROOT / "app" / "map3d" / "terrain.json"

ZOOM, TILES_X, TILES_Y = 8, range(184, 187), range(120, 124)
TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
COAST_URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/"
             "geojson/ne_10m_admin_0_countries.geojson")

WEST, EAST, SOUTH, NORTH = 79.2, 82.35, 5.5, 10.2
STEP = 0.0125                 # degrees between grid points (about 1.4 km)
HEIGHT = 1.1                  # map units for 1 km. Mountains look about 12 times taller than real life.


def download(url, path):
    if not path.exists():
        reply = requests.get(url, timeout=60)
        reply.raise_for_status()
        path.write_bytes(reply.content)
    return path


def load_elevation(lons, lats):
    """Ground height in metres at every grid point."""
    rows = []
    for y in TILES_Y:
        row = []
        for x in TILES_X:
            file = download(TILE_URL.format(z=ZOOM, x=x, y=y), RAW / f"{ZOOM}_{x}_{y}.png")
            red, green, blue = np.moveaxis(np.asarray(Image.open(file).convert("RGB"), float), 2, 0)
            row.append(red * 256 + green + blue / 256 - 32768)   # how these tiles store height
        rows.append(np.hstack(row))
    metres = gaussian_filter(np.vstack(rows), 1)

    # Longitude and latitude -> pixel position inside the joined tiles
    size = 256 * 2 ** ZOOM
    column = (lons + 180) / 360 * size - TILES_X[0] * 256
    angle = np.radians(lats)
    row = (1 - np.arcsinh(np.tan(angle)) / np.pi) / 2 * size - TILES_Y[0] * 256
    grid = np.meshgrid(row, column, indexing="ij")
    return map_coordinates(metres, grid, order=1, mode="nearest")


def load_land(lons, lats):
    """1 on land, 0 in the sea, and in between near the coast."""
    countries = json.loads(download(COAST_URL, RAW / "countries.geojson").read_text(encoding="utf-8"))
    shape = next(f["geometry"] for f in countries["features"] if f["properties"]["ADMIN"] == "Sri Lanka")
    detail = 4                # draw 4 times larger, then shrink, for a smooth coast
    image = Image.new("L", (len(lons) * detail, len(lats) * detail))
    for polygon in shape["coordinates"]:
        points = [((lon - WEST) / STEP * detail, (NORTH - lat) / STEP * detail) for lon, lat in polygon[0]]
        ImageDraw.Draw(image).polygon(points, fill=255)
    return np.asarray(image.resize((len(lons), len(lats)), Image.Resampling.BOX), float) / 255


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    lons = np.arange(WEST, EAST, STEP)
    lats = np.arange(NORTH, SOUTH, -STEP)      # north first
    metres, land = load_elevation(lons, lats), load_land(lons, lats)

    coast = gaussian_filter(land, 0.6)
    shelf = gaussian_filter(land, 9)           # shallow water around the island
    ground = 0.12 + np.maximum(metres, 0) / 1000 * HEIGHT
    sea = -0.02 - 0.3 * (1 - shelf)
    height = np.where(coast > 0.5, ground * np.clip((coast - 0.5) * 4, 0, 1),
                      sea * np.clip((0.5 - coast) * 4, 0, 1))

    low, high = float(height.min()), float(height.max())
    packed = ((height - low) / (high - low) * 65535).round().astype("<u2")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "west": WEST, "north": NORTH, "step": STEP, "columns": len(lons), "rows": len(lats),
        "low": round(low, 4), "high": round(high, 4),
        "heights": base64.b64encode(packed.tobytes()).decode(),
    }), encoding="utf-8")
    print(f"Saved {OUT.name}: {len(lons)} x {len(lats)} points, highest land {metres[land > 0.5].max():,.0f} m, "
          f"{OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
