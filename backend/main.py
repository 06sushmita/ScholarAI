"""FastAPI application factory and entry point."""
import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from config import APP_NAME, APP_VERSION, Settings, get_settings
from database import Database
from llm import LLMService
from routes.health import router as health_router
from utils.errors import register_exception_handlers
from utils.logging import RequestContextMiddleware, configure_logging

logger = logging.getLogger("app")


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.db = Database(settings)
        await app.state.db.connect()
        app.state.llm = LLMService(settings)
        logger.info("Application started", extra={"llm_configured": settings.llm_configured})
        yield
        app.state.db.close()

    app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)
    app.state.settings = settings
    app.include_router(health_router)
    register_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    wildcard = "*" in settings.cors_origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=not wildcard,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )
    return app


app = create_app()
