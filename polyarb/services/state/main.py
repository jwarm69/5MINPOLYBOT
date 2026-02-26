"""State service — subscribes to bus topics, updates Redis, triggers edge detection."""

from __future__ import annotations

import asyncio

import structlog

from ...common.bus import EventBus, Topic
from ...common.config import AppSettings
from ...common.metrics import MetricsCollector
from ...common.redis_state import RedisState
from ...common.schemas import TargetMarket
from .consumers import on_cex_tick, on_pm_orderbook
from .edge_trigger import EdgeDetector

logger = structlog.get_logger()


async def run_state(
    bus: EventBus,
    state: RedisState,
    config: AppSettings,
    metrics: MetricsCollector,
    markets: dict[str, TargetMarket],
) -> None:
    """Subscribe to data topics and maintain Redis state."""
    logger.info("state.starting")

    edge_detector = EdgeDetector(config.edge, markets)

    tasks = [
        asyncio.create_task(
            _consume_cex_ticks(bus, state, edge_detector),
            name="state_cex",
        ),
        asyncio.create_task(
            _consume_pm_books(bus, state, edge_detector, metrics),
            name="state_pm",
        ),
    ]

    logger.info("state.running")
    try:
        await asyncio.gather(*tasks)
    except asyncio.CancelledError:
        logger.info("state.shutting_down")
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _consume_cex_ticks(
    bus: EventBus,
    state: RedisState,
    edge_detector: EdgeDetector,
) -> None:
    async for data in bus.subscribe(Topic.CEX_TICKS):
        try:
            await on_cex_tick(state, data)
            # Feed price to vol calculator
            mid = data.get("mid", 0)
            ts = data.get("ts_ms", 0)
            if mid > 0:
                edge_detector.update_cex_price(mid, ts)
        except Exception as e:
            logger.error("state.cex_tick_error", error=str(e))


async def _consume_pm_books(
    bus: EventBus,
    state: RedisState,
    edge_detector: EdgeDetector,
    metrics: MetricsCollector,
) -> None:
    async for data in bus.subscribe(Topic.PM_ORDERBOOK):
        try:
            await on_pm_orderbook(state, data)
            # Run edge detection after each book update
            await edge_detector.check_edge(data, state, bus, metrics)
        except Exception as e:
            logger.error("state.pm_book_error", error=str(e))
