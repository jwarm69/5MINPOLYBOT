"""Single-process MVP runner — launches all services as asyncio tasks.

Usage:
    python -m 5MINPOLYBOT.main --paper     # Paper trading (default)
    python -m 5MINPOLYBOT.main --live --confirm-live  # Real money
"""

from __future__ import annotations

import argparse
import asyncio
import signal
import sys

import structlog

from .common.bus import InProcessBus
from .common.config import load_settings
from .common.metrics import ConsoleMetrics
from .common.redis_state import RedisState

structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.add_log_level,
        structlog.dev.ConsoleRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(20),
)

logger = structlog.get_logger()


async def run(paper_mode: bool) -> None:
    """Main async entry point."""
    config = load_settings()
    config.paper_mode = paper_mode

    bus = InProcessBus()
    state = RedisState(
        host=config.redis.host,
        port=config.redis.port,
        db=config.redis.db,
    )
    metrics = ConsoleMetrics()

    logger.info(
        "main.starting",
        paper_mode=paper_mode,
        redis=f"{config.redis.host}:{config.redis.port}",
        edge_min_bps=config.edge.min_edge_bps,
        confidence_min=config.edge.confidence_min,
        bankroll=config.risk.bankroll,
    )

    # Lazy imports to avoid loading all deps at parse time
    from .services.ingest.main import run_ingest
    from .services.ingest.market_scanner import scan_btc_markets
    from .services.orchestrator.main import run_orchestrator
    from .services.execution.main import run_execution
    from .services.state.main import run_state

    # Discover markets first
    import aiohttp
    async with aiohttp.ClientSession() as session:
        from .services.ingest.market_scanner import scan_btc_markets
        market_list = await scan_btc_markets(session)

    markets = {m.token_id: m for m in market_list}
    logger.info("main.markets_discovered", count=len(markets))

    # Build task list
    tasks = [
        asyncio.create_task(run_ingest(bus, config, metrics), name="ingest"),
        asyncio.create_task(run_state(bus, state, config, metrics, markets), name="state"),
        asyncio.create_task(run_orchestrator(bus, state, config, metrics, markets), name="orchestrator"),
        asyncio.create_task(run_execution(bus, state, config, metrics), name="execution"),
    ]

    # Graceful shutdown
    loop = asyncio.get_event_loop()
    shutdown = asyncio.Event()

    def _signal_handler():
        logger.info("main.shutdown_requested")
        shutdown.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler)

    # Wait for shutdown signal
    shutdown_task = asyncio.create_task(shutdown.wait())
    done, pending = await asyncio.wait(
        [*tasks, shutdown_task],
        return_when=asyncio.FIRST_COMPLETED,
    )

    # Cancel remaining tasks
    logger.info("main.shutting_down")
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await state.close()
    logger.info("main.shutdown_complete")


def main() -> None:
    parser = argparse.ArgumentParser(description="5MINPOLYBOT — Polymarket BTC Arb")
    parser.add_argument("--paper", action="store_true", default=True, help="Paper trading mode (default)")
    parser.add_argument("--live", action="store_true", help="Live trading mode")
    parser.add_argument("--confirm-live", action="store_true", help="Confirm live trading")
    args = parser.parse_args()

    paper_mode = True
    if args.live:
        if not args.confirm_live:
            print("ERROR: Live trading requires --confirm-live flag")
            print("Usage: python -m 5MINPOLYBOT.main --live --confirm-live")
            sys.exit(1)
        paper_mode = False
        print("WARNING: LIVE TRADING MODE — Real money at risk!")

    asyncio.run(run(paper_mode))


if __name__ == "__main__":
    main()
