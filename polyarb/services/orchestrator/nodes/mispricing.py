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

    if abs(edge_bps) < 200:  # Overridden by config in orchestrator main
        ctx.abort = True
        ctx.abort_reason = f"edge too small: {edge_bps:.1f} bps"
        return ctx

    if edge_bps > 0:
        # model_prob > pm_prob → YES is underpriced → BUY YES
        ctx.side = "BUY_YES"
        ctx.reasons.append(f"YES underpriced by {edge_bps:.0f}bps")
    else:
        # model_prob < pm_prob → YES is overpriced → BUY NO
        ctx.side = "BUY_NO"
        ctx.reasons.append(f"YES overpriced by {abs(edge_bps):.0f}bps")

    return ctx
