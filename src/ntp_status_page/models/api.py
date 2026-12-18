from pydantic import BaseModel

from .ntp import NTPDaemonStatus


class HostInfo(BaseModel):
    """Information about the host serving the NTP status request."""

    hostname: str
    server_ip: str | None = None


class CurrentStatusResponse(BaseModel):
    """API response for the current NTP status."""

    host: HostInfo
    status: NTPDaemonStatus | None


class HistoryResponse(BaseModel):
    """API response for the historical NTP status buffer."""

    host: HostInfo
    history: list[NTPDaemonStatus]
