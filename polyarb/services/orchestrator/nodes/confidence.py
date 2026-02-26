"""Node E — Confidence scoring (Bayesian fusion).

MVP simplified:
  confidence = 0.50 + 0.30 * normalized(|edge_bps|) + 0.20 * liquidity_score

Phase 2: full weighted fusion with lag_strength, vol_penalty, spread_penalty.
"""

from __future__ import annotations

from ....common.utils import clamp
from ..pipeline import PipelineContext

CONFIDENCE_MIN = 0.60  # Overridden by config


async def confidence_node(ctx: PipelineContext) -> PipelineContext:
    # Normalize edge: 200bps = 0.0, 1000bps = 1.0
    edge_norm = clamp((abs(ctx.edge_bps) - 200) / 800, 0.0, 1.0)

    # Liquidity score: $10k = 0.0, $100k+ = 1.0
    liq_norm = clamp((ctx.pm_depth_1pct - 10_000) / 90_000, 0.0, 1.0)

    # Spread penalty: tighter spreads → higher confidence
    spread_penalty = clamp(ctx.pm_spread_bps / 500, 0.0, 0.2)

    confidence = 0.50 + 0.30 * edge_norm + 0.20 * liq_norm - spread_penalty
    confidence = clamp(confidence, 0.0, 1.0)

    ctx.confidence = confidence
    ctx.reasons.append(
        f"confidence={confidence:.3f} (edge_n={edge_norm:.2f}, liq_n={liq_norm:.2f}, spr_pen={spread_penalty:.2f})"
    )

    if confidence < CONFIDENCE_MIN:
        ctx.abort = True
        ctx.abort_reason = f"confidence {confidence:.3f} < {CONFIDENCE_MIN}"

    return ctx
