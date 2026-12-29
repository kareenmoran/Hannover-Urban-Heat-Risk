import json
from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st

st.set_page_config(
    page_title="Region Hannover — Urban Heat Risk",
    page_icon="🌡️",
    layout="wide",
)

PROC_DIR = Path("data/processed")
DATA_PATH = PROC_DIR / "hannover_heat_risk_h3.parquet"
META_PATH = PROC_DIR / "scene_meta.json"


@st.cache_data
def load_data():
    gdf = gpd.read_parquet(DATA_PATH)
    meta = {}
    if META_PATH.exists():
        with open(META_PATH) as f:
            meta = json.load(f)
    return gdf, meta


def color_lst(val):
    # Blue/teal (25°C) -> Yellow (35°C) -> Crimson (45°C+)
    t = float(np.clip((val - 25.0) / 20.0, 0.0, 1.0))
    if t < 0.5:
        u = t * 2
        return [int(44 + 211 * u), int(123 + 112 * u), int(182 - 122 * u), 185]
    u = (t - 0.5) * 2
    return [int(255 - 40 * u), int(235 - 205 * u), int(60 - 35 * u), 205]


def color_ndvi(val):
    # Gray/tan (0.1) -> Yellow-green (0.45) -> Dark green (0.85)
    t = float(np.clip((val - 0.1) / 0.75, 0.0, 1.0))
    return [int(190 - 155 * t), int(140 + 60 * t), int(95 - 50 * t), 190]


def color_risk(tier):
    palette = {
        "Low": [46, 160, 110, 155],
        "Moderate": [244, 211, 94, 175],
        "High": [242, 132, 47, 200],
        "Extreme": [208, 35, 35, 225],
    }
    return palette.get(str(tier), [150, 150, 150, 140])


gdf, meta = load_data()

# Sidebar controls
st.sidebar.title("Map Controls")
layer_choice = st.sidebar.radio(
    "Select Layer",
    [
        "Urban Heat Risk Index",
        "Land Surface Temp (LST °C)",
        "Vegetation (NDVI)",
    ],
)

tier_filter = st.sidebar.multiselect(
    "Filter Risk Tiers",
    ["Low", "Moderate", "High", "Extreme"],
    default=["Low", "Moderate", "High", "Extreme"],
)

filtered = gdf[gdf["risk_tier"].astype(str).isin(tier_filter)].copy()

# Header
st.title("Region Hannover: Urban Heat Risk & Vulnerability")
if meta:
    dt_str = meta.get("datetime", "")[:10]
    st.caption(
        f"Satellite Source: **{meta.get('platform', 'Landsat').upper()}** "
        f"| Scene Date: **{dt_str}** "
        f"| Cloud Cover: **{meta.get('cloud_cover_pct', 0)}%** "
        f"| Spatial Grid: **H3 Resolution 8 ({len(gdf):,} hexes)**"
    )

# KPI Row
urban_lst = gdf.loc[gdf["ndvi_mean"] < 0.35, "lst_mean"].median()
rural_lst = gdf.loc[gdf["ndvi_mean"] > 0.60, "lst_mean"].median()
suhi = urban_lst - rural_lst
extreme_pct = (gdf["risk_tier"] == "Extreme").mean() * 100

c1, c2, c3, c4 = st.columns(4)
c1.metric("Urban Median LST", f"{urban_lst:.1f}°C")
c2.metric("Rural Median LST", f"{rural_lst:.1f}°C")
c3.metric("SUHI Intensity", f"+{suhi:.1f}°C")
c4.metric("Extreme Risk Hexes", f"{(gdf['risk_tier'] == 'Extreme').sum():,} ({extreme_pct:.1f}%)")

# Assign colors & tooltip text
if layer_choice == "Urban Heat Risk Index":
    filtered["fill_color"] = filtered["risk_tier"].astype(str).apply(color_risk)
    tooltip_html = (
        "<b>Risk Tier:</b> {risk_tier} ({risk_score_str}/100)<br/>"
        "<b>LST Mean:</b> {lst_mean_str} °C<br/>"
        "<b>NDVI Mean:</b> {ndvi_mean_str}"
    )
elif layer_choice == "Land Surface Temp (LST °C)":
    filtered["fill_color"] = filtered["lst_mean"].apply(color_lst)
    tooltip_html = (
        "<b>LST Mean:</b> {lst_mean_str} °C<br/>"
        "<b>LST Max:</b> {lst_max_str} °C<br/>"
        "<b>Anomaly vs Rural:</b> +{lst_anomaly_str} °C"
    )
else:
    filtered["fill_color"] = filtered["ndvi_mean"].apply(color_ndvi)
    tooltip_html = (
        "<b>NDVI Mean:</b> {ndvi_mean_str}<br/>"
        "<b>LST Mean:</b> {lst_mean_str} °C<br/>"
        "<b>Risk Tier:</b> {risk_tier}"
    )

# Build pydeck layer using H3HexagonLayer
deck_df = filtered[
    ["h3_id", "lst_mean", "lst_max", "lst_anomaly_c", "ndvi_mean", "risk_score", "risk_tier", "fill_color"]
].copy()
deck_df["risk_score_str"] = deck_df["risk_score"].map("{:.1f}".format)
deck_df["lst_mean_str"] = deck_df["lst_mean"].map("{:.1f}".format)
deck_df["lst_max_str"] = deck_df["lst_max"].map("{:.1f}".format)
deck_df["lst_anomaly_str"] = deck_df["lst_anomaly_c"].map("{:.1f}".format)
deck_df["ndvi_mean_str"] = deck_df["ndvi_mean"].map("{:.2f}".format)

layer = pdk.Layer(
    "H3HexagonLayer",
    data=deck_df,
    get_hexagon="h3_id",
    get_fill_color="fill_color",
    pickable=True,
    auto_highlight=True,
    extruded=False,
    opacity=0.85,
)

view_state = pdk.ViewState(
    latitude=52.375,
    longitude=9.735,
    zoom=9.6,
    pitch=0,
)

st.pydeck_chart(
    pdk.Deck(
        layers=[layer],
        initial_view_state=view_state,
        map_style="https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
        tooltip={"html": tooltip_html, "style": {"backgroundColor": "#1e1e1e", "color": "white"}},
    ),
    use_container_width=True,
)