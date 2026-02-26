"""Test configuration loading and env var overrides."""

import os

import pytest

from polyarb.common.config import (
    AppSettings,
    EdgeSettings,
    ExecutionSettings,
    IngestSettings,
    RedisSettings,
    RiskSettings,
    load_settings,
)


class TestDefaults:
    def test_app_defaults(self):
        s = AppSettings()
        assert s.paper_mode is True
        assert s.env == "dev"
        assert s.log_level == "INFO"

    def test_redis_defaults(self):
        s = RedisSettings()
        assert s.host == "localhost"
        assert s.port == 6379

    def test_risk_defaults(self):
        s = RiskSettings()
        assert s.max_position_usd == 50_000
        assert s.max_concurrent == 5
        assert s.daily_loss_limit == 2_000
        assert s.bankroll == 100_000

    def test_edge_defaults(self):
        s = EdgeSettings()
        assert s.min_edge_bps == 200
        assert s.exit_edge_bps == 50
        assert s.confidence_min == 0.60

    def test_execution_defaults(self):
        s = ExecutionSettings()
        assert s.maker_ttl_ms == 500
        assert s.max_reprices == 2
        assert s.max_hold_s == 60
        assert s.stop_loss_usd == 150

    def test_ingest_defaults(self):
        s = IngestSettings()
        assert "BTC/USDT" in s.cex_symbols
        assert s.poll_interval_ms == 2000


class TestEnvOverride:
    def test_risk_override(self, monkeypatch):
        monkeypatch.setenv("PARB_RISK__BANKROLL", "200000")
        s = RiskSettings()
        assert s.bankroll == 200_000

    def test_edge_override(self, monkeypatch):
        monkeypatch.setenv("PARB_EDGE__MIN_EDGE_BPS", "300")
        s = EdgeSettings()
        assert s.min_edge_bps == 300

    def test_paper_mode_override(self, monkeypatch):
        monkeypatch.setenv("PARB_PAPER_MODE", "false")
        s = AppSettings()
        assert s.paper_mode is False


class TestLoadSettings:
    def test_returns_app_settings(self):
        s = load_settings()
        assert isinstance(s, AppSettings)

    def test_nested_settings(self):
        s = load_settings()
        assert isinstance(s.redis, RedisSettings)
        assert isinstance(s.risk, RiskSettings)
        assert isinstance(s.edge, EdgeSettings)
