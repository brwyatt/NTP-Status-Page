import enum
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field


class SourceMode(enum.StrEnum):
    """The operating mode of a time source."""

    SERVER = "server"
    PEER = "peer"
    LOCAL = "local"
    UNKNOWN = "unknown"


class SourceState(enum.StrEnum):
    """The selection state of a time source."""

    SELECTED = "selected"  # *
    CANDIDATE = "candidate"  # +
    UNSELECTED = "unselected"  # -
    FALSETICKER = "falseticker"  # x
    VARIABLE = "variable"  # ~
    UNREACHABLE = "unreachable"  # ?
    INVALID = "invalid"  # ? but reachable
    DISCARDED = "discarded"  # ? but reachable (e.g. noselect, or high root distance)
    UNKNOWN = "unknown"


class NTPSource(BaseModel):
    """Normalized data for a single NTP source (server or peer)."""

    model_config = ConfigDict(frozen=True)

    address: str = Field(..., description="IP address or hostname of the source")
    hostname: str | None = Field(None, description="Resolved hostname (reverse DNS) of the address")
    status_page_url: str | None = Field(None, description="URL of the status page for this source if reachable")
    mode: SourceMode = Field(..., description="Whether this is a server, peer, or local clock")
    state: SourceState = Field(..., description="Current selection state")
    stratum: int = Field(..., ge=0, le=16, description="Stratum level of the source (0-16)")
    poll_interval_sec: int = Field(..., description="Polling interval in seconds")
    reachability: int = Field(..., description="Reachability register (typically octal 377 when fully reachable)")
    last_rx_sec: float = Field(..., description="Time since last good sample was received, in seconds")
    offset_sec: float = Field(..., description="Estimated offset from the local clock in seconds")
    # Using `None` as missing data for these since unprivileged `chronyc` cannot fetch them
    delay_sec: float | None = Field(None, description="Network round-trip delay in seconds")
    dispersion_sec: float | None = Field(None, description="Dispersion of the measurement in seconds")


class NTPTracking(BaseModel):
    """Normalized overall synchronization performance metrics."""

    model_config = ConfigDict(frozen=True)

    reference_id: str = Field(..., description="Reference ID currently synchronized to (e.g. an IP or name)")
    stratum: int = Field(..., ge=0, le=16, description="Stratum of this host")
    system_time_offset_sec: float = Field(..., description="Offset between system clock and NTP time")
    last_offset_sec: float = Field(..., description="Estimated local offset on the last clock update")
    rms_offset_sec: float = Field(..., description="Long-term average of the offset value")
    frequency_ppm: float = Field(..., description="Rate by which the system clock would be wrong if uncorrected (ppm)")
    root_delay_sec: float = Field(..., description="Total network path delay to the stratum-1 computer")
    root_dispersion_sec: float = Field(..., description="Total dispersion accumulated to the stratum-1 computer")
    update_interval_sec: float = Field(..., description="Interval between the last two clock updates")
    leap_status: str = Field(..., description="Current leap status (e.g., Normal, Insert second)")


class NTPDaemonStatus(BaseModel):
    """Complete snapshot of the NTP daemon's state, tracking, and sources."""

    model_config = ConfigDict(frozen=True)

    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC), description="When this data was collected")
    is_running: bool = Field(..., description="Whether the daemon was accessible during collection")
    daemon_name: str = Field(..., description="Name of the backend daemon (e.g., chrony, ntpd)")

    # Optional because if the daemon is down, we have no tracking or sources,
    # but we still return a response indicating it is down/offline.
    tracking: NTPTracking | None = None
    sources: list[NTPSource] = Field(default_factory=list)
