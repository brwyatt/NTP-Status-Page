import socket
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import Depends, FastAPI, Request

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
    # Discover local host information
    hostname = socket.gethostname()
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


def get_host_info(request: Request) -> HostInfo:
    """Dependency to get the application's HostInfo from app state."""
    return request.state.host_info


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

    return app


app = create_app()
