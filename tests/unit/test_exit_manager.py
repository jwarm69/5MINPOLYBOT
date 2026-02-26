"""Test exit manager — edge close, time stop, loss stop triggers."""

import pytest

from polyarb.common.config import ExecutionSettings
from polyarb.common.utils import timestamp_ms
from polyarb.services.execution.exit_manager import _check_exit


class MockRedisState:
    def __init__(self):
        self._edge = None
        self._pm_best = None

    async def get_edge(self, token_id):
        return self._edge

    async def get_pm_best(self, token_id):
        return self._pm_best


class TestCheckExit:
    @pytest.mark.asyncio
    async def test_no_exit_fresh_position(self):
        state = MockRedisState()
        state._edge = {"edge_bps": 300}
        state._pm_best = {"mid": 0.56}
        config = ExecutionSettings()

        pos = {
            "market_id": "t1",
            "opened_ts_ms": timestamp_ms(),
            "entry_price": 0.55,
            "size_usd": 100,
            "side": "BUY_YES",
        }
        result = await _check_exit(pos, state, config)
        assert result is None

    @pytest.mark.asyncio
    async def test_time_stop(self):
        state = MockRedisState()
        state._edge = {"edge_bps": 300}
        state._pm_best = {"mid": 0.56}
        config = ExecutionSettings()

        pos = {
            "market_id": "t1",
            "opened_ts_ms": timestamp_ms() - 120_000,  # 2 min ago
            "entry_price": 0.55,
            "size_usd": 100,
            "side": "BUY_YES",
        }
        result = await _check_exit(pos, state, config)
        assert result is not None
        assert "time_stop" in result

    @pytest.mark.asyncio
    async def test_edge_close(self):
        state = MockRedisState()
        state._edge = {"edge_bps": 20}  # Below exit threshold
        state._pm_best = {"mid": 0.56}
        config = ExecutionSettings()

        pos = {
            "market_id": "t1",
            "opened_ts_ms": timestamp_ms(),
            "entry_price": 0.55,
            "size_usd": 100,
            "side": "BUY_YES",
        }
        result = await _check_exit(pos, state, config)
        assert result is not None
        assert "edge_close" in result

    @pytest.mark.asyncio
    async def test_loss_stop(self):
        state = MockRedisState()
        state._edge = {"edge_bps": 300}
        # Price dropped significantly for a long YES position
        state._pm_best = {"mid": 0.30}
        config = ExecutionSettings()

        pos = {
            "market_id": "t1",
            "opened_ts_ms": timestamp_ms(),
            "entry_price": 0.55,
            "size_usd": 500,
            "side": "BUY_YES",
        }
        result = await _check_exit(pos, state, config)
        assert result is not None
        assert "loss_stop" in result
