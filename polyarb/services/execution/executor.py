"""Maker-first sniper — spec section 8.

1. Place limit order with TTL
2. Monitor for fills (polling MVP, WS Phase 2)
3. If not filled + edge strong + reprices remaining → cancel + replace
4. Partial fills: continue if favorable, else cancel remainder
5. Publishes OrderEvent and FillEvent
"""

from __future__ import annotations

import asyncio
import uuid

import structlog

from ...common.bus import EventBus, Topic
from ...common.config import ExecutionSettings
from ...common.metrics import MetricsCollector
from ...common.redis_state import RedisState
from ...common.schemas import FillEvent, OrderEvent, OrderIntent
from ...common.utils import timestamp_ms
from .polymarket_client import PolymarketClient
from .preflight import preflight_check

logger = structlog.get_logger()


async def execute_intent(
    intent: OrderIntent,
    client: PolymarketClient,
    state: RedisState,
    bus: EventBus,
    config: ExecutionSettings,
    metrics: MetricsCollector,
) -> None:
    """Execute a single trade intent with maker-first logic."""

    # Pre-flight validation
    ok, reason = await preflight_check(intent, state, config)
    if not ok:
        logger.info("executor.preflight_failed", intent_id=intent.intent_id, reason=reason)
        metrics.counter("preflight_failures")
        return

    # Determine order side for CLOB
    if intent.action in ("BUY_YES", "BUY_NO"):
        clob_side = "BUY"
    else:
        clob_side = "SELL"

    token_id = intent.market_id
    price = intent.limit_price
    # Convert USD size to contract size: size_contracts = size_usd / price
    size = intent.size_usd / price if price > 0 else 0
    reprices_left = intent.max_reprices

    # Place initial order
    order_id = await client.place_limit_order(token_id, clob_side, price, size)

    order_event = OrderEvent(
        order_id=order_id,
        ts_ms=timestamp_ms(),
        market_id=token_id,
        side=intent.action,
        limit_price=price,
        size=size,
        status="PLACED",
        intent_id=intent.intent_id,
    )
    await bus.publish(Topic.TRADE_ORDERS, order_event)
    metrics.counter("orders_placed")

    # Track position in Redis
    position = {
        "intent_id": intent.intent_id,
        "order_id": order_id,
        "market_id": token_id,
        "signal_token_id": intent.features.get("signal_token_id", token_id),
        "side": intent.action,
        "entry_price": price,
        "size_usd": intent.size_usd,
        "strike_price": intent.features.get("strike_price", 0),
        "expiry_ts": intent.features.get("expiry_ts", 0),
        "exit_edge_bps": intent.exit_edge_bps,
        "exit_max_hold_s": intent.exit_max_hold_s,
        "exit_stop_loss_usd": intent.exit_stop_loss_usd,
        "opened_ts_ms": timestamp_ms(),
    }
    await state.add_position(position)

    # Monitor for fill (polling MVP)
    ttl_s = intent.ttl_ms / 1000.0
    filled = False

    if client.paper_mode:
        # Paper mode: simulate fill after a short delay
        await asyncio.sleep(min(ttl_s, 0.1))
        fill = await client.simulate_fill(order_id, token_id, price, size)
        await bus.publish(Topic.TRADE_FILLS, fill)
        metrics.counter("fills_total")
        filled = True

        # Slippage tracking: compare intent price vs actual fill price
        slippage_bps = abs(fill.price - intent.limit_price) / intent.limit_price * 10_000
        metrics.histogram("slippage_bps", slippage_bps, side=intent.action)

        fill_order = OrderEvent(
            order_id=order_id,
            ts_ms=timestamp_ms(),
            market_id=token_id,
            side=intent.action,
            limit_price=price,
            size=size,
            status="FILLED",
            intent_id=intent.intent_id,
        )
        await bus.publish(Topic.TRADE_ORDERS, fill_order)
        logger.info(
            "executor.paper_fill",
            intent_id=intent.intent_id,
            price=price,
            size=round(size, 2),
            slippage_bps=round(slippage_bps, 1),
        )
    else:
        # Live mode: poll for fill status
        deadline = timestamp_ms() + intent.ttl_ms
        while timestamp_ms() < deadline:
            await asyncio.sleep(0.2)
            orders = await client.get_open_orders(token_id)
            order = next((o for o in orders if o.get("id") == order_id), None)
            if order is None:
                # Order no longer open — either filled or cancelled
                filled = True
                break

        if not filled and reprices_left > 0:
            # Reprice: cancel and place at new price
            cancelled = await client.cancel_order(order_id)
            if cancelled:
                # Get fresh book for new price
                pm_best = await state.get_pm_best(token_id)
                if pm_best:
                    new_price = pm_best.get("best_bid", price) + 0.01
                    new_price = min(max(new_price, 0.01), 0.99)
                    logger.info(
                        "executor.reprice",
                        intent_id=intent.intent_id,
                        old_price=price,
                        new_price=new_price,
                        reprices_left=reprices_left - 1,
                    )
                    # Recursive reprice with decremented counter
                    intent_copy = intent.model_copy(
                        update={
                            "limit_price": new_price,
                            "max_reprices": reprices_left - 1,
                            "ts_ms": timestamp_ms(),
                        }
                    )
                    await execute_intent(intent_copy, client, state, bus, config, metrics)
                    return

        if not filled:
            # Cancel unfilled order
            await client.cancel_order(order_id)
            cancel_event = OrderEvent(
                order_id=order_id,
                ts_ms=timestamp_ms(),
                market_id=token_id,
                side=intent.action,
                limit_price=price,
                size=size,
                status="CANCELLED",
                intent_id=intent.intent_id,
            )
            await bus.publish(Topic.TRADE_ORDERS, cancel_event)
            metrics.counter("orders_cancelled")
            await state.remove_position(intent.intent_id)
