"""Test risk filter — daily loss, max concurrent, position cap, correlation."""

import pytest

from polyarb.common.schemas import EdgeTrigger
from polyarb.services.orchestrator.nodes.risk_filter import risk_filter_node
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


class TestRiskFilter:
    @pytest.mark.asyncio
    async def test_passes_clean(self):
        ctx = _make_ctx()
        ctx.side = "BUY_YES"
        result = await risk_filter_node(ctx)
        assert not result.abort

    @pytest.mark.asyncio
    async def test_blocks_zero_loss_remaining(self):
        ctx = _make_ctx(risk_state={"loss_remaining": 0, "open_count": 0, "dd_pct": 0})
        ctx.side = "BUY_YES"
        result = await risk_filter_node(ctx)
        assert result.abort
        assert "daily loss limit" in result.abort_reason

    @pytest.mark.asyncio
    async def test_blocks_negative_loss_remaining(self):
        ctx = _make_ctx(risk_state={"loss_remaining": -500, "open_count": 0, "dd_pct": 0})
        ctx.side = "BUY_YES"
        result = await risk_filter_node(ctx)
        assert result.abort

    @pytest.mark.asyncio
    async def test_blocks_at_max_concurrent(self):
        ctx = _make_ctx(risk_state={"loss_remaining": 2000, "open_count": 5, "dd_pct": 0})
        ctx.side = "BUY_YES"
        result = await risk_filter_node(ctx)
        assert result.abort
        assert "max concurrent" in result.abort_reason

    @pytest.mark.asyncio
    async def test_allows_below_max_concurrent(self):
        ctx = _make_ctx(risk_state={"loss_remaining": 2000, "open_count": 4, "dd_pct": 0})
        ctx.side = "BUY_YES"
        result = await risk_filter_node(ctx)
        assert not result.abort

    @pytest.mark.asyncio
    async def test_blocks_high_drawdown(self):
        ctx = _make_ctx(risk_state={"loss_remaining": 2000, "open_count": 0, "dd_pct": 5.5})
        ctx.side = "BUY_YES"
        result = await risk_filter_node(ctx)
        assert result.abort
        assert "drawdown" in result.abort_reason

    @pytest.mark.asyncio
    async def test_blocks_correlated_same_strike_same_direction(self):
        ctx = _make_ctx(
            positions=[{
                "side": "BUY_YES",
                "strike_price": 100_000,
                "expiry_ts": 1700003600,
                "intent_id": "existing",
            }],
        )
        ctx.side = "BUY_YES"
        ctx.strike_price = 100_000
        ctx.expiry_ts = 1700003600
        result = await risk_filter_node(ctx)
        assert result.abort
        assert "correlated" in result.abort_reason

    @pytest.mark.asyncio
    async def test_allows_different_direction(self):
        ctx = _make_ctx(
            positions=[{
                "side": "BUY_NO",
                "strike_price": 100_000,
                "expiry_ts": 1700003600,
                "intent_id": "existing",
            }],
        )
        ctx.side = "BUY_YES"
        ctx.strike_price = 100_000
        ctx.expiry_ts = 1700003600
        result = await risk_filter_node(ctx)
        assert not result.abort

    @pytest.mark.asyncio
    async def test_allows_different_strike(self):
        ctx = _make_ctx(
            positions=[{
                "side": "BUY_YES",
                "strike_price": 90_000,
                "expiry_ts": 1700003600,
                "intent_id": "existing",
            }],
        )
        ctx.side = "BUY_YES"
        ctx.strike_price = 100_000
        ctx.expiry_ts = 1700003600
        result = await risk_filter_node(ctx)
        assert not result.abort
