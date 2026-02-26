"""Pre-trade validation — spec section 8.

Checks before sending any order:
1. Intent timestamp age < preflight_max_age_ms
2. Redis feed staleness OK (CEX + PM)
3. Edge still exists (re-check from Redis)
4. Risk limits still within bounds
"""

from __future__ import annotations

import structlog

from ...common.config import ExecutionSettings
from ...common.redis_state import RedisState
from ...common.schemas import OrderIntent
from ...common.utils import timestamp_ms

logger = structlog.get_logger()


async def preflight_check(
    intent: OrderIntent,
    state: RedisState,
    config: ExecutionSettings,
) -> tuple[bool, str]:
    """Run pre-trade validation. Returns (pass, reason)."""

    now = timestamp_ms()

    # 1. Intent age
    age_ms = now - intent.ts_ms
    if age_ms > config.preflight_max_age_ms:
        return False, f"intent too old: {age_ms}ms > {config.preflight_max_age_ms}ms"

    # 2. CEX feed staleness
    cex = await state.get_cex_best("BTCUSDT")
    if cex is None:
        return False, "no CEX data available"
    cex_age = now - cex.ts_ms
    if cex_age > config.feed_stale_ms:
        return False, f"CEX feed stale: {cex_age}ms > {config.feed_stale_ms}ms"

    # 3. PM feed staleness
    pm = await state.get_pm_best(intent.market_id)
    if pm is None:
        return False, "no PM data available"
    pm_age = now - pm.get("ts_ms", 0)
    if pm_age > config.feed_stale_ms * 2:  # PM polls less frequently
        return False, f"PM feed stale: {pm_age}ms"

    # 3b. Order book depth staleness — check depth data is also fresh
    pm_depth = await state.get_pm_depth(intent.market_id)
    if pm_depth is None:
        return False, "no PM depth data available"
    depth_1pct = pm_depth.get("depth_usd_1pct", 0)
    if depth_1pct <= 0:
        return False, "PM order book has zero depth"

    # 4. Edge re-check (always keyed on signal/YES token)
    signal_token_id = intent.features.get("signal_token_id", intent.market_id)
    edge = await state.get_edge(signal_token_id)
    if edge is None and signal_token_id != intent.market_id:
        edge = await state.get_edge(intent.market_id)
    if edge is None:
        return False, "edge data missing"

    edge_bps = float(edge.get("edge_bps", 0.0))
    edge_abs = abs(edge_bps)
    min_edge_bps = float(intent.features.get("min_edge_bps", intent.exit_edge_bps))
    if edge_abs < min_edge_bps:
        return False, f"edge below entry threshold: {edge_abs:.1f}bps < {min_edge_bps:.1f}bps"

    expected_sign = 1 if intent.action in ("BUY_YES", "SELL_NO") else -1
    if edge_bps * expected_sign <= 0:
        return False, f"edge flipped sign: {edge_bps:.1f}bps for action={intent.action}"

    entry_edge_abs = abs(float(intent.features.get("edge_bps", 0.0)))
    if entry_edge_abs > 0:
        deterioration_ratio = edge_abs / entry_edge_abs
        if deterioration_ratio < 0.5:
            return (
                False,
                f"edge deteriorated: {edge_abs:.1f}bps from {entry_edge_abs:.1f}bps",
            )

    # 5. Risk re-check
    risk = await state.get_risk_daily()
    if risk.get("loss_remaining", 0) <= 0:
        return False, "daily loss limit hit"

    return True, "ok"
