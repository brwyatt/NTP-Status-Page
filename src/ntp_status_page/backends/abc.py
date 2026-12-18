from abc import ABC, abstractmethod

from ntp_status_page.models.ntp import NTPDaemonStatus


class NTPBackend(ABC):
    """Abstract Base Class for an NTP daemon polling backend."""

    @abstractmethod
    async def poll_status(self) -> NTPDaemonStatus:
        """
        Polls the underlying NTP daemon and returns a normalized snapshot of its current state.

        Must never block the event loop.
        Must handle its own timeouts gracefully and return a snapshot with is_running=False if
        the daemon cannot be reached or the command times out.
        """
        pass
