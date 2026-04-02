"""
Regulatory Compliance Engine
============================

Enforces regional radio rules (frequency, TX power, duty cycle)
and provides compliance diagnostics for the simulator and GUI.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional, Tuple, Any

from core.models import DeviceConfig, WirelessTechnology

class RegulationDatabase:
    """
    Contains all regional wireless regulations.
    Each region defines frequency bands with power limits
    and duty cycle constraints.
    """
    
    REGIONS = {
        "EU_868": {
            "name": "Europe (ETSI EN 300 220)",
            "bands": [
                {
                    "name": "g (863-870 general)",
                    "freq_start_mhz": 863.0,
                    "freq_end_mhz": 870.0,
                    "max_power_dbm": 14,
                    "max_power_erp_mw": 25,
                    "duty_cycle_percent": 1.0,
                    "duty_cycle_window_ms": 3600000,
                    "notes": "Default sub-band, 1% DC"
                },
                {
                    "name": "g1 (868.0-868.6)",
                    "freq_start_mhz": 868.0,
                    "freq_end_mhz": 868.6,
                    "max_power_dbm": 14,
                    "max_power_erp_mw": 25,
                    "duty_cycle_percent": 1.0,
                    "duty_cycle_window_ms": 3600000,
                    "notes": "LoRaWAN default channels"
                },
                {
                    "name": "g2 (868.7-869.2)",
                    "freq_start_mhz": 868.7,
                    "freq_end_mhz": 869.2,
                    "max_power_dbm": 14,
                    "max_power_erp_mw": 25,
                    "duty_cycle_percent": 0.1,
                    "duty_cycle_window_ms": 3600000,
                    "notes": "Very restrictive 0.1% DC"
                },
                {
                    "name": "g3 (869.4-869.65)",
                    "freq_start_mhz": 869.4,
                    "freq_end_mhz": 869.65,
                    "max_power_dbm": 27,
                    "max_power_erp_mw": 500,
                    "duty_cycle_percent": 10.0,
                    "duty_cycle_window_ms": 3600000,
                    "notes": "High power sub-band, 10% DC"
                },
                {
                    "name": "g4 (869.7-870.0)",
                    "freq_start_mhz": 869.7,
                    "freq_end_mhz": 870.0,
                    "max_power_dbm": 14,
                    "max_power_erp_mw": 25,
                    "duty_cycle_percent": 1.0,
                    "duty_cycle_window_ms": 3600000,
                    "notes": "LoRaWAN RX2 nearby"
                }
            ]
        },
        "EU_433": {
            "name": "Europe 433 MHz (ETSI EN 300 220)",
            "bands": [
                {
                    "name": "433 ISM",
                    "freq_start_mhz": 433.05,
                    "freq_end_mhz": 434.79,
                    "max_power_dbm": 10,
                    "max_power_erp_mw": 10,
                    "duty_cycle_percent": 10.0,
                    "duty_cycle_window_ms": 3600000,
                    "notes": "433 MHz ISM band"
                }
            ]
        },
        "US_915": {
            "name": "United States (FCC Part 15.247)",
            "bands": [
                {
                    "name": "902-928 ISM",
                    "freq_start_mhz": 902.0,
                    "freq_end_mhz": 928.0,
                    "max_power_dbm": 30,
                    "max_power_erp_mw": 1000,
                    "duty_cycle_percent": 100.0,
                    "duty_cycle_window_ms": 3600000,
                    "fhss_required": True,
                    "min_hop_channels": 50,
                    "max_dwell_time_ms": 400,
                    "notes": "No strict DC but FHSS required"
                }
            ]
        },
        "IN_865": {
            "name": "India (WPC)",
            "bands": [
                {
                    "name": "865-867 ISM",
                    "freq_start_mhz": 865.0,
                    "freq_end_mhz": 867.0,
                    "max_power_dbm": 30,
                    "max_power_erp_mw": 1000,
                    "duty_cycle_percent": 1.0,
                    "duty_cycle_window_ms": 3600000,
                    "notes": "India LoRaWAN band"
                }
            ]
        },
        "AU_915": {
            "name": "Australia (ACMA)",
            "bands": [
                {
                    "name": "915-928",
                    "freq_start_mhz": 915.0,
                    "freq_end_mhz": 928.0,
                    "max_power_dbm": 30,
                    "duty_cycle_percent": 100.0,
                    "duty_cycle_window_ms": 3600000,
                    "notes": "No strict DC, FHSS allowed"
                }
            ]
        },
        "GLOBAL_2400": {
            "name": "Global 2.4 GHz ISM",
            "bands": [
                {
                    "name": "2.4 GHz ISM",
                    "freq_start_mhz": 2400.0,
                    "freq_end_mhz": 2483.5,
                    "max_power_dbm": 20,
                    "max_power_erp_mw": 100,
                    "duty_cycle_percent": 100.0,
                    "duty_cycle_window_ms": 3600000,
                    "notes": "No DC limit; used by Zigbee, BLE, WiFi"
                }
            ]
        }
    }

    @classmethod
    def get_region(cls, region_code: str) -> dict:
        """Get regulation data for a region."""
        return cls.REGIONS.get(region_code, cls.REGIONS["EU_868"])

    @classmethod
    def get_all_regions(cls) -> List[str]:
        """Return list of all supported region codes."""
        return list(cls.REGIONS.keys())

    @classmethod
    def find_band(cls, region_code: str, frequency_mhz: float) -> Optional[dict]:
        """Find the specific sub-band for a frequency."""
        region = cls.get_region(region_code)
        for band in region.get("bands", []):
            if band["freq_start_mhz"] <= frequency_mhz <= band["freq_end_mhz"]:
                return band
        return None

    @classmethod
    def get_max_power(cls, region_code: str, frequency_mhz: float) -> float:
        """Return max allowed TX power in dBm."""
        band = cls.find_band(region_code, frequency_mhz)
        return band["max_power_dbm"] if band else 0.0

    @classmethod
    def get_duty_cycle_limit(cls, region_code: str, frequency_mhz: float) -> float:
        """Return duty cycle limit as percentage."""
        band = cls.find_band(region_code, frequency_mhz)
        return band["duty_cycle_percent"] if band else 0.0


class DutyCycleTracker:
    """
    Tracks airtime usage per device per channel over
    a rolling time window (default 1 hour).
    """

    def __init__(self, window_ms: float = 3600000.0):
        self.window_ms = window_ms
        self.airtime_log: Dict[str, Dict[float, List[Tuple[float, float]]]] = {}

    @staticmethod
    def _freq_key(freq_mhz: float) -> float:
        """Normalize frequency keys to avoid float precision drift."""
        return round(float(freq_mhz), 6)

    def _prune_old_entries(self, device_id: str, freq_mhz: float, current_time_ms: float):
        if device_id not in self.airtime_log:
            return

        f_key = self._freq_key(freq_mhz)
        if f_key not in self.airtime_log[device_id]:
            return

        cutoff = current_time_ms - self.window_ms
        self.airtime_log[device_id][f_key] = [
            entry for entry in self.airtime_log[device_id][f_key]
            if entry[0] > cutoff
        ]

        if not self.airtime_log[device_id][f_key]:
            del self.airtime_log[device_id][f_key]
        if not self.airtime_log[device_id]:
            del self.airtime_log[device_id]

    def record_transmission(self, device_id: str, freq_mhz: float, airtime_ms: float, timestamp_ms: float):
        """Record a transmission's airtime."""
        if airtime_ms <= 0:
            return

        if device_id not in self.airtime_log:
            self.airtime_log[device_id] = {}

        f_key = self._freq_key(freq_mhz)
        if f_key not in self.airtime_log[device_id]:
            self.airtime_log[device_id][f_key] = []

        self.airtime_log[device_id][f_key].append((timestamp_ms, airtime_ms))

    def get_usage_percent(self, device_id: str, freq_mhz: float, current_time_ms: float) -> float:
        """
        Calculate current duty cycle usage as percentage.
        Only count transmissions within the rolling window.
        Clean up old entries outside the window.
        """
        f_key = self._freq_key(freq_mhz)
        if device_id not in self.airtime_log or f_key not in self.airtime_log[device_id]:
            return 0.0

        self._prune_old_entries(device_id, f_key, current_time_ms)

        if device_id not in self.airtime_log or f_key not in self.airtime_log[device_id]:
            return 0.0

        total_airtime = sum(log[1] for log in self.airtime_log[device_id][f_key])
        return (total_airtime / self.window_ms) * 100.0

    def can_transmit(self, device_id: str, freq_mhz: float, airtime_ms: float, current_time_ms: float, duty_cycle_limit_percent: float) -> Tuple[bool, float]:
        """
        Check if a transmission is allowed.
        Returns: (allowed, current_usage_percent)
        """
        if duty_cycle_limit_percent >= 100.0:
            return True, self.get_usage_percent(device_id, freq_mhz, current_time_ms)

        if duty_cycle_limit_percent <= 0:
            return False, self.get_usage_percent(device_id, freq_mhz, current_time_ms)

        current_usage = self.get_usage_percent(device_id, freq_mhz, current_time_ms)
        projected_usage = current_usage + ((airtime_ms / self.window_ms) * 100.0)
        return projected_usage <= duty_cycle_limit_percent, current_usage

    def get_holdoff_time_ms(
        self,
        device_id: str,
        freq_mhz: float,
        current_time_ms: float,
        duty_cycle_limit_percent: float,
        proposed_airtime_ms: float = 0.0,
    ) -> float:
        """
        If duty cycle exceeded, calculate how long to wait
        before transmission becomes legal again.
        """
        if duty_cycle_limit_percent >= 100.0:
            return 0.0

        f_key = self._freq_key(freq_mhz)
        if device_id not in self.airtime_log or f_key not in self.airtime_log[device_id]:
            return 0.0

        self._prune_old_entries(device_id, f_key, current_time_ms)
        entries = self.airtime_log.get(device_id, {}).get(f_key, [])
        if not entries:
            return 0.0

        max_airtime = self.window_ms * (duty_cycle_limit_percent / 100.0)
        if max_airtime <= 0:
            return float("inf")

        current_airtime = sum(a for _, a in entries)
        if current_airtime + proposed_airtime_ms <= max_airtime:
            return 0.0

        # Find the earliest expiry moment where usage becomes legal.
        sorted_entries = sorted(entries, key=lambda x: x[0])
        running_airtime = current_airtime
        for tx_time, tx_airtime in sorted_entries:
            expiry_time = tx_time + self.window_ms
            running_airtime -= tx_airtime
            if running_airtime + proposed_airtime_ms <= max_airtime:
                return max(0.0, expiry_time - current_time_ms)

        return max(0.0, sorted_entries[-1][0] + self.window_ms - current_time_ms)

    def get_all_usage(self, current_time_ms: float) -> Dict[str, Dict[float, float]]:
        """
        Return usage for ALL devices and channels.
        For GUI display of duty cycle gauges.
        """
        usage: Dict[str, Dict[float, float]] = {}
        device_ids = list(self.airtime_log.keys())
        for dev in device_ids:
            freq_map = self.airtime_log.get(dev, {})
            if not freq_map:
                continue
            usage[dev] = {}
            for freq in list(freq_map.keys()):
                usage[dev][freq] = self.get_usage_percent(dev, freq, current_time_ms)
        return usage

    def reset(self):
        """Clear all tracking data."""
        self.airtime_log.clear()


