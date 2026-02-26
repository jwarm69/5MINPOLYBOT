"""Test preflight validation — staleness, age, risk checks."""

import pytest
from unittest.mock import AsyncMock

from polyarb.common.config import ExecutionSettings
from polyarb.common.schemas import CexTick, OrderIntent
from polyarb.common.utils import timestamp_ms
from polyarb.services.execution.preflight import preflight_check


class MockRedisState:
    """Minimal mock for RedisState."""

    def __init__(self):
        self._cex = None
        self._pm_best = None
        self._pm_depth = {"depth_usd_1pct": 50000, "depth_usd_2pct": 100000, "spread_bps": 100}
        self._edge = None
        self._edges = {}
        self._risk = {"loss_remaining": 2000, "open_count": 0}

    async def get_cex_best(self, symbol):
        return self._cex

    async def get_pm_best(self, token_id):
        return self._pm_best

    async def get_pm_depth(self, token_id):
        return self._pm_depth

    async def get_edge(self, token_id):
        if self._edges:
            return self._edges.get(token_id)
        return self._edge

    async def get_risk_daily(self):
        return self._risk


def _make_intent(ts_ms=None):
    return OrderIntent(
        ts_ms=ts_ms or timestamp_ms(),
        market_id="t1",
        action="BUY_YES",
        size_usd=100,
        limit_price=0.55,
        ttl_ms=500,
        max_reprices=2,
        exit_edge_bps=50,
        exit_max_hold_s=60,
        exit_stop_loss_usd=150,
    )


