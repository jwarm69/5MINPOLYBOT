"""Real-time risk state updates after fills and exits.

Subscribes to TRADE_FILLS, updates Redis risk state.
Triggers circuit breaker if daily loss limit is hit.
"""

from __future__ import annotations

import structlog

from ...common.bus import EventBus, Topic
from ...common.config import RiskSettings
from ...common.metrics import MetricsCollector
from ...common.redis_state import RedisState
from ...common.schemas import FillEvent, RiskEvent
from ...common.utils import timestamp_ms

logger = structlog.get_logger()


async def run_risk_recheck(
    bus: EventBus,
    state: RedisState,
    config: RiskSettings,
    metrics: MetricsCollector,
) -> None:
    """Monitor fills and update risk state."""
    async for data in bus.subscribe(Topic.TRADE_FILLS):
        try:
            fill = FillEvent(**data)

            # Update realized PnL
            risk = await state.update_risk_pnl(fill.pnl_est, config.daily_loss_limit)

            metrics.gauge("risk_realized_pnl", risk["realized_pnl"])
            metrics.gauge("risk_loss_remaining", risk["loss_remaining"])
            metrics.gauge("risk_open_count", risk["open_count"])

            # Circuit breaker checks
            if risk["loss_remaining"] <= 0:
                logger.warning(
                    "risk.daily_loss_limit",
                    realized_pnl=risk["realized_pnl"],
                    limit=config.daily_loss_limit,
                )
                event = RiskEvent(
                    ts_ms=timestamp_ms(),
                    event_type="DAILY_LOSS_LIMIT",
                    details=risk,
                )
                await bus.publish(Topic.RISK_EVENTS, event)
                metrics.counter("circuit_breaker_trips")

            # Drawdown check
            if risk.get("dd_pct", 0) >= config.max_drawdown_pct:
                logger.warning(
                    "risk.max_drawdown",
                    dd_pct=risk["dd_pct"],
                    limit=config.max_drawdown_pct,
                )
                event = RiskEvent(
                    ts_ms=timestamp_ms(),
                    event_type="MAX_DRAWDOWN",
                    details=risk,
                )
                await bus.publish(Topic.RISK_EVENTS, event)

        except Exception as e:
            logger.error("risk_recheck.error", error=str(e))
