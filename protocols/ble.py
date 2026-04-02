"""Bluetooth Low Energy protocol modules."""

from __future__ import annotations

from typing import Dict, Any

from protocols.zigbee_ble import BLEPHY as _LegacyBLEPHY, BLEMAC as _LegacyBLEMAC


class BLEPHY(_LegacyBLEPHY):
    """Bluetooth Low Energy 5.x Physical Layer."""

    ADVERTISING_CHANNELS = [
        {"index": 37, "freq_mhz": 2402},
        {"index": 38, "freq_mhz": 2426},
        {"index": 39, "freq_mhz": 2480},
    ]

    DATA_CHANNELS = [
        {"index": i, "freq_mhz": 2404 + 2 * i if i < 11 else 2406 + 2 * i}
        for i in range(37)
    ]

    PHY_MODES = {
        "1M": {"rate_kbps": 1000, "sensitivity_dbm": -97},
        "2M": {"rate_kbps": 2000, "sensitivity_dbm": -92},
        "Coded_S2": {"rate_kbps": 500, "sensitivity_dbm": -103},
        "Coded_S8": {"rate_kbps": 125, "sensitivity_dbm": -107},
    }

    @staticmethod
    def calculate_airtime(payload_bytes, phy_mode="1M", pdu_type="advertising") -> float:
        """Calculate BLE packet airtime in ms for selected PHY mode."""
        mode_map = {
            "1M": "LE_1M",
            "2M": "LE_2M",
            "Coded_S2": "LE_CODED_S2",
            "Coded_S8": "LE_CODED_S8",
        }
        mapped = mode_map.get(phy_mode, "LE_1M")
        return _LegacyBLEPHY.calculate_packet_duration_ms(int(payload_bytes), mapped)


class BLEMAC(_LegacyBLEMAC):
    """BLE Link Layer wrapper for consistent module split."""

    def get_link_stats(self) -> Dict[str, Any]:
        return {
            "connection_events": self.connection_events,
            "adv_events": self.adv_events,
            "connection_interval_ms": self.connection_interval_ms,
            "hop_increment": self.hop_increment,
        }