class TestPreflight:
    @pytest.mark.asyncio
    async def test_passes_fresh_data(self):
        now = timestamp_ms()
        state = MockRedisState()
        state._cex = CexTick(exchange="b", symbol="BTC/USDT", bid=100000, ask=100010, mid=100005, ts_ms=now)
        state._pm_best = {"best_bid": 0.55, "best_ask": 0.57, "mid": 0.56, "ts_ms": now}
        state._edge = {"edge_bps": 300}
        config = ExecutionSettings()

        ok, reason = await preflight_check(_make_intent(now), state, config)
        assert ok
        assert reason == "ok"

    @pytest.mark.asyncio
    async def test_fails_old_intent(self):
        now = timestamp_ms()
        state = MockRedisState()
        state._cex = CexTick(exchange="b", symbol="BTC/USDT", bid=100000, ask=100010, mid=100005, ts_ms=now)
        state._pm_best = {"best_bid": 0.55, "best_ask": 0.57, "mid": 0.56, "ts_ms": now}
        state._edge = {"edge_bps": 300}
        config = ExecutionSettings()

        ok, reason = await preflight_check(_make_intent(now - 1000), state, config)
        assert not ok
        assert "too old" in reason

    @pytest.mark.asyncio
    async def test_fails_no_cex_data(self):
        state = MockRedisState()
        state._cex = None
        config = ExecutionSettings()

        ok, reason = await preflight_check(_make_intent(), state, config)
        assert not ok
        assert "no CEX data" in reason

    @pytest.mark.asyncio
    async def test_fails_stale_cex(self):
        now = timestamp_ms()
        state = MockRedisState()
        state._cex = CexTick(exchange="b", symbol="BTC/USDT", bid=100000, ask=100010, mid=100005, ts_ms=now - 1000)
        state._pm_best = {"best_bid": 0.55, "best_ask": 0.57, "mid": 0.56, "ts_ms": now}
        state._edge = {"edge_bps": 300}
        config = ExecutionSettings()

        ok, reason = await preflight_check(_make_intent(now), state, config)
        assert not ok
        assert "stale" in reason

    @pytest.mark.asyncio
    async def test_fails_loss_limit_hit(self):
        now = timestamp_ms()
        state = MockRedisState()
        state._cex = CexTick(exchange="b", symbol="BTC/USDT", bid=100000, ask=100010, mid=100005, ts_ms=now)
        state._pm_best = {"best_bid": 0.55, "best_ask": 0.57, "mid": 0.56, "ts_ms": now}
        state._edge = {"edge_bps": 300}
        state._risk = {"loss_remaining": 0}
        config = ExecutionSettings()

        ok, reason = await preflight_check(_make_intent(now), state, config)
        assert not ok
        assert "loss limit" in reason

    @pytest.mark.asyncio
    async def test_fails_edge_sign_flip(self):
        now = timestamp_ms()
        state = MockRedisState()
        state._cex = CexTick(exchange="b", symbol="BTC/USDT", bid=100000, ask=100010, mid=100005, ts_ms=now)
        state._pm_best = {"best_bid": 0.55, "best_ask": 0.57, "mid": 0.56, "ts_ms": now}
        state._edge = {"edge_bps": -300}
        config = ExecutionSettings()
        intent = _make_intent(now)
        intent.features = {"edge_bps": 500, "min_edge_bps": 200, "signal_token_id": "t1"}

        ok, reason = await preflight_check(intent, state, config)
        assert not ok
        assert "flipped sign" in reason

    @pytest.mark.asyncio
    async def test_fails_edge_deterioration(self):
        now = timestamp_ms()
        state = MockRedisState()
        state._cex = CexTick(exchange="b", symbol="BTC/USDT", bid=100000, ask=100010, mid=100005, ts_ms=now)
        state._pm_best = {"best_bid": 0.55, "best_ask": 0.57, "mid": 0.56, "ts_ms": now}
        state._edge = {"edge_bps": 140}
        config = ExecutionSettings()
        intent = _make_intent(now)
        intent.features = {"edge_bps": 400, "min_edge_bps": 100, "signal_token_id": "t1"}

        ok, reason = await preflight_check(intent, state, config)
        assert not ok
        assert "deteriorated" in reason

    @pytest.mark.asyncio
    async def test_uses_signal_token_for_edge(self):
        now = timestamp_ms()
        state = MockRedisState()
        state._cex = CexTick(exchange="b", symbol="BTC/USDT", bid=100000, ask=100010, mid=100005, ts_ms=now)
        state._pm_best = {"best_bid": 0.43, "best_ask": 0.45, "mid": 0.44, "ts_ms": now}
        state._edges = {"yes-token": {"edge_bps": -300}}
        config = ExecutionSettings()
        intent = _make_intent(now).model_copy(
            update={
                "action": "BUY_NO",
                "market_id": "no-token",
                "features": {
                    "edge_bps": -450,
                    "min_edge_bps": 200,
                    "signal_token_id": "yes-token",
                },
            }
        )

        ok, reason = await preflight_check(intent, state, config)
        assert ok
        assert reason == "ok"

    @pytest.mark.asyncio
    async def test_fails_no_depth_data(self):
        now = timestamp_ms()
        state = MockRedisState()
        state._cex = CexTick(exchange="b", symbol="BTC/USDT", bid=100000, ask=100010, mid=100005, ts_ms=now)
        state._pm_best = {"best_bid": 0.55, "best_ask": 0.57, "mid": 0.56, "ts_ms": now}
        state._pm_depth = None
        state._edge = {"edge_bps": 300}
        config = ExecutionSettings()

        ok, reason = await preflight_check(_make_intent(now), state, config)
        assert not ok
        assert "depth" in reason.lower()

    @pytest.mark.asyncio
    async def test_fails_zero_depth(self):
        now = timestamp_ms()
        state = MockRedisState()
        state._cex = CexTick(exchange="b", symbol="BTC/USDT", bid=100000, ask=100010, mid=100005, ts_ms=now)
        state._pm_best = {"best_bid": 0.55, "best_ask": 0.57, "mid": 0.56, "ts_ms": now}
        state._pm_depth = {"depth_usd_1pct": 0, "spread_bps": 500}
        state._edge = {"edge_bps": 300}
        config = ExecutionSettings()

        ok, reason = await preflight_check(_make_intent(now), state, config)
        assert not ok
        assert "zero depth" in reason.lower()
