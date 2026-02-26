"""Event bus abstraction — asyncio.Queue (MVP) with Kafka upgrade path.

Usage:
    bus = InProcessBus()
    # Producer
    await bus.publish(Topic.CEX_TICKS, tick)
    # Consumer
    async for event in bus.subscribe(Topic.CEX_TICKS):
        handle(event)
"""

from __future__ import annotations

import asyncio
import enum
import json
from collections import defaultdict
from typing import AsyncIterator, Protocol, runtime_checkable

from pydantic import BaseModel


class Topic(str, enum.Enum):
    CEX_TICKS = "cex_ticks"
    PM_ORDERBOOK = "pm_orderbook"
    EDGE_TRIGGERS = "edge_triggers"
    TRADE_INTENTS = "trade_intents"
    TRADE_ORDERS = "trade_orders"
    TRADE_FILLS = "trade_fills"
    RISK_EVENTS = "risk_events"
    HEALTH = "health"


@runtime_checkable
class EventBus(Protocol):
    async def publish(self, topic: Topic, event: BaseModel) -> None: ...
    async def subscribe(self, topic: Topic) -> AsyncIterator[dict]: ...


class InProcessBus:
    """Zero-infrastructure event bus using asyncio.Queue per topic."""

    def __init__(self, maxsize: int = 10_000) -> None:
        self._queues: dict[Topic, list[asyncio.Queue]] = defaultdict(list)
        self._maxsize = maxsize

    async def publish(self, topic: Topic, event: BaseModel) -> None:
        data = event.model_dump()
        for q in self._queues[topic]:
            try:
                q.put_nowait(data)
            except asyncio.QueueFull:
                # Drop oldest to avoid backpressure stalling producers
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                q.put_nowait(data)

    async def subscribe(self, topic: Topic) -> AsyncIterator[dict]:
        q: asyncio.Queue = asyncio.Queue(maxsize=self._maxsize)
        self._queues[topic].append(q)
        try:
            while True:
                data = await q.get()
                yield data
        finally:
            self._queues[topic].remove(q)


class KafkaBus:
    """Phase 2 — aiokafka-backed bus. Same interface as InProcessBus."""

    def __init__(self, bootstrap_servers: str, group_id: str) -> None:
        self._bootstrap = bootstrap_servers
        self._group_id = group_id

    async def publish(self, topic: Topic, event: BaseModel) -> None:
        from aiokafka import AIOKafkaProducer

        producer = AIOKafkaProducer(bootstrap_servers=self._bootstrap)
        await producer.start()
        try:
            payload = json.dumps(event.model_dump()).encode()
            await producer.send(topic.value, payload)
        finally:
            await producer.stop()

    async def subscribe(self, topic: Topic) -> AsyncIterator[dict]:
        from aiokafka import AIOKafkaConsumer

        consumer = AIOKafkaConsumer(
            topic.value,
            bootstrap_servers=self._bootstrap,
            group_id=self._group_id,
        )
        await consumer.start()
        try:
            async for msg in consumer:
                yield json.loads(msg.value)
        finally:
            await consumer.stop()
