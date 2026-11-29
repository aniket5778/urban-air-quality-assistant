"""
Scientifically validated AQI Engine:
1. India CPCB National AQI:
   - Covers all 8 official pollutants: PM2.5, PM10, NO2, SO2, NH3, Pb (24h average), CO & O3 (8h max rolling average).
   - Enforces CPCB's >=16 valid hourly observations requirement per 24h period for sub-index publication.
   - Enforces >=3 valid pollutants including PM2.5 or PM10 for overall AQI.
2. US EPA AQI:
   - Covers PM2.5 (24h), PM10 (24h), O3 (8h up to AQI 300 AND 1h for AQI 101-500),
     CO (8h), NO2 (1h), SO2 (1h for AQI 0-200 AND 24h for AQI 201-500).
   - Applies official EPA concentration truncation prior to linear interpolation and nearest-integer rounding.
3. Station & Timestamp Integrity:
   - Prevents combining observations from different monitoring stations (station_id) into one AQI.
   - Rejects future-dated observations (>5 min ahead) and stale observation sets (>4h old when reject_stale=True).
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

# Official CPCB National AQI Breakpoints (all 8 pollutants)
CPCB_SPEC: dict[str, dict[str, Any]] = {
    "pm25": {
        "unit": "ug/m3",
        "averaging_hours": 24,
        "min_valid_hours_24h": 16,
        "breakpoints": [(0, 30, 0, 50), (31, 60, 51, 100), (61, 90, 101, 200), (91, 120, 201, 300), (121, 250, 301, 400), (251, 500, 401, 500)],
    },
    "pm10": {
        "unit": "ug/m3",
        "averaging_hours": 24,
        "min_valid_hours_24h": 16,
        "breakpoints": [(0, 50, 0, 50), (51, 100, 51, 100), (101, 250, 101, 200), (251, 350, 201, 300), (351, 430, 301, 400), (431, 600, 401, 500)],
    },
    "no2": {
        "unit": "ug/m3",
        "averaging_hours": 24,
        "min_valid_hours_24h": 16,
        "breakpoints": [(0, 40, 0, 50), (41, 80, 51, 100), (81, 180, 101, 200), (181, 280, 201, 300), (281, 400, 301, 400), (401, 800, 401, 500)],
    },
    "so2": {
        "unit": "ug/m3",
        "averaging_hours": 24,
        "min_valid_hours_24h": 16,
        "breakpoints": [(0, 40, 0, 50), (41, 80, 51, 100), (81, 380, 101, 200), (381, 800, 201, 300), (801, 1600, 301, 400), (1601, 2400, 401, 500)],
    },
    "nh3": {
        "unit": "ug/m3",
        "averaging_hours": 24,
        "min_valid_hours_24h": 16,
        "breakpoints": [(0, 200, 0, 50), (201, 400, 51, 100), (401, 800, 101, 200), (801, 1200, 201, 300), (1201, 1800, 301, 400), (1801, 2400, 401, 500)],
    },
    "pb": {
        "unit": "ug/m3",
        "averaging_hours": 24,
        "min_valid_hours_24h": 16,
        "breakpoints": [(0.0, 0.5, 0, 50), (0.51, 1.0, 51, 100), (1.1, 2.0, 101, 200), (2.1, 3.0, 201, 300), (3.1, 3.5, 301, 400), (3.51, 5.0, 401, 500)],
    },
    "co": {
        "unit": "mg/m3",
        "averaging_hours": 8,
        "min_valid_hours_24h": 16,
        "breakpoints": [(0.0, 1.0, 0, 50), (1.1, 2.0, 51, 100), (2.1, 10.0, 101, 200), (10.1, 17.0, 201, 300), (17.1, 34.0, 301, 400), (34.1, 50.0, 401, 500)],
    },
    "o3": {
        "unit": "ug/m3",
        "averaging_hours": 8,
        "min_valid_hours_24h": 16,
        "breakpoints": [(0, 50, 0, 50), (51, 100, 51, 100), (101, 168, 101, 200), (169, 208, 201, 300), (209, 748, 301, 400), (749, 1000, 401, 500)],
    },
}

# Official US EPA AQI Breakpoints including 1h O3 (>300) and 24h SO2 (>=200)
US_EPA_SPEC: dict[str, dict[str, Any]] = {
    "pm25": {
        "unit": "ug/m3",
        "window_hours": 24,
        "min_valid_hours": 18,
        "truncate_decimals": 1,
        "breakpoints": [(0.0, 9.0, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150), (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300), (225.5, 325.4, 301, 500)],
    },
    "pm10": {
        "unit": "ug/m3",
        "window_hours": 24,
        "min_valid_hours": 18,
        "truncate_decimals": 0,
        "breakpoints": [(0, 54, 0, 50), (55, 154, 51, 100), (155, 254, 101, 150), (255, 354, 151, 200), (355, 424, 201, 300), (425, 604, 301, 500)],
    },
    "o3": {
        "unit": "ppm",
        "window_hours": 8,
        "min_valid_hours": 6,
        "truncate_decimals": 3,
        "breakpoints": [(0.000, 0.054, 0, 50), (0.055, 0.070, 51, 100), (0.071, 0.085, 101, 150), (0.086, 0.105, 151, 200), (0.106, 0.200, 201, 300)],
        "alt_1h_breakpoints": [(0.125, 0.164, 101, 150), (0.165, 0.204, 151, 200), (0.205, 0.404, 201, 300), (0.405, 0.504, 301, 400), (0.505, 0.604, 401, 500)],
    },
    "co": {
        "unit": "ppm",
        "window_hours": 8,
        "min_valid_hours": 6,
        "truncate_decimals": 1,
        "breakpoints": [(0.0, 4.4, 0, 50), (4.5, 9.4, 51, 100), (9.5, 12.4, 101, 150), (12.5, 15.4, 151, 200), (15.5, 30.4, 201, 300), (30.5, 50.4, 301, 500)],
    },
    "so2": {
        "unit": "ppb",
        "window_hours": 1,
        "min_valid_hours": 1,
        "truncate_decimals": 0,
        "breakpoints": [(0, 35, 0, 50), (36, 75, 51, 100), (76, 185, 101, 150), (186, 304, 151, 200)],
        "alt_24h_min_hours": 18,
        "alt_24h_breakpoints": [(305, 604, 201, 300), (605, 804, 301, 400), (805, 1004, 401, 500)],
    },
    "no2": {
        "unit": "ppb",
        "window_hours": 1,
        "min_valid_hours": 1,
        "truncate_decimals": 0,
        "breakpoints": [(0, 53, 0, 50), (54, 100, 51, 100), (101, 360, 101, 150), (361, 649, 151, 200), (650, 1249, 201, 300), (1250, 2049, 301, 500)],
    },
}

UNIT_ALIASES = {
    "ug/m3": "ug/m3", "µg/m³": "ug/m3", "µg/m3": "ug/m3",
    "mg/m3": "mg/m3", "mg/m³": "mg/m3", "ppm": "ppm", "ppb": "ppb",
}

WHO_2021_GUIDELINES = [
    {"pollutant": "PM2.5", "unit": "ug/m3", "annual_guideline": 5, "short_term_guideline": 15, "short_term_period": "24-hour (99th percentile)"},
    {"pollutant": "PM10", "unit": "ug/m3", "annual_guideline": 15, "short_term_guideline": 45, "short_term_period": "24-hour (99th percentile)"},
    {"pollutant": "NO2", "unit": "ug/m3", "annual_guideline": 10, "short_term_guideline": 25, "short_term_period": "24-hour (99th percentile)"},
    {"pollutant": "O3", "unit": "ug/m3", "annual_guideline": None, "short_term_guideline": 100, "short_term_period": "8-hour daily maximum"},
]


@dataclass(frozen=True)
class PollutantObservation:
    pollutant: str
    value: float | None
    unit: str
    timestamp: str
    station_id: str | None = None
    sensor_id: str | None = None
    latitude: float | None = None
    longitude: float | None = None


def normalize_unit(unit: str) -> str:
    cleaned = unit.strip().lower()
    if cleaned not in UNIT_ALIASES:
        raise ValueError(f"Unsupported concentration unit: {unit!r}")
    return UNIT_ALIASES[cleaned]


def truncate_concentration(value: float, decimals: int) -> float:
    factor = 10 ** decimals
    return math.floor(value * factor + 1e-12) / factor


def _interpolate_sub_index(conc: float, breakpoints: list[tuple[float, float, int, int]]) -> tuple[int, bool]:
    if conc < 0 or not math.isfinite(conc):
        raise ValueError(f"Invalid pollutant concentration: {conc}")
    for c_lo, c_hi, i_lo, i_hi in breakpoints:
        if c_lo <= conc <= c_hi:
            return round(((i_hi - i_lo) / (c_hi - c_lo)) * (conc - c_lo) + i_lo), False
    if conc > breakpoints[-1][1]:
        return breakpoints[-1][3], True
    for idx in range(len(breakpoints) - 1):
        if breakpoints[idx][1] < conc < breakpoints[idx + 1][0]:
            return breakpoints[idx][3], False
    return 0, False


def classify_aqi(aqi: int, standard: str = "IN_CPCB", beyond_scale: bool = False) -> dict[str, Any]:
    if aqi < 0:
        raise ValueError("AQI must be non-negative.")
    std = standard.upper()
    if beyond_scale:
        cat = "Severe (Beyond Scale)" if std == "IN_CPCB" else "Hazardous (Beyond Scale)"
        return {"category": cat, "severity": "critical", "beyond_scale": True, "guidance": "Concentration exceeds upper AQI scale boundary. Take urgent exposure-reduction precautions."}
    if std == "IN_CPCB":
        if aqi <= 50: return {"category": "Good", "severity": "low", "beyond_scale": False, "guidance": "Normal outdoor activity is generally suitable."}
        if aqi <= 100: return {"category": "Satisfactory", "severity": "low", "beyond_scale": False, "guidance": "Minor discomfort possible for unusually sensitive people."}
        if aqi <= 200: return {"category": "Moderate", "severity": "moderate", "beyond_scale": False, "guidance": "Sensitive groups should limit prolonged heavy outdoor exertion."}
        if aqi <= 300: return {"category": "Poor", "severity": "high", "beyond_scale": False, "guidance": "Reduce prolonged outdoor exertion and manage indoor pollution sources."}
        if aqi <= 400: return {"category": "Very Poor", "severity": "very_high", "beyond_scale": False, "guidance": "Avoid strenuous outdoor activity; shift exercise indoors."}
        return {"category": "Severe", "severity": "critical", "beyond_scale": False, "guidance": "Urgent exposure reduction: avoid outdoor exertion and protect vulnerable family members."}
    if std == "US_EPA":
        if aqi <= 50: return {"category": "Good", "severity": "low", "beyond_scale": False, "guidance": "Air quality poses little or no risk."}
        if aqi <= 100: return {"category": "Moderate", "severity": "moderate", "beyond_scale": False, "guidance": "Unusually sensitive people should consider reducing prolonged outdoor exertion."}
        if aqi <= 150: return {"category": "Unhealthy for Sensitive Groups", "severity": "moderate_high", "beyond_scale": False, "guidance": "Sensitive groups should reduce prolonged or heavy outdoor exertion."}
        if aqi <= 200: return {"category": "Unhealthy", "severity": "high", "beyond_scale": False, "guidance": "Everyone should reduce prolonged or heavy outdoor exertion."}
        if aqi <= 300: return {"category": "Very Unhealthy", "severity": "very_high", "beyond_scale": False, "guidance": "Health alert: avoid prolonged outdoor exertion."}
        return {"category": "Hazardous", "severity": "critical", "beyond_scale": False, "guidance": "Emergency conditions: avoid all outdoor physical activity."}
    raise ValueError(f"Unsupported AQI standard: {standard}")


def evaluate_freshness(measurement_timestamp_iso: str | None, now: datetime | None = None) -> dict[str, Any]:
    if not measurement_timestamp_iso:
        return {"freshness": "unavailable", "age_minutes": None, "warning": "Missing measurement timestamp."}
    now = now or datetime.now(timezone.utc)
    try:
        ts = datetime.fromisoformat(measurement_timestamp_iso.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
    except ValueError:
        return {"freshness": "unavailable", "age_minutes": None, "warning": "Invalid measurement timestamp."}
    delta_mins = (now - ts).total_seconds() / 60.0
    if delta_mins < -5.0:
        return {"freshness": "future_invalid", "age_minutes": round(delta_mins, 1), "warning": "Future-dated measurement timestamp rejected."}
    age_minutes = max(0.0, delta_mins)
    if age_minutes <= 90:
        return {"freshness": "fresh", "age_minutes": round(age_minutes, 1), "warning": None}
    if age_minutes <= 240:
        return {"freshness": "recently_updated", "age_minutes": round(age_minutes, 1), "warning": None}
    return {"freshness": "stale", "age_minutes": round(age_minutes, 1), "warning": f"Measurement is {round(age_minutes / 60, 1)} hours old. Do not treat as current."}


def calculate_aqi_from_observations(
    observations: list[PollutantObservation | dict[str, Any]],
    standard: str = "IN_CPCB",
    reference_time: datetime | None = None,
    reject_stale: bool = True,
) -> dict[str, Any]:
    std = standard.upper()
    if std not in {"IN_CPCB", "US_EPA"}:
        raise ValueError(f"Unsupported AQI standard: {standard}")
    spec_table = CPCB_SPEC if std == "IN_CPCB" else US_EPA_SPEC
    now_ref = reference_time or datetime.now(timezone.utc)

    station_ids: set[str] = set()
    parsed_obs: list[tuple[str, float, str, datetime]] = []

    for raw in observations:
        if isinstance(raw, PollutantObservation):
            p, val, unit, ts_str, st_id = raw.pollutant, raw.value, raw.unit, raw.timestamp, raw.station_id
        else:
            p, val, unit, ts_str, st_id = raw["pollutant"], raw.get("value"), raw["unit"], raw["timestamp"], raw.get("station_id")
        if st_id:
            station_ids.add(str(st_id))
        if val is None:
            continue
        p_key = p.strip().lower().replace(".", "")
        if p_key not in spec_table:
            continue
        norm_unit = normalize_unit(unit)
        expected_unit = spec_table[p_key]["unit"]
        if norm_unit != expected_unit:
            raise ValueError(f"Invalid unit for {p_key} under {std}: got {norm_unit!r}, expected {expected_unit!r}.")
        val_f = float(val)
        if val_f < 0 or not math.isfinite(val_f):
            raise ValueError(f"Invalid concentration for {p_key}: {val}")
        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        if ts > now_ref + timedelta(minutes=5):
            raise ValueError(f"Future-dated observation timestamp rejected: {ts_str}")
        parsed_obs.append((p_key, val_f, norm_unit, ts))

    if len(station_ids) > 1:
        raise ValueError(f"Cannot combine pollutant observations from multiple distinct stations ({sorted(station_ids)}) into one AQI.")

    if not parsed_obs:
        return {"status": "unavailable", "aqi": None, "category": "Unavailable", "standard": std, "dominant_pollutant": None, "sub_indices": {}, "rejected_pollutants": {}, "completeness_status": "no_valid_observations"}

    latest_ts = max(item[3] for item in parsed_obs)
    fresh = evaluate_freshness(latest_ts.isoformat(), now=now_ref)
    if reject_stale and fresh["freshness"] == "stale":
        return {
            "status": "stale_rejected",
            "aqi": None,
            "category": "Stale Data (AQI Not Published)",
            "standard": std,
            "dominant_pollutant": None,
            "sub_indices": {},
            "freshness": fresh,
            "completeness_status": "stale",
            "message": fresh["warning"],
        }

    by_pollutant: dict[str, dict[datetime, list[float]]] = {}
    for p_key, val_f, _, ts in parsed_obs:
        hour_bucket = ts.replace(minute=0, second=0, microsecond=0)
        by_pollutant.setdefault(p_key, {}).setdefault(hour_bucket, []).append(val_f)

    sub_indices: dict[str, dict[str, Any]] = {}
    rejected: dict[str, str] = {}

    for p_key, buckets in by_pollutant.items():
        spec = spec_table[p_key]
        if std == "IN_CPCB":
            # Enforce CPCB's >=16 valid hourly observations over the 24-hour period for ALL pollutants
            win_24_start = latest_ts - timedelta(hours=24)
            hrs_24 = sorted((hr, sum(vals) / len(vals)) for hr, vals in buckets.items() if win_24_start < hr <= latest_ts)
            if len(hrs_24) < spec["min_valid_hours_24h"]:
                rejected[p_key] = f"CPCB requires >=16 valid hours in 24h window (got {len(hrs_24)})."
                continue
            if spec["averaging_hours"] == 8:
                # Maximum 8-hour rolling average across the valid 24h period (requiring >=6 valid hours in an 8h block)
                best_8h = None
                for end_hr, _ in hrs_24:
                    block = [v for h, v in hrs_24 if end_hr - timedelta(hours=8) < h <= end_hr]
                    if len(block) >= 6:
                        avg8 = sum(block) / len(block)
                        if best_8h is None or avg8 > best_8h:
                            best_8h = avg8
                if best_8h is None:
                    rejected[p_key] = "No valid 8-hour rolling block (>=6 hours) found."
                    continue
                mean_conc = best_8h
            else:
                mean_conc = sum(v for _, v in hrs_24) / len(hrs_24)
            idx_val, is_beyond = _interpolate_sub_index(mean_conc, spec["breakpoints"])
            sub_indices[p_key] = {
                "sub_index": idx_val,
                "average_concentration": round(mean_conc, 3),
                "unit": spec["unit"],
                "averaging_hours": spec["averaging_hours"],
                "valid_hours_24h": len(hrs_24),
                "beyond_scale": is_beyond,
            }
        else:
            # US EPA AQI with alternative 1h O3 (>300) and 24h SO2 (>=200)
            candidates: list[tuple[int, bool, float, int]] = []
            # Primary window
            win_start = latest_ts - timedelta(hours=spec["window_hours"])
            in_win = [sum(vals) / len(vals) for hr, vals in buckets.items() if win_start < hr <= latest_ts]
            if len(in_win) >= spec["min_valid_hours"]:
                c_trunc = truncate_concentration(sum(in_win) / len(in_win), spec["truncate_decimals"])
                if p_key == "so2" and c_trunc > 304:
                    pass  # EPA requires 24-hour SO2 for AQI >= 200
                elif p_key == "o3" and c_trunc > 0.200:
                    pass  # EPA requires 1-hour O3 for AQI > 300
                else:
                    idx_val, is_beyond = _interpolate_sub_index(c_trunc, spec["breakpoints"])
                    candidates.append((idx_val, is_beyond, c_trunc, spec["window_hours"]))

            # Alternative 1-hour O3 (required for AQI > 300, also eligible for 101-300 if higher than 8h)
            if p_key == "o3":
                latest_1h_vals = [sum(vals) / len(vals) for hr, vals in buckets.items() if latest_ts - timedelta(hours=1) < hr <= latest_ts]
                if latest_1h_vals:
                    c1 = truncate_concentration(max(latest_1h_vals), spec["truncate_decimals"])
                    if c1 >= 0.125:
                        idx1, bey1 = _interpolate_sub_index(c1, spec["alt_1h_breakpoints"])
                        candidates.append((idx1, bey1, c1, 1))

            # Alternative 24-hour SO2 (required for AQI 201-500)
            if p_key == "so2":
                in_24 = [sum(vals) / len(vals) for hr, vals in buckets.items() if latest_ts - timedelta(hours=24) < hr <= latest_ts]
                if len(in_24) >= spec["alt_24h_min_hours"]:
                    c24 = truncate_concentration(sum(in_24) / len(in_24), spec["truncate_decimals"])
                    if c24 >= 305:
                        idx24, bey24 = _interpolate_sub_index(c24, spec["alt_24h_breakpoints"])
                        candidates.append((idx24, bey24, c24, 24))

            if not candidates:
                rejected[p_key] = f"Incomplete or out-of-window US EPA observations for {p_key}."
                continue
            best = max(candidates, key=lambda item: (item[1], item[0]))
            sub_indices[p_key] = {
                "sub_index": best[0],
                "average_concentration": round(best[2], 3),
                "unit": spec["unit"],
                "averaging_hours": best[3],
                "beyond_scale": best[1],
            }

    if std == "IN_CPCB":
        has_pm = ("pm25" in sub_indices) or ("pm10" in sub_indices)
        if len(sub_indices) < 3 or not has_pm:
            return {
                "status": "incomplete",
                "aqi": None,
                "category": "Unavailable (Incomplete CPCB Criteria)",
                "standard": std,
                "station_id": next(iter(station_ids), None),
                "dominant_pollutant": None,
                "sub_indices": sub_indices,
                "rejected_pollutants": rejected,
                "completeness_status": "incomplete_for_overall_cpcb_aqi",
            }
    elif not sub_indices:
        return {"status": "incomplete", "aqi": None, "category": "Unavailable (Incomplete Window)", "standard": std, "sub_indices": {}, "rejected_pollutants": rejected}

    dom = max(sub_indices, key=lambda k: (sub_indices[k]["beyond_scale"], sub_indices[k]["sub_index"]))
    overall_val = sub_indices[dom]["sub_index"]
    beyond = sub_indices[dom]["beyond_scale"]
    cls = classify_aqi(overall_val, std, beyond_scale=beyond)
    return {
        "status": "beyond_scale" if beyond else "independently_calculated",
        "aqi": overall_val,
        "category": cls["category"],
        "severity": cls["severity"],
        "beyond_scale": beyond,
        "guidance": cls["guidance"],
        "standard": std,
        "station_id": next(iter(station_ids), None),
        "dominant_pollutant": dom.upper(),
        "sub_indices": sub_indices,
        "rejected_pollutants": rejected,
        "freshness": fresh,
        "reference_timestamp": latest_ts.isoformat(),
        "completeness_status": "complete",
    }


COUNTRY_AQI_STANDARDS: dict[str, dict[str, str]] = {
    "IN": {"standard": "IN_CPCB", "label": "India National AQI (CPCB)"},
    "US": {"standard": "US_EPA", "label": "US EPA AQI"},
    "GB": {"standard": "UK_DAQI", "label": "UK Daily Air Quality Index (DAQI)"},
    "DE": {"standard": "EU_EAQI", "label": "European Air Quality Index (EAQI)"},
    "FR": {"standard": "EU_EAQI", "label": "European Air Quality Index (EAQI)"},
    "ES": {"standard": "EU_EAQI", "label": "European Air Quality Index (EAQI)"},
    "IT": {"standard": "EU_EAQI", "label": "European Air Quality Index (EAQI)"},
    "CA": {"standard": "CA_AQHI", "label": "Canada Air Quality Health Index (AQHI)"},
}


def map_country_to_aqi_standard(country_code: str) -> dict[str, str]:
    cc = (country_code or "").strip().upper()
    if cc in COUNTRY_AQI_STANDARDS:
        return COUNTRY_AQI_STANDARDS[cc]
    return {"standard": "WHO_GUIDELINE_REF", "label": "WHO 2021 Guideline Reference (National standard not configured)"}
