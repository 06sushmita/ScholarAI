"""Central configuration: loads and validates environment variables."""
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Mapping, Optional

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")  # never overrides platform-injected values

APP_NAME = "Maharashtra Scholarship Eligibility Assistant"
APP_VERSION = "0.1.0"
REQUIRED_VARS = ("MONGO_URL", "DB_NAME", "CORS_ORIGINS")
SUPPORTED_LLM_PROVIDERS = ("openai", "anthropic", "gemini")
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


class ConfigError(Exception):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    mongo_url: str
    db_name: str
    cors_origins: tuple
    emergent_llm_key: Optional[str]
    llm_provider: str
    llm_model: str
    llm_timeout_seconds: float
    db_timeout_ms: int
    log_level: str

    @property
    def llm_configured(self) -> bool:
        return bool(self.emergent_llm_key)


def _positive_number(env: Mapping[str, str], name: str, default: str, cast):
    raw = (env.get(name) or default).strip()
    try:
        value = cast(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number") from exc
    if value <= 0:
        raise ConfigError(f"{name} must be greater than zero")
    return value


def load_settings(env: Optional[Mapping[str, str]] = None) -> Settings:
    env = os.environ if env is None else env
    missing = [name for name in REQUIRED_VARS if not (env.get(name) or "").strip()]
    if missing:
        raise ConfigError(f"Missing required environment variables: {', '.join(missing)}")

    origins = tuple(o.strip() for o in env["CORS_ORIGINS"].split(",") if o.strip())
    if not origins:
        raise ConfigError("CORS_ORIGINS must contain at least one origin")

    provider = (env.get("LLM_PROVIDER") or "anthropic").strip().lower()
    if provider not in SUPPORTED_LLM_PROVIDERS:
        raise ConfigError(f"LLM_PROVIDER must be one of {', '.join(SUPPORTED_LLM_PROVIDERS)}")

    log_level = (env.get("LOG_LEVEL") or "INFO").strip().upper()
    if log_level not in LOG_LEVELS:
        raise ConfigError(f"LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}")

    return Settings(
        mongo_url=env["MONGO_URL"].strip(),
        db_name=env["DB_NAME"].strip(),
        cors_origins=origins,
        emergent_llm_key=(env.get("EMERGENT_LLM_KEY") or "").strip() or None,
        llm_provider=provider,
        llm_model=(env.get("LLM_MODEL") or "claude-sonnet-5-5").strip(),
        llm_timeout_seconds=_positive_number(env, "LLM_TIMEOUT_SECONDS", "60", float),
        db_timeout_ms=_positive_number(env, "DB_TIMEOUT_MS", "3000", int),
        log_level=log_level,
    )


@lru_cache
def get_settings() -> Settings:
    return load_settings()
