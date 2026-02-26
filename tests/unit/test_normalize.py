"""Test CEX/PM data normalization."""

import pytest

from polyarb.services.ingest.normalize import (
    ccxt_orderbook_to_cex_tick,
    ccxt_ticker_to_cex_tick,
    raw_pm_book_to_orderbook,
)


class TestCcxtTicker:
    def test_basic(self):
        ticker = {"bid": 100000, "ask": 100010, "timestamp": 1700000000000}
        tick = ccxt_ticker_to_cex_tick("binance", "BTC/USDT", ticker)
        assert tick.exchange == "binance"
        assert tick.bid == 100000
        assert tick.ask == 100010
        assert tick.mid == 100005

    def test_missing_fields(self):
        ticker = {"last": 99000}
        tick = ccxt_ticker_to_cex_tick("binance", "BTC/USDT", ticker)
        assert tick.mid == 99000


class TestCcxtOrderbook:
    def test_basic(self):
        book = {
            "bids": [[100000, 1.5], [99990, 2.0]],
            "asks": [[100010, 1.0], [100020, 3.0]],
            "timestamp": 1700000000000,
        }
        tick = ccxt_orderbook_to_cex_tick("binance", "BTC/USDT", book)
        assert tick.bid == 100000
        assert tick.ask == 100010

    def test_empty_book(self):
        book = {"bids": [], "asks": [], "timestamp": 0}
        tick = ccxt_orderbook_to_cex_tick("binance", "BTC/USDT", book)
        assert tick.bid == 0
        assert tick.ask == 0


class TestRawPmBook:
    def test_basic(self):
        bids = [
            {"price": "0.55", "size": "1000"},
            {"price": "0.54", "size": "2000"},
        ]
        asks = [
            {"price": "0.57", "size": "500"},
            {"price": "0.58", "size": "1500"},
        ]
        book = raw_pm_book_to_orderbook("token-1", bids, asks)
        assert book.token_id == "token-1"
        assert book.best_bid == 0.55
        assert book.best_ask == 0.57
        assert len(book.bids) == 2
        assert len(book.asks) == 2

    def test_sorted_correctly(self):
        bids = [
            {"price": "0.50", "size": "100"},
            {"price": "0.55", "size": "200"},
        ]
        asks = [
            {"price": "0.60", "size": "100"},
            {"price": "0.57", "size": "200"},
        ]
        book = raw_pm_book_to_orderbook("t1", bids, asks)
        assert book.bids[0].price == 0.55  # Highest bid first
        assert book.asks[0].price == 0.57  # Lowest ask first
