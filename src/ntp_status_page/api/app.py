import socket
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import httpx2
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from ntp_status_page.api.ip_resolver import get_listening_ips, resolver
from ntp_status_page.backends.chrony import ChronyBackend
from ntp_status_page.collector.health import detector
from ntp_status_page.collector.poller import NTPCollector
from ntp_status_page.collector.storage import MemoryStorage, SqliteStorage
from ntp_status_page.config import settings
from ntp_status_page.models.api import (
    CurrentStatusResponse,
    HistoryResponse,
    HostInfo,
    TimeResponse,
)
from ntp_status_page.models.ntp import SourceMode


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[dict[str, object], None]:
    """Manage the lifecycle of the NTP collector."""
    # Discover local host information using FQDN for precise VIP matching
    hostname = socket.getfqdn()
    host_info = HostInfo(hostname=hostname)

    # Initialize the backend and collector
    if settings.backend == "chrony":
        backend = ChronyBackend(use_sudo=settings.chrony_use_sudo, timeout=settings.chrony_timeout)
    else:
        raise ValueError(f"Unsupported backend: {settings.backend}")

    max_items = (settings.history_minutes * 60) // max(1, settings.poll_interval_sec)
    if settings.storage_type == "sqlite":
        storage_backend = SqliteStorage(db_path=settings.storage_path, max_items=max_items)
    else:
        storage_backend = MemoryStorage(max_items=max_items)

    collector = NTPCollector(
        backend,
        poll_interval_sec=settings.poll_interval_sec,
        history_minutes=settings.history_minutes,
        storage_backend=storage_backend,
    )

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

    base_host = base_info.hostname.split(".")[0].lower()

    for assignment in listening_ips:
        if assignment["rdns"]:
            rdns_host = assignment["rdns"].split(".")[0].lower()
            if rdns_host != base_host:
                assignment["is_vip"] = True

    is_vip = None

    if server_ip and server_ip != "testserver" and server_ip not in ("127.0.0.1", "::1", "localhost"):
        is_vip = False
        for assignment in listening_ips:
            if assignment["ip"] == server_ip:
                is_vip = assignment.get("is_vip", False)
                break

    # If accessed via VIP, the local tile should still use the host's actual IP
    if listening_ips:
        non_vips = [addr for addr in listening_ips if not addr.get("is_vip")]
        if non_vips:
            server_ip = non_vips[0]["ip"]
        else:
            server_ip = listening_ips[0]["ip"]

    return HostInfo(
        hostname=base_info.hostname,
        server_ip=server_ip,
        server_name=server_name,
        is_vip=is_vip,
        listening_ips=listening_ips,
    )


def verify_cluster_node_access(ip: str, collector: NTPCollector, host_info: HostInfo = None) -> None:
    """Verify that an IP is either an explicitly configured cluster node or a current chrony source.
    Raises an HTTPException if access is denied."""
    status = collector.get_current()
    if not status:
        raise HTTPException(status_code=503, detail="NTP status not available")

    # SSRF protection: allow queries to configured cluster nodes OR current sources
    is_known = ip in settings.cluster_nodes or any(s.address == ip for s in status.sources)

    # Allow explicitly accessing the self node
    if host_info and ip == host_info.server_ip:
        is_known = True

    if not is_known:
        raise HTTPException(status_code=403, detail="IP not recognized as a cluster node or source")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="NTP Status Page API",
        description="Monitoring API for NTP Server Status",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.get("/api/v1/listeners", response_model=HostInfo)
    async def get_listeners(
        host_info: HostInfo = Depends(get_host_info),
    ) -> HostInfo:
        """Lightweight endpoint returning just the host and listener info."""
        return host_info

    async def fetch_from_node(ip: str, path: str):
        hostname = await resolver.resolve_ip(ip)
        urls_to_try = []
        if hostname != ip:
            urls_to_try.append((f"https://{hostname}{path}", True))

        urls_to_try.append((f"http://{ip}{path}", False))
        urls_to_try.append((f"http://{ip}:8000{path}", False))

        last_err = None
        for url, verify in urls_to_try:
            try:
                async with httpx2.AsyncClient(timeout=2.0, verify=verify) as client:
                    resp = await client.get(url)
                    resp.raise_for_status()
                    return resp.json()
            except httpx2.HTTPError as err:
                last_err = err
                continue

        raise HTTPException(status_code=502, detail="Failed to fetch from source") from last_err

    @app.get("/api/v1/cluster/nodes/{ip}/listeners", response_model=HostInfo)
    async def get_cluster_node_listeners(
        ip: str,
        collector: NTPCollector = Depends(get_collector),
        host_info: HostInfo = Depends(get_host_info),
    ) -> HostInfo:
        """Proxy to fetch listener info from a recognized cluster node or chrony source."""
        verify_cluster_node_access(ip, collector, host_info)
        return await fetch_from_node(ip, "/api/v1/listeners")

    @app.get("/api/v1/cluster/nodes")
    async def list_cluster_nodes(
        request: Request, collector: NTPCollector = Depends(get_collector), host_info: HostInfo = Depends(get_host_info)
    ) -> list[dict]:
        """List all known cluster nodes (configured + discovered sources)."""
        status = collector.get_current()
        nodes = set(settings.cluster_nodes)

        # Add local node explicitly
        try:
            if host_info.server_ip:
                nodes.add(host_info.server_ip)
            else:
                local_host = socket.gethostname()
                local_ip = socket.gethostbyname(local_host)
                if local_ip != "127.0.0.1":
                    nodes.add(local_ip)
        except Exception:
            pass

        if status:
            for s in status.sources:
                if s.mode == SourceMode.PEER:
                    nodes.add(s.address)

        # Resolve names for them
        result = []
        for ip in nodes:
            hostname = await resolver.resolve_ip(ip)
            status_page_url = await detector.get_status_page_url(ip)
            result.append(
                {"ip": ip, "hostname": hostname if hostname != ip else None, "status_page_url": status_page_url}
            )

        return result

    @app.get("/api/v1/cluster/nodes/{ip}/status")
    async def get_cluster_node_status(
        ip: str,
        collector: NTPCollector = Depends(get_collector),
        host_info: HostInfo = Depends(get_host_info),
    ):
        """Proxy to fetch status from a recognized cluster node or chrony source."""
        verify_cluster_node_access(ip, collector, host_info)
        if ip == host_info.server_ip:
            return {"host": host_info.model_dump(), "status": collector.get_current()}
        return await fetch_from_node(ip, "/api/v1/status")

    @app.get("/api/v1/cluster/nodes/{ip}/history")
    async def get_cluster_node_history(
        ip: str,
        collector: NTPCollector = Depends(get_collector),
        host_info: HostInfo = Depends(get_host_info),
    ):
        """Proxy to fetch history from a recognized cluster node or chrony source."""
        verify_cluster_node_access(ip, collector, host_info)
        if ip == host_info.server_ip:
            return {"host": host_info.model_dump(), "history": collector.get_history()}
        return await fetch_from_node(ip, "/api/v1/history")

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
