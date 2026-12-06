"""Health endpoints: API, database and LLM status. Never return secrets."""
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from config import APP_NAME, APP_VERSION
from schemas.health import ApiHealth, DatabaseHealth, LlmHealth

router = APIRouter(prefix="/api/health", tags=["health"])
_STARTED = time.monotonic()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("", response_model=ApiHealth)
async def api_health():
    return ApiHealth(
        status="ok",
        service=APP_NAME,
        version=APP_VERSION,
        uptime_seconds=round(time.monotonic() - _STARTED, 1),
        timestamp=_now(),
    )


@router.get("/database", response_model=DatabaseHealth, responses={503: {"model": DatabaseHealth}})
async def database_health(request: Request):
    result = await request.app.state.db.ping()
    body = DatabaseHealth(
        status="connected" if result["ok"] else "unavailable",
        latency_ms=result["latency_ms"],
        error=None if result["ok"] else f"Database unreachable ({result['error']})",
        timestamp=_now(),
    )
    return JSONResponse(status_code=200 if result["ok"] else 503, content=body.model_dump())


@router.get("/llm", response_model=LlmHealth, responses={503: {"model": LlmHealth}})
async def llm_health(request: Request, live: bool = Query(False, description="Run a minimal real LLM call (cached 5 min)")):
    llm = request.app.state.llm
    cfg = llm.config_status()
    body = LlmHealth(status="configured", provider=cfg["provider"], model=cfg["model"], live_check=None, timestamp=_now())
    if not cfg["configured"]:
        body.status, body.error = "not_configured", "LLM key is not configured on the server"
        return JSONResponse(status_code=503, content=body.model_dump())
    if live:
        check = await llm.live_check()
        body.live_check, body.timestamp = check, _now()
        body.status = "operational" if check["ok"] else "error"
        body.error = None if check["ok"] else f"Live check failed ({check['error']})"
        return JSONResponse(status_code=200 if check["ok"] else 503, content=body.model_dump())
    return JSONResponse(status_code=200, content=body.model_dump())
