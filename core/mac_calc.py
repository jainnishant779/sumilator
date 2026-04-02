"""Standalone MAC-layer calculation helpers."""

from __future__ import annotations

import math
import random
from typing import Optional


def check_duty_cycle(
    airtime_ms: float,
    interval_sec: float,
    max_duty_cycle: float = 0.01,
) -> dict:
    """Duty-cycle compliance check and limits."""
    cycle_ms = interval_sec * 1000.0
    duty = airtime_ms / cycle_ms if cycle_ms > 0 else 1.0

    cooldown_ms = (airtime_ms / max_duty_cycle) - airtime_ms if max_duty_cycle > 0 else 0.0
    max_per_hour = int(3600.0 * max_duty_cycle / (airtime_ms / 1000.0)) if airtime_ms > 0 else 0

    return {
        "duty_cycle_pct": round(duty * 100.0, 4),
        "allowed": duty <= max_duty_cycle,
        "max_packets_per_hour": max_per_hour,
        "cooldown_ms": round(cooldown_ms, 2),
        "cooldown_sec": round(cooldown_ms / 1000.0, 2),
    }


def get_sub_band(freq_mhz: float) -> dict:
    """Map a frequency to EU868 sub-band metadata."""
    bands = [
        ("g", 863.0, 868.0, 0.01),
        ("g1", 868.0, 868.6, 0.01),
        ("g2", 868.7, 869.2, 0.001),
        ("g3", 869.4, 869.65, 0.10),
        ("g4", 869.7, 870.0, 0.01),
    ]
    for name, lo, hi, dc in bands:
        if lo <= freq_mhz < hi:
            return {"name": name, "freq_min": lo, "freq_max": hi, "duty_cycle_limit": dc}

    if 869.4 <= freq_mhz <= 869.65:
        return {"name": "g3", "freq_min": 869.4, "freq_max": 869.65, "duty_cycle_limit": 0.10}

    return {"name": "unknown", "freq_min": 0.0, "freq_max": 0.0, "duty_cycle_limit": 0.01}


def select_channel_round_robin(current_index: int, channels: list) -> tuple:
    """Round-robin channel selector for uplink scheduling."""
    if not channels:
        channels = [
            {"freq_mhz": 868.1, "min_dr": 0, "max_dr": 5},
            {"freq_mhz": 868.3, "min_dr": 0, "max_dr": 5},
            {"freq_mhz": 868.5, "min_dr": 0, "max_dr": 5},
        ]

    idx = current_index % len(channels)
    next_idx = (current_index + 1) % len(channels)
    return channels[idx], next_idx


def aloha_collision_prob(
    n_nodes: int,
    airtime_ms: float,
    interval_sec: float,
    n_channels: int = 1,
) -> float:
    """Pure ALOHA collision probability estimate."""
    if n_channels <= 0 or interval_sec <= 0:
        return 1.0
    g = n_nodes * (airtime_ms / 1000.0) / interval_sec / n_channels
    return 1.0 - math.exp(-2.0 * g)


def slotted_aloha_collision_prob(
    n_nodes: int,
    airtime_ms: float,
    interval_sec: float,
    n_channels: int = 1,
) -> float:
    """Slotted ALOHA collision probability estimate."""
    if n_channels <= 0 or interval_sec <= 0:
        return 1.0
    g = n_nodes * (airtime_ms / 1000.0) / interval_sec / n_channels
    return 1.0 - math.exp(-g)


def tdma_schedule(
    n_nodes: int,
    airtime_ms: float,
    guard_time_ms: float = 10.0,
    payload_bytes: int = 20,
) -> dict:
    """TDMA slot/frame timing and throughput estimate."""
    slot_ms = airtime_ms + guard_time_ms
    frame_ms = slot_ms * n_nodes
    bits_per_frame = payload_bytes * 8 * n_nodes
    throughput = bits_per_frame / (frame_ms / 1000.0) if frame_ms > 0 else 0.0

    return {
        "slot_duration_ms": round(slot_ms, 2),
        "frame_duration_ms": round(frame_ms, 2),
        "throughput_bps": round(throughput, 2),
        "max_nodes": n_nodes,
        "collision_free": True,
    }


