"""Initial schema — all Phase 2 tables.

Revision ID: 001
Revises: None
Create Date: 2026-02-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "cex_ticks",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), index=True),
        sa.Column("exchange", sa.String(32)),
        sa.Column("symbol", sa.String(32)),
        sa.Column("bid", sa.Float),
        sa.Column("ask", sa.Float),
        sa.Column("mid", sa.Float),
    )

    op.create_table(
        "pm_books",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), index=True),
        sa.Column("token_id", sa.String(128), index=True),
        sa.Column("best_bid", sa.Float),
        sa.Column("best_ask", sa.Float),
        sa.Column("mid", sa.Float),
        sa.Column("spread_bps", sa.Float),
        sa.Column("depth_usd_1pct", sa.Float),
    )

    op.create_table(
        "edge_features",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), index=True),
        sa.Column("token_id", sa.String(128), index=True),
        sa.Column("edge_bps", sa.Float),
        sa.Column("model_prob", sa.Float),
        sa.Column("pm_prob", sa.Float),
        sa.Column("confidence", sa.Float),
    )

    op.create_table(
        "signals",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), index=True),
        sa.Column("token_id", sa.String(128), index=True),
        sa.Column("action", sa.String(16)),
        sa.Column("edge_bps", sa.Float),
        sa.Column("confidence", sa.Float),
        sa.Column("size_usd", sa.Float),
    )

    op.create_table(
        "orders",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), index=True),
        sa.Column("order_id", sa.String(128), unique=True, index=True),
        sa.Column("intent_id", sa.String(64), index=True),
        sa.Column("market_id", sa.String(128), index=True),
        sa.Column("side", sa.String(16)),
        sa.Column("limit_price", sa.Float),
        sa.Column("size", sa.Float),
        sa.Column("status", sa.String(16)),
    )

    op.create_table(
        "fills",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), index=True),
        sa.Column("fill_id", sa.String(64), unique=True),
        sa.Column("order_id", sa.String(128), index=True),
        sa.Column("market_id", sa.String(128)),
        sa.Column("price", sa.Float),
        sa.Column("size", sa.Float),
        sa.Column("fee", sa.Float),
        sa.Column("pnl_est", sa.Float),
    )

    op.create_table(
        "positions",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("opened_ts", sa.DateTime(timezone=True), index=True),
        sa.Column("closed_ts", sa.DateTime(timezone=True), nullable=True),
        sa.Column("intent_id", sa.String(64), unique=True, index=True),
        sa.Column("market_id", sa.String(128), index=True),
        sa.Column("side", sa.String(16)),
        sa.Column("entry_price", sa.Float),
        sa.Column("exit_price", sa.Float, nullable=True),
        sa.Column("size", sa.Float),
        sa.Column("realized_pnl", sa.Float, nullable=True),
        sa.Column("status", sa.String(16)),
    )

    op.create_table(
        "daily_stats",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("date", sa.String(10), unique=True, index=True),
        sa.Column("trades", sa.Integer),
        sa.Column("wins", sa.Integer),
        sa.Column("losses", sa.Integer),
        sa.Column("realized_pnl", sa.Float),
        sa.Column("max_drawdown_pct", sa.Float),
        sa.Column("avg_edge_bps", sa.Float),
        sa.Column("avg_hold_s", sa.Float),
        sa.Column("notes", sa.Text, nullable=True),
    )


def downgrade() -> None:
    op.drop_table("daily_stats")
    op.drop_table("positions")
    op.drop_table("fills")
    op.drop_table("orders")
    op.drop_table("signals")
    op.drop_table("edge_features")
    op.drop_table("pm_books")
    op.drop_table("cex_ticks")
