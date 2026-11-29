"""
AirCare AI Server-Side Integration:
- Calls OpenAI Responses API (POST /v1/responses) when OPENAI_API_KEY is set.
- Supplies ONLY backend-verified environmental snapshot context (never user-supplied AQI).
- Validates returned JSON strictly against Pydantic schema.
- Falls back to deterministic safety guidance if credentials are missing, HTTP fails, or JSON is malformed.
- Never returns status='ok' unless an actual provider response was received and schema-validated.
"""
from __future__ import annotations
import json
import os
from typing import Any
import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.security import detect_prompt_injection, sanitize_user_text
from app.services.aqi_engine import classify_aqi

OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"


class AirCareStructuredResponse(BaseModel):
    answer: str = Field(..., min_length=5)
    data_status: str
    recommendations: list[str]
    actions_to_avoid: list[str]
    exposure_benefit: str | None = None
    emissions_benefit: str | None = None
    confidence: str
    assumptions: list[str]
    sources: list[str]
    safety_notice: str


SYSTEM_INSTRUCTIONS = """
You are AirCare AI, an environmental information and exposure-reduction assistant.
Use ONLY the verified environmental context supplied in the prompt. Never invent AQI, station readings,
forecasts, or health risk percentages. Separate personal exposure reduction from CO2/emissions reduction.
Never diagnose diseases or prescribe treatment. Return strictly valid JSON matching the required keys:
answer, data_status, recommendations, actions_to_avoid, exposure_benefit, emissions_benefit,
confidence, assumptions, sources, safety_notice.
"""


def _deterministic_fallback(
    location_name: str,
    snapshot: dict[str, Any] | None,
    has_purifier: bool,
    reason: str,
) -> dict[str, Any]:
    aqi = snapshot.get("aqi_value") if snapshot else None
    std = snapshot.get("aqi_standard", "IN_CPCB") if snapshot else "IN_CPCB"
    data_status = snapshot.get("quality_status", "unavailable") if snapshot else "unavailable"

    if aqi is None:
        answer = f"Verified air quality data is currently unavailable for {location_name}. Prioritize indoor source control until verified readings are available."
        recs = ["Use kitchen exhaust while cooking and avoid indoor smoke/incense.", "Check back when verified environmental data is retrieved."]
        avoid = ["Do not assume outdoor or indoor air is clean without measurements."]
    else:
        cls = classify_aqi(int(aqi), std)
        answer = f"For {location_name}, the verified {std} AQI is {aqi} ({cls['category']}). {cls['guidance']}"
        recs = [cls["guidance"]]
        if not has_purifier:
            recs.append("Without a purifier, reduce indoor particles via wet mopping, covered cooking with exhaust, and eliminating indoor smoke.")
        avoid = ["Avoid prolonged vigorous outdoor exertion during Poor or worse conditions."] if int(aqi) > 200 else []

    return {
        "status": "fallback_deterministic",
        "provider_called": False,
        "ai_notice": reason,
        "answer": answer,
        "data_status": data_status,
        "recommendations": recs,
        "actions_to_avoid": avoid,
        "exposure_benefit": "Targeted activity timing and indoor source control reduce estimated personal exposure." if aqi and int(aqi) > 100 else None,
        "emissions_benefit": "Separately, shifting trips to transit lowers tailpipe emissions.",
        "confidence": "medium" if aqi is not None else "low",
        "assumptions": [f"AQI standard: {std}", f"Purifier available: {has_purifier}"],
        "sources": ["CPCB National AQI Framework", "WHO 2021 Air Quality Guidelines"],
        "safety_notice": "Informational guidance only; not medical advice. Seek emergency care for severe breathing difficulty or chest pain.",
    }


async def generate_aircare_response(
    user_message: str,
    location_name: str,
    verified_snapshot: dict[str, Any] | None,
    has_purifier: bool = False,
    locale: str = "en",
) -> dict[str, Any]:
    cleaned = sanitize_user_text(user_message)
    if detect_prompt_injection(cleaned):
        return {
            "status": "blocked_safety",
            "provider_called": False,
            "answer": "I can only answer air-quality and exposure-reduction questions grounded in verified application data.",
            "data_status": "blocked",
            "recommendations": [],
            "actions_to_avoid": [],
            "exposure_benefit": None,
            "emissions_benefit": None,
            "confidence": "high",
            "assumptions": [],
            "sources": ["AirCare Safety Layer"],
            "safety_notice": "Unsafe instruction blocked.",
        }

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    if not api_key:
        return _deterministic_fallback(
            location_name,
            verified_snapshot,
            has_purifier,
            "OPENAI_API_KEY is not configured; serving deterministic safety guidance.",
        )

    context_payload = {
        "user_question": cleaned,
        "selected_location": location_name,
        "verified_snapshot": verified_snapshot,
        "household_preferences": {"has_purifier": has_purifier, "locale": locale},
        "indoor_sensor_status": "unmeasured",
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                OPENAI_RESPONSES_URL,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "instructions": SYSTEM_INSTRUCTIONS,
                    "input": json.dumps(context_payload),
                    "text": {"format": {"type": "json_object"}},
                },
            )
            resp.raise_for_status()
            data = resp.json()
            raw_text = data.get("output_text")
            if not raw_text:
                # Extract from standard Responses API output array
                for item in data.get("output", []):
                    for content in item.get("content", []):
                        if content.get("type") == "output_text" and content.get("text"):
                            raw_text = content["text"]
                            break
            if not raw_text:
                raise ValueError("Empty response text from AI provider.")
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError("AI provider response JSON must be an object.")
            validated = AirCareStructuredResponse(**parsed)
            validated_dict = validated.model_dump() if hasattr(validated, "model_dump") else validated.dict()
            return {
                "status": "ok",
                "provider_called": True,
                "provider": "openai_responses_api",
                "model": model,
                **validated_dict,
            }
    except (httpx.HTTPError, ValidationError, ValueError, json.JSONDecodeError) as exc:
        return _deterministic_fallback(
            location_name,
            verified_snapshot,
            has_purifier,
            f"AI provider call or response validation failed ({exc}); serving deterministic safety guidance.",
        )
