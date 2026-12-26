import asyncio
import logging
from datetime import UTC, datetime

from ntp_status_page.api.ip_resolver import resolver
from ntp_status_page.backends.abc import NTPBackend
from ntp_status_page.collector.health import detector
from ntp_status_page.collector.storage import MemoryStorage, StorageBackend
from ntp_status_page.models.ntp import NTPDaemonStatus

logger = logging.getLogger(__name__)


class NTPCollector:
    """
    Background poller and in-memory ring buffer for NTP daemon status.
    Serves data to API/Web endpoints without directly invoking the backend on each request.
    """

    def __init__(
        self,
        backend: NTPBackend,
        poll_interval_sec: int = 10,
        history_minutes: int = 60,
        storage_backend: StorageBackend | None = None,
    ):
        self.backend = backend
        self.poll_interval_sec = poll_interval_sec

        max_items = (history_minutes * 60) // max(1, poll_interval_sec)
        if storage_backend is None:
            self.storage = MemoryStorage(max_items=max_items)
        else:
            self.storage = storage_backend

        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()

    async def start(self) -> None:
        """Start the background polling task."""
        if self._task is not None:
            logger.warning("Collector is already running.")
            return

        self._stop_event.clear()
        self._task = asyncio.create_task(self._poll_loop())
        logger.info(f"Started background NTP collector (interval={self.poll_interval_sec}s).")

    async def stop(self) -> None:
        """Stop the background polling task."""
        if self._task is None:
            return

        logger.info("Stopping background NTP collector...")
        self._stop_event.set()

        try:
            # Wait for the task to finish gracefully
            await asyncio.wait_for(self._task, timeout=5.0)
        except (TimeoutError, asyncio.CancelledError):
            self._task.cancel()

        self._task = None
        logger.info("Background NTP collector stopped.")

    async def _poll_loop(self) -> None:
        """Internal loop to periodically poll the backend and update the ring buffer."""
        while not self._stop_event.is_set():
            try:
                status = await self.backend.poll_status()

                if status and status.sources:
                    new_sources = []
                    for source in status.sources:
                        hostname = await resolver.resolve_ip(source.address)
                        status_page_url = await detector.get_status_page_url(source.address)
                        new_sources.append(
                            source.model_copy(
                                update={
                                    "hostname": hostname if hostname != source.address else None,
                                    "status_page_url": status_page_url,
                                }
                            )
                        )
                    status = status.model_copy(update={"sources": new_sources})

                self.storage.append(status)
                self.storage.prune()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error polling NTP backend: {e}", exc_info=True)
                # Store a missed/error marker gracefully
                error_status = NTPDaemonStatus(
                    timestamp=datetime.now(UTC),
                    is_running=False,
                    daemon_name="unknown",
                    tracking=None,
                    sources=[],
                )
                self.storage.append(error_status)
                self.storage.prune()

            # Wait for the next interval, breaking early if stopped
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.poll_interval_sec)
            except TimeoutError:
                # Normal behavior: timeout means we should poll again
                pass

    def get_current(self) -> NTPDaemonStatus | None:
        """Get the most recent status, or None if no data has been collected yet."""
        return self.storage.get_current()

    def get_history(self) -> list[NTPDaemonStatus]:
        """Get the full history buffer as a list."""
        return self.storage.get_history()
