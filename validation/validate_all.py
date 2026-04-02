#!/usr/bin/env python3
"""LPSim validation suite.

Runnable as:
- python validation/validate_all.py
- python -m validation.validate_all
"""

from __future__ import annotations

import math
import random
import statistics
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from PyQt5.QtCore import QCoreApplication


@dataclass
class CheckResult:
    name: str
    passed: bool
    details: str


def _safe_imports() -> Tuple[Dict[str, Any], List[str]]:
    errors: List[str] = []
    imports: Dict[str, Any] = {}

    try:
        from core.radio import RadioModel

        imports["RadioModel"] = RadioModel
    except Exception as exc:
        errors.append(f"Import failed: core.radio.RadioModel -> {exc}")

    try:
        from core.energy import EnergyModel, RVBatteryModel

        imports["EnergyModel"] = EnergyModel
        imports["RVBatteryModel"] = RVBatteryModel
    except Exception as exc:
        errors.append(f"Import failed: core.energy.EnergyModel/RVBatteryModel -> {exc}")

    try:
        from core.engine import SimulationEngine

        imports["SimulationEngine"] = SimulationEngine
    except Exception as exc:
        errors.append(f"Import failed: core.engine.SimulationEngine -> {exc}")

    try:
        from core.models import DeviceConfig, DeviceType, Connection, PropagationModel

        imports["DeviceConfig"] = DeviceConfig
        imports["DeviceType"] = DeviceType
        imports["Connection"] = Connection
        imports["PropagationModel"] = PropagationModel
    except Exception as exc:
        errors.append(
            "Import failed: core.models.DeviceConfig/DeviceType/Connection/PropagationModel"
            f" -> {exc}"
        )

    return imports, errors


def _ensure_qapp() -> QCoreApplication:
    app = QCoreApplication.instance()
    if app is None:
        app = QCoreApplication([])
    return app


def run_test_1_semtech_airtime(imports: Dict[str, Any]) -> Tuple[List[CheckResult], List[Dict[str, Any]], str]:
    RadioModel = imports["RadioModel"]

    vectors = [
        ("SF7/BW125/CR5/10B", 7, 125.0, "4/5", 10, 8, 41.22),
        ("SF7/BW125/CR5/50B", 7, 125.0, "4/5", 50, 8, 72.19),
        ("SF7/BW250/CR5/50B", 7, 250.0, "4/5", 50, 8, 36.10),
        ("SF9/BW125/CR5/10B", 9, 125.0, "4/5", 10, 8, 164.86),
        ("SF9/BW125/CR5/50B", 9, 125.0, "4/5", 50, 8, 226.30),
        ("SF12/BW125/CR5/10B", 12, 125.0, "4/5", 10, 8, 991.23),
        ("SF12/BW125/CR5/50B", 12, 125.0, "4/5", 50, 8, 1482.75),
        ("SF12/BW125/CR8/50B", 12, 125.0, "4/8", 50, 8, 1810.43),
    ]

    checks: List[CheckResult] = []
    rows: List[Dict[str, Any]] = []
    max_error = 0.0

    for label, sf, bw, cr, payload, preamble, expected in vectors:
        actual = RadioModel.calculate_lora_airtime(
            payload_bytes=payload,
            spreading_factor=sf,
            bandwidth_khz=bw,
            coding_rate_str=cr,
            preamble_symbols=preamble,
        )
        err = abs(actual - expected) / expected * 100.0
        max_error = max(max_error, err)
        ok = err <= 2.0
        checks.append(
            CheckResult(
                name=f"airtime_{label}",
                passed=ok,
                details=(
                    "function=RadioModel.calculate_lora_airtime, "
                    f"params=(payload_bytes={payload}, spreading_factor={sf}, "
                    f"bandwidth_khz={bw}, coding_rate_str='{cr}', preamble_symbols={preamble}), "
                    f"expected={expected:.2f}ms, actual={actual:.2f}ms, error={err:.2f}%"
                ),
            )
        )
        rows.append(
            {
                "config": label,
                "expected_ms": expected,
                "actual_ms": actual,
                "error_percent": err,
                "status": "PASS" if ok else "FAIL",
            }
        )

    summary = f"Max deviation: {max_error:.2f}%"
    return checks, rows, summary


