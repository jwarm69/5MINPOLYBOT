"""Pipeline runner — simple async pipeline, no LangGraph overhead.

Pipeline = list[Callable[[PipelineContext], PipelineContext | None]]
Each node enriches the context or sets abort=True.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Awaitable, Callable

import structlog

from ...common.schemas import EdgeTrigger, OrderIntent

logger = structlog.get_logger()

PipelineNode = Callable[["PipelineContext"], Awaitable["PipelineContext"]]


@dataclass
class PipelineContext:
    """Mutable context passed through all pipeline nodes."""

    # Input (set by caller)
    trigger: EdgeTrigger
    cex_mid: float = 0.0
    pm_best_bid: float = 0.0
    pm_best_ask: float = 0.0
    pm_mid: float = 0.0
    pm_depth_1pct: float = 0.0
    pm_spread_bps: float = 0.0
    positions: list[dict] = field(default_factory=list)
    risk_state: dict = field(default_factory=dict)
    strike_price: float = 0.0
    expiry_ts: int = 0

    # Enriched by nodes
    edge_bps: float = 0.0
    model_prob: float = 0.0
    pm_prob: float = 0.0
    confidence: float = 0.0
    side: str = ""  # BUY_YES, BUY_NO, SELL_YES, SELL_NO
    limit_price: float = 0.0
    size_usd: float = 0.0
    reasons: list[str] = field(default_factory=list)

    # Control
    abort: bool = False
    abort_reason: str = ""

    # Output
    intent: OrderIntent | None = None


async def run_pipeline(ctx: PipelineContext, nodes: list[PipelineNode]) -> PipelineContext:
    """Execute pipeline nodes sequentially. Stops on abort."""
    for node in nodes:
        ctx = await node(ctx)
        if ctx.abort:
            logger.info(
                "pipeline.abort",
                node=node.__name__ if hasattr(node, "__name__") else str(node),
                reason=ctx.abort_reason,
                token_id=ctx.trigger.token_id[:16],
            )
            return ctx

    logger.info(
        "pipeline.complete",
        token_id=ctx.trigger.token_id[:16],
        side=ctx.side,
        size_usd=round(ctx.size_usd, 2),
        confidence=round(ctx.confidence, 4),
        edge_bps=round(ctx.edge_bps, 1),
    )
    return ctx