class RegulatoryEngine:
    """
    Main regulatory compliance engine.
    Integrates RegulationDatabase + DutyCycleTracker.
    """

    def __init__(self, region_code: str = "EU_868"):
        self.region_code = region_code
        self.region = RegulationDatabase.get_region(region_code)
        self.duty_tracker = DutyCycleTracker()
        self.violations: List[Dict[str, Any]] = []
        self.warnings: List[Dict[str, Any]] = []

    @staticmethod
    def _technology_frequency_hint(technology: WirelessTechnology) -> Optional[Tuple[float, float]]:
        """
        Return a coarse expected frequency range by technology.
        This is intentionally permissive and only used for warnings.
        """
        if technology in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN, WirelessTechnology.ZWAVE):
            return (400.0, 1000.0)
        if technology in (
            WirelessTechnology.ZIGBEE,
            WirelessTechnology.BLE,
            WirelessTechnology.BLE_MESH,
            WirelessTechnology.THREAD,
            WirelessTechnology.WIFI_HALOW,
        ):
            return (2300.0, 2500.0)
        return None

    def validate_device_config(self, config: DeviceConfig) -> List[Dict[str, Any]]:
        """
        Check if a device configuration is legal BEFORE simulation.

        Checks:
        1. Is frequency within an allowed band?
        2. Is TX power within band's max power?
        3. Is the technology appropriate for this band?
        """
        issues: List[Dict[str, Any]] = []
        band = RegulationDatabase.find_band(self.region_code, config.frequency_mhz)

        if not band:
            issues.append({
                "severity": "error",
                "message": f"Frequency {config.frequency_mhz}MHz is not allowed in {self.region_code}",
                "parameter": "frequency_mhz",
                "current_value": config.frequency_mhz,
                "limit_value": None
            })
            return issues

        if config.tx_power_dbm > band["max_power_dbm"]:
            issues.append({
                "severity": "error",
                "message": f"TX Power exceeds allowed limit in {self.region_code} ({band['max_power_dbm']}dBm)",
                "parameter": "tx_power_dbm",
                "current_value": config.tx_power_dbm,
                "limit_value": band["max_power_dbm"]
            })

        expected = self._technology_frequency_hint(config.technology)
        if expected and not (expected[0] <= config.frequency_mhz <= expected[1]):
            issues.append({
                "severity": "warning",
                "message": (
                    f"Technology {config.technology.name} usually operates in "
                    f"{expected[0]}-{expected[1]} MHz, but configured at {config.frequency_mhz} MHz"
                ),
                "parameter": "technology",
                "current_value": config.technology.name,
                "limit_value": f"{expected[0]}-{expected[1]} MHz",
            })

        if band.get("fhss_required") and config.technology in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN):
            issues.append({
                "severity": "warning",
                "message": (
                    "Region requires FHSS-style operation for unrestricted duty usage; "
                    "single-channel operation may not reflect compliant deployment"
                ),
                "parameter": "frequency_mhz",
                "current_value": config.frequency_mhz,
                "limit_value": band.get("min_hop_channels", "N/A"),
            })

        return issues

    def validate_transmission(self, device_id: str, freq_mhz: float, tx_power_dbm: float, airtime_ms: float, current_time_ms: float) -> Dict[str, Any]:
        """
        Check if a specific transmission is legal.
        Called by engine before each TX event.
        """
        band = RegulationDatabase.find_band(self.region_code, freq_mhz)
        if not band:
            result = {
                "allowed": False, "power_ok": False, "duty_cycle_ok": False, "frequency_ok": False,
                "current_duty_percent": 0.0, "duty_limit_percent": 0.0, "holdoff_ms": 0.0,
                "violations": ["Frequency out of band"], "warnings": []
            }
            self.violations.append({
                "device_id": device_id,
                "time_ms": current_time_ms,
                "frequency_mhz": freq_mhz,
                "type": "frequency",
                "message": "Frequency out of band",
            })
            return result

        power_ok = tx_power_dbm <= band["max_power_dbm"]
        duty_limit = band["duty_cycle_percent"]
        allowed_dc, current_dc = self.duty_tracker.can_transmit(device_id, freq_mhz, airtime_ms, current_time_ms, duty_limit)

        violations = []
        warnings = []

        if not power_ok:
            violations.append(f"Power {tx_power_dbm}dBm exceeds limit {band['max_power_dbm']}dBm")
        if not allowed_dc:
            projected = current_dc + ((airtime_ms / self.duty_tracker.window_ms) * 100.0)
            violations.append(f"Duty cycle exceeded ({projected:.3f}% > {duty_limit}%)")

        if band.get("fhss_required"):
            warnings.append("Band expects frequency hopping / dwell-time constraints")

        if band.get("max_dwell_time_ms", 0) > 0 and airtime_ms > band["max_dwell_time_ms"]:
            warnings.append(
                f"Airtime {airtime_ms:.2f}ms exceeds dwell reference {band['max_dwell_time_ms']}ms"
            )

        if violations:
            for msg in violations:
                violation_type = "power" if "Power" in msg else "duty_cycle"
                self.violations.append({
                    "device_id": device_id,
                    "time_ms": current_time_ms,
                    "frequency_mhz": freq_mhz,
                    "type": violation_type,
                    "message": msg,
                })

        for msg in warnings:
            self.warnings.append({
                "device_id": device_id,
                "time_ms": current_time_ms,
                "frequency_mhz": freq_mhz,
                "message": msg,
            })

        return {
            "allowed": power_ok and allowed_dc,
            "power_ok": power_ok,
            "duty_cycle_ok": allowed_dc,
            "frequency_ok": True,
            "current_duty_percent": current_dc,
            "duty_limit_percent": duty_limit,
            "holdoff_ms": self.duty_tracker.get_holdoff_time_ms(
                device_id,
                freq_mhz,
                current_time_ms,
                duty_limit,
                proposed_airtime_ms=airtime_ms,
            ) if not allowed_dc else 0.0,
            "violations": violations,
            "warnings": warnings,
            "band": dict(band),
        }

    def record_transmission(self, device_id: str, freq_mhz: float, airtime_ms: float, current_time_ms: float):
        """Record a completed transmission for duty cycle tracking."""
        self.duty_tracker.record_transmission(device_id, freq_mhz, airtime_ms, current_time_ms)

    def get_duty_cycle_display(self, current_time_ms: float) -> Dict[str, Any]:
        """Return data for GUI duty cycle gauges."""
        display = {}
        for dev, usage in self.duty_tracker.get_all_usage(current_time_ms).items():
            display[dev] = {}
            for freq, percent in usage.items():
                band = RegulationDatabase.find_band(self.region_code, freq)
                limit = band["duty_cycle_percent"] if band else 0.0
                status = "ok" if percent < limit * 0.8 else "warning" if percent <= limit else "exceeded"
                display[dev][freq] = {
                    "usage_percent": percent,
                    "limit_percent": limit,
                    "status": status,
                    "band": band.get("name", "unknown") if band else "unknown",
                }
        return display

    def get_violation_report(self) -> Dict[str, Any]:
        """
        Generate a complete regulatory compliance report.
        """
        by_device: Dict[str, int] = defaultdict(int)
        by_type: Dict[str, int] = defaultdict(int)
        recommendations: List[str] = []

        for item in self.violations:
            by_device[item["device_id"]] += 1
            by_type[item.get("type", "unknown")] += 1

        for item in self.violations:
            dev_id = item.get("device_id", "unknown")
            msg = item.get("message", "")
            if item.get("type") == "duty_cycle":
                recommendations.append(
                    f"Device {dev_id}: Reduce airtime (lower SF / payload / TX interval) to stay within duty-cycle limits"
                )
            elif item.get("type") == "power":
                recommendations.append(
                    f"Device {dev_id}: Reduce TX power to the regional band limit"
                )
            elif item.get("type") == "frequency":
                recommendations.append(
                    f"Device {dev_id}: Move to a legal frequency for region {self.region_code}"
                )
            if "g2" in msg:
                recommendations.append("Consider moving traffic from g2 to g3/g1 to avoid strict 0.1% duty-cycle bottleneck")

        # De-duplicate while preserving order.
        deduped = list(dict.fromkeys(recommendations))

        return {
            "region": self.region_code,
            "total_violations": len(self.violations),
            "total_warnings": len(self.warnings),
            "violations_by_device": dict(by_device),
            "violations_by_type": dict(by_type),
            "recommendations": deduped,
        }

    def change_region(self, new_region_code: str):
        """Switch regulatory region. Resets all counters."""
        self.region_code = new_region_code
        self.region = RegulationDatabase.get_region(new_region_code)
        self.duty_tracker.reset()
        self.violations.clear()
        self.warnings.clear()

    def get_region_info_display(self) -> str:
        """Return formatted region info for GUI tooltip."""
        info = f"Region: {self.region['name']} ({self.region_code})\nAvailable Bands:\n"
        for band in self.region.get("bands", []):
            line = (
                f"- {band['name']}: {band['freq_start_mhz']}-{band['freq_end_mhz']} MHz, "
                f"max {band['max_power_dbm']} dBm, DC {band['duty_cycle_percent']}%"
            )
            if "max_dwell_time_ms" in band:
                line += f", dwell <= {band['max_dwell_time_ms']} ms"
            if band.get("fhss_required"):
                line += ", FHSS expected"
            info += line + "\n"
        return info


