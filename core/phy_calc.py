"""Standalone LoRa PHY math helpers."""

from __future__ import annotations

import math

from core.link_calc import get_sensitivity
from core.path_loss import (
    free_space_loss,
    indoor_loss,
    log_distance_loss,
    okumura_hata_loss,
    rural_loss,
    suburban_loss,
)


def symbol_time_ms(sf: int, bw_khz: float) -> float:
    """LoRa symbol duration in milliseconds."""
    bw_hz = bw_khz * 1000.0
    return (2 ** sf) / bw_hz * 1000.0


def lora_airtime_ms(
    payload_bytes: int,
    sf: int,
    bw_khz: float,
    coding_rate: str = "4/5",
    preamble: int = 8,
    header: bool = True,
    crc: bool = True,
) -> float:
    """LoRa airtime from Semtech AN1200.13 equation."""
    cr_map = {"4/5": 1, "4/6": 2, "4/7": 3, "4/8": 4}
    cr = cr_map.get(coding_rate, 1)

    t_sym = symbol_time_ms(sf, bw_khz)
    de = 1 if t_sym > 16.0 else 0

    ih = 0 if header else 1
    crc_bits = 16 if crc else 0

    t_preamble = (preamble + 4.25) * t_sym
    numerator = 8.0 * payload_bytes - 4.0 * sf + 28.0 + crc_bits - 20.0 * ih
    denominator = 4.0 * (sf - 2.0 * de)
    if denominator <= 0:
        denominator = 4.0

    n_payload = 8 + max(math.ceil(numerator / denominator) * (cr + 4), 0)
    t_payload = n_payload * t_sym
    return t_preamble + t_payload


def lora_data_rate_bps(sf: int, bw_khz: float, coding_rate: str = "4/5") -> float:
    """Effective LoRa data-rate approximation in bps."""
    cr_map = {"4/5": 4.0 / 5.0, "4/6": 4.0 / 6.0, "4/7": 4.0 / 7.0, "4/8": 4.0 / 8.0}
    cr_ratio = cr_map.get(coding_rate, 4.0 / 5.0)
    bw_hz = bw_khz * 1000.0
    return sf * (bw_hz / (2 ** sf)) * cr_ratio


def max_range_m(
    tx_power_dbm: float,
    tx_gain_dbi: float,
    rx_gain_dbi: float,
    sf: int,
    bw_khz: float,
    freq_mhz: float = 868.0,
    environment: str = "free_space",
) -> float:
    """Maximum range estimate by inverting path-loss budget."""
    sensitivity = get_sensitivity(sf, bw_khz)
    max_pl = tx_power_dbm + tx_gain_dbi + rx_gain_dbi - sensitivity

    if environment == "free_space":
        d_km = 10 ** ((max_pl - 20.0 * math.log10(freq_mhz) - 32.44) / 20.0)
        return d_km * 1000.0

    lo, hi = 1.0, 100000.0
    for _ in range(50):
        mid = (lo + hi) / 2.0
        if environment == "urban":
            pl = okumura_hata_loss(mid, freq_mhz)
        elif environment == "suburban":
            pl = suburban_loss(mid, freq_mhz)
        elif environment == "rural":
            pl = rural_loss(mid, freq_mhz)
        elif environment == "indoor":
            pl = indoor_loss(mid, freq_mhz)
        elif environment == "log_distance":
            pl = log_distance_loss(mid, freq_mhz, n=2.75, sigma_db=0.0)
        else:
            pl = free_space_loss(mid, freq_mhz)

        if pl < max_pl:
            lo = mid
        else:
            hi = mid

    return (lo + hi) / 2.0
