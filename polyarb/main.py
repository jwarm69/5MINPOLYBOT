"""Single-process runner — launches all services as asyncio tasks.

Usage:
    python -m polyarb --paper     # Paper trading (default)
    python -m polyarb --live --confirm-live  # Real money
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import signal
import sys

import structlog

from .common.bus import InProcessBus
from .common.config import load_settings
from .common.metrics import create_metrics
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
    metrics = create_metrics(config.monitoring)

    logger.info(
        "main.starting",
        paper_mode=paper_mode,
        redis=f"{config.redis.host}:{config.redis.port}",
        edge_min_bps=config.edge.min_edge_bps,
        confidence_min=config.edge.confidence_min,
        bankroll=config.risk.bankroll,
        metrics_backend=config.monitoring.metrics_backend,
    )

    # Lazy imports to avoid loading all deps at parse time
    from .api import run_http_server
    from .services.ingest.main import run_ingest
    from .services.ingest.market_scanner import scan_btc_markets
    from .services.orchestrator.main import run_orchestrator
    from .services.execution.main import run_execution
    from .services.state.main import run_state

    # Discover markets first
    import aiohttp
    async with aiohttp.ClientSession() as session:
        market_list = await scan_btc_markets(session)

    markets = {m.token_id: m for m in market_list}
    logger.info("main.markets_discovered", count=len(markets))

    # Reconcile open positions from previous run
    await _reconcile_positions(state)

    # Build task list
    tasks = [
        asyncio.create_task(run_ingest(bus, config, metrics), name="ingest"),
        asyncio.create_task(run_state(bus, state, config, metrics, markets), name="state"),
        asyncio.create_task(run_orchestrator(bus, state, config, metrics, markets), name="orchestrator"),
        asyncio.create_task(run_execution(bus, state, config, metrics), name="execution"),
        asyncio.create_task(run_http_server(state, config), name="http_api"),
        asyncio.create_task(_daily_risk_reset_loop(state, config), name="daily_risk_reset"),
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


async def _reconcile_positions(state: RedisState) -> None:
    """On startup, log any positions left over from a previous run."""
    positions = await state.get_open_positions()
    if positions:
        logger.warning(
            "main.reconcile_stale_positions",
            count=len(positions),
            intent_ids=[p.get("intent_id", "?") for p in positions],
        )
    else:
        logger.info("main.reconcile_clean")


async def _daily_risk_reset_loop(state: RedisState, config) -> None:
    """Reset daily risk counters at the configured UTC hour."""
    reset_hour = config.monitoring.daily_reset_hour_utc
    logger.info("daily_reset.scheduled", reset_hour_utc=reset_hour)

    while True:
        now = datetime.datetime.now(datetime.timezone.utc)
        # Calculate next reset time
        next_reset = now.replace(hour=reset_hour, minute=0, second=0, microsecond=0)
        if next_reset <= now:
            next_reset += datetime.timedelta(days=1)

        wait_s = (next_reset - now).total_seconds()
        logger.info("daily_reset.waiting", next_reset=next_reset.isoformat(), wait_s=round(wait_s))
        await asyncio.sleep(wait_s)

        # Reset risk state
        risk = await state.get_risk_daily()
        old_pnl = risk.get("realized_pnl", 0)
        await state.set_risk_daily({
            "realized_pnl": 0.0,
            "unrealized_pnl": 0.0,
            "dd_pct": 0.0,
            "open_count": len(await state.get_open_positions()),
            "loss_remaining": config.risk.daily_loss_limit,
        })
        logger.info("daily_reset.complete", previous_pnl=old_pnl)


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
            print("Usage: python -m polyarb --live --confirm-live")
            sys.exit(1)
        paper_mode = False
        print("WARNING: LIVE TRADING MODE — Real money at risk!")

    asyncio.run(run(paper_mode))


if __name__ == "__main__":
    main()
