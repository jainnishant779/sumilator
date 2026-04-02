"""
LPSim LoRaWAN Protocol Stack - Real-World Fidelity Edition
===========================================================

This module keeps the existing public API while adding higher-fidelity models:
- LoRaPHY: sensitivity, airtime, thermal noise, inter-SF rejection, capture checks
- RealisticPropagationModel: COST-231/Hata, shadowing, fading, weather/building loss
- DutyCycleManager: EU868 rolling-window accounting per sub-band
- CollisionEngine: time/frequency overlap and SIR-based capture decisions
- LoRaWANMAC: Class A cycle, OTAA state, ADR and duty-cycle aware uplink prep
- LoRaWANNetworkServer: frame-counter checks, ADR commands, dedup cache, downlinks
"""

from __future__ import annotations

import hashlib
import math
import random
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from core.models import DeviceConfig
from core.radio import RadioModel


class LoRaWANDeviceClass(Enum):
    CLASS_A = "A"
    CLASS_B = "B"
    CLASS_C = "C"


class JoinState(Enum):
    NOT_JOINED = "not_joined"
    JOIN_REQUESTING = "join_requesting"
    JOINED = "joined"


class ActivationMode(Enum):
    OTAA = "otaa"
    ABP = "abp"


class PropagationEnvironment(Enum):
    FREE_SPACE = "free_space"
    URBAN = "urban"
    SUBURBAN = "suburban"
    RURAL = "rural"
    DENSE_URBAN = "dense_urban"
    INDOOR = "indoor"
    INDUSTRIAL = "industrial"


class BuildingMaterial(Enum):
    NONE = "none"
    WOOD = "wood"
    GLASS = "glass"
    CONCRETE = "concrete"
    REINFORCED_CONCRETE = "reinforced"
    BRICK = "brick"


class WeatherCondition(Enum):
    CLEAR = "clear"
    LIGHT_RAIN = "light_rain"
    MODERATE_RAIN = "moderate_rain"
    HEAVY_RAIN = "heavy_rain"
    EXTREME_RAIN = "extreme_rain"
    FOG = "fog"
    SNOW = "snow"


EU868_SUB_BANDS = {
    "g": {"freq_min": 863.0, "freq_max": 868.0, "duty_cycle": 0.01},
    "g1": {"freq_min": 868.0, "freq_max": 868.6, "duty_cycle": 0.01},
    "g2": {"freq_min": 868.7, "freq_max": 869.2, "duty_cycle": 0.001},
    "g3": {"freq_min": 869.4, "freq_max": 869.65, "duty_cycle": 0.10},
    "g4": {"freq_min": 869.7, "freq_max": 870.0, "duty_cycle": 0.01},
}


