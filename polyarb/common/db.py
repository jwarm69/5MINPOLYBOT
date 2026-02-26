"""Async database engine and session factory for TimescaleDB.

Usage:
    db = Database(config.timescale.dsn)
    await db.init()
    async with db.session() as s:
        s.add(row)
    await db.close()
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .timescale import Base

logger = structlog.get_logger()


class Database:
    """Manages async SQLAlchemy engine + session factory."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._engine = create_async_engine(dsn, echo=False, pool_size=5, max_overflow=5)
        self._session_factory = async_sessionmaker(self._engine, expire_on_commit=False)

    async def init(self) -> None:
        """Create tables if they don't exist."""
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("db.initialized", dsn=self._dsn.split("@")[-1])

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self._session_factory() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    async def close(self) -> None:
        await self._engine.dispose()
        logger.info("db.closed")
