"""Ingest service — launches CEX + PM feeds as asyncio tasks."""

from __future__ import annotations

import asyncio

import aiohttp
import structlog

from ...common.bus import EventBus
from ...common.config import AppSettings
from ...common.metrics import MetricsCollector
from .cex_binance_ws import cex_health_loop, run_cex_binance_ws
from .market_scanner import scan_btc_markets
from .polymarket_poller import run_polymarket_poller

logger = structlog.get_logger()


async def run_ingest(
    bus: EventBus,
    config: AppSettings,
    metrics: MetricsCollector,
) -> None:
    """Start all ingest feeds. Runs until cancelled."""
    logger.info("ingest.starting")

    # Discover BTC price target markets
    async with aiohttp.ClientSession() as session:
        markets = await scan_btc_markets(session)

    if not markets:
        logger.warning("ingest.no_btc_markets_found")

    tasks = [
        asyncio.create_task(
            run_cex_binance_ws(bus, config.ingest, metrics),
            name="cex_binance_ws",
        ),
        asyncio.create_task(
            run_polymarket_poller(bus, markets, config.ingest, metrics),
            name="pm_poller",
        ),
        asyncio.create_task(
            cex_health_loop(bus),
            name="cex_health",
        ),
        asyncio.create_task(
            _market_rescan_loop(bus, config, metrics),
            name="market_rescan",
        ),
    ]

    logger.info("ingest.running", task_count=len(tasks), market_count=len(markets))
    try:
        await asyncio.gather(*tasks)
    except asyncio.CancelledError:
        logger.info("ingest.shutting_down")
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _market_rescan_loop(
    bus: EventBus,
    config: AppSettings,
    metrics: MetricsCollector,
) -> None:
    """Periodically rescan for new BTC markets."""
    interval = config.ingest.market_scan_interval_s
    while True:
        await asyncio.sleep(interval)
        try:
            async with aiohttp.ClientSession() as session:
                markets = await scan_btc_markets(session)
            logger.info("ingest.rescan_complete", market_count=len(markets))
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error("ingest.rescan_error", error=str(e))
