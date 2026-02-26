"""Node C — Liquidity scan.

MVP: checks depth_usd_1pct >= liquidity_min from Redis.
Phase 2: estimates slippage for proposed size.
"""

from __future__ import annotations

from ..pipeline import PipelineContext

DEFAULT_MIN_LIQUIDITY = 10_000  # USD


async def liquidity_scan_node(ctx: PipelineContext) -> PipelineContext:
    depth = ctx.pm_depth_1pct
    if depth < DEFAULT_MIN_LIQUIDITY:
        ctx.abort = True
        ctx.abort_reason = f"insufficient liquidity: ${depth:.0f} < ${DEFAULT_MIN_LIQUIDITY}"
        return ctx

    ctx.reasons.append(f"depth_1pct=${depth:.0f}")
    return ctx
