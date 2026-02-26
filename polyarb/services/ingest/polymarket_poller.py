"""Polymarket REST poller — MVP orderbook polling.

Polls get_orderbook() every poll_interval_ms per active token.
Phase 2 replaces this with WebSocket feed.
"""

from __future__ import annotations

import asyncio
import os

import aiohttp
import structlog

from ...common.bus import EventBus, Topic
from ...common.config import IngestSettings
from ...common.metrics import MetricsCollector
from ...common.schemas import HealthHeartbeat, TargetMarket
from ...common.utils import timestamp_ms
from .normalize import raw_pm_book_to_orderbook

logger = structlog.get_logger()

CLOB_HOST = "https://clob.polymarket.com"


async def run_polymarket_poller(
    bus: EventBus,
    markets: list[TargetMarket],
    config: IngestSettings,
    metrics: MetricsCollector,
) -> None:
    """Poll Polymarket CLOB REST API for order books."""
    if not markets:
        logger.warning("pm_poller.no_markets")
        return

    interval = config.poll_interval_ms / 1000.0

    async with aiohttp.ClientSession() as session:
        while True:
            for market in markets:
                token_ids = [market.token_id]
                if market.neg_token_id:
                    token_ids.append(market.neg_token_id)
                for token_id in token_ids:
                    try:
                        book = await _fetch_orderbook(session, token_id)
                        if book is not None:
                            await bus.publish(Topic.PM_ORDERBOOK, book)
                            metrics.counter("pm_books_total", token_id=token_id[:16])
                            metrics.gauge(
                                "pm_mid",
                                book.mid,
                                token_id=token_id[:16],
                            )
                    except asyncio.CancelledError:
                        raise
                    except Exception as e:
                        logger.error(
                            "pm_poller.error",
                            token_id=token_id[:16],
                            error=str(e),
                        )

            # Health heartbeat
            hb = HealthHeartbeat(
                service="pm_poller",
                status="OK",
                latency_ms=0,
                ts_ms=timestamp_ms(),
            )
            await bus.publish(Topic.HEALTH, hb)
            await asyncio.sleep(interval)


async def _fetch_orderbook(
    session: aiohttp.ClientSession,
    token_id: str,
):
    """Fetch order book from Polymarket CLOB REST API."""
    url = f"{CLOB_HOST}/book"
    params = {"token_id": token_id}

    async with session.get(url, params=params) as resp:
        if resp.status != 200:
            logger.warning("pm_poller.http_error", status=resp.status, token_id=token_id[:16])
            return None
        data = await resp.json()

    raw_bids = data.get("bids", [])
    raw_asks = data.get("asks", [])
    if not raw_bids and not raw_asks:
        return None

    return raw_pm_book_to_orderbook(token_id, raw_bids, raw_asks)
