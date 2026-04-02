import math

import pytest

from core.link_calc import calculate_rssi, calculate_snr, can_decode, get_sensitivity
from core.mac_calc import (
    adr_apply_steps,
    adr_calculate_margin,
    aloha_collision_prob,
    check_duty_cycle,
    dr_to_sf_bw,
    get_sub_band,
    max_packets_per_day,
    power_index_to_dbm,
    rx1_window,
    rx2_window,
    slotted_aloha_collision_prob,
)
from core.path_loss import free_space_loss, indoor_loss, rural_loss, suburban_loss
from core.phy_calc import lora_airtime_ms, lora_data_rate_bps, max_range_m, symbol_time_ms


def test_symbol_time_values():
    assert symbol_time_ms(7, 125) == pytest.approx(1.024, abs=1e-6)
    assert symbol_time_ms(12, 125) == pytest.approx(32.768, abs=1e-6)
    assert symbol_time_ms(7, 500) == pytest.approx(0.256, abs=1e-6)


def test_lora_airtime_known_points():
    assert lora_airtime_ms(20, 7, 125, "4/5") == pytest.approx(56.58, rel=0.02)
    assert lora_airtime_ms(20, 9, 125, "4/5") == pytest.approx(185.34, rel=0.02)
    assert lora_airtime_ms(20, 12, 125, "4/5") == pytest.approx(1318.91, rel=0.02)


def test_lora_data_rate_ordering():
    sf7 = lora_data_rate_bps(7, 125, "4/5")
    sf12 = lora_data_rate_bps(12, 125, "4/5")
    assert sf7 > sf12
    assert sf7 == pytest.approx(5468.75, rel=0.02)


def test_free_space_loss_values():
    assert free_space_loss(1000, 868) == pytest.approx(91.22, abs=0.5)
    assert free_space_loss(0, 868) == 0.0


def test_environment_loss_ordering():
    d = 1000.0
    f = 868.0
    urban_like = suburban_loss(d, f) + 5.0
    assert rural_loss(d, f) < suburban_loss(d, f) < urban_like


def test_indoor_loss_increases_with_obstacles():
    base = indoor_loss(10, 868, 0, 5, 0, 15)
    with_walls = indoor_loss(10, 868, 2, 5, 0, 15)
    assert with_walls > base


def test_rssi_snr_and_decode():
    rssi = calculate_rssi(14, 2.15, 6, 91.22, 0)
    assert rssi == pytest.approx(-69.07, abs=0.2)
    snr = calculate_snr(-100, 125, 6)
    assert snr == pytest.approx(17.0, abs=0.8)
    assert can_decode(-120, 0, 7, 125) is True
    assert can_decode(-140, -30, 12, 125) is False


def test_sensitivity_lookup():
    assert get_sensitivity(7, 125) == -123.0
    assert get_sensitivity(12, 125) == -137.0


def test_duty_cycle_check():
    ok = check_duty_cycle(46.0, 60.0, 0.01)
    assert ok["allowed"] is True
    bad = check_duty_cycle(1810.0, 10.0, 0.01)
    assert bad["allowed"] is False


def test_sub_band_mapping():
    b = get_sub_band(868.1)
    assert b["name"] == "g1"
    assert math.isclose(b["duty_cycle_limit"], 0.01)


def test_aloha_prob_models():
    pure = aloha_collision_prob(100, 46, 60, 3)
    slotted = slotted_aloha_collision_prob(100, 46, 60, 3)
    assert pure > slotted


def test_adr_helpers():
    margin = adr_calculate_margin([-5, -6, -4], 7, margin_db=10)
    assert margin["n_steps"] <= 0
    apply_up = adr_apply_steps(3, current_dr=3, current_power_idx=1)
    assert apply_up["new_dr"] >= 3
    apply_down = adr_apply_steps(-2, current_dr=5, current_power_idx=4)
    assert apply_down["new_power_index"] <= 4


def test_dr_mapping_and_power_index():
    dr5 = dr_to_sf_bw(5)
    assert dr5["sf"] == 7 and dr5["bw_khz"] == 125
    assert power_index_to_dbm(0) == 16.0
    assert power_index_to_dbm(7) == 2.0


def test_rx_window_helpers():
    rx1 = rx1_window(1000.0, 5, 868.3)
    assert rx1["open_time_ms"] == 2000.0
    rx2 = rx2_window(1000.0)
    assert rx2["sf"] == 12 and rx2["freq_mhz"] == pytest.approx(869.525)


def test_max_packets_and_range():
    assert max_packets_per_day(46.0, 0.01) > 0
    free = max_range_m(14, 2.15, 6.0, 12, 125, 868, "free_space")
    urban = max_range_m(14, 2.15, 6.0, 12, 125, 868, "urban")
    assert free > urban
