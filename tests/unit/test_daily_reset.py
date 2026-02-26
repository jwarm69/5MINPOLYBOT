"""Test daily risk reset and startup reconciliation."""

import pytest

from polyarb.common.config import AppSettings


class MockRedisState:
    def __init__(self):
        self.positions = []
        self.risk = {"realized_pnl": -500, "loss_remaining": 1500, "open_count": 0}

    async def get_open_positions(self):
        return self.positions

    async def get_risk_daily(self):
        return self.risk

    async def set_risk_daily(self, risk):
        self.risk = risk


class TestStartupReconciliation:
    @pytest.mark.asyncio
    async def test_reconcile_clean(self):
        from polyarb.main import _reconcile_positions
        state = MockRedisState()
        # Should not raise
        await _reconcile_positions(state)

    @pytest.mark.asyncio
    async def test_reconcile_stale_positions(self):
        from polyarb.main import _reconcile_positions
        state = MockRedisState()
        state.positions = [{"intent_id": "abc"}, {"intent_id": "def"}]
        # Should log warning but not raise
        await _reconcile_positions(state)


class TestMonitoringConfig:
    def test_default_values(self):
        config = AppSettings()
        assert config.monitoring.metrics_backend == "console"
        assert config.monitoring.http_port == 9090
        assert config.monitoring.daily_reset_hour_utc == 0
        assert config.monitoring.enable_status_endpoint is True
