"""Test market scanner helpers."""

import pytest

from polyarb.services.ingest.market_scanner import (
    _extract_strike_price,
    _is_btc_price_target,
    _parse_expiry,
)


class TestIsBtcPriceTarget:
    def test_standard(self):
        assert _is_btc_price_target("Will BTC be above $100,000 by March 1?")

    def test_bitcoin_word(self):
        assert _is_btc_price_target("Will Bitcoin price reach $95000?")

    def test_below(self):
        assert _is_btc_price_target("Will BTC fall below $80,000?")

    def test_not_btc(self):
        assert not _is_btc_price_target("Will ETH be above $5000?")

    def test_no_price_term(self):
        assert not _is_btc_price_target("Will BTC be the top crypto?")


class TestExtractStrikePrice:
    def test_dollar_comma(self):
        assert _extract_strike_price("Will BTC be above $100,000?") == 100_000

    def test_dollar_no_comma(self):
        assert _extract_strike_price("BTC above $95000") == 95_000

    def test_k_format(self):
        assert _extract_strike_price("BTC above 100k?") == 100_000

    def test_decimal(self):
        assert _extract_strike_price("BTC above $99,500.50") == 99_500.50

    def test_no_price(self):
        assert _extract_strike_price("Will BTC moon?") is None


class TestParseExpiry:
    def test_iso_format(self):
        ts = _parse_expiry("2024-12-31T23:59:59Z")
        assert ts is not None
        assert ts > 0

    def test_empty(self):
        assert _parse_expiry("") is None

    def test_invalid(self):
        assert _parse_expiry("not-a-date") is None
