from __future__ import annotations

import math

import pandas as pd

from pipeline.maaamet_connector import MaaAmetConnector


ESTONIA_BOUNDS = {
    "min_lat": 57.4,
    "max_lat": 59.9,
    "min_lon": 21.5,
    "max_lon": 28.3,
}


def coordinates_in_estonia(latitude: float | None, longitude: float | None) -> bool:
    if latitude is None or longitude is None:
        return False
    return (
        ESTONIA_BOUNDS["min_lat"] <= latitude <= ESTONIA_BOUNDS["max_lat"]
        and ESTONIA_BOUNDS["min_lon"] <= longitude <= ESTONIA_BOUNDS["max_lon"]
    )


def apply_geocoding(frame: pd.DataFrame, connector: MaaAmetConnector | None = None) -> pd.DataFrame:
    connector = connector or MaaAmetConnector()
    enriched_records = []

    for record in frame.to_dict(orient="records"):
        latitude = record.get("latitude")
        longitude = record.get("longitude")

        if not coordinates_in_estonia(latitude, longitude):
            latitude = None
            longitude = None

        if latitude is None or longitude is None or not record.get("county") or not record.get("settlement"):
            candidate = connector.geocode(
                address=record.get("address"),
                cadastral_unit=record.get("cadastral_unit"),
                municipality=record.get("municipality"),
            )
            if candidate:
                latitude = latitude or float(candidate["latitude"])
                longitude = longitude or float(candidate["longitude"])
                record["county"] = record.get("county") or candidate.get("county")
                record["municipality"] = record.get("municipality") or candidate.get("municipality")
                record["settlement"] = record.get("settlement") or candidate.get("settlement")
                record["address"] = record.get("address") or candidate.get("address")
                record["cadastral_unit"] = record.get("cadastral_unit") or candidate.get("cadastral_unit")

        if latitude is not None and longitude is not None:
            record["latitude"] = round(float(latitude), 6)
            record["longitude"] = round(float(longitude), 6)
            record["geometry"] = f"POINT ({record['longitude']} {record['latitude']})"
        else:
            record["latitude"] = None
            record["longitude"] = None
            record["geometry"] = None

        enriched_records.append(record)

    return pd.DataFrame(enriched_records)


def haversine_km(
    latitude_a: float | None,
    longitude_a: float | None,
    latitude_b: float | None,
    longitude_b: float | None,
) -> float | None:
    if None in {latitude_a, longitude_a, latitude_b, longitude_b}:
        return None

    radius_km = 6371.0
    lat1, lon1, lat2, lon2 = map(math.radians, [latitude_a, longitude_a, latitude_b, longitude_b])
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    a = math.sin(delta_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius_km * c
