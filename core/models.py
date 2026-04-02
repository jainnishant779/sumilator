"""
LPSim Core Data Models
======================

Complete data model layer for the LPSim IoT/WSN Network Simulator.
Contains all enumerations, technology specifications, battery profiles,
real device profiles, and dataclasses used throughout the simulator.

This module is the foundation upon which all other simulator components
are built. Every class uses Python 3.9+ type hints and dataclass features.

Author: LPSim Team
Version: 1.0.0
"""

from __future__ import annotations

import uuid
import math
from enum import Enum, auto
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any


# ═══════════════════════════════════════════════════════════════════════
# SECTION 1: ENUMERATIONS
# ═══════════════════════════════════════════════════════════════════════


class DeviceType(Enum):
    """Types of devices that can exist in an IoT/WSN network."""
    SENSOR = auto()
    ACTUATOR = auto()
    GATEWAY = auto()
    RELAY = auto()
    COORDINATOR = auto()
    END_DEVICE = auto()
    CONTROLLER = auto()
    MOBILE_NODE = auto()


class WirelessTechnology(Enum):
    """Supported wireless communication technologies."""
    LORA = auto()
    LORAWAN = auto()
    ZIGBEE = auto()
    BLE = auto()
    BLE_MESH = auto()
    NFC = auto()
    ZWAVE = auto()
    THREAD = auto()
    WIFI_HALOW = auto()
    NB_IOT = auto()
    LTE_M = auto()
    CUSTOM = auto()


class DeviceState(Enum):
    """Operational states a device can be in during simulation."""
    SLEEP = auto()
    IDLE = auto()
    RECEIVING = auto()
    TRANSMITTING = auto()
    PROCESSING = auto()
    OFF = auto()


class PropagationModel(Enum):
    """Radio wave propagation models for path loss calculation."""
    FREE_SPACE = auto()
    LOG_DISTANCE = auto()
    TWO_RAY = auto()
    INDOOR = auto()
    URBAN = auto()
    SUBURBAN = auto()


class MACProtocol(Enum):
    """Medium Access Control protocols for channel access."""
    ALOHA = auto()
    SLOTTED_ALOHA = auto()
    CSMA_CA = auto()
    TDMA = auto()
    CUSTOM = auto()


class RoutingProtocol(Enum):
    """Network-layer routing protocols for multi-hop communication."""
    FLOODING = auto()
    AODV = auto()
    RPL = auto()
    LEACH = auto()
    DSR = auto()
    SHORTEST_PATH = auto()
    ENERGY_AWARE = auto()
    CUSTOM = auto()


class PacketType(Enum):
    """Types of packets that can be transmitted."""
    DATA = auto()
    ACK = auto()
    BEACON = auto()
    CONTROL = auto()
    JOIN_REQUEST = auto()
    JOIN_ACCEPT = auto()
    MAC_COMMAND = auto()


class DeviceClassType(Enum):
    """LoRaWAN device class."""
    CLASS_A = "A"
    CLASS_B = "B"
    CLASS_C = "C"


class ActivationType(Enum):
    """LoRaWAN activation mode."""
    OTAA = "otaa"
    ABP = "abp"


class CrystalType(Enum):
    """Clock source for RX window timing drift."""
    XTAL = "xtal"
    TCXO = "tcxo"


class BuildingMaterial(Enum):
    """Building material for penetration loss modeling."""
    NONE = "none"
    WOOD = "wood"
    GLASS = "glass"
    BRICK = "brick"
    CONCRETE = "concrete"
    REINFORCED_CONCRETE = "reinforced"


class EventType(Enum):
    """Types of events processed by the discrete event simulation engine."""
    TX_START = auto()
    TX_END = auto()
    RX_START = auto()
    RX_END = auto()
    RX1_WINDOW_OPEN = auto()
    RX1_WINDOW_CLOSE = auto()
    RX2_WINDOW_OPEN = auto()
    RX2_WINDOW_CLOSE = auto()
    STATE_CHANGE = auto()
    METRIC_COLLECT = auto()
    COLLISION_CHECK = auto()
    DUTY_CYCLE_RESET = auto()
    NODE_DEATH = auto()
    ROUTE_DISCOVERY = auto()
    MOBILITY_UPDATE = auto()
    SLEEP_WAKE = auto()


# ═══════════════════════════════════════════════════════════════════════
# SECTION 2: TECHNOLOGY SPECIFICATIONS
# Real-world specifications sourced from official datasheets and
# IEEE/LoRa Alliance/Zigbee Alliance/Bluetooth SIG standards.
# ═══════════════════════════════════════════════════════════════════════


