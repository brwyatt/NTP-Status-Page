from pydantic import BaseModel

from .ntp import NTPDaemonStatus


class IPAssignment(BaseModel):
    """An IP address listening on port 123."""

    ip: str
    rdns: str | None
    is_vip: bool = False


class HostInfo(BaseModel):
    """Information about the host serving the NTP status request."""

    hostname: str
    server_ip: str | None = None
    server_name: str | None = None
    is_vip: bool | None = None
    listening_ips: list[IPAssignment] = []


class CurrentStatusResponse(BaseModel):
    """API response for the current NTP status."""

    host: HostInfo
    status: NTPDaemonStatus | None


class HistoryResponse(BaseModel):
    """API response for the historical NTP status buffer."""

    host: HostInfo
    history: list[NTPDaemonStatus]


class TimeResponse(BaseModel):
    """API response for the server's current time."""

    host: HostInfo
    time_seconds: float
    time_iso: str
