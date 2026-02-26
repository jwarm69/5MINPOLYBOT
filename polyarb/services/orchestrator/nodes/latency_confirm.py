"""Node B — Latency confirmation (Phase 2 stub).

MVP: passes through with lag_strength=0.5.
Phase 2: detects CEX impulse in last 1-3s, checks PM lag.
"""

from __future__ import annotations

from ..pipeline import PipelineContext


async def latency_confirm_node(ctx: PipelineContext) -> PipelineContext:
    # MVP: assume moderate latency edge
    ctx.reasons.append("latency_lag=0.50 (mvp default)")
    return ctx
