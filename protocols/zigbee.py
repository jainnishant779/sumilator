"""IEEE 802.15.4 / Zigbee protocol modules."""

from __future__ import annotations

import random
from collections import deque
from typing import Dict, List, Optional, Any

from core.models import DeviceConfig
from protocols.zigbee_ble import ZigbeePHY as _LegacyZigbeePHY


class ZigbeePHY(_LegacyZigbeePHY):
    """IEEE 802.15.4 Physical Layer for Zigbee."""

    CHANNELS_2400 = [
        {"number": i, "freq_mhz": 2405 + 5 * (i - 11)}
        for i in range(11, 27)
    ]

    DATA_RATE_KBPS = 250
    CHIP_RATE = 2000
    SENSITIVITY_DBM = -100

    @staticmethod
    def calculate_airtime(payload_bytes, include_ack=True) -> float:
        """Calculate IEEE 802.15.4 frame airtime in ms."""
        # 6B (preamble/sfd/phr) + ~9B MHR + payload + 2B MFR
        frame_bytes = 17 + max(0, int(payload_bytes))
        tx_ms = (frame_bytes * 8.0) / 250000.0 * 1000.0
        if not include_ack:
            return tx_ms
        ack_bytes = 11
        ack_ms = (ack_bytes * 8.0) / 250000.0 * 1000.0
        turnaround_ms = 0.192
        return tx_ms + turnaround_ms + ack_ms

    @staticmethod
    def get_ed_threshold() -> float:
        return -75.0


class ZigbeeMAC:
    """IEEE 802.15.4 MAC with CSMA/CA."""

    MAC_MIN_BE = 3
    MAC_MAX_BE = 5
    MAC_MAX_CSMA_BACKOFFS = 4
    MAC_MAX_FRAME_RETRIES = 3
    UNIT_BACKOFF_PERIOD_US = 320
    TURNAROUND_TIME_US = 192

    def __init__(self, device_config, is_coordinator=False):
        self.config = device_config
        self.is_coordinator = is_coordinator
        self.pan_id = 0x0001
        self.short_address = 0x0000 if is_coordinator else random.randint(0x0001, 0xFFFE)
        self.sequence_number = 0

    def csma_ca_attempt(self, channel_busy_func) -> Dict:
        """Run CSMA/CA and return access statistics."""
        be = self.MAC_MIN_BE
        backoffs = 0
        total_backoff_us = 0
        cca_attempts = 0

        while backoffs <= self.MAC_MAX_CSMA_BACKOFFS:
            cw_slots = random.randint(0, (2 ** be) - 1)
            total_backoff_us += cw_slots * self.UNIT_BACKOFF_PERIOD_US
            cca_attempts += 1

            busy = bool(channel_busy_func())
            if not busy:
                return {
                    "access_granted": True,
                    "total_backoff_ms": total_backoff_us / 1000.0,
                    "cca_attempts": cca_attempts,
                    "final_be": be,
                }

            backoffs += 1
            be = min(be + 1, self.MAC_MAX_BE)

        return {
            "access_granted": False,
            "total_backoff_ms": total_backoff_us / 1000.0,
            "cca_attempts": cca_attempts,
            "final_be": be,
        }

    def prepare_data_frame(self, payload, dest_addr) -> Dict:
        """Create IEEE 802.15.4 data frame descriptor."""
        payload_len = len(payload) if hasattr(payload, "__len__") else int(payload)
        self.sequence_number = (self.sequence_number + 1) % 256
        total_bytes = min(127, 11 + payload_len + 2)
        return {
            "frame_type": "data",
            "sequence_number": self.sequence_number,
            "src_addr": self.short_address,
            "dest_addr": int(dest_addr),
            "pan_id": self.pan_id,
            "payload_bytes": payload_len,
            "total_bytes": total_bytes,
            "ack_required": int(dest_addr) != 0xFFFF,
        }

    def prepare_ack_frame(self, sequence_number) -> Dict:
        return {
            "frame_type": "ack",
            "sequence_number": int(sequence_number) % 256,
            "total_bytes": 11,
            "payload_bytes": 0,
        }

    def process_received_frame(self, frame) -> Optional[Dict]:
        """Return action dict; includes ACK generation for unicast data."""
        if not frame:
            return None
        if frame.get("frame_type") == "data" and frame.get("ack_required", False):
            return {"send_ack": True, "ack_frame": self.prepare_ack_frame(frame.get("sequence_number", 0))}
        return {"send_ack": False}


class ZigbeeNetwork:
    """Simple Zigbee mesh routing and neighbor tracking."""

    def __init__(self):
        self.routing_table = {}
        self.neighbor_table = []

    def discover_route(self, source, destination) -> List[str]:
        """AODV-like route discovery placeholder."""
        if source == destination:
            return [source]
        route = [source, destination]
        self.routing_table[destination] = route[1]
        return route

    def get_next_hop(self, destination) -> Optional[str]:
        return self.routing_table.get(destination)
