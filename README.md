# Region Hannover: Urban Heat Risk & Vulnerability Mapping

A geospatial climate-adaptation analysis quantifying Surface Urban Heat Island (SUHI) intensity, vegetation cooling, and composite heat risk across **Region Hannover, Germany** using Landsat 9 satellite imagery and an H3 spatial grid.

## Key Findings

- **Urban Median LST:** **41.2°C** (built-up areas, `NDVI < 0.35`)
- **Rural Median LST:** **28.8°C** (vegetated areas, `NDVI > 0.60`)
- **SUHI Intensity:** **+12.4°C** surface temperature gap between urban core and surrounding rural areas
- **Risk Distribution (6,047 H3 Res 8 Hexagons):**
  - **Low:** 1,811 hexes (29.9%)
  - **Moderate:** 2,150 hexes (35.6%)
  - **High:** 1,378 hexes (22.8%)
  - **Extreme:** 708 hexes (11.7%)

## Dashboard Preview

| Urban Heat Risk Index | Land Surface Temperature (LST °C) |
| :---: | :---: |
| ![Heat Risk Map](outputs/maps/heat_risk_map.png) | ![LST Map](outputs/maps/lst_map.png) |

## Methodology & Data

- **Satellite Data:** Landsat 9 Collection 2 Level-2, acquired **June 30, 2025** (**0.01% cloud cover**), streamed via **Microsoft Planetary Computer STAC API**.
- **Spatial Grid:** H3 Resolution 8 hexagons (**6,047** cells covering Region Hannover).
- **Spectral Indices:**
  - **LST (°C):** Computed from thermal band `ST_B10` using official Collection 2 scale factors with `QA_PIXEL` cloud/shadow/water masking.
  - **NDVI:** Computed from surface reflectance Red (`B4`) and NIR (`B5`) bands.
- **Composite Urban Heat Risk Index (0–100):** Weighted combination of **Heat Hazard / Mean LST (45%)**, **Lack of Cooling / Inverted NDVI (30%)**, and **Peak Heat Intensity / Max LST (25%)**.
- **Visualization:** Interactive web dashboard built with **Streamlit** and **pydeck**.

## Project Structure

- `src/ingest.py` — Queries Planetary Computer STAC and clips Landsat 9 bands to Region Hannover.
- `src/model_heat.py` — Computes QA-masked LST, NDVI, H3 Res 8 aggregations, and SUHI intensity.
- `src/vulnerability_index.py` — Calculates the composite Urban Heat Risk Index and classifies 4 risk tiers.
- `app/app.py` — Interactive Streamlit + pydeck dashboard.
- `outputs/maps/` — Dashboard map screenshots.
- `environment.yml` — Reproducible Conda environment.

## How to Run Locally
```bash
conda env create -f environment.yml
conda activate geo-heat-risk
python -u src/ingest.py
python -u src/model_heat.py
python -u src/vulnerability_index.py
streamlit run app/app.py

