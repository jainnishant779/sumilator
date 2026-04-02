import math
import random

import pytest

from core.models import PropagationModel
from core.radio import RadioModel


def test_free_space_path_loss_1km_868mhz():
    """FSPL at 1 km, 868 MHz should be close to known theoretical value."""
    pl = RadioModel.free_space_path_loss(1000.0, 868.0)
    assert pl == pytest.approx(91.22, abs=0.4)


def test_free_space_path_loss_zero_distance():
    """Zero distance should safely return 0 dB path loss."""
    assert RadioModel.free_space_path_loss(0.0, 868.0) == 0.0


def test_log_distance_400m_868mhz_mean(monkeypatch):
    """Mean log-distance loss with zero shadowing bias should stay in realistic range."""
    # Keep stochastic behavior but deterministic sample stream.
    random.seed(42)
    vals = [
        RadioModel.log_distance_path_loss(400.0, 868.0, path_loss_exponent=2.7, sigma_db=4.0)
        for _ in range(100)
    ]
    mean_val = sum(vals) / len(vals)
    assert 95.0 <= mean_val <= 105.0


def test_lora_airtime_sf7_bw125_50bytes():
    """LoRa SF7/125kHz airtime for 50B payload should match calculator range."""
    t_ms = RadioModel.calculate_lora_airtime(50, spreading_factor=7, bandwidth_khz=125.0, coding_rate_str="4/5")
    assert 96.0 <= t_ms <= 100.0


def test_lora_airtime_sf12_bw125_50bytes():
    """LoRa SF12/125kHz airtime for 50B payload should be around 1.48s."""
    t_ms = RadioModel.calculate_lora_airtime(50, spreading_factor=12, bandwidth_khz=125.0, coding_rate_str="4/5")
    assert 2280.0 <= t_ms <= 2325.0


def test_lora_airtime_sf7_vs_sf12_ratio():
    """SF12 airtime should be far larger than SF7 for same payload."""
    sf7 = RadioModel.calculate_lora_airtime(50, 7, 125.0, "4/5")
    sf12 = RadioModel.calculate_lora_airtime(50, 12, 125.0, "4/5")
    assert (sf12 / sf7) == pytest.approx(23.6, rel=0.1)


def test_rssi_calculation():
    """RSSI should be TX power minus path loss with unity antenna gains."""
    rssi = RadioModel.calculate_rssi(14.0, 100.0)
    assert rssi == pytest.approx(-86.0, abs=0.01)


def test_snr_calculation():
    """SNR should be RSSI minus thermal noise floor at given bandwidth."""
    snr = RadioModel.calculate_snr(-86.0, 125.0)
    assert snr == pytest.approx(31.0, abs=1.2)


def test_per_excellent_snr():
    """Excellent SNR should result in near-zero packet error probability."""
    per = RadioModel.calculate_packet_error_rate(30.0, modulation="CSS", spreading_factor=7)
    assert per == pytest.approx(0.0, abs=1e-9)


def test_per_below_sensitivity():
    """Very poor SNR should drive PER to 1.0."""
    per = RadioModel.calculate_packet_error_rate(-25.0, modulation="CSS", spreading_factor=7)
    assert per == pytest.approx(1.0, abs=1e-9)


def test_noise_floor_125khz():
    """Thermal noise floor at 125kHz should be around -117 dBm including NF."""
    nf = RadioModel.calculate_noise_floor(125.0)
    assert nf == pytest.approx(-117.0, abs=1.5)


def test_indoor_path_loss_with_walls(monkeypatch):
    """Adding two walls should increase indoor path loss significantly."""
    # Remove random shadowing for deterministic check.
    monkeypatch.setattr("random.gauss", lambda mu, sigma: 0.0)
    base = RadioModel.indoor_path_loss(20.0, 868.0, num_walls=0, num_floors=0)
    with_walls = RadioModel.indoor_path_loss(20.0, 868.0, num_walls=2, num_floors=0)
    assert (with_walls - base) == pytest.approx(16.0, abs=0.25)


def test_calculate_path_loss_dispatch_free_space():
    """Dispatcher should route to free-space model consistently."""
    pl = RadioModel.calculate_path_loss(PropagationModel.FREE_SPACE, 1000.0, 868.0)
    assert pl == pytest.approx(RadioModel.free_space_path_loss(1000.0, 868.0), abs=1e-9)
