"""Orchestrator service — subscribes to EDGE_TRIGGERS, runs pipeline."""

from __future__ import annotations

import asyncio

import structlog

from ...common.bus import EventBus, Topic
from ...common.config import AppSettings
from ...common.metrics import MetricsCollector
from ...common.redis_state import RedisState
from ...common.schemas import EdgeTrigger, TargetMarket
from .nodes import DEFAULT_PIPELINE
from .pipeline import PipelineContext, run_pipeline

logger = structlog.get_logger()


async def run_orchestrator(
    bus: EventBus,
    state: RedisState,
    config: AppSettings,
    metrics: MetricsCollector,
    markets: dict[str, TargetMarket],
) -> None:
    """Consume edge triggers and run the decision pipeline."""
    logger.info("orchestrator.starting")

    async for data in bus.subscribe(Topic.EDGE_TRIGGERS):
        try:
            trigger = EdgeTrigger(**data)
            market = markets.get(trigger.token_id)
            if market is None:
                logger.warning("orchestrator.unknown_market", token_id=trigger.token_id[:16])
                continue

            # Build context from Redis state
            cex = await state.get_cex_best("BTCUSDT")
            pm_best = await state.get_pm_best(trigger.token_id)
            pm_depth = await state.get_pm_depth(trigger.token_id)
            positions = await state.get_open_positions()
            risk = await state.get_risk_daily()

            cex_mid = cex.mid if cex else 0.0

            ctx = PipelineContext(
                trigger=trigger,
                cex_mid=cex_mid,
                pm_best_bid=pm_best.get("best_bid", 0) if pm_best else 0,
                pm_best_ask=pm_best.get("best_ask", 1) if pm_best else 1,
                pm_mid=pm_best.get("mid", 0.5) if pm_best else 0.5,
                pm_depth_1pct=pm_depth.get("depth_usd_1pct", 0) if pm_depth else 0,
                pm_spread_bps=pm_depth.get("spread_bps", 0) if pm_depth else 0,
                positions=positions,
                risk_state=risk,
                strike_price=market.strike_price,
                expiry_ts=market.expiry_ts,
            )

            ctx = await run_pipeline(ctx, DEFAULT_PIPELINE)

            if not ctx.abort and ctx.intent is not None:
                await bus.publish(Topic.TRADE_INTENTS, ctx.intent)
                metrics.counter("intents_published")
                logger.info(
                    "orchestrator.intent_published",
                    intent_id=ctx.intent.intent_id,
                    side=ctx.intent.action,
                    size=ctx.intent.size_usd,
                    price=ctx.intent.limit_price,
                )
            else:
                metrics.counter("pipeline_aborts")

        except Exception as e:
            logger.error("orchestrator.error", error=str(e), exc_info=True)
