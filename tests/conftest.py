"""Shared test fixtures."""

from __future__ import annotations

import pytest

from polyarb.common.bus import InProcessBus
from polyarb.common.config import AppSettings, EdgeSettings, ExecutionSettings, RiskSettings
from polyarb.common.schemas import (
    CexTick,
    EdgeTrigger,
    Level,
    OrderIntent,
    PMOrderbook,
    TargetMarket,
)


@pytest.fixture
def config():
    return AppSettings()


@pytest.fixture
def edge_config():
    return EdgeSettings()


@pytest.fixture
def risk_config():
    return RiskSettings()


@pytest.fixture
def exec_config():
    return ExecutionSettings()


@pytest.fixture
def bus():
    return InProcessBus()


@pytest.fixture
def sample_cex_tick():
    return CexTick(
        exchange="binance",
        symbol="BTC/USDT",
        bid=100_000.0,
        ask=100_010.0,
        mid=100_005.0,
        ts_ms=1700000000000,
    )


@pytest.fixture
def sample_pm_book():
    return PMOrderbook(
        token_id="test-token-123",
        bids=[
            Level(price=0.55, size=1000),
            Level(price=0.54, size=2000),
            Level(price=0.53, size=3000),
        ],
        asks=[
            Level(price=0.57, size=1000),
            Level(price=0.58, size=2000),
            Level(price=0.59, size=3000),
        ],
        ts_ms=1700000000000,
    )


@pytest.fixture
def sample_target_market():
    return TargetMarket(
        token_id="test-token-123",
        condition_id="cond-456",
        strike_price=100_000.0,
        expiry_ts=1700003600,  # 1 hour from sample ts
        description="Will BTC be above $100,000 by end of day?",
        neg_token_id="test-token-neg-123",
    )


@pytest.fixture
def sample_edge_trigger():
    return EdgeTrigger(
        token_id="test-token-123",
        edge_bps=350.0,
        model_prob=0.60,
        pm_prob=0.565,
        confidence=0.0,
        ts_ms=1700000000000,
    )


@pytest.fixture
def sample_order_intent():
    return OrderIntent(
        ts_ms=1700000000000,
        market_id="test-token-123",
        action="BUY_YES",
        size_usd=500.0,
        limit_price=0.56,
        ttl_ms=500,
        max_reprices=2,
        exit_edge_bps=50,
        exit_max_hold_s=60,
        exit_stop_loss_usd=150,
        reasons=["test trade"],
    )
