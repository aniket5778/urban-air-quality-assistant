"""
Potential Poor Atmospheric Dispersion Conditions Alert Worker.
Never claims a confirmed thermal inversion from boundary-layer height alone; requires supporting
wind and PM2.5 forecast conditions and never issues blanket 'close all windows' orders without indoor context.
"""
from __future__ import annotations
import os
from typing import Any
import httpx
from app.services.env_data import fetch_environmental_data


async def evaluate_dispersion_alert(city: str, lat: float, lon: float) -> dict[str, Any] | None:
    env = await fetch_environmental_data(lat, lon)
    hourly = env["forecasts"]["hourly"]
    if not hourly:
        return None
    slot = hourly[1] if len(hourly) > 1 else hourly[0]
    pblh = slot.get("boundary_layer_height_m")
    wind = slot.get("wind_speed_kmh")
    pm25 = slot.get("pm2_5")
    if pblh is None or wind is None or pm25 is None:
        return None

    # Require supporting dispersion factors: low PBLH + calm wind + elevated forecast PM2.5
    if pblh < 200 and wind < 8.0 and pm25 > 90:
        return {
            "alert_type": "potential_poor_dispersion",
            "title": f"Potential Poor Atmospheric Dispersion Conditions in {city}",
            "body": (
                f"Forecast indicates low boundary-layer height ({round(pblh)}m), light wind ({wind:.1f} km/h), "
                f"and elevated PM2.5 ({pm25:.1f} ug/m3). This is a model forecast, not a confirmed temperature inversion. "
                "Consider reducing outdoor exertion and managing indoor pollution sources before adjusting ventilation."
            ),
            "uncertainty_note": "Based on gridded Open-Meteo model forecast.",
        }
    return None


async def dispatch_push_notification(fcm_token: str, alert: dict[str, Any]) -> dict[str, Any]:
    fcm_endpoint = os.getenv("FCM_HTTP_V1_ENDPOINT", "")
    fcm_bearer = os.getenv("FCM_BEARER_TOKEN", "")
    if not fcm_endpoint or not fcm_bearer:
        return {"dispatched": False, "status": "provider_unconfigured", "reason": "FCM credentials not configured."}
    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.post(
            fcm_endpoint,
            headers={"Authorization": f"Bearer {fcm_bearer}", "Content-Type": "application/json"},
            json={"message": {"token": fcm_token, "notification": {"title": alert["title"], "body": alert["body"]}}},
        )
        res.raise_for_status()
        return {"dispatched": True, "status": "sent"}