def run_test_2_path_loss(imports: Dict[str, Any]) -> Tuple[List[CheckResult], Dict[str, Any], str]:
    RadioModel = imports["RadioModel"]
    PropagationModel = imports["PropagationModel"]

    checks: List[CheckResult] = []
    detail: Dict[str, Any] = {}

    fspl = RadioModel.free_space_path_loss(1000.0, 868.0)
    fspl_ok = 91.2 <= fspl <= 92.0
    checks.append(
        CheckResult(
            name="fspl_1km_868",
            passed=fspl_ok,
            details=(
                "function=RadioModel.free_space_path_loss, params=(distance_m=1000, frequency_mhz=868), "
                f"actual={fspl:.2f}dB, expected_range=[91.2,92.0]"
            ),
        )
    )

    random.seed(42)
    samples = [
        RadioModel.log_distance_path_loss(
            distance_m=100.0,
            frequency_mhz=868.0,
            path_loss_exponent=2.7,
            d0=1.0,
            sigma_db=4.0,
        )
        for _ in range(100)
    ]
    mean_pl = statistics.mean(samples)
    std_pl = statistics.pstdev(samples)
    mean_ok = 85.0 <= mean_pl <= 100.0
    std_ok = 3.0 <= std_pl <= 10.0
    checks.append(
        CheckResult(
            name="log_distance_mean_100m",
            passed=mean_ok,
            details=(
                "function=RadioModel.log_distance_path_loss, "
                "params=(distance_m=100, frequency_mhz=868, path_loss_exponent=2.7, d0=1.0, sigma_db=4.0), "
                f"mean={mean_pl:.2f}dB, expected_range=[85,100]"
            ),
        )
    )
    checks.append(
        CheckResult(
            name="log_distance_std_100m",
            passed=std_ok,
            details=(
                "function=RadioModel.log_distance_path_loss, "
                "params=(distance_m=100, frequency_mhz=868, path_loss_exponent=2.7, d0=1.0, sigma_db=4.0), "
                f"std={std_pl:.2f}dB, expected_range=[3,10]"
            ),
        )
    )

    # Monotonicity check with deterministic kwargs where needed.
    monotonic_ok = True
    model_values: Dict[str, Tuple[float, float, float]] = {}
    for model in [
        PropagationModel.FREE_SPACE,
        PropagationModel.LOG_DISTANCE,
        PropagationModel.TWO_RAY,
        PropagationModel.INDOOR,
        PropagationModel.URBAN,
        PropagationModel.SUBURBAN,
    ]:
        kwargs: Dict[str, Any] = {}
        if model == PropagationModel.LOG_DISTANCE:
            kwargs = {"path_loss_exponent": 2.7, "sigma_db": 0.0, "d0": 1.0}
        if model == PropagationModel.INDOOR:
            kwargs = {"num_walls": 0, "num_floors": 0, "wall_loss_db": 8.0, "floor_loss_db": 20.0}

        p100 = RadioModel.calculate_path_loss(model, 100.0, 868.0, **kwargs)
        p500 = RadioModel.calculate_path_loss(model, 500.0, 868.0, **kwargs)
        p1000 = RadioModel.calculate_path_loss(model, 1000.0, 868.0, **kwargs)
        model_values[model.name] = (p100, p500, p1000)
        if not (p100 < p500 < p1000):
            monotonic_ok = False

    checks.append(
        CheckResult(
            name="monotonic_increase_all_models",
            passed=monotonic_ok,
            details=(
                "function=RadioModel.calculate_path_loss, params=(distance=[100,500,1000], frequency_mhz=868), "
                f"values={model_values}"
            ),
        )
    )

    zero_ok = True
    zero_values: Dict[str, Any] = {}
    try:
        zero_values["free_space"] = RadioModel.free_space_path_loss(0.0, 868.0)
        zero_values["log_distance"] = RadioModel.log_distance_path_loss(0.0, 868.0)
        zero_values["two_ray"] = RadioModel.two_ray_ground_path_loss(0.0, 868.0)
    except Exception as exc:
        zero_ok = False
        zero_values["error"] = str(exc)

    checks.append(
        CheckResult(
            name="zero_distance_graceful",
            passed=zero_ok,
            details=f"functions=[free_space_path_loss,log_distance_path_loss,two_ray_ground_path_loss], values={zero_values}",
        )
    )

    detail["fspl_1km_868"] = fspl
    detail["log_distance_mean"] = mean_pl
    detail["log_distance_std"] = std_pl
    detail["monotonic_values"] = model_values
    detail["zero_distance"] = zero_values
    return checks, detail, "All models monotonic" if monotonic_ok else "Monotonicity failed for one or more models"


