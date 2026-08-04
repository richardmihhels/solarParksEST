from __future__ import annotations

import json
from typing import Any

import pandas as pd

try:
    import geopandas as gpd
except ImportError:  # pragma: no cover - fallback path
    gpd = None

try:
    from shapely.geometry import Point, mapping
except ImportError:  # pragma: no cover - fallback path
    Point = None
    mapping = None


def _feature_geometry(latitude: float | None, longitude: float | None) -> dict[str, Any] | None:
    if latitude is None or longitude is None:
        return None
    if Point and mapping:
        return mapping(Point(longitude, latitude))
    return {"type": "Point", "coordinates": [longitude, latitude]}


def dataframe_to_geojson(frame: pd.DataFrame) -> dict[str, Any]:
    if gpd is not None and Point is not None and not frame.empty:
        geo_frame = gpd.GeoDataFrame(
            frame.drop(columns=["source_links", "alternative_names"], errors="ignore").copy(),
            geometry=[Point(lon, lat) if lat is not None and lon is not None else None for lat, lon in zip(frame["latitude"], frame["longitude"])],
            crs="EPSG:4326",
        )
        return json.loads(geo_frame.to_json())

    features = []
    for record in frame.to_dict(orient="records"):
        feature = {
            "type": "Feature",
            "geometry": _feature_geometry(record.get("latitude"), record.get("longitude")),
            "properties": {
                key: value
                for key, value in record.items()
                if key not in {"geometry"}
            },
        }
        features.append(feature)
    return {"type": "FeatureCollection", "features": features}


def main() -> None:
    from pipeline.merge_sources import build_master_dataset
    result = build_master_dataset()
    from pipeline.config import OUTPUT_GEOJSON

    OUTPUT_GEOJSON.write_text(json.dumps(dataframe_to_geojson(result.master_frame), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {len(result.master_frame)} park records to {OUTPUT_GEOJSON}")


if __name__ == "__main__":
    main()
