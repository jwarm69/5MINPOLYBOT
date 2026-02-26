"""Test Pydantic model validation."""

import pytest
from pydantic import ValidationError

from polyarb.common.schemas import (
    CexTick,
    EdgeTrigger,
    FillEvent,
    HealthHeartbeat,
    Level,
    OrderEvent,
    OrderIntent,
    PMOrderbook,
    RiskEvent,
    TargetMarket,
)


class TestLevel:
    def test_frozen(self):
        lvl = Level(price=0.55, size=100)
        with pytest.raises(ValidationError):
            lvl.price = 0.60

    def test_basic(self):
        lvl = Level(price=0.55, size=100)
        assert lvl.price == 0.55
        assert lvl.size == 100


class TestPMOrderbook:
    def test_best_bid_ask(self, sample_pm_book):
        assert sample_pm_book.best_bid == 0.55
        assert sample_pm_book.best_ask == 0.57

    def test_mid(self, sample_pm_book):
        assert sample_pm_book.mid == pytest.approx(0.56, abs=0.001)

    def test_spread(self, sample_pm_book):
        assert sample_pm_book.spread == pytest.approx(0.02, abs=0.001)

    def test_spread_bps(self, sample_pm_book):
        expected = 0.02 / 0.56 * 10000
        assert sample_pm_book.spread_bps == pytest.approx(expected, rel=0.01)

    def test_empty_book(self):
        book = PMOrderbook(token_id="x", bids=[], asks=[], ts_ms=0)
        assert book.best_bid == 0.0
        assert book.best_ask == 1.0
        assert book.mid == 0.5

    def test_depth_usd(self, sample_pm_book):
        bid_depth = sample_pm_book.depth_usd("bid", 0.05)
        assert bid_depth > 0
        ask_depth = sample_pm_book.depth_usd("ask", 0.05)
        assert ask_depth > 0


class TestCexTick:
    def test_basic(self, sample_cex_tick):
        assert sample_cex_tick.exchange == "binance"
        assert sample_cex_tick.mid == 100_005.0


class TestEdgeTrigger:
    def test_basic(self, sample_edge_trigger):
        assert sample_edge_trigger.edge_bps == 350.0
        assert sample_edge_trigger.model_prob == 0.60


class TestOrderIntent:
    def test_auto_intent_id(self):
        intent = OrderIntent(
            ts_ms=0,
            market_id="x",
            action="BUY_YES",
            size_usd=100,
            limit_price=0.5,
            ttl_ms=500,
            max_reprices=2,
            exit_edge_bps=50,
            exit_max_hold_s=60,
            exit_stop_loss_usd=150,
        )
        assert len(intent.intent_id) == 16

    def test_invalid_action(self):
        with pytest.raises(ValidationError):
            OrderIntent(
                ts_ms=0,
                market_id="x",
                action="INVALID",
                size_usd=100,
                limit_price=0.5,
                ttl_ms=500,
                max_reprices=2,
                exit_edge_bps=50,
                exit_max_hold_s=60,
                exit_stop_loss_usd=150,
            )


class TestOrderEvent:
    def test_valid_statuses(self):
        for status in ["PLACED", "CANCELLED", "FILLED", "PARTIAL", "REJECTED"]:
            event = OrderEvent(
                order_id="o1",
                ts_ms=0,
                market_id="x",
                side="BUY_YES",
                limit_price=0.5,
                size=100,
                status=status,
                intent_id="i1",
            )
            assert event.status == status


class TestTargetMarket:
    def test_basic(self, sample_target_market):
        assert sample_target_market.strike_price == 100_000.0
        assert sample_target_market.neg_token_id == "test-token-neg-123"


class TestHealthHeartbeat:
    def test_valid(self):
        hb = HealthHeartbeat(service="test", status="OK", latency_ms=1.5, ts_ms=0)
        assert hb.status == "OK"


class TestRiskEvent:
    def test_valid(self):
        re = RiskEvent(ts_ms=0, event_type="CIRCUIT_BREAKER", details={"reason": "test"})
        assert re.event_type == "CIRCUIT_BREAKER"
