"""Node D — Regime filter (Phase 2 stub).

MVP: passes through.
Phase 2: computes vol_1m, whipsaw_score, reduces confidence in bad regimes.
"""

from __future__ import annotations

from ..pipeline import PipelineContext


async def regime_filter_node(ctx: PipelineContext) -> PipelineContext:
    # MVP: no regime filtering
    ctx.reasons.append("regime=normal (mvp default)")
    return ctx
