"""Environment and propagation settings dialog for simulation-wide LoRaWAN controls."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QSpinBox,
    QVBoxLayout,
)


@dataclass
class EnvironmentSettings:
    environment: str = "urban"
    gateway_height_m: float = 30.0
    shadow_fading: bool = True
    multipath_fading: bool = True
    los_auto_detect: bool = True
    weather: str = "clear"
    temperature_c: float = 20.0
    region: str = "EU868"
    enforce_duty_cycle: bool = True
    enforce_max_eirp: bool = True
    collision_detection: bool = True
    cross_sf_interference: bool = True
    capture_effect: bool = True
    capture_threshold_db: float = 6.0
    near_far_effect: bool = True
    random_seed: int = 42

    def to_dict(self) -> Dict[str, Any]:
        return {
            "environment": self.environment,
            "gateway_height_m": self.gateway_height_m,
            "shadow_fading": self.shadow_fading,
            "multipath_fading": self.multipath_fading,
            "los_auto_detect": self.los_auto_detect,
            "weather": self.weather,
            "temperature_c": self.temperature_c,
            "region": self.region,
            "enforce_duty_cycle": self.enforce_duty_cycle,
            "enforce_max_eirp": self.enforce_max_eirp,
            "collision_detection": self.collision_detection,
            "cross_sf_interference": self.cross_sf_interference,
            "capture_effect": self.capture_effect,
            "capture_threshold_db": self.capture_threshold_db,
            "near_far_effect": self.near_far_effect,
            "random_seed": self.random_seed,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "EnvironmentSettings":
        if not data:
            return cls()
        cfg = cls()
        cfg.environment = str(data.get("environment", cfg.environment))
        cfg.gateway_height_m = float(data.get("gateway_height_m", cfg.gateway_height_m))
        cfg.shadow_fading = bool(data.get("shadow_fading", cfg.shadow_fading))
        cfg.multipath_fading = bool(data.get("multipath_fading", cfg.multipath_fading))
        cfg.los_auto_detect = bool(data.get("los_auto_detect", cfg.los_auto_detect))
        cfg.weather = str(data.get("weather", cfg.weather))
        cfg.temperature_c = float(data.get("temperature_c", cfg.temperature_c))
        cfg.region = str(data.get("region", cfg.region))
        cfg.enforce_duty_cycle = bool(data.get("enforce_duty_cycle", cfg.enforce_duty_cycle))
        cfg.enforce_max_eirp = bool(data.get("enforce_max_eirp", cfg.enforce_max_eirp))
        cfg.collision_detection = bool(data.get("collision_detection", cfg.collision_detection))
        cfg.cross_sf_interference = bool(data.get("cross_sf_interference", cfg.cross_sf_interference))
        cfg.capture_effect = bool(data.get("capture_effect", cfg.capture_effect))
        cfg.capture_threshold_db = float(data.get("capture_threshold_db", cfg.capture_threshold_db))
        cfg.near_far_effect = bool(data.get("near_far_effect", cfg.near_far_effect))
        cfg.random_seed = int(data.get("random_seed", cfg.random_seed))
        return cfg


class EnvironmentDialog(QDialog):
    """Modal dialog for global environment and collision settings."""

    settings_changed = pyqtSignal(EnvironmentSettings)

    def __init__(self, current: Optional[EnvironmentSettings] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Environment and Propagation Settings")
        self.setMinimumWidth(500)
        self.settings = current or EnvironmentSettings()
        self._build_ui()
        self._load_settings()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        grp_prop = QGroupBox("Propagation")
        form_prop = QFormLayout(grp_prop)

        self.combo_env = QComboBox()
        for label, value in [
            ("Free Space", "free_space"),
            ("Rural", "rural"),
            ("Suburban", "suburban"),
            ("Urban", "urban"),
            ("Dense Urban", "dense_urban"),
            ("Indoor", "indoor"),
            ("Industrial", "industrial"),
        ]:
            self.combo_env.addItem(label, value)
        form_prop.addRow("Environment:", self.combo_env)

        self.spin_gw_height = QDoubleSpinBox()
        self.spin_gw_height.setRange(1.0, 200.0)
        self.spin_gw_height.setSuffix(" m")
        form_prop.addRow("Gateway Height:", self.spin_gw_height)

        self.check_shadow = QCheckBox("Log-normal shadow fading")
        self.check_multipath = QCheckBox("Rayleigh/Rician multipath")
        self.check_los = QCheckBox("Auto-detect LOS")
        form_prop.addRow("", self.check_shadow)
        form_prop.addRow("", self.check_multipath)
        form_prop.addRow("", self.check_los)

        self.label_sigma = QLabel("Shadow sigma: 8.0 dB")
        form_prop.addRow("", self.label_sigma)

        layout.addWidget(grp_prop)

        grp_weather = QGroupBox("Weather")
        form_weather = QFormLayout(grp_weather)

        self.combo_weather = QComboBox()
        for label, value in [
            ("Clear", "clear"),
            ("Fog", "fog"),
            ("Light Rain", "light_rain"),
            ("Moderate Rain", "moderate_rain"),
            ("Heavy Rain", "heavy_rain"),
            ("Extreme Rain", "extreme_rain"),
            ("Snow", "snow"),
        ]:
            self.combo_weather.addItem(label, value)
        form_weather.addRow("Condition:", self.combo_weather)

        self.spin_temp = QDoubleSpinBox()
        self.spin_temp.setRange(-40.0, 60.0)
        self.spin_temp.setSuffix(" C")
        form_weather.addRow("Temperature:", self.spin_temp)

        layout.addWidget(grp_weather)

        grp_reg = QGroupBox("Regulatory")
        form_reg = QFormLayout(grp_reg)
        self.combo_region = QComboBox()
        self.combo_region.addItems(["EU868"])
        self.combo_region.setEnabled(False)
        form_reg.addRow("Region:", self.combo_region)

        self.check_duty = QCheckBox("Enforce duty cycle")
        self.check_eirp = QCheckBox("Enforce max EIRP")
        form_reg.addRow("", self.check_duty)
        form_reg.addRow("", self.check_eirp)

        layout.addWidget(grp_reg)

        grp_coll = QGroupBox("Collision")
        form_coll = QFormLayout(grp_coll)
        self.check_collision = QCheckBox("Enable collision detection")
        self.check_cross_sf = QCheckBox("Cross-SF interference")
        self.check_capture = QCheckBox("Capture effect")
        self.check_near_far = QCheckBox("Near-far effect")

        self.spin_capture_thr = QDoubleSpinBox()
        self.spin_capture_thr.setRange(0.0, 20.0)
        self.spin_capture_thr.setSuffix(" dB")

        form_coll.addRow("", self.check_collision)
        form_coll.addRow("", self.check_cross_sf)
        form_coll.addRow("", self.check_capture)
        form_coll.addRow("Capture Threshold:", self.spin_capture_thr)
        form_coll.addRow("", self.check_near_far)

        layout.addWidget(grp_coll)

        grp_seed = QGroupBox("Reproducibility")
        form_seed = QFormLayout(grp_seed)
        self.spin_seed = QSpinBox()
        self.spin_seed.setRange(0, 999999)
        form_seed.addRow("Seed:", self.spin_seed)
        layout.addWidget(grp_seed)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.combo_env.currentIndexChanged.connect(self._update_sigma_label)

    def _load_settings(self) -> None:
        s = self.settings
        for i in range(self.combo_env.count()):
            if self.combo_env.itemData(i) == s.environment:
                self.combo_env.setCurrentIndex(i)
                break
        self.spin_gw_height.setValue(s.gateway_height_m)
        self.check_shadow.setChecked(s.shadow_fading)
        self.check_multipath.setChecked(s.multipath_fading)
        self.check_los.setChecked(s.los_auto_detect)

        for i in range(self.combo_weather.count()):
            if self.combo_weather.itemData(i) == s.weather:
                self.combo_weather.setCurrentIndex(i)
                break

        self.spin_temp.setValue(s.temperature_c)
        self.check_duty.setChecked(s.enforce_duty_cycle)
        self.check_eirp.setChecked(s.enforce_max_eirp)
        self.check_collision.setChecked(s.collision_detection)
        self.check_cross_sf.setChecked(s.cross_sf_interference)
        self.check_capture.setChecked(s.capture_effect)
        self.spin_capture_thr.setValue(s.capture_threshold_db)
        self.check_near_far.setChecked(s.near_far_effect)
        self.spin_seed.setValue(s.random_seed)
        self._update_sigma_label()

    def _update_sigma_label(self) -> None:
        sigma_map = {
            "free_space": 0.0,
            "rural": 4.0,
            "suburban": 6.0,
            "urban": 8.0,
            "dense_urban": 10.0,
            "indoor": 7.0,
            "industrial": 9.0,
        }
        env = self.combo_env.currentData() or "urban"
        self.label_sigma.setText(f"Shadow sigma: {sigma_map.get(env, 8.0):.1f} dB")

    def _on_accept(self) -> None:
        self.settings = EnvironmentSettings(
            environment=self.combo_env.currentData() or "urban",
            gateway_height_m=self.spin_gw_height.value(),
            shadow_fading=self.check_shadow.isChecked(),
            multipath_fading=self.check_multipath.isChecked(),
            los_auto_detect=self.check_los.isChecked(),
            weather=self.combo_weather.currentData() or "clear",
            temperature_c=self.spin_temp.value(),
            region="EU868",
            enforce_duty_cycle=self.check_duty.isChecked(),
            enforce_max_eirp=self.check_eirp.isChecked(),
            collision_detection=self.check_collision.isChecked(),
            cross_sf_interference=self.check_cross_sf.isChecked(),
            capture_effect=self.check_capture.isChecked(),
            capture_threshold_db=self.spin_capture_thr.value(),
            near_far_effect=self.check_near_far.isChecked(),
            random_seed=self.spin_seed.value(),
        )
        self.settings_changed.emit(self.settings)
        self.accept()