def fdma_allocate(n_nodes: int, channels: Optional[list] = None, sfs: Optional[list] = None) -> dict:
    """Simple FDMA x SF allocation grid for node scheduling."""
    if channels is None:
        channels = [868.1, 868.3, 868.5]
    if sfs is None:
        sfs = [7, 8, 9, 10, 11, 12]

    total_slots = len(channels) * len(sfs)
    allocation = {}

    for i in range(n_nodes):
        ch_idx = i % len(channels)
        sf_idx = (i // len(channels)) % len(sfs)
        allocation[f"node_{i}"] = {
            "channel_mhz": channels[ch_idx],
            "sf": sfs[sf_idx],
            "slot": i % total_slots,
        }

    return {
        "allocation": allocation,
        "total_capacity": total_slots,
        "channels_used": len(channels),
        "sfs_used": len(sfs),
        "overloaded": n_nodes > total_slots,
    }


def adr_calculate_margin(snr_history: list, current_sf: int, margin_db: float = 10.0) -> dict:
    """Compute ADR SNR margin and number of 3dB adjustment steps."""
    if not snr_history:
        return {"snr_max": 0.0, "margin": 0.0, "n_steps": 0}

    snr_required = {7: -7.5, 8: -10.0, 9: -12.5, 10: -15.0, 11: -17.5, 12: -20.0}
    snr_max = max(snr_history)
    snr_req = snr_required.get(current_sf, -7.5)
    snr_margin = snr_max - snr_req - margin_db
    n_steps = int(snr_margin / 3.0)

    return {
        "snr_max": round(snr_max, 2),
        "snr_required": snr_req,
        "margin": round(snr_margin, 2),
        "n_steps": n_steps,
    }


def adr_apply_steps(n_steps: int, current_dr: int, current_power_idx: int) -> dict:
    """Apply ADR DR/power movements in 3dB-equivalent steps."""
    dr = current_dr
    pwr = current_power_idx

    if n_steps > 0:
        while n_steps > 0 and dr < 5:
            dr += 1
            n_steps -= 1
        while n_steps > 0 and pwr < 7:
            pwr += 1
            n_steps -= 1
    elif n_steps < 0:
        while n_steps < 0 and pwr > 0:
            pwr -= 1
            n_steps += 1

    return {
        "new_dr": dr,
        "new_power_index": pwr,
        "changed": dr != current_dr or pwr != current_power_idx,
    }


def dr_to_sf_bw(dr: int) -> dict:
    """EU868 LoRaWAN DR index lookup."""
    table = {
        0: {"sf": 12, "bw_khz": 125, "max_payload": 51},
        1: {"sf": 11, "bw_khz": 125, "max_payload": 51},
        2: {"sf": 10, "bw_khz": 125, "max_payload": 51},
        3: {"sf": 9, "bw_khz": 125, "max_payload": 115},
        4: {"sf": 8, "bw_khz": 125, "max_payload": 222},
        5: {"sf": 7, "bw_khz": 125, "max_payload": 222},
        6: {"sf": 7, "bw_khz": 250, "max_payload": 222},
    }
    return table.get(dr, {"sf": 7, "bw_khz": 125, "max_payload": 222})


def power_index_to_dbm(index: int) -> float:
    """LoRaWAN TX power index (EU-style) to dBm."""
    return float(max(2, 16 - 2 * max(0, min(index, 7))))


def csma_backoff_ms(
    attempt: int,
    min_backoff_ms: float = 1.0,
    max_backoff_ms: float = 32000.0,
    rng: Optional[random.Random] = None,
) -> float:
    """Exponential CSMA/CA contention backoff window sampler."""
    rnd = rng if rng else random.Random()
    window = min_backoff_ms * (2 ** attempt)
    window = min(window, max_backoff_ms)
    return rnd.uniform(0.0, window)


def retransmission_delay_ms(
    attempt: int,
    base_delay_ms: float = 1000.0,
    rng: Optional[random.Random] = None,
) -> float:
    """Exponential retry delay with positive jitter."""
    rnd = rng if rng else random.Random()
    delay = base_delay_ms * (2 ** attempt)
    jitter = rnd.uniform(0.0, delay * 0.25)
    return delay + jitter


def rx1_window(tx_end_ms: float, current_dr: int, tx_freq_mhz: float) -> dict:
    """RX1 window timing/frequency/DR parameters."""
    dr_info = dr_to_sf_bw(current_dr)
    return {
        "open_time_ms": tx_end_ms + 1000.0,
        "freq_mhz": tx_freq_mhz,
        "sf": dr_info["sf"],
        "bw_khz": dr_info["bw_khz"],
    }


def rx2_window(tx_end_ms: float) -> dict:
    """RX2 fixed parameters in EU868."""
    return {
        "open_time_ms": tx_end_ms + 2000.0,
        "freq_mhz": 869.525,
        "sf": 12,
        "bw_khz": 125,
    }


def rx_guard_time_ms(delay_ms: float, crystal_ppm: float = 30.0) -> float:
    """RX window guard for oscillator drift plus processing margin."""
    processing_ms = 5.0
    drift_ms = 2.0 * crystal_ppm * delay_ms / 1e6 * 1000.0
    return drift_ms + processing_ms


def max_packets_per_day(airtime_ms: float, duty_cycle: float = 0.01) -> int:
    """Max legal packets/day from airtime and duty-cycle budget."""
    if airtime_ms <= 0:
        return 0
    airtime_sec = airtime_ms / 1000.0
    available_sec = 86400.0 * duty_cycle
    return int(available_sec / airtime_sec)


def gateway_capacity(
    n_channels: int = 8,
    n_sfs: int = 6,
    airtime_ms: float = 46.0,
    interval_sec: float = 600.0,
    duty_cycle: float = 0.01,
) -> int:
    """Approximate gateway node capacity from channel/SF reuse and duty."""
    if airtime_ms <= 0:
        return 0
    slots_per_combo = interval_sec * 1000.0 * duty_cycle / airtime_ms
    return int(slots_per_combo * n_channels * n_sfs)