def run_test_3_energy_lifetime(imports: Dict[str, Any]) -> Tuple[List[CheckResult], Dict[str, Any], str]:
    EnergyModel = imports["EnergyModel"]
    RVBatteryModel = imports["RVBatteryModel"]
    DeviceConfig = imports["DeviceConfig"]
    DeviceType = imports["DeviceType"]

    dev = DeviceConfig(
        id="val_sensor",
        name="Validation Sensor",
        device_type=DeviceType.SENSOR,
    )
    dev.frequency_mhz = 868.0
    dev.spreading_factor = 7
    dev.bandwidth_khz = 125.0
    dev.tx_power_dbm = 14.0
    dev.packet_interval_sec = 60.0
    dev.battery_type = "CR2032 Coin (3V 225mAh)"
    dev.battery_capacity_mah = 225.0
    dev.battery_remaining_mah = 225.0
    dev.battery_voltage = 3.0
    dev.current_tx_ma = 120.0
    dev.current_rx_ma = 12.0
    dev.current_sleep_ua = 1.0
    dev.current_idle_ma = 0.05

    # Using ~41ms TX every 60s.
    duty_tx_percent = (41.22 / 60000.0) * 100.0
    duty_rx_percent = 0.0
    duty_idle_percent = 0.0
    duty_sleep_percent = max(0.0, 100.0 - duty_tx_percent)

    linear_hours = EnergyModel.estimate_node_lifetime_hours(
        dev,
        duty_cycle_tx_percent=duty_tx_percent,
        duty_cycle_rx_percent=duty_rx_percent,
        duty_cycle_idle_percent=duty_idle_percent,
        duty_cycle_sleep_percent=duty_sleep_percent,
    )
    linear_years = linear_hours / (24.0 * 365.0)

    # Approximate RV comparison by replaying one-year profile and projecting.
    rv_model = RVBatteryModel(capacity_mah=dev.battery_capacity_mah, voltage=dev.battery_voltage)
    sim_steps = 24 * 60  # one day, 1-min periodic TX
    t_ms = 0.0
    for _ in range(sim_steps):
        rv_model.consume(current_ma=dev.current_tx_ma, duration_ms=41.22, timestamp_ms=t_ms)
        t_ms += 41.22
        rv_model.consume(current_ma=dev.current_sleep_ua / 1000.0, duration_ms=60000.0 - 41.22, timestamp_ms=t_ms)
        t_ms += (60000.0 - 41.22)

    linear_remaining_after_day = dev.battery_capacity_mah - (
        EnergyModel.calculate_charge_mah(dev.current_tx_ma, 41.22) * sim_steps
        + EnergyModel.calculate_charge_mah(dev.current_sleep_ua / 1000.0, (60000.0 - 41.22)) * sim_steps
    )
    rv_remaining_after_day = rv_model.get_remaining_mah()

    linear_consumed_day = max(1e-12, dev.battery_capacity_mah - linear_remaining_after_day)
    rv_consumed_day = max(1e-12, dev.battery_capacity_mah - rv_remaining_after_day)

    linear_days = dev.battery_capacity_mah / linear_consumed_day
    rv_days = dev.battery_capacity_mah / rv_consumed_day
    rv_years = rv_days / 365.0

    ratio = (rv_years / linear_years) if linear_years > 0 else 0.0

    checks: List[CheckResult] = []
    checks.append(
        CheckResult(
            name="linear_lifetime_sanity",
            passed=(0.5 <= linear_years <= 10.0),
            details=(
                "function=EnergyModel.estimate_node_lifetime_hours, "
                f"params=(tx={duty_tx_percent:.5f}%, sleep={duty_sleep_percent:.5f}%), years={linear_years:.2f}"
            ),
        )
    )
    checks.append(
        CheckResult(
            name="rv_less_than_linear",
            passed=(rv_years <= linear_years),
            details=f"rv_years={rv_years:.2f}, linear_years={linear_years:.2f}",
        )
    )
    checks.append(
        CheckResult(
            name="rv_ratio_range",
            passed=(0.80 <= ratio <= 0.99),
            details=f"ratio=rv/linear={ratio:.3f}",
        )
    )

    detail = {
        "linear_years": linear_years,
        "rv_years": rv_years,
        "ratio": ratio,
    }
    summary = f"Linear: {linear_years:.2f}yr, RV: {rv_years:.2f}yr"
    return checks, detail, summary


