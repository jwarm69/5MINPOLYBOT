"""Binance BTC/USDT spot websocket feed via ccxt.pro.

Normalizes to CexTick, publishes to CEX_TICKS topic.
Auto-reconnects with exponential backoff.
"""

from __future__ import annotations

import asyncio

import structlog

from ...common.bus import EventBus, Topic
from ...common.config import IngestSettings
from ...common.metrics import MetricsCollector
from ...common.schemas import CexTick, HealthHeartbeat
from ...common.utils import timestamp_ms

logger = structlog.get_logger()


async def run_cex_binance_ws(
    bus: EventBus,
    config: IngestSettings,
    metrics: MetricsCollector,
) -> None:
    """Stream Binance BTC/USDT order book via ccxt.pro websocket."""
    import ccxt.pro as ccxtpro

    exchange = ccxtpro.binance({"enableRateLimit": True})
    symbol = "BTC/USDT"
    delay = config.ws_reconnect_delay_s
    max_delay = 30.0

    try:
        while True:
            try:
                logger.info("cex.binance.connecting", symbol=symbol)
                while True:
                    book = await exchange.watch_order_book(symbol)
                    bids = book.get("bids", [])
                    asks = book.get("asks", [])
                    if not bids or not asks:
                        continue

                    bid = float(bids[0][0])
                    ask = float(asks[0][0])
                    mid = (bid + ask) / 2
                    ts = int(book.get("timestamp", 0)) or timestamp_ms()

                    tick = CexTick(
                        exchange="binance",
                        symbol=symbol,
                        bid=bid,
                        ask=ask,
                        mid=mid,
                        ts_ms=ts,
                    )
                    await bus.publish(Topic.CEX_TICKS, tick)
                    metrics.gauge("cex_btc_mid", mid, exchange="binance")
                    metrics.counter("cex_ticks_total", exchange="binance")

                    # Reset backoff on success
                    delay = config.ws_reconnect_delay_s

            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error("cex.binance.error", error=str(e), reconnect_delay=delay)
                hb = HealthHeartbeat(
                    service="cex_binance",
                    status="DEGRADED",
                    latency_ms=0,
                    ts_ms=timestamp_ms(),
                )
                await bus.publish(Topic.HEALTH, hb)
                await asyncio.sleep(delay)
                delay = min(delay * 2, max_delay)
    finally:
        await exchange.close()


async def cex_health_loop(bus: EventBus) -> None:
    """Publish health heartbeat every 5 seconds when healthy."""
    while True:
        hb = HealthHeartbeat(
            service="cex_binance",
            status="OK",
            latency_ms=0,
            ts_ms=timestamp_ms(),
        )
        await bus.publish(Topic.HEALTH, hb)
        await asyncio.sleep(5)
