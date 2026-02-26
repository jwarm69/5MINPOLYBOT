"""BTC price-target market discovery via Polymarket Gamma API.

Queries for active BTC binary price-target markets.
Runs on startup + periodic refresh.
"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone

import aiohttp
import structlog

from ...common.schemas import TargetMarket

logger = structlog.get_logger()

GAMMA_API = "https://gamma-api.polymarket.com"


async def scan_btc_markets(session: aiohttp.ClientSession) -> list[TargetMarket]:
    """Query Gamma API for active BTC price-target binary markets."""
    markets: list[TargetMarket] = []

    try:
        params = {
            "closed": "false",
            "active": "true",
            "order": "volume24hr",
            "ascending": "false",
            "limit": "100",
        }
        async with session.get(f"{GAMMA_API}/markets", params=params) as resp:
            if resp.status != 200:
                logger.error("market_scanner.gamma_error", status=resp.status)
                return markets
            data = await resp.json()

    except Exception as e:
        logger.error("market_scanner.fetch_error", error=str(e))
        return markets

    for mkt in data:
        question = mkt.get("question", "")
        # Filter for BTC price target markets
        if not _is_btc_price_target(question):
            continue

        strike = _extract_strike_price(question)
        if strike is None:
            continue

        expiry_str = mkt.get("endDate", "")
        expiry_ts = _parse_expiry(expiry_str)
        if expiry_ts is None:
            continue

        # Extract token IDs
        clob_token_ids = mkt.get("clobTokenIds", [])
        if isinstance(clob_token_ids, str):
            clob_token_ids = [t.strip() for t in clob_token_ids.split(",")]
        if not clob_token_ids:
            continue

        yes_token = clob_token_ids[0]
        no_token = clob_token_ids[1] if len(clob_token_ids) > 1 else ""

        market = TargetMarket(
            token_id=yes_token,
            condition_id=mkt.get("conditionId", ""),
            strike_price=strike,
            expiry_ts=expiry_ts,
            description=question,
            neg_token_id=no_token,
        )
        markets.append(market)
        logger.info(
            "market_scanner.found",
            token_id=yes_token[:16],
            strike=strike,
            expiry=datetime.fromtimestamp(expiry_ts, tz=timezone.utc).isoformat(),
            question=question[:80],
        )

    logger.info("market_scanner.complete", count=len(markets))
    return markets


def _is_btc_price_target(question: str) -> bool:
    """Check if a question is about BTC price targets."""
    q = question.lower()
    btc_terms = ["btc", "bitcoin"]
    price_terms = ["above", "below", "price", "reach", "hit", "over", "under"]
    return any(b in q for b in btc_terms) and any(p in q for p in price_terms)


def _extract_strike_price(question: str) -> float | None:
    """Extract the strike price from a market question.

    Handles formats like:
      "Will BTC be above $100,000 by..."
      "Will Bitcoin price reach $95000..."
      "BTC above 100k?"
    """
    # Try $X,XXX or $XXXXX format
    match = re.search(r"\$\s*([\d,]+(?:\.\d+)?)", question)
    if match:
        try:
            return float(match.group(1).replace(",", ""))
        except ValueError:
            pass

    # Try "Xk" format (e.g., "100k")
    match = re.search(r"(\d+(?:\.\d+)?)\s*k\b", question, re.IGNORECASE)
    if match:
        try:
            return float(match.group(1)) * 1000
        except ValueError:
            pass

    return None


def _parse_expiry(date_str: str) -> int | None:
    """Parse ISO date string to epoch seconds."""
    if not date_str:
        return None
    try:
        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        return int(dt.timestamp())
    except (ValueError, AttributeError):
        return None


async def market_scanner_loop(
    scan_interval_s: int = 300,
) -> None:
    """Placeholder for the periodic scan loop (called from ingest main)."""
    pass  # Actual loop is managed in services/ingest/main.py
