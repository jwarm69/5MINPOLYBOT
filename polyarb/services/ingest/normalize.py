"""Schema conversion helpers for normalizing raw exchange data."""

from __future__ import annotations

from ...common.schemas import CexTick, Level, PMOrderbook
from ...common.utils import timestamp_ms


def ccxt_ticker_to_cex_tick(
    exchange: str,
    symbol: str,
    ticker: dict,
) -> CexTick:
    """Convert a ccxt ticker dict to CexTick."""
    bid = float(ticker.get("bid", 0))
    ask = float(ticker.get("ask", 0))
    mid = (bid + ask) / 2 if bid and ask else float(ticker.get("last", 0))
    ts = int(ticker.get("timestamp", 0)) or timestamp_ms()
    return CexTick(exchange=exchange, symbol=symbol, bid=bid, ask=ask, mid=mid, ts_ms=ts)


def ccxt_orderbook_to_cex_tick(
    exchange: str,
    symbol: str,
    book: dict,
) -> CexTick:
    """Convert a ccxt order book dict to CexTick (best bid/ask only)."""
    bids = book.get("bids", [])
    asks = book.get("asks", [])
    bid = float(bids[0][0]) if bids else 0.0
    ask = float(asks[0][0]) if asks else 0.0
    mid = (bid + ask) / 2 if bid and ask else 0.0
    ts = int(book.get("timestamp", 0)) or timestamp_ms()
    return CexTick(exchange=exchange, symbol=symbol, bid=bid, ask=ask, mid=mid, ts_ms=ts)


def raw_pm_book_to_orderbook(
    token_id: str,
    raw_bids: list[dict],
    raw_asks: list[dict],
) -> PMOrderbook:
    """Convert raw Polymarket CLOB book to PMOrderbook.

    Raw format from py-clob-client: [{"price": "0.55", "size": "100"}, ...]
    """
    bids = sorted(
        [Level(price=float(b["price"]), size=float(b["size"])) for b in raw_bids],
        key=lambda l: l.price,
        reverse=True,
    )
    asks = sorted(
        [Level(price=float(a["price"]), size=float(a["size"])) for a in raw_asks],
        key=lambda l: l.price,
    )
    return PMOrderbook(token_id=token_id, bids=bids, asks=asks, ts_ms=timestamp_ms())
