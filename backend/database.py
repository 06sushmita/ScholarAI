"""Reusable MongoDB connection module with validation and graceful failure."""
import logging
import os
import time
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import IndexModel

from config import Settings
from db_schema import COLLECTIONS
from inmemory_db import InMemoryDatabase

logger = logging.getLogger("app.database")

INDEXES: dict[str, list[IndexModel]] = {name: spec["indexes"] for name, spec in COLLECTIONS.items()}


class Database:
    def __init__(self, settings: Settings):
        self._settings = settings
        self.client: Optional[AsyncIOMotorClient] = None
        self.db: Optional[AsyncIOMotorDatabase] = None

    async def connect(self) -> bool:
        if os.environ.get("USE_INMEMORY_DB", "").lower() in ("1", "true", "yes"):
            self.db = InMemoryDatabase()
            logger.info("Using in-memory database (USE_INMEMORY_DB=true)")
            return True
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
        if isinstance(self.db, InMemoryDatabase):
            return {"ok": True, "latency_ms": 0.1, "error": None}
        if self.client is None:
            return {"ok": False, "latency_ms": None, "error": "NotConnected"}
        start = time.perf_counter()
        try:
            await self.client.admin.command("ping")
        except Exception as exc:  # report type only; messages can contain hosts
            return {"ok": False, "latency_ms": None, "error": type(exc).__name__}
        return {"ok": True, "latency_ms": round((time.perf_counter() - start) * 1000, 2), "error": None}

    async def ensure_validators(self) -> None:
        existing = set(await self.db.list_collection_names())
        for name, spec in COLLECTIONS.items():
            try:
                if name in existing:
                    await self.db.command({"collMod": name, "validator": spec["validator"], "validationLevel": "strict", "validationAction": "error"})
                else:
                    await self.db.create_collection(name, validator=spec["validator"], validationLevel="strict", validationAction="error")
            except Exception as exc:
                logger.error("Validator setup failed", extra={"collection": name, "error_type": type(exc).__name__})

    async def ensure_indexes(self) -> None:
        await self.ensure_validators()
        for collection, models in INDEXES.items():
            for model in models:
                try:
                    await self.db[collection].create_indexes([model])
                except Exception as exc:
                    logger.error("Index creation failed", extra={"collection": collection, "error_type": type(exc).__name__})

    def close(self) -> None:
        if self.client is not None:
            self.client.close()
