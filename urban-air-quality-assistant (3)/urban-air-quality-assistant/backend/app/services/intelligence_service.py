"""
Deterministic Indoor Air, Family/Worker Protection, and Transport Emissions Engine.
"""
from __future__ import annotations
from typing import Any
from app.services.aqi_engine import classify_aqi

# Separated tailpipe vs upstream (well-to-tank / electricity generation) factors (kg CO2e per vehicle-km)
# Default reference: UK DEFRA 2024 / India CEA 2024 grid mix (user-configurable via actual fuel/kWh)
TRANSPORT_PROFILES: dict[str, dict[str, Any]] = {
    "walking": {"tailpipe_per_vkm": 0.0, "upstream_per_vkm": 0.0, "label": "Zero direct operational emissions", "source": "Direct operational boundary", "year": 2024},
    "cycling": {"tailpipe_per_vkm": 0.0, "upstream_per_vkm": 0.0, "label": "Zero direct operational emissions", "source": "Direct operational boundary", "year": 2024},
    "metro": {"tailpipe_per_vkm": 0.0, "upstream_per_vkm": 0.035, "label": "Electric urban rail (per passenger-km)", "source": "India GHG Program / CEA", "year": 2024, "per_passenger": True},
    "electric_bus": {"tailpipe_per_vkm": 0.0, "upstream_per_vkm": 0.045, "label": "Electric transit bus (per passenger-km)", "source": "India CEA grid-average estimate", "year": 2024, "per_passenger": True},
    "public_bus": {"tailpipe_per_vkm": 0.072, "upstream_per_vkm": 0.017, "label": "Diesel transit bus (per passenger-km)", "source": "DEFRA / India Transit avg", "year": 2024, "per_passenger": True},
    "petrol_car": {"tailpipe_per_vkm": 0.152, "upstream_per_vkm": 0.040, "label": "Average petrol passenger car", "source": "DEFRA 2024", "year": 2024, "per_passenger": False},
    "diesel_car": {"tailpipe_per_vkm": 0.138, "upstream_per_vkm": 0.033, "label": "Average diesel passenger car", "source": "DEFRA 2024", "year": 2024, "per_passenger": False},
    "ev_car": {"tailpipe_per_vkm": 0.0, "upstream_per_vkm": 0.095, "label": "Battery EV (India grid avg 0.71 kg/kWh @ 0.134 kWh/km)", "source": "India CEA 2024", "year": 2024, "per_passenger": False},
    "two_wheeler": {"tailpipe_per_vkm": 0.054, "upstream_per_vkm": 0.014, "label": "Petrol two-wheeler", "source": "India GHG Program", "year": 2024, "per_passenger": False},
}


def calculate_cadr_requirement(
    length_m: float,
    width_m: float,
    ceiling_height_m: float,
    target_ach: float,
    existing_cadr_m3h: float = 0.0,
    operating_speed_pct: float = 100.0,
) -> dict[str, Any]:
    if length_m <= 0 or width_m <= 0 or ceiling_height_m <= 0 or target_ach <= 0:
        raise ValueError("Room dimensions, ceiling height, and target ACH must be positive.")
    if existing_cadr_m3h < 0 or not (10.0 <= operating_speed_pct <= 100.0):
        raise ValueError("Existing CADR must be >= 0 and operating_speed_pct between 10 and 100.")

    area_m2 = round(length_m * width_m, 2)
    volume_m3 = round(area_m2 * ceiling_height_m, 2)
    required_cadr_m3h = round(volume_m3 * target_ach, 1)
    required_cadr_cfm = round(required_cadr_m3h * 0.588578, 1)
    effective_existing_cadr_m3h = round(existing_cadr_m3h * (operating_speed_pct / 100.0), 1)
    achieved_ach = round(effective_existing_cadr_m3h / volume_m3, 2) if volume_m3 > 0 else 0.0

    return {
        "room_area_m2": area_m2,
        "room_volume_m3": volume_m3,
        "target_ach": target_ach,
        "recommended_cadr_m3h": required_cadr_m3h,
        "recommended_cadr_cfm": required_cadr_cfm,
        "existing_effective_cadr_m3h": effective_existing_cadr_m3h,
        "existing_achieved_ach": achieved_ach,
        "meets_target": effective_existing_cadr_m3h >= required_cadr_m3h if existing_cadr_m3h > 0 else None,
        "formula": "CADR (m3/h) = Room Volume (m3) x Target ACH",
        "limitations": [
            "Actual indoor air cleaning depends on room leakage, purifier placement, filter age, airflow speed, and ongoing indoor sources.",
            "True HEPA filters capture particulate matter (PM2.5/PM10) but do not remove gaseous pollutants (NO2, O3, VOCs) without sufficient activated carbon.",
        ],
    }