TECH_SPECS: Dict[WirelessTechnology, Dict[str, Any]] = {
    WirelessTechnology.LORA: {
        "frequency_mhz": [433.0, 868.0, 915.0],
        "default_frequency": 868.0,
        "tx_power_dbm_range": (-4, 20),
        "default_tx_power": 14.0,
        "bandwidth_khz": [125, 250, 500],
        "default_bandwidth": 125.0,
        "sensitivity_dbm": -137.0,
        "max_range_km": 15.0,
        "data_rate_range": (0.3, 27.0),  # kbps SF12-SF7 at 125kHz
        "modulation": "CSS",  # Chirp Spread Spectrum
        "spreading_factors": [7, 8, 9, 10, 11, 12],
        "coding_rates": ["4/5", "4/6", "4/7", "4/8"],
        "description": "Long Range sub-GHz modulation by Semtech",
    },
    WirelessTechnology.LORAWAN: {
        "frequency_mhz": [433.0, 868.0, 915.0],
        "default_frequency": 868.0,
        "tx_power_dbm_range": (-4, 20),
        "default_tx_power": 14.0,
        "bandwidth_khz": [125, 250, 500],
        "default_bandwidth": 125.0,
        "sensitivity_dbm": -137.0,
        "max_range_km": 15.0,
        "data_rate_range": (0.3, 27.0),
        "modulation": "CSS",
        "spreading_factors": [7, 8, 9, 10, 11, 12],
        "coding_rates": ["4/5", "4/6", "4/7", "4/8"],
        "classes": ["A", "B", "C"],
        "mac_header_bytes": 13,  # MHDR+DevAddr+FCtrl+FCnt+FPort+MIC
        "description": "LoRa Wide Area Network protocol (Class A/B/C)",
    },
    WirelessTechnology.ZIGBEE: {
        "frequency_mhz": [868.0, 915.0, 2400.0],
        "default_frequency": 2400.0,
        "tx_power_dbm_range": (-25, 8),
        "default_tx_power": 0.0,
        "bandwidth_khz": [2000],
        "default_bandwidth": 2000.0,
        "sensitivity_dbm": -100.0,
        "max_range_km": 0.1,  # 100m typical
        "data_rate_range": (20.0, 250.0),
        "modulation": "O-QPSK",  # IEEE 802.15.4
        "description": "IEEE 802.15.4 based mesh networking (Zigbee 3.0)",
    },
    WirelessTechnology.BLE: {
        "frequency_mhz": [2400.0],
        "default_frequency": 2400.0,
        "tx_power_dbm_range": (-20, 10),
        "default_tx_power": 0.0,
        "bandwidth_khz": [1000, 2000],
        "default_bandwidth": 1000.0,
        "sensitivity_dbm": -97.0,
        "max_range_km": 0.1,  # ~100m for BLE 5
        "data_rate_range": (125.0, 2000.0),
        "modulation": "GFSK",  # Gaussian Frequency Shift Keying
        "channels": 40,  # 37 data + 3 advertising
        "description": "Bluetooth Low Energy 5.x",
    },
    WirelessTechnology.BLE_MESH: {
        "frequency_mhz": [2400.0],
        "default_frequency": 2400.0,
        "tx_power_dbm_range": (-20, 10),
        "default_tx_power": 0.0,
        "bandwidth_khz": [1000, 2000],
        "default_bandwidth": 1000.0,
        "sensitivity_dbm": -97.0,
        "max_range_km": 0.1,
        "data_rate_range": (125.0, 2000.0),
        "modulation": "GFSK",
        "description": "Bluetooth Mesh networking over BLE",
    },
    WirelessTechnology.NFC: {
        "frequency_mhz": [13.56],
        "default_frequency": 13.56,
        "tx_power_dbm_range": (-10, 0),
        "default_tx_power": -5.0,
        "bandwidth_khz": [1700],
        "default_bandwidth": 1700.0,
        "sensitivity_dbm": -70.0,
        "max_range_km": 0.0001,  # <10cm
        "data_rate_range": (106.0, 424.0),
        "modulation": "ASK",  # Amplitude Shift Keying
        "description": "Near Field Communication (ISO 14443/18092)",
    },
    WirelessTechnology.ZWAVE: {
        "frequency_mhz": [868.42, 908.42],
        "default_frequency": 868.42,
        "tx_power_dbm_range": (-10, 0),
        "default_tx_power": 0.0,
        "bandwidth_khz": [200],
        "default_bandwidth": 200.0,
        "sensitivity_dbm": -104.0,
        "max_range_km": 0.1,  # ~100m line of sight
        "data_rate_range": (9.6, 100.0),
        "modulation": "FSK",  # Frequency Shift Keying
        "description": "Z-Wave Plus home automation protocol (ITU-T G.9959)",
    },
    WirelessTechnology.THREAD: {
        "frequency_mhz": [2400.0],
        "default_frequency": 2400.0,
        "tx_power_dbm_range": (-25, 8),
        "default_tx_power": 0.0,
        "bandwidth_khz": [2000],
        "default_bandwidth": 2000.0,
        "sensitivity_dbm": -100.0,
        "max_range_km": 0.1,
        "data_rate_range": (250.0, 250.0),
        "modulation": "O-QPSK",  # Same PHY as Zigbee (IEEE 802.15.4)
        "description": "Thread mesh networking over IEEE 802.15.4",
    },
    WirelessTechnology.WIFI_HALOW: {
        "frequency_mhz": [900.0],
        "default_frequency": 900.0,
        "tx_power_dbm_range": (-10, 20),
        "default_tx_power": 10.0,
        "bandwidth_khz": [1000, 2000, 4000, 8000, 16000],
        "default_bandwidth": 2000.0,
        "sensitivity_dbm": -110.0,
        "max_range_km": 1.0,
        "data_rate_range": (150.0, 78000.0),
        "modulation": "OFDM",  # IEEE 802.11ah
        "description": "Wi-Fi HaLow (IEEE 802.11ah) sub-GHz WiFi for IoT",
    },
    WirelessTechnology.NB_IOT: {
        "frequency_mhz": [700.0, 800.0, 850.0, 900.0],
        "default_frequency": 800.0,
        "tx_power_dbm_range": (0, 23),
        "default_tx_power": 20.0,
        "bandwidth_khz": [200],
        "default_bandwidth": 200.0,
        "sensitivity_dbm": -141.0,
        "max_range_km": 35.0,
        "data_rate_range": (20.0, 250.0),
        "modulation": "SC-FDMA/OFDMA",
        "description": "3GPP NB-IoT narrowband cellular IoT",
    },
    WirelessTechnology.LTE_M: {
        "frequency_mhz": [700.0, 800.0, 850.0, 900.0],
        "default_frequency": 800.0,
        "tx_power_dbm_range": (0, 23),
        "default_tx_power": 20.0,
        "bandwidth_khz": [1400],
        "default_bandwidth": 1400.0,
        "sensitivity_dbm": -133.0,
        "max_range_km": 20.0,
        "data_rate_range": (300.0, 1000.0),
        "modulation": "SC-FDMA/OFDMA",
        "description": "3GPP LTE-M Cat-M1 cellular IoT",
    },
    WirelessTechnology.CUSTOM: {
        "frequency_mhz": [433.0, 868.0, 915.0, 2400.0],
        "default_frequency": 868.0,
        "tx_power_dbm_range": (-20, 20),
        "default_tx_power": 0.0,
        "bandwidth_khz": [125, 250, 500, 1000, 2000],
        "default_bandwidth": 125.0,
        "sensitivity_dbm": -100.0,
        "max_range_km": 1.0,
        "data_rate_range": (1.0, 1000.0),
        "modulation": "Custom",
        "description": "User-defined custom wireless technology",
    },
}


# ═══════════════════════════════════════════════════════════════════════
# SECTION 3: BATTERY SPECIFICATIONS
# Real-world battery parameters from manufacturer datasheets.
# Self-discharge rates are typical annual percentages.
# ═══════════════════════════════════════════════════════════════════════


BATTERY_SPECS: Dict[str, Dict[str, Any]] = {
    "AA Alkaline (1.5V 2500mAh)": {
        "voltage": 1.5,
        "capacity_mah": 2500.0,
        "self_discharge_percent_year": 3.0,
    },
    "AAA Alkaline (1.5V 1000mAh)": {
        "voltage": 1.5,
        "capacity_mah": 1000.0,
        "self_discharge_percent_year": 3.0,
    },
    "CR2032 Coin (3V 225mAh)": {
        "voltage": 3.0,
        "capacity_mah": 225.0,
        "self_discharge_percent_year": 1.0,
    },
    "CR2450 Coin (3V 620mAh)": {
        "voltage": 3.0,
        "capacity_mah": 620.0,
        "self_discharge_percent_year": 1.0,
    },
    "18650 Li-Ion (3.7V 2600mAh)": {
        "voltage": 3.7,
        "capacity_mah": 2600.0,
        "self_discharge_percent_year": 5.0,
    },
    "LiPo 1000mAh (3.7V)": {
        "voltage": 3.7,
        "capacity_mah": 1000.0,
        "self_discharge_percent_year": 5.0,
    },
    "LiPo 500mAh (3.7V)": {
        "voltage": 3.7,
        "capacity_mah": 500.0,
        "self_discharge_percent_year": 5.0,
    },
    "LiPo 150mAh (3.7V)": {
        "voltage": 3.7,
        "capacity_mah": 150.0,
        "self_discharge_percent_year": 5.0,
    },
    "Energy Harvesting (Solar)": {
        "voltage": 3.3,
        "capacity_mah": 999999.0,
        "self_discharge_percent_year": 0.0,
    },
    "Mains Powered": {
        "voltage": 5.0,
        "capacity_mah": 999999.0,
        "self_discharge_percent_year": 0.0,
    },
    "Custom": {
        "voltage": 3.3,
        "capacity_mah": 1000.0,
        "self_discharge_percent_year": 2.0,
    },
}


