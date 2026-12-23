import asyncio
from datetime import UTC, datetime

import pytest

from ntp_status_page.backends.abc import NTPBackend
from ntp_status_page.collector.poller import NTPCollector
from ntp_status_page.models.ntp import NTPDaemonStatus


class MockBackend(NTPBackend):
    def __init__(self):
        self.should_fail = False
        self.call_count = 0

    async def poll_status(self) -> NTPDaemonStatus:
        self.call_count += 1
        if self.should_fail:
            raise RuntimeError("Backend failure")
        return NTPDaemonStatus(
            timestamp=datetime.now(UTC), is_running=True, daemon_name="mock", tracking=None, sources=[]
        )


@pytest.mark.asyncio
async def test_collector_start_stop():
    backend = MockBackend()
    collector = NTPCollector(backend, poll_interval_sec=1, history_minutes=1)

    assert collector.get_current() is None

    await collector.start()
    await asyncio.sleep(0.1)  # Let it poll once

    current = collector.get_current()
    assert current is not None
    assert current.is_running is True
    assert current.daemon_name == "mock"

    await collector.stop()
    final_call_count = backend.call_count

    await asyncio.sleep(1.5)  # Ensure it doesn't poll again
    assert backend.call_count == final_call_count


@pytest.mark.asyncio
async def test_collector_max_items():
    backend = MockBackend()
    # 1 minute history at 10s interval = 6 items max
    collector = NTPCollector(backend, poll_interval_sec=10, history_minutes=1)
    assert (
        getattr(collector.storage, "history", None) is not None
        and getattr(collector.storage.history, "maxlen", None) == 6
    )

    # Fill the buffer artificially
    for i in range(10):
        collector.storage.history.append(
            NTPDaemonStatus(
                timestamp=datetime.now(UTC),
                is_running=True,
                daemon_name=f"mock_{i}",
                tracking=None,
                sources=[],
            )
        )

    history = collector.get_history()
    assert len(history) == 6
    # The last 6 items should be mock_4 through mock_9
    assert history[0].daemon_name == "mock_4"
    assert history[-1].daemon_name == "mock_9"


@pytest.mark.asyncio
async def test_collector_backend_exception():
    backend = MockBackend()
    backend.should_fail = True
    collector = NTPCollector(backend, poll_interval_sec=1, history_minutes=1)

    await collector.start()
    await asyncio.sleep(0.1)  # Let it poll once

    current = collector.get_current()
    assert current is not None
    assert current.is_running is False  # Marker created on exception
    assert current.daemon_name == "unknown"

    await collector.stop()
