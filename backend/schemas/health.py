from typing import Literal, Optional

from pydantic import BaseModel


class ApiHealth(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    uptime_seconds: float
    timestamp: str


class DatabaseHealth(BaseModel):
    status: Literal["connected", "unavailable"]
    latency_ms: Optional[float] = None
    error: Optional[str] = None
    timestamp: str


class LlmHealth(BaseModel):
    status: Literal["configured", "operational", "not_configured", "error"]
    provider: str
    model: str
    live_check: Optional[dict] = None
    error: Optional[str] = None
    timestamp: str
