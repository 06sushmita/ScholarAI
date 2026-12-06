"""Central configuration: loads and validates environment variables."""
import os
import shutil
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
    admin_emails: frozenset = frozenset()
    mahadbt_base_url: str = "https://mahadbt2.maharashtra.gov.in"
    mahadbt_listing_paths: tuple = ("/college-student",)
    mahadbt_request_interval_seconds: float = 3.0
    mahadbt_timeout_seconds: float = 20.0
    mahadbt_max_retries: int = 2
    mahadbt_browser_enabled: bool = True
    mahadbt_browser_path: Optional[str] = None
    mahadbt_proxy_url: Optional[str] = None
    mahadbt_max_listing_pages: int = 50
    mahadbt_render_timeout_seconds: float = 25.0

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


def _non_negative_int(env: Mapping[str, str], name: str, default: str) -> int:
    raw = (env.get(name) or default).strip()
    if not raw.isdigit():
        raise ConfigError(f"{name} must be a non-negative integer")
    return int(raw)


def _proxy_url(raw: Optional[str]) -> Optional[str]:
    """A proxy address must include a port (host:port); anything else, such as a website link, is ignored."""
    from urllib.parse import urlsplit
    raw = (raw or "").strip()
    try:
        return raw if raw and urlsplit(raw).port else None
    except ValueError:
        return None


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
        admin_emails=frozenset(e.strip().lower() for e in (env.get("ADMIN_EMAIL") or "").split(",") if e.strip()),
        mahadbt_base_url=(env.get("MAHADBT_BASE_URL") or "https://mahadbt2.maharashtra.gov.in").strip().rstrip("/"),
        mahadbt_listing_paths=tuple(p.strip() for p in (env.get("MAHADBT_LISTING_PATHS") or "/college-student").split(",") if p.strip()),
        mahadbt_request_interval_seconds=_positive_number(env, "MAHADBT_REQUEST_INTERVAL_SECONDS", "3", float),
        mahadbt_timeout_seconds=_positive_number(env, "MAHADBT_TIMEOUT_SECONDS", "20", float),
        mahadbt_max_retries=_non_negative_int(env, "MAHADBT_MAX_RETRIES", "2"),
        mahadbt_browser_enabled=(env.get("MAHADBT_BROWSER_ENABLED") or "true").strip().lower() in ("1", "true", "yes"),
        mahadbt_proxy_url=_proxy_url(env.get("MAHADBT_PROXY_URL")),
        mahadbt_browser_path=(env.get("MAHADBT_BROWSER_PATH") or "").strip() or next(
            (p for p in (shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser")) if p), None),
        mahadbt_max_listing_pages=_positive_number(env, "MAHADBT_MAX_LISTING_PAGES", "50", int),
        mahadbt_render_timeout_seconds=_positive_number(env, "MAHADBT_RENDER_TIMEOUT_SECONDS", "25", float),
    )


@lru_cache
def get_settings() -> Settings:
    return load_settings()
