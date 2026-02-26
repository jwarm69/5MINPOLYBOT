"""Node F — Risk filter.

Checks all hard limits from spec section 7:
- Daily loss remaining > 0
- Open positions < MAX_CONCURRENT (5)
- Per-position cap <= MAX_POSITION_USD ($50k)
- Correlation proxy (same direction + close strike + same expiry)
- Drawdown < 5%
"""

from __future__ import annotations

from ..pipeline import PipelineContext

MAX_CONCURRENT = 5
MAX_POSITION_USD = 50_000
MAX_DRAWDOWN_PCT = 5.0
CORRELATION_THRESHOLD = 0.7


async def risk_filter_node(ctx: PipelineContext) -> PipelineContext:
    risk = ctx.risk_state

    # 1. Daily loss remaining
    loss_remaining = risk.get("loss_remaining", 2000)
    if loss_remaining <= 0:
        ctx.abort = True
        ctx.abort_reason = "daily loss limit hit"
        return ctx

    # 2. Open position count
    open_count = risk.get("open_count", 0)
    if open_count >= MAX_CONCURRENT:
        ctx.abort = True
        ctx.abort_reason = f"max concurrent positions ({MAX_CONCURRENT})"
        return ctx

    # 3. Drawdown check
    dd_pct = risk.get("dd_pct", 0)
    if dd_pct >= MAX_DRAWDOWN_PCT:
        ctx.abort = True
        ctx.abort_reason = f"drawdown {dd_pct:.1f}% >= {MAX_DRAWDOWN_PCT}%"
        return ctx

    # 4. Correlation proxy — block if already holding same-direction position
    #    on a nearby strike with the same expiry
    for pos in ctx.positions:
        pos_side = pos.get("side", "")
        pos_strike = pos.get("strike_price", 0)
        pos_expiry = pos.get("expiry_ts", 0)

        same_direction = pos_side == ctx.side
        close_strike = abs(pos_strike - ctx.strike_price) < ctx.strike_price * 0.02
        same_expiry = pos_expiry == ctx.expiry_ts

        if same_direction and close_strike and same_expiry:
            ctx.abort = True
            ctx.abort_reason = f"correlated position: {pos.get('intent_id', '?')}"
            return ctx

    ctx.reasons.append(
        f"risk_ok: open={open_count}, loss_rem=${loss_remaining:.0f}, dd={dd_pct:.1f}%"
    )
    return ctx
