import asyncio
import logging
import time

import httpx2

from ntp_status_page.api.ip_resolver import resolver

logger = logging.getLogger(__name__)


class StatusPageDetector:
    def __init__(self):
        # cache stores tuples of (url | None, expires_at)
        self._cache: dict[str, tuple[str | None, float]] = {}
        self._inflight: set[str] = set()

    async def get_status_page_url(self, ip: str) -> str | None:
        now = time.time()
        if ip in self._cache:
            val, expires = self._cache[ip]
            if now < expires:
                return val
            # If expired, we can return the old value while checking in the background
            if ip not in self._inflight:
                self._inflight.add(ip)
                asyncio.create_task(self._check_ip(ip))
            return val

        if ip not in self._inflight:
            self._inflight.add(ip)
            asyncio.create_task(self._check_ip(ip))

        return None

    async def _check_ip(self, ip: str) -> None:
        try:
            hostname = await resolver.resolve_ip(ip)

            urls_to_try = []
            if hostname != ip:
                urls_to_try.append((f"https://{hostname}", True))

            urls_to_try.append((f"http://{ip}", False))
            urls_to_try.append((f"http://{ip}:8000", False))

            for base_url, verify in urls_to_try:
                try:
                    async with httpx2.AsyncClient(timeout=2.0, verify=verify) as client:
                        resp = await client.get(f"{base_url}/api/v1/listeners")
                        if resp.status_code == 200:
                            self._cache[ip] = (base_url, time.time() + 300)  # Cache success for 5 mins
                            return
                except Exception:
                    continue

            # If all fail, cache failure for 2 minutes to avoid spamming
            self._cache[ip] = (None, time.time() + 120)
        finally:
            self._inflight.remove(ip)


detector = StatusPageDetector()
