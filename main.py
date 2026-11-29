from __future__ import annotations
from datetime import datetime, timezone
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.security import create_access_token, decode_access_token, hash_password, verify_password, sanitize_user_text
from app.database import repo
from app.services.aqi_engine import WHO_2021_GUIDELINES, calculate_aqi_from_observations
from app.services.env_data import fetch_cpcb_official, fetch_environmental_data
from app.services.intelligence_service import calculate_cadr_requirement, calculate_emissions_impact, evaluate_family_and_worker_guidance, evaluate_indoor_guidance
from app.services.ai_service import generate_aircare_response

settings = get_settings()
app = FastAPI(title=settings.app_name, version="3.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=120)
    city: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=80)


class LoginRequest(BaseModel):
    email: str
    password: str


class LocationCreateRequest(BaseModel):
    location_name: str = Field(..., min_length=2, max_length=120)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    aqi_standard: str = Field(default="IN_CPCB", pattern="^(IN_CPCB|US_EPA)$")


class DeviceRegisterRequest(BaseModel):
    fcm_token: str = Field(..., min_length=16)
    platform: str = Field(default="web", pattern="^(web|android|ios)$")


class ObservationInput(BaseModel):
    pollutant: str
    value: float | None = None
    unit: str
    timestamp: str
    station_id: str | None = None
    sensor_id: str | None = None
    latitude: float | None = None
    longitude: float | None = None


class AqiCalcRequest(BaseModel):
    observations: list[ObservationInput]
    standard: str = "IN_CPCB"
    reject_stale: bool = True


class IndoorAssessmentRequest(BaseModel):
    length_m: float = Field(..., gt=0)
    width_m: float = Field(..., gt=0)
    ceiling_height_m: float = Field(..., gt=0)
    target_ach: float = Field(..., gt=0)
    existing_cadr_m3h: float = Field(default=0.0, ge=0)
    operating_speed_pct: float = Field(default=100.0, ge=10, le=100)
    has_purifier: bool = False
    cooking_fuel: str = "lpg"
    outdoor_aqi: int | None = None
    indoor_pm25: float | None = None
    uses_incense: bool = False
    dampness_present: bool = False


class EmissionsCalcRequest(BaseModel):
    daily_distance_km: float = Field(..., gt=0)
    current_mode: str
    sustainable_mode: str
    days_per_week: int = Field(default=5, ge=1, le=7)
    occupancy: int = Field(default=1, ge=1)
    country: str = "IN"
    calculation_boundary: str = Field(default="well_to_wheel", pattern="^(well_to_wheel|tank_to_wheel)$")
    actual_fuel_liters_per_day: float | None = Field(default=None, gt=0)


class AiChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    location_id: str | None = None
    snapshot_id: str | None = None
    has_purifier: bool = False
    locale: str = "en"


class CommunityReportRequest(BaseModel):
    category: str = Field(..., pattern="^(waste_burning|traffic_gridlock|construction_dust|industrial_plume|road_dust)$")
    approximate_location: str = Field(..., min_length=2, max_length=120)
    description: str = Field(..., min_length=5, max_length=400)


