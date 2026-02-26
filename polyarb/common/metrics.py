"""Metrics abstraction — console or Prometheus, selected via config.

Usage:
    metrics = create_metrics(config.monitoring)
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import structlog

if TYPE_CHECKING:
    from .config import MonitoringSettings

logger = structlog.get_logger()


@runtime_checkable
class MetricsCollector(Protocol):
    def counter(self, name: str, value: float = 1, **labels: str) -> None: ...
    def gauge(self, name: str, value: float, **labels: str) -> None: ...
    def histogram(self, name: str, value: float, **labels: str) -> None: ...


class ConsoleMetrics:
    """Logs metrics via structlog."""

    def __init__(self, prefix: str = "polyarb") -> None:
        self._prefix = prefix
        self._last_log: dict[str, float] = {}
        self._log_interval = 10.0  # seconds between repeated metric logs

    def counter(self, name: str, value: float = 1, **labels: str) -> None:
        logger.info("metric.counter", name=f"{self._prefix}.{name}", value=value, **labels)

    def gauge(self, name: str, value: float, **labels: str) -> None:
        key = f"{name}:{labels}"
        now = time.monotonic()
        if now - self._last_log.get(key, 0) >= self._log_interval:
            logger.info("metric.gauge", name=f"{self._prefix}.{name}", value=value, **labels)
            self._last_log[key] = now

    def histogram(self, name: str, value: float, **labels: str) -> None:
        logger.debug("metric.histogram", name=f"{self._prefix}.{name}", value=value, **labels)


class PrometheusMetrics:
    """prometheus_client backed metrics with lazy metric registration."""

    def __init__(self, prefix: str = "polyarb") -> None:
        self._prefix = prefix
        self._counters: dict[str, object] = {}
        self._gauges: dict[str, object] = {}
        self._histograms: dict[str, object] = {}

    def _prom_name(self, name: str) -> str:
        return f"{self._prefix}_{name}".replace(".", "_")

    def counter(self, name: str, value: float = 1, **labels: str) -> None:
        from prometheus_client import Counter

        pname = self._prom_name(name)
        if pname not in self._counters:
            label_names = sorted(labels.keys()) if labels else []
            self._counters[pname] = Counter(pname, name, label_names)
        if labels:
            self._counters[pname].labels(**labels).inc(value)  # type: ignore[union-attr]
        else:
            self._counters[pname].inc(value)  # type: ignore[union-attr]

    def gauge(self, name: str, value: float, **labels: str) -> None:
        from prometheus_client import Gauge

        pname = self._prom_name(name)
        if pname not in self._gauges:
            label_names = sorted(labels.keys()) if labels else []
            self._gauges[pname] = Gauge(pname, name, label_names)
        if labels:
            self._gauges[pname].labels(**labels).set(value)  # type: ignore[union-attr]
        else:
            self._gauges[pname].set(value)  # type: ignore[union-attr]

    def histogram(self, name: str, value: float, **labels: str) -> None:
        from prometheus_client import Histogram

        pname = self._prom_name(name)
        if pname not in self._histograms:
            label_names = sorted(labels.keys()) if labels else []
            self._histograms[pname] = Histogram(pname, name, label_names)
        if labels:
            self._histograms[pname].labels(**labels).observe(value)  # type: ignore[union-attr]
        else:
            self._histograms[pname].observe(value)  # type: ignore[union-attr]


def create_metrics(monitoring_config: MonitoringSettings) -> MetricsCollector:
    """Factory — pick backend based on config."""
    if monitoring_config.metrics_backend == "prometheus":
        return PrometheusMetrics()
    return ConsoleMetrics()