if __name__ == "__main__":
    print("=" * 70)
    print("RegulatoryEngine Validation Tests")
    print("=" * 70)

    # Test 1: EU_868, 868.1 MHz, 14dBm should be legal
    reg = RegulatoryEngine("EU_868")
    out = reg.validate_transmission(
        device_id="S1",
        freq_mhz=868.1,
        tx_power_dbm=14.0,
        airtime_ms=1000.0,
        current_time_ms=0.0,
    )
    print(f"Test 1 legal TX: allowed={out['allowed']}")
    assert out["allowed"] is True

    # Test 2: EU_868, 868.1 MHz, 20dBm should violate power
    out = reg.validate_transmission(
        device_id="S1",
        freq_mhz=868.1,
        tx_power_dbm=20.0,
        airtime_ms=1000.0,
        current_time_ms=1000.0,
    )
    print(f"Test 2 power violation: allowed={out['allowed']}, violations={out['violations']}")
    assert out["allowed"] is False
    assert any("Power" in msg for msg in out["violations"])

    # Test 3: duty cycle boundary for EU 1% over 1 hour
    reg = RegulatoryEngine("EU_868")
    for i in range(36):
        now = float(i) * 10000.0
        ok = reg.validate_transmission("S_DC", 868.1, 14.0, 1000.0, now)["allowed"]
        assert ok is True
        reg.record_transmission("S_DC", 868.1, 1000.0, now)

    usage = reg.duty_tracker.get_usage_percent("S_DC", 868.1, 3599999.0)
    print(f"Test 3a usage after 36 TX: {usage:.4f}%")
    assert abs(usage - 1.0) < 0.0001

    out = reg.validate_transmission("S_DC", 868.1, 14.0, 1000.0, 3599999.0)
    print(f"Test 3b 37th TX allowed={out['allowed']}, holdoff_ms={out['holdoff_ms']:.1f}")
    assert out["allowed"] is False

    # Test 4: US_915 no duty cycle blocking by DC
    reg_us = RegulatoryEngine("US_915")
    for i in range(300):
        now = float(i) * 200.0
        out = reg_us.validate_transmission("US1", 915.0, 30.0, 350.0, now)
        assert out["duty_cycle_ok"] is True
        reg_us.record_transmission("US1", 915.0, 350.0, now)
    print("Test 4 US_915 duty-cycle behavior: PASS")

    # Test 5: region switch resets counters
    reg.change_region("US_915")
    post_reset_usage = reg.duty_tracker.get_usage_percent("S_DC", 868.1, 3600000.0)
    print(f"Test 5 region switch reset usage={post_reset_usage:.4f}%")
    assert post_reset_usage == 0.0

    print("All regulatory validation tests passed")