# ═══════════════════════════════════════════════════════════════════════
# SECTION 4: REAL DEVICE PROFILES
# Current consumption values sourced from official datasheets:
#   - SX1276/SX1262: Semtech datasheets (Rev 7, Rev 1.2)
#   - CC2530: Texas Instruments SWRS081B
#   - nRF52840: Nordic Semiconductor PS v1.7
#   - ESP32: Espressif ESP32 Datasheet v4.3
#   - SX1301: Semtech SX1301 datasheet
# ═══════════════════════════════════════════════════════════════════════


REAL_DEVICE_PROFILES: Dict[str, Dict[str, Any]] = {
    "SX1276 (LoRa)": {
        "technology": WirelessTechnology.LORA,
        "device_type": DeviceType.SENSOR,
        "tx_power_dbm": 14.0,
        "sensitivity_dbm": -137.0,
        "current_tx_ma": 120.0,        # @ +14 dBm PA_BOOST
        "current_rx_ma": 10.3,         # RXCONTINUOUS mode
        "current_idle_ma": 1.6,        # STANDBY mode
        "current_sleep_ua": 0.2,       # SLEEP mode, RC oscillator
        "default_frequency": 868.0,
        "default_bandwidth": 125.0,
        "default_sf": 7,
        "default_coding_rate": "4/5",
        "default_battery": "CR2032 Coin (3V 225mAh)",
        "description": "Semtech SX1276 LoRa transceiver (HopeRF RFM95W)",
    },
    "SX1262 (LoRa)": {
        "technology": WirelessTechnology.LORA,
        "device_type": DeviceType.SENSOR,
        "tx_power_dbm": 22.0,
        "sensitivity_dbm": -141.0,
        "current_tx_ma": 118.0,        # @ +22 dBm
        "current_rx_ma": 4.6,          # DC-DC, RX with LNA
        "current_idle_ma": 0.6,        # RC13M Standby
        "current_sleep_ua": 0.16,      # SLEEP with cold start
        "default_frequency": 868.0,
        "default_bandwidth": 125.0,
        "default_sf": 7,
        "default_coding_rate": "4/5",
        "default_battery": "CR2032 Coin (3V 225mAh)",
        "description": "Semtech SX1262 next-gen LoRa transceiver",
    },
    "CC2530 (Zigbee)": {
        "technology": WirelessTechnology.ZIGBEE,
        "device_type": DeviceType.SENSOR,
        "tx_power_dbm": 4.5,
        "sensitivity_dbm": -97.0,
        "current_tx_ma": 33.5,         # @ +4.5 dBm
        "current_rx_ma": 24.0,         # RX mode
        "current_idle_ma": 0.2,        # Power mode 1
        "current_sleep_ua": 1.0,       # Power mode 2
        "default_frequency": 2400.0,
        "default_bandwidth": 2000.0,
        "default_sf": 1,
        "default_coding_rate": "4/5",
        "default_battery": "AA Alkaline (1.5V 2500mAh)",
        "description": "TI CC2530 IEEE 802.15.4 / Zigbee SoC",
    },
    "nRF52840 (BLE)": {
        "technology": WirelessTechnology.BLE,
        "device_type": DeviceType.SENSOR,
        "tx_power_dbm": 8.0,
        "sensitivity_dbm": -95.0,
        "current_tx_ma": 4.8,          # @ +8 dBm, DC-DC
        "current_rx_ma": 4.6,          # 1 Mbps
        "current_idle_ma": 0.003,      # System ON, no RAM retention
        "current_sleep_ua": 0.4,       # System OFF, full RAM
        "default_frequency": 2400.0,
        "default_bandwidth": 1000.0,
        "default_sf": 1,
        "default_coding_rate": "4/5",
        "default_battery": "CR2032 Coin (3V 225mAh)",
        "description": "Nordic nRF52840 BLE 5.0 / Thread / Zigbee SoC",
    },
    "ESP32 (BLE/WiFi)": {
        "technology": WirelessTechnology.BLE,
        "device_type": DeviceType.SENSOR,
        "tx_power_dbm": 9.0,
        "sensitivity_dbm": -97.0,
        "current_tx_ma": 130.0,        # BLE TX @ +9 dBm
        "current_rx_ma": 100.0,        # BLE/WiFi RX
        "current_idle_ma": 10.0,       # Modem-sleep
        "current_sleep_ua": 5.0,       # Deep-sleep with ULP
        "default_frequency": 2400.0,
        "default_bandwidth": 1000.0,
        "default_sf": 1,
        "default_coding_rate": "4/5",
        "default_battery": "18650 Li-Ion (3.7V 2600mAh)",
        "description": "Espressif ESP32 dual-core BLE + WiFi SoC",
    },
    "SX1301 (LoRa Gateway)": {
        "technology": WirelessTechnology.LORAWAN,
        "device_type": DeviceType.GATEWAY,
        "tx_power_dbm": 27.0,
        "sensitivity_dbm": -141.0,
        "current_tx_ma": 520.0,        # @ +27 dBm PA
        "current_rx_ma": 100.0,        # 8-channel concurrent RX
        "current_idle_ma": 100.0,      # Always listening
        "current_sleep_ua": 100000.0,  # Gateways don't sleep (mains)
        "default_frequency": 868.0,
        "default_bandwidth": 125.0,
        "default_sf": 7,
        "default_coding_rate": "4/5",
        "default_battery": "Mains Powered",
        "channels": 8,
        "description": "Semtech SX1301 8-channel LoRa gateway concentrator",
    },
    "Quectel BC95 (NB-IoT)": {
        "technology": WirelessTechnology.NB_IOT,
        "device_type": DeviceType.SENSOR,
        "tx_power_dbm": 23.0,
        "sensitivity_dbm": -141.0,
        "current_tx_ma": 220.0,
        "current_rx_ma": 40.0,
        "current_idle_ma": 6.0,
        "current_sleep_ua": 3.0,
        "default_frequency": 800.0,
        "default_bandwidth": 200.0,
        "default_sf": 1,
        "default_coding_rate": "4/5",
        "default_battery": "18650 Li-Ion (3.7V 2600mAh)",
        "description": "Quectel BC95 NB-IoT modem profile",
    },
    "Quectel BG96 (LTE-M)": {
        "technology": WirelessTechnology.LTE_M,
        "device_type": DeviceType.GATEWAY,
        "tx_power_dbm": 23.0,
        "sensitivity_dbm": -133.0,
        "current_tx_ma": 490.0,
        "current_rx_ma": 80.0,
        "current_idle_ma": 10.0,
        "current_sleep_ua": 10.0,
        "default_frequency": 800.0,
        "default_bandwidth": 1400.0,
        "default_sf": 1,
        "default_coding_rate": "4/5",
        "default_battery": "Mains Powered",
        "description": "Quectel BG96 LTE-M modem profile",
    },
    "Generic Device": {
        "technology": WirelessTechnology.CUSTOM,
        "device_type": DeviceType.SENSOR,
        "tx_power_dbm": 0.0,
        "sensitivity_dbm": -100.0,
        "current_tx_ma": 30.0,
        "current_rx_ma": 15.0,
        "current_idle_ma": 1.0,
        "current_sleep_ua": 1.0,
        "default_frequency": 868.0,
        "default_bandwidth": 125.0,
        "default_sf": 7,
        "default_coding_rate": "4/5",
        "default_battery": "AA Alkaline (1.5V 2500mAh)",
        "description": "Generic IoT device with default parameters",
    },
}


