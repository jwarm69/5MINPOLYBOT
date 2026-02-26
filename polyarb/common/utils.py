"""Shared utilities — timestamps, math helpers, safe operations."""

from __future__ import annotations

import math
import time


def timestamp_ms() -> int:
    """Current UTC time in milliseconds since epoch."""
    return int(time.time() * 1000)


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def safe_div(a: float, b: float, default: float = 0.0) -> float:
    return a / b if b != 0 else default


def normal_cdf(x: float) -> float:
    """Standard normal CDF using math.erf.

    Φ(x) = 0.5 * (1 + erf(x / √2))
    Used for Black-Scholes-style model_prob calculation.
    """
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2)))
