-- Urban Air Quality Assistant (AirCare AI) — PostgreSQL + PostGIS + Supabase RLS Schema
-- Aligned 1-to-1 with backend/app/models.py and backend/app/database.py
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(160) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS profiles (
    id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    full_name VARCHAR(120) NOT NULL,
    preferred_language VARCHAR(10) DEFAULT 'en',
    country VARCHAR(80),
    city VARCHAR(120),
    locality VARCHAR(120),
    postal_code VARCHAR(20),
    timezone VARCHAR(64) DEFAULT 'UTC',
    onboarding_completed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS household_profiles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    household_size INT DEFAULT 1,
    children_count INT DEFAULT 0,
    older_adults_count INT DEFAULT 0,
    optional_sensitivity_preferences JSONB DEFAULT '{}'::jsonb,
    budget_category VARCHAR(30) DEFAULT 'low_cost',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS user_preferences (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    transportation_mode VARCHAR(40) DEFAULT 'public_bus',
    commute_distance_km NUMERIC(6,2) DEFAULT 10.0,
    home_type VARCHAR(40) DEFAULT 'apartment',
    ventilation_type VARCHAR(40) DEFAULT 'natural',
    air_purifier_available BOOLEAN DEFAULT FALSE,
    purifier_cadr_m3h NUMERIC(7,1) DEFAULT 0.0,
    cooking_fuel VARCHAR(30) DEFAULT 'lpg',
    notification_preferences JSONB DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS locations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    location_name VARCHAR(120) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    aqi_standard VARCHAR(20) DEFAULT 'IN_CPCB',
    location_type VARCHAR(30) DEFAULT 'home',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS device_tokens (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    fcm_token TEXT NOT NULL,
    platform VARCHAR(20) DEFAULT 'web',
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, fcm_token)
);

CREATE TABLE IF NOT EXISTS aqi_snapshots (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    location_id UUID REFERENCES locations(id) ON DELETE CASCADE,
    provider VARCHAR(60) NOT NULL,
    data_type VARCHAR(40) NOT NULL,
    aqi_standard VARCHAR(20) NOT NULL,
    aqi_value INT,
    category VARCHAR(60),
    dominant_pollutant VARCHAR(20),
    pollutants_json JSONB NOT NULL,
    measurement_timestamp TIMESTAMPTZ,
    retrieval_timestamp TIMESTAMPTZ DEFAULT NOW(),
    completeness_status VARCHAR(50),
    quality_status VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS community_reports (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
    category VARCHAR(40) NOT NULL,
    description TEXT NOT NULL,
    approximate_location VARCHAR(120) NOT NULL,
    verification_status VARCHAR(30) DEFAULT 'submitted_unverified',
    upvotes INT DEFAULT 1,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS notifications (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    alert_type VARCHAR(50) NOT NULL,
    read_status BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE household_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE locations ENABLE ROW LEVEL SECURITY;
ALTER TABLE device_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
