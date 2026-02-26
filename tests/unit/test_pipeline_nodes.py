"""Test each pipeline node in isolation with mock state."""

import pytest

from polyarb.common.schemas import EdgeTrigger
from polyarb.services.orchestrator.nodes.confidence import confidence_node
from polyarb.services.orchestrator.nodes.intent_builder import intent_builder_node
from polyarb.services.orchestrator.nodes.liquidity_scan import liquidity_scan_node
from polyarb.services.orchestrator.nodes.mispricing import mispricing_node
from polyarb.services.orchestrator.nodes.risk_filter import risk_filter_node
from polyarb.services.orchestrator.nodes.sizer import sizer_node
from polyarb.services.orchestrator.pipeline import PipelineContext


def _make_ctx(**overrides) -> PipelineContext:
    defaults = dict(
        trigger=EdgeTrigger(
            token_id="t1", edge_bps=350, model_prob=0.60,
            pm_prob=0.565, confidence=0, ts_ms=0,
        ),
        cex_mid=100_000,
        pm_best_bid=0.55,
        pm_best_ask=0.57,
        pm_mid=0.56,
        pm_depth_1pct=50_000,
        pm_spread_bps=357,
        no_token_id="t1-no",
        no_pm_best_bid=0.43,
        no_pm_best_ask=0.45,
        no_pm_depth_1pct=40_000,
        no_pm_spread_bps=465,
        positions=[],
        risk_state={"loss_remaining": 2000, "open_count": 0, "dd_pct": 0},
        strike_price=100_000,
        expiry_ts=1700003600,
    )
    defaults.update(overrides)
    return PipelineContext(**defaults)


class TestMispricingNode:
    @pytest.mark.asyncio
    async def test_buy_yes_when_underpriced(self):
        ctx = _make_ctx()
        ctx = await mispricing_node(ctx)
        assert ctx.side == "BUY_YES"
        assert ctx.exec_token_id == "t1"
        assert not ctx.abort

    @pytest.mark.asyncio
    async def test_buy_no_when_overpriced(self):
        trigger = EdgeTrigger(
            token_id="t1", edge_bps=-350, model_prob=0.40,
            pm_prob=0.435, confidence=0, ts_ms=0,
        )
        ctx = _make_ctx(trigger=trigger)
        ctx = await mispricing_node(ctx)
        assert ctx.side == "BUY_NO"
        assert ctx.exec_token_id == "t1-no"
        assert ctx.pm_best_bid == 0.43

    @pytest.mark.asyncio
    async def test_buy_no_aborts_without_no_token(self):
        trigger = EdgeTrigger(
            token_id="t1", edge_bps=-350, model_prob=0.40,
            pm_prob=0.435, confidence=0, ts_ms=0,
        )
        ctx = _make_ctx(trigger=trigger, no_token_id="", no_pm_best_bid=0, no_pm_best_ask=0)
        ctx = await mispricing_node(ctx)
        assert ctx.abort
        assert "cannot BUY_NO" in ctx.abort_reason

    @pytest.mark.asyncio
    async def test_abort_small_edge(self):
        trigger = EdgeTrigger(
            token_id="t1", edge_bps=50, model_prob=0.50,
            pm_prob=0.495, confidence=0, ts_ms=0,
        )
        ctx = _make_ctx(trigger=trigger)
        ctx = await mispricing_node(ctx)
        assert ctx.abort


class TestLiquidityScanNode:
    @pytest.mark.asyncio
    async def test_sufficient_liquidity(self):
        ctx = _make_ctx(pm_depth_1pct=50_000)
        ctx = await liquidity_scan_node(ctx)
        assert not ctx.abort

    @pytest.mark.asyncio
    async def test_insufficient_liquidity(self):
        ctx = _make_ctx(pm_depth_1pct=5_000)
        ctx = await liquidity_scan_node(ctx)
        assert ctx.abort
        assert "insufficient liquidity" in ctx.abort_reason


