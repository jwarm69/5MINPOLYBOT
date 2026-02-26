"""Pydantic Settings — all configuration in one place.

All settings load from environment variables with the PARB_ prefix.
Nested models use double-underscore separation (e.g., PARB_REDIS__HOST).
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings


class RedisSettings(BaseSettings):
    model_config = {"env_prefix": "PARB_REDIS__"}

    host: str = "localhost"
    port: int = 6379
    db: int = 0


class KafkaSettings(BaseSettings):
    """Phase 2 — Redpanda / Kafka bus."""

    model_config = {"env_prefix": "PARB_KAFKA__"}

    bootstrap_servers: str = "localhost:9092"
    group_id: str = "polyarb"


class TimescaleSettings(BaseSettings):
    """Phase 2 — TimescaleDB cold store."""

    model_config = {"env_prefix": "PARB_TIMESCALE__"}

    dsn: str = "postgresql+asyncpg://polyarb:polyarb@localhost:5432/polyarb"


class IngestSettings(BaseSettings):
    model_config = {"env_prefix": "PARB_INGEST__"}

    cex_symbols: list[str] = Field(default_factory=lambda: ["BTC/USDT"])
    poll_interval_ms: int = 2000
    ws_reconnect_delay_s: float = 1.0
    market_scan_interval_s: int = 300


class RiskSettings(BaseSettings):
    model_config = {"env_prefix": "PARB_RISK__"}

    max_position_usd: float = 50_000
    max_concurrent: int = 5
    daily_loss_limit: float = 2_000
    liquidity_min_usd: float = 10_000
    correlation_threshold: float = 0.7
    max_drawdown_pct: float = 5.0
    bankroll: float = 100_000


class EdgeSettings(BaseSettings):
    model_config = {"env_prefix": "PARB_EDGE__"}

    min_edge_bps: float = 200
    exit_edge_bps: float = 50
    confidence_min: float = 0.60


class ExecutionSettings(BaseSettings):
    model_config = {"env_prefix": "PARB_EXECUTION__"}

    maker_ttl_ms: int = 500
    max_reprices: int = 2
    max_hold_s: int = 60
    stop_loss_usd: float = 150
    preflight_max_age_ms: int = 250
    feed_stale_ms: int = 300
    liquidity_take_fraction: float = 0.10


class MonitoringSettings(BaseSettings):
    """Monitoring / observability config."""

    model_config = {"env_prefix": "PARB_MONITORING__"}

    metrics_backend: str = "console"  # "console" or "prometheus"
    http_port: int = 9090
    enable_status_endpoint: bool = True
    daily_reset_hour_utc: int = 0  # Hour (0-23) for daily risk reset


class AppSettings(BaseSettings):
    """Top-level application settings. Loads nested groups."""

    model_config = {"env_prefix": "PARB_"}

    env: str = "dev"
    log_level: str = "INFO"
    paper_mode: bool = True

    redis: RedisSettings = Field(default_factory=RedisSettings)
    kafka: KafkaSettings = Field(default_factory=KafkaSettings)
    timescale: TimescaleSettings = Field(default_factory=TimescaleSettings)
    ingest: IngestSettings = Field(default_factory=IngestSettings)
    risk: RiskSettings = Field(default_factory=RiskSettings)
    edge: EdgeSettings = Field(default_factory=EdgeSettings)
    execution: ExecutionSettings = Field(default_factory=ExecutionSettings)
    monitoring: MonitoringSettings = Field(default_factory=MonitoringSettings)


def load_settings() -> AppSettings:
    """Load settings from environment / .env file."""
    return AppSettings()  # type: ignore[call-arg]
