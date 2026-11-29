"""
Environmental Data Integration Layer:
- Strictly separates Station Observations (OpenAQ v3), Gridded Model Forecasts (Open-Meteo CAMS Global),
  and Official CPCB Station Data.
- Preserves missing values as None/null (never 0 or fictional defaults).
- Includes SO2, CO, and Relative Humidity in Open-Meteo forecast records.
- Accurately labels Open-Meteo CAMS Global (~45 km spatial resolution, 3-hour native temporal resolution,
  modelled instantaneous concentrations—not hourly averages or local measurements).
"""
from __future__ import annotations
import math
import os
from datetime import datetime, timezone
from typing import Any
import httpx
from app.services.aqi_engine import evaluate_freshness

OPEN_METEO_AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
OPEN_METEO_WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
OPENAQ_BASE_URL = "https://api.openaq.org/v3"


def parse_optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def validate_cpcb_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
        return {"provider": "CPCB", "status": "provider_response_received", "schema_valid": False, "measurements": []}
    validated_records = []
    for rec in payload["records"]:
        if not isinstance(rec, dict):
            continue
        station_id, station_name, pollutant, unit, ts = (
            rec.get("station_id"), rec.get("station_name"), rec.get("pollutant"), rec.get("unit"), rec.get("measurement_timestamp")
        )
        val = parse_optional_float(rec.get("value"))
        if not all([station_id, station_name, pollutant, unit, ts]) or val is None or val < 0 or val > 5000:
            continue
        freshness = evaluate_freshness(ts)
        if freshness["freshness"] in {"unavailable", "future_invalid"}:
            continue
        validated_records.append({
            "provider": "CPCB", "station_id": str(station_id), "station_name": str(station_name),
            "pollutant": str(pollutant).lower(), "value": val, "unit": str(unit),
            "measurement_timestamp": ts, "freshness": freshness["freshness"],
            "quality_status": "official_measurement" if freshness["freshness"] != "stale" else "stale",
        })
    if not validated_records:
        return {"provider": "CPCB", "status": "schema_validated", "schema_valid": True, "measurements": []}
    return {"provider": "CPCB", "status": "official_measurement", "schema_valid": True, "measurements": validated_records}


async def fetch_cpcb_official(lat: float, lon: float) -> dict[str, Any]:
    cpcb_key, cpcb_url = os.getenv("CPCB_API_KEY", ""), os.getenv("CPCB_API_URL", "")
    if not cpcb_key or not cpcb_url:
        return {"provider": "CPCB", "status": "provider_unavailable", "reason": "CPCB_API_KEY / CPCB_API_URL not configured.", "measurements": []}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.get(cpcb_url, params={"lat": lat, "lon": lon}, headers={"X-API-Key": cpcb_key})
            res.raise_for_status()
            return validate_cpcb_payload(res.json())
    except Exception as exc:
        return {"provider": "CPCB", "status": "provider_unavailable", "reason": f"CPCB request failed: {exc}", "measurements": []}