def _require_user(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required.")
    payload = decode_access_token(authorization.split(" ", 1)[1], settings.jwt_secret)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    return payload["sub"]


@app.get("/health")
def health_check():
    return {"status": "ok", "database_backend": "postgresql" if repo.is_postgres else "sqlite", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.post("/api/v1/auth/register")
def register(req: RegisterRequest):
    email = req.email.strip().lower()
    if repo.get_user_by_email(email):
        raise HTTPException(status_code=409, detail="Account already exists.")
    uid = repo.create_user_with_profile(email, hash_password(req.password), sanitize_user_text(req.full_name, 120), sanitize_user_text(req.city, 120) if req.city else None, sanitize_user_text(req.country, 80) if req.country else None)
    return {"user_id": uid, "access_token": create_access_token(uid, email, settings.jwt_secret), "token_type": "bearer"}


@app.post("/api/v1/auth/login")
def login(req: LoginRequest):
    email = req.email.strip().lower()
    user = repo.get_user_by_email(email)
    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials.")
    return {"user_id": user["id"], "access_token": create_access_token(user["id"], email, settings.jwt_secret), "token_type": "bearer"}


@app.get("/api/v1/users/profile/{user_id}")
def get_user_profile(user_id: str, authorization: str | None = Header(default=None)):
    if _require_user(authorization) != user_id:
        raise HTTPException(status_code=403, detail="Access denied.")
    profile = repo.get_profile(user_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return profile


@app.post("/api/v1/locations")
def create_location(req: LocationCreateRequest, authorization: str | None = Header(default=None)):
    return repo.create_location(_require_user(authorization), sanitize_user_text(req.location_name, 120), req.latitude, req.longitude, req.aqi_standard)


@app.get("/api/v1/locations")
def list_locations(authorization: str | None = Header(default=None)):
    return {"locations": repo.list_locations(_require_user(authorization))}


@app.post("/api/v1/devices/register")
def register_device(req: DeviceRegisterRequest, authorization: str | None = Header(default=None)):
    return repo.register_device_token(_require_user(authorization), req.fcm_token, req.platform)


@app.post("/api/v1/air-quality/calculate")
def api_calculate_aqi(req: AqiCalcRequest):
    try:
        items = [(o.model_dump() if hasattr(o, "model_dump") else o.dict()) for o in req.observations]
        return calculate_aqi_from_observations(items, standard=req.standard, reject_stale=req.reject_stale)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/air-quality/who-guidelines")
def api_who_guidelines():
    return {"guidelines": WHO_2021_GUIDELINES}


@app.get("/api/v1/air-quality/cpcb-status")
async def api_cpcb_status(lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180)):
    return await fetch_cpcb_official(lat, lon)


@app.get("/api/v1/air-quality/environment")
async def api_environment(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    location_id: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
):
    try:
        env = await fetch_environmental_data(lat, lon)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Environmental provider unavailable: {exc}") from exc

    saved_snapshot = None
    if location_id and authorization:
        user_id = _require_user(authorization)
        loc = repo.get_location(location_id)
        if not loc or loc["user_id"] != user_id:
            raise HTTPException(status_code=403, detail="Location not found or access denied.")
        first_slot = env["forecasts"]["hourly"][0] if env["forecasts"]["hourly"] else {}
        saved_snapshot = repo.save_aqi_snapshot({
            "location_id": location_id,
            "provider": env["forecasts"]["provider"],
            "data_type": env["forecasts"]["data_type"],
            "aqi_standard": loc["aqi_standard"],
            "aqi_value": None,
            "category": "Modelled Forecast Only",
            "dominant_pollutant": None,
            "pollutants": first_slot,
            "measurement_timestamp": first_slot.get("timestamp"),
            "completeness_status": "model_instantaneous_forecast",
            "quality_status": "gridded_model_forecast",
        })
    return {**env, "saved_snapshot": saved_snapshot}


@app.post("/api/v1/indoor/assessment")
def api_indoor_assessment(req: IndoorAssessmentRequest):
    cadr = calculate_cadr_requirement(req.length_m, req.width_m, req.ceiling_height_m, req.target_ach, req.existing_cadr_m3h, req.operating_speed_pct)
    guidance = evaluate_indoor_guidance(req.has_purifier, req.cooking_fuel, req.outdoor_aqi, req.indoor_pm25, req.uses_incense, req.dampness_present)
    return {"cadr_sizing": cadr, "guidance": guidance}


@app.post("/api/v1/emissions/calculate")
def api_emissions_calculate(req: EmissionsCalcRequest):
    try:
        return calculate_emissions_impact(req.daily_distance_km, req.current_mode, req.sustainable_mode, req.days_per_week, req.occupancy, req.country, req.calculation_boundary, req.actual_fuel_liters_per_day)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/ai/chat")
async def api_ai_chat(req: AiChatRequest, authorization: str | None = Header(default=None)):
    user_id = _require_user(authorization)
    if not req.location_id and not req.snapshot_id:
        raise HTTPException(status_code=422, detail="Please select a saved location_id or verified snapshot_id.")
    snapshot = repo.get_snapshot(req.snapshot_id) if req.snapshot_id else None
    location_name = "Selected Location"
    if req.location_id:
        loc = repo.get_location(req.location_id)
        if not loc or loc["user_id"] != user_id:
            raise HTTPException(status_code=403, detail="Location not found or access denied.")
        location_name = loc["location_name"]
        if not snapshot:
            snapshot = repo.get_latest_snapshot_for_location(req.location_id)
    return await generate_aircare_response(req.message, location_name, snapshot, req.has_purifier, req.locale)


@app.post("/api/v1/community/reports")
def api_create_community_report(req: CommunityReportRequest, authorization: str | None = Header(default=None)):
    return repo.create_community_report(_require_user(authorization), req.category, sanitize_user_text(req.approximate_location, 120), sanitize_user_text(req.description, 400))


@app.get("/api/v1/community/reports")
def api_list_community_reports():
    return {"disclaimer": "Community observations are voluntary and unverified; kept separate from official monitoring stations.", "reports": repo.list_community_reports(limit=20)}


class UserPreferencesRequest(BaseModel):
    household_size: int = Field(default=1, ge=1, le=30)
    budget_category: str = Field(default="low_cost", pattern="^(free|low_cost|medium|advanced)$")
    alert_threshold: int = Field(default=201, ge=50, le=500)
    quiet_hours: bool = True
    preferred_language: str = Field(default="en", pattern="^(en|hi|mr|es)$")


class CleanWindowSlot(BaseModel):
    timestamp: str
    pm2_5: float | None = None
    o3: float | None = None
    wind_speed_kmh: float | None = None
    boundary_layer_height_m: float | None = None


class CleanWindowsRequest(BaseModel):
    hourly: list[CleanWindowSlot]
    rank_by: str = Field(default="pm2_5", pattern="^(pm2_5|o3|boundary_layer_height_m)$")


@app.put("/api/v1/users/preferences")
def update_preferences(req: UserPreferencesRequest, authorization: str | None = Header(default=None)):
    uid = _require_user(authorization)
    data = req.model_dump() if hasattr(req, "model_dump") else req.dict()
    return repo.save_user_preferences(uid, data)


@app.get("/api/v1/users/preferences")
def read_preferences(authorization: str | None = Header(default=None)):
    uid = _require_user(authorization)
    prefs = repo.get_user_preferences(uid)
    return prefs or {"user_id": uid, "household_size": 1, "budget_category": "low_cost", "alert_threshold": 201, "quiet_hours": True, "preferred_language": "en"}


@app.post("/api/v1/planner/clean-windows")
def rank_clean_windows(req: CleanWindowsRequest):
    """Transparent pollutant-specific ranking with null-safe filtering (no arbitrary composite weights)."""
    metric = req.rank_by
    valid = []
    skipped = 0
    for slot in req.hourly:
        val = getattr(slot, metric)
        if val is None:
            skipped += 1
            continue
        valid.append((slot.model_dump() if hasattr(slot, "model_dump") else slot.dict()))
    reverse = metric == "boundary_layer_height_m"  # Higher PBLH = more vertical dispersion
    valid.sort(key=lambda item: item[metric], reverse=reverse)
    return {
        "rank_by": metric,
        "valid_slots_evaluated": len(valid),
        "missing_slots_skipped": skipped,
        "top_windows": valid[:3],
        "method_note": f"Ranked strictly by single forecast metric ({metric}) with missing values excluded rather than an arbitrary weighted composite score.",
    }


class FamilyGuidanceRequest(BaseModel):
    aqi: int | None = None
    standard: str = "IN_CPCB"
    has_children: bool = False
    has_older_adults: bool = False
    outdoor_worker: bool = False
    respiratory_sensitivity: bool = False


@app.post("/api/v1/family/recommendations")
def api_family_recommendations(req: FamilyGuidanceRequest):
    return evaluate_family_and_worker_guidance(
        aqi=req.aqi,
        standard=req.standard,
        has_children=req.has_children,
        has_older_adults=req.has_older_adults,
        outdoor_worker=req.outdoor_worker,
        respiratory_sensitivity=req.respiratory_sensitivity,
    )
