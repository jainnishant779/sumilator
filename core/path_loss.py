"""Standalone propagation/path-loss calculation utilities."""

from __future__ import annotations

import math
import random
from typing import Optional


def free_space_loss(distance_m: float, freq_mhz: float) -> float:
    """Friis free-space path loss in dB."""
    if distance_m <= 0:
        return 0.0
    d_km = distance_m / 1000.0
    return 20.0 * math.log10(d_km) + 20.0 * math.log10(freq_mhz) + 32.44


def log_distance_loss(
    distance_m: float,
    freq_mhz: float = 868.0,
    n: float = 2.75,
    d0_m: float = 1.0,
    sigma_db: float = 0.0,
    rng: Optional[random.Random] = None,
) -> float:
    """Log-distance model with optional Gaussian shadowing."""
    if distance_m <= 0:
        return 0.0

    pl_d0 = free_space_loss(d0_m, freq_mhz)
    shadow = 0.0
    if sigma_db > 0:
        rnd = rng if rng else random.Random()
        shadow = rnd.gauss(0.0, sigma_db)

    return pl_d0 + 10.0 * n * math.log10(distance_m / d0_m) + shadow


def okumura_hata_loss(
    distance_m: float,
    freq_mhz: float = 868.0,
    h_bs_m: float = 30.0,
    h_ms_m: float = 1.5,
    city_type: str = "small",
) -> float:
    """COST-231 Hata urban path loss in dB."""
    if distance_m <= 0:
        return 0.0

    f = max(150.0, min(freq_mhz, 2000.0))
    d = max(0.02, min(distance_m / 1000.0, 20.0))
    hb = max(30.0, min(h_bs_m, 200.0))
    hm = max(1.0, min(h_ms_m, 10.0))

    is_large = city_type == "large"
    if is_large and f > 400:
        a_hm = 3.2 * (math.log10(11.75 * hm)) ** 2 - 4.97
    else:
        a_hm = (1.1 * math.log10(f) - 0.7) * hm - (1.56 * math.log10(f) - 0.8)

    c = 3.0 if is_large else 0.0
    return (
        46.3
        + 33.9 * math.log10(f)
        - 13.82 * math.log10(hb)
        - a_hm
        + (44.9 - 6.55 * math.log10(hb)) * math.log10(d)
        + c
    )


def suburban_loss(
    distance_m: float,
    freq_mhz: float = 868.0,
    h_bs_m: float = 30.0,
    h_ms_m: float = 1.5,
) -> float:
    """Suburban correction over urban Hata."""
    urban = okumura_hata_loss(distance_m, freq_mhz, h_bs_m, h_ms_m, "small")
    correction = 2.0 * (math.log10(freq_mhz / 28.0)) ** 2 + 5.4
    return urban - correction


def rural_loss(
    distance_m: float,
    freq_mhz: float = 868.0,
    h_bs_m: float = 30.0,
    h_ms_m: float = 1.5,
) -> float:
    """Rural correction over urban Hata."""
    urban = okumura_hata_loss(distance_m, freq_mhz, h_bs_m, h_ms_m, "small")
    correction = 4.78 * (math.log10(freq_mhz)) ** 2 - 18.33 * math.log10(freq_mhz) + 40.94
    return urban - correction


def indoor_loss(
    distance_m: float,
    freq_mhz: float = 868.0,
    n_walls: int = 0,
    wall_loss_db: float = 5.0,
    n_floors: int = 0,
    floor_loss_db: float = 15.0,
) -> float:
    """ITU-R P.1238 style indoor loss."""
    if distance_m < 1.0:
        return 0.0

    pl = 20.0 * math.log10(freq_mhz) + 30.0 * math.log10(distance_m) - 28.0
    pl += n_walls * wall_loss_db
    pl += n_floors * floor_loss_db
    return max(0.0, pl)


def industrial_loss(distance_m: float, freq_mhz: float = 868.0) -> float:
    """Industrial model with PLE=3.5 from FSPL at 1m."""
    if distance_m <= 0:
        return 0.0
    return free_space_loss(1.0, freq_mhz) + 35.0 * math.log10(max(distance_m, 1.0))
