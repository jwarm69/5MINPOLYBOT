"""Persistence service — subscribes to bus topics, writes to TimescaleDB.

Persists: orders, fills, edge triggers, and periodically snapshots daily stats.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import structlog

from ...common.bus import EventBus, Topic
from ...common.db import Database
from ...common.metrics import MetricsCollector
from ...common.timescale import (
    EdgeFeatureRow,
    FillRow,
    OrderRow,
    SignalRow,
)

logger = structlog.get_logger()


def _ts_to_dt(ts_ms: int) -> datetime:
    return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)


async def run_persistence(
    bus: EventBus,
    db: Database,
    metrics: MetricsCollector,
) -> None:
    """Start persistence consumers."""
    logger.info("persistence.starting")

    tasks = [
        asyncio.create_task(_persist_orders(bus, db, metrics), name="persist_orders"),
        asyncio.create_task(_persist_fills(bus, db, metrics), name="persist_fills"),
        asyncio.create_task(_persist_edges(bus, db, metrics), name="persist_edges"),
        asyncio.create_task(_persist_intents(bus, db, metrics), name="persist_intents"),
    ]

    logger.info("persistence.running")
    try:
        await asyncio.gather(*tasks)
    except asyncio.CancelledError:
        logger.info("persistence.shutting_down")
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _persist_orders(bus: EventBus, db: Database, metrics: MetricsCollector) -> None:
    async for data in bus.subscribe(Topic.TRADE_ORDERS):
        try:
            row = OrderRow(
                ts=_ts_to_dt(data["ts_ms"]),
                order_id=data["order_id"],
                intent_id=data["intent_id"],
                market_id=data["market_id"],
                side=data["side"],
                limit_price=data["limit_price"],
                size=data["size"],
                status=data["status"],
            )
            async with db.session() as s:
                s.add(row)
            metrics.counter("db_orders_written")
        except Exception as e:
            logger.error("persistence.order_error", error=str(e))


async def _persist_fills(bus: EventBus, db: Database, metrics: MetricsCollector) -> None:
    async for data in bus.subscribe(Topic.TRADE_FILLS):
        try:
            row = FillRow(
                ts=_ts_to_dt(data["ts_ms"]),
                fill_id=data["fill_id"],
                order_id=data["order_id"],
                market_id=data["market_id"],
                price=data["price"],
                size=data["size"],
                fee=data["fee"],
                pnl_est=data["pnl_est"],
            )
            async with db.session() as s:
                s.add(row)
            metrics.counter("db_fills_written")
        except Exception as e:
            logger.error("persistence.fill_error", error=str(e))


async def _persist_edges(bus: EventBus, db: Database, metrics: MetricsCollector) -> None:
    async for data in bus.subscribe(Topic.EDGE_TRIGGERS):
        try:
            row = EdgeFeatureRow(
                ts=_ts_to_dt(data["ts_ms"]),
                token_id=data["token_id"],
                edge_bps=data["edge_bps"],
                model_prob=data["model_prob"],
                pm_prob=data["pm_prob"],
                confidence=data["confidence"],
            )
            async with db.session() as s:
                s.add(row)
            metrics.counter("db_edges_written")
        except Exception as e:
            logger.error("persistence.edge_error", error=str(e))


async def _persist_intents(bus: EventBus, db: Database, metrics: MetricsCollector) -> None:
    async for data in bus.subscribe(Topic.TRADE_INTENTS):
        try:
            row = SignalRow(
                ts=_ts_to_dt(data["ts_ms"]),
                token_id=data["market_id"],
                action=data["action"],
                edge_bps=data.get("features", {}).get("edge_bps", 0),
                confidence=data.get("features", {}).get("confidence", 0),
                size_usd=data["size_usd"],
            )
            async with db.session() as s:
                s.add(row)
            metrics.counter("db_signals_written")
        except Exception as e:
            logger.error("persistence.intent_error", error=str(e))
