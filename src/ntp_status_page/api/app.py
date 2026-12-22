import ipaddress
import socket
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles

from ntp_status_page.api.ip_resolver import get_listening_ips, resolver
from ntp_status_page.backends.chrony import ChronyBackend
from ntp_status_page.collector.poller import NTPCollector
from ntp_status_page.models.api import (
    CurrentStatusResponse,
    HistoryResponse,
    HostInfo,
    TimeResponse,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[dict[str, object], None]:
    """Manage the lifecycle of the NTP collector."""
    # Discover local host information using FQDN for precise VIP matching
    hostname = socket.getfqdn()
    host_info = HostInfo(hostname=hostname)

    # Initialize the backend and collector
    # In the future, this can be configured via environment variables
    backend = ChronyBackend()
    # Defaulting to 10 seconds interval, 60 minutes history for now
    collector = NTPCollector(backend, poll_interval_sec=10, history_minutes=60)

    # Start background polling
    await collector.start()

    yield {
        "collector": collector,
        "host_info": host_info,
    }

    # Stop background polling on shutdown
    await collector.stop()


def get_collector(request: Request) -> NTPCollector:
    """Dependency to get the active NTPCollector from app state."""
    return request.state.collector


async def get_host_info(request: Request) -> HostInfo:
    """Dependency to get the application's HostInfo enriched with IP info."""
    base_info: HostInfo = request.state.host_info

    server_tuple = request.scope.get("server")
    server_ip = None
    if server_tuple:
        server_ip = server_tuple[0]

    x_server_ip = request.headers.get("x-server-ip")
    if x_server_ip:
        server_ip = x_server_ip
    elif server_ip in ("127.0.0.1", "::1", "localhost"):
        # We are likely behind a proxy (like Nginx)
        # Nginx is configured to set the 'Host' header to $http_host (the VIP or hostname the client requested)
        # We could also use X-Forwarded-Host if configured, but let's try 'Host' first.
        proxy_host = request.headers.get("Host")

        if proxy_host:
            # Strip port if present
            proxy_host = proxy_host.split(":")[0]
            # Try to resolve it to an IP to replace 127.0.0.1
            try:
                resolved_ip = socket.gethostbyname(proxy_host)
                server_ip = resolved_ip
            except Exception:
                pass

    server_name = request.headers.get("x-forwarded-host") or request.headers.get("host")
    if server_name:
        server_name = server_name.split(":")[0]

    listening_ips = await get_listening_ips(resolver)

    is_vip = None

    if server_name and server_ip and server_ip != "testserver":
        # Check against listening IPs that have VIP indicators in their names or reverse DNS.
        # But first, check if it's explicitly not a VIP:
        if server_name == "localhost" or server_ip == "127.0.0.1":
            is_vip = False
        else:
            try:
                ipaddress.ip_address(server_name)
                # Client accessed via IP. Is this IP one of our known listener VIPs?
                is_vip = False
                for assignment in listening_ips:
                    if assignment["ip"] == server_ip and assignment["rdns"] and "vip" in assignment["rdns"].lower():
                        is_vip = True
                        break
            except ValueError:
                # Accessed via hostname. Does the hostname look like a VIP or match a VIP listener?
                is_vip = server_name.split(".")[0].lower() != base_info.hostname.split(".")[0].lower()
                if not is_vip:
                    # Fallback check against listeners
                    for assignment in listening_ips:
                        if assignment["ip"] == server_ip and assignment["rdns"] and "vip" in assignment["rdns"].lower():
                            is_vip = True
                            break

    return HostInfo(
        hostname=base_info.hostname,
        server_ip=server_ip,
        server_name=server_name,
        is_vip=is_vip,
        listening_ips=listening_ips,
    )


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="NTP Status Page API",
        description="Monitoring API for NTP Server Status",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.get("/api/v1/status", response_model=CurrentStatusResponse)
    async def get_current_status(
        collector: NTPCollector = Depends(get_collector),
        host_info: HostInfo = Depends(get_host_info),
    ) -> CurrentStatusResponse:
        """Get the most recent NTP status and host information."""
        status = collector.get_current()
        return CurrentStatusResponse(host=host_info, status=status)

    @app.get("/api/v1/history", response_model=HistoryResponse)
    async def get_history(
        collector: NTPCollector = Depends(get_collector),
        host_info: HostInfo = Depends(get_host_info),
    ) -> HistoryResponse:
        """Get the historical buffer of NTP statuses."""
        history = collector.get_history()
        return HistoryResponse(host=host_info, history=history)

    @app.get("/api/v1/time", response_model=TimeResponse)
    async def get_server_time(
        host_info: HostInfo = Depends(get_host_info),
    ) -> TimeResponse:
        """Get the current time from the server for wall clock display."""
        now = datetime.now(UTC)
        return TimeResponse(
            host=host_info,
            time_seconds=now.timestamp(),
            time_iso=now.isoformat(),
        )

    # Mount static files for the frontend
    import os

    static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")

    return app


app = create_app()
