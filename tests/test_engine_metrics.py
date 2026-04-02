import pytest

from core.engine import SimulationEngine
from core.models import (
    DeviceConfig,
    DeviceType,
    EventType,
    Packet,
    PacketType,
    SimulationEvent,
    WirelessTechnology,
)


def _mk_device(device_id: str, device_type: DeviceType, x: float = 0.0) -> DeviceConfig:
    return DeviceConfig(
        id=device_id,
        name=device_id,
        device_type=device_type,
        technology=WirelessTechnology.LORA,
        x=x,
        y=0.0,
    )


def _mk_packet(pkt_id: str, source: str, ts_ms: float = 0.0) -> Packet:
    return Packet(
        id=pkt_id,
        source_id=source,
        destination_id="",
        packet_type=PacketType.DATA,
        size_bytes=20,
        frequency_mhz=868.0,
        tx_power_dbm=14.0,
        spreading_factor=7,
        bandwidth_khz=125.0,
        coding_rate="4/5",
        timestamp_ms=ts_ms,
        airtime_ms=50.0,
        rssi_dbm=-90.0,
        snr_db=8.0,
    )


def test_rx_end_relay_is_not_counted_as_delivery():
    engine = SimulationEngine()
    sensor = _mk_device("sensor", DeviceType.SENSOR)
    relay = _mk_device("relay", DeviceType.RELAY, x=100.0)
    gateway = _mk_device("gw", DeviceType.GATEWAY, x=300.0)
    engine.devices = {sensor.id: sensor, relay.id: relay, gateway.id: gateway}

    pkt = _mk_packet("pkt-relay", source=sensor.id, ts_ms=10.0)
    event = SimulationEvent(
        time_ms=60.0,
        event_type=EventType.RX_END,
        device_id=relay.id,
        packet=pkt,
    )

    engine._handle_rx_end(event)

    assert engine.metrics.total_radio_receptions == 1
    assert engine.metrics.packets_relayed == 1
    assert engine.metrics.packets_delivered == 0
    assert engine.metrics.total_packets_received == 0


def test_rx_end_gateway_counts_single_end_to_end_delivery():
    engine = SimulationEngine()
    sensor = _mk_device("sensor", DeviceType.SENSOR)
    gateway = _mk_device("gw", DeviceType.GATEWAY, x=300.0)
    engine.devices = {sensor.id: sensor, gateway.id: gateway}

    pkt = _mk_packet("pkt-delivery", source=sensor.id, ts_ms=20.0)
    event = SimulationEvent(
        time_ms=80.0,
        event_type=EventType.RX_END,
        device_id=gateway.id,
        packet=pkt,
    )

    engine._handle_rx_end(event)
    # Duplicate receive callback for same packet ID must not double count.
    engine._handle_rx_end(event)

    assert engine.metrics.total_radio_receptions == 2
    assert engine.metrics.packets_delivered == 1
    assert engine.metrics.total_packets_received == 1
    assert gateway.packets_received == 1


def test_metric_collect_uses_originated_denominator_with_cap():
    engine = SimulationEngine()
    engine.metrics.packets_originated = 2
    engine.metrics.packets_delivered = 3
    engine.metrics.total_packets_collided = 0
    engine.metrics.total_packets_lost = 0

    event = SimulationEvent(
        time_ms=1000.0,
        event_type=EventType.METRIC_COLLECT,
        device_id="__system__",
    )
    engine._handle_metric_collect(event)

    assert engine.metrics.packet_delivery_ratio == pytest.approx(1.0, abs=1e-12)
    assert engine.metrics.total_packets_sent == 2
    assert engine.metrics.total_packets_received == 3