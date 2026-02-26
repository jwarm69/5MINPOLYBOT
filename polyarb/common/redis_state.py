"""Typed Redis hot-state layer.

Key conventions match spec section 4:
  cex:BTCUSD:best      → CexTick JSON
  pm:{token_id}:best    → best bid/ask/mid/ts
  pm:{token_id}:depth   → depth_usd_1pct, depth_usd_2pct, spread_bps
  edge:{token_id}       → edge_bps, model_prob, pm_prob, confidence
  positions:open        → list of open positions
  risk:daily            → realized_pnl, unrealized_pnl, dd_pct, open_count
  health:{source}       → last_seen_ts_ms, status, latency_ms
"""

from __future__ import annotations

import json
from typing import Any

import redis.asyncio as aioredis

from .schemas import CexTick, EdgeTrigger, PMOrderbook


class RedisState:
    """Async typed wrapper over Redis hot state."""

    def __init__(self, host: str = "localhost", port: int = 6379, db: int = 0) -> None:
        self._redis = aioredis.Redis(host=host, port=port, db=db, decode_responses=True)

    async def close(self) -> None:
        await self._redis.aclose()

    # ── helpers ──────────────────────────────────────────────────────

    async def _set_json(self, key: str, data: dict, ex: int | None = None) -> None:
        await self._redis.set(key, json.dumps(data), ex=ex)

    async def _get_json(self, key: str) -> dict | None:
        raw = await self._redis.get(key)
        return json.loads(raw) if raw else None

    # ── CEX ──────────────────────────────────────────────────────────

    async def set_cex_best(self, tick: CexTick) -> None:
        await self._set_json(f"cex:{tick.symbol.replace('/', '')}:best", tick.model_dump(), ex=10)

    async def get_cex_best(self, symbol: str = "BTCUSDT") -> CexTick | None:
        data = await self._get_json(f"cex:{symbol}:best")
        return CexTick(**data) if data else None

    # ── Polymarket orderbook ─────────────────────────────────────────

    async def set_pm_book(self, book: PMOrderbook) -> None:
        best = {
            "best_bid": book.best_bid,
            "best_ask": book.best_ask,
            "mid": book.mid,
            "ts_ms": book.ts_ms,
        }
        depth = {
            "depth_usd_1pct": book.depth_usd("bid", 0.01) + book.depth_usd("ask", 0.01),
            "depth_usd_2pct": book.depth_usd("bid", 0.02) + book.depth_usd("ask", 0.02),
            "spread_bps": book.spread_bps,
        }
        await self._set_json(f"pm:{book.token_id}:best", best, ex=10)
        await self._set_json(f"pm:{book.token_id}:depth", depth, ex=10)

    async def get_pm_best(self, token_id: str) -> dict | None:
        return await self._get_json(f"pm:{token_id}:best")

    async def get_pm_depth(self, token_id: str) -> dict | None:
        return await self._get_json(f"pm:{token_id}:depth")

    # ── Edge ─────────────────────────────────────────────────────────

    async def set_edge(self, trigger: EdgeTrigger) -> None:
        await self._set_json(f"edge:{trigger.token_id}", trigger.model_dump(), ex=30)

    async def get_edge(self, token_id: str) -> dict | None:
        return await self._get_json(f"edge:{token_id}")

    # ── Positions ────────────────────────────────────────────────────

    async def get_open_positions(self) -> list[dict]:
        raw = await self._redis.get("positions:open")
        return json.loads(raw) if raw else []

    async def set_open_positions(self, positions: list[dict]) -> None:
        await self._redis.set("positions:open", json.dumps(positions))

    async def add_position(self, position: dict) -> None:
        positions = await self.get_open_positions()
        positions.append(position)
        await self.set_open_positions(positions)

    async def remove_position(self, intent_id: str) -> None:
        positions = await self.get_open_positions()
        positions = [p for p in positions if p.get("intent_id") != intent_id]
        await self.set_open_positions(positions)

    # ── Risk ─────────────────────────────────────────────────────────

    async def get_risk_daily(self) -> dict:
        data = await self._get_json("risk:daily")
        return data or {
            "realized_pnl": 0.0,
            "unrealized_pnl": 0.0,
            "dd_pct": 0.0,
            "open_count": 0,
            "loss_remaining": 2000.0,
        }

    async def set_risk_daily(self, risk: dict) -> None:
        await self._set_json("risk:daily", risk)

    async def update_risk_pnl(self, realized_delta: float, daily_loss_limit: float) -> dict:
        risk = await self.get_risk_daily()
        risk["realized_pnl"] += realized_delta
        positions = await self.get_open_positions()
        risk["open_count"] = len(positions)
        risk["loss_remaining"] = daily_loss_limit - max(0, -risk["realized_pnl"])
        await self.set_risk_daily(risk)
        return risk

    # ── Health ───────────────────────────────────────────────────────

    async def set_health(self, source: str, data: dict) -> None:
        await self._set_json(f"health:{source}", data, ex=30)

    async def get_health(self, source: str) -> dict | None:
        return await self._get_json(f"health:{source}")

    # ── Generic ──────────────────────────────────────────────────────

    async def get(self, key: str) -> Any:
        return await self._redis.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        await self._redis.set(key, value, ex=ex)
