import pytest

from core.models import (
    DeviceConfig,
    DeviceType,
    WirelessTechnology,
    Packet,
    PacketType,
    Connection,
)


@pytest.fixture
def sample_sensor_config() -> DeviceConfig:
    dev = DeviceConfig(
        id="sensor01",
        name="Sensor 01",
        device_type=DeviceType.SENSOR,
        technology=WirelessTechnology.LORA,
        x=0,
        y=0,
    )
    dev.apply_profile("SX1276 (LoRa)")
    dev.packet_size_bytes = 50
    dev.packet_interval_sec = 60.0
    return dev


@pytest.fixture
def sample_gateway_config() -> DeviceConfig:
    dev = DeviceConfig(
        id="gw01",
        name="Gateway 01",
        device_type=DeviceType.GATEWAY,
        technology=WirelessTechnology.LORAWAN,
        x=400,
        y=0,
    )
    dev.apply_profile("SX1301 (LoRa Gateway)")
    return dev


@pytest.fixture
def sample_packet(sample_sensor_config: DeviceConfig) -> Packet:
    return Packet(
        id="pkt001",
        source_id=sample_sensor_config.id,
        destination_id="gw01",
        packet_type=PacketType.DATA,
        size_bytes=50,
        frequency_mhz=sample_sensor_config.frequency_mhz,
        tx_power_dbm=sample_sensor_config.tx_power_dbm,
        spreading_factor=sample_sensor_config.spreading_factor,
        bandwidth_khz=sample_sensor_config.bandwidth_khz,
        coding_rate=sample_sensor_config.coding_rate,
        timestamp_ms=1000.0,
        airtime_ms=41.2,
        rssi_dbm=-86.0,
        snr_db=10.0,
    )


@pytest.fixture
def sample_connection(sample_sensor_config: DeviceConfig, sample_gateway_config: DeviceConfig) -> Connection:
    return Connection(
        id="conn01",
        device_a_id=sample_sensor_config.id,
        device_b_id=sample_gateway_config.id,
        distance_m=400.0,
    )
