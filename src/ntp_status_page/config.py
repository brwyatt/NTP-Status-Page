from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration settings for NTP Status Page."""

    # Server configuration
    host: str = "0.0.0.0"
    port: int = 8000

    # Backend configuration
    backend: Literal["chrony"] = "chrony"
    chrony_use_sudo: bool = False
    chrony_timeout: float = 2.0

    # Polling and metrics history
    poll_interval_sec: int = 10
    history_minutes: int = 60

    # Storage configuration
    storage_type: Literal["memory", "sqlite"] = "memory"
    storage_path: str = ":memory:"

    # Cluster configuration
    cluster_nodes: list[str] = []

    model_config = SettingsConfigDict(env_prefix="NTP_", env_file=".env", env_file_encoding="utf-8")


settings = Settings()
