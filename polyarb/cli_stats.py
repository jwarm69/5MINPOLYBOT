"""Paper trading analytics CLI.

Usage:
    python -m polyarb.cli_stats                  # Last 24h summary
    python -m polyarb.cli_stats --hours 48       # Last 48h
    python -m polyarb.cli_stats --fills          # Show individual fills
    python -m polyarb.cli_stats --edges          # Show edge trigger history
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from .common.config import load_settings
from .common.db import Database
from .common.timescale import EdgeFeatureRow, FillRow, OrderRow, SignalRow


async def _run_stats(hours: int, show_fills: bool, show_edges: bool) -> None:
    config = load_settings()
    db = Database(config.timescale.dsn)
    # Don't call db.init() — we just want to read, not create tables
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

    print(f"\n{'='*60}")
    print(f"  5MINPOLYBOT — Paper Trading Stats (last {hours}h)")
    print(f"{'='*60}\n")

    async with db.session() as s:
        # Fills summary
        fills = (await s.execute(
            select(FillRow).where(FillRow.ts >= cutoff).order_by(FillRow.ts)
        )).scalars().all()

        total_pnl = sum(f.pnl_est for f in fills)
        total_fees = sum(f.fee for f in fills)
        wins = sum(1 for f in fills if f.pnl_est > 0)
        losses = sum(1 for f in fills if f.pnl_est <= 0)
        win_rate = (wins / len(fills) * 100) if fills else 0

        print(f"  Fills:      {len(fills)}")
        print(f"  Wins:       {wins}")
        print(f"  Losses:     {losses}")
        print(f"  Win rate:   {win_rate:.1f}%")
        print(f"  Total PnL:  ${total_pnl:+.2f}")
        print(f"  Total fees: ${total_fees:.2f}")
        print(f"  Net PnL:    ${total_pnl - total_fees:+.2f}")

        if fills:
            avg_pnl = total_pnl / len(fills)
            max_win = max(f.pnl_est for f in fills)
            max_loss = min(f.pnl_est for f in fills)
            print(f"  Avg PnL:    ${avg_pnl:+.2f}")
            print(f"  Best trade: ${max_win:+.2f}")
            print(f"  Worst trade:${max_loss:+.2f}")

        # Orders summary
        orders = (await s.execute(
            select(OrderRow).where(OrderRow.ts >= cutoff)
        )).scalars().all()

        placed = sum(1 for o in orders if o.status == "PLACED")
        filled = sum(1 for o in orders if o.status == "FILLED")
        cancelled = sum(1 for o in orders if o.status == "CANCELLED")

        print(f"\n  Orders placed:    {placed}")
        print(f"  Orders filled:    {filled}")
        print(f"  Orders cancelled: {cancelled}")

        # Edge triggers
        edges = (await s.execute(
            select(EdgeFeatureRow).where(EdgeFeatureRow.ts >= cutoff)
        )).scalars().all()

        if edges:
            avg_edge = sum(abs(e.edge_bps) for e in edges) / len(edges)
            avg_conf = sum(e.confidence for e in edges) / len(edges)
            print(f"\n  Edge triggers:    {len(edges)}")
            print(f"  Avg |edge|:       {avg_edge:.1f} bps")
            print(f"  Avg confidence:   {avg_conf:.2f}")

        # Signals (intents published)
        signals = (await s.execute(
            select(SignalRow).where(SignalRow.ts >= cutoff)
        )).scalars().all()

        print(f"  Signals published:{len(signals)}")

        if show_fills and fills:
            print(f"\n{'─'*60}")
            print("  FILL DETAILS")
            print(f"{'─'*60}")
            for f in fills:
                print(
                    f"  {f.ts.strftime('%H:%M:%S')} | "
                    f"{f.market_id[:16]}... | "
                    f"price={f.price:.4f} | "
                    f"size={f.size:.2f} | "
                    f"pnl=${f.pnl_est:+.2f} | "
                    f"fee=${f.fee:.3f}"
                )

        if show_edges and edges:
            print(f"\n{'─'*60}")
            print("  EDGE TRIGGER HISTORY")
            print(f"{'─'*60}")
            for e in edges:
                print(
                    f"  {e.ts.strftime('%H:%M:%S')} | "
                    f"{e.token_id[:16]}... | "
                    f"edge={e.edge_bps:+.1f}bps | "
                    f"model={e.model_prob:.3f} | "
                    f"pm={e.pm_prob:.3f} | "
                    f"conf={e.confidence:.2f}"
                )

    print(f"\n{'='*60}\n")
    await db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="5MINPOLYBOT — Paper Trading Stats")
    parser.add_argument("--hours", type=int, default=24, help="Lookback period in hours")
    parser.add_argument("--fills", action="store_true", help="Show individual fill details")
    parser.add_argument("--edges", action="store_true", help="Show edge trigger history")
    args = parser.parse_args()

    asyncio.run(_run_stats(args.hours, args.fills, args.edges))


if __name__ == "__main__":
    main()
