"""Polymarket REST poller — order book polling with reconnection hardening.

Polls get_orderbook() every poll_interval_ms per active token.
Handles session failures with exponential backoff and health status reporting.
"""

from __future__ import annotations

import asyncio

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
    """Poll Polymarket CLOB REST API for order books with auto-recovery."""
    if not markets:
        logger.warning("pm_poller.no_markets")
        return

    interval = config.poll_interval_ms / 1000.0
    backoff = 1.0
    max_backoff = 60.0

    while True:
        try:
            async with aiohttp.ClientSession() as session:
                logger.info("pm_poller.session_opened")
                backoff = 1.0

                while True:
                    cycle_errors = 0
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
                            except aiohttp.ClientError as e:
                                cycle_errors += 1
                                logger.warning(
                                    "pm_poller.request_error",
                                    token_id=token_id[:16],
                                    error=str(e),
                                )
                            except Exception as e:
                                cycle_errors += 1
                                logger.error(
                                    "pm_poller.error",
                                    token_id=token_id[:16],
                                    error=str(e),
                                )

                    # Health heartbeat — DEGRADED if any fetch failed this cycle
                    status = "OK" if cycle_errors == 0 else "DEGRADED"
                    hb = HealthHeartbeat(
                        service="pm_poller",
                        status=status,
                        latency_ms=0,
                        ts_ms=timestamp_ms(),
                    )
                    await bus.publish(Topic.HEALTH, hb)
                    await asyncio.sleep(interval)

        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error(
                "pm_poller.session_error",
                error=str(e),
                backoff=backoff,
            )
            hb = HealthHeartbeat(
                service="pm_poller",
                status="DOWN",
                latency_ms=0,
                ts_ms=timestamp_ms(),
            )
            await bus.publish(Topic.HEALTH, hb)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, max_backoff)


async def _fetch_orderbook(
    session: aiohttp.ClientSession,
    token_id: str,
):
    """Fetch order book from Polymarket CLOB REST API."""
    url = f"{CLOB_HOST}/book"
    params = {"token_id": token_id}

    async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as resp:
        if resp.status != 200:
            logger.warning("pm_poller.http_error", status=resp.status, token_id=token_id[:16])
            return None
        data = await resp.json()

    raw_bids = data.get("bids", [])
    raw_asks = data.get("asks", [])
    if not raw_bids and not raw_asks:
        return None

    return raw_pm_book_to_orderbook(token_id, raw_bids, raw_asks)
