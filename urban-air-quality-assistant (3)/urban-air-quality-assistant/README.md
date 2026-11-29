# Urban Air Quality Assistant — AirCare AI

Full-stack AI-powered personal exposure, indoor air protection, and community environmental intelligence platform.

## Architecture
- **Frontend (`frontend/`)**: Next.js App Router + React + TypeScript + Tailwind CSS + Recharts + Capacitor PWA (`en`, `hi`, `mr`, `es`).
- **Backend (`backend/`)**: Python FastAPI + Pydantic v2 + SQLAlchemy 2.0 + PostGIS + Official CPCB & US EPA AQI Engine + Open-Meteo & OpenAQ v3 Sensor Fusion + AirCare AI Safety Layer.
- **Database (`database/migrations/001_init_schema.sql`)**: Normalized PostgreSQL + PostGIS schema with Supabase Row Level Security (RLS) covering all 14 core tables and advanced exposure/sensor tables.
- **Deployment (`docker/docker-compose.yml`, `deploy/nginx.conf`)**: Production multi-container stack with Nginx reverse proxy, Redis cache, PostGIS, and hourly thermal inversion alert worker.

## Quick Start (Backend)
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

## Run Automated Backend Tests (Tests 1–17)
```bash
cd backend
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

## Scientific & Data Integrity Principles
- **CPCB National AQI**: Enforces official breakpoints, >= 3 pollutants (including PM2.5 or PM10), and >= 16 hours of valid data before reporting a calculated CPCB AQI.
- **Standard Separation**: Never applies India's CPCB breakpoints to US EPA AQI or merges conflicting sources silently.
- **No Fake Live Readings**: Unconfigured providers (e.g., CPCB without credentials) explicitly report `unavailable` status.
- **Separate Impact Metrics**: Keeps Personal Exposure, Local Emissions, and CO2 Savings distinct.
