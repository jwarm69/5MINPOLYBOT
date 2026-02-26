"""Test Kelly sizing, caps, edge cases."""

import pytest

from polyarb.common.schemas import EdgeTrigger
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
        positions=[],
        risk_state={"loss_remaining": 2000, "open_count": 0, "dd_pct": 0},
        strike_price=100_000,
        expiry_ts=1700003600,
    )
    defaults.update(overrides)
    return PipelineContext(**defaults)


class TestKellySizing:
    @pytest.mark.asyncio
    async def test_positive_edge_positive_size(self):
        ctx = _make_ctx()
        ctx.side = "BUY_YES"
        ctx.edge_bps = 500
        ctx.model_prob = 0.65
        ctx.pm_prob = 0.60
        ctx.confidence = 0.80
        ctx = await sizer_node(ctx)
        assert not ctx.abort
        assert ctx.size_usd > 0

    @pytest.mark.asyncio
    async def test_no_edge_no_size(self):
        """When model_prob == pm_prob, Kelly fraction should be ~0."""
        ctx = _make_ctx()
        ctx.side = "BUY_YES"
        ctx.edge_bps = 200
        ctx.model_prob = 0.50
        ctx.pm_prob = 0.50
        ctx.confidence = 0.70
        ctx = await sizer_node(ctx)
        # Kelly of 0 → size should be near minimum or abort
        # Depends on the exact math; at least it shouldn't be huge
        if not ctx.abort:
            assert ctx.size_usd < 100

    @pytest.mark.asyncio
    async def test_max_position_cap(self):
        """Size should never exceed MAX_POSITION_USD."""
        ctx = _make_ctx(pm_depth_1pct=1_000_000)
        ctx.side = "BUY_YES"
        ctx.edge_bps = 2000
        ctx.model_prob = 0.90
        ctx.pm_prob = 0.70
        ctx.confidence = 0.99
        ctx = await sizer_node(ctx)
        assert ctx.size_usd <= 50_000

    @pytest.mark.asyncio
    async def test_depth_cap(self):
        """Size should not exceed 10% of depth."""
        ctx = _make_ctx(pm_depth_1pct=200)
        ctx.side = "BUY_YES"
        ctx.edge_bps = 500
        ctx.model_prob = 0.65
        ctx.pm_prob = 0.60
        ctx.confidence = 0.80
        ctx = await sizer_node(ctx)
        if not ctx.abort:
            assert ctx.size_usd <= 200 * 0.10 + 1

    @pytest.mark.asyncio
    async def test_buy_limit_price_above_bid(self):
        ctx = _make_ctx()
        ctx.side = "BUY_YES"
        ctx.edge_bps = 500
        ctx.model_prob = 0.65
        ctx.pm_prob = 0.60
        ctx.confidence = 0.80
        ctx = await sizer_node(ctx)
        assert ctx.limit_price == 0.56  # best_bid (0.55) + 0.01

    @pytest.mark.asyncio
    async def test_sell_limit_price_below_ask(self):
        ctx = _make_ctx()
        ctx.side = "SELL_YES"
        ctx.edge_bps = 500
        ctx.model_prob = 0.35
        ctx.pm_prob = 0.40
        ctx.confidence = 0.80
        ctx = await sizer_node(ctx)
        if not ctx.abort:
            assert ctx.limit_price == 0.56  # best_ask (0.57) - 0.01