async def fetch_openaq_station_observations(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, Any]:
    api_key = os.getenv("OPENAQ_API_KEY", "")
    retrieval_ts = datetime.now(timezone.utc).isoformat()
    if not api_key:
        return {"provider": "OpenAQ v3", "data_type": "station_observation", "status": "provider_unavailable", "retrieval_timestamp": retrieval_ts, "observations": []}
    headers = {"X-API-Key": api_key}
    loc_res = await client.get(f"{OPENAQ_BASE_URL}/locations", params={"coordinates": f"{round(lat, 4)},{round(lon, 4)}", "radius": 15000, "limit": 50}, headers=headers)
    if loc_res.status_code != 200:
        return {"provider": "OpenAQ v3", "data_type": "station_observation", "status": "provider_unavailable", "retrieval_timestamp": retrieval_ts, "observations": []}
    ranked = []
    for loc in loc_res.json().get("results", []):
        coords = loc.get("coordinates") or {}
        if coords.get("latitude") is not None and coords.get("longitude") is not None:
            ranked.append((_haversine_km(lat, lon, float(coords["latitude"]), float(coords["longitude"])), loc))
    ranked.sort(key=lambda item: item[0])

    observations = []
    for dist_km, loc in ranked[:3]:
        coords = loc.get("coordinates") or {}
        for sensor in loc.get("sensors", []):
            param = sensor.get("parameter") or {}
            p_name = param.get("name")
            if p_name not in {"pm25", "pm10", "no2", "so2", "o3", "co"}:
                continue
            hrs_res = await client.get(f"{OPENAQ_BASE_URL}/sensors/{sensor['id']}/hours", params={"limit": 24}, headers=headers)
            if hrs_res.status_code != 200:
                continue
            for row in hrs_res.json().get("results", []):
                val = parse_optional_float(row.get("value"))
                ts = ((row.get("period") or {}).get("datetimeTo") or {}).get("utc")
                fresh = evaluate_freshness(ts)
                observations.append({
                    "provider": "OpenAQ v3", "data_type": "station_observation",
                    "station_id": str(loc["id"]), "station_name": loc.get("name", "Unknown Station"),
                    "sensor_id": str(sensor["id"]), "latitude": coords.get("latitude"), "longitude": coords.get("longitude"),
                    "distance_km": round(dist_km, 2), "pollutant": p_name, "value": val,
                    "unit": param.get("units", "ug/m3"), "averaging_period": "1h",
                    "measurement_timestamp": ts, "retrieval_timestamp": retrieval_ts,
                    "quality_status": fresh["freshness"] if val is not None else "missing",
                })
    return {"provider": "OpenAQ v3", "data_type": "station_observation", "status": "measured" if observations else "unavailable", "retrieval_timestamp": retrieval_ts, "observations": observations}


async def fetch_environmental_data(lat: float, lon: float) -> dict[str, Any]:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid coordinates.")
    aq_params = {"latitude": lat, "longitude": lon, "hourly": "pm2_5,pm10,nitrogen_dioxide,sulphur_dioxide,carbon_monoxide,ozone", "forecast_days": 1, "timezone": "UTC"}
    wx_params = {"latitude": lat, "longitude": lon, "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m", "forecast_days": 1, "timezone": "UTC"}
    pblh_params = {"latitude": lat, "longitude": lon, "hourly": "boundary_layer_height", "forecast_days": 1, "timezone": "UTC"}
    retrieval_ts = datetime.now(timezone.utc).isoformat()
    async with httpx.AsyncClient(timeout=12.0) as client:
        aq_res = await client.get(OPEN_METEO_AQ_URL, params=aq_params)
        wx_res = await client.get(OPEN_METEO_WEATHER_URL, params=wx_params)
        pblh_map: dict[str, float | None] = {}
        try:
            pblh_res = await client.get(OPEN_METEO_WEATHER_URL, params=pblh_params)
            if pblh_res.status_code == 200:
                ph = pblh_res.json().get("hourly") or {}
                for t_val, b_val in zip(ph.get("time") or [], ph.get("boundary_layer_height") or []):
                    pblh_map[t_val] = parse_optional_float(b_val)
        except Exception:
            pblh_map = {}
        openaq_obs = await fetch_openaq_station_observations(client, lat, lon)
    aq_res.raise_for_status()
    wx_res.raise_for_status()
    aq_h = aq_res.json().get("hourly") or {}
    wx_h = wx_res.json().get("hourly") or {}
    aq_times, wx_times = aq_h.get("time") or [], wx_h.get("time") or []
    if not aq_times or aq_times != wx_times:
        raise ValueError("Mismatched or missing hourly forecast timestamps.")
    n = len(aq_times)

    def _get_opt(d: dict[str, Any], key: str, idx: int) -> float | None:
        arr = d.get(key)
        if arr is None:
            return None
        if len(arr) != n:
            raise ValueError(f"Array length mismatch for {key}.")
        return parse_optional_float(arr[idx])

    hourly_forecast = [
        {
            "timestamp": aq_times[i],
            "pm2_5": _get_opt(aq_h, "pm2_5", i),
            "pm10": _get_opt(aq_h, "pm10", i),
            "no2": _get_opt(aq_h, "nitrogen_dioxide", i),
            "so2": _get_opt(aq_h, "sulphur_dioxide", i),
            "co": _get_opt(aq_h, "carbon_monoxide", i),
            "o3": _get_opt(aq_h, "ozone", i),
            "temperature_c": _get_opt(wx_h, "temperature_2m", i),
            "relative_humidity_pct": _get_opt(wx_h, "relative_humidity_2m", i),
            "wind_speed_kmh": _get_opt(wx_h, "wind_speed_10m", i),
            "boundary_layer_height_m": pblh_map.get(aq_times[i], _get_opt(wx_h, "boundary_layer_height", i)),
            "value_representation": "modelled_instantaneous_concentration",
        }
        for i in range(n)
    ]

    return {
        "forecasts": {
            "provider": "Open-Meteo (CAMS Global)",
            "data_type": "gridded_model_forecast",
            "is_local_measurement": False,
            "spatial_resolution_km": 45,
            "native_temporal_resolution_hours": 3,
            "value_representation": "Modelled instantaneous concentrations (not hourly averages).",
            "retrieval_timestamp": retrieval_ts,
            "spatial_limitation": "Open-Meteo CAMS Global forecast (~45 km spatial resolution, 3-hour native temporal resolution); modelled instantaneous values, not local station averages.",
            "hourly": hourly_forecast,
        },
        "observations": openaq_obs,
    }


