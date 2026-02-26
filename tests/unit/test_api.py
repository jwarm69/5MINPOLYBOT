"""Test HTTP API endpoints."""

import json

import pytest
from unittest.mock import AsyncMock

from polyarb.common.config import AppSettings
from polyarb.api import _handle_health, _handle_status


class FakeRequest:
    """Minimal mock for aiohttp.web.Request."""

    def __init__(self, app_dict):
        self.app = app_dict


class MockRedisState:
    async def get_open_positions(self):
        return [
            {"intent_id": "abc123", "market_id": "t1", "side": "BUY_YES", "size_usd": 500},
        ]

    async def get_risk_daily(self):
        return {"realized_pnl": -50.0, "loss_remaining": 1950.0, "open_count": 1}

    async def get_health(self, source):
        if source == "cex_binance":
            return {"status": "OK", "ts_ms": 1700000000000}
        return None


class TestHealthEndpoint:
    @pytest.mark.asyncio
    async def test_returns_ok(self):
        req = FakeRequest({})
        resp = await _handle_health(req)
        body = json.loads(resp.body)
        assert body["status"] == "ok"


class TestStatusEndpoint:
    @pytest.mark.asyncio
    async def test_returns_position_and_risk(self):
        config = AppSettings()
        state = MockRedisState()
        req = FakeRequest({"state": state, "config": config})

        resp = await _handle_status(req)
        body = json.loads(resp.body)

        assert body["open_positions"] == 1
        assert body["risk"]["realized_pnl"] == -50.0
        assert body["paper_mode"] is True
        assert "services" in body
        assert body["services"]["cex_binance"]["status"] == "OK"
        assert body["services"]["orchestrator"]["status"] == "UNKNOWN"
