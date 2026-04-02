import pytest

from core.models import Packet, PacketType
from protocols.mac import CollisionEngine


def _pkt(pid: str, freq: float, sf: int, t_ms: float, airtime_ms: float, rssi: float) -> Packet:
    return Packet(
        id=pid,
        source_id=f"src_{pid}",
        destination_id="gw",
        packet_type=PacketType.DATA,
        size_bytes=20,
        frequency_mhz=freq,
        tx_power_dbm=14.0,
        spreading_factor=sf,
        bandwidth_khz=125.0,
        coding_rate="4/5",
        timestamp_ms=t_ms,
        airtime_ms=airtime_ms,
        rssi_dbm=rssi,
    )


def test_no_collision_different_frequency():
    """Packets on separated channels should not collide."""
    eng = CollisionEngine()
    a = _pkt("a", 868.1, 7, 0.0, 100.0, -90.0)
    b = _pkt("b", 869.9, 7, 10.0, 100.0, -90.0)
    res = eng.check_pair_collision(a, b)
    assert res["collided"] is False


def test_no_collision_no_time_overlap():
    """Sequential packets on same channel should not collide."""
    eng = CollisionEngine()
    a = _pkt("a", 868.1, 7, 0.0, 50.0, -90.0)
    b = _pkt("b", 868.1, 7, 60.0, 50.0, -90.0)
    res = eng.check_pair_collision(a, b)
    assert res["collided"] is False


def test_collision_same_freq_same_sf_overlap():
    """Overlapping packets with same SF on same channel collide."""
    eng = CollisionEngine(capture_threshold_db=100.0)
    a = _pkt("a", 868.1, 7, 0.0, 100.0, -90.0)
    b = _pkt("b", 868.1, 7, 20.0, 100.0, -90.0)
    res = eng.check_pair_collision(a, b)
    assert res["collided"] is True


def test_sf_orthogonality():
    """Different spreading factors should be quasi-orthogonal."""
    eng = CollisionEngine()
    a = _pkt("a", 868.1, 7, 0.0, 100.0, -90.0)
    b = _pkt("b", 868.1, 9, 20.0, 100.0, -90.0)
    res = eng.check_pair_collision(a, b)
    assert res["collided"] is False


def test_capture_effect_strong_signal_survives():
    """With RSSI delta above threshold, stronger packet survives."""
    eng = CollisionEngine(capture_threshold_db=6.0)
    a = _pkt("a", 868.1, 7, 0.0, 100.0, -80.0)
    b = _pkt("b", 868.1, 7, 10.0, 100.0, -92.0)
    res = eng.check_pair_collision(a, b)
    assert res["collided"] is True
    assert res["reason"] == "capture_effect"
    assert res["survivor"] == "a"


def test_capture_effect_both_destroyed():
    """With RSSI delta below threshold, both packets are marked collided."""
    eng = CollisionEngine(capture_threshold_db=6.0)
    a = _pkt("a", 868.1, 7, 0.0, 100.0, -88.0)
    b = _pkt("b", 868.1, 7, 10.0, 100.0, -90.0)
    res = eng.check_pair_collision(a, b)
    assert res["collided"] is True
    assert res["reason"] == "collision_both_destroyed"
    assert a.collided is True
    assert b.collided is True