def run_test_4_pdr_sanity(imports: Dict[str, Any]) -> Tuple[List[CheckResult], Dict[str, Any], str]:
    _ensure_qapp()
    SimulationEngine = imports["SimulationEngine"]
    DeviceConfig = imports["DeviceConfig"]
    DeviceType = imports["DeviceType"]
    Connection = imports["Connection"]
    PropagationModel = imports["PropagationModel"]

    random.seed(7)

    devices: Dict[str, Any] = {}
    connections: Dict[str, Any] = {}

    gw = DeviceConfig(id="gw", name="Gateway", device_type=DeviceType.GATEWAY, x=500, y=500)
    gw.apply_profile("SX1301 (LoRa Gateway)")
    gw.propagation_model = PropagationModel.FREE_SPACE
    devices[gw.id] = gw

    for i in range(5):
        angle = random.uniform(0, 2 * math.pi)
        radius = random.uniform(100, 500)
        x = 500 + radius * math.cos(angle)
        y = 500 + radius * math.sin(angle)
        s = DeviceConfig(id=f"s{i}", name=f"Sensor {i}", device_type=DeviceType.SENSOR, x=x, y=y)
        s.apply_profile("SX1276 (LoRa)")
        s.spreading_factor = 7
        s.bandwidth_khz = 125.0
        s.packet_interval_sec = 30.0
        s.fading_model = "none"
        s.mobility_model = "static"
        s.propagation_model = PropagationModel.FREE_SPACE
        devices[s.id] = s

        c = Connection(id=f"c{i}", device_a_id=s.id, device_b_id=gw.id)
        connections[c.id] = c

    engine = SimulationEngine()
    out: Dict[str, Any] = {}

    def _on_finished(summary: Dict[str, Any]) -> None:
        out["summary"] = summary

    engine.simulation_finished.connect(_on_finished)
    engine.initialize(
        devices=devices,
        connections=connections,
        duration_ms=300000.0,
        energy_tier="linear",
        region="EU_868",
    )
    engine.start()

    summary = out.get("summary", {"metrics": engine.metrics.to_dict()})
    metrics = summary.get("metrics", {})

    pdr = float(metrics.get("packet_delivery_ratio", 0.0))
    sent = int(metrics.get("total_packets_sent", 0))
    recv = int(metrics.get("total_packets_received", 0))
    per_device = metrics.get("per_device_metrics", {}) or {}
    total_energy = float(metrics.get("total_energy_consumed_mj", 0.0))

    checks: List[CheckResult] = []
    checks.append(CheckResult("pdr_bounds", 0.0 <= pdr <= 1.0, f"pdr={pdr:.4f}"))
    checks.append(CheckResult("pdr_expected", pdr > 0.8, f"pdr={pdr:.4f}, expected>0.8"))
    checks.append(CheckResult("recv_le_sent", recv <= sent, f"received={recv}, sent={sent}"))

    per_dev_ok = True
    min_dev_pdr = 1.0
    max_dev_pdr = 0.0
    for _dev_id, vals in per_device.items():
        v = float(vals.get("pdr", 0.0))
        min_dev_pdr = min(min_dev_pdr, v)
        max_dev_pdr = max(max_dev_pdr, v)
        if v < 0.0 or v > 1.0:
            per_dev_ok = False
    checks.append(CheckResult("per_device_pdr_bounds", per_dev_ok, f"min={min_dev_pdr:.4f}, max={max_dev_pdr:.4f}"))

    batt_ok = True
    for dev in devices.values():
        bp = dev.get_battery_percent()
        if bp > 100.0 + 1e-9:
            batt_ok = False
            break
    checks.append(CheckResult("energy_and_battery_sanity", total_energy > 0.0 and batt_ok, f"total_energy_mj={total_energy:.4f}, battery_ok={batt_ok}"))

    detail = {
        "pdr": pdr,
        "sent": sent,
        "received": recv,
        "total_energy_mj": total_energy,
        "per_device_count": len(per_device),
    }
    summary_line = f"PDR={pdr:.3f}, sent={sent}, received={recv}"
    return checks, detail, summary_line