class LoRaPHY:
    """LoRa PHY helpers with Semtech-like thresholds and capture logic."""

    SNR_THRESHOLDS = {
        7: -7.5,
        8: -10.0,
        9: -12.5,
        10: -15.0,
        11: -17.5,
        12: -20.0,
    }

    DATA_RATES = {
        0: {"sf": 12, "bw": 125, "max_payload": 51},
        1: {"sf": 11, "bw": 125, "max_payload": 51},
        2: {"sf": 10, "bw": 125, "max_payload": 51},
        3: {"sf": 9, "bw": 125, "max_payload": 115},
        4: {"sf": 8, "bw": 125, "max_payload": 222},
        5: {"sf": 7, "bw": 125, "max_payload": 222},
        6: {"sf": 7, "bw": 250, "max_payload": 222},
    }

    SENSITIVITY_TABLE = {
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

    # Imperfect SF orthogonality rejection (dB). Higher means better rejection.
    INTER_SF_REJECTION_DB = {
        7: {7: 0.0, 8: -8.0, 9: -9.0, 10: -9.5, 11: -10.0, 12: -11.0},
        8: {7: -11.0, 8: 0.0, 9: -11.0, 10: -12.0, 11: -13.0, 12: -13.5},
        9: {7: -15.0, 8: -13.0, 9: 0.0, 10: -13.0, 11: -14.0, 12: -15.0},
        10: {7: -19.0, 8: -18.0, 9: -16.0, 10: 0.0, 11: -17.0, 12: -18.0},
        11: {7: -22.0, 8: -22.0, 9: -20.0, 10: -18.0, 11: 0.0, 12: -18.0},
        12: {7: -25.0, 8: -25.0, 9: -25.0, 10: -23.0, 11: -20.0, 12: 0.0},
    }

    CO_SF_CAPTURE_THRESHOLD_DB = 6.0

    @staticmethod
    def get_sensitivity(sf: int, bw_khz: float) -> float:
        return LoRaPHY.SENSITIVITY_TABLE.get((int(sf), int(bw_khz)), -137.0)

    @staticmethod
    def get_symbol_time_ms(sf: int, bw_khz: float) -> float:
        return (2 ** int(sf)) / (float(bw_khz) * 1000.0) * 1000.0

    @staticmethod
    def check_low_data_rate_optimize(sf: int, bw_khz: float) -> bool:
        return LoRaPHY.get_symbol_time_ms(sf, bw_khz) > 16.0

    @staticmethod
    def calculate_airtime(
        payload: int,
        sf: int,
        bw: float,
        cr: str = "4/5",
        preamble: int = 8,
        header: bool = True,
        crc: bool = True,
    ) -> float:
        return RadioModel.calculate_lora_airtime(
            payload_bytes=payload,
            spreading_factor=sf,
            bandwidth_khz=bw,
            coding_rate_str=cr,
            preamble_symbols=preamble,
            explicit_header=header,
            crc=crc,
        )

    @staticmethod
    def get_data_rate_index(sf: int, bw: float) -> int:
        for dr_idx, dr_info in LoRaPHY.DATA_RATES.items():
            if dr_info["sf"] == int(sf) and dr_info["bw"] == int(bw):
                return dr_idx
        return 5

    @staticmethod
    def get_data_rate(sf: int, bw_khz: float, cr: str = "4/5") -> float:
        # Approximate useful bitrate for LoRa (kbps).
        cr_num, cr_den = 4, 5
        if "/" in cr:
            parts = cr.split("/", 1)
            try:
                cr_num = int(parts[0])
                cr_den = int(parts[1])
            except ValueError:
                pass
        coding_eff = max(0.1, min(1.0, cr_num / max(cr_den, 1)))
        bit_rate_bps = (int(sf) * (float(bw_khz) * 1000.0) / (2 ** int(sf))) * coding_eff
        return bit_rate_bps / 1000.0

    @staticmethod
    def get_max_payload(dr_index: int) -> int:
        return LoRaPHY.DATA_RATES.get(dr_index, {}).get("max_payload", 51)

    @staticmethod
    def are_orthogonal(sf_a: int, sf_b: int) -> bool:
        return int(sf_a) != int(sf_b)

    @staticmethod
    def thermal_noise_floor_dbm(bw_khz: float, noise_figure_db: float = 6.0) -> float:
        # N = -174 dBm/Hz + 10*log10(BW_Hz) + NF
        bw_hz = max(1.0, float(bw_khz) * 1000.0)
        return -174.0 + 10.0 * math.log10(bw_hz) + float(noise_figure_db)

    @staticmethod
    def can_demodulate(rssi_dbm: float, snr_db: float, sf: int, bw_khz: float) -> bool:
        return (
            float(rssi_dbm) >= LoRaPHY.get_sensitivity(sf, bw_khz)
            and float(snr_db) >= LoRaPHY.SNR_THRESHOLDS.get(int(sf), -20.0)
        )

    @staticmethod
    def required_capture_sir_db(victim_sf: int, interferer_sf: int) -> float:
        if int(victim_sf) == int(interferer_sf):
            return LoRaPHY.CO_SF_CAPTURE_THRESHOLD_DB
        rej = LoRaPHY.INTER_SF_REJECTION_DB.get(int(victim_sf), {}).get(int(interferer_sf), -10.0)
        return max(1.0, abs(rej) / 2.0)


class RealisticPropagationModel:
    """Composite propagation model with deterministic and stochastic losses."""

    SHADOW_SIGMA: Dict[PropagationEnvironment, float] = {
        PropagationEnvironment.FREE_SPACE: 0.0,
        PropagationEnvironment.RURAL: 4.0,
        PropagationEnvironment.SUBURBAN: 6.0,
        PropagationEnvironment.URBAN: 8.0,
        PropagationEnvironment.DENSE_URBAN: 10.0,
        PropagationEnvironment.INDOOR: 7.0,
        PropagationEnvironment.INDUSTRIAL: 9.0,
    }

    BUILDING_LOSS: Dict[BuildingMaterial, Tuple[float, float]] = {
        BuildingMaterial.NONE: (0.0, 0.0),
        BuildingMaterial.WOOD: (4.0, 1.5),
        BuildingMaterial.GLASS: (2.5, 1.0),
        BuildingMaterial.BRICK: (10.0, 2.5),
        BuildingMaterial.CONCRETE: (13.0, 3.0),
        BuildingMaterial.REINFORCED_CONCRETE: (25.0, 5.0),
    }

    RAIN_ATTEN: Dict[WeatherCondition, float] = {
        WeatherCondition.CLEAR: 0.0,
        WeatherCondition.FOG: 0.0005,
        WeatherCondition.LIGHT_RAIN: 0.001,
        WeatherCondition.MODERATE_RAIN: 0.005,
        WeatherCondition.HEAVY_RAIN: 0.01,
        WeatherCondition.EXTREME_RAIN: 0.02,
        WeatherCondition.SNOW: 0.003,
    }

    FOLIAGE_DB_PER_M = 0.2

    def __init__(
        self,
        environment: PropagationEnvironment = PropagationEnvironment.URBAN,
        building_material: BuildingMaterial = BuildingMaterial.NONE,
        weather: WeatherCondition = WeatherCondition.CLEAR,
        foliage_depth_m: float = 0.0,
        seed: Optional[int] = None,
    ):
        self.environment = environment
        self.building_material = building_material
        self.weather = weather
        self.foliage_depth_m = max(0.0, float(foliage_depth_m))
        self.rng = random.Random(seed)
        self._shadow_cache: Dict[Tuple[str, str], float] = {}

    @staticmethod
    def free_space(distance_m: float, freq_mhz: float) -> float:
        if distance_m <= 0:
            return 0.0
        return 20.0 * math.log10(distance_m / 1000.0) + 20.0 * math.log10(freq_mhz) + 32.44

    @staticmethod
    def cost231_hata(dist_km: float, freq_mhz: float, hb_m: float, hm_m: float, metro: bool = False) -> float:
        f = max(150.0, min(freq_mhz, 2000.0))
        d = max(0.02, min(dist_km, 20.0))
        hb = max(30.0, min(hb_m, 200.0))
        hm = max(1.0, min(hm_m, 10.0))

        a_hm = (1.1 * math.log10(f) - 0.7) * hm - (1.56 * math.log10(f) - 0.8)
        if metro and f > 400:
            a_hm = 3.2 * (math.log10(11.75 * hm) ** 2) - 4.97

        c = 3.0 if metro else 0.0
        return 46.3 + 33.9 * math.log10(f) - 13.82 * math.log10(hb) - a_hm + (44.9 - 6.55 * math.log10(hb)) * math.log10(d) + c

    def calculate_path_loss(
        self,
        distance_m: float,
        freq_mhz: float = 868.0,
        tx_height_m: float = 30.0,
        rx_height_m: float = 1.5,
    ) -> float:
        if distance_m <= 0:
            return 0.0
        d_km = distance_m / 1000.0

        env = self.environment
        if env == PropagationEnvironment.FREE_SPACE:
            return self.free_space(distance_m, freq_mhz)
        if env in (PropagationEnvironment.URBAN, PropagationEnvironment.DENSE_URBAN):
            return self.cost231_hata(d_km, freq_mhz, tx_height_m, rx_height_m, metro=(env == PropagationEnvironment.DENSE_URBAN))
        if env == PropagationEnvironment.SUBURBAN:
            urban = self.cost231_hata(d_km, freq_mhz, tx_height_m, rx_height_m)
            return urban - (2.0 * (math.log10(freq_mhz / 28.0) ** 2) + 5.4)
        if env == PropagationEnvironment.RURAL:
            urban = self.cost231_hata(d_km, freq_mhz, tx_height_m, rx_height_m)
            return urban - (4.78 * (math.log10(freq_mhz) ** 2) - 18.33 * math.log10(freq_mhz) + 40.94)
        if env == PropagationEnvironment.INDOOR:
            if distance_m < 1.0:
                return 0.0
            return 20.0 * math.log10(freq_mhz) + 30.0 * math.log10(distance_m) + 15.0 - 28.0

        # Industrial fallback: log-distance with PLE 3.5
        d_ref = 1.0
        return self.free_space(d_ref, freq_mhz) + 35.0 * math.log10(distance_m / d_ref)

    def shadow_fading(self, tx_id: str = "", rx_id: str = "") -> float:
        sigma = self.SHADOW_SIGMA.get(self.environment, 6.0)
        if sigma == 0.0:
            return 0.0
        key = tuple(sorted((tx_id, rx_id)))
        if key not in self._shadow_cache:
            self._shadow_cache[key] = self.rng.gauss(0.0, sigma)
        return self._shadow_cache[key]

    def multipath_fading(self, is_los: bool = False, k_factor_db: float = 6.0) -> float:
        if is_los:
            k = 10.0 ** (k_factor_db / 10.0)
            sigma = 1.0 / math.sqrt(2.0 * (1.0 + k))
            nu = math.sqrt(k / (1.0 + k))
            x = self.rng.gauss(nu, sigma)
            y = self.rng.gauss(0.0, sigma)
        else:
            x = self.rng.gauss(0.0, 1.0 / math.sqrt(2.0))
            y = self.rng.gauss(0.0, 1.0 / math.sqrt(2.0))
        r = math.sqrt(x * x + y * y)
        return 20.0 * math.log10(max(r, 1e-12))

    def building_penetration(self) -> float:
        mean, std = self.BUILDING_LOSS.get(self.building_material, (0.0, 0.0))
        if std == 0.0:
            return mean
        return max(0.0, self.rng.gauss(mean, std))

    def foliage_loss(self) -> float:
        return max(0.0, self.FOLIAGE_DB_PER_M * self.foliage_depth_m)

    def rain_loss(self, distance_km: float) -> float:
        return self.RAIN_ATTEN.get(self.weather, 0.0) * max(0.0, float(distance_km))

    def total_loss(
        self,
        distance_m: float,
        freq_mhz: float = 868.0,
        tx_height_m: float = 30.0,
        rx_height_m: float = 1.5,
        tx_id: str = "",
        rx_id: str = "",
        is_los: bool = False,
        include_fading: bool = True,
    ) -> Dict[str, float]:
        path = self.calculate_path_loss(distance_m, freq_mhz, tx_height_m, rx_height_m)
        shadow = self.shadow_fading(tx_id, rx_id) if include_fading else 0.0
        multipath = self.multipath_fading(is_los) if include_fading else 0.0
        building = self.building_penetration()
        foliage = self.foliage_loss()
        rain = self.rain_loss(distance_m / 1000.0)

        total = max(0.0, path + shadow - multipath + building + foliage + rain)
        return {
            "path_loss_db": path,
            "shadow_fading_db": shadow,
            "multipath_fading_db": multipath,
            "building_loss_db": building,
            "foliage_loss_db": foliage,
            "rain_loss_db": rain,
            "total_loss_db": total,
        }


class DutyCycleManager:
    """EU868 duty-cycle engine with rolling 1-hour accounting."""

    WINDOW_MS = 3_600_000.0

    def __init__(self):
        self._log: Dict[str, List[Tuple[float, float]]] = defaultdict(list)

    @staticmethod
    def freq_to_sub_band(freq_mhz: float) -> Optional[str]:
        for name, sb in EU868_SUB_BANDS.items():
            if sb["freq_min"] <= float(freq_mhz) < sb["freq_max"]:
                return name
        if 869.4 <= float(freq_mhz) <= 869.65:
            return "g3"
        return None

    def _prune(self, sub_band: str, now_ms: float) -> None:
        cutoff = float(now_ms) - self.WINDOW_MS
        self._log[sub_band] = [entry for entry in self._log[sub_band] if entry[0] + entry[1] >= cutoff]

    def record_tx(self, freq_mhz: float, start_ms: float, airtime_ms: float) -> None:
        sub_band = self.freq_to_sub_band(freq_mhz)
        if not sub_band:
            return
        self._prune(sub_band, start_ms)
        self._log[sub_band].append((float(start_ms), max(0.0, float(airtime_ms))))

    def airtime_used_ms(self, freq_mhz: float, now_ms: float) -> float:
        sub_band = self.freq_to_sub_band(freq_mhz)
        if not sub_band:
            return 0.0
        self._prune(sub_band, now_ms)
        return sum(airtime for _, airtime in self._log[sub_band])

    def can_transmit(self, freq_mhz: float, now_ms: float, airtime_ms: float) -> bool:
        sub_band = self.freq_to_sub_band(freq_mhz)
        if not sub_band:
            return True
        self._prune(sub_band, now_ms)
        limit_ms = EU868_SUB_BANDS[sub_band]["duty_cycle"] * self.WINDOW_MS
        used_ms = sum(airtime for _, airtime in self._log[sub_band])
        return used_ms + max(0.0, float(airtime_ms)) <= limit_ms

    def next_allowed_time_ms(self, freq_mhz: float, now_ms: float, airtime_ms: float) -> float:
        sub_band = self.freq_to_sub_band(freq_mhz)
        if not sub_band:
            return float(now_ms)
        self._prune(sub_band, now_ms)
        entries = list(self._log[sub_band])
        limit_ms = EU868_SUB_BANDS[sub_band]["duty_cycle"] * self.WINDOW_MS
        projected = sum(airtime for _, airtime in entries) + max(0.0, float(airtime_ms))
        if projected <= limit_ms:
            return float(now_ms)

        # Find earliest expiry that allows the new transmission.
        rolling = sum(airtime for _, airtime in entries)
        for start, airtime in sorted(entries, key=lambda x: x[0] + x[1]):
            rolling -= airtime
            candidate = (start + airtime) + self.WINDOW_MS
            if rolling + max(0.0, float(airtime_ms)) <= limit_ms:
                return max(float(now_ms), candidate)
        return float(now_ms) + self.WINDOW_MS


@dataclass
class Transmission:
    tx_id: str
    start_ms: float
    end_ms: float
    freq_mhz: float
    sf: int
    rx_power_dbm: float


class CollisionEngine:
    """Evaluates overlap and capture in multi-transmission scenarios."""

    def __init__(self):
        self.active: Dict[str, Transmission] = {}

    @staticmethod
    def _overlap_ms(a: Transmission, b: Transmission) -> float:
        return max(0.0, min(a.end_ms, b.end_ms) - max(a.start_ms, b.start_ms))

    def add_transmission(self, tx: Transmission) -> None:
        self.active[tx.tx_id] = tx

    def remove_transmission(self, tx_id: str) -> None:
        self.active.pop(tx_id, None)

    def evaluate(self, target: Transmission, interferers: List[Transmission]) -> Dict[str, Any]:
        collided = False
        blockers: List[Dict[str, Any]] = []

        for itf in interferers:
            ov = self._overlap_ms(target, itf)
            if ov <= 0.0:
                continue

            same_channel = abs(target.freq_mhz - itf.freq_mhz) < 0.03
            if not same_channel:
                continue

            sir = target.rx_power_dbm - itf.rx_power_dbm
            threshold = LoRaPHY.required_capture_sir_db(target.sf, itf.sf)
            blocked = sir < threshold
            collided = collided or blocked

            blockers.append(
                {
                    "interferer_id": itf.tx_id,
                    "overlap_ms": ov,
                    "sir_db": sir,
                    "capture_threshold_db": threshold,
                    "blocked": blocked,
                }
            )

        return {"collided": collided, "details": blockers}


class LoRaWANMAC:
    """LoRaWAN Class A MAC with ADR, duty-cycle checks, and RX windows."""

    EU868_CHANNELS = [
        {"freq_mhz": 868.1, "min_dr": 0, "max_dr": 5, "duty_cycle": 1.0},
        {"freq_mhz": 868.3, "min_dr": 0, "max_dr": 5, "duty_cycle": 1.0},
        {"freq_mhz": 868.5, "min_dr": 0, "max_dr": 5, "duty_cycle": 1.0},
    ]

    EU868_EXTRA_CHANNELS = [
        {"freq_mhz": 867.1, "min_dr": 0, "max_dr": 5, "duty_cycle": 1.0},
        {"freq_mhz": 867.3, "min_dr": 0, "max_dr": 5, "duty_cycle": 1.0},
        {"freq_mhz": 867.5, "min_dr": 0, "max_dr": 5, "duty_cycle": 1.0},
        {"freq_mhz": 867.7, "min_dr": 0, "max_dr": 5, "duty_cycle": 1.0},
        {"freq_mhz": 867.9, "min_dr": 0, "max_dr": 5, "duty_cycle": 1.0},
    ]

    RX2_FREQ = 869.525
    RX2_DR = 0
    RECEIVE_DELAY1_MS = 1000
    RECEIVE_DELAY2_MS = 2000
    MAC_HEADER_BYTES = 13

    TX_POWER_TABLE = {
        0: 16,
        1: 14,
        2: 12,
        3: 10,
        4: 8,
        5: 6,
        6: 4,
        7: 2,
    }

    def __init__(self, device_config: DeviceConfig):
        self.config = device_config
        self.device_class = LoRaWANDeviceClass.CLASS_A
        self.activation_mode = ActivationMode.OTAA
        self.join_state = JoinState.NOT_JOINED

        self.frame_counter_up = 0
        self.frame_counter_down = 0

        self.adr_enabled = True
        self.adr_ack_cnt = 0
        self.adr_snr_history: List[float] = []

        self.current_dr = 5
        self.current_tx_power_index = 1
        self.channel_index = 0

        self.confirmed_uplinks = False
        self.retry_count = 0
        self.max_retries = 3

        self.clock_drift_ppm = random.choice([30.0, 2.0])
        self.channels = list(self.EU868_CHANNELS)
        self.duty_cycle = DutyCycleManager()

    def perform_otaa_join(self, now_ms: float = 0.0) -> Dict[str, Any]:
        self.join_state = JoinState.JOIN_REQUESTING
        dev_nonce = random.randint(1, 65535)
        # In this simulator implementation we complete join optimistically.
        self.join_state = JoinState.JOINED
        return {
            "accepted": True,
            "join_nonce": random.randint(1, 0xFFFFFF),
            "dev_nonce": dev_nonce,
            "rx1_delay_ms": self.RECEIVE_DELAY1_MS,
        }

    def get_tx_power_from_index(self, index: int) -> float:
        return float(self.TX_POWER_TABLE.get(int(index), 14))

    def select_channel(self) -> Dict[str, Any]:
        if not self.channels:
            self.channels = list(self.EU868_CHANNELS)
        channel = self.channels[self.channel_index % len(self.channels)]
        self.channel_index = (self.channel_index + 1) % len(self.channels)
        return channel

    def prepare_uplink(
        self,
        payload_bytes: int,
        confirmed: bool = False,
        now_ms: float = 0.0,
    ) -> Dict[str, Any]:
        channel = self.select_channel()

        dr_info = LoRaPHY.DATA_RATES.get(self.current_dr, {"sf": 7, "bw": 125})
        sf = dr_info["sf"]
        bw = dr_info["bw"]
        total_bytes = int(payload_bytes) + self.MAC_HEADER_BYTES

        airtime = LoRaPHY.calculate_airtime(
            payload=total_bytes,
            sf=sf,
            bw=bw,
            cr=self.config.coding_rate,
        )

        available_at = self.duty_cycle.next_allowed_time_ms(channel["freq_mhz"], now_ms, airtime)
        duty_blocked = available_at > float(now_ms)

        self.frame_counter_up += 1
        tx_power = self.get_tx_power_from_index(self.current_tx_power_index)

        if not duty_blocked:
            self.duty_cycle.record_tx(channel["freq_mhz"], now_ms, airtime)

        return {
            "frequency_mhz": channel["freq_mhz"],
            "sf": sf,
            "bw_khz": float(bw),
            "tx_power_dbm": float(tx_power),
            "payload_total_bytes": total_bytes,
            "app_payload_bytes": int(payload_bytes),
            "airtime_ms": float(airtime),
            "frame_counter": self.frame_counter_up,
            "confirmed": bool(confirmed),
            "channel_index": self.channel_index,
            "data_rate": self.current_dr,
            "duty_cycle_blocked": duty_blocked,
            "next_allowed_time_ms": float(available_at),
            "ldro_required": LoRaPHY.check_low_data_rate_optimize(sf, bw),
        }

    def _rx_guard_time_ms(self) -> float:
        # Convert ppm drift to opening guard.
        base = self.RECEIVE_DELAY2_MS
        drift = base * (self.clock_drift_ppm / 1_000_000.0)
        return max(2.0, drift * 2.0)

    def process_rx1_window(self, tx_end_time_ms: float) -> Dict[str, Any]:
        dr_info = LoRaPHY.DATA_RATES.get(self.current_dr, {"sf": 7, "bw": 125})
        sf = dr_info["sf"]
        bw = dr_info["bw"]
        symbol_time = LoRaPHY.get_symbol_time_ms(sf, bw)
        guard = self._rx_guard_time_ms()
        channel = self.channels[(self.channel_index - 1) % len(self.channels)]

        return {
            "open_time_ms": float(tx_end_time_ms) + self.RECEIVE_DELAY1_MS,
            "duration_ms": max(symbol_time, 1.0) + guard,
            "frequency_mhz": channel["freq_mhz"],
            "sf": sf,
            "bw_khz": float(bw),
            "data_rate": self.current_dr,
            "window": "RX1",
            "guard_ms": guard,
        }

    def process_rx2_window(self, tx_end_time_ms: float) -> Dict[str, Any]:
        dr_info = LoRaPHY.DATA_RATES.get(self.RX2_DR, {"sf": 12, "bw": 125})
        sf = dr_info["sf"]
        bw = dr_info["bw"]
        symbol_time = LoRaPHY.get_symbol_time_ms(sf, bw)
        guard = self._rx_guard_time_ms()

        return {
            "open_time_ms": float(tx_end_time_ms) + self.RECEIVE_DELAY2_MS,
            "duration_ms": max(symbol_time, 1.0) + guard,
            "frequency_mhz": self.RX2_FREQ,
            "sf": sf,
            "bw_khz": float(bw),
            "data_rate": self.RX2_DR,
            "window": "RX2",
            "guard_ms": guard,
        }

    def run_adr(self, last_snr_db: float) -> Optional[Dict[str, Any]]:
        if not self.adr_enabled:
            return None

        self.adr_snr_history.append(float(last_snr_db))
        if len(self.adr_snr_history) > 20:
            self.adr_snr_history = self.adr_snr_history[-20:]
        if len(self.adr_snr_history) < 20:
            return None

        snr_max = max(self.adr_snr_history)
        current_sf = LoRaPHY.DATA_RATES.get(self.current_dr, {"sf": 7})["sf"]
        snr_required = LoRaPHY.SNR_THRESHOLDS.get(current_sf, -7.5)
        snr_margin = snr_max - snr_required - 10.0
        nstep = int(snr_margin / 3.0)

        old_dr = self.current_dr
        old_power = self.current_tx_power_index

        if nstep > 0:
            while nstep > 0 and self.current_dr < 5:
                self.current_dr += 1
                nstep -= 1
            while nstep > 0 and self.current_tx_power_index < 7:
                self.current_tx_power_index += 1
                nstep -= 1
        elif nstep < 0:
            while nstep < 0 and self.current_tx_power_index > 0:
                self.current_tx_power_index -= 1
                nstep += 1

        if self.current_dr == old_dr and self.current_tx_power_index == old_power:
            return None

        new_dr_info = LoRaPHY.DATA_RATES.get(self.current_dr, {"sf": 7, "bw": 125})
        return {
            "new_dr": self.current_dr,
            "new_sf": new_dr_info["sf"],
            "new_bw": new_dr_info["bw"],
            "new_tx_power_dbm": self.get_tx_power_from_index(self.current_tx_power_index),
            "old_dr": old_dr,
            "old_tx_power_index": old_power,
            "snr_max": snr_max,
            "snr_margin": snr_margin,
        }

    def get_energy_profile_for_cycle(self) -> Dict[str, Any]:
        dr_info = LoRaPHY.DATA_RATES.get(self.current_dr, {"sf": 7, "bw": 125})
        sf = dr_info["sf"]
        bw = dr_info["bw"]

        tx_airtime = LoRaPHY.calculate_airtime(payload=20 + self.MAC_HEADER_BYTES, sf=sf, bw=bw)
        rx1_listen = LoRaPHY.get_symbol_time_ms(sf, bw)
        rx2_listen = LoRaPHY.get_symbol_time_ms(12, 125)

        idle_tx_rx1 = self.RECEIVE_DELAY1_MS
        idle_rx1_rx2 = self.RECEIVE_DELAY2_MS - self.RECEIVE_DELAY1_MS - rx1_listen

        total_active = tx_airtime + idle_tx_rx1 + rx1_listen + idle_rx1_rx2 + rx2_listen
        total_cycle = max(1.0, self.config.packet_interval_sec * 1000.0)

        return {
            "tx_airtime_ms": tx_airtime,
            "rx1_listen_ms": rx1_listen,
            "rx2_listen_ms": rx2_listen,
            "idle_between_ms": idle_tx_rx1 + idle_rx1_rx2,
            "total_active_ms": total_active,
            "total_cycle_ms": total_cycle,
            "sleep_ms": max(0.0, total_cycle - total_active),
            "duty_cycle_percent": (tx_airtime / total_cycle) * 100.0,
        }


@dataclass
class DeviceSession:
    device_id: str = ""
    dev_addr: str = ""
    frame_counter_up: int = 0
    frame_counter_down: int = 0
    adr_snr_history: List[float] = field(default_factory=list)
    current_dr: int = 5
    current_tx_power_index: int = 1
    last_seen_ms: float = 0.0
    uplink_count: int = 0
    used_dev_nonces: set = field(default_factory=set)


class LoRaWANNetworkServer:
    """Network server with basic dedup, ADR generation, and downlink queueing."""

    DEDUP_WINDOW_MS = 200.0

    def __init__(self):
        self.registered_devices: Dict[str, DeviceSession] = {}
        self.downlink_queue: Dict[str, List[Dict[str, Any]]] = {}
        self._recent_uplinks: Dict[str, Dict[str, Any]] = {}

    def _dedup_key(self, device_id: str, frame_counter: int, payload: bytes) -> str:
        digest = hashlib.sha1(payload).hexdigest()
        return f"{device_id}:{frame_counter}:{digest}"

    def register_device(self, device_id: str, dev_addr: str = "") -> DeviceSession:
        if not dev_addr:
            dev_addr = device_id[:8]
        session = DeviceSession(device_id=device_id, dev_addr=dev_addr)
        self.registered_devices[device_id] = session
        self.downlink_queue.setdefault(device_id, [])
        return session

    def process_uplink(
        self,
        device_id: str,
        frame_counter: int,
        snr_db: float,
        timestamp_ms: float,
        gateway_id: str = "gw-default",
        payload: bytes = b"",
    ) -> Optional[Dict[str, Any]]:
        session = self.registered_devices.get(device_id)
        if not session:
            session = self.register_device(device_id)

        dedup_key = self._dedup_key(device_id, frame_counter, payload)
        seen = self._recent_uplinks.get(dedup_key)
        if seen and (float(timestamp_ms) - seen["time_ms"]) <= self.DEDUP_WINDOW_MS:
            if float(snr_db) > seen["snr_db"]:
                seen["snr_db"] = float(snr_db)
                seen["gateway_id"] = gateway_id
            return {"type": "deduplicated", "gateway_id": seen["gateway_id"], "snr_db": seen["snr_db"]}
        self._recent_uplinks[dedup_key] = {"time_ms": float(timestamp_ms), "gateway_id": gateway_id, "snr_db": float(snr_db)}

        if int(frame_counter) <= int(session.frame_counter_up):
            if int(frame_counter) == 0 and session.frame_counter_up > 0:
                pass
            else:
                return {
                    "error": "frame_counter_replay",
                    "received": int(frame_counter),
                    "expected_min": int(session.frame_counter_up) + 1,
                }

        session.frame_counter_up = int(frame_counter)
        session.last_seen_ms = float(timestamp_ms)
        session.uplink_count += 1

        session.adr_snr_history.append(float(snr_db))
        if len(session.adr_snr_history) > 20:
            session.adr_snr_history = session.adr_snr_history[-20:]

        if self.downlink_queue.get(device_id):
            downlink = self.downlink_queue[device_id].pop(0)
            session.frame_counter_down += 1
            downlink["frame_counter_down"] = session.frame_counter_down
            return downlink

        adr_cmd = self.get_adr_command(device_id)
        if adr_cmd:
            session.frame_counter_down += 1
            return {
                "type": "adr_command",
                "frame_counter_down": session.frame_counter_down,
                "mac_commands": [adr_cmd],
                "via_gateway": gateway_id,
            }

        return None

    def queue_downlink(
        self,
        device_id: str,
        payload: bytes = b"",
        confirmed: bool = False,
        mac_commands: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        self.downlink_queue.setdefault(device_id, []).append(
            {
                "type": "downlink",
                "payload": payload,
                "payload_size": len(payload),
                "confirmed": bool(confirmed),
                "mac_commands": mac_commands or [],
                "rx_preference": "RX1",
            }
        )

    def get_adr_command(self, device_id: str) -> Optional[Dict[str, Any]]:
        session = self.registered_devices.get(device_id)
        if not session or len(session.adr_snr_history) < 20:
            return None

        snr_max = max(session.adr_snr_history)
        current_sf = LoRaPHY.DATA_RATES.get(session.current_dr, {"sf": 7})["sf"]
        snr_required = LoRaPHY.SNR_THRESHOLDS.get(current_sf, -7.5)
        margin = snr_max - snr_required - 10.0
        nstep = int(margin / 3.0)

        new_dr = session.current_dr
        new_power = session.current_tx_power_index

        if nstep > 0:
            while nstep > 0 and new_dr < 5:
                new_dr += 1
                nstep -= 1
            while nstep > 0 and new_power < 7:
                new_power += 1
                nstep -= 1
        elif nstep < 0:
            while nstep < 0 and new_power > 0:
                new_power -= 1
                nstep += 1

        if new_dr == session.current_dr and new_power == session.current_tx_power_index:
            return None

        session.current_dr = new_dr
        session.current_tx_power_index = new_power
        return {
            "command": "LinkADRReq",
            "data_rate": new_dr,
            "tx_power_index": new_power,
            "channel_mask": 0x07,
            "nb_trans": 1,
        }

    def get_device_stats(self, device_id: str) -> Optional[Dict[str, Any]]:
        session = self.registered_devices.get(device_id)
        if not session:
            return None
        avg_snr = sum(session.adr_snr_history) / len(session.adr_snr_history) if session.adr_snr_history else 0.0
        return {
            "device_id": session.device_id,
            "dev_addr": session.dev_addr,
            "uplink_count": session.uplink_count,
            "frame_counter_up": session.frame_counter_up,
            "frame_counter_down": session.frame_counter_down,
            "current_dr": session.current_dr,
            "current_sf": LoRaPHY.DATA_RATES.get(session.current_dr, {"sf": 7})["sf"],
            "current_tx_power_dbm": LoRaWANMAC.TX_POWER_TABLE.get(session.current_tx_power_index, 14),
            "last_seen_ms": session.last_seen_ms,
            "snr_history_count": len(session.adr_snr_history),
            "avg_snr": avg_snr,
        }


if __name__ == "__main__":
    print("=" * 60)
    print("LPSim LoRaWAN Protocol Stack - Validation Tests")
    print("=" * 60)

    dev = DeviceConfig(name="LoRaWAN Device")
    dev.apply_profile("SX1276 (LoRa)")
    dev.packet_interval_sec = 60.0

    mac = LoRaWANMAC(dev)
    uplink = mac.prepare_uplink(payload_bytes=20, confirmed=False)
    print(f"DR{uplink['data_rate']} SF{uplink['sf']} airtime={uplink['airtime_ms']:.2f}ms")

    rx1 = mac.process_rx1_window(10000.0)
    rx2 = mac.process_rx2_window(10000.0)
    assert rx1["open_time_ms"] == 11000.0
    assert rx2["open_time_ms"] == 12000.0

    ns = LoRaWANNetworkServer()
    ns.register_device("dev01", "AABBCCDD")
    for i in range(1, 24):
        ns.process_uplink("dev01", i, snr_db=18.0, timestamp_ms=i * 1000.0)
    stats = ns.get_device_stats("dev01")
    print(f"Uplinks={stats['uplink_count']} avg_snr={stats['avg_snr']:.1f}")

    print("All local LoRaWAN checks passed")
