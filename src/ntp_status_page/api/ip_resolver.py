import asyncio
import logging
import socket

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
