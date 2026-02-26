"""Metrics abstraction — console (MVP) with Prometheus upgrade path."""

from __future__ import annotations

import time
from typing import Protocol, runtime_checkable

import structlog

logger = structlog.get_logger()


@runtime_checkable
class MetricsCollector(Protocol):
    def counter(self, name: str, value: float = 1, **labels: str) -> None: ...
    def gauge(self, name: str, value: float, **labels: str) -> None: ...
    def histogram(self, name: str, value: float, **labels: str) -> None: ...


class ConsoleMetrics:
    """MVP — logs metrics via structlog."""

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
    """Phase 2 — prometheus_client backed metrics."""

    def __init__(self) -> None:
        self._counters: dict = {}
        self._gauges: dict = {}
        self._histograms: dict = {}

    def counter(self, name: str, value: float = 1, **labels: str) -> None:
        from prometheus_client import Counter

        key = name
        if key not in self._counters:
            label_names = list(labels.keys()) if labels else []
            self._counters[key] = Counter(name, name, label_names)
        if labels:
            self._counters[key].labels(**labels).inc(value)
        else:
            self._counters[key].inc(value)

    def gauge(self, name: str, value: float, **labels: str) -> None:
        from prometheus_client import Gauge

        key = name
        if key not in self._gauges:
            label_names = list(labels.keys()) if labels else []
            self._gauges[key] = Gauge(name, name, label_names)
        if labels:
            self._gauges[key].labels(**labels).set(value)
        else:
            self._gauges[key].set(value)

    def histogram(self, name: str, value: float, **labels: str) -> None:
        from prometheus_client import Histogram

        key = name
        if key not in self._histograms:
            label_names = list(labels.keys()) if labels else []
            self._histograms[key] = Histogram(name, name, label_names)
        if labels:
            self._histograms[key].labels(**labels).observe(value)
        else:
            self._histograms[key].observe(value)
