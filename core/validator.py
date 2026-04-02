"""Simulation configuration validator with actionable results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List

from core.models import (
    Connection,
    DeviceConfig,
    DeviceType,
    MACProtocol,
    WirelessTechnology,
)


@dataclass
class ValidationResult:
    """Single validation outcome entry."""

    passed: bool
    severity: str
    parameter: str
    message: str
    solution: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "passed": self.passed,
            "severity": self.severity,
            "parameter": self.parameter,
            "message": self.message,
            "solution": self.solution,
        }


class ConfigValidator:
    """Centralized config checks used by engine preflight."""

    VALID_SF = set(range(7, 13))
    VALID_BW_KHZ = {7.8, 10.4, 15.6, 20.8, 31.25, 41.7, 62.5, 125.0, 250.0, 500.0}
    VALID_CODING_RATES = {"4/5", "4/6", "4/7", "4/8"}

    @classmethod
    def validate_topology(
        cls,
        devices: Dict[str, DeviceConfig],
        connections: Dict[str, Connection],
        region: str,
    ) -> List[ValidationResult]:
        results: List[ValidationResult] = []

        if not devices:
            results.append(
                ValidationResult(
                    passed=False,
                    severity="error",
                    parameter="topology.devices",
                    message="No devices configured for simulation.",
                    solution="Add at least one device before starting simulation.",
                )
            )
            return results

        gateway_count = sum(1 for d in devices.values() if d.device_type == DeviceType.GATEWAY)
        if gateway_count == 0:
            results.append(
                ValidationResult(
                    passed=False,
                    severity="warning",
                    parameter="topology.gateway",
                    message="No gateway device detected.",
                    solution="Add a gateway for realistic uplink reception and network metrics.",
                )
            )

        for dev_id, dev in devices.items():
            results.extend(cls.validate_device(dev_id, dev, region))

        for conn_id, conn in connections.items():
            results.extend(cls._validate_connection(conn_id, conn, devices))

        return results

    @classmethod
    def validate_device(cls, dev_id: str, dev: DeviceConfig, region: str) -> List[ValidationResult]:
        out: List[ValidationResult] = []
        prefix = f"device.{dev_id}"

        if dev.technology in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN):
            if dev.spreading_factor not in cls.VALID_SF:
                out.append(
                    ValidationResult(
                        passed=False,
                        severity="error",
                        parameter=f"{prefix}.spreading_factor",
                        message=f"Invalid SF={dev.spreading_factor}; expected 7-12.",
                        solution="Set spreading factor between SF7 and SF12.",
                    )
                )

            if float(dev.bandwidth_khz) not in cls.VALID_BW_KHZ:
                out.append(
                    ValidationResult(
                        passed=False,
                        severity="error",
                        parameter=f"{prefix}.bandwidth_khz",
                        message=f"Unsupported LoRa bandwidth {dev.bandwidth_khz} kHz.",
                        solution="Use one of 125, 250, 500 kHz (or other valid LoRa BW values).",
                    )
                )

            if dev.coding_rate not in cls.VALID_CODING_RATES:
                out.append(
                    ValidationResult(
                        passed=False,
                        severity="error",
                        parameter=f"{prefix}.coding_rate",
                        message=f"Invalid coding rate '{dev.coding_rate}'.",
                        solution="Use coding rates 4/5, 4/6, 4/7, or 4/8.",
                    )
                )

            if region.upper().startswith("EU") and not (863.0 <= dev.frequency_mhz <= 870.0):
                out.append(
                    ValidationResult(
                        passed=False,
                        severity="warning",
                        parameter=f"{prefix}.frequency_mhz",
                        message=f"Frequency {dev.frequency_mhz:.3f} MHz is outside EU868 ISM band.",
                        solution="Use 863-870 MHz for EU868, or switch simulation region to match device profile.",
                    )
                )

        if dev.device_type != DeviceType.GATEWAY and (dev.tx_power_dbm < 2.0 or dev.tx_power_dbm > 20.0):
            out.append(
                ValidationResult(
                    passed=False,
                    severity="error",
                    parameter=f"{prefix}.tx_power_dbm",
                    message=f"TX power {dev.tx_power_dbm:.1f} dBm is outside 2-20 dBm.",
                    solution="Set TX power between 2 and 20 dBm.",
                )
            )

        if dev.packet_size_bytes <= 0 or dev.packet_size_bytes > 255:
            out.append(
                ValidationResult(
                    passed=False,
                    severity="warning",
                    parameter=f"{prefix}.packet_size_bytes",
                    message=f"Packet size {dev.packet_size_bytes} bytes is unusual for LPWAN traffic.",
                    solution="Use packet sizes in 1-255 bytes; prefer <= 51 for many LoRaWAN DRs.",
                )
            )

        if dev.device_type != DeviceType.GATEWAY and (dev.duty_cycle_percent <= 0.0 or dev.duty_cycle_percent > 100.0):
            out.append(
                ValidationResult(
                    passed=False,
                    severity="error",
                    parameter=f"{prefix}.duty_cycle_percent",
                    message=f"Duty cycle {dev.duty_cycle_percent}% is invalid.",
                    solution="Set duty cycle percent between 0 and 100.",
                )
            )

        if dev.battery_capacity_mah <= 0.0:
            out.append(
                ValidationResult(
                    passed=False,
                    severity="error",
                    parameter=f"{prefix}.battery_capacity_mah",
                    message="Battery capacity must be positive.",
                    solution="Set battery capacity to a realistic positive value (e.g., 225 mAh).",
                )
            )

        if dev.mac_protocol == MACProtocol.CSMA_CA and dev.technology == WirelessTechnology.LORAWAN:
            out.append(
                ValidationResult(
                    passed=False,
                    severity="warning",
                    parameter=f"{prefix}.mac_protocol",
                    message="CSMA/CA is atypical for LoRaWAN class A operation.",
                    solution="Prefer ALOHA-like MAC for LoRaWAN unless modeling custom firmware behavior.",
                )
            )

        return out

    @staticmethod
    def _validate_connection(
        conn_id: str,
        conn: Connection,
        devices: Dict[str, DeviceConfig],
    ) -> Iterable[ValidationResult]:
        prefix = f"connection.{conn_id}"

        if conn.device_a_id not in devices:
            yield ValidationResult(
                passed=False,
                severity="error",
                parameter=f"{prefix}.device_a_id",
                message=f"Connection references missing device '{conn.device_a_id}'.",
                solution="Remove the connection or recreate the referenced device.",
            )

        if conn.device_b_id not in devices:
            yield ValidationResult(
                passed=False,
                severity="error",
                parameter=f"{prefix}.device_b_id",
                message=f"Connection references missing device '{conn.device_b_id}'.",
                solution="Remove the connection or recreate the referenced device.",
            )

        if conn.device_a_id == conn.device_b_id:
            yield ValidationResult(
                passed=False,
                severity="error",
                parameter=f"{prefix}.loopback",
                message="Connection loops to the same device.",
                solution="Connect two distinct devices.",
            )
