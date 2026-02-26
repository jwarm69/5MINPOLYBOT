"""Test edge detection: model_prob math, threshold behavior."""

import math
import time

import pytest

from polyarb.common.config import EdgeSettings
from polyarb.common.schemas import TargetMarket
from polyarb.common.utils import normal_cdf
from polyarb.services.state.edge_trigger import EdgeDetector


class TestNormalCdf:
    def test_zero(self):
        assert normal_cdf(0) == pytest.approx(0.5, abs=1e-6)

    def test_positive(self):
        assert normal_cdf(1) == pytest.approx(0.8413, abs=1e-3)

    def test_negative(self):
        assert normal_cdf(-1) == pytest.approx(0.1587, abs=1e-3)

    def test_extreme_positive(self):
        assert normal_cdf(10) == pytest.approx(1.0, abs=1e-6)

    def test_extreme_negative(self):
        assert normal_cdf(-10) == pytest.approx(0.0, abs=1e-6)

    def test_symmetry(self):
        for x in [0.5, 1.0, 2.0, 3.0]:
            assert normal_cdf(x) + normal_cdf(-x) == pytest.approx(1.0, abs=1e-6)


class TestEdgeDetector:
    @pytest.fixture
    def detector(self):
        config = EdgeSettings()
        market = TargetMarket(
            token_id="t1",
            condition_id="c1",
            strike_price=100_000,
            expiry_ts=int(time.time()) + 3600,  # 1hr from now
            description="BTC above $100k",
        )
        return EdgeDetector(config, {"t1": market})

    def test_model_prob_at_money(self, detector):
        """When spot == strike, model_prob should be ~0.5."""
        prob = detector.compute_model_prob(
            spot=100_000, strike=100_000, vol=0.5, expiry_ts=int(time.time()) + 3600
        )
        assert prob == pytest.approx(0.5, abs=0.05)

    def test_model_prob_deep_itm(self, detector):
        """When spot >> strike, prob should be high."""
        prob = detector.compute_model_prob(
            spot=120_000, strike=100_000, vol=0.5, expiry_ts=int(time.time()) + 3600
        )
        assert prob > 0.8

    def test_model_prob_deep_otm(self, detector):
        """When spot << strike, prob should be low."""
        prob = detector.compute_model_prob(
            spot=80_000, strike=100_000, vol=0.5, expiry_ts=int(time.time()) + 3600
        )
        assert prob < 0.2

    def test_vol_default_when_insufficient_data(self, detector):
        """Rolling vol should return default when not enough data."""
        assert detector.rolling_vol() == 0.50

    def test_vol_with_data(self, detector):
        """After feeding price data, vol should compute."""
        now = int(time.time() * 1000)
        for i in range(100):
            price = 100_000 + (i % 10) * 100  # Some variation
            detector.update_cex_price(price, now + i * 1000)
        vol = detector.rolling_vol()
        assert 0.05 <= vol <= 5.0

    def test_model_prob_higher_vol_wider_spread(self, detector):
        """Higher vol should bring OTM probabilities closer to 0.5."""
        exp = int(time.time()) + 3600
        prob_low_vol = detector.compute_model_prob(
            spot=95_000, strike=100_000, vol=0.2, expiry_ts=exp
        )
        prob_high_vol = detector.compute_model_prob(
            spot=95_000, strike=100_000, vol=1.0, expiry_ts=exp
        )
        # Higher vol → prob closer to 0.5 for OTM
        assert abs(prob_high_vol - 0.5) < abs(prob_low_vol - 0.5)

    def test_model_prob_near_expiry(self, detector):
        """Near expiry, probability should be extreme (near 0 or 1)."""
        exp = int(time.time()) + 10  # 10 seconds to expiry
        prob_itm = detector.compute_model_prob(
            spot=101_000, strike=100_000, vol=0.5, expiry_ts=exp
        )
        prob_otm = detector.compute_model_prob(
            spot=99_000, strike=100_000, vol=0.5, expiry_ts=exp
        )
        assert prob_itm > 0.9
        assert prob_otm < 0.1
