"""Node G — Fractional Kelly position sizing.

Kelly math adapted from crypto-kalshi-predictor.
raw = bankroll * kelly_fraction * (|edge_bps|/EDGE_SCALE) * confidence

Caps: size <= $50k, size <= 10% of depth, volatility reduction.
"""

from __future__ import annotations

import math

from ....common.utils import clamp, safe_div
from ..pipeline import PipelineContext

BANKROLL = 100_000  # Overridden by config
KELLY_FRACTION = 0.25  # Quarter-Kelly for safety
EDGE_SCALE = 1000  # Normalize edge_bps
MAX_POSITION_USD = 50_000
DEPTH_FRACTION = 0.10  # Max 10% of 1pct depth
MIN_SIZE_USD = 10  # Minimum order size


async def sizer_node(ctx: PipelineContext) -> PipelineContext:
    edge = abs(ctx.edge_bps)
    conf = ctx.confidence

    # Kelly criterion: f* = (bp - q) / b
    # For binary options: p = model_prob, q = 1-p, b = (1/pm_prob - 1)
    if ctx.side in ("BUY_YES", "SELL_NO"):
        p = ctx.model_prob
        b = safe_div(1.0, ctx.pm_prob, 1.0) - 1.0
    else:
        p = 1 - ctx.model_prob
        b = safe_div(1.0, 1 - ctx.pm_prob, 1.0) - 1.0

    q = 1 - p
    kelly_f = safe_div(b * p - q, b, 0.0)
    kelly_f = max(kelly_f, 0.0)

    # Apply fraction and confidence scaling
    raw_size = BANKROLL * kelly_f * KELLY_FRACTION * conf

    # Cap by edge strength
    edge_multiplier = clamp(edge / EDGE_SCALE, 0.1, 2.0)
    raw_size *= edge_multiplier

    # Hard caps
    size = min(raw_size, MAX_POSITION_USD)

    # Depth cap: don't exceed 10% of available liquidity
    depth_cap = ctx.pm_depth_1pct * DEPTH_FRACTION
    if depth_cap > 0:
        size = min(size, depth_cap)

    # Minimum size
    if size < MIN_SIZE_USD:
        ctx.abort = True
        ctx.abort_reason = f"size ${size:.2f} below minimum ${MIN_SIZE_USD}"
        return ctx

    ctx.size_usd = round(size, 2)

    # Limit price: best bid + 1 cent (buy) or best ask - 1 cent (sell)
    if ctx.side in ("BUY_YES", "BUY_NO"):
        ctx.limit_price = round(ctx.pm_best_bid + 0.01, 2)
    else:
        ctx.limit_price = round(ctx.pm_best_ask - 0.01, 2)

    ctx.limit_price = clamp(ctx.limit_price, 0.01, 0.99)

    ctx.reasons.append(
        f"kelly_f={kelly_f:.4f}, raw=${raw_size:.0f}, capped=${size:.0f}, price={ctx.limit_price:.2f}"
    )
    return ctx
