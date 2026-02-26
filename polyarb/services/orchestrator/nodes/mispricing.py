"""Node A — Mispricing validation.

Re-validates edge from fresh state and determines trade side.
Buy YES if pm_prob < model_prob (YES is undervalued).
Buy NO if pm_prob > model_prob (YES is overvalued → sell YES / buy NO).
"""

from __future__ import annotations

from ..pipeline import PipelineContext


async def mispricing_node(ctx: PipelineContext) -> PipelineContext:
    ctx.edge_bps = ctx.trigger.edge_bps
    ctx.model_prob = ctx.trigger.model_prob
    ctx.pm_prob = ctx.trigger.pm_prob

    edge_bps = ctx.edge_bps

    if abs(edge_bps) < ctx.min_edge_bps:
        ctx.abort = True
        ctx.abort_reason = f"edge too small: {edge_bps:.1f} bps < {ctx.min_edge_bps:.1f}"
        return ctx

    if edge_bps > 0:
        # model_prob > pm_prob → YES is underpriced → BUY YES
        ctx.side = "BUY_YES"
        ctx.exec_token_id = ctx.trigger.token_id
        ctx.reasons.append(f"YES underpriced by {edge_bps:.0f}bps")
    else:
        # model_prob < pm_prob → YES is overpriced → BUY NO
        if not ctx.no_token_id:
            ctx.abort = True
            ctx.abort_reason = "cannot BUY_NO: no neg_token_id discovered"
            return ctx
        if ctx.no_pm_best_bid <= 0 or ctx.no_pm_best_ask <= 0:
            ctx.abort = True
            ctx.abort_reason = "cannot BUY_NO: NO token book unavailable"
            return ctx
        ctx.side = "BUY_NO"
        ctx.exec_token_id = ctx.no_token_id
        # Route sizing/liquidity checks to NO token order book.
        ctx.pm_best_bid = ctx.no_pm_best_bid
        ctx.pm_best_ask = ctx.no_pm_best_ask
        ctx.pm_mid = (ctx.no_pm_best_bid + ctx.no_pm_best_ask) / 2
        ctx.pm_depth_1pct = ctx.no_pm_depth_1pct
        ctx.pm_spread_bps = ctx.no_pm_spread_bps
        ctx.reasons.append(f"YES overpriced by {abs(edge_bps):.0f}bps")

    return ctx
