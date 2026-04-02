"""
LPSim Collision Detection & MAC Protocol Engine
=================================================

Implements:
  - CollisionEngine:  Real-time collision detection for active transmissions
  - ALOHAProtocol:    Pure ALOHA (used by LoRaWAN Class A)
  - SlottedALOHAProtocol:  Time-slotted ALOHA
  - CSMACAProtocol:   CSMA/CA with CCA (used by IEEE 802.15.4 / Zigbee)
  - TDMAProtocol:     Time Division Multiple Access

LoRa collision model accounts for:
  - Frequency overlap
  - Time overlap
  - SF orthogonality
  - Capture effect (co-channel discrimination)

Sources:
  - Georgiou & Raza, "Low Power Wide Area Network Analysis:
    Can LoRa Scale?", IEEE WCL, 2017
  - IEEE 802.15.4-2020 (CSMA/CA algorithm)
  - Roberts, "ALOHA packet system with and without slots",
    AFIPS, 1975

Author: LPSim Team
Version: 1.0.0
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Tuple, Optional, Any

from core.models import (
    DeviceConfig,
    Packet,
    MACProtocol,
    WirelessTechnology,
)
from core.radio import RadioModel


# ═══════════════════════════════════════════════════════════════════════
# COLLISION ENGINE
# ═══════════════════════════════════════════════════════════════════════


class CollisionEngine:
    """
    Manages all active transmissions and detects collisions in real-time.

    Collision model for LoRa (ALOHA-based):
      Two packets collide if ALL of the following are true:
        1. Same frequency (channels overlap within bandwidth/2)
        2. Time overlap (any portion of airtime overlaps)
        3. Same spreading factor (different SFs are quasi-orthogonal)
        4. RSSI difference < capture threshold (~6 dB)

    For Zigbee (CSMA/CA):
      CSMA with CCA prevents most collisions, but hidden terminal
      problem can still cause them.

    For BLE:
      Frequency hopping across 40 channels reduces collision probability.
      Advertising on 3 channels can still collide.
    """

    def __init__(self, capture_threshold_db: float = 6.0):
        """
        Initialize collision engine.

        Args:
            capture_threshold_db: Minimum RSSI difference for capture
                effect (stronger packet survives). Default 6 dB.
        """
        self.active_transmissions: List[Dict[str, Any]] = []
        # Each entry: {"packet": Packet, "start_ms": float, "end_ms": float}
        self.capture_threshold = capture_threshold_db
        self.collision_log: List[Dict[str, Any]] = []
        self.total_captures = 0
        self.total_collisions = 0

    def add_transmission(self, packet: Packet,
                         start_time_ms: float) -> List[Dict[str, Any]]:
        """
        Add a new transmission and check for collisions with all
        currently active transmissions.

        Args:
            packet: The packet being transmitted.
            start_time_ms: Simulation time when TX starts.

        Returns:
            List of collision events:
            [{packet_a_id, packet_b_id, type, survivor, details}]
        """
        end_time_ms = start_time_ms + packet.airtime_ms

        new_tx = {
            "packet": packet,
            "start_ms": start_time_ms,
            "end_ms": end_time_ms,
        }

        collision_events = []

        # Check against all active transmissions
        for existing_tx in self.active_transmissions:
            result = self.check_pair_collision(
                packet, existing_tx["packet"]
            )
            if result["collided"]:
                collision_events.append(result)
                self.collision_log.append({
                    "time_ms": start_time_ms,
                    **result,
                })

                if result.get("survivor") is None:
                    self.total_collisions += 1
                else:
                    self.total_captures += 1

        self.active_transmissions.append(new_tx)
        return collision_events

    def remove_transmission(self, packet_id: str):
        """
        Remove a completed transmission from the active list.

        Args:
            packet_id: ID of the packet to remove.
        """
        self.active_transmissions = [
            tx for tx in self.active_transmissions
            if tx["packet"].id != packet_id
        ]

    def cleanup_expired(self, current_time_ms: float):
        """Remove transmissions that have finished (end_ms <= current_time)."""
        self.active_transmissions = [
            tx for tx in self.active_transmissions
            if tx["end_ms"] > current_time_ms
        ]

    def check_pair_collision(self, pkt_a: Packet,
                              pkt_b: Packet) -> Dict[str, Any]:
        """
        Detailed collision check between two packets.

        Check order:
          1. Frequency overlap?
          2. Time overlap?
          3. SF orthogonality? (LoRa only)
          4. Capture effect?
          5. If all checks pass → full collision

        Args:
            pkt_a: First packet.
            pkt_b: Second packet.

        Returns:
            Dictionary with collision result:
            {collided, reason, survivor, details}
        """
        # 1. Frequency overlap
        bw_a_mhz = pkt_a.bandwidth_khz / 2000.0  # Half BW in MHz
        bw_b_mhz = pkt_b.bandwidth_khz / 2000.0
        freq_diff = abs(pkt_a.frequency_mhz - pkt_b.frequency_mhz)

        if freq_diff > (bw_a_mhz + bw_b_mhz):
            return {
                "collided": False,
                "reason": "frequency_mismatch",
                "survivor": None,
                "details": f"Freq diff {freq_diff:.3f} MHz > channel separation",
                "packet_a_id": pkt_a.id,
                "packet_b_id": pkt_b.id,
            }

        # 2. Time overlap
        a_start = pkt_a.timestamp_ms
        a_end = a_start + pkt_a.airtime_ms
        b_start = pkt_b.timestamp_ms
        b_end = b_start + pkt_b.airtime_ms

        if a_end <= b_start or b_end <= a_start:
            return {
                "collided": False,
                "reason": "no_time_overlap",
                "survivor": None,
                "details": f"No temporal overlap",
                "packet_a_id": pkt_a.id,
                "packet_b_id": pkt_b.id,
            }

        # Calculate overlap duration
        overlap_start = max(a_start, b_start)
        overlap_end = min(a_end, b_end)
        overlap_ms = overlap_end - overlap_start

        # 3. SF orthogonality (LoRa-specific)
        if pkt_a.spreading_factor != pkt_b.spreading_factor:
            return {
                "collided": False,
                "reason": "sf_orthogonal",
                "survivor": None,
                "details": (f"SF{pkt_a.spreading_factor} vs "
                           f"SF{pkt_b.spreading_factor} — quasi-orthogonal"),
                "packet_a_id": pkt_a.id,
                "packet_b_id": pkt_b.id,
            }

        # 4. Capture effect
        rssi_diff = pkt_a.rssi_dbm - pkt_b.rssi_dbm

        if abs(rssi_diff) >= self.capture_threshold:
            # Stronger packet survives
            if rssi_diff > 0:
                survivor = pkt_a.id
                destroyed = pkt_b.id
                pkt_b.collided = True
            else:
                survivor = pkt_b.id
                destroyed = pkt_a.id
                pkt_a.collided = True

            return {
                "collided": True,
                "reason": "capture_effect",
                "survivor": survivor,
                "details": (f"Capture: {abs(rssi_diff):.1f} dB difference, "
                           f"packet {destroyed} destroyed, {survivor} survives"),
                "packet_a_id": pkt_a.id,
                "packet_b_id": pkt_b.id,
            }

        # 5. Full collision — both destroyed
        pkt_a.collided = True
        pkt_b.collided = True

        return {
            "collided": True,
            "reason": "collision_both_destroyed",
            "survivor": None,
            "details": (f"Full collision: overlap={overlap_ms:.1f}ms, "
                       f"RSSI diff={abs(rssi_diff):.1f}dB < "
                       f"{self.capture_threshold}dB threshold"),
            "packet_a_id": pkt_a.id,
            "packet_b_id": pkt_b.id,
        }

    def get_collision_statistics(self) -> Dict[str, Any]:
        """
        Return aggregate collision statistics.

        Returns:
            Dictionary with collision counts, rates, and breakdown.
        """
        total = self.total_collisions + self.total_captures
        return {
            "total_collision_events": total,
            "full_collisions": self.total_collisions,
            "capture_events": self.total_captures,
            "capture_rate": (self.total_captures / total * 100.0
                           if total > 0 else 0.0),
            "collision_log_size": len(self.collision_log),
        }

    def reset(self):
        """Reset all state."""
        self.active_transmissions.clear()
        self.collision_log.clear()
        self.total_collisions = 0
        self.total_captures = 0


# ═══════════════════════════════════════════════════════════════════════
# PURE ALOHA PROTOCOL
# ═══════════════════════════════════════════════════════════════════════


class ALOHAProtocol:
    """
    Pure ALOHA MAC protocol.

    Used by LoRaWAN Class A end devices. Devices transmit whenever
    they have data ready — no carrier sensing or slot synchronization.

    Theoretical performance:
      - Maximum throughput S_max = 1/(2e) ≈ 18.4% at G = 0.5
      - Where G = total offered load (packet-seconds per second)
      - S = G × e^(-2G) (throughput)
      - For LoRa with very short duty cycles, G is typically very low
        (< 0.01), so collision probability is very small.

    After a collision, the device performs random exponential backoff
    before retrying.
    """

    def __init__(self, device_config: DeviceConfig):
        """
        Initialize pure ALOHA for a device.

        Args:
            device_config: Device configuration.
        """
        self.config = device_config
        self.retry_count = 0
        self.max_retries = 8
        self.base_backoff_ms = 1000.0  # 1 second base backoff
        self.total_collisions = 0
        self.total_transmissions = 0

    def should_transmit(self, current_time_ms: float) -> bool:
        """
        Check if device should transmit now.

        In pure ALOHA, the answer is always True — transmit whenever ready.

        Args:
            current_time_ms: Current simulation time.

        Returns:
            Always True for pure ALOHA.
        """
        self.total_transmissions += 1
        return True

    def on_collision(self, packet: Packet) -> float:
        """
        Handle a collision event. Calculate backoff time.

        Exponential backoff: uniform random in [1, 2^retry × base_backoff]
        Capped at max_retries.

        Args:
            packet: The collided packet.

        Returns:
            Backoff time in milliseconds before retry.
        """
        self.retry_count += 1
        self.total_collisions += 1

        if self.retry_count > self.max_retries:
            self.retry_count = 0
            return -1.0  # Give up

        # Exponential backoff
        max_backoff = (2 ** min(self.retry_count, 7)) * self.base_backoff_ms
        backoff = random.uniform(self.base_backoff_ms, max_backoff)
        return backoff

    def on_success(self):
        """Reset retry counter on successful transmission."""
        self.retry_count = 0

    @staticmethod
    def get_theoretical_throughput(G: float) -> float:
        """
        Calculate theoretical ALOHA throughput.

        Formula: S = G × e^(-2G)

        Args:
            G: Offered load (total packet-seconds per second).

        Returns:
            Throughput S (0 to ~0.184).
        """
        if G <= 0:
            return 0.0
        return G * math.exp(-2.0 * G)

    @staticmethod
    def get_collision_probability(G: float) -> float:
        """
        Probability that a given packet experiences a collision.

        P_collision = 1 - e^(-2G)

        Args:
            G: Offered load.

        Returns:
            Collision probability (0 to 1).
        """
        if G <= 0:
            return 0.0
        return 1.0 - math.exp(-2.0 * G)


# ═══════════════════════════════════════════════════════════════════════
# SLOTTED ALOHA PROTOCOL
# ═══════════════════════════════════════════════════════════════════════


class SlottedALOHAProtocol:
    """
    Slotted ALOHA MAC protocol.

    Transmissions are aligned to discrete time slots, which reduces
    the vulnerability period by half compared to pure ALOHA.

    Theoretical performance:
      - Maximum throughput S_max = 1/e ≈ 36.8% at G = 1.0
      - S = G × e^(-G)
      - Double the efficiency of pure ALOHA

    Used by LoRaWAN Class B (beacon-synchronized slots).
    """

    def __init__(self, device_config: DeviceConfig,
                 slot_duration_ms: float = 100.0):
        """
        Initialize slotted ALOHA.

        Args:
            device_config: Device configuration.
            slot_duration_ms: Duration of one time slot in ms.
        """
        self.config = device_config
        self.slot_duration = slot_duration_ms
        self.retry_count = 0
        self.max_retries = 8
        self.base_backoff_slots = 1

    def get_next_slot(self, current_time_ms: float) -> float:
        """
        Calculate the start time of the next available slot.

        Args:
            current_time_ms: Current simulation time.

        Returns:
            Start time of next slot in ms.
        """
        slot_index = math.ceil(current_time_ms / self.slot_duration)
        return slot_index * self.slot_duration

    def should_transmit(self, current_time_ms: float) -> bool:
        """
        Check if current time is at a slot boundary.

        Args:
            current_time_ms: Current simulation time.

        Returns:
            True if at (or very near) a slot boundary.
        """
        remainder = current_time_ms % self.slot_duration
        return remainder < 1.0  # Within 1ms of slot boundary

    def on_collision(self, packet: Packet) -> float:
        """
        Random backoff in integer number of slots.

        Args:
            packet: The collided packet.

        Returns:
            Backoff time in ms (aligned to slot boundaries).
        """
        self.retry_count += 1
        if self.retry_count > self.max_retries:
            self.retry_count = 0
            return -1.0

        max_slots = 2 ** min(self.retry_count, 7)
        backoff_slots = random.randint(self.base_backoff_slots, max_slots)
        return backoff_slots * self.slot_duration

    def on_success(self):
        """Reset retry counter."""
        self.retry_count = 0

    @staticmethod
    def get_theoretical_throughput(G: float) -> float:
        """
        Slotted ALOHA throughput: S = G × e^(-G)

        Args:
            G: Offered load.

        Returns:
            Throughput S (0 to ~0.368).
        """
        if G <= 0:
            return 0.0
        return G * math.exp(-G)


# ═══════════════════════════════════════════════════════════════════════
# CSMA/CA PROTOCOL (IEEE 802.15.4 / Zigbee)
# ═══════════════════════════════════════════════════════════════════════


class CSMACAProtocol:
    """
    CSMA/CA with Clear Channel Assessment (CCA).

    Used by IEEE 802.15.4 (Zigbee/Thread) networks.

    Algorithm (unslotted mode):
      1. Initialize: NB=0, BE=macMinBE
      2. Wait random(0, 2^BE - 1) backoff periods
      3. Perform CCA (listen for energy on channel)
      4. If channel IDLE → transmit immediately
      5. If channel BUSY →
         NB++
         BE = min(BE+1, macMaxBE)
         If NB > macMaxCSMABackoffs → FAILURE
         Else → go to step 2

    IEEE 802.15.4 default parameters:
      macMinBE = 3
      macMaxBE = 5
      macMaxCSMABackoffs = 4
      backoff period = 20 symbols = 0.32 ms (at 62.5 ksymbols/s)

    CCA modes:
      Mode 1: Energy above threshold → busy
      Mode 2: Carrier sense (detect modulated signal)
      Mode 3: Energy + carrier sense
    """

    def __init__(self, device_config: DeviceConfig,
                 min_be: int = 3,
                 max_be: int = 5,
                 max_backoffs: int = 4,
                 backoff_period_ms: float = 0.32):
        """
        Initialize CSMA/CA protocol.

        Args:
            device_config: Device configuration.
            min_be: Minimum backoff exponent (macMinBE).
            max_be: Maximum backoff exponent (macMaxBE).
            max_backoffs: Maximum number of backoff attempts.
            backoff_period_ms: Duration of one backoff period in ms.
        """
        self.config = device_config
        self.min_be = min_be
        self.max_be = max_be
        self.max_backoffs = max_backoffs
        self.backoff_period = backoff_period_ms

        # Per-attempt state
        self.nb = 0   # Number of backoffs performed
        self.be = min_be  # Current backoff exponent

        # Statistics
        self.total_attempts = 0
        self.total_successes = 0
        self.total_failures = 0
        self.total_backoffs = 0

    def attempt_access(self, channel_busy: bool) -> Dict[str, Any]:
        """
        Perform one step of the CSMA/CA algorithm.

        Args:
            channel_busy: Result of CCA (True if channel is busy).

        Returns:
            Dictionary with result:
            {action: "transmit"|"backoff"|"failure",
             backoff_ms: float (if action=="backoff"),
             nb: int, be: int}
        """
        self.total_attempts += 1

        if not channel_busy:
            # Channel idle → transmit
            self.total_successes += 1
            result = {
                "action": "transmit",
                "backoff_ms": 0.0,
                "nb": self.nb,
                "be": self.be,
            }
            self.reset_attempt()
            return result

        # Channel busy → backoff
        self.nb += 1
        self.be = min(self.be + 1, self.max_be)
        self.total_backoffs += 1

        if self.nb > self.max_backoffs:
            # Too many attempts → failure
            self.total_failures += 1
            result = {
                "action": "failure",
                "backoff_ms": 0.0,
                "nb": self.nb,
                "be": self.be,
            }
            self.reset_attempt()
            return result

        # Calculate random backoff
        max_backoff_periods = (2 ** self.be) - 1
        random_periods = random.randint(0, max_backoff_periods)
        backoff_ms = random_periods * self.backoff_period

        return {
            "action": "backoff",
            "backoff_ms": backoff_ms,
            "nb": self.nb,
            "be": self.be,
        }

    def reset_attempt(self):
        """Reset per-attempt state for next frame."""
        self.nb = 0
        self.be = self.min_be

    def get_statistics(self) -> Dict[str, Any]:
        """Return CSMA/CA performance statistics."""
        return {
            "total_attempts": self.total_attempts,
            "total_successes": self.total_successes,
            "total_failures": self.total_failures,
            "total_backoffs": self.total_backoffs,
            "success_rate": (self.total_successes / self.total_attempts * 100.0
                           if self.total_attempts > 0 else 0.0),
            "avg_backoffs_per_success": (self.total_backoffs / self.total_successes
                                        if self.total_successes > 0 else 0.0),
        }


# ═══════════════════════════════════════════════════════════════════════
# TDMA PROTOCOL
# ═══════════════════════════════════════════════════════════════════════


class TDMAProtocol:
    """
    Time Division Multiple Access (TDMA) protocol.

    Each device is assigned a dedicated time slot within a repeating
    frame. Collision-free by design (deterministic access).

    Frame structure:
      [slot 0][slot 1][slot 2]...[slot N-1][guard][slot 0]...

    Used in industrial IoT (WirelessHART, ISA100.11a).
    """

    def __init__(self, device_config: DeviceConfig,
                 slot_duration_ms: float = 10.0,
                 frame_slots: int = 16,
                 assigned_slot: int = 0,
                 guard_time_ms: float = 1.0):
        """
        Initialize TDMA.

        Args:
            device_config: Device configuration.
            slot_duration_ms: Duration of each slot in ms.
            frame_slots: Total number of slots per frame.
            assigned_slot: This device's assigned slot index.
            guard_time_ms: Guard time between slots.
        """
        self.config = device_config
        self.slot_duration = slot_duration_ms
        self.frame_slots = frame_slots
        self.assigned_slot = assigned_slot
        self.guard_time = guard_time_ms
        self.frame_duration = frame_slots * (slot_duration_ms + guard_time_ms)

    def get_next_tx_time(self, current_time_ms: float) -> float:
        """
        Calculate when this device's next slot occurs.

        Args:
            current_time_ms: Current simulation time.

        Returns:
            Start time of next assigned slot in ms.
        """
        # Current position in frame
        frame_position = current_time_ms % self.frame_duration
        slot_start = self.assigned_slot * (self.slot_duration + self.guard_time)

        if frame_position <= slot_start:
            return current_time_ms + (slot_start - frame_position)
        else:
            # Next frame
            remaining = self.frame_duration - frame_position + slot_start
            return current_time_ms + remaining

    def is_my_slot(self, current_time_ms: float) -> bool:
        """
        Check if current time is within this device's assigned slot.

        Args:
            current_time_ms: Current simulation time.

        Returns:
            True if within assigned slot.
        """
        frame_position = current_time_ms % self.frame_duration
        slot_start = self.assigned_slot * (self.slot_duration + self.guard_time)
        slot_end = slot_start + self.slot_duration
        return slot_start <= frame_position < slot_end

    def get_slot_utilization(self) -> float:
        """Return the fraction of frame time used for data (0-1)."""
        data_time = self.slot_duration * self.frame_slots
        total_time = self.frame_duration
        return data_time / total_time if total_time > 0 else 0.0


# ═══════════════════════════════════════════════════════════════════════
# MAC PROTOCOL FACTORY
# ═══════════════════════════════════════════════════════════════════════


def create_mac_protocol(protocol: MACProtocol,
                        device_config: DeviceConfig,
                        **kwargs) -> Any:
    """
    Factory function to create the appropriate MAC protocol instance.

    Args:
        protocol: MAC protocol enum value.
        device_config: Device to attach protocol to.
        **kwargs: Extra parameters for specific protocols.

    Returns:
        MAC protocol instance.
    """
    if protocol == MACProtocol.ALOHA:
        return ALOHAProtocol(device_config)
    elif protocol == MACProtocol.SLOTTED_ALOHA:
        return SlottedALOHAProtocol(
            device_config,
            slot_duration_ms=kwargs.get("slot_duration_ms", 100.0),
        )
    elif protocol == MACProtocol.CSMA_CA:
        return CSMACAProtocol(device_config)
    elif protocol == MACProtocol.TDMA:
        return TDMAProtocol(
            device_config,
            assigned_slot=kwargs.get("assigned_slot", 0),
            frame_slots=kwargs.get("frame_slots", 16),
        )
    else:
        return ALOHAProtocol(device_config)  # Default


# ═══════════════════════════════════════════════════════════════════════
# VALIDATION TESTS
# ═══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("LPSim MAC & Collision Engine — Validation Tests")
    print("=" * 60)

    # ── Test 1: Collision detection — same freq, same SF ──
    print("\n[TEST 1] Full collision: same freq, same SF, similar power")
    ce = CollisionEngine(capture_threshold_db=6.0)

    pkt1 = Packet(
        id="p1", source_id="dev1",
        frequency_mhz=868.1, spreading_factor=7,
        bandwidth_khz=125.0, timestamp_ms=0.0,
        airtime_ms=100.0, rssi_dbm=-90.0,
    )
    pkt2 = Packet(
        id="p2", source_id="dev2",
        frequency_mhz=868.1, spreading_factor=7,
        bandwidth_khz=125.0, timestamp_ms=50.0,
        airtime_ms=100.0, rssi_dbm=-91.0,
    )

    events1 = ce.add_transmission(pkt1, 0.0)
    events2 = ce.add_transmission(pkt2, 50.0)

    assert len(events2) == 1, f"Should have 1 collision event, got {len(events2)}"
    assert events2[0]["reason"] == "collision_both_destroyed"
    print(f"  ✓ Collision detected: {events2[0]['reason']}")
    print(f"    Details: {events2[0]['details']}")

    # ── Test 2: No collision — different SF ──
    print("\n[TEST 2] No collision: different SFs (orthogonal)")
    ce2 = CollisionEngine()

    pkt3 = Packet(
        id="p3", frequency_mhz=868.1, spreading_factor=7,
        bandwidth_khz=125.0, timestamp_ms=0.0,
        airtime_ms=100.0, rssi_dbm=-90.0,
    )
    pkt4 = Packet(
        id="p4", frequency_mhz=868.1, spreading_factor=12,
        bandwidth_khz=125.0, timestamp_ms=50.0,
        airtime_ms=1500.0, rssi_dbm=-90.0,
    )

    ce2.add_transmission(pkt3, 0.0)
    events3 = ce2.add_transmission(pkt4, 50.0)

    assert len(events3) == 0, f"Should have 0 collisions (SF orthogonal), got {len(events3)}"
    print("  ✓ No collision — SFs are orthogonal")

    # ── Test 3: Capture effect ──
    print("\n[TEST 3] Capture effect: strong signal survives")
    ce3 = CollisionEngine(capture_threshold_db=6.0)

    pkt_strong = Packet(
        id="strong", frequency_mhz=868.1, spreading_factor=7,
        bandwidth_khz=125.0, timestamp_ms=0.0,
        airtime_ms=100.0, rssi_dbm=-80.0,
    )
    pkt_weak = Packet(
        id="weak", frequency_mhz=868.1, spreading_factor=7,
        bandwidth_khz=125.0, timestamp_ms=30.0,
        airtime_ms=100.0, rssi_dbm=-90.0,
    )

    ce3.add_transmission(pkt_strong, 0.0)
    events4 = ce3.add_transmission(pkt_weak, 30.0)

    assert len(events4) == 1
    assert events4[0]["reason"] == "capture_effect"
    assert events4[0]["survivor"] == "strong"
    print(f"  ✓ Capture: survivor={events4[0]['survivor']}")
    print(f"    Details: {events4[0]['details']}")

    # ── Test 4: ALOHA throughput ──
    print("\n[TEST 4] ALOHA theoretical throughput")
    S_max = ALOHAProtocol.get_theoretical_throughput(0.5)
    print(f"  Pure ALOHA S_max at G=0.5: {S_max*100:.1f}% (expected ~18.4%)")
    assert abs(S_max - 1.0 / (2 * math.e)) < 0.001

    S_slotted_max = SlottedALOHAProtocol.get_theoretical_throughput(1.0)
    print(f"  Slotted ALOHA S_max at G=1.0: {S_slotted_max*100:.1f}% (expected ~36.8%)")
    assert abs(S_slotted_max - 1.0 / math.e) < 0.001
    print("  ✓ PASS")

    # ── Test 5: ALOHA collision probability for LoRa scenario ──
    print("\n[TEST 5] ALOHA collision probability for 10-node LoRa")
    # 10 nodes, SF7/BW125/50 bytes ≈ 97ms airtime, every 60s
    # G = 10 × 0.097 / 60 ≈ 0.016
    G = 10 * 0.097 / 60.0
    P_coll = ALOHAProtocol.get_collision_probability(G)
    S = ALOHAProtocol.get_theoretical_throughput(G)
    print(f"  G = {G:.4f}")
    print(f"  Collision probability: {P_coll*100:.2f}%")
    print(f"  Throughput: {S*100:.3f}%")
    assert P_coll < 0.05, f"Collision probability should be <5%, got {P_coll*100:.2f}%"
    print("  ✓ PASS — very low collision rate for typical LoRa duty cycles")

    # ── Test 6: CSMA/CA ──
    print("\n[TEST 6] CSMA/CA channel access")
    dev = DeviceConfig(name="Zigbee Node")
    dev.apply_profile("CC2530 (Zigbee)")
    csma = CSMACAProtocol(dev)

    # First attempt — channel idle → transmit
    result1 = csma.attempt_access(channel_busy=False)
    assert result1["action"] == "transmit"
    print(f"  Idle channel → {result1['action']}")

    # Busy channel → backoff
    result2 = csma.attempt_access(channel_busy=True)
    assert result2["action"] == "backoff"
    print(f"  Busy channel → {result2['action']} ({result2['backoff_ms']:.2f}ms)")

    # Multiple busy → eventually failure
    for _ in range(10):
        result = csma.attempt_access(channel_busy=True)
    # After max_backoffs attempts with busy channel, should fail
    stats = csma.get_statistics()
    print(f"  Stats: {stats['total_successes']} successes, "
          f"{stats['total_failures']} failures")
    assert stats["total_failures"] > 0, "Should have at least 1 failure"
    print("  ✓ PASS")

    # ── Test 7: TDMA slot scheduling ──
    print("\n[TEST 7] TDMA slot scheduling")
    tdma = TDMAProtocol(dev, slot_duration_ms=10.0, frame_slots=8,
                        assigned_slot=3, guard_time_ms=1.0)

    next_slot = tdma.get_next_tx_time(0.0)
    print(f"  Device assigned slot 3, frame duration={tdma.frame_duration}ms")
    print(f"  Next TX at: {next_slot:.1f}ms (expected: slot 3 = 33.0ms)")
    assert next_slot == 33.0, f"Expected 33.0, got {next_slot}"

    assert tdma.is_my_slot(35.0), "35ms should be in slot 3 (33-43ms)"
    assert not tdma.is_my_slot(10.0), "10ms should not be in slot 3"
    print("  ✓ PASS")

    # ── Test 8: Collision statistics ──
    print("\n[TEST 8] Collision engine statistics")
    stats = ce.get_collision_statistics()
    print(f"  Total collision events: {stats['total_collision_events']}")
    print(f"  Full collisions: {stats['full_collisions']}")
    print(f"  Capture events: {stats['capture_events']}")
    ce3_stats = ce3.get_collision_statistics()
    assert ce3_stats["capture_events"] == 1, "Should have 1 capture"
    print("  ✓ PASS")

    print("\n" + "=" * 60)
    print("ALL MAC & COLLISION TESTS PASSED ✓")
    print("=" * 60)
