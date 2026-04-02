"""
LPSim Discrete Event Simulation Engine
========================================

True event-driven DES engine for IoT/WSN network simulation.
Uses a min-heap priority queue (heapq) to process events in
chronological order without wasted computation between events.

Architecture:
  - Events (SimulationEvent) are inserted into a heapq priority queue
  - Engine pops the earliest event, advances the clock, processes it
  - Processing may schedule new future events
  - Engine runs in a QThread for GUI responsiveness
  - Communication with GUI via Qt signals (not direct access)

This is how NS-3 works internally, wrapped with Qt signals
for GUI integration.

Author: LPSim Team
Version: 1.0.0
"""

from __future__ import annotations

import heapq
import math
import random
import time
from typing import Dict, List, Tuple, Optional, Any

from PyQt5.QtCore import QObject, pyqtSignal, QThread, QCoreApplication

from core.models import (
    DeviceConfig,
    Packet,
    Connection,
    SimulationEvent,
    SimulationMetrics,
    DeviceType,
    DeviceState,
    EventType,
    PacketType,
    WirelessTechnology,
    PropagationModel,
    MACProtocol,
    TECH_SPECS,
)
from core.radio import RadioModel
from core.energy import EnergyTracker
from core.environment import ChannelModel, EnvironmentConfig
from core.regulatory import RegulatoryEngine
from core.mobility import RandomWaypointMobility, GaussMarkovMobility, LinearMobility
from core.validator import ConfigValidator
from protocols.lorawan import LoRaWANMAC
from protocols.lorawan import LoRaPHY
from protocols.collision import CollisionEngine, OnAirFrame