def _status_emoji(ok: bool) -> str:
    return "✅" if ok else "❌"


def _write_report(
    all_checks: Dict[str, List[CheckResult]],
    test1_rows: List[Dict[str, Any]],
    test2_detail: Dict[str, Any],
    test3_detail: Dict[str, Any],
    test4_detail: Dict[str, Any],
    summaries: Dict[str, str],
) -> Path:
    total = sum(len(v) for v in all_checks.values())
    passed = sum(1 for group in all_checks.values() for c in group if c.passed)

    report_lines: List[str] = []
    report_lines.append("# LPSim Validation Report")
    report_lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report_lines.append("Version: simulator2")
    report_lines.append("")
    report_lines.append("## Summary")
    report_lines.append("| Test | Status | Details |")
    report_lines.append("|------|--------|---------|")

    t1_pass = sum(1 for c in all_checks["test1"] if c.passed)
    t2_pass = sum(1 for c in all_checks["test2"] if c.passed)
    t3_pass = sum(1 for c in all_checks["test3"] if c.passed)
    t4_pass = sum(1 for c in all_checks["test4"] if c.passed)

    report_lines.append(
        f"| Semtech Airtime | {'✅ PASS' if t1_pass == len(all_checks['test1']) else '❌ FAIL'} ({t1_pass}/{len(all_checks['test1'])}) | {summaries['test1']} |"
    )
    report_lines.append(
        f"| Path Loss Sanity | {'✅ PASS' if t2_pass == len(all_checks['test2']) else '❌ FAIL'} ({t2_pass}/{len(all_checks['test2'])}) | {summaries['test2']} |"
    )
    report_lines.append(
        f"| Energy Lifetime | {'✅ PASS' if t3_pass == len(all_checks['test3']) else '❌ FAIL'} ({t3_pass}/{len(all_checks['test3'])}) | {summaries['test3']} |"
    )
    report_lines.append(
        f"| PDR Sanity | {'✅ PASS' if t4_pass == len(all_checks['test4']) else '❌ FAIL'} ({t4_pass}/{len(all_checks['test4'])}) | {summaries['test4']} |"
    )
    report_lines.append("")
    report_lines.append(f"## Overall: {'PASS' if passed == total else 'FAIL'} ({passed}/{total} checks)")
    report_lines.append("")

    report_lines.append("## Detailed Results")
    report_lines.append("### Test 1: Semtech Airtime Match")
    report_lines.append("| Config | Expected (ms) | LPSim (ms) | Error (%) | Status |")
    report_lines.append("|--------|---------------|------------|-----------|--------|")
    for r in test1_rows:
        report_lines.append(
            f"| {r['config']} | {r['expected_ms']:.2f} | {r['actual_ms']:.2f} | {r['error_percent']:.2f} | {'✅' if r['status']=='PASS' else '❌'} |"
        )
    report_lines.append("")

    report_lines.append("### Test 2: Path Loss Sanity")
    report_lines.append(f"- FSPL@1km/868MHz: {test2_detail['fspl_1km_868']:.2f} dB")
    report_lines.append(
        f"- Log-distance mean/std @100m: {test2_detail['log_distance_mean']:.2f} dB / {test2_detail['log_distance_std']:.2f} dB"
    )
    report_lines.append(f"- Monotonic values by model: `{test2_detail['monotonic_values']}`")
    report_lines.append(f"- Zero-distance behavior: `{test2_detail['zero_distance']}`")
    report_lines.append("")

    report_lines.append("### Test 3: Energy Lifetime")
    report_lines.append(f"- Linear lifetime: {test3_detail['linear_years']:.2f} years")
    report_lines.append(f"- RV lifetime: {test3_detail['rv_years']:.2f} years")
    report_lines.append(f"- RV/Linear ratio: {test3_detail['ratio']:.3f}")
    report_lines.append("")

    report_lines.append("### Test 4: PDR Sanity")
    report_lines.append(f"- PDR: {test4_detail['pdr']:.4f}")
    report_lines.append(f"- Sent/Received: {test4_detail['sent']} / {test4_detail['received']}")
    report_lines.append(f"- Total energy (mJ): {test4_detail['total_energy_mj']:.4f}")
    report_lines.append(f"- Per-device entries: {test4_detail['per_device_count']}")
    report_lines.append("")

    report_path = Path(__file__).resolve().parent.parent / "VALIDATION_REPORT.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    return report_path


