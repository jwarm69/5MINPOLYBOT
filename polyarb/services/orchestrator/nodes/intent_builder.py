"""Node H — Assemble OrderIntent matching spec section 11."""

from __future__ import annotations

from ....common.schemas import OrderIntent
from ....common.utils import timestamp_ms
from ..pipeline import PipelineContext

async def intent_builder_node(ctx: PipelineContext) -> PipelineContext:
    intent = OrderIntent(
        ts_ms=timestamp_ms(),
        market_id=ctx.exec_token_id or ctx.trigger.token_id,
        action=ctx.side,
        size_usd=ctx.size_usd,
        limit_price=ctx.limit_price,
        ttl_ms=ctx.maker_ttl_ms,
        max_reprices=ctx.max_reprices,
        exit_edge_bps=ctx.exit_edge_bps,
        exit_max_hold_s=ctx.exit_max_hold_s,
        exit_stop_loss_usd=ctx.exit_stop_loss_usd,
        features={
            "edge_bps": ctx.edge_bps,
            "min_edge_bps": ctx.min_edge_bps,
            "model_prob": ctx.model_prob,
            "pm_prob": ctx.pm_prob,
            "confidence": ctx.confidence,
            "cex_mid": ctx.cex_mid,
            "strike_price": ctx.strike_price,
            "depth_1pct": ctx.pm_depth_1pct,
            "spread_bps": ctx.pm_spread_bps,
            "signal_token_id": ctx.trigger.token_id,
            "no_token_id": ctx.no_token_id,
        },
        reasons=ctx.reasons,
    )
    ctx.intent = intent
    return ctx
