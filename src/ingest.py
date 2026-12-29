import json
from pathlib import Path
import geopandas as gpd
import pandas as pd
import pystac_client
import planetary_computer
import rioxarray
from shapely.geometry import box

RAW_DIR = Path("data/raw")
PROC_DIR = Path("data/processed")
RAW_DIR.mkdir(parents=True, exist_ok=True)
PROC_DIR.mkdir(parents=True, exist_ok=True)

# Region Hannover bounding box (WGS84: min_lon, min_lat, max_lon, max_lat)
BBOX = [9.25, 52.10, 10.25, 52.65]
AOI_GEOJSON = box(*BBOX).__geo_interface__

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"

def main():
    print("Searching Microsoft Planetary Computer for summer Landsat 8/9 scenes...")
    catalog = pystac_client.Client.open(
        STAC_URL,
        modifier=planetary_computer.sign_inplace,
    )

   # Search centered on Hannover city center so the tile covers the entire region
    search = catalog.search(
        collections=["landsat-c2-l2"],
        intersects={"type": "Point", "coordinates": [9.73, 52.37]},
        datetime="2024-06-01/2026-08-31",
        query={
            "eo:cloud_cover": {"lt": 15},
            "platform": {"in": ["landsat-8", "landsat-9"]},
        },
        limit=25,
    )

    items = list(search.items())
    if not items:
        raise RuntimeError("No matching Landsat 8/9 scenes found. Try widening the date range or cloud_cover.")

    # Filter to peak summer months (June, July, August) and sort by lowest cloud cover
    summer_items = [
        it for it in items
        if it.datetime.month in (6, 7, 8)
    ]
    if not summer_items:
        summer_items = items

    summer_items.sort(key=lambda it: it.properties.get("eo:cloud_cover", 100))
    best = summer_items[0]

    meta = {
        "id": best.id,
        "platform": best.properties.get("platform"),
        "datetime": best.datetime.isoformat(),
        "cloud_cover_pct": round(best.properties.get("eo:cloud_cover", 0), 2),
        "bbox": BBOX,
    }
    print(f"Selected scene: {meta['id']}")
    print(f"  Platform:    {meta['platform']}")
    print(f"  Date:        {meta['datetime']}")
    print(f"  Cloud cover: {meta['cloud_cover_pct']}%")

    # Save metadata for modeling & README
    with open(PROC_DIR / "scene_meta.json", "w") as f:
        json.dump(meta, f, indent=2)

    # Download & clip required bands directly via COG streaming
    bands = ["lwir11", "red", "nir08", "qa_pixel"]
    for band in bands:
        out_path = RAW_DIR / f"hannover_{band}.tif"
        href = best.assets[band].href
        print(f"Clipping & saving band '{band}' -> {out_path} ...")
        da = rioxarray.open_rasterio(href, masked=False)
        clipped = da.rio.clip_box(*BBOX, crs="EPSG:4326")
        clipped.rio.to_raster(out_path, compress="deflate")

    print("\nDone! All Landsat bands saved to data/raw/ and metadata to data/processed/scene_meta.json.")

if __name__ == "__main__":
    main()