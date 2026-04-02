"""Common physical layer configuration utilities for all technologies."""

from __future__ import annotations

from typing import Dict, List, Any

from core.models import DeviceConfig, WirelessTechnology, TECH_SPECS
from protocols.zigbee_ble import ZigbeePHY, BLEPHY
from protocols.lorawan import LoRaPHY
from core.radio import RadioModel


class PhysicalLayerConfig:
    """Maps technology enum values to common PHY parameters."""

    @staticmethod
    def get_phy_config(technology: WirelessTechnology, device_config: DeviceConfig) -> Dict[str, Any]:
        specs = TECH_SPECS.get(technology, {})
        base = {
            "modulation": specs.get("modulation", "unknown"),
            "data_rate_kbps": specs.get("data_rate_range", (1.0, 1.0))[1],
            "sensitivity_dbm": specs.get("sensitivity_dbm", device_config.sensitivity_dbm),
            "channel_bandwidth_khz": device_config.bandwidth_khz,
            "num_channels": specs.get("channels", 1),
            "preamble_bytes": 4,
            "header_bytes": 2,
            "crc_bytes": 2,
            "min_packet_size": 1,
            "max_packet_size": 255,
        }

        if technology in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN):
            base.update({
                "data_rate_kbps": float(LoRaPHY.get_data_rate(device_config.spreading_factor, device_config.bandwidth_khz)),
                "preamble_bytes": 8,
                "header_bytes": 13 if technology == WirelessTechnology.LORAWAN else 5,
                "crc_bytes": 2,
                "max_packet_size": 255,
            })
        elif technology == WirelessTechnology.ZIGBEE:
            base.update({
                "data_rate_kbps": ZigbeePHY.DATA_RATE_KBPS,
                "channel_bandwidth_khz": 2000,
                "num_channels": 16,
                "preamble_bytes": 4,
                "header_bytes": 11,
                "crc_bytes": 2,
                "max_packet_size": 127,
            })
        elif technology in (WirelessTechnology.BLE, WirelessTechnology.BLE_MESH):
            base.update({
                "data_rate_kbps": BLEPHY.DATA_RATES.get("LE_1M", 1000.0),
                "channel_bandwidth_khz": 2000,
                "num_channels": 40,
                "preamble_bytes": 1,
                "header_bytes": 6,
                "crc_bytes": 3,
                "max_packet_size": 257,
            })

        return base

    @staticmethod
    def calculate_airtime(technology, payload_bytes, config) -> float:
        """Dispatch to technology-specific airtime calculation in milliseconds."""
        if technology in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN):
            return RadioModel.calculate_lora_airtime(
                payload_bytes=payload_bytes,
                spreading_factor=config.spreading_factor,
                bandwidth_khz=config.bandwidth_khz,
                coding_rate_str=config.coding_rate,
            )
        if technology == WirelessTechnology.ZIGBEE:
            total_bytes = ZigbeePHY.PREAMBLE_SYMBOLS // 2 + payload_bytes + 13
            return ZigbeePHY.calculate_frame_duration_ms(total_bytes)
        if technology in (WirelessTechnology.BLE, WirelessTechnology.BLE_MESH):
            return BLEPHY.calculate_packet_duration_ms(payload_bytes, "LE_1M")

        specs = TECH_SPECS.get(technology, {})
        dr_range = specs.get("data_rate_range", (1.0, 1.0))
        avg_rate_kbps = (dr_range[0] + dr_range[1]) / 2.0
        return RadioModel.calculate_generic_airtime(payload_bytes, avg_rate_kbps)

    @staticmethod
    def get_channel_list(technology, region="EU") -> List[Dict]:
        """Return available channels for a technology."""
        if technology == WirelessTechnology.ZIGBEE:
            return [{"channel": ch, "frequency_mhz": freq} for ch, freq in ZigbeePHY.CHANNELS.items()]
        if technology in (WirelessTechnology.BLE, WirelessTechnology.BLE_MESH):
            channels = []
            channels.extend({"channel": ch, "frequency_mhz": f, "type": "adv"} for ch, f in BLEPHY.ADV_FREQUENCIES.items())
            channels.extend(
                {
                    "channel": ch,
                    "frequency_mhz": BLEPHY.get_data_channel_frequency(ch),
                    "type": "data",
                }
                for ch in BLEPHY.DATA_CHANNELS
            )
            return channels
        if technology in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN):
            if region.upper().startswith("EU"):
                return [{"channel": i, "frequency_mhz": f} for i, f in enumerate([868.1, 868.3, 868.5, 867.1, 867.3, 867.5, 867.7, 867.9])]
            if region.upper().startswith("US"):
                return [{"channel": i, "frequency_mhz": 902.3 + i * 0.2} for i in range(64)]

        specs = TECH_SPECS.get(technology, {})
        freqs = specs.get("frequency_mhz", [])
        return [{"channel": idx, "frequency_mhz": f} for idx, f in enumerate(freqs)]
