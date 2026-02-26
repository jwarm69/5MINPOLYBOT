"""Async Polymarket CLOB client.

Wraps py-clob-client with async aiohttp transport.
Paper mode generates fake order IDs and simulates fills.
"""

from __future__ import annotations

import os
import uuid

import structlog

from ...common.schemas import FillEvent, Level, OrderEvent, PMOrderbook
from ...common.utils import timestamp_ms

logger = structlog.get_logger()


class PolymarketClient:
    """Async wrapper for Polymarket CLOB operations."""

    def __init__(self, paper_mode: bool = True) -> None:
        self.paper_mode = paper_mode
        self._client = None
        self._initialized = False

    def _ensure_client(self):
        """Lazy init of ClobClient (same pattern as kalshi-sports-arb)."""
        if self._initialized:
            return
        if self.paper_mode:
            logger.info("pm_client.paper_mode")
            self._initialized = True
            return

        try:
            from py_clob_client.client import ClobClient
            from py_clob_client.clob_types import ApiCreds

            host = "https://clob.polymarket.com"
            chain_id = 137

            creds = ApiCreds(
                api_key=os.environ["POLY_CLOB_API_KEY"],
                api_secret=os.environ["POLY_CLOB_SECRET"],
                api_passphrase=os.environ["POLY_CLOB_PASSPHRASE"],
            )
            funder = os.environ.get("POLY_FUNDER_ADDRESS")
            self._client = ClobClient(
                host,
                chain_id=chain_id,
                creds=creds,
                funder=funder or None,
            )
            self._initialized = True
            logger.info("pm_client.live_initialized")
        except Exception as e:
            logger.error("pm_client.init_failed", error=str(e))
            raise

    async def place_limit_order(
        self,
        token_id: str,
        side: str,  # BUY or SELL
        price: float,
        size: float,
    ) -> str:
        """Place a limit order. Returns order_id."""
        self._ensure_client()

        if self.paper_mode:
            order_id = f"paper-{uuid.uuid4().hex[:12]}"
            logger.info(
                "pm_client.paper_order",
                order_id=order_id,
                side=side,
                price=price,
                size=size,
                token_id=token_id[:16],
            )
            return order_id

        from py_clob_client.order_builder.constants import BUY, SELL

        order_side = BUY if side == "BUY" else SELL
        order = self._client.create_and_post_order(
            token_id=token_id,
            price=price,
            size=size,
            side=order_side,
        )
        order_id = order.get("orderID", order.get("id", ""))
        logger.info(
            "pm_client.order_placed",
            order_id=order_id,
            side=side,
            price=price,
            size=size,
        )
        return order_id

    async def cancel_order(self, order_id: str) -> bool:
        """Cancel an open order."""
        self._ensure_client()

        if self.paper_mode:
            logger.info("pm_client.paper_cancel", order_id=order_id)
            return True

        try:
            self._client.cancel(order_id)
            return True
        except Exception as e:
            logger.error("pm_client.cancel_failed", order_id=order_id, error=str(e))
            return False

    async def get_open_orders(self, market_id: str | None = None) -> list[dict]:
        """Get open orders, optionally filtered by market."""
        self._ensure_client()

        if self.paper_mode:
            return []

        orders = self._client.get_orders()
        if market_id:
            orders = [o for o in orders if o.get("asset_id") == market_id]
        return orders

    async def simulate_fill(
        self,
        order_id: str,
        token_id: str,
        price: float,
        size: float,
        fee_rate: float = 0.002,
    ) -> FillEvent:
        """Paper mode — simulate a fill based on current book state."""
        fee = size * price * fee_rate
        return FillEvent(
            ts_ms=timestamp_ms(),
            order_id=order_id,
            market_id=token_id,
            price=price,
            size=size,
            fee=fee,
            pnl_est=0.0,  # Will be computed at exit
        )
