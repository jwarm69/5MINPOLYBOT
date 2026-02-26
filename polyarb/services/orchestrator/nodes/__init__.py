"""Pipeline nodes — each is an async function(PipelineContext) -> PipelineContext."""

from .confidence import confidence_node
from .intent_builder import intent_builder_node
from .latency_confirm import latency_confirm_node
from .liquidity_scan import liquidity_scan_node
from .mispricing import mispricing_node
from .regime_filter import regime_filter_node
from .risk_filter import risk_filter_node
from .sizer import sizer_node

DEFAULT_PIPELINE = [
    mispricing_node,
    latency_confirm_node,
    liquidity_scan_node,
    regime_filter_node,
    confidence_node,
    risk_filter_node,
    sizer_node,
    intent_builder_node,
]

__all__ = [
    "DEFAULT_PIPELINE",
    "mispricing_node",
    "latency_confirm_node",
    "liquidity_scan_node",
    "regime_filter_node",
    "confidence_node",
    "risk_filter_node",
    "sizer_node",
    "intent_builder_node",
]
