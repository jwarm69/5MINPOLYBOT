"""Pydantic models for all inter-service events.

Every message on the event bus is one of these models.
All timestamps are milliseconds since epoch (int).
"""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field


# ── Market data ──────────────────────────────────────────────────────────


class Level(BaseModel):
    """Single price/size level in an order book."""

    model_config = {"frozen": True}

    price: float
    size: float


class PMOrderbook(BaseModel):
    """Polymarket CLOB order book snapshot."""

    token_id: str
    bids: list[Level]
    asks: list[Level]
    ts_ms: int

    @property
    def best_bid(self) -> float:
        return self.bids[0].price if self.bids else 0.0

    @property
    def best_ask(self) -> float:
        return self.asks[0].price if self.asks else 1.0

    @property
    def mid(self) -> float:
        return (self.best_bid + self.best_ask) / 2

    @property
    def spread(self) -> float:
        return self.best_ask - self.best_bid

    @property
    def spread_bps(self) -> float:
        mid = self.mid
        return (self.spread / mid * 10_000) if mid > 0 else 0.0

    def depth_usd(self, side: Literal["bid", "ask"], pct: float = 0.01) -> float:
        """Total USD depth within *pct* of the best price."""
        levels = self.bids if side == "bid" else self.asks
        if not levels:
            return 0.0
        ref = levels[0].price
        threshold = ref * (1 - pct) if side == "bid" else ref * (1 + pct)
        total = 0.0
        for lvl in levels:
            if side == "bid" and lvl.price < threshold:
                break
            if side == "ask" and lvl.price > threshold:
                break
            total += lvl.price * lvl.size
        return total


class CexTick(BaseModel):
    """CEX best-bid/ask snapshot."""

    exchange: str
    symbol: str
    bid: float
    ask: float
    mid: float
    ts_ms: int


class TargetMarket(BaseModel):
    """A BTC price-target binary market on Polymarket."""

    token_id: str
    condition_id: str
    strike_price: float
    expiry_ts: int  # seconds epoch
    description: str
    neg_token_id: str = ""  # NO side token


# ── Edge / signal ────────────────────────────────────────────────────────


class EdgeTrigger(BaseModel):
    """Fired when |edge| >= min_edge_bps."""

    token_id: str
    edge_bps: float
    model_prob: float
    pm_prob: float
    confidence: float
    ts_ms: int


# ── Execution ────────────────────────────────────────────────────────────

Action = Literal["BUY_YES", "BUY_NO", "SELL_YES", "SELL_NO"]


class OrderIntent(BaseModel):
    """Full trade intent assembled by the orchestrator pipeline."""

    intent_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:16])
    ts_ms: int
    market_id: str  # token_id
    action: Action
    size_usd: float
    limit_price: float
    ttl_ms: int
    max_reprices: int
    exit_edge_bps: float
    exit_max_hold_s: int
    exit_stop_loss_usd: float
    features: dict = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)


class OrderEvent(BaseModel):
    """Published after order placement / cancel / update."""

    order_id: str
    ts_ms: int
    market_id: str
    side: str
    limit_price: float
    size: float
    status: Literal["PLACED", "CANCELLED", "FILLED", "PARTIAL", "REJECTED"]
    intent_id: str


class FillEvent(BaseModel):
    """Published on each fill."""

    fill_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    ts_ms: int
    order_id: str
    market_id: str
    price: float
    size: float
    fee: float
    pnl_est: float


# ── Risk / ops ───────────────────────────────────────────────────────────


class RiskEvent(BaseModel):
    ts_ms: int
    event_type: Literal[
        "CIRCUIT_BREAKER",
        "DAILY_LOSS_LIMIT",
        "MAX_DRAWDOWN",
        "POSITION_LIMIT",
        "MANUAL_HALT",
    ]
    details: dict = Field(default_factory=dict)


class HealthHeartbeat(BaseModel):
    service: str
    status: Literal["OK", "DEGRADED", "DOWN"]
    latency_ms: float
    ts_ms: int
