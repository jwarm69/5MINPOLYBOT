"""Test InProcessBus publish/subscribe."""

import asyncio

import pytest

from polyarb.common.bus import InProcessBus, Topic
from polyarb.common.schemas import CexTick


class TestInProcessBus:
    @pytest.mark.asyncio
    async def test_publish_subscribe(self):
        bus = InProcessBus()
        received = []

        async def consumer():
            async for data in bus.subscribe(Topic.CEX_TICKS):
                received.append(data)
                if len(received) >= 3:
                    break

        task = asyncio.create_task(consumer())
        await asyncio.sleep(0.01)  # Let consumer start

        for i in range(3):
            tick = CexTick(
                exchange="test", symbol="BTC/USDT",
                bid=100000 + i, ask=100010 + i, mid=100005 + i, ts_ms=i,
            )
            await bus.publish(Topic.CEX_TICKS, tick)

        await asyncio.wait_for(task, timeout=2.0)
        assert len(received) == 3
        assert received[0]["bid"] == 100000
        assert received[2]["bid"] == 100002

    @pytest.mark.asyncio
    async def test_multiple_subscribers(self):
        bus = InProcessBus()
        received_a = []
        received_b = []

        async def consumer_a():
            async for data in bus.subscribe(Topic.CEX_TICKS):
                received_a.append(data)
                if len(received_a) >= 2:
                    break

        async def consumer_b():
            async for data in bus.subscribe(Topic.CEX_TICKS):
                received_b.append(data)
                if len(received_b) >= 2:
                    break

        ta = asyncio.create_task(consumer_a())
        tb = asyncio.create_task(consumer_b())
        await asyncio.sleep(0.01)

        for i in range(2):
            tick = CexTick(
                exchange="test", symbol="BTC/USDT",
                bid=100000 + i, ask=100010, mid=100005, ts_ms=i,
            )
            await bus.publish(Topic.CEX_TICKS, tick)

        await asyncio.wait_for(asyncio.gather(ta, tb), timeout=2.0)
        assert len(received_a) == 2
        assert len(received_b) == 2

    @pytest.mark.asyncio
    async def test_topic_isolation(self):
        bus = InProcessBus()
        received = []

        async def consumer():
            async for data in bus.subscribe(Topic.EDGE_TRIGGERS):
                received.append(data)
                break

        task = asyncio.create_task(consumer())
        await asyncio.sleep(0.01)

        # Publish to a different topic
        tick = CexTick(
            exchange="test", symbol="BTC/USDT",
            bid=100000, ask=100010, mid=100005, ts_ms=0,
        )
        await bus.publish(Topic.CEX_TICKS, tick)

        # Consumer should not receive anything
        await asyncio.sleep(0.1)
        assert len(received) == 0
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
