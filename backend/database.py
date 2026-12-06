"""Reusable MongoDB connection module with validation and graceful failure."""
import logging
import time
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import IndexModel

from config import Settings

logger = logging.getLogger("app.database")

# One entry per collection; later phases register their indexes here.
INDEXES: dict[str, list[IndexModel]] = {}


class Database:
    def __init__(self, settings: Settings):
        self._settings = settings
        self.client: Optional[AsyncIOMotorClient] = None
        self.db: Optional[AsyncIOMotorDatabase] = None

    async def connect(self) -> bool:
        self.client = AsyncIOMotorClient(
            self._settings.mongo_url,
            serverSelectionTimeoutMS=self._settings.db_timeout_ms,
            connectTimeoutMS=self._settings.db_timeout_ms,
        )
        self.db = self.client[self._settings.db_name]
        result = await self.ping()
        if result["ok"]:
            logger.info("MongoDB connection established", extra={"latency_ms": result["latency_ms"]})
            await self.ensure_indexes()
        else:
            logger.error("MongoDB unavailable at startup", extra={"error_type": result["error"]})
        return result["ok"]

    async def ping(self) -> dict:
        if self.client is None:
            return {"ok": False, "latency_ms": None, "error": "NotConnected"}
        start = time.perf_counter()
        try:
            await self.client.admin.command("ping")
        except Exception as exc:  # report type only; messages can contain hosts
            return {"ok": False, "latency_ms": None, "error": type(exc).__name__}
        return {"ok": True, "latency_ms": round((time.perf_counter() - start) * 1000, 2), "error": None}

    async def ensure_indexes(self) -> None:
        for collection, models in INDEXES.items():
            for model in models:
                try:
                    await self.db[collection].create_indexes([model])
                except Exception as exc:
                    logger.error("Index creation failed", extra={"collection": collection, "error_type": type(exc).__name__})

    def close(self) -> None:
        if self.client is not None:
            self.client.close()
