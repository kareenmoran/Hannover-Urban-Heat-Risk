from pathlib import Path
import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import transform
from shapely.geometry import Polygon

RAW_DIR = Path("data/raw")
PROC_DIR = Path("data/processed")
PROC_DIR.mkdir(parents=True, exist_ok=True)

H3_RES = 8

def main():
    print("Loading clipped Landsat 9 bands...")
    with rasterio.open(RAW_DIR / "hannover_lwir11.tif") as src_lst:
        lst_dn = src_lst.read(1).astype("float32")
        profile = src_lst.profile.copy()
        crs = src_lst.crs
        transform_aff = src_lst.transform
        bounds = src_lst.bounds
        height, width = lst_dn.shape

    lons_b, lats_b = transform(crs, "EPSG:4326", [bounds.left, bounds.right], [bounds.bottom, bounds.top])
    print(f"  Raster shape: {width}x{height} px")
    print(f"  Lon/Lat span: lon [{min(lons_b):.3f}, {max(lons_b):.3f}], lat [{min(lats_b):.3f}, {max(lats_b):.3f}]")

    with rasterio.open(RAW_DIR / "hannover_red.tif") as src_red:
        red_dn = src_red.read(1).astype("float32")
    with rasterio.open(RAW_DIR / "hannover_nir08.tif") as src_nir:
        nir_dn = src_nir.read(1).astype("float32")
    with rasterio.open(RAW_DIR / "hannover_qa_pixel.tif") as src_qa:
        qa = src_qa.read(1)

    # Mask: fill (0), dilated cloud (bit 1), cirrus (bit 2), cloud (bit 3), shadow (bit 4), water (bit 7)
    bad_mask = (
        (lst_dn == 0)
        | (red_dn == 0)
        | (nir_dn == 0)
        | ((qa & (1 << 1)) != 0)
        | ((qa & (1 << 2)) != 0)
        | ((qa & (1 << 3)) != 0)
        | ((qa & (1 << 4)) != 0)
        | ((qa & (1 << 7)) != 0)
    )

    # Official Landsat Collection 2 Level-2 scaling
    lst_c = (lst_dn * 0.00341802 + 149.0) - 273.15
    red_sr = np.clip(red_dn * 0.0000275 - 0.2, 0.0, 1.0)
    nir_sr = np.clip(nir_dn * 0.0000275 - 0.2, 0.0, 1.0)

    denom = nir_sr + red_sr
    ndvi = np.full_like(denom, np.nan, dtype="float32")
    valid_denom = denom > 0
    ndvi[valid_denom] = (nir_sr[valid_denom] - red_sr[valid_denom]) / denom[valid_denom]

    # Apply QA mask and remove unphysical LST outliers
    lst_c[bad_mask | (lst_c < 0) | (lst_c > 65)] = np.nan
    ndvi[bad_mask | (ndvi < -1) | (ndvi > 1)] = np.nan

    # Save cleaned rasters
    profile.update(dtype="float32", nodata=np.nan, compress="deflate")
    with rasterio.open(PROC_DIR / "hannover_lst_c.tif", "w", **profile) as dst:
        dst.write(lst_c, 1)
    with rasterio.open(PROC_DIR / "hannover_ndvi.tif", "w", **profile) as dst:
        dst.write(ndvi, 1)

    print("Saved cleaned LST & NDVI GeoTIFFs to data/processed/.")
    print(f"  Region LST range:  {np.nanmin(lst_c):.1f}°C – {np.nanmax(lst_c):.1f}°C (median: {np.nanmedian(lst_c):.1f}°C)")
    print(f"  Region NDVI range: {np.nanmin(ndvi):.2f} – {np.nanmax(ndvi):.2f} (median: {np.nanmedian(ndvi):.2f})")

    # Use every valid pixel for full H3 Res 8 coverage
    print(f"\nAggregating valid pixels to H3 Resolution {H3_RES}...")
    r_v, c_v = np.where(~np.isnan(lst_c) & ~np.isnan(ndvi))
    print(f"  Valid pixels: {len(r_v):,}")

    xs, ys = rasterio.transform.xy(transform_aff, r_v, c_v)
    lons, lats = transform(crs, "EPSG:4326", xs, ys)
    h3_ids = [h3.latlng_to_cell(lat, lon, H3_RES) for lat, lon in zip(lats, lons)]

    df_pts = pd.DataFrame({
        "h3_id": h3_ids,
        "lst_c": lst_c[r_v, c_v],
        "ndvi": ndvi[r_v, c_v],
    })

    agg = (
        df_pts.groupby("h3_id")
        .agg(
            lst_mean=("lst_c", "mean"),
            lst_max=("lst_c", "max"),
            ndvi_mean=("ndvi", "mean"),
            pixel_count=("lst_c", "size"),
        )
        .reset_index()
    )

    agg = agg[agg["pixel_count"] >= 5].copy()

    # Calculate SUHI (use standard NDVI thresholds if enough hexes, else bottom/top 25% NDVI)
    urban_mask = agg["ndvi_mean"] < 0.35
    rural_mask = agg["ndvi_mean"] > 0.60
    if urban_mask.sum() >= 5 and rural_mask.sum() >= 5:
        urban_lst = agg.loc[urban_mask, "lst_mean"].median()
        rural_lst = agg.loc[rural_mask, "lst_mean"].median()
        method = "NDVI < 0.35 vs > 0.60"
    else:
        q25 = agg["ndvi_mean"].quantile(0.25)
        q75 = agg["ndvi_mean"].quantile(0.75)
        urban_lst = agg.loc[agg["ndvi_mean"] <= q25, "lst_mean"].median()
        rural_lst = agg.loc[agg["ndvi_mean"] >= q75, "lst_mean"].median()
        method = f"Low NDVI (≤{q25:.2f}) vs High NDVI (≥{q75:.2f})"

    suhi_c = urban_lst - rural_lst
    agg["lst_anomaly_c"] = agg["lst_mean"] - rural_lst

    print("\n--- SURFACE URBAN HEAT ISLAND (SUHI) SUMMARY ---")
    print(f"H3 Res {H3_RES} hexagons: {len(agg):,}")
    print(f"Comparison method:  {method}")
    print(f"Urban median LST:   {urban_lst:.1f}°C")
    print(f"Rural median LST:   {rural_lst:.1f}°C")
    print(f"SUHI Intensity:     +{suhi_c:.1f}°C")

    def h3_to_poly(hid):
        boundary = h3.cell_to_boundary(hid)
        return Polygon([(lon, lat) for lat, lon in boundary])

    gdf = gpd.GeoDataFrame(agg, geometry=[h3_to_poly(h) for h in agg["h3_id"]], crs="EPSG:4326")
    out_path = PROC_DIR / "hannover_heat_h3.parquet"
    gdf.to_parquet(out_path)
    print(f"Saved: {out_path}")

if __name__ == "__main__":
    main()