"""Lightweight HTTP API — /metrics (Prometheus) + /status (JSON health).

Runs as an asyncio task alongside the trading services.
"""

from __future__ import annotations

import json
import time

import structlog
from aiohttp import web

from .common.config import AppSettings
from .common.redis_state import RedisState
from .common.utils import timestamp_ms

logger = structlog.get_logger()

_BOOT_TS = time.time()


async def _handle_metrics(request: web.Request) -> web.Response:
    """Prometheus scrape endpoint — returns metrics in text exposition format."""
    from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

    body = generate_latest()
    return web.Response(body=body, content_type=CONTENT_TYPE_LATEST)


async def _handle_status(request: web.Request) -> web.Response:
    """JSON status endpoint — positions, risk, service health."""
    state: RedisState = request.app["state"]
    config: AppSettings = request.app["config"]

    positions = await state.get_open_positions()
    risk = await state.get_risk_daily()

    # Gather service health from Redis
    services = {}
    for svc in ("cex_binance", "pm_poller", "ingest", "state", "orchestrator", "execution"):
        health = await state.get_health(svc)
        if health:
            services[svc] = health
        else:
            services[svc] = {"status": "UNKNOWN"}

    body = {
        "ts": timestamp_ms(),
        "uptime_s": round(time.time() - _BOOT_TS, 1),
        "paper_mode": config.paper_mode,
        "risk": risk,
        "open_positions": len(positions),
        "positions": positions,
        "services": services,
    }
    return web.json_response(body)


async def _handle_health(request: web.Request) -> web.Response:
    """Simple liveness probe."""
    return web.json_response({"status": "ok"})


async def run_http_server(
    state: RedisState,
    config: AppSettings,
) -> None:
    """Start the aiohttp server. Blocks until cancelled."""
    app = web.Application()
    app["state"] = state
    app["config"] = config

    app.router.add_get("/health", _handle_health)
    app.router.add_get("/status", _handle_status)

    if config.monitoring.metrics_backend == "prometheus":
        app.router.add_get("/metrics", _handle_metrics)

    port = config.monitoring.http_port
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    logger.info("api.starting", port=port, prometheus=config.monitoring.metrics_backend == "prometheus")
    await site.start()

    # Block forever — caller will cancel us
    try:
        while True:
            await __import__("asyncio").sleep(3600)
    finally:
        await runner.cleanup()
