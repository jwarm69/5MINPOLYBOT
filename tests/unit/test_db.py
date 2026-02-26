"""Test database module and timescale models."""

import pytest

from polyarb.common.timescale import (
    Base,
    CexTickRow,
    PMBookRow,
    EdgeFeatureRow,
    SignalRow,
    OrderRow,
    FillRow,
    PositionRow,
    DailyStatsRow,
)


class TestTimescaleModels:
    def test_all_tables_defined(self):
        table_names = {t.name for t in Base.metadata.sorted_tables}
        expected = {
            "cex_ticks", "pm_books", "edge_features", "signals",
            "orders", "fills", "positions", "daily_stats",
        }
        assert expected == table_names

    def test_cex_tick_row_tablename(self):
        assert CexTickRow.__tablename__ == "cex_ticks"

    def test_fill_row_tablename(self):
        assert FillRow.__tablename__ == "fills"

    def test_position_row_tablename(self):
        assert PositionRow.__tablename__ == "positions"

    def test_daily_stats_tablename(self):
        assert DailyStatsRow.__tablename__ == "daily_stats"
