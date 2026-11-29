import asyncio
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

from app.core.config import Settings, validate_security_settings
from app.main import app
from app.services.ai_service import generate_aircare_response
from app.services.aqi_engine import PollutantObservation, calculate_aqi_from_observations, evaluate_freshness, truncate_concentration
from app.services.env_data import compare_environmental_sources, fetch_environmental_data, parse_optional_float, validate_cpcb_payload
from app.services.intelligence_service import calculate_cadr_requirement, calculate_emissions_impact


def _series(pollutant: str, unit: str, value: float, count: int, ref: datetime, station_id: str = "ST-01") -> list[PollutantObservation]:
    return [
        PollutantObservation(pollutant=pollutant, value=value, unit=unit, timestamp=(ref - timedelta(hours=i)).isoformat(), station_id=station_id)
        for i in range(count)
    ]


class TestV3ScientificAndSecuritySuite(unittest.TestCase):
    def setUp(self):
        self.ref = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)
        self.client = TestClient(app)

    # 1. CPCB 8th pollutant: Lead (Pb) supported
    def test_01_cpcb_lead_pb_supported(self):
        obs = _series("pm25", "ug/m3", 30.0, 18, self.ref) + _series("no2", "ug/m3", 40.0, 18, self.ref) + _series("pb", "ug/m3", 2.0, 18, self.ref)
        res = calculate_aqi_from_observations(obs, "IN_CPCB", self.ref)
        self.assertEqual(res["status"], "independently_calculated")
        self.assertEqual(res["sub_indices"]["pb"]["sub_index"], 200)
        self.assertEqual(res["dominant_pollutant"], "PB")

    # 2. CPCB enforces >=16 valid hours for CO and O3 as well (6 hours rejected)
    def test_02_cpcb_co_o3_require_16_hours(self):
        obs = _series("co", "mg/m3", 2.0, 6, self.ref) + _series("o3", "ug/m3", 100.0, 6, self.ref)
        res = calculate_aqi_from_observations(obs, "IN_CPCB", self.ref)
        self.assertEqual(res["status"], "incomplete")
        self.assertIn("co", res["rejected_pollutants"])
        self.assertIn("o3", res["rejected_pollutants"])

    # 3. CPCB CO with 18 valid hours produces valid 8h max sub-index
    def test_03_cpcb_co_18h_valid(self):
        obs = _series("co", "mg/m3", 2.0, 18, self.ref)
        res = calculate_aqi_from_observations(obs, "IN_CPCB", self.ref)
        self.assertEqual(res["sub_indices"]["co"]["sub_index"], 100)
        self.assertEqual(res["sub_indices"]["co"]["averaging_hours"], 8)

    # 4. US EPA 1-hour Ozone for AQI > 300
    def test_04_us_epa_1h_ozone_above_300(self):
        obs = [PollutantObservation(pollutant="o3", value=0.450, unit="ppm", timestamp=self.ref.isoformat(), station_id="US-01")]
        res = calculate_aqi_from_observations(obs, "US_EPA", self.ref)
        self.assertEqual(res["status"], "independently_calculated")
        self.assertGreater(res["aqi"], 300)
        self.assertEqual(res["sub_indices"]["o3"]["averaging_hours"], 1)

    # 5. US EPA 24-hour SO2 for AQI >= 201
    def test_05_us_epa_24h_so2_above_200(self):
        obs = _series("so2", "ppb", 450.0, 20, self.ref, station_id="US-01")
        res = calculate_aqi_from_observations(obs, "US_EPA", self.ref)
        self.assertEqual(res["status"], "independently_calculated")
        self.assertGreater(res["aqi"], 200)
        self.assertEqual(res["sub_indices"]["so2"]["averaging_hours"], 24)

    # 6. Prevent combining different station_ids into one AQI
    def test_06_reject_mixed_stations(self):
        obs = _series("pm25", "ug/m3", 90.0, 18, self.ref, station_id="ST-A") + _series("pm10", "ug/m3", 120.0, 18, self.ref, station_id="ST-B")
        with self.assertRaises(ValueError):
            calculate_aqi_from_observations(obs, "IN_CPCB", self.ref)

    # 7. Reject future-dated & stale observations
    def test_07_reject_future_and_stale_observations(self):
        future_obs = [PollutantObservation(pollutant="pm25", value=50.0, unit="ug/m3", timestamp=(self.ref + timedelta(hours=2)).isoformat(), station_id="ST-1")]
        with self.assertRaises(ValueError):
            calculate_aqi_from_observations(future_obs, "IN_CPCB", self.ref)

        stale_obs = _series("pm25", "ug/m3", 50.0, 20, self.ref - timedelta(hours=6), station_id="ST-1")
        res_stale = calculate_aqi_from_observations(stale_obs, "IN_CPCB", self.ref, reject_stale=True)
        self.assertEqual(res_stale["status"], "stale_rejected")
        self.assertIsNone(res_stale["aqi"])

    # 8. Open-Meteo returns SO2, CO, Relative Humidity, preserves None, and labels 45km / 3h CAMS Global
    def test_08_open_meteo_fields_nulls_and_cams_metadata(self):
        mock_aq = {"hourly": {"time": ["2026-11-27T08:00Z"], "pm2_5": [None], "pm10": [110.0], "nitrogen_dioxide": [40.0], "sulphur_dioxide": [12.5], "carbon_monoxide": [320.0], "ozone": [35.0]}}
        mock_wx = {"hourly": {"time": ["2026-11-27T08:00Z"], "temperature_2m": [24.0], "relative_humidity_2m": [68.0], "wind_speed_10m": [6.5], "boundary_layer_height": [None]}}

        async def run():
            with patch("app.services.env_data.fetch_openaq_station_observations", new=AsyncMock(return_value={"provider": "OpenAQ v3", "data_type": "station_observation", "status": "unavailable", "observations": []})),                  patch("httpx.AsyncClient.get") as mock_get:
                mock_get.side_effect = [
                    AsyncMock(status_code=200, json=lambda: mock_aq, raise_for_status=lambda: None),
                    AsyncMock(status_code=200, json=lambda: mock_wx, raise_for_status=lambda: None),
                    AsyncMock(status_code=200, json=lambda: {"hourly": {"time": ["2026-11-27T08:00Z"], "boundary_layer_height": [None]}}, raise_for_status=lambda: None),
                ]
                return await fetch_environmental_data(18.98, 73.11)

        res = asyncio.run(run())
        fc = res["forecasts"]
        self.assertEqual(fc["spatial_resolution_km"], 45)
        self.assertEqual(fc["native_temporal_resolution_hours"], 3)
        slot = fc["hourly"][0]
        self.assertIsNone(slot["pm2_5"])
        self.assertIsNone(slot["boundary_layer_height_m"])
        self.assertEqual(slot["so2"], 12.5)
        self.assertEqual(slot["co"], 320.0)
        self.assertEqual(slot["relative_humidity_pct"], 68.0)

    # 9. Production startup fails when JWT_SECRET is weak or default
    def test_09_production_jwt_secret_enforced(self):
        weak = Settings(environment="production", jwt_secret="change-me-in-production")
        with self.assertRaises(RuntimeError):
            validate_security_settings(weak)
        strong = Settings(environment="production", jwt_secret="a" * 40)
        validate_security_settings(strong)

    # 10. Environmental endpoint auto-persists verified snapshot and AirCare AI reads it
    def test_10_env_auto_persists_snapshot_for_aircare_ai(self):
        email = f"snap_{os.getpid()}@example.com"
        reg = self.client.post("/api/v1/auth/register", json={"email": email, "password": "strongpassword1", "full_name": "Tester"})
        tok = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {tok}"}
        loc = self.client.post("/api/v1/locations", json={"location_name": "Pune Test", "latitude": 18.52, "longitude": 73.85}, headers=headers).json()

        fake_env = {
            "forecasts": {
                "provider": "Open-Meteo (CAMS Global)", "data_type": "gridded_model_forecast",
                "hourly": [{"timestamp": self.ref.isoformat(), "pm2_5": 72.0, "so2": 10.0, "co": 280.0, "relative_humidity_pct": 55.0}],
            },
            "observations": {"provider": "OpenAQ v3", "status": "unavailable", "observations": []},
        }
        with patch("app.main.fetch_environmental_data", new=AsyncMock(return_value=fake_env)):
            env_res = self.client.get(f"/api/v1/air-quality/environment?lat=18.52&lon=73.85&location_id={loc['id']}", headers=headers)
        self.assertEqual(env_res.status_code, 200)
        self.assertIsNotNone(env_res.json()["saved_snapshot"])

        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            ai_res = self.client.post("/api/v1/ai/chat", json={"location_id": loc["id"], "message": "How is the air?"}, headers=headers)
        self.assertEqual(ai_res.status_code, 200)
        self.assertEqual(ai_res.json()["data_status"], "gridded_model_forecast")

    # 11. Unit rejection, EPA truncation, CPCB schema validation, & OpenAI Responses API mock
    def test_11_units_truncation_cpcb_schema_and_openai_mock(self):
        with self.assertRaises(ValueError):
            calculate_aqi_from_observations(_series("co", "ug/m3", 400.0, 18, self.ref), "IN_CPCB", self.ref)
        self.assertEqual(truncate_concentration(9.09, 1), 9.0)
        self.assertFalse(validate_cpcb_payload({"bad": True})["schema_valid"])
        valid_json = json.dumps({
            "answer": "Forecast PM2.5 is elevated.", "data_status": "gridded_model_forecast",
            "recommendations": ["Use kitchen exhaust."], "actions_to_avoid": [], "exposure_benefit": None,
            "emissions_benefit": None, "confidence": "medium", "assumptions": [], "sources": ["WHO"], "safety_notice": "Not medical advice.",
        })
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=False),              patch("httpx.AsyncClient.post", new=AsyncMock(return_value=AsyncMock(status_code=200, raise_for_status=lambda: None, json=lambda: {"output_text": valid_json}))):
            res = asyncio.run(generate_aircare_response("Advice?", "Pune", {"aqi_value": None, "quality_status": "gridded_model_forecast"}))
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["provider_called"])


    # 12. User preferences SQL persistence, null-safe clean-window ranking, and country AQI mapping
    def test_12_preferences_persistence_clean_windows_and_country_mapping(self):
        from app.services.aqi_engine import map_country_to_aqi_standard
        self.assertEqual(map_country_to_aqi_standard("IN")["standard"], "IN_CPCB")
        self.assertEqual(map_country_to_aqi_standard("GB")["standard"], "UK_DAQI")
        self.assertEqual(map_country_to_aqi_standard("DE")["standard"], "EU_EAQI")
        self.assertEqual(map_country_to_aqi_standard("BR")["standard"], "WHO_GUIDELINE_REF")

        email = f"prefs_{os.getpid()}@example.com"
        tok = self.client.post("/api/v1/auth/register", json={"email": email, "password": "strongpassword1", "full_name": "Pref User"}).json()["access_token"]
        headers = {"Authorization": f"Bearer {tok}"}
        saved = self.client.put("/api/v1/users/preferences", json={"household_size": 5, "budget_category": "medium", "alert_threshold": 150, "quiet_hours": False, "preferred_language": "mr"}, headers=headers)
        self.assertEqual(saved.status_code, 200)
        loaded = self.client.get("/api/v1/users/preferences", headers=headers).json()
        self.assertEqual(loaded["household_size"], 5)
        self.assertEqual(loaded["preferred_language"], "mr")
        self.assertFalse(loaded["quiet_hours"])

        win = self.client.post("/api/v1/planner/clean-windows", json={
            "rank_by": "pm2_5",
            "hourly": [
                {"timestamp": "2026-11-27T08:00Z", "pm2_5": None, "o3": 20.0},
                {"timestamp": "2026-11-27T14:00Z", "pm2_5": 35.0, "o3": 60.0},
                {"timestamp": "2026-11-27T18:00Z", "pm2_5": 95.0, "o3": 40.0},
            ],
        })
        self.assertEqual(win.status_code, 200)
        self.assertEqual(win.json()["missing_slots_skipped"], 1)
        self.assertEqual(win.json()["top_windows"][0]["pm2_5"], 35.0)


    # 13. Family & Outdoor Worker endpoint (unavailable AQI & elevated AQI)
    def test_13_family_and_worker_endpoint(self):
        unavail = self.client.post("/api/v1/family/recommendations", json={"aqi": None, "has_children": True})
        self.assertEqual(unavail.status_code, 200)
        self.assertEqual(unavail.json()["status"], "unavailable")

        high = self.client.post("/api/v1/family/recommendations", json={"aqi": 320, "has_children": True, "outdoor_worker": True})
        self.assertEqual(high.status_code, 200)
        groups = [p["group"] for p in high.json()["profiles"]]
        self.assertIn("Outdoor Workers", groups)


    # 14. Optional boundary_layer_height failure does not fail valid AQ/weather fetch
    def test_14_optional_pblh_failure_does_not_break_forecast(self):
        mock_aq = {"hourly": {"time": ["2026-11-27T08:00Z"], "pm2_5": [48.0], "pm10": [90.0], "nitrogen_dioxide": [30.0], "sulphur_dioxide": [8.0], "carbon_monoxide": [250.0], "ozone": [40.0]}}
        mock_wx = {"hourly": {"time": ["2026-11-27T08:00Z"], "temperature_2m": [25.0], "relative_humidity_2m": [60.0], "wind_speed_10m": [7.5]}}

        async def run():
            with patch("app.services.env_data.fetch_openaq_station_observations", new=AsyncMock(return_value={"provider": "OpenAQ v3", "data_type": "station_observation", "status": "unavailable", "observations": []})),                  patch("httpx.AsyncClient.get") as mock_get:
                mock_get.side_effect = [
                    AsyncMock(status_code=200, json=lambda: mock_aq, raise_for_status=lambda: None),
                    AsyncMock(status_code=200, json=lambda: mock_wx, raise_for_status=lambda: None),
                    AsyncMock(status_code=400, json=lambda: {"error": True, "reason": "boundary_layer_height unsupported"}),
                ]
                return await fetch_environmental_data(18.98, 73.11)

        res = asyncio.run(run())
        slot = res["forecasts"]["hourly"][0]
        self.assertEqual(slot["pm2_5"], 48.0)
        self.assertEqual(slot["temperature_c"], 25.0)
        self.assertIsNone(slot["boundary_layer_height_m"])


if __name__ == "__main__":
    unittest.main()
