"""Event handlers that update Redis hot state."""

from __future__ import annotations

import structlog

from ...common.redis_state import RedisState
from ...common.schemas import CexTick, PMOrderbook

logger = structlog.get_logger()


async def on_cex_tick(state: RedisState, data: dict) -> None:
    """Update cex:{symbol}:best in Redis."""
    tick = CexTick(**data)
    await state.set_cex_best(tick)


async def on_pm_orderbook(state: RedisState, data: dict) -> None:
    """Update pm:{token_id}:best and pm:{token_id}:depth in Redis."""
    book = PMOrderbook(**data)
    await state.set_pm_book(book)
