"""End-to-end test: mocked feeds → trigger → intent → paper execution."""

import asyncio

import pytest

from polyarb.common.bus import InProcessBus, Topic
from polyarb.common.schemas import (
    CexTick,
    EdgeTrigger,
    Level,
    OrderIntent,
    PMOrderbook,
    TargetMarket,
)
from polyarb.services.orchestrator.nodes import DEFAULT_PIPELINE
from polyarb.services.orchestrator.pipeline import PipelineContext, run_pipeline


class TestEndToEnd:
    @pytest.mark.asyncio
    async def test_full_pipeline_produces_intent(self):
        """Mock state → run pipeline → verify intent is produced."""
        trigger = EdgeTrigger(
            token_id="t1",
            edge_bps=800,
            model_prob=0.68,
            pm_prob=0.60,
            confidence=0,
            ts_ms=0,
        )

        ctx = PipelineContext(
            trigger=trigger,
            cex_mid=102_000,
            pm_best_bid=0.59,
            pm_best_ask=0.61,
            pm_mid=0.60,
            pm_depth_1pct=80_000,
            pm_spread_bps=100,
            positions=[],
            risk_state={"loss_remaining": 2000, "open_count": 0, "dd_pct": 0},
            strike_price=100_000,
            expiry_ts=2000000000,  # Far future
        )

        result = await run_pipeline(ctx, DEFAULT_PIPELINE)

        assert not result.abort, f"Pipeline aborted: {result.abort_reason}"
        assert result.intent is not None
        assert result.intent.action == "BUY_YES"
        assert result.intent.size_usd > 0
        assert result.intent.limit_price > 0
        assert len(result.intent.reasons) > 0

    @pytest.mark.asyncio
    async def test_pipeline_aborts_on_low_liquidity(self):
        trigger = EdgeTrigger(
            token_id="t1",
            edge_bps=400,
            model_prob=0.64,
            pm_prob=0.60,
            confidence=0,
            ts_ms=0,
        )

        ctx = PipelineContext(
            trigger=trigger,
            cex_mid=102_000,
            pm_best_bid=0.59,
            pm_best_ask=0.61,
            pm_mid=0.60,
            pm_depth_1pct=1_000,  # Below $10k threshold
            pm_spread_bps=333,
            positions=[],
            risk_state={"loss_remaining": 2000, "open_count": 0, "dd_pct": 0},
            strike_price=100_000,
            expiry_ts=2000000000,
        )

        result = await run_pipeline(ctx, DEFAULT_PIPELINE)
        assert result.abort
        assert "insufficient liquidity" in result.abort_reason

    @pytest.mark.asyncio
    async def test_bus_delivers_intent(self):
        """Verify intent published to bus can be consumed."""
        bus = InProcessBus()
        received = []

        async def consumer():
            async for data in bus.subscribe(Topic.TRADE_INTENTS):
                received.append(data)
                break

        task = asyncio.create_task(consumer())
        await asyncio.sleep(0.01)

        intent = OrderIntent(
            ts_ms=0,
            market_id="t1",
            action="BUY_YES",
            size_usd=500,
            limit_price=0.56,
            ttl_ms=500,
            max_reprices=2,
            exit_edge_bps=50,
            exit_max_hold_s=60,
            exit_stop_loss_usd=150,
        )
        await bus.publish(Topic.TRADE_INTENTS, intent)
        await asyncio.wait_for(task, timeout=2.0)

        assert len(received) == 1
        assert received[0]["action"] == "BUY_YES"
        assert received[0]["size_usd"] == 500