class SimulationEngine(QObject):
    """
    True Discrete Event Simulation engine for IoT/WSN networks.

    Processes events from a min-heap priority queue in strict
    chronological order. Each event handler may schedule future events.
    The engine communicates with the GUI via Qt signals.
    """

    # ═══ Qt Signals — connect to GUI slots ═══
    time_tick = pyqtSignal(float)               # current sim time ms
    packet_transmitted = pyqtSignal(dict)        # packet info
    packet_received = pyqtSignal(dict)           # packet info
    packet_lost = pyqtSignal(dict)               # packet info with reason
    packet_collided = pyqtSignal(dict)           # collision info
    device_state_changed = pyqtSignal(str, str)  # device_id, new_state_name
    device_died = pyqtSignal(str)                # device_id
    metrics_updated = pyqtSignal(dict)           # SimulationMetrics as dict
    regulatory_violation = pyqtSignal(str, dict) # device_id, violation info
    simulation_finished = pyqtSignal(dict)       # final summary dict
    log_message = pyqtSignal(str)                # text log messages

    def __init__(self, parent=None):
        super().__init__(parent)

        # ── Network topology ──
        self.devices: Dict[str, DeviceConfig] = {}
        self.connections: Dict[str, Connection] = {}
        self.energy_trackers: Dict[str, EnergyTracker] = {}
        self.lorawan_macs: Dict[str, LoRaWANMAC] = {}

        # ── Event queue (heapq min-heap) ──
        self.event_queue: List[SimulationEvent] = []

        # ── Simulation time ──
        self.sim_time_ms: float = 0.0
        self.sim_duration_ms: float = 0.0        # 0 = infinite
        self.sim_speed: float = 1.0              # real-time multiplier

        # ── Control state ──
        self.running: bool = False
        self.paused: bool = False

        # ── Active transmissions (for collision detection) ──
        self.active_transmissions: List[Dict[str, Any]] = []
        # Each: {packet: Packet, start_ms: float, end_ms: float, sender_id: str}

        # ── Duty cycle counters ──
        self.duty_cycle_counters: Dict[str, Dict[float, float]] = {}
        # {device_id: {freq_mhz: cumulative_airtime_ms}}
        self.duty_cycle_window_ms: float = 3_600_000.0  # 1 hour rolling window

        # ── Regulatory region ──
        self.region: str = "EU_868"
        self.regulatory_engine = RegulatoryEngine(self.region)

        # ── Metrics accumulators ──
        self.metrics = SimulationMetrics()
        self.packet_log: List[Dict[str, Any]] = []
        self.delay_samples: List[float] = []
        self._delivered_packet_ids: set[str] = set()

        # ── Radio model ──
        self.radio = RadioModel()
        self.energy_model_tier: str = "linear"

        # ── Performance tracking ──
        self.events_processed: int = 0
        self.real_start_time: float = 0.0
        self.mobility_models: Dict[str, Any] = {}
        self.environment_settings: Dict[str, Any] = {}
        self.channel_model: Optional[ChannelModel] = None
        self.collision_engine = CollisionEngine()

    def initialize(self, devices: Dict[str, DeviceConfig],
                   connections: Dict[str, Connection],
                   duration_ms: float = 0,
                   energy_tier: str = "linear",
                   region: str = "EU_868",
                   environment_settings: Optional[Dict[str, Any]] = None):
        """
        Set up simulation with given topology.

        Steps:
          1. Store devices and connections
          2. Create EnergyTracker for each device
          3. Schedule initial TX events for all SENSOR devices
          4. Schedule periodic METRIC_COLLECT events
          5. Schedule DUTY_CYCLE_RESET events (hourly)

        Args:
            devices: Dict of device_id → DeviceConfig.
            connections: Dict of connection_id → Connection.
            duration_ms: Simulation duration (0 = infinite).
            energy_tier: Battery model tier ("linear", "state", "rv").
            region: Regulatory region ("EU_868", "US_915").
            environment_settings: Global environment and collision settings.
        """
        self.devices = dict(devices)
        self.connections = dict(connections)
        self.sim_duration_ms = duration_ms
        self.energy_model_tier = energy_tier
        self.region = region
        self.regulatory_engine = RegulatoryEngine(region)
        self.environment_settings = dict(environment_settings or {})

        validation_results = ConfigValidator.validate_topology(self.devices, self.connections, region)
        errors = [r for r in validation_results if r.severity == "error"]
        warnings = [r for r in validation_results if r.severity == "warning"]

        for res in warnings:
            self.log_message.emit(
                f"[VALIDATION][WARN] {res.parameter}: {res.message} -> {res.solution}"
            )
        for res in errors:
            self.log_message.emit(
                f"[VALIDATION][ERROR] {res.parameter}: {res.message} -> {res.solution}"
            )
        if errors:
            raise ValueError(
                "Invalid simulation configuration. "
                f"Found {len(errors)} error(s)."
            )

        # Reset state
        self.event_queue = []
        self.sim_time_ms = 0.0
        self.metrics = SimulationMetrics()
        self.packet_log = []
        self.delay_samples = []
        self._delivered_packet_ids = set()
        self.active_transmissions = []
        self.duty_cycle_counters = {}
        self.events_processed = 0
        self.mobility_models = {}
        self.lorawan_macs = {}
        self.channel_model = None
        self.collision_engine = CollisionEngine(
            enable_capture=bool(self.environment_settings.get("capture_effect", True)),
            capture_threshold_db=float(self.environment_settings.get("capture_threshold_db", 6.0)),
            enable_cross_sf=bool(self.environment_settings.get("cross_sf_interference", True)),
        )

        # Initialize environment-aware channel model when settings are provided.
        if self.environment_settings:
            self.channel_model = ChannelModel(EnvironmentConfig.from_dict(self.environment_settings))

        # Create energy trackers
        self.energy_trackers = {}
        for dev_id, dev in self.devices.items():
            self.energy_trackers[dev_id] = EnergyTracker(dev, energy_tier)
            self.duty_cycle_counters[dev_id] = {}
            if dev.technology == WirelessTechnology.LORAWAN:
                self.lorawan_macs[dev_id] = LoRaWANMAC(dev)

        # Schedule initial TX events for sensor devices
        for dev_id, dev in self.devices.items():
            if dev.device_type in (DeviceType.SENSOR, DeviceType.END_DEVICE):
                if dev.is_powered_on and not dev.is_battery_dead():
                    # Random offset 0–5000ms to avoid synchronized starts
                    offset = random.uniform(0, min(5000, dev.packet_interval_sec * 500))
                    self.schedule_event(SimulationEvent(
                        time_ms=offset,
                        event_type=EventType.TX_START,
                        device_id=dev_id,
                        priority=5,
                    ))

        # Schedule periodic metric collection (every 1 second of sim time)
        self.schedule_event(SimulationEvent(
            time_ms=1000.0,
            event_type=EventType.METRIC_COLLECT,
            device_id="__system__",
            priority=10,
        ))

        # Schedule hourly duty cycle reset
        self.schedule_event(SimulationEvent(
            time_ms=self.duty_cycle_window_ms,
            event_type=EventType.DUTY_CYCLE_RESET,
            device_id="__system__",
            priority=10,
        ))

        # Initialize mobility models for dynamic nodes.
        if self.devices:
            xs = [d.x for d in self.devices.values()]
            ys = [d.y for d in self.devices.values()]
            pad = 250.0
            bounds = (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)
            for dev_id, dev in self.devices.items():
                model_name = str(getattr(dev, "mobility_model", "static")).lower()
                if model_name == "random_waypoint":
                    self.mobility_models[dev_id] = RandomWaypointMobility(dev, bounds)
                elif model_name == "gauss_markov":
                    self.mobility_models[dev_id] = GaussMarkovMobility(dev, bounds)
                elif model_name == "linear":
                    self.mobility_models[dev_id] = LinearMobility(dev, bounds)

        if self.mobility_models:
            self.schedule_event(SimulationEvent(
                time_ms=100.0,
                event_type=EventType.MOBILITY_UPDATE,
                device_id="__system__",
                priority=8,
            ))

        self.log_message.emit(
            f"[INIT] Simulation initialized: {len(self.devices)} devices, "
            f"{len(self.connections)} connections, "
            f"duration={duration_ms/1000:.0f}s, energy={energy_tier}"
        )

    def schedule_event(self, event: SimulationEvent):
        """Push event onto the priority queue."""
        heapq.heappush(self.event_queue, event)

    def start(self):
        """Begin simulation processing."""
        self.running = True
        self.paused = False
        self.real_start_time = time.time()
        self.log_message.emit("[START] Simulation started")
        self._run_loop()

    def pause(self):
        """Toggle pause state."""
        self.paused = not self.paused
        state_str = "PAUSED" if self.paused else "RESUMED"
        self.log_message.emit(f"[{state_str}] at t={self.sim_time_ms:.1f}ms")

    def stop(self):
        """Stop simulation, emit final results."""
        self.running = False
        self.log_message.emit(
            f"[STOP] Simulation stopped at t={self.sim_time_ms:.1f}ms, "
            f"{self.events_processed} events processed"
        )
        self._emit_final_results()

    def step(self):
        """Process exactly one event (for step-by-step mode)."""
        if self.event_queue:
            self._process_next_event()

    def _run_loop(self):
        """
        Main simulation loop.

        Processes events from the queue until stopped, paused,
        queue empty, or duration exceeded. Yields control to
        the Qt event loop periodically to keep the GUI responsive.
        """
        batch_count = 0
        last_yield_time = time.time()

        while self.running and not self.paused and self.event_queue:
            # Check duration limit
            if self.sim_duration_ms > 0 and self.sim_time_ms >= self.sim_duration_ms:
                self.stop()
                return

            self._process_next_event()
            batch_count += 1

            # Yield to Qt event loop every 100 events or every 50ms real time
            if batch_count >= 100:
                now = time.time()
                if now - last_yield_time > 0.05:  # 50ms real time
                    QCoreApplication.processEvents()
                    last_yield_time = now
                batch_count = 0

        if not self.event_queue and self.running:
            self.stop()

    def _process_next_event(self):
        """
        Pop the earliest event, advance clock, and dispatch to handler.
        """
        if not self.event_queue:
            return

        event = heapq.heappop(self.event_queue)
        self.sim_time_ms = event.time_ms
        self.events_processed += 1

        # Dispatch to handler
        handlers = {
            EventType.TX_START: self._handle_tx_start,
            EventType.TX_END: self._handle_tx_end,
            EventType.RX_START: self._handle_rx_start,
            EventType.RX_END: self._handle_rx_end,
            EventType.RX1_WINDOW_OPEN: self._handle_rx1_open,
            EventType.RX1_WINDOW_CLOSE: self._handle_rx1_close,
            EventType.RX2_WINDOW_OPEN: self._handle_rx2_open,
            EventType.RX2_WINDOW_CLOSE: self._handle_rx2_close,
            EventType.STATE_CHANGE: self._handle_state_change,
            EventType.METRIC_COLLECT: self._handle_metric_collect,
            EventType.COLLISION_CHECK: self._handle_collision_check,
            EventType.DUTY_CYCLE_RESET: self._handle_duty_reset,
            EventType.NODE_DEATH: self._handle_node_death,
            EventType.MOBILITY_UPDATE: self._handle_mobility_update,
            EventType.SLEEP_WAKE: self._handle_sleep_wake,
        }

        handler = handlers.get(event.event_type)
        if handler:
            handler(event)

        # Emit time tick (throttled — only every 10th event)
        if self.events_processed % 10 == 0:
            self.time_tick.emit(self.sim_time_ms)

    # ═══════════════════════════════════════════════════════════════════
    # EVENT HANDLERS
    # ═══════════════════════════════════════════════════════════════════

    def _handle_tx_start(self, event: SimulationEvent):
        """
        Handle transmission start event.

        Complete flow:
          1. Validate device (powered on, battery alive)
          2. Calculate airtime
          3. Check duty cycle compliance
          4. Create Packet, consume TX energy
          5. Find receivers and schedule RX events
          6. Check for collisions with active transmissions
          7. Schedule next TX for this device
        """
        dev_id = event.device_id
        dev = self.devices.get(dev_id)
        if not dev:
            return

        # 1. Check device is alive
        if not dev.is_powered_on:
            return
        if dev.is_battery_dead():
            self._schedule_node_death(dev_id)
            return

        # 2. Calculate airtime
        tech = dev.technology
        if tech == WirelessTechnology.LORAWAN and dev_id in self.lorawan_macs:
            mac = self.lorawan_macs[dev_id]
            uplink = mac.prepare_uplink(
                payload_bytes=dev.app_payload_bytes,
                confirmed=dev.confirmed_uplinks,
                now_ms=self.sim_time_ms,
            )

            if uplink.get("duty_cycle_blocked", False):
                next_allowed = float(uplink.get("next_allowed_time_ms", self.sim_time_ms + 1000.0))
                self.schedule_event(SimulationEvent(
                    time_ms=next_allowed,
                    event_type=EventType.TX_START,
                    device_id=dev_id,
                    priority=5,
                ))
                return

            dev.frequency_mhz = float(uplink.get("frequency_mhz", dev.frequency_mhz))
            dev.spreading_factor = int(uplink.get("sf", dev.spreading_factor))
            dev.bandwidth_khz = float(uplink.get("bw_khz", dev.bandwidth_khz))
            dev.tx_power_dbm = float(uplink.get("tx_power_dbm", dev.tx_power_dbm))
            dev.initial_data_rate = int(uplink.get("data_rate", dev.initial_data_rate))
            dev.tx_power_index = int(mac.current_tx_power_index)
            dev.frame_counter_up = int(uplink.get("frame_counter", dev.frame_counter_up))
            airtime = float(uplink.get("airtime_ms", 0.0))
            if airtime <= 0.0:
                airtime = RadioModel.calculate_lora_airtime(
                    payload_bytes=dev.app_payload_bytes + 13,
                    spreading_factor=dev.spreading_factor,
                    bandwidth_khz=dev.bandwidth_khz,
                    coding_rate_str=dev.coding_rate,
                )
        elif tech in (WirelessTechnology.LORA,):
            airtime = RadioModel.calculate_lora_airtime(
                payload_bytes=dev.packet_size_bytes,
                spreading_factor=dev.spreading_factor,
                bandwidth_khz=dev.bandwidth_khz,
                coding_rate_str=dev.coding_rate,
            )
        else:
            specs = TECH_SPECS.get(tech, {})
            dr_range = specs.get("data_rate_range", (1.0, 1.0))
            avg_rate = (dr_range[0] + dr_range[1]) / 2.0
            airtime = RadioModel.calculate_generic_airtime(
                dev.packet_size_bytes, avg_rate
            )

        # 3. Regulatory preflight (frequency/power/duty-cycle)
        validation = self.regulatory_engine.validate_transmission(
            device_id=dev_id,
            freq_mhz=dev.frequency_mhz,
            tx_power_dbm=dev.tx_power_dbm,
            airtime_ms=airtime,
            current_time_ms=self.sim_time_ms,
        )
        if not validation["allowed"]:
            # Schedule retry after holdoff period
            holdoff_ms = max(float(validation.get("holdoff_ms", 0.0)), 1000.0)
            if holdoff_ms <= 0:
                holdoff_ms = 1000.0

            reasons = validation.get("violations", [])
            self.regulatory_violation.emit(dev_id, {
                "type": "regulatory_block",
                "violations": reasons,
                "warnings": validation.get("warnings", []),
                "current_usage_percent": validation.get("current_duty_percent", 0.0),
                "limit_percent": validation.get("duty_limit_percent", 0.0),
                "holdoff_ms": holdoff_ms,
                "frequency_mhz": dev.frequency_mhz,
                "tx_power_dbm": dev.tx_power_dbm,
            })
            reason_text = "; ".join(reasons) if reasons else "regulatory validation failed"
            self.log_message.emit(f"[REG] {dev.name}: blocked TX ({reason_text}), holdoff {holdoff_ms:.0f}ms")
            # Retry after holdoff
            self.schedule_event(SimulationEvent(
                time_ms=self.sim_time_ms + holdoff_ms,
                event_type=EventType.TX_START,
                device_id=dev_id,
                priority=5,
            ))
            return

        # 4. Change state to TRANSMITTING
        prev_state = dev.state
        dev.state = DeviceState.TRANSMITTING
        self.device_state_changed.emit(dev_id, DeviceState.TRANSMITTING.name)

        # 5. Create Packet
        packet = Packet(
            source_id=dev_id,
            packet_type=PacketType.DATA,
            size_bytes=(dev.app_payload_bytes if dev.technology == WirelessTechnology.LORAWAN else dev.packet_size_bytes),
            frequency_mhz=dev.frequency_mhz,
            tx_power_dbm=dev.tx_power_dbm,
            spreading_factor=dev.spreading_factor,
            bandwidth_khz=dev.bandwidth_khz,
            coding_rate=dev.coding_rate,
            timestamp_ms=self.sim_time_ms,
            airtime_ms=airtime,
        )

        # 6. Consume TX energy
        tracker = self.energy_trackers.get(dev_id)
        if tracker:
            result = tracker.on_tx(airtime, self.sim_time_ms)
            if result and result.get("is_dead", False):
                self._schedule_node_death(dev_id)
                return

        # 7. Update duty cycle counter and regulatory tracker
        if dev_id not in self.duty_cycle_counters:
            self.duty_cycle_counters[dev_id] = {}
        freq = dev.frequency_mhz
        self.duty_cycle_counters[dev_id][freq] = (
            self.duty_cycle_counters[dev_id].get(freq, 0.0) + airtime
        )
        self.regulatory_engine.record_transmission(
            device_id=dev_id,
            freq_mhz=freq,
            airtime_ms=airtime,
            current_time_ms=self.sim_time_ms,
        )

        # 8. Add to active transmissions
        tx_info = {
            "packet": packet,
            "start_ms": self.sim_time_ms,
            "end_ms": self.sim_time_ms + airtime,
            "sender_id": dev_id,
        }
        self.active_transmissions.append(tx_info)

        # 9. Schedule TX_END
        self.schedule_event(SimulationEvent(
            time_ms=self.sim_time_ms + airtime,
            event_type=EventType.TX_END,
            device_id=dev_id,
            packet=packet,
            priority=3,
        ))

        # 10. Find receivers and schedule RX events
        receivers = self._find_receivers(dev, packet)
        for rx_id, link_info in receivers:
            rx_dev = self.devices.get(rx_id)
            if not rx_dev or not rx_dev.is_powered_on or rx_dev.is_battery_dead():
                continue

            # Create a copy of packet with receiver-specific parameters
            rx_packet = Packet(
                id=packet.id,
                source_id=dev_id,
                destination_id=rx_id,
                packet_type=packet.packet_type,
                size_bytes=packet.size_bytes,
                frequency_mhz=packet.frequency_mhz,
                tx_power_dbm=packet.tx_power_dbm,
                spreading_factor=packet.spreading_factor,
                bandwidth_khz=packet.bandwidth_khz,
                coding_rate=packet.coding_rate,
                timestamp_ms=packet.timestamp_ms,
                airtime_ms=packet.airtime_ms,
                rssi_dbm=link_info["rssi_dbm"],
                snr_db=link_info["snr_db"],
                path_loss_db=link_info["path_loss_db"],
                distance_m=link_info["distance_m"],
            )

            # Check PER — random packet error
            per = link_info.get("estimated_per", 0.0)
            if random.random() < per:
                rx_packet.error = True

            # Propagation delay (speed of light — negligible but included)
            prop_delay = link_info["distance_m"] / RadioModel.C * 1000.0  # ms

            # Schedule RX_START at receiver
            self.schedule_event(SimulationEvent(
                time_ms=self.sim_time_ms + prop_delay,
                event_type=EventType.RX_START,
                device_id=rx_id,
                packet=rx_packet,
                priority=4,
            ))

        # 11. Check for collisions with other active transmissions
        self._check_collisions_for_packet(packet)

        # 12. Schedule next periodic TX only for traffic-generating originators.
        event_kind = (event.data or {}).get("type", "periodic")
        is_traffic_generator = dev.device_type in (
            DeviceType.SENSOR,
            DeviceType.END_DEVICE,
            DeviceType.MOBILE_NODE,
        )
        is_original_tx = packet.source_id == dev_id
        if is_traffic_generator and is_original_tx and event_kind != "relay":
            next_tx_time = self.sim_time_ms + (dev.packet_interval_sec * 1000.0)
            self.schedule_event(SimulationEvent(
                time_ms=next_tx_time,
                event_type=EventType.TX_START,
                device_id=dev_id,
                data={"type": "periodic"},
                priority=5,
            ))

        # 13. Update metrics and emit signal
        dev.packets_sent += 1
        if is_traffic_generator and is_original_tx and event_kind != "relay":
            self.metrics.packets_originated += 1
            self.metrics.total_packets_sent += 1
        else:
            self.metrics.packets_relayed_tx += 1
        dev.total_tx_time_ms += airtime

        self.packet_transmitted.emit(packet.to_dict())

    def _handle_tx_end(self, event: SimulationEvent):
        """
        Transmission complete.
          1. Remove packet from active transmissions
          2. Set device to IDLE
          3. For LoRaWAN: schedule RX windows
          4. Otherwise: schedule sleep
        """
        dev_id = event.device_id
        dev = self.devices.get(dev_id)
        if not dev:
            return

        # Remove from active transmissions
        self.active_transmissions = [
            tx for tx in self.active_transmissions
            if not (tx["sender_id"] == dev_id and
                    event.packet and tx["packet"].id == event.packet.id)
        ]

        # Set state to IDLE
        dev.state = DeviceState.IDLE
        self.device_state_changed.emit(dev_id, DeviceState.IDLE.name)

        # For LoRaWAN Class A: schedule RX windows
        if dev.technology == WirelessTechnology.LORAWAN:
            tx_end_ms = self.sim_time_ms
            mac = self.lorawan_macs.get(dev_id)
            rx1 = mac.process_rx1_window(tx_end_ms) if mac else {"open_time_ms": tx_end_ms + 1000.0, "duration_ms": 10.0}
            rx2 = mac.process_rx2_window(tx_end_ms) if mac else {"open_time_ms": tx_end_ms + 2000.0, "duration_ms": 32.77}

            # RX1 window opens at TX_END + 1000ms
            self.schedule_event(SimulationEvent(
                time_ms=float(rx1.get("open_time_ms", tx_end_ms + 1000.0)),
                event_type=EventType.RX1_WINDOW_OPEN,
                device_id=dev_id,
                packet=event.packet,
                data=rx1,
                priority=3,
            ))

            # RX2 window opens at TX_END + 2000ms
            self.schedule_event(SimulationEvent(
                time_ms=float(rx2.get("open_time_ms", tx_end_ms + 2000.0)),
                event_type=EventType.RX2_WINDOW_OPEN,
                device_id=dev_id,
                packet=event.packet,
                data=rx2,
                priority=3,
            ))
        else:
            # Non-LoRaWAN: go to sleep after short idle
            self.schedule_event(SimulationEvent(
                time_ms=self.sim_time_ms + 10.0,  # 10ms processing
                event_type=EventType.SLEEP_WAKE,
                device_id=dev_id,
                data={"action": "sleep"},
                priority=7,
            ))

    def _handle_rx_start(self, event: SimulationEvent):
        """
        Packet arrives at receiver.
          1. Check receiver is alive
          2. Set state to RECEIVING
          3. Consume RX energy
          4. Schedule RX_END
        """
        dev_id = event.device_id
        dev = self.devices.get(dev_id)
        packet = event.packet
        if not dev or not packet:
            return

        if not dev.is_powered_on or dev.is_battery_dead():
            return

        # Set state
        dev.state = DeviceState.RECEIVING
        self.device_state_changed.emit(dev_id, DeviceState.RECEIVING.name)

        # Consume RX energy
        tracker = self.energy_trackers.get(dev_id)
        if tracker:
            tracker.on_rx(packet.airtime_ms, self.sim_time_ms)

        # Schedule RX_END
        self.schedule_event(SimulationEvent(
            time_ms=self.sim_time_ms + packet.airtime_ms,
            event_type=EventType.RX_END,
            device_id=dev_id,
            packet=packet,
            priority=3,
        ))

    def _handle_rx_end(self, event: SimulationEvent):
        """
        Packet reception complete.
          1. Check collision flag → emit collided
          2. Check error flag → emit lost
          3. If successful → emit received, update metrics
        """
        dev_id = event.device_id
        dev = self.devices.get(dev_id)
        packet = event.packet
        if not dev or not packet:
            return

        # Track all physical receptions (includes overhearing/relay opportunities).
        self.metrics.total_radio_receptions += 1

        # End-to-end delivery is only counted when packet reaches a sink node.
        is_final_destination = dev.device_type in (
            DeviceType.GATEWAY,
            DeviceType.COORDINATOR,
            DeviceType.CONTROLLER,
        )

        if packet.collided:
            self.metrics.total_packets_collided += 1
            self.packet_collided.emit(packet.to_dict())
            self.log_message.emit(
                f"[COLLISION] Packet {packet.id} at {dev.name}"
            )
        elif packet.error:
            dev.packets_lost += 1
            self.metrics.total_packets_lost += 1
            self.packet_lost.emit({
                **packet.to_dict(),
                "reason": "packet_error",
            })
        else:
            if is_final_destination and packet.id not in self._delivered_packet_ids:
                packet.received = True
                self._delivered_packet_ids.add(packet.id)

                dev.packets_received += 1
                self.metrics.packets_delivered += 1
                self.metrics.total_packets_received += 1

                # Calculate delay for final delivery only.
                delay = self.sim_time_ms - packet.timestamp_ms
                self.delay_samples.append(delay)

                self._update_connection_stats(packet.source_id, dev_id, success=True)
                self.packet_received.emit(packet.to_dict())

                src_mac = self.lorawan_macs.get(packet.source_id)
                src_dev = self.devices.get(packet.source_id)
                if src_mac and src_dev and src_dev.adr_enabled:
                    adr = src_mac.run_adr(packet.snr_db)
                    if adr:
                        src_dev.initial_data_rate = int(adr.get("new_dr", src_dev.initial_data_rate))
                        src_dev.spreading_factor = int(adr.get("new_sf", src_dev.spreading_factor))
                        src_dev.bandwidth_khz = float(adr.get("new_bw", src_dev.bandwidth_khz))
                        src_dev.tx_power_dbm = float(adr.get("new_tx_power_dbm", src_dev.tx_power_dbm))
                        src_dev.tx_power_index = int(src_mac.current_tx_power_index)
                        src_dev.frame_counter_down += 1
            else:
                self.metrics.packets_relayed += 1

        # Log packet event
        self.packet_log.append({
            "time_ms": self.sim_time_ms,
            "packet_id": packet.id,
            "source": packet.source_id,
            "dest": dev_id,
            "received": packet.received,
            "collided": packet.collided,
            "error": packet.error,
            "rssi": packet.rssi_dbm,
            "snr": packet.snr_db,
        })

        # Set state back to IDLE
        dev.state = DeviceState.IDLE
        self.device_state_changed.emit(dev_id, DeviceState.IDLE.name)

    def _handle_rx1_open(self, event: SimulationEvent):
        """LoRaWAN: Open RX1 window on same freq/SF."""
        dev_id = event.device_id
        dev = self.devices.get(dev_id)
        if not dev:
            return

        dev.state = DeviceState.RECEIVING
        self.device_state_changed.emit(dev_id, DeviceState.RECEIVING.name)

        # RX1 listens for one symbol window + optional guard time from LoRaWAN MAC.
        t_sym = float((event.data or {}).get(
            "duration_ms",
            (2 ** dev.spreading_factor) / (dev.bandwidth_khz * 1000.0) * 1000.0,
        ))
        self.schedule_event(SimulationEvent(
            time_ms=self.sim_time_ms + t_sym,
            event_type=EventType.RX1_WINDOW_CLOSE,
            device_id=dev_id,
            priority=3,
        ))

        # Consume RX energy for listen duration
        tracker = self.energy_trackers.get(dev_id)
        if tracker:
            tracker.on_rx(t_sym, self.sim_time_ms)

    def _handle_rx1_close(self, event: SimulationEvent):
        """Close RX1 window. If no downlink, wait for RX2."""
        dev_id = event.device_id
        dev = self.devices.get(dev_id)
        if dev:
            dev.state = DeviceState.IDLE
            self.device_state_changed.emit(dev_id, DeviceState.IDLE.name)

    def _handle_rx2_open(self, event: SimulationEvent):
        """Open RX2 on 869.525 MHz at SF12."""
        dev_id = event.device_id
        dev = self.devices.get(dev_id)
        if not dev:
            return

        dev.state = DeviceState.RECEIVING
        self.device_state_changed.emit(dev_id, DeviceState.RECEIVING.name)

        t_sym = float((event.data or {}).get(
            "duration_ms",
            (2 ** 12) / (125.0 * 1000.0) * 1000.0,
        ))
        self.schedule_event(SimulationEvent(
            time_ms=self.sim_time_ms + t_sym,
            event_type=EventType.RX2_WINDOW_CLOSE,
            device_id=dev_id,
            priority=3,
        ))

        tracker = self.energy_trackers.get(dev_id)
        if tracker:
            tracker.on_rx(t_sym, self.sim_time_ms)

    def _handle_rx2_close(self, event: SimulationEvent):
        """Close RX2. Go to sleep until next TX."""
        dev_id = event.device_id
        dev = self.devices.get(dev_id)
        if dev:
            dev.state = DeviceState.SLEEP
            self.device_state_changed.emit(dev_id, DeviceState.SLEEP.name)

    def _handle_state_change(self, event: SimulationEvent):
        """Change device state, track time in previous state."""
        dev_id = event.device_id
        dev = self.devices.get(dev_id)
        if not dev or not event.data:
            return

        new_state_name = event.data.get("new_state", "IDLE")
        try:
            new_state = DeviceState[new_state_name]
        except KeyError:
            return

        dev.state = new_state
        self.device_state_changed.emit(dev_id, new_state.name)

    def _handle_metric_collect(self, event: SimulationEvent):
        """
        Calculate all metrics and emit metrics_updated signal.
        Schedule next collection at now + 1000ms.
        """
        sent = self.metrics.total_packets_sent
        received = self.metrics.total_packets_received
        collided = self.metrics.total_packets_collided
        lost = self.metrics.total_packets_lost

        # PDR: destination delivery / originated packets.
        raw_pdr = (
            self.metrics.packets_delivered / self.metrics.packets_originated
            if self.metrics.packets_originated > 0 else 0.0
        )
        if raw_pdr > 1.0:
            self.log_message.emit(
                f"[WARN] PDR={raw_pdr:.3f} > 1.0 "
                f"(delivered={self.metrics.packets_delivered}, originated={self.metrics.packets_originated})"
            )
        self.metrics.packet_delivery_ratio = min(raw_pdr, 1.0)

        # Compatibility mirrors
        self.metrics.total_packets_sent = self.metrics.packets_originated
        self.metrics.total_packets_received = self.metrics.packets_delivered

        # Average delay
        self.metrics.average_delay_ms = (
            sum(self.delay_samples) / len(self.delay_samples)
            if self.delay_samples else 0.0
        )

        # Throughput (bits per second)
        elapsed_s = self.sim_time_ms / 1000.0
        if elapsed_s > 0:
            total_bits = sum(
                p.get("size_bytes", 0) * 8
                for p in self.packet_log if p.get("received", False)
            ) if self.packet_log else received * 50 * 8
            self.metrics.throughput_bps = total_bits / elapsed_s

        # Energy totals
        total_energy = 0.0
        per_node_energy = {}
        per_node_battery = {}
        for dev_id, tracker in self.energy_trackers.items():
            dev = self.devices.get(dev_id)
            if dev:
                per_node_energy[dev_id] = dev.total_energy_consumed_mj
                per_node_battery[dev_id] = dev.get_battery_percent()
                total_energy += dev.total_energy_consumed_mj

        self.metrics.total_energy_consumed_mj = total_energy
        self.metrics.per_node_energy = per_node_energy
        self.metrics.per_node_battery_percent = per_node_battery

        # Per-device breakdown for exports/UI.
        per_device: Dict[str, Dict[str, Any]] = {}
        for dev_id, dev in self.devices.items():
            originated = dev.packets_sent
            delivered = dev.packets_received
            relayed = 0
            mac = self.lorawan_macs.get(dev_id)
            if self.metrics.packets_relayed > 0 and len(self.devices) > 0:
                relayed = int(self.metrics.packets_relayed / len(self.devices))

            pdr_dev = (delivered / originated) if originated > 0 else 0.0
            per_device[dev_id] = {
                "name": dev.name,
                "type": dev.device_type.name,
                "technology": dev.technology.name,
                "packets_originated": originated,
                "packets_delivered": delivered,
                "packets_relayed": relayed,
                "packets_lost": dev.packets_lost,
                "pdr": min(pdr_dev, 1.0),
                "energy_consumed_mj": dev.total_energy_consumed_mj,
                "battery_remaining_percent": dev.get_battery_percent(),
                "total_airtime_ms": dev.total_tx_time_ms,
                "lorawan_data_rate": (mac.current_dr if mac else dev.initial_data_rate),
                "lorawan_sf": (LoRaPHY.DATA_RATES[mac.current_dr]["sf"] if mac else dev.spreading_factor),
                "lorawan_tx_power_index": (mac.current_tx_power_index if mac else dev.tx_power_index),
                "lorawan_frame_counter_up": (mac.frame_counter_up if mac else dev.frame_counter_up),
                "lorawan_frame_counter_down": (mac.frame_counter_down if mac else dev.frame_counter_down),
                "lorawan_adr_enabled": dev.adr_enabled,
            }
        self.metrics.per_device_metrics = per_device

        # Energy per packet
        self.metrics.average_energy_per_packet_mj = (
            total_energy / received if received > 0 else 0.0
        )

        # Collision rate
        self.metrics.collision_rate = collided / sent if sent > 0 else 0.0

        # Duty cycle usage (from regulatory tracker where available)
        duty_usage = {}
        all_usage = self.regulatory_engine.duty_tracker.get_all_usage(self.sim_time_ms)
        for dev_id, freq_usage in all_usage.items():
            duty_usage[dev_id] = sum(freq_usage.values())

        # Keep compatibility with legacy counters when no tracker entries exist yet.
        for dev_id, freq_counters in self.duty_cycle_counters.items():
            if dev_id not in duty_usage:
                total_airtime = sum(freq_counters.values())
                duty_usage[dev_id] = (total_airtime / self.duty_cycle_window_ms) * 100.0
        self.metrics.duty_cycle_usage = duty_usage

        # Network lifetime estimation
        battery_devices = [
            dev for dev in self.devices.values()
            if dev.battery_capacity_mah < 999000 and not dev.is_battery_dead()
        ]
        if battery_devices and elapsed_s > 0:
            drain_rates = []
            for dev in battery_devices:
                consumed = dev.battery_capacity_mah - dev.battery_remaining_mah
                if consumed > 0:
                    rate_per_hour = consumed / (elapsed_s / 3600.0)
                    remaining_hours = dev.battery_remaining_mah / rate_per_hour
                    drain_rates.append(remaining_hours)
            if drain_rates:
                self.metrics.network_lifetime_hours = min(drain_rates)

        self.metrics.timestamp_ms = self.sim_time_ms

        # Emit signal
        self.metrics_updated.emit(self.metrics.to_dict())

        # Schedule next metric collection
        if self.running:
            self.schedule_event(SimulationEvent(
                time_ms=self.sim_time_ms + 1000.0,
                event_type=EventType.METRIC_COLLECT,
                device_id="__system__",
                priority=10,
            ))

    def _handle_collision_check(self, event: SimulationEvent):
        """Check all active transmissions for pairwise collisions."""
        if not bool(self.environment_settings.get("collision_detection", True)):
            return

        for i in range(len(self.active_transmissions)):
            for j in range(i + 1, len(self.active_transmissions)):
                pkt_a = self.active_transmissions[i]["packet"]
                pkt_b = self.active_transmissions[j]["packet"]
                frame_a = OnAirFrame(
                    tx_id=pkt_a.source_id,
                    frame_id=pkt_a.id,
                    start_ms=float(pkt_a.timestamp_ms),
                    end_ms=float(pkt_a.timestamp_ms + pkt_a.airtime_ms),
                    freq_mhz=float(pkt_a.frequency_mhz),
                    sf=int(pkt_a.spreading_factor),
                    bw_khz=float(pkt_a.bandwidth_khz),
                    rssi_dbm=float(pkt_a.tx_power_dbm),
                )
                frame_b = OnAirFrame(
                    tx_id=pkt_b.source_id,
                    frame_id=pkt_b.id,
                    start_ms=float(pkt_b.timestamp_ms),
                    end_ms=float(pkt_b.timestamp_ms + pkt_b.airtime_ms),
                    freq_mhz=float(pkt_b.frequency_mhz),
                    sf=int(pkt_b.spreading_factor),
                    bw_khz=float(pkt_b.bandwidth_khz),
                    rssi_dbm=float(pkt_b.tx_power_dbm),
                )

                ab = self.collision_engine.check_pair(frame_a, frame_b)
                ba = self.collision_engine.check_pair(frame_b, frame_a)

                if ab.get("collided", False) and not ab.get("target_survives", True):
                    pkt_a.collided = True
                if ba.get("collided", False) and not ba.get("target_survives", True):
                    pkt_b.collided = True

    def _handle_duty_reset(self, event: SimulationEvent):
        """Reset hourly duty cycle counters."""
        self.duty_cycle_counters = {
            dev_id: {} for dev_id in self.devices
        }
        self.regulatory_engine.duty_tracker.reset()
        self.log_message.emit(
            f"[DUTY] Duty cycle counters reset at t={self.sim_time_ms:.0f}ms"
        )

        # Schedule next reset
        if self.running:
            self.schedule_event(SimulationEvent(
                time_ms=self.sim_time_ms + self.duty_cycle_window_ms,
                event_type=EventType.DUTY_CYCLE_RESET,
                device_id="__system__",
                priority=10,
            ))

    def _handle_node_death(self, event: SimulationEvent):
        """Mark device as OFF, emit device_died signal."""
        dev_id = event.device_id
        dev = self.devices.get(dev_id)
        if dev:
            dev.state = DeviceState.OFF
            dev.is_powered_on = False
            self.device_died.emit(dev_id)
            self.log_message.emit(
                f"[DEATH] {dev.name} battery depleted at "
                f"t={self.sim_time_ms/1000:.1f}s"
            )

    def _handle_sleep_wake(self, event: SimulationEvent):
        """Toggle device between SLEEP and IDLE."""
        dev_id = event.device_id
        dev = self.devices.get(dev_id)
        if not dev:
            return

        action = event.data.get("action", "sleep") if event.data else "sleep"

        if action == "sleep":
            dev.state = DeviceState.SLEEP
            self.device_state_changed.emit(dev_id, DeviceState.SLEEP.name)

            # Consume sleep energy until next TX
            tracker = self.energy_trackers.get(dev_id)
            if tracker:
                # Sleep until next TX event (approximate)
                sleep_duration = max(0, dev.packet_interval_sec * 1000.0 - 100.0)
                tracker.on_sleep(sleep_duration, self.sim_time_ms)
        else:
            dev.state = DeviceState.IDLE
            self.device_state_changed.emit(dev_id, DeviceState.IDLE.name)

    def _handle_mobility_update(self, event: SimulationEvent):
        """Update positions of nodes with mobility models and refresh link quality."""
        if not self.mobility_models:
            return

        for dev_id, model in self.mobility_models.items():
            dev = self.devices.get(dev_id)
            if not dev or not dev.is_powered_on:
                continue
            old_x, old_y = dev.x, dev.y
            new_x, new_y = model.update_position(100.0)
            if abs(new_x - old_x) > 1e-6 or abs(new_y - old_y) > 1e-6:
                # Reuse existing signal to trigger GUI refresh where connected.
                self.device_state_changed.emit(dev_id, dev.state.name)

        # Recompute connection viability under movement.
        for conn in self.connections.values():
            dev_a = self.devices.get(conn.device_a_id)
            dev_b = self.devices.get(conn.device_b_id)
            if not dev_a or not dev_b:
                continue
            link = RadioModel.assess_link_quality(dev_a, dev_b)
            conn.rssi_dbm = link["rssi_dbm"]
            conn.snr_db = link["snr_db"]
            conn.distance_m = link["distance_m"]
            conn.path_loss_db = link["path_loss_db"]
            conn.signal_quality_percent = link["signal_quality_percent"]
            conn.is_active = link["link_active"]

        if self.running:
            self.schedule_event(SimulationEvent(
                time_ms=self.sim_time_ms + 100.0,
                event_type=EventType.MOBILITY_UPDATE,
                device_id="__system__",
                priority=8,
            ))

    # ═══════════════════════════════════════════════════════════════════
    # HELPER METHODS
    # ═══════════════════════════════════════════════════════════════════

    def _check_duty_cycle(self, device_id: str, channel_mhz: float,
                          airtime_ms: float) -> Tuple[bool, float]:
        """
        Check if adding this airtime would exceed duty cycle limit.

        EU 868 MHz: 1% max → 36,000 ms per hour per channel.

        Returns:
            (allowed: bool, current_usage_percent: float)
        """
        dev = self.devices.get(device_id)
        if not dev:
            return False, 0.0

        validation = self.regulatory_engine.validate_transmission(
            device_id=device_id,
            freq_mhz=channel_mhz,
            tx_power_dbm=dev.tx_power_dbm,
            airtime_ms=airtime_ms,
            current_time_ms=self.sim_time_ms,
        )
        return validation["duty_cycle_ok"], validation["current_duty_percent"]

    def _find_receivers(self, sender: DeviceConfig,
                        packet: Packet) -> List[Tuple[str, Dict]]:
        """
        Find all devices that can receive this packet.

        For each connected device, calculate link quality and check range.

        Returns:
            List of (device_id, link_info_dict) for reachable devices.
        """
        receivers = []

        for conn_id, conn in self.connections.items():
            # Find the other device in this connection
            if conn.device_a_id == sender.id:
                rx_id = conn.device_b_id
            elif conn.device_b_id == sender.id:
                rx_id = conn.device_a_id
            else:
                continue

            if not conn.is_active:
                continue

            rx_dev = self.devices.get(rx_id)
            if not rx_dev:
                continue

            # Calculate link quality (environment-aware if configured).
            if self.channel_model is not None:
                link_info = self.channel_model.compute_link(sender, rx_dev)
            else:
                link_info = RadioModel.assess_link_quality(sender, rx_dev)

            if link_info["link_active"]:
                # Update connection stats
                conn.rssi_dbm = link_info["rssi_dbm"]
                conn.snr_db = link_info["snr_db"]
                conn.distance_m = link_info["distance_m"]
                conn.path_loss_db = link_info["path_loss_db"]
                conn.signal_quality_percent = link_info["signal_quality_percent"]

                receivers.append((rx_id, link_info))

        return receivers

    def _check_collisions_for_packet(self, new_packet: Packet):
        """Check new packet against all active transmissions."""
        if not bool(self.environment_settings.get("collision_detection", True)):
            return

        target = OnAirFrame(
            tx_id=new_packet.source_id,
            frame_id=new_packet.id,
            start_ms=float(new_packet.timestamp_ms),
            end_ms=float(new_packet.timestamp_ms + new_packet.airtime_ms),
            freq_mhz=float(new_packet.frequency_mhz),
            sf=int(new_packet.spreading_factor),
            bw_khz=float(new_packet.bandwidth_khz),
            # TX packet RSSI is unknown at this stage; tx power is a stable proxy.
            rssi_dbm=float(new_packet.tx_power_dbm),
        )

        for tx in self.active_transmissions:
            existing_pkt = tx["packet"]
            if existing_pkt.id == new_packet.id:
                continue

            interferer = OnAirFrame(
                tx_id=existing_pkt.source_id,
                frame_id=existing_pkt.id,
                start_ms=float(existing_pkt.timestamp_ms),
                end_ms=float(existing_pkt.timestamp_ms + existing_pkt.airtime_ms),
                freq_mhz=float(existing_pkt.frequency_mhz),
                sf=int(existing_pkt.spreading_factor),
                bw_khz=float(existing_pkt.bandwidth_khz),
                rssi_dbm=float(existing_pkt.tx_power_dbm),
            )

            target_eval = self.collision_engine.check_pair(target, interferer)
            interferer_eval = self.collision_engine.check_pair(interferer, target)

            if target_eval.get("collided", False) and not target_eval.get("target_survives", True):
                new_packet.collided = True
            if interferer_eval.get("collided", False) and not interferer_eval.get("target_survives", True):
                existing_pkt.collided = True

            if target_eval.get("overlap", False):
                self.log_message.emit(
                    f"[COLLISION] {new_packet.source_id} ↔ {existing_pkt.source_id}: "
                    f"{target_eval.get('type', 'unknown')}"
                )

    def _schedule_node_death(self, device_id: str):
        """Schedule a node death event."""
        self.schedule_event(SimulationEvent(
            time_ms=self.sim_time_ms,
            event_type=EventType.NODE_DEATH,
            device_id=device_id,
            priority=1,
        ))

    def _update_connection_stats(self, source_id: str, dest_id: str,
                                  success: bool):
        """Update packet transfer stats on the connection."""
        for conn in self.connections.values():
            if ((conn.device_a_id == source_id and conn.device_b_id == dest_id) or
                (conn.device_b_id == source_id and conn.device_a_id == dest_id)):
                if success:
                    conn.packets_transferred += 1
                else:
                    conn.packets_failed += 1
                break

    def _emit_final_results(self):
        """Compile and emit final simulation summary."""
        elapsed_real = time.time() - self.real_start_time if self.real_start_time else 0

        summary = {
            "simulation_time_ms": self.sim_time_ms,
            "real_time_seconds": elapsed_real,
            "events_processed": self.events_processed,
            "metrics": self.metrics.to_dict(),
            "per_device_summary": {},
            "environment_settings": dict(self.environment_settings),
        }

        for dev_id, tracker in self.energy_trackers.items():
            summary["per_device_summary"][dev_id] = tracker.get_summary()

        self.simulation_finished.emit(summary)

    def get_current_state(self) -> Dict[str, Any]:
        """
        Thread-safe snapshot of current simulation state.

        Returns:
            Dictionary with device states, battery levels, and metrics.
        """
        state = {
            "sim_time_ms": self.sim_time_ms,
            "running": self.running,
            "paused": self.paused,
            "events_processed": self.events_processed,
            "events_queued": len(self.event_queue),
            "metrics": self.metrics.to_dict(),
            "devices": {},
        }
        for dev_id, dev in self.devices.items():
            state["devices"][dev_id] = {
                "name": dev.name,
                "state": dev.state.name,
                "battery_percent": dev.get_battery_percent(),
                "packets_sent": dev.packets_sent,
                "packets_received": dev.packets_received,
                "is_powered_on": dev.is_powered_on,
            }
        return state


