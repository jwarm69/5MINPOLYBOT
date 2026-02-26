"""Core edge detection — fires EdgeTrigger when |edge| >= min_edge_bps.

Model probability: Φ(ln(S/K) / (σ√τ))
  S = CEX spot mid
  K = strike price
  σ = rolling 5-min realized vol
  τ = time to expiry (in years)
"""

from __future__ import annotations

import math
import time
from collections import deque

import structlog

from ...common.bus import EventBus, Topic
from ...common.config import EdgeSettings
from ...common.metrics import MetricsCollector
from ...common.redis_state import RedisState
from ...common.schemas import EdgeTrigger, PMOrderbook, TargetMarket
from ...common.utils import clamp, normal_cdf, safe_div, timestamp_ms

logger = structlog.get_logger()


class EdgeDetector:
    """Computes edge between model probability and Polymarket implied probability."""

    def __init__(
        self,
        config: EdgeSettings,
        markets: dict[str, TargetMarket],
    ) -> None:
        self._config = config
        self._markets = markets  # token_id → TargetMarket
        # Rolling price buffer for realized vol calculation
        self._price_history: deque[tuple[int, float]] = deque(maxlen=600)  # ~5min at 2/s
        self._vol_window_s = 300  # 5 minutes

    def register_market(self, market: TargetMarket) -> None:
        self._markets[market.token_id] = market

    def update_cex_price(self, mid: float, ts_ms: int) -> None:
        """Record CEX mid price for vol calculation."""
        self._price_history.append((ts_ms, mid))

    def rolling_vol(self) -> float:
        """Compute annualized realized volatility from recent CEX prices.

        Uses log returns over the rolling window.
        """
        if len(self._price_history) < 10:
            return 0.50  # Default 50% annual vol if insufficient data

        now_ms = self._price_history[-1][0]
        cutoff = now_ms - self._vol_window_s * 1000

        prices = [p for ts, p in self._price_history if ts >= cutoff and p > 0]
        if len(prices) < 5:
            return 0.50

        log_returns = [math.log(prices[i] / prices[i - 1]) for i in range(1, len(prices))]
        if not log_returns:
            return 0.50

        mean_ret = sum(log_returns) / len(log_returns)
        variance = sum((r - mean_ret) ** 2 for r in log_returns) / len(log_returns)
        std_dev = math.sqrt(variance)

        # Approximate samples per year: ~2 ticks/s * 86400 * 365
        samples_per_year = len(log_returns) / (self._vol_window_s / (365.25 * 86400))
        annualized = std_dev * math.sqrt(max(samples_per_year, 1))

        return clamp(annualized, 0.05, 5.0)

    def compute_model_prob(self, spot: float, strike: float, vol: float, expiry_ts: int) -> float:
        """Binary option probability via Black-Scholes: Φ(ln(S/K) / (σ√τ)).

        Returns probability that spot > strike at expiry.
        """
        now_s = time.time()
        tau = max((expiry_ts - now_s) / (365.25 * 86400), 1e-8)  # years to expiry

        if strike <= 0 or spot <= 0:
            return 0.5

        d = math.log(spot / strike) / (vol * math.sqrt(tau))
        return normal_cdf(d)

    async def check_edge(
        self,
        book_data: dict,
        state: RedisState,
        bus: EventBus,
        metrics: MetricsCollector,
    ) -> None:
        """After each PM orderbook update, check for tradeable edge."""
        book = PMOrderbook(**book_data)
        token_id = book.token_id

        market = self._markets.get(token_id)
        if market is None:
            return

        # Get current CEX price
        cex = await state.get_cex_best("BTCUSDT")
        if cex is None:
            return

        # Update vol tracker
        self.update_cex_price(cex.mid, cex.ts_ms)

        # PM implied probability = YES mid price (clamped 0-1)
        pm_prob = clamp(book.mid, 0.01, 0.99)

        # Model probability
        vol = self.rolling_vol()
        model_prob = self.compute_model_prob(
            spot=cex.mid,
            strike=market.strike_price,
            vol=vol,
            expiry_ts=market.expiry_ts,
        )

        # Edge in basis points
        edge_bps = (model_prob - pm_prob) * 10_000

        metrics.gauge("edge_bps", edge_bps, token_id=token_id[:16])
        metrics.gauge("model_prob", model_prob, token_id=token_id[:16])
        metrics.gauge("pm_prob", pm_prob, token_id=token_id[:16])
        metrics.gauge("vol_annualized", vol)

        # Update Redis
        trigger = EdgeTrigger(
            token_id=token_id,
            edge_bps=edge_bps,
            model_prob=model_prob,
            pm_prob=pm_prob,
            confidence=0.0,  # Set by orchestrator
            ts_ms=timestamp_ms(),
        )
        await state.set_edge(trigger)

        # Fire trigger if edge exceeds threshold
        if abs(edge_bps) >= self._config.min_edge_bps:
            logger.info(
                "edge.trigger",
                token_id=token_id[:16],
                edge_bps=round(edge_bps, 1),
                model_prob=round(model_prob, 4),
                pm_prob=round(pm_prob, 4),
                vol=round(vol, 4),
                strike=market.strike_price,
            )
            await bus.publish(Topic.EDGE_TRIGGERS, trigger)
            metrics.counter("edge_triggers_total")