def compare_environmental_sources(source_a: dict[str, Any], source_b: dict[str, Any]) -> dict[str, Any]:
    reasons = []
    if source_a.get("data_type") != "station_observation" or source_b.get("data_type") != "station_observation":
        reasons.append("Cannot treat a gridded model forecast and a point station observation as a measurement conflict.")
    if (source_a.get("pollutant") or "").lower() != (source_b.get("pollutant") or "").lower():
        reasons.append("Different pollutants cannot be compared.")
    if (source_a.get("unit") or "").lower() != (source_b.get("unit") or "").lower():
        reasons.append("Incompatible measurement units.")
    if source_a.get("averaging_period") != source_b.get("averaging_period"):
        reasons.append("Incompatible averaging periods.")
    ts_a, ts_b = source_a.get("measurement_timestamp"), source_b.get("measurement_timestamp")
    if ts_a and ts_b:
        if abs((datetime.fromisoformat(ts_a.replace("Z", "+00:00")) - datetime.fromisoformat(ts_b.replace("Z", "+00:00"))).total_seconds()) > 3600:
            reasons.append("Measurement timestamps differ by more than 60 minutes.")
    else:
        reasons.append("Missing measurement timestamp(s).")
    if reasons:
        return {"comparable": False, "conflict_detected": False, "reasons": reasons, "sources": [source_a, source_b]}
    val_a, val_b = parse_optional_float(source_a.get("value")), parse_optional_float(source_b.get("value"))
    if val_a is None or val_b is None:
        return {"comparable": False, "conflict_detected": False, "reasons": ["Missing numeric value(s)."], "sources": [source_a, source_b]}
    abs_diff = round(abs(val_a - val_b), 2)
    rel_diff_pct = round((abs_diff / max(val_a, val_b, 0.1)) * 100, 1)
    conflict = abs_diff >= 25.0 and rel_diff_pct >= 35.0
    return {"comparable": True, "conflict_detected": conflict, "absolute_difference": abs_diff, "relative_difference_pct": rel_diff_pct, "sources": [source_a, source_b]}
