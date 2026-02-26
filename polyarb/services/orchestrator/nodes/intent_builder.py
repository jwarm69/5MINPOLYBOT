"""Node H — Assemble OrderIntent matching spec section 11."""

from __future__ import annotations

from ....common.schemas import OrderIntent
from ....common.utils import timestamp_ms
from ..pipeline import PipelineContext

DEFAULT_TTL_MS = 500
DEFAULT_MAX_REPRICES = 2
DEFAULT_EXIT_EDGE_BPS = 50
DEFAULT_MAX_HOLD_S = 60
DEFAULT_STOP_LOSS_USD = 150


async def intent_builder_node(ctx: PipelineContext) -> PipelineContext:
    intent = OrderIntent(
        ts_ms=timestamp_ms(),
        market_id=ctx.trigger.token_id,
        action=ctx.side,
        size_usd=ctx.size_usd,
        limit_price=ctx.limit_price,
        ttl_ms=DEFAULT_TTL_MS,
        max_reprices=DEFAULT_MAX_REPRICES,
        exit_edge_bps=DEFAULT_EXIT_EDGE_BPS,
        exit_max_hold_s=DEFAULT_MAX_HOLD_S,
        exit_stop_loss_usd=DEFAULT_STOP_LOSS_USD,
        features={
            "edge_bps": ctx.edge_bps,
            "model_prob": ctx.model_prob,
            "pm_prob": ctx.pm_prob,
            "confidence": ctx.confidence,
            "cex_mid": ctx.cex_mid,
            "strike_price": ctx.strike_price,
            "depth_1pct": ctx.pm_depth_1pct,
            "spread_bps": ctx.pm_spread_bps,
        },
        reasons=ctx.reasons,
    )
    ctx.intent = intent
    return ctx
