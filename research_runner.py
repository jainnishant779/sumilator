#!/usr/bin/env python3
"""Headless research experiment runner for LPSim.

Supports studies:
- sf-duty
- routing-energy
- node-scalability
- fading-comparison
- meshtastic-reliability
- all (runs all studies sequentially)
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import statistics
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, Iterator, List, Tuple

from PyQt5.QtCore import QCoreApplication

from core.engine import SimulationEngine
from core.models import (
    Connection,
    DeviceConfig,
    DeviceType,
    MACProtocol,
    RoutingProtocol,
    TECH_SPECS,
    WirelessTechnology,
)
from core.radio import RadioModel
from protocols.meshtastic import MeshtasticRouter, MeshPacket
from utils.project import LabManager


def _ensure_app() -> QCoreApplication:
    app = QCoreApplication.instance()
    if app is None:
        app = QCoreApplication([])
    return app


def _run_once(
    devices: Dict[str, DeviceConfig],
    connections: Dict[str, Connection],
    duration_sec: int,
    energy_tier: str,
    region: str,
) -> Tuple[Dict[str, Any], Dict[str, Any], List[Dict[str, Any]]]:
    """Run one simulation and return (summary, regulatory_report, packet_log)."""
    _ensure_app()
    engine = SimulationEngine()

    out: Dict[str, Any] = {}

    def _on_finished(summary: Dict[str, Any]) -> None:
        out["summary"] = summary

    engine.simulation_finished.connect(_on_finished)
    engine.initialize(
        devices=devices,
        connections=connections,
        duration_ms=float(duration_sec) * 1000.0,
        energy_tier=energy_tier,
        region=region,
    )
    engine.start()

    summary = out.get(
        "summary",
        {
            "metrics": engine.metrics.to_dict(),
            "events_processed": engine.events_processed,
            "simulation_time_ms": engine.sim_time_ms,
            "per_device_summary": {
                dev_id: tr.get_summary() for dev_id, tr in engine.energy_trackers.items()
            },
        },
    )
    report = engine.regulatory_engine.get_violation_report()
    return summary, report, list(engine.packet_log)


def _clone_devices(devices: Dict[str, DeviceConfig]) -> Dict[str, DeviceConfig]:
    return {dev_id: DeviceConfig.from_dict(dev.to_dict()) for dev_id, dev in devices.items()}


def _clone_connections(connections: Dict[str, Connection]) -> Dict[str, Connection]:
    return {conn_id: Connection.from_dict(conn.to_dict()) for conn_id, conn in connections.items()}


def _write_rows_csv(path: str, rows: List[Dict[str, Any]], columns: List[str]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _mk_study_dir(base: str, name: str) -> str:
    out_dir = os.path.join(base, f"study_{name}")
    os.makedirs(out_dir, exist_ok=True)
    return out_dir


def _mean(values: List[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def _build_star_topology(
    n_sensors: int,
    radius_m: float,
    packet_interval_sec: float,
    center_x: float = 500.0,
    center_y: float = 500.0,
) -> Tuple[Dict[str, DeviceConfig], Dict[str, Connection]]:
    devices: Dict[str, DeviceConfig] = {}
    connections: Dict[str, Connection] = {}

    gw = DeviceConfig(id="gw", name="Gateway", device_type=DeviceType.GATEWAY, x=center_x, y=center_y)
    gw.apply_profile("SX1301 (LoRa Gateway)")
    devices[gw.id] = gw

    for i in range(n_sensors):
        theta = random.uniform(0, 2 * math.pi)
        r = random.uniform(0, radius_m)
        sx = center_x + r * math.cos(theta)
        sy = center_y + r * math.sin(theta)

        s = DeviceConfig(id=f"s{i}", name=f"Sensor {i}", device_type=DeviceType.SENSOR, x=sx, y=sy)
        s.apply_profile("SX1276 (LoRa)")
        s.spreading_factor = 7
        s.bandwidth_khz = 125.0
        s.packet_interval_sec = packet_interval_sec
        devices[s.id] = s

        c = Connection(id=f"c{i}", device_a_id=s.id, device_b_id=gw.id)
        connections[c.id] = c

    return devices, connections


@contextmanager
def _fading_patch(mode: str) -> Iterator[None]:
    """Patch assess_link_quality to inject fading during a run without editing core files."""
    original = RadioModel.assess_link_quality

    if mode == "none":
        yield
        return

    if mode.startswith("rician_k"):
        fading_type = "rician"
        k_db = float(mode.replace("rician_k", ""))
    else:
        fading_type = "rayleigh"
        k_db = 6.0

    def patched(device_a: DeviceConfig, device_b: DeviceConfig) -> Dict[str, Any]:
        distance = RadioModel.calculate_distance(device_a.x, device_a.y, device_b.x, device_b.y)
        path_loss = RadioModel.calculate_path_loss(
            device_a.propagation_model,
            distance,
            device_a.frequency_mhz,
            fading=fading_type,
            k_factor_db=k_db,
        )
        rssi = RadioModel.calculate_rssi(device_a.tx_power_dbm, path_loss)
        noise_floor = RadioModel.calculate_noise_floor(device_a.bandwidth_khz)
        snr = rssi - noise_floor
        margin = rssi - device_b.sensitivity_dbm
        quality = max(0.0, min(100.0, (margin + 10.0) * 2.0))

        tech = device_a.technology
        if tech in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN):
            data_rate_bps = RadioModel.calculate_lora_data_rate(
                device_a.spreading_factor,
                device_a.bandwidth_khz,
                device_a.coding_rate,
            )
            data_rate_kbps = data_rate_bps / 1000.0
        else:
            dr = TECH_SPECS.get(tech, {}).get("data_rate_range", (1.0, 1.0))
            data_rate_kbps = (dr[0] + dr[1]) / 2.0

        modulation = TECH_SPECS.get(tech, {}).get("modulation", "CSS")
        per = RadioModel.calculate_packet_error_rate(snr, modulation, device_a.spreading_factor)
        link_active = rssi > device_b.sensitivity_dbm

        if margin > 20.0:
            quality_level = "Excellent"
        elif margin > 10.0:
            quality_level = "Good"
        elif margin > 3.0:
            quality_level = "Fair"
        elif margin > 0.0:
            quality_level = "Poor"
        else:
            quality_level = "Dead"

        return {
            "distance_m": distance,
            "path_loss_db": path_loss,
            "rssi_dbm": rssi,
            "snr_db": snr,
            "noise_floor_dbm": noise_floor,
            "margin_db": margin,
            "signal_quality_percent": quality,
            "max_data_rate_kbps": data_rate_kbps,
            "estimated_per": per,
            "link_active": link_active,
            "quality_level": quality_level,
        }

    RadioModel.assess_link_quality = staticmethod(patched)
    try:
        yield
    finally:
        RadioModel.assess_link_quality = staticmethod(original)


def run_sf_duty_study(args: argparse.Namespace) -> str:
    lm = LabManager()
    base = lm.setup_lab("LAB-03")
    if not base:
        raise RuntimeError("Failed to initialize LAB-03")

    base_devices = base["devices"]
    base_connections = base["connections"]

    rows: List[Dict[str, Any]] = []
    all_runs: List[Dict[str, Any]] = []

    for sf in [7, 8, 9, 10, 11, 12]:
        for rep in range(args.replicates):
            seed = args.seed + sf * 100 + rep
            random.seed(seed)

            devices = _clone_devices(base_devices)
            connections = _clone_connections(base_connections)

            for dev in devices.values():
                if dev.device_type in (DeviceType.SENSOR, DeviceType.END_DEVICE, DeviceType.MOBILE_NODE):
                    dev.spreading_factor = sf
                    dev.packet_interval_sec = args.packet_interval_sec

            summary, reg_report, _ = _run_once(
                devices,
                connections,
                duration_sec=args.duration_sec,
                energy_tier=args.energy_tier,
                region=args.region,
            )

            metrics = summary.get("metrics", {})
            duty_viol = reg_report.get("violations_by_type", {}).get("duty_cycle", 0)
            row = {
                "study": "sf-duty",
                "replicate": rep,
                "seed": seed,
                "sf": sf,
                "duration_sec": args.duration_sec,
                "packet_interval_sec": args.packet_interval_sec,
                "originated": metrics.get("packets_originated", 0),
                "delivered": metrics.get("packets_delivered", 0),
                "pdr": metrics.get("packet_delivery_ratio", 0.0),
                "collisions": metrics.get("total_packets_collided", 0),
                "collision_rate": metrics.get("collision_rate", 0.0),
                "total_energy_mj": metrics.get("total_energy_consumed_mj", 0.0),
                "duty_cycle_violations": duty_viol,
                "total_violations": reg_report.get("total_violations", 0),
            }
            rows.append(row)
            all_runs.append({"row": row, "summary": summary, "regulatory": reg_report})

    out_dir = _mk_study_dir(args.output_dir, "sf-duty")
    _write_rows_csv(
        os.path.join(out_dir, "sf_duty_runs.csv"),
        rows,
        columns=[
            "study", "replicate", "seed", "sf", "duration_sec", "packet_interval_sec",
            "originated", "delivered", "pdr", "collisions", "collision_rate",
            "total_energy_mj", "duty_cycle_violations", "total_violations",
        ],
    )
    with open(os.path.join(out_dir, "sf_duty_full.json"), "w", encoding="utf-8") as f:
        json.dump(all_runs, f, indent=2, default=str)

    return out_dir


def run_routing_energy_study(args: argparse.Namespace) -> str:
    lm = LabManager()
    base = lm.setup_lab("LAB-06")
    if not base:
        raise RuntimeError("Failed to initialize LAB-06")

    base_devices = base["devices"]
    base_connections = base["connections"]

    variants = [
        ("flooding", RoutingProtocol.FLOODING),
        ("aodv", RoutingProtocol.AODV),
        ("rpl", RoutingProtocol.RPL),
        ("leach", RoutingProtocol.LEACH),
    ]

    rows: List[Dict[str, Any]] = []
    all_runs: List[Dict[str, Any]] = []

    for proto_name, proto in variants:
        for rep in range(args.replicates):
            seed = args.seed + rep + (abs(hash(proto_name)) % 10000)
            random.seed(seed)

            devices = _clone_devices(base_devices)
            connections = _clone_connections(base_connections)

            for dev in devices.values():
                if dev.device_type in (DeviceType.SENSOR, DeviceType.END_DEVICE, DeviceType.MOBILE_NODE):
                    dev.routing_protocol = proto
                    dev.mac_protocol = MACProtocol.CSMA_CA

            summary, reg_report, _ = _run_once(
                devices,
                connections,
                duration_sec=args.duration_sec,
                energy_tier=args.energy_tier,
                region=args.region,
            )

            metrics = summary.get("metrics", {})
            row = {
                "study": "routing-energy",
                "protocol": proto_name,
                "replicate": rep,
                "seed": seed,
                "duration_sec": args.duration_sec,
                "originated": metrics.get("packets_originated", 0),
                "delivered": metrics.get("packets_delivered", 0),
                "pdr": metrics.get("packet_delivery_ratio", 0.0),
                "collisions": metrics.get("total_packets_collided", 0),
                "total_energy_mj": metrics.get("total_energy_consumed_mj", 0.0),
                "lifetime_hours": metrics.get("network_lifetime_hours", 0.0),
                "total_violations": reg_report.get("total_violations", 0),
            }
            rows.append(row)
            all_runs.append({"row": row, "summary": summary, "regulatory": reg_report})

    out_dir = _mk_study_dir(args.output_dir, "routing-energy")
    _write_rows_csv(
        os.path.join(out_dir, "routing_energy_runs.csv"),
        rows,
        columns=[
            "study", "protocol", "replicate", "seed", "duration_sec",
            "originated", "delivered", "pdr", "collisions", "total_energy_mj",
            "lifetime_hours", "total_violations",
        ],
    )
    with open(os.path.join(out_dir, "routing_energy_full.json"), "w", encoding="utf-8") as f:
        json.dump(all_runs, f, indent=2, default=str)

    return out_dir


def run_node_scalability_study(args: argparse.Namespace) -> str:
    rows: List[Dict[str, Any]] = []
    n_values = [10, 25, 50, 100, 200, 500]

    for n in n_values:
        for rep in range(args.replicates):
            seed = args.seed + n * 100 + rep
            random.seed(seed)

            devices, connections = _build_star_topology(
                n_sensors=n,
                radius_m=800.0,
                packet_interval_sec=60.0,
            )

            summary, _reg, _log = _run_once(
                devices,
                connections,
                duration_sec=args.duration_sec,
                energy_tier=args.energy_tier,
                region=args.region,
            )

            metrics = summary.get("metrics", {})
            per_batt = list((metrics.get("per_node_battery_percent") or {}).values())
            avg_batt = _mean([float(v) for v in per_batt]) if per_batt else 0.0

            per_dev_summary = summary.get("per_device_summary", {})
            total_energy_mah = 0.0
            for _, dsum in per_dev_summary.items():
                cap = float(dsum.get("capacity_mah", 0.0))
                rem = float(dsum.get("remaining_mah", cap))
                total_energy_mah += max(0.0, cap - rem)

            row = {
                "N": n,
                "replicate": rep,
                "pdr": float(metrics.get("packet_delivery_ratio", 0.0)),
                "collision_rate": float(metrics.get("collision_rate", 0.0)),
                "avg_delay_ms": float(metrics.get("average_delay_ms", 0.0)),
                "throughput_bps": float(metrics.get("throughput_bps", 0.0)),
                "total_energy_mah": float(total_energy_mah),
                "avg_battery_pct": float(avg_batt),
            }
            rows.append(row)

    out_dir = _mk_study_dir(args.output_dir, "node-scalability")
    _write_rows_csv(
        os.path.join(out_dir, "node-scalability_runs.csv"),
        rows,
        columns=[
            "N",
            "replicate",
            "pdr",
            "collision_rate",
            "avg_delay_ms",
            "throughput_bps",
            "total_energy_mah",
            "avg_battery_pct",
        ],
    )

    return out_dir


def run_fading_comparison_study(args: argparse.Namespace) -> str:
    rows: List[Dict[str, Any]] = []
    fading_modes = ["none", "rayleigh", "rician_k3", "rician_k6", "rician_k12"]

    for rep in range(args.replicates):
        # Same placement seed across all fading modes for this replicate.
        base_seed = args.seed + rep
        random.seed(base_seed)
        base_devices, base_connections = _build_star_topology(
            n_sensors=20,
            radius_m=600.0,
            packet_interval_sec=30.0,
        )

        for fading in fading_modes:
            devices = _clone_devices(base_devices)
            connections = _clone_connections(base_connections)

            # Keep same traffic/radio defaults, inject fading only through patched link assessment.
            with _fading_patch(fading):
                summary, _reg, packet_log = _run_once(
                    devices,
                    connections,
                    duration_sec=args.duration_sec,
                    energy_tier=args.energy_tier,
                    region=args.region,
                )

            metrics = summary.get("metrics", {})
            delivered = int(metrics.get("packets_delivered", 0))
            lost = int(metrics.get("total_packets_lost", 0))

            rssi_vals = [float(p.get("rssi", 0.0)) for p in packet_log if p.get("rssi") is not None]
            snr_vals = [float(p.get("snr", 0.0)) for p in packet_log if p.get("snr") is not None]
            avg_rssi = _mean(rssi_vals)
            avg_snr = _mean(snr_vals)
            rssi_std = statistics.pstdev(rssi_vals) if len(rssi_vals) > 1 else 0.0

            rows.append(
                {
                    "fading_model": fading,
                    "replicate": rep,
                    "pdr": float(metrics.get("packet_delivery_ratio", 0.0)),
                    "avg_rssi": float(avg_rssi),
                    "rssi_std": float(rssi_std),
                    "packets_lost": lost,
                    "packets_delivered": delivered,
                    "avg_snr": float(avg_snr),
                }
            )

    out_dir = _mk_study_dir(args.output_dir, "fading-comparison")
    _write_rows_csv(
        os.path.join(out_dir, "fading-comparison_runs.csv"),
        rows,
        columns=[
            "fading_model",
            "replicate",
            "pdr",
            "avg_rssi",
            "rssi_std",
            "packets_lost",
            "packets_delivered",
            "avg_snr",
        ],
    )

    return out_dir


def run_meshtastic_reliability_study(args: argparse.Namespace) -> str:
    """Meshtastic-style reliability and multi-hop stress study.

    This initial phase is protocol-level and independent from DES event hooks.
    It benchmarks next-hop reliability behavior with retries and hop limits.
    """
    rows: List[Dict[str, Any]] = []
    node_counts = [10, 25, 50, 100]
    traffic_profiles = [
        ("light", 0.03),
        ("medium", 0.08),
        ("heavy", 0.15),
    ]

    for n in node_counts:
        for profile_name, weak_link_ratio in traffic_profiles:
            for rep in range(args.replicates):
                seed = args.seed + n * 1000 + rep * 17 + int(weak_link_ratio * 100)
                random.seed(seed)

                router = MeshtasticRouter(reliability_weight=2.0)
                node_ids = [f"m{i}" for i in range(n)]
                for nid in node_ids:
                    router.add_node(nid, memory_budget=64)

                # Ring backbone + sparse random shortcuts to guarantee connectivity.
                for i in range(n):
                    a = node_ids[i]
                    b = node_ids[(i + 1) % n]
                    sp = 0.94 if random.random() > weak_link_ratio else 0.75
                    router.add_bidirectional_link(a, b, etx=1.0 / max(0.2, sp), success_prob=sp)

                shortcut_count = max(1, n // 6)
                for _ in range(shortcut_count):
                    a_idx = random.randrange(0, n)
                    b_idx = random.randrange(0, n)
                    if a_idx == b_idx:
                        continue
                    a = node_ids[a_idx]
                    b = node_ids[b_idx]
                    sp = 0.9 if random.random() > weak_link_ratio else 0.7
                    router.add_bidirectional_link(a, b, etx=1.0 / max(0.2, sp), success_prob=sp)

                num_messages = max(50, n * 3)
                delivered = 0
                dropped_hop_limit = 0
                dropped_no_route = 0
                dropped_retry_limit = 0
                total_retries = 0
                total_hops_delivered = 0

                for mid in range(num_messages):
                    src = random.choice(node_ids)
                    dst = random.choice(node_ids)
                    while dst == src:
                        dst = random.choice(node_ids)

                    packet = MeshPacket(
                        packet_id=f"{n}_{profile_name}_{rep}_{mid}",
                        source_id=src,
                        dest_id=dst,
                        hop_limit=6,
                        reliable=True,
                        retry_limit=3,
                    )

                    router.enqueue(src, packet)
                    status, retries = router.forward_packet(packet)
                    total_retries += retries

                    if status == "delivered":
                        delivered += 1
                        total_hops_delivered += packet.hops_taken
                    elif status == "dropped_hop_limit":
                        dropped_hop_limit += 1
                    elif status == "dropped_no_route":
                        dropped_no_route += 1
                    elif status == "dropped_retry_limit":
                        dropped_retry_limit += 1

                pdr = delivered / float(num_messages)
                avg_hops = (total_hops_delivered / delivered) if delivered > 0 else 0.0
                avg_retries = total_retries / float(num_messages)

                rows.append(
                    {
                        "study": "meshtastic-reliability",
                        "nodes": n,
                        "traffic_profile": profile_name,
                        "weak_link_ratio": weak_link_ratio,
                        "replicate": rep,
                        "seed": seed,
                        "messages": num_messages,
                        "delivered": delivered,
                        "pdr": pdr,
                        "avg_hops_delivered": avg_hops,
                        "avg_retries_per_message": avg_retries,
                        "drop_hop_limit": dropped_hop_limit,
                        "drop_no_route": dropped_no_route,
                        "drop_retry_limit": dropped_retry_limit,
                    }
                )

    out_dir = _mk_study_dir(args.output_dir, "meshtastic-reliability")
    _write_rows_csv(
        os.path.join(out_dir, "meshtastic_reliability_runs.csv"),
        rows,
        columns=[
            "study",
            "nodes",
            "traffic_profile",
            "weak_link_ratio",
            "replicate",
            "seed",
            "messages",
            "delivered",
            "pdr",
            "avg_hops_delivered",
            "avg_retries_per_message",
            "drop_hop_limit",
            "drop_no_route",
            "drop_retry_limit",
        ],
    )
    return out_dir


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Run research-style LPSim simulation studies")
    p.add_argument(
        "--study",
        choices=[
            "sf-duty",
            "routing-energy",
            "node-scalability",
            "fading-comparison",
            "meshtastic-reliability",
            "all",
        ],
        required=True,
    )
    p.add_argument("--replicates", type=int, default=3)
    p.add_argument("--duration-sec", type=int, default=3600)
    p.add_argument("--packet-interval-sec", type=float, default=15.0)
    p.add_argument("--energy-tier", choices=["linear", "state", "rv"], default="state")
    p.add_argument("--region", default="EU_868")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--output-dir", default="research_results")
    return p


def main() -> int:
    args = build_parser().parse_args()

    if args.replicates <= 0:
        raise ValueError("--replicates must be > 0")

    if args.study == "sf-duty":
        out_dir = run_sf_duty_study(args)
    elif args.study == "routing-energy":
        out_dir = run_routing_energy_study(args)
    elif args.study == "node-scalability":
        out_dir = run_node_scalability_study(args)
    elif args.study == "fading-comparison":
        out_dir = run_fading_comparison_study(args)
    elif args.study == "meshtastic-reliability":
        out_dir = run_meshtastic_reliability_study(args)
    elif args.study == "all":
        base = args.output_dir
        os.makedirs(base, exist_ok=True)
        run_sf_duty_study(args)
        run_routing_energy_study(args)
        run_node_scalability_study(args)
        run_fading_comparison_study(args)
        run_meshtastic_reliability_study(args)
        out_dir = base
    else:
        raise ValueError(f"Unsupported study: {args.study}")

    print(f"Study complete. Outputs saved in: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
