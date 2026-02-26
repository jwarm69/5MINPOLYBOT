"""Test metrics factory and backends."""

import pytest

from polyarb.common.config import MonitoringSettings
from polyarb.common.metrics import ConsoleMetrics, PrometheusMetrics, create_metrics


class TestMetricsFactory:
    def test_creates_console_by_default(self):
        config = MonitoringSettings()
        metrics = create_metrics(config)
        assert isinstance(metrics, ConsoleMetrics)

    def test_creates_console_explicitly(self):
        config = MonitoringSettings(metrics_backend="console")
        metrics = create_metrics(config)
        assert isinstance(metrics, ConsoleMetrics)

    def test_creates_prometheus(self):
        config = MonitoringSettings(metrics_backend="prometheus")
        metrics = create_metrics(config)
        assert isinstance(metrics, PrometheusMetrics)


class TestConsoleMetrics:
    def test_counter_does_not_raise(self):
        m = ConsoleMetrics()
        m.counter("test_counter")
        m.counter("test_counter", 5, label="a")

    def test_gauge_does_not_raise(self):
        m = ConsoleMetrics()
        m.gauge("test_gauge", 42.0)
        m.gauge("test_gauge", 42.0, label="a")

    def test_histogram_does_not_raise(self):
        m = ConsoleMetrics()
        m.histogram("test_hist", 0.5)
