"""
LPSim Save/Load, Export & Lab Experiments
==========================================

File Operations:
  - Save/Load topology as JSON
  - Export results as CSV
  - Export charts as PNG
  - Auto-save functionality

Guided Lab Experiments:
  8 pre-built lab scenarios for students:
    LAB-01: Radio Range vs Spreading Factor
    LAB-02: Star vs Mesh Topology PDR
    LAB-03: Duty Cycle Impact on Lifetime
    LAB-04: ALOHA vs CSMA/CA Collision Rate
    LAB-05: LoRa vs Zigbee vs BLE Comparison
    LAB-06: LEACH vs Direct Routing Energy
    LAB-07: ADR Algorithm Effectiveness
    LAB-08: Linear vs R-V Battery Model

Author: LPSim Team
Version: 1.0.0
"""

from __future__ import annotations

import json
import csv
import os
import time
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

from core.models import (
    DeviceConfig, Connection, DeviceType, DeviceState,
    WirelessTechnology, PropagationModel, MACProtocol,
    REAL_DEVICE_PROFILES,
)


# ═══════════════════════════════════════════════════════════════════════
# PROJECT FILE MANAGER (Save/Load)
# ═══════════════════════════════════════════════════════════════════════


class ProjectManager:
    """
    Handles saving and loading LPSim project files (.lpsim.json).

    File format:
    {
        "version": "1.0",
        "metadata": { "name": ..., "created": ..., "modified": ... },
        "devices": [ DeviceConfig.to_dict(), ... ],
        "connections": [ Connection.to_dict(), ... ],
        "simulation_settings": { ... },
    }
    """

    FILE_EXTENSION = ".lpsim.json"
    VERSION = "1.0"

    @staticmethod
    def save(filepath: str,
             devices: Dict[str, DeviceConfig],
             connections: Dict[str, Connection],
             settings: Optional[Dict[str, Any]] = None,
             project_name: str = "Untitled") -> bool:
        """
        Save project to JSON file.

        Args:
            filepath: Output file path.
            devices: Device configurations.
            connections: Connection definitions.
            settings: Simulation settings.
            project_name: Human-readable project name.

        Returns:
            True on success.
        """
        try:
            project = {
                "version": ProjectManager.VERSION,
                "metadata": {
                    "name": project_name,
                    "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "modified": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "device_count": len(devices),
                    "connection_count": len(connections),
                },
                "devices": [d.to_dict() for d in devices.values()],
                "connections": [c.to_dict() for c in connections.values()],
                "simulation_settings": settings or {},
            }

            if not filepath.endswith(ProjectManager.FILE_EXTENSION):
                filepath += ProjectManager.FILE_EXTENSION

            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)

            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(project, f, indent=2, default=str)

            return True

        except Exception as e:
            print(f"[ERROR] Save failed: {e}")
            return False

    @staticmethod
    def load(filepath: str) -> Optional[Dict[str, Any]]:
        """
        Load project from JSON file.

        Args:
            filepath: Input file path.

        Returns:
            Dictionary with:
            {"devices": {id: DeviceConfig}, "connections": {id: Connection},
             "settings": dict, "metadata": dict}
            Or None on failure.
        """
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                project = json.load(f)

            version = project.get("version", "1.0")

            # Reconstruct devices
            devices = {}
            for d_dict in project.get("devices", []):
                dev = DeviceConfig.from_dict(d_dict)
                devices[dev.id] = dev

            # Reconstruct connections
            connections = {}
            for c_dict in project.get("connections", []):
                conn = Connection.from_dict(c_dict)
                connections[conn.id] = conn

            return {
                "devices": devices,
                "connections": connections,
                "settings": project.get("simulation_settings", {}),
                "metadata": project.get("metadata", {}),
            }

        except Exception as e:
            print(f"[ERROR] Load failed: {e}")
            return None


# ═══════════════════════════════════════════════════════════════════════
# DATA EXPORTER
# ═══════════════════════════════════════════════════════════════════════


