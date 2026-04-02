"""Standalone link-budget and decodability helper functions."""

from __future__ import annotations

import math


def calculate_rssi(
    tx_power_dbm: float,
    tx_gain_dbi: float,
    rx_gain_dbi: float,
    path_loss_db: float,
    cable_loss_db: float = 0.0,
) -> float:
    """RSSI = TX + gains - loss."""
    return tx_power_dbm + tx_gain_dbi + rx_gain_dbi - path_loss_db - cable_loss_db


def calculate_snr(
    rssi_dbm: float,
    bw_khz: float = 125.0,
    noise_figure_db: float = 6.0,
) -> float:
    """SNR from thermal noise floor at the configured bandwidth."""
    noise_floor = -174.0 + 10.0 * math.log10(bw_khz * 1000.0) + noise_figure_db
    return rssi_dbm - noise_floor


def get_sensitivity(sf: int, bw_khz: float) -> float:
    """SX1276 sensitivity lookup table."""
    table = {
        (7, 125): -123.0,
        (7, 250): -120.0,
        (7, 500): -116.0,
        (8, 125): -126.0,
        (8, 250): -123.0,
        (8, 500): -119.0,
        (9, 125): -129.0,
        (9, 250): -126.0,
        (9, 500): -122.0,
        (10, 125): -132.0,
        (10, 250): -129.0,
        (10, 500): -125.0,
        (11, 125): -134.5,
        (11, 250): -131.5,
        (11, 500): -128.0,
        (12, 125): -137.0,
        (12, 250): -134.0,
        (12, 500): -130.0,
    }
    return table.get((sf, int(bw_khz)), -137.0)


def can_decode(rssi_dbm: float, snr_db: float, sf: int, bw_khz: float) -> bool:
    """LoRa decoding check: sensitivity and SF-specific SNR threshold."""
    snr_min = {
        7: -7.5,
        8: -10.0,
        9: -12.5,
        10: -15.0,
        11: -17.5,
        12: -20.0,
    }
    sensitivity = get_sensitivity(sf, bw_khz)
    return rssi_dbm >= sensitivity and snr_db >= snr_min.get(sf, -7.5)
