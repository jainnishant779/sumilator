"""Environment-aware channel model for runtime link evaluation."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from core.models import DeviceConfig, BuildingMaterial, PropagationModel, WirelessTechnology, TECH_SPECS
from core.radio import RadioModel


@dataclass
class EnvironmentConfig:
    """Global environment settings passed from the GUI dialog."""

    environment: str = "urban"
    gateway_height_m: float = 30.0
    shadow_fading: bool = True
    multipath_fading: bool = True
    los_auto_detect: bool = True
    weather: str = "clear"
    temperature_c: float = 20.0
    enforce_max_eirp: bool = True
    max_eirp_dbm: float = 16.0
    random_seed: int = 42

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "EnvironmentConfig":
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
        cfg.enforce_max_eirp = bool(data.get("enforce_max_eirp", cfg.enforce_max_eirp))
        cfg.max_eirp_dbm = float(data.get("max_eirp_dbm", cfg.max_eirp_dbm))
        cfg.random_seed = int(data.get("random_seed", cfg.random_seed))
        return cfg


class ChannelModel:
    """Combines large-scale propagation and environment effects per link."""

    SHADOW_SIGMA_DB = {
        "free_space": 0.0,
        "rural": 4.0,
        "suburban": 6.0,
        "urban": 8.0,
        "dense_urban": 10.0,
        "indoor": 7.0,
        "industrial": 9.0,
        "los": 3.0,
        "nlos": 8.0,
    }

    BUILDING_LOSS_DB = {
        BuildingMaterial.NONE: (0.0, 0.0),
        BuildingMaterial.WOOD: (4.0, 1.5),
        BuildingMaterial.GLASS: (2.5, 1.0),
        BuildingMaterial.BRICK: (10.0, 2.5),
        BuildingMaterial.CONCRETE: (13.0, 3.0),
        BuildingMaterial.REINFORCED_CONCRETE: (25.0, 5.0),
    }

    WEATHER_RAIN_DB_PER_KM = {
        "clear": 0.0,
        "fog": 0.0005,
        "light_rain": 0.001,
        "moderate_rain": 0.005,
        "heavy_rain": 0.010,
        "extreme_rain": 0.020,
        "snow": 0.003,
    }

    def __init__(self, config: Optional[EnvironmentConfig] = None):
        self.config = config or EnvironmentConfig()
        self.rng = random.Random(self.config.random_seed if self.config.random_seed > 0 else None)
        self._shadow_cache: Dict[Tuple[str, str], float] = {}

    def compute_link(self, sender: DeviceConfig, receiver: DeviceConfig) -> Dict[str, Any]:
        """Return full link metrics in the same shape as RadioModel.assess_link_quality."""
        distance_m = RadioModel.calculate_distance(sender.x, sender.y, receiver.x, receiver.y)

        path_loss_db = self._path_loss(sender, receiver, distance_m)
        shadow_db = self._shadow(sender.id, receiver.id) if self.config.shadow_fading else 0.0
        multipath_db = self._multipath(sender, receiver) if self.config.multipath_fading else 0.0
        building_db = self._building_loss(receiver)
        foliage_db = max(0.0, float(getattr(receiver, "foliage_depth_m", 0.0))) * 0.2
        rain_db = self._rain_loss(distance_m)

        total_path_loss_db = max(
            0.0,
            path_loss_db + shadow_db + multipath_db + building_db + foliage_db + rain_db,
        )

        tx_power_dbm = float(sender.tx_power_dbm)
        tx_gain_dbi = float(getattr(sender, "antenna_gain_dbi", 0.0))
        tx_cable_loss_db = float(getattr(sender, "cable_loss_db", 0.0))
        eirp_dbm = tx_power_dbm + tx_gain_dbi - tx_cable_loss_db
        if self.config.enforce_max_eirp:
            eirp_dbm = min(eirp_dbm, self.config.max_eirp_dbm)

        rx_gain_dbi = float(getattr(receiver, "antenna_gain_dbi", 0.0))
        rssi_dbm = eirp_dbm - total_path_loss_db + rx_gain_dbi

        noise_floor_dbm = RadioModel.calculate_noise_floor(sender.bandwidth_khz)
        temp_k = self.config.temperature_c + 273.15
        ref_k = 293.15
        if temp_k > 0 and abs(self.config.temperature_c - 20.0) > 1e-6:
            noise_floor_dbm += 10.0 * math.log10(temp_k / ref_k)

        snr_db = rssi_dbm - noise_floor_dbm
        margin_db = rssi_dbm - receiver.sensitivity_dbm
        signal_quality_percent = max(0.0, min(100.0, (margin_db + 10.0) * 2.0))

        if sender.technology in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN):
            data_rate_bps = RadioModel.calculate_lora_data_rate(
                sender.spreading_factor,
                sender.bandwidth_khz,
                sender.coding_rate,
            )
            max_data_rate_kbps = data_rate_bps / 1000.0
        else:
            specs = TECH_SPECS.get(sender.technology, {})
            dr_min, dr_max = specs.get("data_rate_range", (1.0, 1.0))
            max_data_rate_kbps = (dr_min + dr_max) / 2.0

        modulation = TECH_SPECS.get(sender.technology, {}).get("modulation", "CSS")
        estimated_per = RadioModel.calculate_packet_error_rate(
            snr_db,
            modulation,
            sender.spreading_factor,
        )
        link_active = rssi_dbm > receiver.sensitivity_dbm

        if margin_db > 20.0:
            quality_level = "Excellent"
        elif margin_db > 10.0:
            quality_level = "Good"
        elif margin_db > 3.0:
            quality_level = "Fair"
        elif margin_db > 0.0:
            quality_level = "Poor"
        else:
            quality_level = "Dead"

        return {
            "distance_m": distance_m,
            "path_loss_db": total_path_loss_db,
            "rssi_dbm": rssi_dbm,
            "snr_db": snr_db,
            "noise_floor_dbm": noise_floor_dbm,
            "margin_db": margin_db,
            "signal_quality_percent": signal_quality_percent,
            "max_data_rate_kbps": max_data_rate_kbps,
            "estimated_per": estimated_per,
            "link_active": link_active,
            "quality_level": quality_level,
            "components": {
                "base_path_loss_db": path_loss_db,
                "shadow_fading_db": shadow_db,
                "multipath_fading_db": multipath_db,
                "building_loss_db": building_db,
                "foliage_loss_db": foliage_db,
                "rain_loss_db": rain_db,
            },
        }

    def _path_loss(self, sender: DeviceConfig, receiver: DeviceConfig, distance_m: float) -> float:
        env = self.config.environment

        if env in ("urban", "dense_urban", "suburban", "rural"):
            if env in ("urban", "dense_urban"):
                return RadioModel.urban_path_loss(
                    distance_m,
                    sender.frequency_mhz,
                    base_height_m=max(self.config.gateway_height_m, receiver.height_m),
                    mobile_height_m=sender.height_m,
                )
            if env == "suburban":
                return RadioModel.suburban_path_loss(
                    distance_m,
                    sender.frequency_mhz,
                    base_height_m=max(self.config.gateway_height_m, receiver.height_m),
                    mobile_height_m=sender.height_m,
                )
            return RadioModel.log_distance_path_loss(
                distance_m,
                sender.frequency_mhz,
                path_loss_exponent=2.3,
                sigma_db=0.0,
            )

        if env == "indoor":
            return RadioModel.indoor_path_loss(
                distance_m,
                sender.frequency_mhz,
                num_walls=0,
                wall_loss_db=5.0,
                num_floors=0,
                floor_loss_db=15.0,
            )

        if env == "industrial":
            return RadioModel.log_distance_path_loss(
                distance_m,
                sender.frequency_mhz,
                path_loss_exponent=3.5,
                sigma_db=0.0,
            )

        model = sender.propagation_model
        if env in ("free_space", "los"):
            model = PropagationModel.FREE_SPACE
        elif env == "nlos":
            model = PropagationModel.LOG_DISTANCE

        return RadioModel.calculate_path_loss(
            model,
            distance_m,
            sender.frequency_mhz,
            fading="none",
        )

    def _shadow(self, tx_id: str, rx_id: str) -> float:
        sigma = self.SHADOW_SIGMA_DB.get(self.config.environment, 8.0)
        if sigma <= 0:
            return 0.0
        key = tuple(sorted((tx_id, rx_id)))
        if key not in self._shadow_cache:
            self._shadow_cache[key] = self.rng.gauss(0.0, sigma)
        return self._shadow_cache[key]

    def _multipath(self, sender: DeviceConfig, receiver: DeviceConfig) -> float:
        env = self.config.environment
        is_los = env in ("free_space", "los", "rural")
        fading_model = "rician" if is_los else "rayleigh"
        user_fading = str(getattr(sender, "fading_model", "none")).lower()
        if user_fading in ("rayleigh", "rician"):
            fading_model = user_fading
        return RadioModel.fading_loss_db(fading_model)

    def _building_loss(self, receiver: DeviceConfig) -> float:
        mat = getattr(receiver, "building_material", BuildingMaterial.NONE)
        if not getattr(receiver, "is_indoor", False):
            return 0.0
        mean_db, sigma_db = self.BUILDING_LOSS_DB.get(mat, (0.0, 0.0))
        if sigma_db > 0:
            return max(0.0, self.rng.gauss(mean_db, sigma_db))
        return mean_db

    def _rain_loss(self, distance_m: float) -> float:
        rate = self.WEATHER_RAIN_DB_PER_KM.get(self.config.weather, 0.0)
        return rate * (distance_m / 1000.0)