class DataExporter:
    """Export simulation results to CSV, JSON, or image files."""

    @staticmethod
    def export_metrics_csv(filepath: str,
                           metrics_history: List[Dict[str, Any]]) -> bool:
        """
        Export metrics timeline to CSV.

        Args:
            filepath: Output CSV path.
            metrics_history: List of SimulationMetrics.to_dict() snapshots.

        Returns:
            True on success.
        """
        if not metrics_history:
            return False

        try:
            keys = [
                "timestamp_ms", "total_packets_sent", "total_packets_received",
                "total_packets_collided", "total_packets_lost",
                "packet_delivery_ratio", "throughput_bps",
                "average_delay_ms", "total_energy_consumed_mj",
                "collision_rate", "network_lifetime_hours",
            ]

            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)

            with open(filepath, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
                writer.writeheader()
                for m in metrics_history:
                    writer.writerow(m)

            return True
        except Exception as e:
            print(f"[ERROR] CSV export failed: {e}")
            return False

    @staticmethod
    def export_packet_log_csv(filepath: str,
                              packet_log: List[Dict[str, Any]]) -> bool:
        """Export packet event log to CSV."""
        if not packet_log:
            return False

        try:
            keys = ["time_ms", "packet_id", "source", "dest",
                    "received", "collided", "error", "rssi", "snr"]

            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)

            with open(filepath, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
                writer.writeheader()
                for p in packet_log:
                    writer.writerow(p)

            return True
        except Exception as e:
            print(f"[ERROR] Packet log export failed: {e}")
            return False

    @staticmethod
    def export_energy_csv(filepath: str,
                          energy_summaries: Dict[str, Dict]) -> bool:
        """Export per-device energy summary to CSV."""
        if not energy_summaries:
            return False

        try:
            keys = ["device_id", "device_name", "model_tier",
                    "capacity_mah", "remaining_mah", "remaining_percent",
                    "total_energy_mj", "is_dead"]

            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)

            with open(filepath, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
                writer.writeheader()
                for dev_id, summary in energy_summaries.items():
                    writer.writerow(summary)

            return True
        except Exception as e:
            print(f"[ERROR] Energy export failed: {e}")
            return False

    @staticmethod
    def export_topology_json(filepath: str,
                             devices: Dict[str, DeviceConfig],
                             connections: Dict[str, Connection]) -> bool:
        """Export topology as a lightweight JSON for external tools."""
        try:
            data = {
                "nodes": [],
                "edges": [],
            }
            for dev in devices.values():
                data["nodes"].append({
                    "id": dev.id,
                    "name": dev.name,
                    "type": dev.device_type.name,
                    "x": dev.x,
                    "y": dev.y,
                    "technology": dev.technology.name,
                })
            for conn in connections.values():
                data["edges"].append({
                    "source": conn.device_a_id,
                    "target": conn.device_b_id,
                    "rssi": conn.rssi_dbm,
                    "distance": conn.distance_m,
                })

            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)

            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)

            return True
        except Exception as e:
            print(f"[ERROR] Topology export failed: {e}")
            return False

    @staticmethod
    def export_per_device_csv(filepath: str,
                              per_device_metrics: Dict[str, Dict[str, Any]]) -> bool:
        """Export per-device metrics to CSV."""
        if not per_device_metrics:
            return False

        try:
            keys = [
                "device_id", "name", "type", "technology",
                "packets_originated", "packets_delivered", "packets_relayed",
                "packets_lost", "pdr", "energy_consumed_mj",
                "battery_remaining_percent", "total_airtime_ms",
            ]

            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)

            with open(filepath, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
                writer.writeheader()
                for dev_id, values in per_device_metrics.items():
                    row = {"device_id": dev_id, **values}
                    writer.writerow(row)

            return True
        except Exception as e:
            print(f"[ERROR] Per-device CSV export failed: {e}")
            return False

    @staticmethod
    def export_results_json(filepath: str, payload: Dict[str, Any]) -> bool:
        """Export full simulation payload as JSON."""
        try:
            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, default=str)
            return True
        except Exception as e:
            print(f"[ERROR] Results JSON export failed: {e}")
            return False


