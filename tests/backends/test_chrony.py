import pytest

from ntp_status_page.backends.chrony import ChronyBackend
from ntp_status_page.models.ntp import SourceMode, SourceState


@pytest.fixture
def backend():
    return ChronyBackend()


def test_parse_tracking(backend):
    output = "AC111E0F,172.17.30.15,2,1797535872.267334999,-0.004921392,0.004224796,0.003111502,-109.510,173.606,9.658,0.015625026,0.019418243,16.0,Normal"  # noqa: E501
    tracking = backend._parse_tracking(output)

    assert tracking is not None
    assert tracking.reference_id == "AC111E0F"
    assert tracking.stratum == 2
    assert tracking.system_time_offset_sec == -0.004921392
    assert tracking.last_offset_sec == 0.004224796
    assert tracking.rms_offset_sec == 0.003111502
    assert tracking.frequency_ppm == -109.510
    assert tracking.root_delay_sec == 0.015625026
    assert tracking.root_dispersion_sec == 0.019418243
    assert tracking.update_interval_sec == 16.0
    assert tracking.leap_status == "Normal"


def test_parse_sources(backend):
    output = "^,-,99.28.14.242,1,10,377,864,-0.036128189,0.005348261,0.024269413\n^,*,192.168.1.1,2,6,377,10,0.001,0.002,0.003"  # noqa: E501
    sources = backend._parse_sources(output)

    assert len(sources) == 2

    s1 = sources["99.28.14.242"]
    assert s1.address == "99.28.14.242"
    assert s1.mode == SourceMode.SERVER
    assert s1.state == SourceState.UNSELECTED
    assert s1.stratum == 1
    assert s1.poll_interval_sec == 1024  # 2^10
    assert s1.reachability == 377
    assert s1.last_rx_sec == 864.0
    assert s1.offset_sec == -0.036128189

    s2 = sources["192.168.1.1"]
    assert s2.mode == SourceMode.SERVER
    assert s2.state == SourceState.SYSTEM_PEER
    assert s2.poll_interval_sec == 64
