"""FastAPI application factory and entry point."""
import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from clerk_auth import clerk_router
from config import APP_NAME, APP_VERSION, Settings, get_settings
from database import Database
from llm import LLMService
from routes.admin import router as admin_router
from routes.admin_processing import router as admin_processing_router
from routes.admin_eligibility import router as admin_eligibility_router
from routes.eligibility import router as eligibility_router
from routes.admin_rules import router as admin_rules_router
from routes.auth import router as auth_router
from routes.health import router as health_router
from routes.schemes import router as schemes_router
from routes.student import router as student_router
from routes.users import router as users_router
from utils.errors import register_exception_handlers
from utils.logging import RequestContextMiddleware, configure_logging

logger = logging.getLogger("app")


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.db = Database(settings)
        if await app.state.db.connect():
            await app.state.db.db.users.update_many({"role": "member"}, {"$set": {"role": "student"}})
            await app.state.db.db.discovery_logs.update_many(
                {"status": "running"}, {"$set": {"status": "failed", "error": "interrupted_by_restart"}})
            await app.state.db.db.extraction_runs.update_many(
                {"status": "running"}, {"$set": {"status": "failed", "error": "interrupted_by_restart"}})
        app.state.llm = LLMService(settings)
        logger.info("Application started", extra={"llm_configured": settings.llm_configured})
        yield
        app.state.db.close()

    app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)
    app.state.settings = settings
    app.include_router(health_router)
    app.include_router(clerk_router)
    for router in (auth_router, users_router, student_router, schemes_router, admin_router, admin_processing_router,
                   admin_rules_router, admin_eligibility_router, eligibility_router):
        app.include_router(router)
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