# ═══════════════════════════════════════════════════════════════════════
# GUIDED LAB EXPERIMENTS
# ═══════════════════════════════════════════════════════════════════════


@dataclass
class LabExperiment:
    """Definition of a guided lab experiment."""
    id: str
    title: str
    objective: str
    description: str
    duration_sec: int
    device_count: int
    technology: str
    parameters_to_vary: List[str]
    expected_outcome: str
    difficulty: str  # "Beginner", "Intermediate", "Advanced"


# Pre-built lab experiments
LAB_EXPERIMENTS = [
    LabExperiment(
        id="LAB-01",
        title="Radio Range vs Spreading Factor",
        objective="Observe how higher SF increases range but reduces data rate",
        description=(
            "Deploy 1 gateway and 1 sensor at increasing distances "
            "(100m, 500m, 1km, 2km, 5km). For each distance, test "
            "SF7 through SF12 and record PDR and airtime."
        ),
        duration_sec=600,
        device_count=2,
        technology="LoRa",
        parameters_to_vary=["spreading_factor", "distance"],
        expected_outcome="SF12 reaches farther but with 30x longer airtime than SF7",
        difficulty="Beginner",
    ),
    LabExperiment(
        id="LAB-02",
        title="Star vs Mesh Topology PDR",
        objective="Compare packet delivery in star and mesh topologies",
        description=(
            "Deploy 10 sensors around 1 gateway. First, connect all "
            "sensors directly to gateway (star). Then, create a "
            "multi-hop mesh. Move some nodes out of gateway range "
            "and observe how mesh maintains connectivity."
        ),
        duration_sec=3600,
        device_count=11,
        technology="Zigbee",
        parameters_to_vary=["topology", "distance"],
        expected_outcome="Mesh maintains connectivity when some nodes are out of direct range",
        difficulty="Intermediate",
    ),
    LabExperiment(
        id="LAB-03",
        title="Duty Cycle Impact on Battery Lifetime",
        objective="Measure how TX interval affects battery drain",
        description=(
            "Deploy 5 identical LoRa sensors with CR2032 batteries. "
            "Set TX intervals of 10s, 30s, 60s, 300s, 900s. "
            "Run simulation for 24 simulated hours and compare "
            "battery levels."
        ),
        duration_sec=86400,
        device_count=6,
        technology="LoRa",
        parameters_to_vary=["packet_interval_sec"],
        expected_outcome="10s interval drains battery 90x faster than 900s",
        difficulty="Beginner",
    ),
    LabExperiment(
        id="LAB-04",
        title="ALOHA vs CSMA/CA Collision Rate",
        objective="Compare collision rates of ALOHA and CSMA/CA at various loads",
        description=(
            "Deploy 20 sensors sending to 1 gateway. Start with "
            "60s TX interval (low load), then reduce to 10s, 5s, 1s. "
            "Compare collision rate with ALOHA (LoRa) vs CSMA/CA (Zigbee)."
        ),
        duration_sec=3600,
        device_count=21,
        technology="LoRa/Zigbee",
        parameters_to_vary=["mac_protocol", "packet_interval_sec"],
        expected_outcome="ALOHA has higher collisions at high load; CSMA/CA avoids most",
        difficulty="Intermediate",
    ),
    LabExperiment(
        id="LAB-05",
        title="LoRa vs Zigbee vs BLE Comparison",
        objective="Compare range, energy, and throughput of three technologies",
        description=(
            "Deploy 3 sensors (one LoRa, one Zigbee, one BLE) at "
            "the same distance from a multi-protocol gateway. "
            "Compare airtime, energy per packet, maximum range, "
            "and data rate."
        ),
        duration_sec=3600,
        device_count=4,
        technology="LoRa/Zigbee/BLE",
        parameters_to_vary=["technology"],
        expected_outcome="LoRa: longest range, lowest rate. BLE: shortest range, highest rate",
        difficulty="Beginner",
    ),
    LabExperiment(
        id="LAB-06",
        title="LEACH vs Direct Routing Energy",
        objective="Demonstrate energy savings of LEACH clustering",
        description=(
            "Deploy 50 sensors in a field with 1 base station. "
            "First run with direct routing (all nodes TX to BS). "
            "Then run with LEACH (rotating cluster heads). "
            "Compare network lifetime."
        ),
        duration_sec=86400,
        device_count=51,
        technology="Zigbee",
        parameters_to_vary=["routing_protocol"],
        expected_outcome="LEACH extends network lifetime by 40-80%",
        difficulty="Advanced",
    ),
    LabExperiment(
        id="LAB-07",
        title="ADR Algorithm Effectiveness",
        objective="Observe how LoRaWAN ADR optimizes SF and power",
        description=(
            "Deploy 5 sensors at varying distances. Start all at "
            "SF12 (worst case). Enable ADR and observe how the "
            "network server gradually adjusts each device to the "
            "optimal SF and TX power."
        ),
        duration_sec=7200,
        device_count=6,
        technology="LoRaWAN",
        parameters_to_vary=["adr_enabled", "distance"],
        expected_outcome="ADR reduces nearby nodes to SF7, saves airtime and energy",
        difficulty="Intermediate",
    ),
    LabExperiment(
        id="LAB-08",
        title="Linear vs R-V Battery Model",
        objective="Compare linear and R-V non-linear battery predictions",
        description=(
            "Deploy 2 identical sensors. Run one with linear battery "
            "model, one with Rakhmatov-Vrudhula (R-V) model. "
            "Both send at 120mA TX bursts with 99% sleep. "
            "Observe how rate capacity and recovery effects "
            "change the predicted lifetime."
        ),
        duration_sec=86400,
        device_count=2,
        technology="LoRa",
        parameters_to_vary=["battery_model"],
        expected_outcome="R-V model predicts 5-15% less effective capacity due to rate effect",
        difficulty="Advanced",
    ),
]