class SimulationThread(QThread):
    """
    Wrapper to run SimulationEngine in a background thread.
    Keeps GUI responsive during long simulations.
    """

    def __init__(self, engine: SimulationEngine):
        super().__init__()
        self.engine = engine

    def run(self):
        """Start the engine's main loop in this thread."""
        self.engine.start()


# ═══════════════════════════════════════════════════════════════════════
# VALIDATION TESTS
# ═══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    # Minimal QApplication required for signals
    app = QCoreApplication(sys.argv)

    print("=" * 60)
    print("LPSim DES Engine — Validation Tests")
    print("=" * 60)

    # ── Test 1: Two-node test (1 sensor → 1 gateway) ──
    print("\n[TEST 1] Two-node test: 1 sensor → 1 gateway, 400m apart")

    sensor = DeviceConfig(
        id="sensor01",
        name="LoRa Sensor",
        device_type=DeviceType.SENSOR,
        x=0, y=0,
    )
    sensor.apply_profile("SX1276 (LoRa)")
    sensor.packet_size_bytes = 50
    sensor.packet_interval_sec = 60.0
    sensor.propagation_model = PropagationModel.FREE_SPACE

    gateway = DeviceConfig(
        id="gateway1",
        name="LoRa Gateway",
        device_type=DeviceType.GATEWAY,
        x=400, y=0,
    )
    gateway.apply_profile("SX1301 (LoRa Gateway)")
    gateway.propagation_model = PropagationModel.FREE_SPACE

    conn = Connection(
        id="conn01",
        device_a_id="sensor01",
        device_b_id="gateway1",
    )

    devices = {"sensor01": sensor, "gateway1": gateway}
    connections = {"conn01": conn}

    engine = SimulationEngine()

    # Capture results
    results = {"finished": False, "summary": None}
    packets_rx = []
    log_msgs = []

    def on_finished(summary):
        results["finished"] = True
        results["summary"] = summary

    def on_pkt_rx(pkt_dict):
        packets_rx.append(pkt_dict)

    def on_log(msg):
        log_msgs.append(msg)

    engine.simulation_finished.connect(on_finished)
    engine.packet_received.connect(on_pkt_rx)
    engine.log_message.connect(on_log)

    # Initialize and run for 120 seconds (2 TX events expected from 1 sensor)
    engine.initialize(
        devices, connections,
        duration_ms=120_000,
        energy_tier="linear",
    )
    engine.start()

    # Print results
    print(f"  Simulation time: {engine.sim_time_ms/1000:.1f}s")
    print(f"  Events processed: {engine.events_processed}")
    print(f"  Packets sent: {engine.metrics.total_packets_sent}")
    print(f"  Packets received: {engine.metrics.total_packets_received}")
    print(f"  Packets collided: {engine.metrics.total_packets_collided}")
    print(f"  PDR: {engine.metrics.packet_delivery_ratio*100:.1f}%")

    assert engine.metrics.total_packets_sent >= 1, "Should have sent at least 1 packet"
    assert engine.metrics.total_packets_received >= 1, "Should have received at least 1 packet"
    assert engine.metrics.total_packets_collided == 0, "No collisions expected with 1 node"
    print("  ✓ PASS")

    # ── Test 2: Ten-node test ──
    print("\n[TEST 2] Ten-node test: 10 sensors → 1 gateway")

    devices_10 = {}
    connections_10 = {}

    gw = DeviceConfig(
        id="gw", name="Gateway", device_type=DeviceType.GATEWAY,
        x=500, y=500,
    )
    gw.apply_profile("SX1301 (LoRa Gateway)")
    gw.propagation_model = PropagationModel.FREE_SPACE
    devices_10["gw"] = gw

    for i in range(10):
        s = DeviceConfig(
            id=f"s{i:02d}",
            name=f"Sensor {i}",
            device_type=DeviceType.SENSOR,
            x=random.uniform(100, 900),
            y=random.uniform(100, 900),
        )
        s.apply_profile("SX1276 (LoRa)")
        s.packet_size_bytes = 50
        s.packet_interval_sec = 60.0
        s.propagation_model = PropagationModel.FREE_SPACE
        devices_10[s.id] = s

        c = Connection(
            id=f"c{i:02d}",
            device_a_id=s.id,
            device_b_id="gw",
        )
        connections_10[c.id] = c

    engine2 = SimulationEngine()
    engine2.initialize(devices_10, connections_10, duration_ms=60_000, energy_tier="linear")
    engine2.start()

    print(f"  Packets sent: {engine2.metrics.total_packets_sent}")
    print(f"  Packets received: {engine2.metrics.total_packets_received}")
    print(f"  Packets collided: {engine2.metrics.total_packets_collided}")
    print(f"  Collision rate: {engine2.metrics.collision_rate*100:.2f}%")

    assert engine2.metrics.total_packets_sent >= 5, "Should have sent packets"
    print("  ✓ PASS")

    # ── Test 3: Event ordering ──
    print("\n[TEST 3] Event ordering verification")
    engine3 = SimulationEngine()

    events = [
        SimulationEvent(time_ms=500, event_type=EventType.TX_START, device_id="a", priority=5),
        SimulationEvent(time_ms=100, event_type=EventType.TX_START, device_id="b", priority=5),
        SimulationEvent(time_ms=100, event_type=EventType.COLLISION_CHECK, device_id="c", priority=1),
        SimulationEvent(time_ms=300, event_type=EventType.RX_END, device_id="d", priority=3),
    ]

    for e in events:
        engine3.schedule_event(e)

    order = []
    while engine3.event_queue:
        evt = heapq.heappop(engine3.event_queue)
        order.append((evt.time_ms, evt.priority, evt.device_id))

    assert order[0] == (100, 1, "c"), f"First should be t=100,p=1, got {order[0]}"
    assert order[1] == (100, 5, "b"), f"Second should be t=100,p=5, got {order[1]}"
    assert order[2] == (300, 3, "d"), f"Third should be t=300, got {order[2]}"
    assert order[3] == (500, 5, "a"), f"Fourth should be t=500, got {order[3]}"
    print(f"  Event order: {order}")
    print("  ✓ PASS — events in correct chronological+priority order")

    print("\n" + "=" * 60)
    print("ALL DES ENGINE TESTS PASSED ✓")
    print("=" * 60)
