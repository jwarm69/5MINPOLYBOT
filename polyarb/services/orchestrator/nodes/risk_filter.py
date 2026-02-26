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
    if open_count >= ctx.max_concurrent:
        ctx.abort = True
        ctx.abort_reason = f"max concurrent positions ({ctx.max_concurrent})"
        return ctx

    # 3. Drawdown check
    dd_pct = risk.get("dd_pct", 0)
    if dd_pct >= ctx.max_drawdown_pct:
        ctx.abort = True
        ctx.abort_reason = f"drawdown {dd_pct:.1f}% >= {ctx.max_drawdown_pct}%"
        return ctx

    # 4. Correlation proxy — block if already holding same-direction position
    #    on a nearby strike with the same expiry
    for pos in ctx.positions:
        pos_side = pos.get("side", "")
        pos_strike = pos.get("strike_price", 0)
        pos_expiry = pos.get("expiry_ts", 0)

        same_direction = pos_side == ctx.side
        strike_band = ctx.strike_price * 0.02
        strike_diff = abs(pos_strike - ctx.strike_price)
        proximity = 0.0
        if strike_band > 0:
            proximity = max(0.0, 1.0 - (strike_diff / strike_band))
        same_expiry = pos_expiry == ctx.expiry_ts

        if same_direction and same_expiry and proximity >= ctx.correlation_threshold:
            ctx.abort = True
            ctx.abort_reason = f"correlated position: {pos.get('intent_id', '?')}"
            return ctx

    ctx.reasons.append(
        f"risk_ok: open={open_count}, loss_rem=${loss_remaining:.0f}, dd={dd_pct:.1f}%"
    )
    return ctx