class LabManager:
    """
    Manages guided lab experiments.

    Provides:
      - List of available labs
      - Setup function to create topology for a lab
      - Lab instructions and expected outcomes
      - Result comparison
    """

    def __init__(self):
        self.labs = {lab.id: lab for lab in LAB_EXPERIMENTS}
        self.current_lab: Optional[LabExperiment] = None

    def get_lab_list(self) -> List[Dict[str, str]]:
        """Return list of available labs with summaries."""
        return [
            {
                "id": lab.id,
                "title": lab.title,
                "difficulty": lab.difficulty,
                "technology": lab.technology,
                "objective": lab.objective,
            }
            for lab in LAB_EXPERIMENTS
        ]

    def get_lab_details(self, lab_id: str) -> Optional[Dict[str, Any]]:
        """Get full details for a specific lab."""
        lab = self.labs.get(lab_id)
        if not lab:
            return None
        return {
            "id": lab.id,
            "title": lab.title,
            "objective": lab.objective,
            "description": lab.description,
            "duration_sec": lab.duration_sec,
            "device_count": lab.device_count,
            "technology": lab.technology,
            "parameters_to_vary": lab.parameters_to_vary,
            "expected_outcome": lab.expected_outcome,
            "difficulty": lab.difficulty,
        }

    def setup_lab(self, lab_id: str) -> Optional[Dict[str, Any]]:
        """
        Create the device topology for a lab experiment.

        Returns:
            Dictionary with {"devices": {}, "connections": {},
                             "settings": {}, "instructions": str}
        """
        lab = self.labs.get(lab_id)
        if not lab:
            return None

        self.current_lab = lab
        devices = {}
        connections = {}

        if lab_id == "LAB-01":
            devices, connections = self._setup_lab01()
        elif lab_id == "LAB-02":
            devices, connections = self._setup_lab02()
        elif lab_id == "LAB-03":
            devices, connections = self._setup_lab03()
        elif lab_id == "LAB-04":
            devices, connections = self._setup_lab04()
        elif lab_id == "LAB-05":
            devices, connections = self._setup_lab05()
        elif lab_id == "LAB-06":
            devices, connections = self._setup_lab06()
        elif lab_id == "LAB-07":
            devices, connections = self._setup_lab07()
        elif lab_id == "LAB-08":
            devices, connections = self._setup_lab08()

        return {
            "devices": devices,
            "connections": connections,
            "settings": {
                "duration_ms": lab.duration_sec * 1000.0,
                "energy_tier": "rv" if "Battery" in lab.title else "state",
            },
            "instructions": lab.description,
            "expected_outcome": lab.expected_outcome,
        }

    def _setup_lab01(self):
        """LAB-01: Radio Range vs SF"""
        devices = {}
        connections = {}

        gw = DeviceConfig(id="gw", name="Gateway", device_type=DeviceType.GATEWAY, x=0, y=0)
        gw.apply_profile("SX1301 (LoRa Gateway)")
        gw.propagation_model = PropagationModel.FREE_SPACE
        devices["gw"] = gw

        distances = [100, 500, 1000, 2000, 5000]
        for i, dist in enumerate(distances):
            s = DeviceConfig(id=f"s{i}", name=f"Sensor {dist}m",
                            device_type=DeviceType.SENSOR, x=dist, y=0)
            s.apply_profile("SX1276 (LoRa)")
            s.propagation_model = PropagationModel.FREE_SPACE
            s.packet_interval_sec = 30.0
            devices[s.id] = s
            c = Connection(id=f"c{i}", device_a_id=s.id, device_b_id="gw")
            connections[c.id] = c

        return devices, connections

    def _setup_lab02(self):
        """LAB-02: Star vs Mesh"""
        devices = {}
        connections = {}

        gw = DeviceConfig(id="gw", name="Coordinator", device_type=DeviceType.COORDINATOR, x=500, y=500)
        gw.apply_profile("CC2530 (Zigbee)")
        devices["gw"] = gw

        import random
        for i in range(10):
            s = DeviceConfig(id=f"s{i}", name=f"Zigbee Node {i}",
                            device_type=DeviceType.END_DEVICE,
                            x=random.uniform(50, 950), y=random.uniform(50, 950))
            s.apply_profile("CC2530 (Zigbee)")
            s.packet_interval_sec = 10.0
            devices[s.id] = s
            c = Connection(id=f"c{i}", device_a_id=s.id, device_b_id="gw")
            connections[c.id] = c

        return devices, connections

    def _setup_lab03(self):
        """LAB-03: Duty Cycle Impact"""
        devices = {}
        connections = {}

        gw = DeviceConfig(id="gw", name="Gateway", device_type=DeviceType.GATEWAY, x=500, y=0)
        gw.apply_profile("SX1301 (LoRa Gateway)")
        devices["gw"] = gw

        intervals = [10, 30, 60, 300, 900]
        for i, interval in enumerate(intervals):
            s = DeviceConfig(id=f"s{i}", name=f"Sensor T={interval}s",
                            device_type=DeviceType.SENSOR, x=100 * (i + 1), y=400)
            s.apply_profile("SX1276 (LoRa)")
            s.packet_interval_sec = float(interval)
            devices[s.id] = s
            c = Connection(id=f"c{i}", device_a_id=s.id, device_b_id="gw")
            connections[c.id] = c

        return devices, connections

    def _setup_lab04(self):
        """LAB-04: ALOHA vs CSMA/CA"""
        devices = {}
        connections = {}
        import random

        gw = DeviceConfig(id="gw", name="Gateway", device_type=DeviceType.GATEWAY, x=500, y=500)
        gw.apply_profile("SX1301 (LoRa Gateway)")
        devices["gw"] = gw

        for i in range(20):
            s = DeviceConfig(id=f"s{i}", name=f"Node {i}",
                            device_type=DeviceType.SENSOR,
                            x=random.uniform(100, 900), y=random.uniform(100, 900))
            s.apply_profile("SX1276 (LoRa)")
            s.packet_interval_sec = 30.0
            devices[s.id] = s
            c = Connection(id=f"c{i}", device_a_id=s.id, device_b_id="gw")
            connections[c.id] = c

        return devices, connections

    def _setup_lab05(self):
        """LAB-05: LoRa vs Zigbee vs BLE"""
        devices = {}
        connections = {}

        gw = DeviceConfig(id="gw", name="Multi-Protocol GW",
                         device_type=DeviceType.GATEWAY, x=0, y=0)
        gw.apply_profile("SX1301 (LoRa Gateway)")
        devices["gw"] = gw

        profiles = [
            ("SX1276 (LoRa)", "LoRa Node", 200),
            ("CC2530 (Zigbee)", "Zigbee Node", 200),
            ("nRF52840 (BLE)", "BLE Node", 200),
        ]
        for i, (profile, name, dist) in enumerate(profiles):
            s = DeviceConfig(id=f"s{i}", name=name,
                            device_type=DeviceType.SENSOR, x=dist, y=100 * i)
            s.apply_profile(profile)
            s.packet_interval_sec = 60.0
            devices[s.id] = s
            c = Connection(id=f"c{i}", device_a_id=s.id, device_b_id="gw")
            connections[c.id] = c

        return devices, connections

    def _setup_lab06(self):
        """LAB-06: LEACH vs Direct"""
        devices = {}
        connections = {}
        import random

        bs = DeviceConfig(id="bs", name="Base Station",
                         device_type=DeviceType.GATEWAY, x=500, y=500)
        bs.apply_profile("CC2530 (Zigbee)")
        bs.battery_capacity_mah = 999999
        devices["bs"] = bs

        for i in range(50):
            s = DeviceConfig(id=f"s{i}", name=f"Sensor {i}",
                            device_type=DeviceType.SENSOR,
                            x=random.uniform(0, 1000), y=random.uniform(0, 1000))
            s.apply_profile("CC2530 (Zigbee)")
            s.packet_interval_sec = 30.0
            devices[s.id] = s
            c = Connection(id=f"c{i}", device_a_id=s.id, device_b_id="bs")
            connections[c.id] = c

        return devices, connections

    def _setup_lab07(self):
        """LAB-07: ADR"""
        devices = {}
        connections = {}

        gw = DeviceConfig(id="gw", name="LoRaWAN Gateway",
                         device_type=DeviceType.GATEWAY, x=0, y=0)
        gw.apply_profile("SX1301 (LoRa Gateway)")
        devices["gw"] = gw

        distances = [100, 300, 700, 1500, 3000]
        for i, dist in enumerate(distances):
            s = DeviceConfig(id=f"s{i}", name=f"Device {dist}m",
                            device_type=DeviceType.SENSOR, x=dist, y=0)
            s.apply_profile("SX1276 (LoRa)")
            s.technology = WirelessTechnology.LORAWAN
            s.spreading_factor = 12  # Start at worst case
            s.packet_interval_sec = 60.0
            devices[s.id] = s
            c = Connection(id=f"c{i}", device_a_id=s.id, device_b_id="gw")
            connections[c.id] = c

        return devices, connections

    def _setup_lab08(self):
        """LAB-08: Linear vs R-V Battery"""
        devices = {}
        connections = {}

        gw = DeviceConfig(id="gw", name="Gateway",
                         device_type=DeviceType.GATEWAY, x=500, y=0)
        gw.apply_profile("SX1301 (LoRa Gateway)")
        devices["gw"] = gw

        for i, model_name in enumerate(["Linear", "R-V"]):
            s = DeviceConfig(id=f"s{i}", name=f"Sensor ({model_name})",
                            device_type=DeviceType.SENSOR, x=200 * (i + 1), y=400)
            s.apply_profile("SX1276 (LoRa)")
            s.packet_interval_sec = 60.0
            devices[s.id] = s
            c = Connection(id=f"c{i}", device_a_id=s.id, device_b_id="gw")
            connections[c.id] = c

        return devices, connections


