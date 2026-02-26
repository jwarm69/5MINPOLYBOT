"""Execution service — subscribes to TRADE_INTENTS, runs executor + exit manager."""

from __future__ import annotations

import asyncio

import structlog

from ...common.bus import EventBus, Topic
from ...common.config import AppSettings
from ...common.metrics import MetricsCollector
from ...common.redis_state import RedisState
from ...common.schemas import OrderIntent
from .executor import execute_intent
from .exit_manager import run_exit_manager
from .polymarket_client import PolymarketClient
from .risk_recheck import run_risk_recheck

logger = structlog.get_logger()


async def run_execution(
    bus: EventBus,
    state: RedisState,
    config: AppSettings,
    metrics: MetricsCollector,
) -> None:
    """Start execution service: intent consumer + exit manager + risk monitor."""
    logger.info("execution.starting", paper_mode=config.paper_mode)

    client = PolymarketClient(paper_mode=config.paper_mode)

    tasks = [
        asyncio.create_task(
            _consume_intents(bus, state, client, config, metrics),
            name="intent_consumer",
        ),
        asyncio.create_task(
            run_exit_manager(client, state, bus, config.execution, metrics),
            name="exit_manager",
        ),
        asyncio.create_task(
            run_risk_recheck(bus, state, config.risk, metrics),
            name="risk_recheck",
        ),
    ]

    logger.info("execution.running")
    try:
        await asyncio.gather(*tasks)
    except asyncio.CancelledError:
        logger.info("execution.shutting_down")
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _consume_intents(
    bus: EventBus,
    state: RedisState,
    client: PolymarketClient,
    config: AppSettings,
    metrics: MetricsCollector,
) -> None:
    """Process trade intents one at a time."""
    async for data in bus.subscribe(Topic.TRADE_INTENTS):
        try:
            intent = OrderIntent(**data)
            logger.info(
                "execution.intent_received",
                intent_id=intent.intent_id,
                action=intent.action,
                size=intent.size_usd,
                price=intent.limit_price,
            )
            await execute_intent(
                intent, client, state, bus, config.execution, metrics
            )
        except Exception as e:
            logger.error("execution.intent_error", error=str(e), exc_info=True)
