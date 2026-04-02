"""LoRa collision engine with overlap, cross-SF, and capture effect checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict


@dataclass
class OnAirFrame:
    """A frame currently on air at a receiver context."""

    tx_id: str
    frame_id: str
    start_ms: float
    end_ms: float
    freq_mhz: float
    sf: int
    bw_khz: float
    rssi_dbm: float


class CollisionEngine:
    """Collision evaluator for LoRa/LoRaWAN uplink overlaps."""

    # Required SIR (dB) for desired SF against interferer SF.
    CROSS_SF_ISOLATION_DB = {
        7: {7: 6.0, 8: 16.0, 9: 18.0, 10: 19.0, 11: 19.0, 12: 20.0},
        8: {7: 24.0, 8: 6.0, 9: 20.0, 10: 22.0, 11: 22.0, 12: 22.0},
        9: {7: 27.0, 8: 27.0, 9: 6.0, 10: 23.0, 11: 25.0, 12: 25.0},
        10: {7: 30.0, 8: 30.0, 9: 30.0, 10: 6.0, 11: 26.0, 12: 28.0},
        11: {7: 33.0, 8: 33.0, 9: 33.0, 10: 33.0, 11: 6.0, 12: 29.0},
        12: {7: 36.0, 8: 36.0, 9: 36.0, 10: 36.0, 11: 36.0, 12: 6.0},
    }

    def __init__(
        self,
        enable_capture: bool = True,
        capture_threshold_db: float = 6.0,
        enable_cross_sf: bool = True,
    ):
        self.enable_capture = bool(enable_capture)
        self.capture_threshold_db = float(capture_threshold_db)
        self.enable_cross_sf = bool(enable_cross_sf)

    @staticmethod
    def _time_overlaps(a: OnAirFrame, b: OnAirFrame) -> bool:
        return a.start_ms < b.end_ms and b.start_ms < a.end_ms

    @staticmethod
    def _freq_overlaps(a: OnAirFrame, b: OnAirFrame) -> bool:
        a_half = a.bw_khz / 2000.0
        b_half = b.bw_khz / 2000.0
        return abs(a.freq_mhz - b.freq_mhz) <= (a_half + b_half)

    def check_pair(self, target: OnAirFrame, interferer: OnAirFrame) -> Dict[str, Any]:
        """Evaluate collision impact of one interferer on target frame."""
        if not self._time_overlaps(target, interferer):
            return {"overlap": False, "collided": False, "target_survives": True, "type": "none"}

        if not self._freq_overlaps(target, interferer):
            return {"overlap": False, "collided": False, "target_survives": True, "type": "none"}

        sir_db = target.rssi_dbm - interferer.rssi_dbm

        if target.sf == interferer.sf:
            if self.enable_capture and sir_db >= self.capture_threshold_db:
                return {
                    "overlap": True,
                    "collided": True,
                    "target_survives": True,
                    "type": "co_sf_capture",
                    "sir_db": sir_db,
                }
            return {
                "overlap": True,
                "collided": True,
                "target_survives": False,
                "type": "co_sf_collision",
                "sir_db": sir_db,
            }

        if not self.enable_cross_sf:
            return {"overlap": True, "collided": False, "target_survives": True, "type": "sf_orthogonal"}

        req_sir = self.CROSS_SF_ISOLATION_DB.get(target.sf, {}).get(interferer.sf, 20.0)
        if sir_db >= req_sir:
            return {
                "overlap": True,
                "collided": True,
                "target_survives": True,
                "type": "cross_sf_rejected",
                "sir_db": sir_db,
                "required_sir_db": req_sir,
            }

        return {
            "overlap": True,
            "collided": True,
            "target_survives": False,
            "type": "cross_sf_collision",
            "sir_db": sir_db,
            "required_sir_db": req_sir,
        }
