import asyncio
import logging
import socket

import psutil

logger = logging.getLogger(__name__)


class IPResolver:
    def __init__(self):
        self._cache: dict[str, str] = {}
        # We can map standard localhost IPs quickly
        self._cache["127.0.0.1"] = "localhost"
        self._cache["::1"] = "localhost"

    async def resolve_ip(self, ip: str) -> str:
        """Resolve an IP to a hostname, using an in-memory cache."""
        if ip in self._cache:
            return self._cache[ip]

        # Run socket.gethostbyaddr in a thread pool to avoid blocking the event loop
        loop = asyncio.get_running_loop()
        try:
            hostname, _, _ = await loop.run_in_executor(None, socket.gethostbyaddr, ip)
            self._cache[ip] = hostname
            return hostname
        except Exception as e:
            logger.debug(f"Failed to resolve IP {ip}: {e}")
            self._cache[ip] = ip  # Fallback to the IP itself
            return ip


resolver = IPResolver()


async def get_listening_ips(resolver: IPResolver, port: int = 123) -> list[dict]:
    listening_on_port = set()
    try:
        for conn in psutil.net_connections(kind="udp"):
            if conn.laddr.port == port:
                listening_on_port.add(conn.laddr.ip)
    except (psutil.AccessDenied, PermissionError):
        pass

    all_ipv4 = "0.0.0.0" in listening_on_port
    all_ipv6 = "::" in listening_on_port

    # If we couldn't read net_connections or it's not running here yet, fallback to all non-loopback
    # Just kidding, the prompt specifically said "better if we can restrict it to IPs that are listening on :123"
    # But if psutil is denied, we should probably fall back to all assigned non-loopback IPs so we show something.
    fallback_to_all = len(listening_on_port) == 0

    assigned_ips = set()
    for iface, addrs in psutil.net_if_addrs().items():
        if iface == "lo":
            continue
        for addr in addrs:
            if addr.family == socket.AF_INET:
                if fallback_to_all or all_ipv4 or addr.address in listening_on_port:
                    assigned_ips.add(addr.address)
            elif addr.family == socket.AF_INET6:
                # ignore link-local
                if addr.address.startswith("fe80:"):
                    continue
                if fallback_to_all or all_ipv6 or addr.address in listening_on_port:
                    assigned_ips.add(addr.address)

    results = []
    for ip in sorted(assigned_ips):
        rdns = await resolver.resolve_ip(ip)
        results.append({"ip": ip, "rdns": rdns})

    return results