def evaluate_indoor_guidance(
    has_purifier: bool,
    cooking_fuel: str,
    outdoor_aqi: int | None,
    indoor_pm25: float | None = None,
    uses_incense: bool = False,
    dampness_present: bool = False,
) -> dict[str, Any]:
    indoor_status = "measured" if indoor_pm25 is not None else "unmeasured"
    decision_note = (
        f"Measured indoor PM2.5 is {indoor_pm25} ug/m3 (verify sensor calibration and placement)."
        if indoor_pm25 is not None
        else "Indoor air quality is unmeasured. Never assume indoor air is clean without measurements."
    )

    actions = []
    if not has_purifier:
        actions.append({
            "tier": "Free / Low-Cost",
            "title": "Source control without an air purifier",
            "action": "Use wet mopping instead of dry sweeping, cover pots and run kitchen exhaust while cooking, and eliminate indoor incense/smoke.",
        })
    else:
        actions.append({
            "tier": "Filtration",
            "title": "Operate HEPA filtration matched to room volume",
            "action": "Run the purifier continuously at a sustainable airflow setting and inspect filters regularly. Remember HEPA targets particles, not gases.",
        })

    if cooking_fuel.lower() in {"biomass", "wood", "kerosene", "coal", "gas", "lpg"}:
        actions.append({
            "tier": "Source Control",
            "title": "Cooking exhaust and ventilation",
            "action": "Run a vented chimney/exhaust fan during and 15 minutes after cooking; never seal a room tightly while combustion appliances are operating.",
        })
    if uses_incense:
        actions.append({
            "tier": "Free",
            "title": "Eliminate indoor combustion smoke",
            "action": "Stop or relocate incense, candles, and mosquito coils to well-ventilated outdoor areas.",
        })
    if dampness_present:
        actions.append({
            "tier": "Moisture & Mold",
            "title": "Address dampness and mold sources",
            "action": "Repair leaks and improve bathroom/kitchen moisture extraction appropriate to your local climate to prevent mold growth.",
        })

    # Balanced ventilation advice considering BOTH indoor sources and outdoor AQI
    if outdoor_aqi is None:
        vent = "Outdoor air quality is unavailable; prioritize indoor source control and exhaust during cooking."
    elif outdoor_aqi > 200:
        vent = "Outdoor AQI is elevated, but do not seal rooms during active cooking or indoor combustion—use targeted exhaust first, then reduce outdoor infiltration when indoor sources are off."
    else:
        vent = "Use brief cross-ventilation when outdoor pollution is lower than indoor sources."

    return {
        "indoor_status": indoor_status,
        "decision_note": decision_note,
        "ventilation_guidance": vent,
        "recommended_actions": actions,
    }


