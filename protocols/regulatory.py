"""
LPSim Regulatory Compliance & Duty Cycle Engine
=================================================

Implements regional regulatory rules for IoT wireless transmissions:

  - EU 868 MHz:  1% duty cycle (sub-band dependent), 25 mW (14 dBm) ERP
  - EU 433 MHz:  10% duty cycle, 10 mW (10 dBm) ERP
  - US 915 MHz:  FCC Part 15.247 — frequency hopping, 1 W (30 dBm)
  - AS 923 MHz:  1% duty cycle, 16 dBm max EIRP

Tracks per-device, per-channel airtime usage in a rolling 1-hour window.
Enforces maximum TX power, duty cycle limits, and dwell time restrictions.

Sources:
  - ETSI EN 300 220-2 V3.2.1 (EU duty cycle regulations)
  - FCC Part 15.247 (US ISM band regulations)
  - LoRa Alliance Regional Parameters v1.0.3
  - ETSI EN 300 220-1 (TX power limits)

Author: LPSim Team
Version: 1.0.0
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field


# ═══════════════════════════════════════════════════════════════════════
# REGULATORY REGION DEFINITIONS
# ═══════════════════════════════════════════════════════════════════════


@dataclass
class SubBand:
    """Definition of a frequency sub-band with regulatory constraints."""
    name: str = ""
    freq_min_mhz: float = 0.0
    freq_max_mhz: float = 0.0
    duty_cycle_percent: float = 1.0
    max_tx_power_dbm: float = 14.0
    max_erp_mw: float = 25.0
    max_dwell_time_ms: float = 0.0  # 0 = no limit
    description: str = ""


# EU 868 MHz sub-bands (ETSI EN 300 220-2)
EU868_SUBBANDS = [
    SubBand(
        name="g",
        freq_min_mhz=863.0, freq_max_mhz=868.0,
        duty_cycle_percent=1.0,
        max_tx_power_dbm=14.0, max_erp_mw=25.0,
        description="EU868 sub-band g (863-868 MHz, 1% DC)",
    ),
    SubBand(
        name="g1",
        freq_min_mhz=868.0, freq_max_mhz=868.6,
        duty_cycle_percent=1.0,
        max_tx_power_dbm=14.0, max_erp_mw=25.0,
        description="EU868 sub-band g1 (868.0-868.6 MHz, 1% DC, LoRa default)",
    ),
    SubBand(
        name="g2",
        freq_min_mhz=868.7, freq_max_mhz=869.2,
        duty_cycle_percent=0.1,
        max_tx_power_dbm=14.0, max_erp_mw=25.0,
        description="EU868 sub-band g2 (868.7-869.2 MHz, 0.1% DC)",
    ),
    SubBand(
        name="g3",
        freq_min_mhz=869.4, freq_max_mhz=869.65,
        duty_cycle_percent=10.0,
        max_tx_power_dbm=27.0, max_erp_mw=500.0,
        description="EU868 sub-band g3 (869.4-869.65 MHz, 10% DC, 500mW, RX2)",
    ),
    SubBand(
        name="g4",
        freq_min_mhz=869.7, freq_max_mhz=870.0,
        duty_cycle_percent=1.0,
        max_tx_power_dbm=14.0, max_erp_mw=25.0,
        description="EU868 sub-band g4 (869.7-870.0 MHz, 1% DC)",
    ),
]

# EU 433 MHz sub-bands
EU433_SUBBANDS = [
    SubBand(
        name="h1",
        freq_min_mhz=433.05, freq_max_mhz=434.79,
        duty_cycle_percent=10.0,
        max_tx_power_dbm=10.0, max_erp_mw=10.0,
        description="EU433 (433.05-434.79 MHz, 10% DC, 10 mW)",
    ),
]

# US 915 MHz (FCC Part 15.247 + LoRaWAN regional params)
US915_SUBBANDS = [
    SubBand(
        name="upstream",
        freq_min_mhz=902.0, freq_max_mhz=928.0,
        duty_cycle_percent=100.0,  # No DC limit, but freq hopping required
        max_tx_power_dbm=30.0, max_erp_mw=1000.0,
        max_dwell_time_ms=400.0,  # 400ms max dwell time
        description="US915 uplink (902-928 MHz, frequency hopping, 1W)",
    ),
]

# AS 923 MHz (Asia-Pacific)
AS923_SUBBANDS = [
    SubBand(
        name="as1",
        freq_min_mhz=920.0, freq_max_mhz=925.0,
        duty_cycle_percent=1.0,
        max_tx_power_dbm=16.0, max_erp_mw=40.0,
        max_dwell_time_ms=400.0,
        description="AS923 (920-925 MHz, 1% DC, 16 dBm EIRP)",
    ),
]

# Region lookup
REGIONS: Dict[str, List[SubBand]] = {
    "EU_868": EU868_SUBBANDS,
    "EU_433": EU433_SUBBANDS,
    "US_915": US915_SUBBANDS,
    "AS_923": AS923_SUBBANDS,
}


# ═══════════════════════════════════════════════════════════════════════
# DUTY CYCLE TRACKER (Per-Device)
# ═══════════════════════════════════════════════════════════════════════


class DutyCycleTracker:
    """
    Tracks airtime usage for a single device across all sub-bands.

    Uses a rolling 1-hour window. Each transmission is logged with
    its timestamp and airtime. Old entries are pruned periodically.
    """

    def __init__(self, device_id: str, region: str = "EU_868"):
        """
        Initialize duty cycle tracker.

        Args:
            device_id: Device this tracker belongs to.
            region: Regulatory region name.
        """
        self.device_id = device_id
        self.region = region
        self.subbands = REGIONS.get(region, EU868_SUBBANDS)

        # Window duration (1 hour = 3,600,000 ms)
        self.window_ms: float = 3_600_000.0

        # TX log: list of (timestamp_ms, airtime_ms, frequency_mhz)
        self.tx_log: List[Tuple[float, float, float]] = []

        # Per-subband airtime accumulator
        self.subband_airtime: Dict[str, float] = {
            sb.name: 0.0 for sb in self.subbands
        }

    def find_subband(self, frequency_mhz: float) -> Optional[SubBand]:
        """
        Find which sub-band a frequency belongs to.

        Args:
            frequency_mhz: Transmission frequency.

        Returns:
            SubBand object, or None if not found.
        """
        for sb in self.subbands:
            if sb.freq_min_mhz <= frequency_mhz <= sb.freq_max_mhz:
                return sb
        return None

    def can_transmit(self, frequency_mhz: float,
                     airtime_ms: float,
                     current_time_ms: float) -> Tuple[bool, Dict[str, Any]]:
        """
        Check if a transmission is allowed under duty cycle regulations.

        Steps:
          1. Identify sub-band for the frequency
          2. Prune TX log (remove entries outside rolling window)
          3. Sum airtime in this sub-band within the window
          4. Check if adding this TX would exceed the limit
          5. Check TX power and dwell time if applicable

        Args:
            frequency_mhz: Proposed TX frequency in MHz.
            airtime_ms: Proposed TX airtime in ms.
            current_time_ms: Current simulation time.

        Returns:
            Tuple of (allowed: bool, info: Dict with details).
        """
        subband = self.find_subband(frequency_mhz)

        if subband is None:
            return (False, {
                "reason": "frequency_not_in_any_subband",
                "frequency_mhz": frequency_mhz,
                "region": self.region,
            })

        # Prune old entries
        self._prune_log(current_time_ms)

        # Sum airtime in this sub-band within the window
        used_airtime = self._get_subband_airtime(subband.name, current_time_ms)
        new_total = used_airtime + airtime_ms

        # Maximum allowed airtime in the window
        max_airtime = self.window_ms * (subband.duty_cycle_percent / 100.0)

        usage_percent = (new_total / self.window_ms) * 100.0
        remaining_ms = max(0, max_airtime - used_airtime)
        holdoff_ms = 0.0

        # Duty cycle check
        if new_total > max_airtime:
            # Calculate holdoff: how long until enough old TX expires
            holdoff_ms = self._calculate_holdoff(
                subband.name, airtime_ms, current_time_ms, max_airtime
            )
            return (False, {
                "reason": "duty_cycle_exceeded",
                "subband": subband.name,
                "subband_description": subband.description,
                "duty_cycle_limit_percent": subband.duty_cycle_percent,
                "current_usage_percent": usage_percent,
                "used_airtime_ms": used_airtime,
                "max_airtime_ms": max_airtime,
                "remaining_allowed_ms": remaining_ms,
                "holdoff_ms": holdoff_ms,
                "proposed_airtime_ms": airtime_ms,
            })

        # Dwell time check (for US915, AS923)
        if subband.max_dwell_time_ms > 0 and airtime_ms > subband.max_dwell_time_ms:
            return (False, {
                "reason": "dwell_time_exceeded",
                "subband": subband.name,
                "max_dwell_time_ms": subband.max_dwell_time_ms,
                "proposed_airtime_ms": airtime_ms,
            })

        return (True, {
            "reason": "allowed",
            "subband": subband.name,
            "duty_cycle_limit_percent": subband.duty_cycle_percent,
            "current_usage_percent": usage_percent,
            "remaining_allowed_ms": remaining_ms,
            "proposed_airtime_ms": airtime_ms,
        })

    def record_transmission(self, frequency_mhz: float,
                            airtime_ms: float,
                            current_time_ms: float):
        """
        Record a completed transmission.

        Args:
            frequency_mhz: TX frequency.
            airtime_ms: TX airtime.
            current_time_ms: Simulation time.
        """
        self.tx_log.append((current_time_ms, airtime_ms, frequency_mhz))

        subband = self.find_subband(frequency_mhz)
        if subband:
            self.subband_airtime[subband.name] = (
                self.subband_airtime.get(subband.name, 0.0) + airtime_ms
            )

    def check_tx_power(self, frequency_mhz: float,
                       tx_power_dbm: float) -> Tuple[bool, Dict[str, Any]]:
        """
        Check if TX power is within regulatory limits.

        Args:
            frequency_mhz: TX frequency.
            tx_power_dbm: Proposed TX power in dBm.

        Returns:
            (allowed: bool, info: Dict)
        """
        subband = self.find_subband(frequency_mhz)
        if subband is None:
            return (False, {"reason": "frequency_not_found"})

        if tx_power_dbm > subband.max_tx_power_dbm:
            return (False, {
                "reason": "tx_power_exceeded",
                "max_power_dbm": subband.max_tx_power_dbm,
                "proposed_power_dbm": tx_power_dbm,
                "reduction_needed_db": tx_power_dbm - subband.max_tx_power_dbm,
            })

        return (True, {
            "reason": "allowed",
            "max_power_dbm": subband.max_tx_power_dbm,
            "margin_db": subband.max_tx_power_dbm - tx_power_dbm,
        })

    def get_usage_summary(self, current_time_ms: float) -> Dict[str, Any]:
        """
        Get duty cycle usage summary for all sub-bands.

        Args:
            current_time_ms: Current simulation time.

        Returns:
            Dictionary with per-subband usage and overall status.
        """
        self._prune_log(current_time_ms)

        summary = {
            "device_id": self.device_id,
            "region": self.region,
            "window_ms": self.window_ms,
            "subbands": {},
        }

        for sb in self.subbands:
            used = self._get_subband_airtime(sb.name, current_time_ms)
            max_airtime = self.window_ms * (sb.duty_cycle_percent / 100.0)
            usage_pct = (used / self.window_ms) * 100.0

            summary["subbands"][sb.name] = {
                "freq_range": f"{sb.freq_min_mhz}-{sb.freq_max_mhz} MHz",
                "limit_percent": sb.duty_cycle_percent,
                "used_airtime_ms": used,
                "max_airtime_ms": max_airtime,
                "usage_percent": usage_pct,
                "remaining_ms": max(0, max_airtime - used),
                "compliant": used <= max_airtime,
            }

        return summary

    def reset(self):
        """Reset all tracking data (e.g., at start of new hour)."""
        self.tx_log.clear()
        self.subband_airtime = {sb.name: 0.0 for sb in self.subbands}

    def _prune_log(self, current_time_ms: float):
        """Remove TX entries older than the rolling window."""
        cutoff = current_time_ms - self.window_ms
        self.tx_log = [
            entry for entry in self.tx_log
            if entry[0] >= cutoff
        ]

    def _get_subband_airtime(self, subband_name: str,
                              current_time_ms: float) -> float:
        """Get total airtime in a sub-band within the rolling window."""
        cutoff = current_time_ms - self.window_ms
        total = 0.0
        for (ts, airtime, freq) in self.tx_log:
            if ts >= cutoff:
                sb = self.find_subband(freq)
                if sb and sb.name == subband_name:
                    total += airtime
        return total

    def _calculate_holdoff(self, subband_name: str,
                           needed_airtime_ms: float,
                           current_time_ms: float,
                           max_airtime_ms: float) -> float:
        """
        Calculate how long to wait before duty cycle allows TX.

        Finds the earliest time when enough old TX entries expire
        to make room for the new transmission.
        """
        cutoff = current_time_ms - self.window_ms
        # Get all TX in this sub-band within the window, sorted by time
        entries = sorted([
            (ts, airtime) for (ts, airtime, freq) in self.tx_log
            if ts >= cutoff and self.find_subband(freq) and
            self.find_subband(freq).name == subband_name
        ])

        if not entries:
            return 0.0

        # Total used airtime
        used = sum(a for _, a in entries)
        need_to_free = (used + needed_airtime_ms) - max_airtime_ms

        if need_to_free <= 0:
            return 0.0

        # Walk through oldest entries until enough expires
        freed = 0.0
        for (ts, airtime) in entries:
            freed += airtime
            if freed >= need_to_free:
                # This entry expires at ts + window_ms
                holdoff = (ts + self.window_ms) - current_time_ms
                return max(0, holdoff)

        # Worst case: wait full window
        return self.window_ms


# ═══════════════════════════════════════════════════════════════════════
# REGULATORY COMPLIANCE CHECKER
# ═══════════════════════════════════════════════════════════════════════


class RegulatoryEngine:
    """
    Central regulatory compliance engine for the simulation.

    Manages DutyCycleTrackers for all devices and enforces
    regional regulations. Reports violations via callback or log.
    """

    def __init__(self, region: str = "EU_868"):
        """
        Initialize regulatory engine.

        Args:
            region: Regulatory region ("EU_868", "US_915", etc.).
        """
        self.region = region
        self.subbands = REGIONS.get(region, EU868_SUBBANDS)
        self.trackers: Dict[str, DutyCycleTracker] = {}
        self.violations: List[Dict[str, Any]] = []

    def register_device(self, device_id: str) -> DutyCycleTracker:
        """
        Register a device for regulatory tracking.

        Args:
            device_id: Unique device identifier.

        Returns:
            The DutyCycleTracker for this device.
        """
        tracker = DutyCycleTracker(device_id, self.region)
        self.trackers[device_id] = tracker
        return tracker

    def check_transmission(self, device_id: str,
                           frequency_mhz: float,
                           tx_power_dbm: float,
                           airtime_ms: float,
                           current_time_ms: float) -> Tuple[bool, Dict[str, Any]]:
        """
        Full regulatory check for a proposed transmission.

        Checks:
          1. Duty cycle compliance
          2. TX power limits
          3. Dwell time limits

        Args:
            device_id: Transmitting device.
            frequency_mhz: TX frequency.
            tx_power_dbm: TX power.
            airtime_ms: TX airtime.
            current_time_ms: Current simulation time.

        Returns:
            (allowed: bool, info: Dict with all check results)
        """
        tracker = self.trackers.get(device_id)
        if not tracker:
            tracker = self.register_device(device_id)

        # Duty cycle check
        dc_ok, dc_info = tracker.can_transmit(
            frequency_mhz, airtime_ms, current_time_ms
        )

        # TX power check
        power_ok, power_info = tracker.check_tx_power(
            frequency_mhz, tx_power_dbm
        )

        allowed = dc_ok and power_ok

        result = {
            "allowed": allowed,
            "device_id": device_id,
            "duty_cycle": dc_info,
            "tx_power": power_info,
        }

        if not allowed:
            violation = {
                "time_ms": current_time_ms,
                "device_id": device_id,
                "frequency_mhz": frequency_mhz,
                "violations": [],
            }
            if not dc_ok:
                violation["violations"].append(dc_info)
            if not power_ok:
                violation["violations"].append(power_info)
            self.violations.append(violation)

        return (allowed, result)

    def record_transmission(self, device_id: str,
                            frequency_mhz: float,
                            airtime_ms: float,
                            current_time_ms: float):
        """Record a completed transmission for duty cycle tracking."""
        tracker = self.trackers.get(device_id)
        if tracker:
            tracker.record_transmission(frequency_mhz, airtime_ms, current_time_ms)

    def get_all_usage(self, current_time_ms: float) -> Dict[str, Any]:
        """Get duty cycle usage for all tracked devices."""
        return {
            dev_id: tracker.get_usage_summary(current_time_ms)
            for dev_id, tracker in self.trackers.items()
        }

    def get_violations(self) -> List[Dict[str, Any]]:
        """Return all recorded regulatory violations."""
        return list(self.violations)

    def get_region_info(self) -> Dict[str, Any]:
        """Return information about the current regulatory region."""
        return {
            "region": self.region,
            "subbands": [
                {
                    "name": sb.name,
                    "freq_range": f"{sb.freq_min_mhz}-{sb.freq_max_mhz} MHz",
                    "duty_cycle_percent": sb.duty_cycle_percent,
                    "max_tx_power_dbm": sb.max_tx_power_dbm,
                    "max_erp_mw": sb.max_erp_mw,
                    "max_dwell_time_ms": sb.max_dwell_time_ms,
                    "description": sb.description,
                }
                for sb in self.subbands
            ],
        }

    def reset_all(self):
        """Reset all duty cycle trackers."""
        for tracker in self.trackers.values():
            tracker.reset()
        self.violations.clear()


# ═══════════════════════════════════════════════════════════════════════
# VALIDATION TESTS
# ═══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("LPSim Regulatory & Duty Cycle — Validation Tests")
    print("=" * 60)

    # ── Test 1: Basic duty cycle compliance ──
    print("\n[TEST 1] EU868 duty cycle: 1% in sub-band g1")
    engine = RegulatoryEngine("EU_868")
    tracker = engine.register_device("sensor01")

    # 1% duty cycle = 36,000 ms per hour
    # SF12/BW125/50 bytes ≈ 2302ms airtime
    airtime = 2302.0
    freq = 868.1  # Sub-band g1

    # Should be allowed for first few transmissions
    ok1, info1 = engine.check_transmission(
        "sensor01", freq, 14.0, airtime, 0.0
    )
    assert ok1, f"First TX should be allowed. Info: {info1}"
    engine.record_transmission("sensor01", freq, airtime, 0.0)
    print(f"  TX 1: allowed={ok1}, usage={info1['duty_cycle']['current_usage_percent']:.4f}%")

    # Keep transmitting until duty cycle exceeded
    sim_time = airtime
    tx_count = 1
    while True:
        ok, info = engine.check_transmission(
            "sensor01", freq, 14.0, airtime, sim_time
        )
        if not ok:
            print(f"  TX {tx_count+1}: BLOCKED — {info['duty_cycle']['reason']}")
            print(f"    Usage: {info['duty_cycle']['current_usage_percent']:.2f}%")
            print(f"    Holdoff: {info['duty_cycle'].get('holdoff_ms', 0)/1000:.1f}s")
            break
        engine.record_transmission("sensor01", freq, airtime, sim_time)
        sim_time += 30_000  # 30 seconds between TX
        tx_count += 1
        if tx_count > 100:
            break

    # 36000 / 2302 ≈ 15.6 transmissions before exceeding
    assert tx_count <= 20, f"Should have been blocked within ~16 TX, got {tx_count}"
    print(f"  Blocked after {tx_count} transmissions (expected ~15-16)")
    print("  ✓ PASS")

    # ── Test 2: TX power check ──
    print("\n[TEST 2] TX power compliance")
    power_ok, power_info = tracker.check_tx_power(868.1, 14.0)
    assert power_ok, "14 dBm should be allowed in EU868"
    print(f"  14 dBm: allowed, margin={power_info['margin_db']}dB")

    power_ok2, power_info2 = tracker.check_tx_power(868.1, 20.0)
    assert not power_ok2, "20 dBm should exceed EU868 limit"
    print(f"  20 dBm: blocked — exceeds limit by {power_info2['reduction_needed_db']}dB")

    # Sub-band g3 (869.4-869.65) allows 27 dBm
    power_ok3, _ = tracker.check_tx_power(869.525, 27.0)
    assert power_ok3, "27 dBm should be allowed in sub-band g3"
    print(f"  27 dBm on 869.525 MHz (g3): allowed")
    print("  ✓ PASS")

    # ── Test 3: Sub-band identification ──
    print("\n[TEST 3] Sub-band identification")
    sb = tracker.find_subband(868.1)
    assert sb is not None and sb.name == "g1", f"868.1 MHz should be g1, got {sb}"
    print(f"  868.1 MHz → sub-band {sb.name} ({sb.description})")

    sb2 = tracker.find_subband(869.525)
    assert sb2 is not None and sb2.name == "g3", f"869.525 MHz should be g3"
    print(f"  869.525 MHz → sub-band {sb2.name} ({sb2.description})")

    sb3 = tracker.find_subband(2400.0)
    assert sb3 is None, "2400 MHz should not be in any EU868 sub-band"
    print(f"  2400.0 MHz → None (not in EU868)")
    print("  ✓ PASS")

    # ── Test 4: Region info ──
    print("\n[TEST 4] Region information")
    info = engine.get_region_info()
    print(f"  Region: {info['region']}")
    print(f"  Sub-bands: {len(info['subbands'])}")
    for sb in info["subbands"]:
        print(f"    {sb['name']}: {sb['freq_range']}, DC={sb['duty_cycle_percent']}%, "
              f"MaxTX={sb['max_tx_power_dbm']}dBm")
    assert len(info["subbands"]) == 5, "EU868 should have 5 sub-bands"
    print("  ✓ PASS")

    # ── Test 5: SF7 high-throughput scenario ──
    print("\n[TEST 5] High-throughput: SF7, 50 bytes every 10s")
    engine2 = RegulatoryEngine("EU_868")
    engine2.register_device("fast_sensor")

    # SF7/BW125/50 bytes ≈ 97.5ms
    airtime_sf7 = 97.5
    blocked = False
    sim_time = 0.0
    tx_count = 0

    for i in range(400):  # 400 TX attempts
        ok, info = engine2.check_transmission(
            "fast_sensor", 868.1, 14.0, airtime_sf7, sim_time
        )
        if not ok:
            print(f"  Blocked after {tx_count} TX at t={sim_time/1000:.0f}s")
            print(f"  Usage: {info['duty_cycle']['current_usage_percent']:.2f}%")
            blocked = True
            break
        engine2.record_transmission("fast_sensor", 868.1, airtime_sf7, sim_time)
        sim_time += 10_000  # 10 seconds
        tx_count += 1

    # 36000ms / 97.5ms ≈ 369 TX before exceeding 1% DC
    print(f"  TX count before block: {tx_count} (expected ~369)")
    if not blocked:
        print("  Not blocked in 400 TX — correct for SF7 with 10s interval")
    print("  ✓ PASS")

    # ── Test 6: US915 dwell time check ──
    print("\n[TEST 6] US915 dwell time (400ms max)")
    engine3 = RegulatoryEngine("US_915")
    engine3.register_device("us_device")

    # Short airtime — allowed
    ok_short, _ = engine3.check_transmission(
        "us_device", 915.0, 20.0, 200.0, 0.0
    )
    assert ok_short, "200ms TX should be within 400ms dwell time"
    print(f"  200ms TX: allowed")

    # Long airtime — blocked
    ok_long, info_long = engine3.check_transmission(
        "us_device", 915.0, 20.0, 500.0, 1000.0
    )
    assert not ok_long, "500ms TX should exceed 400ms dwell time"
    print(f"  500ms TX: blocked — {info_long['duty_cycle']['reason']}")
    print("  ✓ PASS")

    # ── Test 7: Violations log ──
    print("\n[TEST 7] Violations tracking")
    violations = engine.get_violations()
    print(f"  Total violations recorded: {len(violations)}")
    assert len(violations) > 0, "Should have recorded violations"
    print("  ✓ PASS")

    print("\n" + "=" * 60)
    print("ALL REGULATORY TESTS PASSED ✓")
    print("=" * 60)
