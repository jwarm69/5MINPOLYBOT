"""Node C — Liquidity scan.

MVP: checks depth_usd_1pct >= liquidity_min from Redis.
Phase 2: estimates slippage for proposed size.
"""

from __future__ import annotations

from ..pipeline import PipelineContext

async def liquidity_scan_node(ctx: PipelineContext) -> PipelineContext:
    depth = ctx.pm_depth_1pct
    if depth < ctx.liquidity_min_usd:
        ctx.abort = True
        ctx.abort_reason = f"insufficient liquidity: ${depth:.0f} < ${ctx.liquidity_min_usd:.0f}"
        return ctx

    ctx.reasons.append(f"depth_1pct=${depth:.0f}")
    return ctx