# ═══════════════════════════════════════════════════════════════════════
# SECTION 5: DATACLASSES
# ═══════════════════════════════════════════════════════════════════════


@dataclass
class DeviceConfig:
    """
    Complete configuration for a single IoT/WSN device.

    Holds all physical, radio, energy, and protocol parameters
    plus canvas position and runtime statistics. Acts as the
    single source of truth for device state during simulation.
    """

    # ── Identity ──
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = "Device"
    device_type: DeviceType = DeviceType.SENSOR
    real_device_profile: str = "Generic Device"

    # ── Radio configuration ──
    technology: WirelessTechnology = WirelessTechnology.LORA
    frequency_mhz: float = 868.0
    tx_power_dbm: float = 14.0
    spreading_factor: int = 7  # LoRa only: 7-12
    bandwidth_khz: float = 125.0
    coding_rate: str = "4/5"  # LoRa: "4/5", "4/6", "4/7", "4/8"
    sensitivity_dbm: float = -137.0
    propagation_model: PropagationModel = PropagationModel.LOG_DISTANCE

    # ── Battery / Energy ──
    battery_type: str = "CR2032 Coin (3V 225mAh)"
    battery_voltage: float = 3.0
    battery_capacity_mah: float = 225.0
    battery_remaining_mah: float = 225.0
    current_tx_ma: float = 120.0
    current_rx_ma: float = 10.3
    current_idle_ma: float = 1.6
    current_sleep_ua: float = 0.2  # micro-amps

    # ── Protocol ──
    mac_protocol: MACProtocol = MACProtocol.ALOHA
    routing_protocol: RoutingProtocol = RoutingProtocol.FLOODING
    duty_cycle_percent: float = 1.0  # EU868 default 1%

    # ── LoRaWAN real-world extensions ──
    schema_version: int = 2
    migration_warnings: List[str] = field(default_factory=list)
    device_class_lorawan: DeviceClassType = DeviceClassType.CLASS_A
    activation_mode: ActivationType = ActivationType.OTAA
    tx_power_index: int = 1
    initial_data_rate: int = 5
    adr_enabled: bool = True
    antenna_gain_dbi: float = 2.15
    cable_loss_db: float = 0.0
    rx_sensitivity_offset_db: float = 0.0
    height_m: float = 1.5
    is_indoor: bool = False
    building_material: BuildingMaterial = BuildingMaterial.NONE
    foliage_depth_m: float = 0.0
    app_payload_bytes: int = 20
    confirmed_uplinks: bool = False
    max_retries: int = 3
    crystal_type: CrystalType = CrystalType.XTAL
    dev_eui: str = ""
    app_eui: str = ""
    join_state: str = "not_joined"
    frame_counter_up: int = 0
    frame_counter_down: int = 0

    # ── Traffic ──
    packet_size_bytes: int = 50
    packet_interval_sec: float = 60.0  # seconds between TX

    # ── Channel variation / mobility ──
    fading_model: str = "none"  # none|rayleigh|rician
    mobility_model: str = "static"  # static|random_waypoint|gauss_markov|linear
    mobility_speed_mps: float = 0.0
    mobility_pause_sec: float = 5.0

    # ── Canvas position (1 pixel = 1 meter) ──
    x: float = 0.0
    y: float = 0.0

    # ── Runtime state ──
    state: DeviceState = DeviceState.IDLE
    is_powered_on: bool = True

    # ── Statistics (accumulated during simulation) ──
    packets_sent: int = 0
    packets_received: int = 0
    packets_lost: int = 0
    total_energy_consumed_mj: float = 0.0
    total_tx_time_ms: float = 0.0

    # ── Connections (IDs of connected devices) ──
    connections: List[str] = field(default_factory=list)

    def apply_profile(self, profile_name: str) -> None:
        """
        Load real device parameters from REAL_DEVICE_PROFILES.

        Args:
            profile_name: Key in REAL_DEVICE_PROFILES dictionary.
        """
        if profile_name not in REAL_DEVICE_PROFILES:
            return
        profile = REAL_DEVICE_PROFILES[profile_name]
        self.real_device_profile = profile_name
        self.technology = profile.get("technology", self.technology)
        self.device_type = profile.get("device_type", self.device_type)
        self.tx_power_dbm = profile.get("tx_power_dbm", self.tx_power_dbm)
        self.sensitivity_dbm = profile.get("sensitivity_dbm", self.sensitivity_dbm)
        self.current_tx_ma = profile.get("current_tx_ma", self.current_tx_ma)
        self.current_rx_ma = profile.get("current_rx_ma", self.current_rx_ma)
        self.current_idle_ma = profile.get("current_idle_ma", self.current_idle_ma)
        self.current_sleep_ua = profile.get("current_sleep_ua", self.current_sleep_ua)
        self.frequency_mhz = profile.get("default_frequency", self.frequency_mhz)
        self.bandwidth_khz = profile.get("default_bandwidth", self.bandwidth_khz)
        self.spreading_factor = profile.get("default_sf", self.spreading_factor)
        self.coding_rate = profile.get("default_coding_rate", self.coding_rate)
        # Apply default battery for this profile
        if "default_battery" in profile:
            self.apply_battery(profile["default_battery"])

    def apply_battery(self, battery_name: str) -> None:
        """
        Load battery parameters from BATTERY_SPECS.

        Args:
            battery_name: Key in BATTERY_SPECS dictionary.
        """
        if battery_name not in BATTERY_SPECS:
            return
        spec = BATTERY_SPECS[battery_name]
        self.battery_type = battery_name
        self.battery_voltage = spec["voltage"]
        self.battery_capacity_mah = spec["capacity_mah"]
        self.battery_remaining_mah = spec["capacity_mah"]

    def get_battery_percent(self) -> float:
        """Return current battery level as a percentage (0-100)."""
        if self.battery_capacity_mah <= 0:
            return 0.0
        return (self.battery_remaining_mah / self.battery_capacity_mah) * 100.0

    def is_battery_dead(self) -> bool:
        """Check if the battery has been fully depleted."""
        return self.battery_remaining_mah <= 0.0

    @property
    def clock_drift_ppm(self) -> float:
        """Clock drift in ppm based on crystal type."""
        if self.crystal_type == CrystalType.TCXO:
            return 2.0
        return 30.0

    @property
    def eirp_dbm(self) -> float:
        """Effective isotropic radiated power."""
        return self.tx_power_dbm + self.antenna_gain_dbi - self.cable_loss_db

    def to_dict(self) -> Dict[str, Any]:
        """
        Serialize this device configuration to a JSON-compatible dictionary.

        All enum values are stored as their name strings to allow
        clean JSON serialization and later reconstruction via from_dict().
        """
        return {
            "id": self.id,
            "schema_version": self.schema_version,
            "name": self.name,
            "device_type": self.device_type.name,
            "real_device_profile": self.real_device_profile,
            "technology": self.technology.name,
            "frequency_mhz": self.frequency_mhz,
            "tx_power_dbm": self.tx_power_dbm,
            "spreading_factor": self.spreading_factor,
            "bandwidth_khz": self.bandwidth_khz,
            "coding_rate": self.coding_rate,
            "sensitivity_dbm": self.sensitivity_dbm,
            "propagation_model": self.propagation_model.name,
            "battery_type": self.battery_type,
            "battery_voltage": self.battery_voltage,
            "battery_capacity_mah": self.battery_capacity_mah,
            "battery_remaining_mah": self.battery_remaining_mah,
            "current_tx_ma": self.current_tx_ma,
            "current_rx_ma": self.current_rx_ma,
            "current_idle_ma": self.current_idle_ma,
            "current_sleep_ua": self.current_sleep_ua,
            "mac_protocol": self.mac_protocol.name,
            "routing_protocol": self.routing_protocol.name,
            "duty_cycle_percent": self.duty_cycle_percent,
            "device_class_lorawan": self.device_class_lorawan.value,
            "activation_mode": self.activation_mode.value,
            "tx_power_index": self.tx_power_index,
            "initial_data_rate": self.initial_data_rate,
            "adr_enabled": self.adr_enabled,
            "antenna_gain_dbi": self.antenna_gain_dbi,
            "cable_loss_db": self.cable_loss_db,
            "rx_sensitivity_offset_db": self.rx_sensitivity_offset_db,
            "height_m": self.height_m,
            "is_indoor": self.is_indoor,
            "building_material": self.building_material.value,
            "foliage_depth_m": self.foliage_depth_m,
            "app_payload_bytes": self.app_payload_bytes,
            "confirmed_uplinks": self.confirmed_uplinks,
            "max_retries": self.max_retries,
            "crystal_type": self.crystal_type.value,
            "dev_eui": self.dev_eui,
            "app_eui": self.app_eui,
            "join_state": self.join_state,
            "frame_counter_up": self.frame_counter_up,
            "frame_counter_down": self.frame_counter_down,
            "migration_warnings": list(self.migration_warnings),
            "packet_size_bytes": self.packet_size_bytes,
            "packet_interval_sec": self.packet_interval_sec,
            "fading_model": self.fading_model,
            "mobility_model": self.mobility_model,
            "mobility_speed_mps": self.mobility_speed_mps,
            "mobility_pause_sec": self.mobility_pause_sec,
            "x": self.x,
            "y": self.y,
            "state": self.state.name,
            "is_powered_on": self.is_powered_on,
            "packets_sent": self.packets_sent,
            "packets_received": self.packets_received,
            "packets_lost": self.packets_lost,
            "total_energy_consumed_mj": self.total_energy_consumed_mj,
            "total_tx_time_ms": self.total_tx_time_ms,
            "connections": list(self.connections),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DeviceConfig":
        """
        Reconstruct a DeviceConfig from a dictionary (e.g., loaded from JSON).

        Args:
            data: Dictionary previously produced by to_dict().

        Returns:
            A fully populated DeviceConfig instance.
        """
        config = cls()
        warnings: List[str] = []

        def _legacy(default_key: str, fallback_key: str, fallback_default: Any) -> Any:
            if default_key in data:
                return data.get(default_key)
            if fallback_key in data:
                warnings.append(f"Applied '{default_key}' from legacy '{fallback_key}'.")
                return data.get(fallback_key)
            warnings.append(f"Missing '{default_key}', using default '{fallback_default}'.")
            return fallback_default

        config.id = data.get("id", config.id)
        config.schema_version = data.get("schema_version", 1)
        config.name = data.get("name", config.name)
        config.device_type = DeviceType[data["device_type"]] if "device_type" in data else config.device_type
        config.real_device_profile = data.get("real_device_profile", config.real_device_profile)
        config.technology = WirelessTechnology[data["technology"]] if "technology" in data else config.technology
        config.frequency_mhz = data.get("frequency_mhz", config.frequency_mhz)
        config.tx_power_dbm = data.get("tx_power_dbm", config.tx_power_dbm)
        config.spreading_factor = data.get("spreading_factor", config.spreading_factor)
        config.bandwidth_khz = data.get("bandwidth_khz", config.bandwidth_khz)
        config.coding_rate = data.get("coding_rate", config.coding_rate)
        config.sensitivity_dbm = data.get("sensitivity_dbm", config.sensitivity_dbm)
        config.propagation_model = PropagationModel[data["propagation_model"]] if "propagation_model" in data else config.propagation_model
        config.battery_type = data.get("battery_type", config.battery_type)
        config.battery_voltage = data.get("battery_voltage", config.battery_voltage)
        config.battery_capacity_mah = data.get("battery_capacity_mah", config.battery_capacity_mah)
        config.battery_remaining_mah = data.get("battery_remaining_mah", config.battery_remaining_mah)
        config.current_tx_ma = data.get("current_tx_ma", config.current_tx_ma)
        config.current_rx_ma = data.get("current_rx_ma", config.current_rx_ma)
        config.current_idle_ma = data.get("current_idle_ma", config.current_idle_ma)
        config.current_sleep_ua = data.get("current_sleep_ua", config.current_sleep_ua)
        config.mac_protocol = MACProtocol[data["mac_protocol"]] if "mac_protocol" in data else config.mac_protocol
        config.routing_protocol = RoutingProtocol[data["routing_protocol"]] if "routing_protocol" in data else config.routing_protocol
        config.duty_cycle_percent = data.get("duty_cycle_percent", config.duty_cycle_percent)
        config.device_class_lorawan = DeviceClassType(
            _legacy("device_class_lorawan", "device_class", config.device_class_lorawan.value)
        )
        config.activation_mode = ActivationType(
            _legacy("activation_mode", "activation", config.activation_mode.value)
        )
        config.tx_power_index = int(data.get("tx_power_index", config.tx_power_index))
        config.initial_data_rate = int(data.get("initial_data_rate", config.initial_data_rate))
        config.adr_enabled = bool(data.get("adr_enabled", config.adr_enabled))
        config.antenna_gain_dbi = float(data.get("antenna_gain_dbi", config.antenna_gain_dbi))
        config.cable_loss_db = float(data.get("cable_loss_db", config.cable_loss_db))
        config.rx_sensitivity_offset_db = float(data.get("rx_sensitivity_offset_db", config.rx_sensitivity_offset_db))
        config.height_m = float(data.get("height_m", config.height_m))
        config.is_indoor = bool(data.get("is_indoor", config.is_indoor))
        config.building_material = BuildingMaterial(
            data.get("building_material", config.building_material.value)
        )
        config.foliage_depth_m = float(data.get("foliage_depth_m", config.foliage_depth_m))
        config.app_payload_bytes = int(
            _legacy("app_payload_bytes", "packet_size_bytes", config.app_payload_bytes)
        )
        config.confirmed_uplinks = bool(data.get("confirmed_uplinks", config.confirmed_uplinks))
        config.max_retries = int(data.get("max_retries", config.max_retries))
        config.crystal_type = CrystalType(data.get("crystal_type", config.crystal_type.value))
        config.dev_eui = str(data.get("dev_eui", config.dev_eui))
        config.app_eui = str(data.get("app_eui", config.app_eui))
        config.join_state = str(data.get("join_state", config.join_state))
        config.frame_counter_up = int(data.get("frame_counter_up", config.frame_counter_up))
        config.frame_counter_down = int(data.get("frame_counter_down", config.frame_counter_down))
        config.packet_size_bytes = int(data.get("packet_size_bytes", config.packet_size_bytes))
        config.packet_interval_sec = data.get("packet_interval_sec", config.packet_interval_sec)
        config.fading_model = data.get("fading_model", config.fading_model)
        config.mobility_model = data.get("mobility_model", config.mobility_model)
        config.mobility_speed_mps = data.get("mobility_speed_mps", config.mobility_speed_mps)
        config.mobility_pause_sec = data.get("mobility_pause_sec", config.mobility_pause_sec)
        config.x = data.get("x", config.x)
        config.y = data.get("y", config.y)
        config.state = DeviceState[data["state"]] if "state" in data else config.state
        config.is_powered_on = data.get("is_powered_on", config.is_powered_on)
        config.packets_sent = data.get("packets_sent", config.packets_sent)
        config.packets_received = data.get("packets_received", config.packets_received)
        config.packets_lost = data.get("packets_lost", config.packets_lost)
        config.total_energy_consumed_mj = data.get("total_energy_consumed_mj", config.total_energy_consumed_mj)
        config.total_tx_time_ms = data.get("total_tx_time_ms", config.total_tx_time_ms)
        config.connections = data.get("connections", [])
        config.migration_warnings = list(data.get("migration_warnings", [])) + warnings
        return config


@dataclass
class Packet:
    """
    Represents a single packet transmitted over the wireless medium.

    Contains complete PHY-layer parameters, link quality metrics,
    routing path, and reception status. Each packet is uniquely
    identified and tracked through the entire TX→RX→ACK lifecycle.
    """

    # ── Identity ──
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    source_id: str = ""
    destination_id: str = ""
    packet_type: PacketType = PacketType.DATA

    # ── PHY parameters ──
    size_bytes: int = 50
    frequency_mhz: float = 868.0
    tx_power_dbm: float = 14.0
    spreading_factor: int = 7
    bandwidth_khz: float = 125.0
    coding_rate: str = "4/5"

    # ── Timing ──
    timestamp_ms: float = 0.0          # Simulation time at TX start
    airtime_ms: float = 0.0            # Time on air

    # ── Link quality (computed by RadioModel) ──
    rssi_dbm: float = 0.0
    snr_db: float = 0.0
    path_loss_db: float = 0.0
    distance_m: float = 0.0

    # ── Routing ──
    hop_count: int = 0
    route: List[str] = field(default_factory=list)

    # ── Status ──
    received: bool = False
    collided: bool = False
    error: bool = False
    retry_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Serialize packet to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "source_id": self.source_id,
            "destination_id": self.destination_id,
            "packet_type": self.packet_type.name,
            "size_bytes": self.size_bytes,
            "frequency_mhz": self.frequency_mhz,
            "tx_power_dbm": self.tx_power_dbm,
            "spreading_factor": self.spreading_factor,
            "bandwidth_khz": self.bandwidth_khz,
            "coding_rate": self.coding_rate,
            "timestamp_ms": self.timestamp_ms,
            "airtime_ms": self.airtime_ms,
            "rssi_dbm": self.rssi_dbm,
            "snr_db": self.snr_db,
            "path_loss_db": self.path_loss_db,
            "distance_m": self.distance_m,
            "hop_count": self.hop_count,
            "route": list(self.route),
            "received": self.received,
            "collided": self.collided,
            "error": self.error,
            "retry_count": self.retry_count,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Packet":
        """Reconstruct a Packet from a dictionary."""
        pkt = cls()
        pkt.id = data.get("id", pkt.id)
        pkt.source_id = data.get("source_id", pkt.source_id)
        pkt.destination_id = data.get("destination_id", pkt.destination_id)
        pkt.packet_type = PacketType[data["packet_type"]] if "packet_type" in data else pkt.packet_type
        pkt.size_bytes = data.get("size_bytes", pkt.size_bytes)
        pkt.frequency_mhz = data.get("frequency_mhz", pkt.frequency_mhz)
        pkt.tx_power_dbm = data.get("tx_power_dbm", pkt.tx_power_dbm)
        pkt.spreading_factor = data.get("spreading_factor", pkt.spreading_factor)
        pkt.bandwidth_khz = data.get("bandwidth_khz", pkt.bandwidth_khz)
        pkt.coding_rate = data.get("coding_rate", pkt.coding_rate)
        pkt.timestamp_ms = data.get("timestamp_ms", pkt.timestamp_ms)
        pkt.airtime_ms = data.get("airtime_ms", pkt.airtime_ms)
        pkt.rssi_dbm = data.get("rssi_dbm", pkt.rssi_dbm)
        pkt.snr_db = data.get("snr_db", pkt.snr_db)
        pkt.path_loss_db = data.get("path_loss_db", pkt.path_loss_db)
        pkt.distance_m = data.get("distance_m", pkt.distance_m)
        pkt.hop_count = data.get("hop_count", pkt.hop_count)
        pkt.route = data.get("route", [])
        pkt.received = data.get("received", pkt.received)
        pkt.collided = data.get("collided", pkt.collided)
        pkt.error = data.get("error", pkt.error)
        pkt.retry_count = data.get("retry_count", pkt.retry_count)
        return pkt


@dataclass
class Connection:
    """
    Represents a wireless link between two devices.

    Stores the link quality metrics and packet transfer statistics.
    Connections are bidirectional — device_a and device_b are peers.
    """

    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    device_a_id: str = ""
    device_b_id: str = ""
    is_active: bool = True

    # ── Link quality (updated dynamically) ──
    rssi_dbm: float = 0.0
    snr_db: float = 0.0
    distance_m: float = 0.0
    path_loss_db: float = 0.0
    signal_quality_percent: float = 100.0

    # ── Statistics ──
    packets_transferred: int = 0
    packets_failed: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Serialize connection to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "device_a_id": self.device_a_id,
            "device_b_id": self.device_b_id,
            "is_active": self.is_active,
            "rssi_dbm": self.rssi_dbm,
            "snr_db": self.snr_db,
            "distance_m": self.distance_m,
            "path_loss_db": self.path_loss_db,
            "signal_quality_percent": self.signal_quality_percent,
            "packets_transferred": self.packets_transferred,
            "packets_failed": self.packets_failed,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Connection":
        """Reconstruct a Connection from a dictionary."""
        conn = cls()
        conn.id = data.get("id", conn.id)
        conn.device_a_id = data.get("device_a_id", conn.device_a_id)
        conn.device_b_id = data.get("device_b_id", conn.device_b_id)
        conn.is_active = data.get("is_active", conn.is_active)
        conn.rssi_dbm = data.get("rssi_dbm", conn.rssi_dbm)
        conn.snr_db = data.get("snr_db", conn.snr_db)
        conn.distance_m = data.get("distance_m", conn.distance_m)
        conn.path_loss_db = data.get("path_loss_db", conn.path_loss_db)
        conn.signal_quality_percent = data.get("signal_quality_percent", conn.signal_quality_percent)
        conn.packets_transferred = data.get("packets_transferred", conn.packets_transferred)
        conn.packets_failed = data.get("packets_failed", conn.packets_failed)
        return conn


@dataclass
class SimulationEvent:
    """
    A single event in the discrete event simulation.

    Events are inserted into a priority queue (min-heap) and processed
    in chronological order. When two events share the same timestamp,
    the priority field breaks the tie (lower priority number = higher
    urgency).

    The __lt__ operator is implemented so that this class works
    directly with Python's heapq module.
    """

    time_ms: float = 0.0
    event_type: EventType = EventType.TX_START
    device_id: str = ""
    packet: Optional[Packet] = None
    data: Optional[Dict[str, Any]] = None
    priority: int = 5  # 0 = highest priority, 10 = lowest

    def __lt__(self, other: "SimulationEvent") -> bool:
        """
        Compare events for heap ordering.
        Primary key: time_ms (earlier events first).
        Secondary key: priority (lower number = higher urgency).
        """
        if self.time_ms != other.time_ms:
            return self.time_ms < other.time_ms
        return self.priority < other.priority

    def __le__(self, other: "SimulationEvent") -> bool:
        """Less-than-or-equal for heap compatibility."""
        return self.time_ms < other.time_ms or (
            self.time_ms == other.time_ms and self.priority <= other.priority
        )

    def __repr__(self) -> str:
        return (
            f"SimulationEvent(t={self.time_ms:.2f}ms, "
            f"type={self.event_type.name}, "
            f"device={self.device_id}, "
            f"priority={self.priority})"
        )


@dataclass
class SimulationMetrics:
    """
    Aggregated metrics for the entire simulation at a given point in time.

    Updated periodically (e.g., every 1 second of sim-time) by the engine
    and emitted to the GUI for real-time dashboard rendering.
    """

    timestamp_ms: float = 0.0

    # ── Packet statistics ──
    total_packets_sent: int = 0
    total_packets_received: int = 0
    total_packets_lost: int = 0
    total_packets_collided: int = 0
    packet_delivery_ratio: float = 0.0  # received / sent

    # ── Delivery accounting (V2 correctness fields) ──
    total_radio_receptions: int = 0      # all physical receptions
    packets_originated: int = 0          # source-originated packets only
    packets_delivered: int = 0           # delivered to final destination
    packets_relayed: int = 0             # relay receptions/forwards
    packets_relayed_tx: int = 0          # relay transmissions

    # ── Latency and throughput ──
    average_delay_ms: float = 0.0
    throughput_bps: float = 0.0

    # ── Energy ──
    total_energy_consumed_mj: float = 0.0
    average_energy_per_packet_mj: float = 0.0
    network_lifetime_hours: float = 0.0

    # ── Collision and duty cycle ──
    collision_rate: float = 0.0  # collided / sent
    duty_cycle_usage: Dict[str, float] = field(default_factory=dict)

    # ── Per-node breakdowns ──
    per_node_energy: Dict[str, float] = field(default_factory=dict)
    per_node_battery_percent: Dict[str, float] = field(default_factory=dict)
    per_device_metrics: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    @property
    def pdr(self) -> float:
        """Packet Delivery Ratio always bounded to [0.0, 1.0]."""
        if self.packets_originated <= 0:
            return 0.0
        return min(self.packets_delivered / self.packets_originated, 1.0)

    @property
    def relay_ratio(self) -> float:
        """Average relay load per originated packet."""
        if self.packets_originated <= 0:
            return 0.0
        return self.packets_relayed / self.packets_originated

    def to_dict(self) -> Dict[str, Any]:
        """Serialize metrics snapshot to dictionary."""
        return {
            "timestamp_ms": self.timestamp_ms,
            "total_packets_sent": self.total_packets_sent,
            "total_packets_received": self.total_packets_received,
            "total_packets_lost": self.total_packets_lost,
            "total_packets_collided": self.total_packets_collided,
            "packet_delivery_ratio": self.packet_delivery_ratio,
            "total_radio_receptions": self.total_radio_receptions,
            "packets_originated": self.packets_originated,
            "packets_delivered": self.packets_delivered,
            "packets_relayed": self.packets_relayed,
            "packets_relayed_tx": self.packets_relayed_tx,
            "pdr": self.pdr,
            "relay_ratio": self.relay_ratio,
            "average_delay_ms": self.average_delay_ms,
            "throughput_bps": self.throughput_bps,
            "total_energy_consumed_mj": self.total_energy_consumed_mj,
            "average_energy_per_packet_mj": self.average_energy_per_packet_mj,
            "network_lifetime_hours": self.network_lifetime_hours,
            "collision_rate": self.collision_rate,
            "duty_cycle_usage": dict(self.duty_cycle_usage),
            "per_node_energy": dict(self.per_node_energy),
            "per_node_battery_percent": dict(self.per_node_battery_percent),
            "per_device_metrics": dict(self.per_device_metrics),
        }


# ═══════════════════════════════════════════════════════════════════════
# SECTION 6: UNIT TESTS
# ═══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import json

    print("=" * 60)
    print("LPSim Core Models — Unit Tests")
    print("=" * 60)

    # ── Test 1: DeviceConfig creation and profile application ──
    print("\n[TEST 1] DeviceConfig with SX1276 profile")
    dev = DeviceConfig(name="LoRa Sensor 1")
    dev.apply_profile("SX1276 (LoRa)")
    assert dev.technology == WirelessTechnology.LORA, "Technology should be LORA"
    assert dev.tx_power_dbm == 14.0, f"TX power should be 14 dBm, got {dev.tx_power_dbm}"
    assert dev.current_tx_ma == 120.0, f"TX current should be 120 mA, got {dev.current_tx_ma}"
    assert dev.sensitivity_dbm == -137.0, f"Sensitivity should be -137 dBm, got {dev.sensitivity_dbm}"
    assert dev.battery_type == "CR2032 Coin (3V 225mAh)", f"Battery should be CR2032, got {dev.battery_type}"
    assert dev.battery_capacity_mah == 225.0, f"Capacity should be 225 mAh, got {dev.battery_capacity_mah}"
    print(f"  ✓ {dev.name}: {dev.technology.name}, TX={dev.tx_power_dbm}dBm, "
          f"Battery={dev.get_battery_percent():.1f}%")

    # ── Test 2: Serialization round-trip ──
    print("\n[TEST 2] Serialization round-trip (to_dict → from_dict)")
    dev_dict = dev.to_dict()
    json_str = json.dumps(dev_dict, indent=2)
    dev_restored = DeviceConfig.from_dict(json.loads(json_str))
    assert dev_restored.id == dev.id, "ID mismatch after round-trip"
    assert dev_restored.technology == dev.technology, "Technology mismatch"
    assert dev_restored.tx_power_dbm == dev.tx_power_dbm, "TX power mismatch"
    assert dev_restored.battery_capacity_mah == dev.battery_capacity_mah, "Battery capacity mismatch"
    print(f"  ✓ Round-trip successful. JSON size: {len(json_str)} bytes")

    # ── Test 3: SimulationEvent heap ordering ──
    print("\n[TEST 3] SimulationEvent priority queue ordering")
    import heapq
    events = [
        SimulationEvent(time_ms=100.0, event_type=EventType.TX_START, priority=5),
        SimulationEvent(time_ms=50.0, event_type=EventType.RX_END, priority=5),
        SimulationEvent(time_ms=50.0, event_type=EventType.COLLISION_CHECK, priority=1),
        SimulationEvent(time_ms=200.0, event_type=EventType.METRIC_COLLECT, priority=5),
        SimulationEvent(time_ms=50.0, event_type=EventType.TX_END, priority=3),
    ]
    heap = []
    for e in events:
        heapq.heappush(heap, e)

    ordered = []
    while heap:
        ordered.append(heapq.heappop(heap))

    assert ordered[0].time_ms == 50.0 and ordered[0].priority == 1, \
        "First event should be t=50, priority=1 (COLLISION_CHECK)"
    assert ordered[1].time_ms == 50.0 and ordered[1].priority == 3, \
        "Second event should be t=50, priority=3 (TX_END)"
    assert ordered[2].time_ms == 50.0 and ordered[2].priority == 5, \
        "Third event should be t=50, priority=5 (RX_END)"
    assert ordered[3].time_ms == 100.0, "Fourth event should be t=100"
    assert ordered[4].time_ms == 200.0, "Fifth event should be t=200"
    print(f"  ✓ Events correctly ordered:")
    for i, evt in enumerate(ordered):
        print(f"    [{i}] {evt}")

    # ── Test 4: Battery depletion tracking ──
    print("\n[TEST 4] Battery depletion tracking")
    dev2 = DeviceConfig(name="Battery Test Node")
    dev2.apply_profile("nRF52840 (BLE)")
    assert dev2.get_battery_percent() == 100.0, "New device should be at 100%"
    # Simulate draining half the battery
    dev2.battery_remaining_mah = dev2.battery_capacity_mah / 2
    assert abs(dev2.get_battery_percent() - 50.0) < 0.01, f"Should be 50%, got {dev2.get_battery_percent():.2f}%"
    # Fully deplete
    dev2.battery_remaining_mah = 0.0
    assert dev2.is_battery_dead(), "Device should be dead at 0 mAh"
    print(f"  ✓ Battery tracking: 100% → 50% → 0% (dead={dev2.is_battery_dead()})")

    # ── Test 5: TECH_SPECS completeness ──
    print("\n[TEST 5] TECH_SPECS completeness check")
    required_keys = [
        "frequency_mhz", "default_frequency", "tx_power_dbm_range",
        "default_tx_power", "bandwidth_khz", "default_bandwidth",
        "sensitivity_dbm", "max_range_km", "data_rate_range", "modulation",
    ]
    for tech in WirelessTechnology:
        assert tech in TECH_SPECS, f"Missing TECH_SPECS entry for {tech.name}"
        for key in required_keys:
            assert key in TECH_SPECS[tech], \
                f"Missing key '{key}' in TECH_SPECS[{tech.name}]"
    print(f"  ✓ All {len(WirelessTechnology)} technologies have complete specs")

    # ── Test 6: Packet creation and serialization ──
    print("\n[TEST 6] Packet creation and round-trip")
    pkt = Packet(
        source_id="aabbccdd",
        destination_id="11223344",
        packet_type=PacketType.DATA,
        size_bytes=50,
        frequency_mhz=868.0,
        tx_power_dbm=14.0,
        spreading_factor=7,
        bandwidth_khz=125.0,
        coding_rate="4/5",
        timestamp_ms=1000.0,
        airtime_ms=41.2,
        rssi_dbm=-86.5,
        snr_db=8.2,
    )
    pkt_dict = pkt.to_dict()
    pkt_restored = Packet.from_dict(pkt_dict)
    assert pkt_restored.source_id == pkt.source_id, "Source ID mismatch"
    assert pkt_restored.rssi_dbm == pkt.rssi_dbm, "RSSI mismatch"
    assert pkt_restored.airtime_ms == pkt.airtime_ms, "Airtime mismatch"
    print(f"  ✓ Packet round-trip OK: {pkt.size_bytes}B, RSSI={pkt.rssi_dbm}dBm")

    # ── Test 7: Connection creation ──
    print("\n[TEST 7] Connection creation and serialization")
    conn = Connection(
        device_a_id="aabbccdd",
        device_b_id="11223344",
        rssi_dbm=-86.5,
        snr_db=8.2,
        distance_m=400.0,
        path_loss_db=100.5,
        signal_quality_percent=72.0,
    )
    conn_dict = conn.to_dict()
    conn_restored = Connection.from_dict(conn_dict)
    assert conn_restored.distance_m == 400.0, "Distance mismatch"
    assert conn_restored.signal_quality_percent == 72.0, "Signal quality mismatch"
    print(f"  ✓ Connection round-trip OK: d={conn.distance_m}m, "
          f"quality={conn.signal_quality_percent}%")

    print("\n" + "=" * 60)
    print("ALL TESTS PASSED ✓")
    print("=" * 60)