def main() -> int:
    imports, import_errors = _safe_imports()

    print("LPSim Validation Suite")
    print("" + "═" * 22)

    if import_errors:
        print("\nImport errors encountered:")
        for err in import_errors:
            print(f"- {err}")
        # Still generate minimal report.
        report_path = Path(__file__).resolve().parent.parent / "VALIDATION_REPORT.md"
        report_path.write_text(
            "# LPSim Validation Report\n"
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            "Version: simulator2\n\n"
            "## Overall: FAIL\n\n"
            "Import failures:\n" + "\n".join(f"- {e}" for e in import_errors) + "\n",
            encoding="utf-8",
        )
        print(f"\nOVERALL: 0/0 PASSED")
        print(f"Report saved: {report_path}")
        return 1

    all_checks: Dict[str, List[CheckResult]] = {}
    summaries: Dict[str, str] = {}

    print("[1/4] Semtech Airtime Match...", end=" ")
    t1_checks, t1_rows, t1_summary = run_test_1_semtech_airtime(imports)
    all_checks["test1"] = t1_checks
    summaries["test1"] = t1_summary
    print(f"{_status_emoji(all(c.passed for c in t1_checks))} {'PASS' if all(c.passed for c in t1_checks) else 'FAIL'} ({sum(c.passed for c in t1_checks)}/{len(t1_checks)})")

    print("[2/4] Path Loss Sanity...", end=" ")
    t2_checks, t2_detail, t2_summary = run_test_2_path_loss(imports)
    all_checks["test2"] = t2_checks
    summaries["test2"] = t2_summary
    print(f"{_status_emoji(all(c.passed for c in t2_checks))} {'PASS' if all(c.passed for c in t2_checks) else 'FAIL'} ({sum(c.passed for c in t2_checks)}/{len(t2_checks)})")

    print("[3/4] Energy Lifetime...", end=" ")
    t3_checks, t3_detail, t3_summary = run_test_3_energy_lifetime(imports)
    all_checks["test3"] = t3_checks
    summaries["test3"] = t3_summary
    print(f"{_status_emoji(all(c.passed for c in t3_checks))} {'PASS' if all(c.passed for c in t3_checks) else 'FAIL'} ({sum(c.passed for c in t3_checks)}/{len(t3_checks)})")

    print("[4/4] PDR Sanity...", end=" ")
    t4_checks, t4_detail, t4_summary = run_test_4_pdr_sanity(imports)
    all_checks["test4"] = t4_checks
    summaries["test4"] = t4_summary
    print(f"{_status_emoji(all(c.passed for c in t4_checks))} {'PASS' if all(c.passed for c in t4_checks) else 'FAIL'} ({sum(c.passed for c in t4_checks)}/{len(t4_checks)})")

    total = sum(len(v) for v in all_checks.values())
    passed = sum(1 for group in all_checks.values() for c in group if c.passed)

    report_path = _write_report(
        all_checks=all_checks,
        test1_rows=t1_rows,
        test2_detail=t2_detail,
        test3_detail=t3_detail,
        test4_detail=t4_detail,
        summaries=summaries,
    )

    print(f"\nOVERALL: {passed}/{total} PASSED")
    print(f"Report saved: {report_path}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
