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
            no_token_id = market.neg_token_id or ""
            no_pm_best = await state.get_pm_best(no_token_id) if no_token_id else None
            no_pm_depth = await state.get_pm_depth(no_token_id) if no_token_id else None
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
                no_token_id=no_token_id,
                no_pm_best_bid=no_pm_best.get("best_bid", 0) if no_pm_best else 0,
                no_pm_best_ask=no_pm_best.get("best_ask", 1) if no_pm_best else 1,
                no_pm_depth_1pct=no_pm_depth.get("depth_usd_1pct", 0) if no_pm_depth else 0,
                no_pm_spread_bps=no_pm_depth.get("spread_bps", 0) if no_pm_depth else 0,
                positions=positions,
                risk_state=risk,
                strike_price=market.strike_price,
                expiry_ts=market.expiry_ts,
                min_edge_bps=config.edge.min_edge_bps,
                confidence_min=config.edge.confidence_min,
                liquidity_min_usd=config.risk.liquidity_min_usd,
                max_concurrent=config.risk.max_concurrent,
                max_position_usd=config.risk.max_position_usd,
                max_drawdown_pct=config.risk.max_drawdown_pct,
                correlation_threshold=config.risk.correlation_threshold,
                bankroll=config.risk.bankroll,
                liquidity_take_fraction=config.execution.liquidity_take_fraction,
                maker_ttl_ms=config.execution.maker_ttl_ms,
                max_reprices=config.execution.max_reprices,
                exit_edge_bps=config.edge.exit_edge_bps,
                exit_max_hold_s=config.execution.max_hold_s,
                exit_stop_loss_usd=config.execution.stop_loss_usd,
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
