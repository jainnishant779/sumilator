"""
LPSim Zigbee & BLE Protocol Modules
=====================================

Zigbee (IEEE 802.15.4):
  - ZigbeePHY: 2.4 GHz, 250 kbps, DSSS, 16 channels
  - ZigbeeMAC: CSMA/CA with CCA, beacon/non-beacon modes
  - ZigbeeNetwork: Star/Tree/Mesh topologies, 16-bit addressing

BLE (Bluetooth Low Energy):
  - BLEPHY: 2.4 GHz, 1/2 Mbps, 40 channels (37 data + 3 adv)
  - BLEMAC: Frequency hopping, connection intervals
  - BLEAdvertiser: Advertising on 3 channels

Sources:
  - IEEE 802.15.4-2020 Standard
  - Bluetooth Core Spec v5.3
  - TI CC2530 / Nordic nRF52840 datasheets

Author: LPSim Team
Version: 1.0.0
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field

from core.models import DeviceConfig, WirelessTechnology, TECH_SPECS
from core.radio import RadioModel


# ═══════════════════════════════════════════════════════════════════════
# ZIGBEE PHY LAYER (IEEE 802.15.4)
# ═══════════════════════════════════════════════════════════════════════


class ZigbeePHY:
    """
    IEEE 802.15.4 Physical Layer for 2.4 GHz band.

    Specs:
      - 16 channels (11-26), 5 MHz spacing
      - O-QPSK modulation with DSSS
      - 250 kbps data rate
      - Receiver sensitivity: -100 dBm typical
      - TX power: -20 to +5 dBm (CC2530)
      - Max PPDU: 127 bytes (SHR + PHR + PSDU)
    """

    DATA_RATE_KBPS = 250.0
    SYMBOL_RATE = 62500  # symbols/second
    SYMBOLS_PER_OCTET = 2  # Each byte = 2 symbols
    TURNAROUND_US = 192  # µs — RX-to-TX turnaround time

    # Channel frequencies (2.4 GHz band, channels 11-26)
    CHANNELS = {
        ch: 2405.0 + 5.0 * (ch - 11) for ch in range(11, 27)
    }

    # Receive sensitivity by data rate
    SENSITIVITY_DBM = -100.0  # Typical for CC2530

    # Frame durations
    PREAMBLE_SYMBOLS = 8      # 4 octets preamble
    SFD_SYMBOLS = 2           # 1 octet SFD
    PHR_SYMBOLS = 2           # 1 octet PHR (frame length)

    @staticmethod
    def calculate_frame_duration_ms(payload_bytes: int) -> float:
        """
        Calculate IEEE 802.15.4 frame duration.

        Frame structure:
          Preamble(4B) + SFD(1B) + PHR(1B) + PSDU(payload)
          = (4+1+1+payload) bytes × 2 symbols/byte × 16µs/symbol

        Symbol period = 1/62500 = 16 µs

        Args:
            payload_bytes: MAC frame size (PSDU).

        Returns:
            Frame duration in milliseconds.
        """
        total_symbols = (
            ZigbeePHY.PREAMBLE_SYMBOLS +
            ZigbeePHY.SFD_SYMBOLS +
            ZigbeePHY.PHR_SYMBOLS +
            payload_bytes * ZigbeePHY.SYMBOLS_PER_OCTET
        )
        # Each symbol = 16 µs at 62.5 ksym/s
        return total_symbols * 16.0 / 1000.0  # ms

    @staticmethod
    def get_channel_frequency(channel: int) -> float:
        """Get frequency for channel number (11-26)."""
        return ZigbeePHY.CHANNELS.get(channel, 2405.0)

    @staticmethod
    def get_max_frame_size() -> int:
        """Maximum PSDU size: 127 bytes."""
        return 127

    @staticmethod
    def check_cci(rssi_dbm: float) -> bool:
        """
        Clear Channel Indication — is the channel idle?

        Args:
            rssi_dbm: Measured energy on channel.

        Returns:
            True if channel is clear (energy below threshold).
        """
        cca_threshold = -75.0  # dBm (typical)
        return rssi_dbm < cca_threshold


# ═══════════════════════════════════════════════════════════════════════
# ZIGBEE MAC LAYER
# ═══════════════════════════════════════════════════════════════════════


class ZigbeeMAC:
    """
    IEEE 802.15.4 MAC layer.

    Supports:
      - Non-beacon mode (CSMA/CA)
      - Beacon mode (superframe with GTS)
      - MAC header construction
      - ACK handling
      - 16-bit short addressing
    """

    # MAC header sizes
    MAC_HEADER_BYTES = 11  # FCF(2) + SeqNum(1) + Dst(4) + Src(4)
    MAC_FOOTER_BYTES = 2   # FCS (CRC-16)
    ACK_FRAME_BYTES = 5    # FCF(2) + SeqNum(1) + FCS(2)

    # Superframe parameters (beacon mode)
    BEACON_ORDER_RANGE = (0, 15)
    SUPERFRAME_ORDER_RANGE = (0, 15)

    def __init__(self, device_config: DeviceConfig, channel: int = 11):
        """
        Initialize Zigbee MAC.

        Args:
            device_config: Device configuration.
            channel: IEEE 802.15.4 channel (11-26).
        """
        self.config = device_config
        self.channel = channel
        self.frequency_mhz = ZigbeePHY.get_channel_frequency(channel)

        # Addressing
        self.pan_id = 0x0001
        self.short_address = random.randint(0x0001, 0xFFFE)
        self.sequence_number = 0

        # CSMA/CA parameters
        self.min_be = 3
        self.max_be = 5
        self.max_backoffs = 4
        self.nb = 0
        self.be = self.min_be

    def prepare_data_frame(self, payload_bytes: int,
                           dest_addr: int = 0xFFFF) -> Dict[str, Any]:
        """
        Prepare a Zigbee data frame.

        Frame structure:
          MAC Header (11B) + App Payload + MAC Footer (2B)

        Args:
            payload_bytes: Application payload size.
            dest_addr: Destination short address (0xFFFF = broadcast).

        Returns:
            Dictionary with frame parameters.
        """
        total_bytes = self.MAC_HEADER_BYTES + payload_bytes + self.MAC_FOOTER_BYTES
        total_bytes = min(total_bytes, ZigbeePHY.get_max_frame_size())

        duration = ZigbeePHY.calculate_frame_duration_ms(total_bytes)

        self.sequence_number = (self.sequence_number + 1) % 256

        return {
            "total_bytes": total_bytes,
            "app_payload": payload_bytes,
            "mac_overhead": self.MAC_HEADER_BYTES + self.MAC_FOOTER_BYTES,
            "duration_ms": duration,
            "channel": self.channel,
            "frequency_mhz": self.frequency_mhz,
            "sequence_number": self.sequence_number,
            "src_addr": self.short_address,
            "dst_addr": dest_addr,
            "pan_id": self.pan_id,
            "ack_required": dest_addr != 0xFFFF,
        }

    def get_ack_duration_ms(self) -> float:
        """Calculate ACK frame duration."""
        return ZigbeePHY.calculate_frame_duration_ms(self.ACK_FRAME_BYTES)

    def get_energy_per_frame(self, frame: Dict[str, Any]) -> Dict[str, float]:
        """
        Calculate energy consumption for one frame TX/RX cycle.

        Returns:
            Dictionary with TX, RX, total energy in mJ.
        """
        tx_duration = frame["duration_ms"]
        ack_duration = self.get_ack_duration_ms() if frame["ack_required"] else 0
        turnaround = ZigbeePHY.TURNAROUND_US / 1000.0

        tx_energy = self.config.battery_voltage * self.config.current_tx_ma * tx_duration / 1000.0
        rx_energy = self.config.battery_voltage * self.config.current_rx_ma * (ack_duration + turnaround) / 1000.0

        return {
            "tx_energy_mj": tx_energy,
            "rx_energy_mj": rx_energy,
            "total_energy_mj": tx_energy + rx_energy,
            "tx_duration_ms": tx_duration,
            "rx_duration_ms": ack_duration + turnaround,
        }


# ═══════════════════════════════════════════════════════════════════════
# ZIGBEE NETWORK LAYER
# ═══════════════════════════════════════════════════════════════════════


class ZigbeeNetwork:
    """
    Simplified Zigbee network layer.

    Supports:
      - Star topology (all nodes talk to coordinator)
      - Tree topology (parent-child hierarchy)
      - Mesh topology (multi-hop routing via AODV)
      - Network address assignment
    """

    TOPOLOGIES = ["star", "tree", "mesh"]

    def __init__(self, topology: str = "star"):
        self.topology = topology
        self.coordinator_id: Optional[str] = None
        self.parent_map: Dict[str, str] = {}  # child → parent
        self.children_map: Dict[str, List[str]] = {}  # parent → children
        self.routing_table: Dict[str, str] = {}  # dest → next_hop
        self.address_map: Dict[str, int] = {}  # device_id → short_addr

    def set_coordinator(self, device_id: str):
        """Set the network coordinator."""
        self.coordinator_id = device_id
        self.address_map[device_id] = 0x0000

    def add_device(self, device_id: str, parent_id: Optional[str] = None) -> int:
        """
        Add a device to the network.

        Args:
            device_id: Device to add.
            parent_id: Parent device (for tree topology).

        Returns:
            Assigned short address.
        """
        addr = len(self.address_map) + 1
        self.address_map[device_id] = addr

        if parent_id:
            self.parent_map[device_id] = parent_id
            if parent_id not in self.children_map:
                self.children_map[parent_id] = []
            self.children_map[parent_id].append(device_id)

        return addr

    def get_next_hop(self, source_id: str, dest_id: str) -> Optional[str]:
        """
        Get next hop for routing.

        Star: always coordinator
        Tree: route up to common ancestor then down
        Mesh: use routing table (AODV fills this)
        """
        if self.topology == "star":
            if dest_id == self.coordinator_id:
                return dest_id
            return self.coordinator_id

        elif self.topology == "tree":
            if dest_id == self.parent_map.get(source_id):
                return dest_id
            return self.parent_map.get(source_id, self.coordinator_id)

        elif self.topology == "mesh":
            return self.routing_table.get(dest_id)

        return self.coordinator_id

    def get_topology_info(self) -> Dict[str, Any]:
        """Return network topology information."""
        return {
            "topology": self.topology,
            "coordinator": self.coordinator_id,
            "device_count": len(self.address_map),
            "address_map": dict(self.address_map),
            "parent_map": dict(self.parent_map),
        }


# ═══════════════════════════════════════════════════════════════════════
# BLE PHY LAYER
# ═══════════════════════════════════════════════════════════════════════


class BLEPHY:
    """
    BLE Physical Layer (Bluetooth 5.x).

    Specs:
      - 2.4 GHz ISM band
      - 40 channels (0-36 data, 37-39 advertising)
      - 1 Mbps (LE 1M), 2 Mbps (LE 2M), 125/500 kbps (LE Coded)
      - GFSK modulation
      - Channel spacing: 2 MHz
      - TX power: -20 to +20 dBm
      - Receiver sensitivity: -96 to -103 dBm
    """

    # Channel map
    ADV_CHANNELS = [37, 38, 39]  # Advertising channels
    DATA_CHANNELS = list(range(0, 37))  # Data channels

    # Advertising channel frequencies
    ADV_FREQUENCIES = {
        37: 2402.0,
        38: 2426.0,
        39: 2480.0,
    }

    # Data rates
    DATA_RATES = {
        "LE_1M": 1000.0,    # 1 Mbps
        "LE_2M": 2000.0,    # 2 Mbps
        "LE_CODED_S2": 500.0,  # 500 kbps (S=2)
        "LE_CODED_S8": 125.0,  # 125 kbps (S=8, long range)
    }

    SENSITIVITY = {
        "LE_1M": -96.0,
        "LE_2M": -93.0,
        "LE_CODED_S2": -99.0,
        "LE_CODED_S8": -103.0,
    }

    # PDU sizes
    ADV_PDU_MIN = 6    # Header(2) + AdvA(6) = 8, but min payload 0
    ADV_PDU_MAX = 39   # Header(2) + AdvA(6) + AdvData(31)
    DATA_PDU_MAX = 257  # Header(2) + Payload(255) in BLE 5.x

    @staticmethod
    def calculate_packet_duration_us(payload_bytes: int,
                                     phy_mode: str = "LE_1M") -> float:
        """
        Calculate BLE packet airtime.

        Packet structure (LE_1M):
          Preamble(1B) + AccessAddr(4B) + PDU(2+payload) + CRC(3B)
          Total = 10 + payload bytes

        Duration = total_bits / data_rate

        Args:
            payload_bytes: App-level payload bytes.
            phy_mode: PHY mode string.

        Returns:
            Duration in microseconds.
        """
        preamble = 1 if phy_mode in ("LE_1M", "LE_2M") else 10
        header = 4 + 2 + 3  # AccessAddr + PDU header + CRC
        total_bytes = preamble + header + payload_bytes

        rate_kbps = BLEPHY.DATA_RATES.get(phy_mode, 1000.0)
        return (total_bytes * 8) / (rate_kbps / 1000.0)  # microseconds

    @staticmethod
    def calculate_packet_duration_ms(payload_bytes: int,
                                     phy_mode: str = "LE_1M") -> float:
        """Duration in milliseconds."""
        return BLEPHY.calculate_packet_duration_us(payload_bytes, phy_mode) / 1000.0

    @staticmethod
    def get_data_channel_frequency(channel: int) -> float:
        """Get frequency for a data channel (0-36)."""
        if channel <= 10:
            return 2404.0 + channel * 2
        else:
            return 2406.0 + channel * 2

    @staticmethod
    def hop_channel(current_channel: int, hop_increment: int) -> int:
        """
        BLE frequency hopping: next_channel = (current + hop) mod 37.

        Args:
            current_channel: Current data channel.
            hop_increment: Hop increment (5-16, agreed at connection).

        Returns:
            Next data channel index.
        """
        return (current_channel + hop_increment) % 37


# ═══════════════════════════════════════════════════════════════════════
# BLE MAC LAYER
# ═══════════════════════════════════════════════════════════════════════


class BLEMAC:
    """
    BLE Link Layer (MAC equivalent).

    Handles:
      - Advertising (connectable, scannable, non-connectable)
      - Connection establishment
      - Connection event timing
      - Frequency hopping pattern
    """

    def __init__(self, device_config: DeviceConfig,
                 phy_mode: str = "LE_1M"):
        self.config = device_config
        self.phy_mode = phy_mode

        # Connection parameters
        self.connection_interval_ms = 50.0  # 7.5ms to 4s
        self.slave_latency = 0  # Skip up to N events
        self.supervision_timeout_ms = 4000.0

        # Frequency hopping
        self.hop_increment = random.randint(5, 16)
        self.current_data_channel = 0

        # Advertising
        self.adv_interval_ms = 100.0  # 20ms to 10.24s
        self.adv_type = "ADV_IND"  # Connectable undirected

        # Stats
        self.connection_events = 0
        self.adv_events = 0

    def prepare_advertisement(self, payload_bytes: int = 20) -> Dict[str, Any]:
        """
        Prepare a BLE advertisement.

        Advertises on all 3 advertising channels sequentially.

        Args:
            payload_bytes: Advertising data payload (max 31).

        Returns:
            Dictionary with advertisement parameters.
        """
        payload_bytes = min(payload_bytes, 31)

        # Duration for one channel
        duration_per_ch = BLEPHY.calculate_packet_duration_ms(
            payload_bytes + 6,  # +6 for AdvA
            self.phy_mode
        )

        total_duration = duration_per_ch * 3  # 3 advertising channels
        self.adv_events += 1

        return {
            "type": self.adv_type,
            "channels": BLEPHY.ADV_CHANNELS,
            "frequencies": [BLEPHY.ADV_FREQUENCIES[ch] for ch in BLEPHY.ADV_CHANNELS],
            "payload_bytes": payload_bytes,
            "duration_per_channel_ms": duration_per_ch,
            "total_duration_ms": total_duration,
            "adv_interval_ms": self.adv_interval_ms,
        }

    def prepare_data_packet(self, payload_bytes: int = 20) -> Dict[str, Any]:
        """
        Prepare a BLE data packet on the current data channel.

        Args:
            payload_bytes: L2CAP payload.

        Returns:
            Dictionary with packet parameters.
        """
        payload_bytes = min(payload_bytes, 251)

        channel = self.current_data_channel
        freq = BLEPHY.get_data_channel_frequency(channel)
        duration = BLEPHY.calculate_packet_duration_ms(payload_bytes, self.phy_mode)

        # Hop to next channel
        self.current_data_channel = BLEPHY.hop_channel(
            self.current_data_channel, self.hop_increment
        )
        self.connection_events += 1

        return {
            "channel": channel,
            "frequency_mhz": freq,
            "payload_bytes": payload_bytes,
            "duration_ms": duration,
            "phy_mode": self.phy_mode,
            "connection_event": self.connection_events,
        }

    def get_energy_profile(self) -> Dict[str, Any]:
        """
        Energy profile for one connection interval.

        In a connection event:
          1. Wake up (few µs)
          2. RX for incoming packet
          3. TX response
          4. Sleep until next interval
        """
        # Typical 20-byte data exchange
        rx_duration = BLEPHY.calculate_packet_duration_ms(20, self.phy_mode)
        tx_duration = BLEPHY.calculate_packet_duration_ms(20, self.phy_mode)

        rx_energy = (self.config.battery_voltage * self.config.current_rx_ma *
                     rx_duration / 1000.0)
        tx_energy = (self.config.battery_voltage * self.config.current_tx_ma *
                     tx_duration / 1000.0)
        sleep_time = self.connection_interval_ms - rx_duration - tx_duration
        sleep_energy = (self.config.battery_voltage *
                       (self.config.current_sleep_ua / 1000.0) *
                       sleep_time / 1000.0)

        return {
            "rx_duration_ms": rx_duration,
            "tx_duration_ms": tx_duration,
            "sleep_duration_ms": max(0, sleep_time),
            "rx_energy_mj": rx_energy,
            "tx_energy_mj": tx_energy,
            "sleep_energy_mj": sleep_energy,
            "total_energy_mj": rx_energy + tx_energy + sleep_energy,
            "connection_interval_ms": self.connection_interval_ms,
        }


# ═══════════════════════════════════════════════════════════════════════
# PROTOCOL FACTORY
# ═══════════════════════════════════════════════════════════════════════


def create_protocol_stack(technology: WirelessTechnology,
                          device_config: DeviceConfig) -> Dict[str, Any]:
    """
    Create the appropriate protocol stack for a device.

    Args:
        technology: Wireless technology.
        device_config: Device configuration.

    Returns:
        Dictionary with protocol layer instances.
    """
    if technology == WirelessTechnology.ZIGBEE:
        return {
            "phy": ZigbeePHY(),
            "mac": ZigbeeMAC(device_config),
            "network": ZigbeeNetwork("star"),
        }
    elif technology == WirelessTechnology.BLE:
        return {
            "phy": BLEPHY(),
            "mac": BLEMAC(device_config),
        }
    elif technology in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN):
        from protocols.lorawan import LoRaPHY, LoRaWANMAC
        return {
            "phy": LoRaPHY(),
            "mac": LoRaWANMAC(device_config),
        }
    else:
        return {}


# ═══════════════════════════════════════════════════════════════════════
# VALIDATION TESTS
# ═══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("LPSim Zigbee & BLE — Validation Tests")
    print("=" * 60)

    # ── Test 1: Zigbee frame duration ──
    print("\n[TEST 1] Zigbee frame duration: 50-byte payload")
    total = 11 + 50 + 2  # MAC header + payload + FCS = 63 bytes
    duration = ZigbeePHY.calculate_frame_duration_ms(total)
    print(f"  Frame size: {total} bytes")
    print(f"  Duration: {duration:.3f} ms")
    # (8+2+2+63*2) symbols × 16µs = 148 symbols × 16µs = 2.368ms
    assert 1.5 < duration < 4.0, f"Duration out of range: {duration}"
    print("  ✓ PASS")

    # ── Test 2: Zigbee MAC frame ──
    print("\n[TEST 2] Zigbee MAC data frame")
    dev = DeviceConfig(name="Zigbee Sensor")
    dev.apply_profile("CC2530 (Zigbee)")
    mac = ZigbeeMAC(dev, channel=15)

    frame = mac.prepare_data_frame(payload_bytes=30)
    print(f"  Total frame: {frame['total_bytes']} bytes")
    print(f"  Channel: {frame['channel']} ({frame['frequency_mhz']} MHz)")
    print(f"  Duration: {frame['duration_ms']:.3f} ms")
    assert frame["total_bytes"] == 43, f"Expected 43, got {frame['total_bytes']}"
    print("  ✓ PASS")

    # ── Test 3: Zigbee energy per frame ──
    print("\n[TEST 3] Zigbee energy per frame")
    energy = mac.get_energy_per_frame(frame)
    print(f"  TX energy: {energy['tx_energy_mj']:.4f} mJ")
    print(f"  RX energy: {energy['rx_energy_mj']:.4f} mJ")
    print(f"  Total: {energy['total_energy_mj']:.4f} mJ")
    assert energy["total_energy_mj"] > 0, "Energy should be positive"
    print("  ✓ PASS")

    # ── Test 4: BLE packet duration ──
    print("\n[TEST 4] BLE packet duration: 20-byte payload, LE_1M")
    dur_1m = BLEPHY.calculate_packet_duration_ms(20, "LE_1M")
    print(f"  LE 1M: {dur_1m:.3f} ms")
    dur_2m = BLEPHY.calculate_packet_duration_ms(20, "LE_2M")
    print(f"  LE 2M: {dur_2m:.3f} ms")
    dur_coded = BLEPHY.calculate_packet_duration_ms(20, "LE_CODED_S8")
    print(f"  LE Coded S8: {dur_coded:.3f} ms")
    assert dur_2m < dur_1m < dur_coded, "2M < 1M < Coded S8"
    print("  ✓ PASS")

    # ── Test 5: BLE advertising ──
    print("\n[TEST 5] BLE advertising")
    ble_dev = DeviceConfig(name="BLE Sensor")
    ble_dev.apply_profile("nRF52840 (BLE)")
    ble_mac = BLEMAC(ble_dev)

    adv = ble_mac.prepare_advertisement(payload_bytes=20)
    print(f"  Channels: {adv['channels']}")
    print(f"  Duration per channel: {adv['duration_per_channel_ms']:.3f} ms")
    print(f"  Total duration: {adv['total_duration_ms']:.3f} ms")
    assert adv["total_duration_ms"] > 0
    print("  ✓ PASS")

    # ── Test 6: BLE frequency hopping ──
    print("\n[TEST 6] BLE frequency hopping")
    channels = []
    ble_mac2 = BLEMAC(ble_dev)
    ble_mac2.hop_increment = 7  # Fixed for test
    ble_mac2.current_data_channel = 0
    for _ in range(10):
        pkt = ble_mac2.prepare_data_packet(20)
        channels.append(pkt["channel"])
    print(f"  Channel sequence (hop=7): {channels}")
    assert len(set(channels)) > 3, "Should visit multiple channels"
    print("  ✓ PASS")

    # ── Test 7: BLE energy profile ──
    print("\n[TEST 7] BLE connection event energy")
    profile = ble_mac.get_energy_profile()
    print(f"  RX: {profile['rx_duration_ms']:.3f} ms, {profile['rx_energy_mj']:.4f} mJ")
    print(f"  TX: {profile['tx_duration_ms']:.3f} ms, {profile['tx_energy_mj']:.4f} mJ")
    print(f"  Sleep: {profile['sleep_duration_ms']:.2f} ms")
    print(f"  Total: {profile['total_energy_mj']:.4f} mJ per interval")
    print("  ✓ PASS")

    # ── Test 8: Protocol factory ──
    print("\n[TEST 8] Protocol stack factory")
    zigbee_stack = create_protocol_stack(WirelessTechnology.ZIGBEE, dev)
    assert "phy" in zigbee_stack and "mac" in zigbee_stack
    print(f"  Zigbee stack: {list(zigbee_stack.keys())}")

    ble_stack = create_protocol_stack(WirelessTechnology.BLE, ble_dev)
    assert "phy" in ble_stack and "mac" in ble_stack
    print(f"  BLE stack: {list(ble_stack.keys())}")
    print("  ✓ PASS")

    print("\n" + "=" * 60)
    print("ALL ZIGBEE & BLE TESTS PASSED ✓")
    print("=" * 60)
