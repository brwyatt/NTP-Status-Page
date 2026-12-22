import asyncio
import logging

from ntp_status_page.backends.abc import NTPBackend
from ntp_status_page.models.ntp import (
    NTPDaemonStatus,
    NTPSource,
    NTPTracking,
    SourceMode,
    SourceState,
)

logger = logging.getLogger(__name__)

# Mappings from chronyc's character modes/states
MODE_MAP = {
    "^": SourceMode.SERVER,
    "=": SourceMode.PEER,
    "#": SourceMode.LOCAL,
}

STATE_MAP = {
    "*": SourceState.SELECTED,
    "+": SourceState.CANDIDATE,
    "-": SourceState.UNSELECTED,
    "x": SourceState.FALSETICKER,
    "~": SourceState.VARIABLE,
    "?": SourceState.UNREACHABLE,
}


class ChronyBackend(NTPBackend):
    """NTP backend implementation for Chrony."""

    def __init__(self, use_sudo: bool = False, timeout: float = 2.0):
        self.use_sudo = use_sudo
        self.timeout = timeout
        self.executable = "chronyc"

    async def _run_chronyc(self, command: str) -> tuple[bool, str]:
        """Runs chronyc in CSV format for a given command. Returns (success, output)."""
        args = ["-n", "-c", command]
        if self.use_sudo:
            args = ["sudo", self.executable] + args
        else:
            args = [self.executable] + args

        try:
            # We never use shell=True, and arguments are fixed/internal strings.
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=self.timeout)

            if proc.returncode != 0:
                logger.debug(f"chronyc {command} failed with code {proc.returncode}: {stderr.decode().strip()}")
                return False, stderr.decode().strip()

            return True, stdout.decode().strip()

        except TimeoutError:
            logger.warning(f"chronyc {command} timed out after {self.timeout}s")
            return False, "Timeout"
        except Exception as e:
            logger.error(f"Error running chronyc {command}: {e}")
            return False, str(e)

    def _parse_tracking(self, output: str) -> NTPTracking | None:
        if not output:
            return None

        try:
            parts = output.split(",")
            if len(parts) < 13:
                return None

            return NTPTracking(
                reference_id=parts[0],
                stratum=int(parts[2]),
                system_time_offset_sec=float(parts[4]),
                last_offset_sec=float(parts[5]),
                rms_offset_sec=float(parts[6]),
                frequency_ppm=float(parts[7]),
                root_delay_sec=float(parts[10]),
                root_dispersion_sec=float(parts[11]),
                update_interval_sec=float(parts[12]),
                leap_status=parts[13] if len(parts) > 13 else "Unknown",
            )
        except (ValueError, IndexError) as e:
            logger.error(f"Failed to parse chronyc tracking output: {e}")
            return None

    def _parse_sources(self, output: str) -> dict[str, NTPSource]:
        sources = {}
        if not output:
            return sources

        for line in output.splitlines():
            try:
                parts = line.split(",")
                if len(parts) < 10:
                    continue

                mode_char = parts[0]
                state_char = parts[1]
                address = parts[2]

                # In chronyc -c sources: Mode, State, Address, Stratum, Poll, Reach, LastRx, Last sample, Offset bounds
                raw_state = STATE_MAP.get(state_char, SourceState.UNKNOWN)
                reachability = int(parts[5])

                # '?' state in chrony can mean unreachable or unselectable (e.g. noselect or invalid)
                if raw_state == SourceState.UNREACHABLE and reachability > 0:
                    raw_state = SourceState.INVALID

                sources[address] = NTPSource(
                    address=address,
                    mode=MODE_MAP.get(mode_char, SourceMode.UNKNOWN),
                    state=raw_state,
                    stratum=int(parts[3]),
                    poll_interval_sec=2 ** int(parts[4]),  # Poll is log2
                    reachability=reachability,  # Typically 377
                    last_rx_sec=float(parts[6]),
                    offset_sec=float(parts[7]),
                    delay_sec=None,  # Not available in sources
                    dispersion_sec=None,  # Not available in sources
                )
            except (ValueError, IndexError) as e:
                logger.error(f"Failed to parse chronyc source line '{line}': {e}")

        return sources

    async def poll_status(self) -> NTPDaemonStatus:
        """Polls chrony for tracking and sources data."""
        # Execute basic unprivileged commands concurrently
        tracking_task = self._run_chronyc("tracking")
        sources_task = self._run_chronyc("sources")

        results = await asyncio.gather(tracking_task, sources_task)

        track_success, track_out = results[0]
        src_success, src_out = results[1]

        # If both fail, daemon is probably down or inaccessible
        if not track_success and not src_success:
            return NTPDaemonStatus(is_running=False, daemon_name="chrony")

        tracking_info = self._parse_tracking(track_out) if track_success else None
        sources_map = self._parse_sources(src_out) if src_success else {}

        return NTPDaemonStatus(
            is_running=True, daemon_name="chrony", tracking=tracking_info, sources=list(sources_map.values())
        )
