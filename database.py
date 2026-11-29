"""
Unified SQL Repository:
- Connects to PostgreSQL via psycopg when DATABASE_URL starts with postgresql:// (or postgresql+...://).
- Uses SQLite (sqlite3) when DATABASE_URL is unset or sqlite:/// for zero-dependency local tests.
- Aligned 1-to-1 with database/migrations/001_init_schema.sql.
"""
from __future__ import annotations
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator


class SQLRepository:
    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = (database_url if database_url is not None else os.getenv("DATABASE_URL", "")).strip()
        self.is_postgres = self.database_url.startswith("postgresql")
        self.sqlite_path = os.getenv("SQLITE_DB_PATH", "/tmp/aircare_assistant.db")
        if self.database_url.startswith("sqlite:///"):
            self.sqlite_path = self.database_url.replace("sqlite:///", "", 1)
        if not self.is_postgres:
            self._init_sqlite_schema()

    @property
    def placeholder(self) -> str:
        return "%s" if self.is_postgres else "?"

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self.is_postgres else query

    @contextmanager
    def _conn(self) -> Iterator[Any]:
        if self.is_postgres:
            import psycopg  # type: ignore
            from psycopg.rows import dict_row  # type: ignore
            pg_dsn = self.database_url.replace("postgresql+asyncpg://", "postgresql://").replace("postgresql+psycopg://", "postgresql://")
            conn = psycopg.connect(pg_dsn, row_factory=dict_row)
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()
        else:
            conn = sqlite3.connect(self.sqlite_path)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

    def _init_sqlite_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, full_name TEXT NOT NULL, preferred_language TEXT DEFAULT 'en', country TEXT, city TEXT, locality TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS locations (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE, location_name TEXT NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL, aqi_standard TEXT DEFAULT 'IN_CPCB', location_type TEXT DEFAULT 'home', created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS device_tokens (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE, fcm_token TEXT NOT NULL, platform TEXT DEFAULT 'web', updated_at TEXT NOT NULL, UNIQUE(user_id, fcm_token));
                CREATE TABLE IF NOT EXISTS aqi_snapshots (id TEXT PRIMARY KEY, location_id TEXT REFERENCES locations(id) ON DELETE CASCADE, provider TEXT NOT NULL, data_type TEXT NOT NULL, aqi_standard TEXT NOT NULL, aqi_value INTEGER, category TEXT, dominant_pollutant TEXT, pollutants_json TEXT NOT NULL, measurement_timestamp TEXT, retrieval_timestamp TEXT NOT NULL, completeness_status TEXT, quality_status TEXT);
                CREATE TABLE IF NOT EXISTS user_preferences (user_id TEXT PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE, household_size INTEGER DEFAULT 1, budget_category TEXT DEFAULT 'low_cost', alert_threshold INTEGER DEFAULT 201, quiet_hours INTEGER DEFAULT 1, preferred_language TEXT DEFAULT 'en', updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS community_reports (id TEXT PRIMARY KEY, user_id TEXT REFERENCES profiles(id) ON DELETE SET NULL, category TEXT NOT NULL, description TEXT NOT NULL, approximate_location TEXT NOT NULL, verification_status TEXT DEFAULT 'submitted_unverified', upvotes INTEGER DEFAULT 1, created_at TEXT NOT NULL);
                """
            )

    def create_user_with_profile(self, email: str, password_hash: str, full_name: str, city: str | None, country: str | None) -> str:
        uid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(self._sql("INSERT INTO users (id, email, password_hash, created_at) VALUES (?, ?, ?, ?)"), (uid, email, password_hash, now))
            conn.execute(self._sql("INSERT INTO profiles (id, full_name, city, country, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)"), (uid, full_name, city, country, now, now))
        return uid

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(self._sql("SELECT * FROM users WHERE email = ?"), (email,)).fetchone()
            return dict(row) if row else None

    def get_profile(self, user_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(self._sql("SELECT * FROM profiles WHERE id = ?"), (user_id,)).fetchone()
            return dict(row) if row else None

    def create_location(self, user_id: str, name: str, lat: float, lon: float, aqi_standard: str = "IN_CPCB") -> dict[str, Any]:
        lid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(self._sql("INSERT INTO locations (id, user_id, location_name, latitude, longitude, aqi_standard, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)"), (lid, user_id, name, lat, lon, aqi_standard, now))
        return {"id": lid, "user_id": user_id, "location_name": name, "latitude": lat, "longitude": lon, "aqi_standard": aqi_standard}

    def list_locations(self, user_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(self._sql("SELECT * FROM locations WHERE user_id = ? ORDER BY created_at DESC"), (user_id,)).fetchall()
            return [dict(r) for r in rows]

    def get_location(self, location_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(self._sql("SELECT * FROM locations WHERE id = ?"), (location_id,)).fetchone()
            return dict(row) if row else None

    def save_aqi_snapshot(self, snap: dict[str, Any]) -> dict[str, Any]:
        sid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(
                self._sql(
                    "INSERT INTO aqi_snapshots (id, location_id, provider, data_type, aqi_standard, aqi_value, category, dominant_pollutant, pollutants_json, measurement_timestamp, retrieval_timestamp, completeness_status, quality_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                ),
                (
                    sid, snap.get("location_id"), snap["provider"], snap["data_type"], snap["aqi_standard"],
                    snap.get("aqi_value"), snap.get("category"), snap.get("dominant_pollutant"),
                    json.dumps(snap.get("pollutants", {})), snap.get("measurement_timestamp"), now,
                    snap.get("completeness_status"), snap.get("quality_status"),
                ),
            )
        return {**snap, "id": sid, "retrieval_timestamp": now}

    def get_latest_snapshot_for_location(self, location_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(self._sql("SELECT * FROM aqi_snapshots WHERE location_id = ? ORDER BY retrieval_timestamp DESC LIMIT 1"), (location_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["pollutants"] = json.loads(d["pollutants_json"]) if isinstance(d.get("pollutants_json"), str) else d.get("pollutants_json", {})
            d.pop("pollutants_json", None)
            return d

    def get_snapshot(self, snapshot_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(self._sql("SELECT * FROM aqi_snapshots WHERE id = ?"), (snapshot_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["pollutants"] = json.loads(d["pollutants_json"]) if isinstance(d.get("pollutants_json"), str) else d.get("pollutants_json", {})
            d.pop("pollutants_json", None)
            return d

    def register_device_token(self, user_id: str, fcm_token: str, platform: str = "web") -> dict[str, Any]:
        tid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(
                self._sql(
                    "INSERT INTO device_tokens (id, user_id, fcm_token, platform, updated_at) VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id, fcm_token) DO UPDATE SET updated_at = excluded.updated_at, platform = excluded.platform"
                ),
                (tid, user_id, fcm_token, platform, now),
            )
        return {"status": "registered", "user_id": user_id, "platform": platform, "updated_at": now}

    def create_community_report(self, user_id: str | None, category: str, approx_loc: str, description: str) -> dict[str, Any]:
        rid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(self._sql("INSERT INTO community_reports (id, user_id, category, description, approximate_location, verification_status, created_at) VALUES (?, ?, ?, ?, ?, 'submitted_unverified', ?)"), (rid, user_id, category, description, approx_loc, now))
        return {"id": rid, "category": category, "approximate_location": approx_loc, "description": description, "verification_status": "submitted_unverified", "is_official_measurement": False, "created_at": now}

    def list_community_reports(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(self._sql("SELECT id, category, approximate_location, description, verification_status, upvotes, created_at FROM community_reports ORDER BY created_at DESC LIMIT ?"), (limit,)).fetchall()
            return [{**dict(r), "is_official_measurement": False} for r in rows]


    def save_user_preferences(self, user_id: str, prefs: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(
                self._sql(
                    "INSERT INTO user_preferences (user_id, household_size, budget_category, alert_threshold, quiet_hours, preferred_language, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET household_size=excluded.household_size, budget_category=excluded.budget_category, alert_threshold=excluded.alert_threshold, quiet_hours=excluded.quiet_hours, preferred_language=excluded.preferred_language, updated_at=excluded.updated_at"
                ),
                (user_id, prefs["household_size"], prefs["budget_category"], prefs["alert_threshold"], int(bool(prefs["quiet_hours"])), prefs["preferred_language"], now),
            )
        return {**prefs, "user_id": user_id, "updated_at": now}

    def get_user_preferences(self, user_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(self._sql("SELECT * FROM user_preferences WHERE user_id = ?"), (user_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["quiet_hours"] = bool(d["quiet_hours"])
            return d


repo = SQLRepository()
