"""Position exit logic — spec section 8.

Runs on 1s timer, checks each open position for exit triggers:
- Edge close: |edge_bps| < EXIT_EDGE_BPS (50)
- Time stop: position age > MAX_HOLD_S (60)
- Loss stop: mark-to-market loss > STOP_LOSS_USD ($150)
"""

from __future__ import annotations

import asyncio

import structlog

from ...common.bus import EventBus, Topic
from ...common.config import ExecutionSettings
from ...common.metrics import MetricsCollector
from ...common.redis_state import RedisState
from ...common.schemas import FillEvent, OrderEvent
from ...common.utils import timestamp_ms
from .polymarket_client import PolymarketClient

logger = structlog.get_logger()


async def run_exit_manager(
    client: PolymarketClient,
    state: RedisState,
    bus: EventBus,
    config: ExecutionSettings,
    metrics: MetricsCollector,
) -> None:
    """Periodically check all open positions for exit conditions."""
    logger.info("exit_manager.starting")

    while True:
        try:
            positions = await state.get_open_positions()
            for pos in positions:
                exit_reason = await _check_exit(pos, state, config)
                if exit_reason:
                    await _execute_exit(pos, exit_reason, client, state, bus, config, metrics)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error("exit_manager.error", error=str(e))

        await asyncio.sleep(1.0)


async def _check_exit(
    pos: dict,
    state: RedisState,
    config: ExecutionSettings,
) -> str | None:
    """Check if a position should be exited. Returns reason or None."""
    now = timestamp_ms()
    token_id = pos.get("market_id", "")
    signal_token_id = pos.get("signal_token_id", token_id)
    opened = pos.get("opened_ts_ms", now)
    max_hold_s = pos.get("exit_max_hold_s", config.max_hold_s)
    exit_edge_bps = pos.get("exit_edge_bps", 50.0)
    stop_loss_usd = pos.get("exit_stop_loss_usd", config.stop_loss_usd)

    # 1. Time stop
    age_s = (now - opened) / 1000
    if age_s > max_hold_s:
        return f"time_stop: {age_s:.0f}s > {max_hold_s}s"

    # 2. Edge close
    edge = await state.get_edge(signal_token_id)
    if edge:
        edge_bps = abs(edge.get("edge_bps", 0))
        # Exit if edge has collapsed below threshold
        if edge_bps < exit_edge_bps:
            return f"edge_close: {edge_bps:.1f}bps < {exit_edge_bps}bps"

    # 3. Loss stop (mark-to-market)
    entry_price = pos.get("entry_price", 0)
    size_usd = pos.get("size_usd", 0)
    pm_best = await state.get_pm_best(token_id)
    if pm_best and entry_price > 0:
        current_mid = pm_best.get("mid", entry_price)
        side = pos.get("side", "")

        if side in ("BUY_YES", "BUY_NO"):
            # Long YES: profit if mid goes up
            mtm_pnl = (current_mid - entry_price) * (size_usd / entry_price)
        else:
            # Short token: profit if mid goes down
            mtm_pnl = (entry_price - current_mid) * (size_usd / entry_price)

        if mtm_pnl < -stop_loss_usd:
            return f"loss_stop: ${mtm_pnl:.2f} < -${stop_loss_usd}"

    return None


async def _execute_exit(
    pos: dict,
    reason: str,
    client: PolymarketClient,
    state: RedisState,
    bus: EventBus,
    config: ExecutionSettings,
    metrics: MetricsCollector,
) -> None:
    """Exit a position."""
    token_id = pos.get("market_id", "")
    intent_id = pos.get("intent_id", "")
    side = pos.get("side", "")
    entry_price = pos.get("entry_price", 0)
    size_usd = pos.get("size_usd", 0)

    logger.info(
        "exit_manager.exiting",
        intent_id=intent_id,
        reason=reason,
        token_id=token_id[:16],
    )

    # Determine exit side (opposite of entry)
    if side in ("BUY_YES", "BUY_NO"):
        exit_side = "SELL"
    else:
        exit_side = "BUY"

    # Get current price for exit
    pm_best = await state.get_pm_best(token_id)
    if pm_best:
        if exit_side == "SELL":
            exit_price = pm_best.get("best_bid", 0.5)
        else:
            exit_price = pm_best.get("best_ask", 0.5)
    else:
        exit_price = 0.5

    size = size_usd / entry_price if entry_price > 0 else 0

    # Place exit order
    order_id = await client.place_limit_order(token_id, exit_side, exit_price, size)

    order_event = OrderEvent(
        order_id=order_id,
        ts_ms=timestamp_ms(),
        market_id=token_id,
        side=f"EXIT_{side}",
        limit_price=exit_price,
        size=size,
        status="PLACED",
        intent_id=intent_id,
    )
    await bus.publish(Topic.TRADE_ORDERS, order_event)

    if client.paper_mode:
        # Simulate exit fill
        pnl = _calc_pnl(side, entry_price, exit_price, size_usd)
        fill = FillEvent(
            ts_ms=timestamp_ms(),
            order_id=order_id,
            market_id=token_id,
            price=exit_price,
            size=size,
            fee=size * exit_price * 0.002,
            pnl_est=pnl,
        )
        await bus.publish(Topic.TRADE_FILLS, fill)

        metrics.counter("exits_total")
        metrics.gauge("pnl_last_trade", pnl)
        logger.info(
            "exit_manager.paper_exit",
            intent_id=intent_id,
            pnl=round(pnl, 2),
            reason=reason,
        )

    # Remove from open positions
    await state.remove_position(intent_id)


def _calc_pnl(side: str, entry: float, exit: float, size_usd: float) -> float:
    """Calculate realized PnL for a closed position."""
    contracts = size_usd / entry if entry > 0 else 0
    if side in ("BUY_YES", "BUY_NO"):
        return (exit - entry) * contracts
    else:
        return (entry - exit) * contracts
