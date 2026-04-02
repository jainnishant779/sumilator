import pytest

from core.energy import EnergyModel, LinearBatteryModel, StateBatteryModel, RVBatteryModel, EnergyTracker
from core.models import DeviceConfig, DeviceState


def test_linear_battery_drain_single_tx():
    """Single SF7-like TX burst should consume expected CR2032 charge."""
    model = LinearBatteryModel(capacity_mah=225.0, voltage=3.0)
    result = model.consume(current_ma=120.0, duration_ms=41.0)
    assert result["charge_mah"] == pytest.approx(0.001366, rel=0.06)


def test_linear_battery_lifetime_estimation(sample_sensor_config):
    """Estimated lifetime with sparse duty cycle should be in multi-day range."""
    hours = EnergyModel.estimate_node_lifetime_hours(
        sample_sensor_config,
        duty_cycle_tx_percent=0.1,
        duty_cycle_rx_percent=1.0,
        duty_cycle_idle_percent=8.9,
        duty_cycle_sleep_percent=90.0,
    )
    assert hours > (24.0 * 20.0)


def test_rv_model_rate_capacity_effect():
    """R-V effective capacity should be lower than nominal under high current bursts."""
    rv = RVBatteryModel(capacity_mah=225.0, voltage=3.0)
    for i in range(200):
        rv.consume(current_ma=120.0, duration_ms=100.0, timestamp_ms=i * 1000.0)
    assert rv.get_effective_capacity() < 225.0


def test_rv_model_recovery_effect():
    """Recovery should remain bounded and positive after long low-current idle periods."""
    rv = RVBatteryModel(capacity_mah=225.0, voltage=3.0)
    for i in range(100):
        rv.consume(current_ma=120.0, duration_ms=50.0, timestamp_ms=i * 200.0)
        rv.consume(current_ma=0.001, duration_ms=5000.0, timestamp_ms=i * 200.0 + 60.0)
    assert rv.get_total_recovery_mah() >= 0.0
    assert rv.get_total_recovery_mah() <= (rv.linear_consumed_mah + rv.rate_loss_mah) * 0.15 + 1e-9


def test_state_model_breakdown_sums_to_100():
    """Per-state energy percentages should sum to approximately 100%."""
    model = StateBatteryModel(capacity_mah=225.0, voltage=3.0)
    model.consume(DeviceState.TRANSMITTING, current_ma=120.0, duration_ms=100.0, timestamp_ms=0.0)
    model.consume(DeviceState.RECEIVING, current_ma=10.3, duration_ms=200.0, timestamp_ms=100.0)
    model.consume(DeviceState.SLEEP, current_ma=0.0002, duration_ms=1000.0, timestamp_ms=300.0)

    breakdown = model.get_state_breakdown()
    total_pct = sum(v["percent_of_total_energy"] for v in breakdown.values())
    assert total_pct == pytest.approx(100.0, abs=0.001)


def test_battery_death_detection():
    """Battery model should report dead after sufficient drain."""
    model = LinearBatteryModel(capacity_mah=1.0, voltage=3.0)
    for i in range(1000):
        model.consume(500.0, 1000.0, timestamp_ms=i * 1000.0)
        if model.is_dead():
            break
    assert model.is_dead() is True


def test_zero_consumption_when_off(sample_sensor_config):
    """OFF state current should be zero through EnergyTracker state mapping."""
    tracker = EnergyTracker(sample_sensor_config, model_tier="state")
    res = tracker.on_state_change(DeviceState.OFF, duration_ms=1000.0, timestamp_ms=0.0)
    # First call consumes previous state (IDLE), then OFF mapping itself can be tested directly.
    assert tracker._get_state_current(DeviceState.OFF) == pytest.approx(0.0, abs=1e-12)


def test_energy_tracker_tx_updates_device(sample_sensor_config):
    """TX event should increase cumulative device energy and TX time."""
    tracker = EnergyTracker(sample_sensor_config, model_tier="linear")
    before_e = sample_sensor_config.total_energy_consumed_mj
    before_t = sample_sensor_config.total_tx_time_ms
    tracker.on_tx(41.0, 0.0)
    assert sample_sensor_config.total_energy_consumed_mj > before_e
    assert sample_sensor_config.total_tx_time_ms > before_t