def evaluate_family_and_worker_guidance(
    aqi: int | None,
    standard: str = "IN_CPCB",
    has_children: bool = False,
    has_older_adults: bool = False,
    outdoor_worker: bool = False,
    respiratory_sensitivity: bool = False,
) -> dict[str, Any]:
    if aqi is None:
        return {
            "status": "unavailable",
            "message": "Air quality information is currently unavailable. Follow general indoor source-control practices until verified data returns.",
            "profiles": [],
            "medical_disclaimer": "Informational guidance only; not medical diagnosis or treatment. For severe breathing difficulty or chest pain, contact local emergency services immediately.",
        }
    cls = classify_aqi(aqi, standard)
    profiles = []
    if has_children:
        profiles.append({"group": "Children & Schoolchildren", "guidance": "Adjust outdoor play timing/location based on hourly pollution and avoid high-traffic school corridors."})
    if has_older_adults:
        profiles.append({"group": "Senior Citizens", "guidance": "Limit strenuous outdoor exertion during high-pollution periods and keep prescribed care plans accessible."})
    if respiratory_sensitivity:
        profiles.append({"group": "Respiratory / Cardiovascular Sensitivity", "guidance": "Follow your clinician-provided action plan and monitor symptoms closely."})
    if outdoor_worker:
        profiles.append({
            "group": "Outdoor Workers",
            "guidance": "Use practical shift adjustments, scheduled breaks in cleaner indoor rest spaces, workplace dust suppression, and properly fitted certified N95/FFP2 respirators for particulates (noting respirators do not block gaseous pollutants).",
        })
    return {
        "status": "ok",
        "aqi": aqi,
        "standard": standard,
        "category": cls["category"],
        "general_guidance": cls["guidance"],
        "profiles": profiles,
        "medical_disclaimer": "Informational guidance only; never a substitute for medical diagnosis or prescribed treatment.",
    }


def calculate_emissions_impact(
    daily_distance_km: float,
    current_mode: str,
    sustainable_mode: str,
    days_per_week: int = 5,
    occupancy: int = 1,
    country: str = "IN",
    calculation_boundary: str = "well_to_wheel",
    actual_fuel_liters_per_day: float | None = None,
) -> dict[str, Any]:
    if daily_distance_km <= 0 or not (1 <= days_per_week <= 7) or occupancy < 1:
        raise ValueError("Distance must be positive, days_per_week 1-7, and occupancy >= 1.")
    cm, sm = current_mode.lower(), sustainable_mode.lower()
    if cm not in TRANSPORT_PROFILES or sm not in TRANSPORT_PROFILES:
        raise ValueError("Unsupported transport mode.")

    def _compute(mode: str, occ: int, fuel_l: float | None) -> dict[str, Any]:
        p = TRANSPORT_PROFILES[mode]
        if fuel_l is not None and mode in {"petrol_car", "diesel_car"}:
            # 2.31 kg CO2/L petrol tailpipe, 2.68 kg CO2/L diesel tailpipe
            tp_factor = 2.31 if mode == "petrol_car" else 2.68
            up_factor = 0.60 if mode == "petrol_car" else 0.63
            tailpipe = fuel_l * tp_factor
            upstream = fuel_l * up_factor
        else:
            tailpipe = daily_distance_km * p["tailpipe_per_vkm"]
            upstream = daily_distance_km * p["upstream_per_vkm"]
        total = tailpipe if calculation_boundary == "tank_to_wheel" else (tailpipe + upstream)
        per_pax = total if p.get("per_passenger") else (total / occ)
        return {
            "mode": mode,
            "label": p["label"],
            "tailpipe_co2_kg": round(tailpipe, 3),
            "upstream_co2_kg": round(upstream, 3),
            "total_daily_co2_kg": round(total, 3),
            "per_passenger_daily_co2_kg": round(per_pax, 3),
            "source": p["source"],
            "year": p["year"],
        }

    before = _compute(cm, occupancy, actual_fuel_liters_per_day)
    after = _compute(sm, occupancy, None)
    daily_saved = round(before["per_passenger_daily_co2_kg"] - after["per_passenger_daily_co2_kg"], 3)
    annual_saved = round(daily_saved * days_per_week * 52, 2)

    return {
        "country": country,
        "calculation_boundary": calculation_boundary,
        "occupancy": occupancy,
        "before": before,
        "after": after,
        "daily_passenger_co2_saved_kg": daily_saved,
        "annual_passenger_co2_saved_kg": annual_saved,
        "local_pollutant_note": "CO2 calculations measure greenhouse gases and are strictly separate from local tailpipe PM2.5/NO2 emissions and neighborhood AQI.",
        "uncertainty_note": "Distance-based factors carry ~15-25% uncertainty depending on vehicle age, driving cycle, occupancy, and regional electricity mix.",
    }