# ═══════════════════════════════════════════════════════════════════════
# VALIDATION TESTS
# ═══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import tempfile
    import shutil

    print("=" * 60)
    print("LPSim Save/Load & Labs — Validation Tests")
    print("=" * 60)

    # ── Test 1: Save and load project ──
    print("\n[TEST 1] Save and load project")
    tmp_dir = tempfile.mkdtemp()

    dev1 = DeviceConfig(id="d1", name="Test Sensor", x=100, y=200)
    dev1.apply_profile("SX1276 (LoRa)")
    dev2 = DeviceConfig(id="d2", name="Test Gateway", x=500, y=500,
                       device_type=DeviceType.GATEWAY)
    dev2.apply_profile("SX1301 (LoRa Gateway)")

    conn = Connection(id="c1", device_a_id="d1", device_b_id="d2")

    filepath = os.path.join(tmp_dir, "test_project")
    ok = ProjectManager.save(filepath, {"d1": dev1, "d2": dev2}, {"c1": conn},
                            project_name="Test Project")
    assert ok, "Save should succeed"
    print(f"  Saved to: {filepath}.lpsim.json")

    loaded = ProjectManager.load(filepath + ".lpsim.json")
    assert loaded is not None, "Load should succeed"
    assert len(loaded["devices"]) == 2, "Should have 2 devices"
    assert len(loaded["connections"]) == 1, "Should have 1 connection"
    assert loaded["devices"]["d1"].name == "Test Sensor"
    print(f"  Loaded: {loaded['metadata']}")
    print("  ✓ PASS")

    # ── Test 2: Export CSV ──
    print("\n[TEST 2] Export metrics CSV")
    metrics_history = [
        {"timestamp_ms": 1000, "total_packets_sent": 10, "total_packets_received": 9,
         "total_packets_collided": 1, "total_packets_lost": 0,
         "packet_delivery_ratio": 0.9, "throughput_bps": 1000,
         "average_delay_ms": 5.0, "total_energy_consumed_mj": 50.0,
         "collision_rate": 0.1, "network_lifetime_hours": 100},
        {"timestamp_ms": 2000, "total_packets_sent": 20, "total_packets_received": 18,
         "total_packets_collided": 2, "total_packets_lost": 0,
         "packet_delivery_ratio": 0.9, "throughput_bps": 1200,
         "average_delay_ms": 4.5, "total_energy_consumed_mj": 100.0,
         "collision_rate": 0.1, "network_lifetime_hours": 95},
    ]

    csv_path = os.path.join(tmp_dir, "metrics.csv")
    ok = DataExporter.export_metrics_csv(csv_path, metrics_history)
    assert ok, "CSV export should succeed"
    print(f"  Exported to: {csv_path}")

    # Verify CSV
    with open(csv_path, "r") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    assert len(rows) == 2, f"Expected 2 rows, got {len(rows)}"
    print("  ✓ PASS")

    # ── Test 3: Lab manager ──
    print("\n[TEST 3] Lab experiment listing")
    lab_mgr = LabManager()
    labs = lab_mgr.get_lab_list()
    print(f"  Available labs: {len(labs)}")
    for lab in labs:
        print(f"    {lab['id']}: {lab['title']} ({lab['difficulty']})")
    assert len(labs) == 8, f"Expected 8 labs, got {len(labs)}"
    print("  ✓ PASS")

    # ── Test 4: Lab setup ──
    print("\n[TEST 4] Lab setup: LAB-01")
    result = lab_mgr.setup_lab("LAB-01")
    assert result is not None, "Lab setup should succeed"
    print(f"  Devices: {len(result['devices'])}")
    print(f"  Connections: {len(result['connections'])}")
    print(f"  Instructions: {result['instructions'][:80]}...")
    assert len(result["devices"]) == 6, "LAB-01 should have 6 devices (1 GW + 5 sensors)"
    print("  ✓ PASS")

    # ── Test 5: Lab setup all labs ──
    print("\n[TEST 5] Setup all 8 labs")
    for lab in labs:
        r = lab_mgr.setup_lab(lab["id"])
        assert r is not None, f"{lab['id']} setup failed"
        print(f"  {lab['id']}: {len(r['devices'])} devices, {len(r['connections'])} connections ✓")
    print("  ✓ PASS")

    # Cleanup
    shutil.rmtree(tmp_dir, ignore_errors=True)

    print("\n" + "=" * 60)
    print("ALL SAVE/LOAD & LAB TESTS PASSED ✓")
    print("=" * 60)
