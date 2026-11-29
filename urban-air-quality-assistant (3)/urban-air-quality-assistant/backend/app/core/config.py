import os
from functools import lru_cache
from pydantic import BaseModel

INSECURE_SECRETS = {"", "change-me-in-production", "replace-with-strong-random-secret", "secret"}


class Settings(BaseModel):
    app_name: str = "Urban Air Quality Assistant — AirCare AI"
    api_v1_prefix: str = "/api/v1"
    environment: str = os.getenv("ENVIRONMENT", "development")
    database_url: str = os.getenv("DATABASE_URL", "")
    redis_url: str = os.getenv("REDIS_URL", "")
    jwt_secret: str = os.getenv("JWT_SECRET", "")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    openaq_api_key: str = os.getenv("OPENAQ_API_KEY", "")
    cpcb_api_key: str = os.getenv("CPCB_API_KEY", "")
    cpcb_api_url: str = os.getenv("CPCB_API_URL", "")
    allowed_origins: list[str] = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")


def validate_security_settings(settings: Settings) -> None:
    if settings.environment.lower() == "production":
        if settings.jwt_secret in INSECURE_SECRETS or len(settings.jwt_secret) < 32:
            raise RuntimeError(
                "FATAL SECURITY ERROR: JWT_SECRET must be set to a strong secret (>=32 chars) when ENVIRONMENT=production."
            )
    elif not settings.jwt_secret:
        # Ephemeral dev-only fallback; never allowed in production
        settings.jwt_secret = "dev-only-ephemeral-secret-not-for-production-use-0000"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    validate_security_settings(s)
    return s
