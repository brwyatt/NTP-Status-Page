from datetime import UTC, datetime

from ntp_status_page.models.api import CurrentStatusResponse, HistoryResponse, HostInfo
from ntp_status_page.models.ntp import NTPDaemonStatus


def test_host_info():
    info = HostInfo(hostname="ntp01", server_ip="1.2.3.4")
    assert info.hostname == "ntp01"
    assert info.server_ip == "1.2.3.4"


def test_responses():
    host = HostInfo(hostname="ntp01")
    status = NTPDaemonStatus(
        timestamp=datetime.now(UTC), is_running=True, daemon_name="mock", tracking=None, sources=[]
    )

    current = CurrentStatusResponse(host=host, status=status)
    assert current.host.hostname == "ntp01"
    assert current.status is not None
    assert current.status.daemon_name == "mock"

    history = HistoryResponse(host=host, history=[status])
    assert len(history.history) == 1