class TestConfidenceNode:
    @pytest.mark.asyncio
    async def test_high_edge_high_confidence(self):
        ctx = _make_ctx(pm_depth_1pct=100_000, pm_spread_bps=100)
        ctx.edge_bps = 800
        ctx = await confidence_node(ctx)
        assert ctx.confidence > 0.60
        assert not ctx.abort

    @pytest.mark.asyncio
    async def test_low_edge_low_confidence(self):
        ctx = _make_ctx(pm_depth_1pct=10_000, pm_spread_bps=400)
        ctx.edge_bps = 200
        ctx = await confidence_node(ctx)
        assert ctx.confidence < 0.70


class TestRiskFilterNode:
    @pytest.mark.asyncio
    async def test_passes_normal(self):
        ctx = _make_ctx()
        ctx = await risk_filter_node(ctx)
        assert not ctx.abort

    @pytest.mark.asyncio
    async def test_blocks_on_loss_limit(self):
        ctx = _make_ctx(risk_state={"loss_remaining": 0, "open_count": 0, "dd_pct": 0})
        ctx = await risk_filter_node(ctx)
        assert ctx.abort
        assert "daily loss limit" in ctx.abort_reason

    @pytest.mark.asyncio
    async def test_blocks_on_max_concurrent(self):
        ctx = _make_ctx(risk_state={"loss_remaining": 2000, "open_count": 5, "dd_pct": 0})
        ctx = await risk_filter_node(ctx)
        assert ctx.abort
        assert "max concurrent" in ctx.abort_reason

    @pytest.mark.asyncio
    async def test_blocks_on_drawdown(self):
        ctx = _make_ctx(risk_state={"loss_remaining": 2000, "open_count": 0, "dd_pct": 6.0})
        ctx = await risk_filter_node(ctx)
        assert ctx.abort
        assert "drawdown" in ctx.abort_reason

    @pytest.mark.asyncio
    async def test_blocks_correlated_position(self):
        ctx = _make_ctx(
            positions=[{
                "side": "BUY_YES",
                "strike_price": 100_000,
                "expiry_ts": 1700003600,
                "intent_id": "old",
            }],
        )
        ctx.side = "BUY_YES"
        ctx = await risk_filter_node(ctx)
        assert ctx.abort
        assert "correlated" in ctx.abort_reason


class TestSizerNode:
    @pytest.mark.asyncio
    async def test_sizes_correctly(self):
        ctx = _make_ctx()
        ctx.side = "BUY_YES"
        ctx.edge_bps = 350
        ctx.model_prob = 0.60
        ctx.pm_prob = 0.565
        ctx.confidence = 0.70
        ctx = await sizer_node(ctx)
        assert ctx.size_usd > 0
        assert ctx.limit_price > 0

    @pytest.mark.asyncio
    async def test_respects_depth_cap(self):
        ctx = _make_ctx(pm_depth_1pct=100)
        ctx.side = "BUY_YES"
        ctx.edge_bps = 350
        ctx.model_prob = 0.60
        ctx.pm_prob = 0.565
        ctx.confidence = 0.70
        ctx = await sizer_node(ctx)
        # Size should be capped at 10% of depth = $10
        assert ctx.size_usd <= 100 * 0.10 + 1  # Allow small float imprecision


class TestIntentBuilderNode:
    @pytest.mark.asyncio
    async def test_builds_intent(self):
        ctx = _make_ctx()
        ctx.side = "BUY_YES"
        ctx.size_usd = 500
        ctx.limit_price = 0.56
        ctx.edge_bps = 350
        ctx.model_prob = 0.60
        ctx.pm_prob = 0.565
        ctx.confidence = 0.70
        ctx.reasons = ["test reason"]
        ctx = await intent_builder_node(ctx)
        assert ctx.intent is not None
        assert ctx.intent.action == "BUY_YES"
        assert ctx.intent.size_usd == 500
        assert ctx.intent.market_id == "t1"
        assert "test reason" in ctx.intent.reasons
