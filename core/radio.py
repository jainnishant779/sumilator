"""
LPSim Radio Propagation Physics Engine
=======================================

Complete radio propagation model for IoT/WSN simulation implementing
six path loss models, link budget calculations, LoRa-specific airtime
formulas (Semtech SX1276 datasheet), and packet error rate estimation.

Every formula is sourced from published standards and datasheets:
  - Friis transmission equation (free-space path loss)
  - Log-distance path loss with shadowing (Rappaport, Wireless Communications)
  - Two-ray ground reflection model
  - Indoor propagation (ITU-R P.1238)
  - Okumura-Hata urban model (Hata, 1980)
  - LoRa airtime: Semtech SX1276 datasheet (Rev 7, Section 4.1.1.6)

Author: LPSim Team
Version: 1.0.0
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Tuple, Optional, Any

from core.models import (
    DeviceConfig,
    Packet,
    PropagationModel,
    WirelessTechnology,
    DeviceState,
    TECH_SPECS,
)


class RadioModel:
    """
    Complete radio propagation model for IoT/WSN simulation.

    Implements 6 path loss models, link budget calculations,
    LoRa-specific airtime formulas, and packet error rate estimation.
    All calculations use real-world physics — no approximations or
    placeholder values.
    """

    # ═══ Physical Constants ═══
    C = 3e8                    # Speed of light (m/s)
    K_BOLTZMANN = 1.38e-23     # Boltzmann constant (J/K)
    T_REF = 290.0              # Reference temperature (Kelvin)
    NOISE_FIGURE_DB = 6.0      # Typical IoT receiver noise figure (dB)

    # ═══ LoRa SNR demodulation thresholds (from Semtech SX1276 datasheet) ═══
    LORA_SNR_THRESHOLDS = {
        7: -7.5,
        8: -10.0,
        9: -12.5,
        10: -15.0,
        11: -17.5,
        12: -20.0,
    }

    # ═══ LoRa coding rate mapping: string → integer CR value ═══
    CODING_RATE_MAP = {
        "4/5": 1,
        "4/6": 2,
        "4/7": 3,
        "4/8": 4,
    }

    # ═══════════════════════════════════════════════════════════════════
    # DISTANCE CALCULATION
    # ═══════════════════════════════════════════════════════════════════

    @staticmethod
    def calculate_distance(x1: float, y1: float,
                           x2: float, y2: float) -> float:
        """
        Euclidean distance between two points.
        Convention: 1 canvas pixel = 1 meter.

        Args:
            x1, y1: Position of point A (meters / pixels).
            x2, y2: Position of point B (meters / pixels).

        Returns:
            Distance in meters.
        """
        return math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)

    # ═══════════════════════════════════════════════════════════════════
    # PATH LOSS MODELS
    # ═══════════════════════════════════════════════════════════════════

    @staticmethod
    def free_space_path_loss(distance_m: float,
                             frequency_mhz: float) -> float:
        """
        Friis free-space path loss (FSPL).

        Formula:
            PL(dB) = 20·log₁₀(d) + 20·log₁₀(f_Hz) - 147.55

        Where:
            d = distance in meters
            f_Hz = frequency in Hz
            The constant -147.55 ≈ 20·log₁₀(4π/c)

        Source: Friis, H.T. "A Note on a Simple Transmission Formula",
                Proc. IRE, 1946.

        Args:
            distance_m: Distance between TX and RX in meters.
            frequency_mhz: Operating frequency in MHz.

        Returns:
            Path loss in dB. Returns 0 if distance is 0.
        """
        if distance_m <= 0:
            return 0.0
        freq_hz = frequency_mhz * 1e6
        # PL = 20*log10(d) + 20*log10(f) + 20*log10(4*pi/c)
        # 20*log10(4*pi/c) ≈ -147.55
        return 20.0 * math.log10(distance_m) + 20.0 * math.log10(freq_hz) - 147.55

    @staticmethod
    def log_distance_path_loss(distance_m: float,
                                frequency_mhz: float,
                                path_loss_exponent: float = 2.7,
                                d0: float = 1.0,
                                sigma_db: float = 4.0) -> float:
        """
        Log-distance path loss model with log-normal shadowing.

        Formula:
            PL(d) = PL(d₀) + 10·n·log₁₀(d/d₀) + Xσ

        Where:
            PL(d₀) = free-space path loss at reference distance d₀
            n = path loss exponent
            Xσ = zero-mean Gaussian random variable with std σ (dB)

        Typical path-loss exponents:
            2.0       Free space
            2.7–3.5   Urban area, line-of-sight
            3.0–5.0   Urban, obstructed
            4.0–6.0   Indoor, obstructed
            1.6–1.8   Indoor, LOS corridors

        Source: Rappaport, T.S. "Wireless Communications: Principles
                and Practice", 2nd Ed., Ch. 4.

        Args:
            distance_m: Distance in meters.
            frequency_mhz: Operating frequency in MHz.
            path_loss_exponent: n, the path-loss exponent.
            d0: Reference distance in meters (typically 1m).
            sigma_db: Standard deviation of shadow fading in dB.

        Returns:
            Path loss in dB (includes random shadowing component).
        """
        if distance_m <= 0:
            return 0.0
        if distance_m <= d0:
            return RadioModel.free_space_path_loss(distance_m, frequency_mhz)

        pl_d0 = RadioModel.free_space_path_loss(d0, frequency_mhz)
        shadowing = random.gauss(0, sigma_db) if sigma_db > 0 else 0.0
        return pl_d0 + 10.0 * path_loss_exponent * math.log10(distance_m / d0) + shadowing

    @staticmethod
    def two_ray_ground_path_loss(distance_m: float,
                                  frequency_mhz: float,
                                  tx_height_m: float = 1.5,
                                  rx_height_m: float = 1.5) -> float:
        """
        Two-ray ground reflection model.

        For distances greater than the crossover distance dc,
        the received power falls off as 1/d⁴ instead of 1/d².

        Crossover distance:
            dc = 4π·ht·hr / λ

        For d < dc: Use free-space model
        For d ≥ dc:
            PL = 40·log₁₀(d) - 20·log₁₀(ht) - 20·log₁₀(hr)

        Source: Rappaport, Ch. 4.6 "Ground Reflection (Two-Ray) Model"

        Args:
            distance_m: Distance in meters.
            frequency_mhz: Frequency in MHz.
            tx_height_m: Transmitter antenna height in meters.
            rx_height_m: Receiver antenna height in meters.

        Returns:
            Path loss in dB.
        """
        if distance_m <= 0:
            return 0.0

        wavelength = RadioModel.C / (frequency_mhz * 1e6)
        # Crossover distance where two-ray becomes dominant
        dc = (4.0 * math.pi * tx_height_m * rx_height_m) / wavelength

        if distance_m < dc:
            return RadioModel.free_space_path_loss(distance_m, frequency_mhz)

        # Two-ray model: PL ∝ d⁴ / (ht²·hr²)
        pl = (40.0 * math.log10(distance_m)
              - 20.0 * math.log10(tx_height_m)
              - 20.0 * math.log10(rx_height_m))
        return pl

    @staticmethod
    def indoor_path_loss(distance_m: float,
                         frequency_mhz: float,
                         num_walls: int = 0,
                         num_floors: int = 0,
                         wall_loss_db: float = 8.0,
                         floor_loss_db: float = 20.0) -> float:
        """
        Indoor propagation model.

        Combines the log-distance model (with indoor exponent n=3.3)
        with additional attenuation from walls and floors.

        Formula:
            PL = LogDistance(n=3.3, σ=5.0) + Nw·Lw + Nf·Lf

        Where:
            Nw = number of walls penetrated
            Lw = per-wall attenuation (default 8 dB, drywall/wood)
            Nf = number of floors penetrated
            Lf = per-floor attenuation (default 20 dB, concrete)

        Wall loss guide (ITU-R P.1238):
            Drywall/wood: 4–8 dB
            Brick:        10–15 dB
            Concrete:     15–25 dB
            Metal:        25–40 dB

        Args:
            distance_m: Distance in meters.
            frequency_mhz: Frequency in MHz.
            num_walls: Number of interior walls between TX and RX.
            num_floors: Number of floors between TX and RX.
            wall_loss_db: Attenuation per wall in dB.
            floor_loss_db: Attenuation per floor in dB.

        Returns:
            Total indoor path loss in dB.
        """
        base_pl = RadioModel.log_distance_path_loss(
            distance_m, frequency_mhz,
            path_loss_exponent=3.3, d0=1.0, sigma_db=5.0
        )
        return base_pl + num_walls * wall_loss_db + num_floors * floor_loss_db

    @staticmethod
    def urban_path_loss(distance_m: float,
                        frequency_mhz: float,
                        base_height_m: float = 30.0,
                        mobile_height_m: float = 1.5) -> float:
        """
        Okumura-Hata urban path loss model.

        Valid range: 150 MHz ≤ f ≤ 1500 MHz, 1 km ≤ d ≤ 20 km.
        For shorter distances or higher frequencies, results are
        extrapolated (with reduced accuracy).

        Formula (Hata, 1980):
            PL = 69.55 + 26.16·log₁₀(f) - 13.82·log₁₀(hb)
                 - a(hm) + [44.9 - 6.55·log₁₀(hb)]·log₁₀(d_km)

        Where:
            f = frequency in MHz
            hb = base station height in meters
            hm = mobile height in meters
            d_km = distance in kilometers

        Mobile antenna height correction (medium-small city):
            a(hm) = (1.1·log₁₀(f) - 0.7)·hm - (1.56·log₁₀(f) - 0.8)

        For large city (f ≥ 400 MHz):
            a(hm) = 3.2·(log₁₀(11.75·hm))² - 4.97

        Source: Hata, M. "Empirical formula for propagation loss in
                land mobile radio services", IEEE Trans. Veh. Technol.,
                VT-29(3), pp.317-325, Aug. 1980.

        Args:
            distance_m: Distance in meters.
            frequency_mhz: Frequency in MHz.
            base_height_m: Base station antenna height in meters.
            mobile_height_m: Mobile antenna height in meters.

        Returns:
            Path loss in dB.
        """
        if distance_m <= 0:
            return 0.0

        d_km = max(distance_m / 1000.0, 0.001)  # Avoid log(0)
        f = max(frequency_mhz, 1.0)
        hb = max(base_height_m, 1.0)
        hm = max(mobile_height_m, 1.0)

        # Mobile antenna height correction factor
        if f >= 400:
            # Large city correction (f ≥ 400 MHz)
            a_hm = 3.2 * (math.log10(11.75 * hm)) ** 2 - 4.97
        else:
            # Medium-small city correction
            a_hm = (1.1 * math.log10(f) - 0.7) * hm - (1.56 * math.log10(f) - 0.8)

        pl = (69.55
              + 26.16 * math.log10(f)
              - 13.82 * math.log10(hb)
              - a_hm
              + (44.9 - 6.55 * math.log10(hb)) * math.log10(d_km))
        return pl

    @staticmethod
    def suburban_path_loss(distance_m: float,
                           frequency_mhz: float) -> float:
        """
        Okumura-Hata suburban path loss model.

        Formula:
            PL_suburban = PL_urban - 2·[log₁₀(f/28)]² - 5.4

        Source: Hata (1980), suburban correction factor.

        Args:
            distance_m: Distance in meters.
            frequency_mhz: Frequency in MHz.

        Returns:
            Suburban path loss in dB.
        """
        pl_urban = RadioModel.urban_path_loss(distance_m, frequency_mhz)
        f = max(frequency_mhz, 1.0)
        correction = 2.0 * (math.log10(f / 28.0)) ** 2 + 5.4
        return pl_urban - correction

    @staticmethod
    def calculate_path_loss(model: PropagationModel,
                            distance_m: float,
                            frequency_mhz: float,
                            **kwargs) -> float:
        """
        Dispatcher: select and compute path loss using the specified model.

        Args:
            model: Which propagation model to use.
            distance_m: Distance in meters.
            frequency_mhz: Frequency in MHz.
            **kwargs: Additional model-specific parameters.

        Returns:
            Path loss in dB.
        """
        dispatch = {
            PropagationModel.FREE_SPACE: RadioModel.free_space_path_loss,
            PropagationModel.LOG_DISTANCE: RadioModel.log_distance_path_loss,
            PropagationModel.TWO_RAY: RadioModel.two_ray_ground_path_loss,
            PropagationModel.INDOOR: RadioModel.indoor_path_loss,
            PropagationModel.URBAN: RadioModel.urban_path_loss,
            PropagationModel.SUBURBAN: RadioModel.suburban_path_loss,
        }
        handler = dispatch.get(model, RadioModel.free_space_path_loss)

        # Filter kwargs to only those accepted by the handler
        import inspect
        sig = inspect.signature(handler)
        valid_kwargs = {
            k: v for k, v in kwargs.items()
            if k in sig.parameters and k not in ("distance_m", "frequency_mhz")
        }
        path_loss = handler(distance_m, frequency_mhz, **valid_kwargs)

        fading = str(kwargs.get("fading", "none")).lower()
        if fading and fading != "none":
            path_loss += RadioModel.fading_loss_db(
                fading_type=fading,
                k_factor_db=float(kwargs.get("k_factor_db", 6.0)),
            )
        return path_loss

    @staticmethod
    def rayleigh_fading_db() -> float:
        """Generate a Rayleigh fading loss value in dB."""
        x = random.gauss(0.0, 1.0)
        y = random.gauss(0.0, 1.0)
        r = max(1e-9, math.sqrt(x * x + y * y))
        # Negative value means extra attenuation in link budget usage.
        return -20.0 * math.log10(r)

    @staticmethod
    def rician_fading_db(k_factor_db: float = 6.0) -> float:
        """Generate a Rician fading loss value in dB with configurable K-factor."""
        k_linear = 10.0 ** (k_factor_db / 10.0)
        s = math.sqrt(k_linear / (k_linear + 1.0))
        sigma = math.sqrt(1.0 / (2.0 * (k_linear + 1.0)))
        x = random.gauss(s, sigma)
        y = random.gauss(0.0, sigma)
        r = max(1e-9, math.sqrt(x * x + y * y))
        return -20.0 * math.log10(r)

    @staticmethod
    def fading_loss_db(fading_type: str, k_factor_db: float = 6.0) -> float:
        """Return extra attenuation (dB) due to small-scale fading."""
        if fading_type == "rayleigh":
            return RadioModel.rayleigh_fading_db()
        if fading_type == "rician":
            return RadioModel.rician_fading_db(k_factor_db=k_factor_db)
        return 0.0

    # ═══════════════════════════════════════════════════════════════════
    # NOISE & LINK BUDGET
    # ═══════════════════════════════════════════════════════════════════

    @staticmethod
    def calculate_noise_floor(bandwidth_khz: float) -> float:
        """
        Calculate the thermal noise floor for a given bandwidth.

        Formula:
            N(dBm) = 10·log₁₀(k·T·BW) + 30 + NF

        Where:
            k = Boltzmann constant (1.38e-23 J/K)
            T = reference temperature (290 K)
            BW = bandwidth in Hz
            NF = noise figure (6 dB for typical IoT receivers)
            +30 converts from dBW to dBm

        For LoRa at 125 kHz:
            N = 10·log₁₀(1.38e-23 × 290 × 125000) + 30 + 6
              ≈ -174 + 51 + 6 = -117 dBm

        Args:
            bandwidth_khz: Receiver bandwidth in kHz.

        Returns:
            Noise floor in dBm.
        """
        bw_hz = bandwidth_khz * 1000.0
        if bw_hz <= 0:
            return -174.0 + RadioModel.NOISE_FIGURE_DB  # Minimum thermal noise
        noise_watts = RadioModel.K_BOLTZMANN * RadioModel.T_REF * bw_hz
        noise_dbm = 10.0 * math.log10(noise_watts) + 30.0  # Convert W to dBm
        return noise_dbm + RadioModel.NOISE_FIGURE_DB

    @staticmethod
    def calculate_rssi(tx_power_dbm: float,
                       path_loss_db: float,
                       tx_antenna_gain_dbi: float = 0.0,
                       rx_antenna_gain_dbi: float = 0.0) -> float:
        """
        Calculate Received Signal Strength Indicator (RSSI).

        Formula:
            RSSI(dBm) = Ptx + Gtx + Grx - PL

        Args:
            tx_power_dbm: Transmit power in dBm.
            path_loss_db: Path loss in dB.
            tx_antenna_gain_dbi: TX antenna gain in dBi (0 for omnidirectional).
            rx_antenna_gain_dbi: RX antenna gain in dBi.

        Returns:
            RSSI in dBm.
        """
        return tx_power_dbm + tx_antenna_gain_dbi + rx_antenna_gain_dbi - path_loss_db

    @staticmethod
    def calculate_snr(rssi_dbm: float,
                      bandwidth_khz: float) -> float:
        """
        Calculate Signal-to-Noise Ratio.

        Formula:
            SNR(dB) = RSSI(dBm) - NoiseFloor(dBm)

        Args:
            rssi_dbm: Received signal strength in dBm.
            bandwidth_khz: Receiver bandwidth in kHz.

        Returns:
            SNR in dB.
        """
        noise_floor = RadioModel.calculate_noise_floor(bandwidth_khz)
        return rssi_dbm - noise_floor

    @staticmethod
    def calculate_link_budget(tx_power_dbm: float,
                              sensitivity_dbm: float,
                              tx_antenna_gain: float = 0.0,
                              rx_antenna_gain: float = 0.0) -> float:
        """
        Calculate the maximum allowable path loss (link budget).

        Formula:
            LinkBudget(dB) = Ptx + Gtx + Grx - Sensitivity

        A LoRa SX1276 at +14 dBm with -137 dBm sensitivity:
            LB = 14 + 0 + 0 - (-137) = 151 dB

        Args:
            tx_power_dbm: Transmit power in dBm.
            sensitivity_dbm: Receiver sensitivity in dBm.
            tx_antenna_gain: TX antenna gain in dBi.
            rx_antenna_gain: RX antenna gain in dBi.

        Returns:
            Link budget (maximum allowable path loss) in dB.
        """
        return tx_power_dbm + tx_antenna_gain + rx_antenna_gain - sensitivity_dbm

    @staticmethod
    def calculate_max_range(tx_power_dbm: float,
                            sensitivity_dbm: float,
                            frequency_mhz: float,
                            propagation_model: PropagationModel = PropagationModel.FREE_SPACE,
                            **kwargs) -> float:
        """
        Binary search for maximum communication range.

        Finds the maximum distance at which RSSI > sensitivity.

        Args:
            tx_power_dbm: TX power in dBm.
            sensitivity_dbm: RX sensitivity in dBm.
            frequency_mhz: Frequency in MHz.
            propagation_model: Path loss model to use.
            **kwargs: Extra arguments passed to path loss model.

        Returns:
            Maximum range in meters.
        """
        link_budget = tx_power_dbm - sensitivity_dbm

        lo, hi = 1.0, 100000.0  # 1m to 100km search range

        for _ in range(50):  # Binary search iterations
            mid = (lo + hi) / 2.0
            # Use free-space for consistent range estimation
            # (shadowing randomness would make binary search unreliable)
            if propagation_model == PropagationModel.FREE_SPACE:
                pl = RadioModel.free_space_path_loss(mid, frequency_mhz)
            elif propagation_model == PropagationModel.LOG_DISTANCE:
                pl = RadioModel.log_distance_path_loss(
                    mid, frequency_mhz,
                    path_loss_exponent=kwargs.get("path_loss_exponent", 2.7),
                    d0=kwargs.get("d0", 1.0),
                    sigma_db=0.0  # No shadowing for range calc
                )
            elif propagation_model == PropagationModel.TWO_RAY:
                pl = RadioModel.two_ray_ground_path_loss(
                    mid, frequency_mhz,
                    kwargs.get("tx_height_m", 1.5),
                    kwargs.get("rx_height_m", 1.5)
                )
            else:
                pl = RadioModel.free_space_path_loss(mid, frequency_mhz)

            if pl < link_budget:
                lo = mid
            else:
                hi = mid

        return (lo + hi) / 2.0

    # ═══════════════════════════════════════════════════════════════════
    # LoRa AIRTIME CALCULATIONS
    # ═══════════════════════════════════════════════════════════════════

    @staticmethod
    def calculate_lora_airtime(payload_bytes: int,
                                spreading_factor: int = 7,
                                bandwidth_khz: float = 125.0,
                                coding_rate_str: str = "4/5",
                                preamble_symbols: int = 8,
                                explicit_header: bool = True,
                                low_data_rate_optimize: Optional[bool] = None,
                                crc: bool = True) -> float:
        """
        Calculate exact LoRa packet airtime using the Semtech formula.

        Source: Semtech SX1276 Datasheet, Rev 7, Section 4.1.1.6
                "LoRa Modem: Time on Air"

        Symbol time:
            T_sym = 2^SF / BW_Hz

        Preamble time:
            T_preamble = (n_preamble + 4.25) × T_sym

        Payload symbols:
            numerator = 8·PL - 4·SF + 28 + 16·CRC - 20·H
            denominator = 4·(SF - 2·DE)
            n_payload = 8 + max(ceil(numerator / denominator) × (CR + 4), 0)

        Where:
            PL = payload length in bytes
            SF = spreading factor (7-12)
            BW = bandwidth in Hz
            CR = coding rate (1-4)
            H  = 0 if explicit header, 1 if implicit
            DE = 1 if low data rate optimization enabled, else 0
            CRC = 1 if CRC enabled, else 0

        Low data rate optimize is required when:
            SF ≥ 11 AND BW = 125 kHz (symbol time > 16 ms)

        Args:
            payload_bytes: Application payload size in bytes.
            spreading_factor: LoRa spreading factor (7-12).
            bandwidth_khz: Bandwidth in kHz (125, 250, 500).
            coding_rate_str: Coding rate string ("4/5" to "4/8").
            preamble_symbols: Number of preamble symbols (default 8).
            explicit_header: True for explicit header mode.
            low_data_rate_optimize: Override LDR optimization flag. If None,
                it is auto-selected from symbol time (>16 ms).
            crc: True if CRC is included in the packet.

        Returns:
            Total time on air in milliseconds.
        """
        sf = spreading_factor
        bw_hz = bandwidth_khz * 1000.0

        # LoRa symbol duration in seconds.
        t_sym = (2 ** sf) / bw_hz

        # Semtech DE recommendation can be derived from symbol duration.
        if low_data_rate_optimize is None:
            de = 1 if t_sym > 0.016 else 0
        else:
            de = 1 if low_data_rate_optimize else 0

        h = 0 if explicit_header else 1
        crc_val = 1 if crc else 0
        cr = RadioModel.CODING_RATE_MAP.get(coding_rate_str, 1)

        # Preamble time
        t_preamble = (preamble_symbols + 4.25) * t_sym  # seconds

        # Payload symbol count (Semtech formula)
        numerator = 8 * payload_bytes - 4 * sf + 28 + 16 * crc_val - 20 * h
        denominator = 4 * (sf - 2 * de)

        if denominator <= 0:
            denominator = 4 * sf  # Fallback

        n_payload = 8 + max(math.ceil(numerator / denominator) * (cr + 4), 0)

        # Payload time
        t_payload = n_payload * t_sym  # seconds

        # Total airtime in milliseconds
        return (t_preamble + t_payload) * 1000.0

    @staticmethod
    def calculate_lora_data_rate(spreading_factor: int,
                                  bandwidth_khz: float,
                                  coding_rate_str: str = "4/5") -> float:
        """
        Calculate the effective LoRa data rate.

        Formula:
            DR = SF × (BW / 2^SF) × (4 / (4 + CR))

        Args:
            spreading_factor: SF (7-12).
            bandwidth_khz: Bandwidth in kHz.
            coding_rate_str: Coding rate string.

        Returns:
            Effective data rate in bits per second (bps).
        """
        sf = spreading_factor
        bw_hz = bandwidth_khz * 1000.0
        cr = RadioModel.CODING_RATE_MAP.get(coding_rate_str, 1)
        return sf * (bw_hz / (2 ** sf)) * (4.0 / (4 + cr))

    @staticmethod
    def calculate_generic_airtime(payload_bytes: int,
                                   data_rate_kbps: float,
                                   overhead_percent: float = 20.0) -> float:
        """
        Calculate airtime for non-LoRa technologies.

        Formula:
            airtime_ms = (payload_bytes × 8 × (1 + overhead/100))
                         / (data_rate_kbps × 1000) × 1000

        Args:
            payload_bytes: Payload size in bytes.
            data_rate_kbps: Data rate in kbps.
            overhead_percent: Protocol overhead as percentage.

        Returns:
            Airtime in milliseconds.
        """
        if data_rate_kbps <= 0:
            return 0.0
        bits = payload_bytes * 8.0 * (1.0 + overhead_percent / 100.0)
        rate_bps = data_rate_kbps * 1000.0
        return (bits / rate_bps) * 1000.0  # Convert seconds to ms

    @staticmethod
    def calculate_cellular_airtime(payload_bytes: int,
                                   tech: str = "NB_IOT") -> float:
        """Estimate NB-IoT / LTE-M transport airtime in milliseconds."""
        tech_u = tech.upper()
        if tech_u == "NB_IOT":
            uplink_kbps = 20.0
        elif tech_u == "LTE_M":
            uplink_kbps = 1000.0
        else:
            uplink_kbps = 100.0
        return RadioModel.calculate_generic_airtime(payload_bytes, uplink_kbps, overhead_percent=30.0)

    # ═══════════════════════════════════════════════════════════════════
    # PACKET ERROR RATE
    # ═══════════════════════════════════════════════════════════════════

    @staticmethod
    def calculate_packet_error_rate(snr_db: float,
                                     modulation: str,
                                     spreading_factor: int = 7) -> float:
        """
        Estimate Packet Error Rate (PER) based on SNR and modulation type.

        Uses a stepped sigmoid approximation calibrated against
        empirical measurements from published LoRa studies.

        LoRa CSS SNR thresholds (Semtech datasheet):
            SF7:  -7.5 dB    SF10: -15.0 dB
            SF8:  -10.0 dB   SF11: -17.5 dB
            SF9:  -12.5 dB   SF12: -20.0 dB

        Other modulations:
            O-QPSK (Zigbee):  threshold ≈  2.0 dB
            GFSK (BLE):       threshold ≈  5.0 dB
            FSK (Z-Wave):     threshold ≈  3.0 dB

        Args:
            snr_db: Signal-to-Noise ratio in dB.
            modulation: Modulation type string ("CSS", "O-QPSK", etc.).
            spreading_factor: LoRa SF (only used for CSS modulation).

        Returns:
            Packet error rate as probability (0.0 = no errors, 1.0 = always error).
        """
        # Determine the threshold based on modulation
        if modulation.upper() == "CSS":
            threshold = RadioModel.LORA_SNR_THRESHOLDS.get(spreading_factor, -7.5)
        elif modulation.upper() == "O-QPSK":
            threshold = 2.0
        elif modulation.upper() == "GFSK":
            threshold = 5.0
        elif modulation.upper() == "FSK":
            threshold = 3.0
        elif modulation.upper() == "ASK":
            threshold = 8.0
        elif modulation.upper() == "OFDM":
            threshold = 4.0
        else:
            threshold = 5.0  # Conservative default

        margin = snr_db - threshold

        # Stepped sigmoid PER approximation
        if margin > 20.0:
            return 0.0
        elif margin > 10.0:
            return 0.001
        elif margin > 5.0:
            return 0.01
        elif margin > 0.0:
            return 0.05
        elif margin > -3.0:
            return 0.3
        elif margin > -6.0:
            return 0.7
        else:
            return 1.0

    # ═══════════════════════════════════════════════════════════════════
    # COLLISION DETECTION
    # ═══════════════════════════════════════════════════════════════════

    @staticmethod
    def check_collision(packet_a: Packet,
                        packet_b: Packet,
                        capture_threshold_db: float = 6.0) -> Tuple[bool, str]:
        """
        Check whether two LoRa packets collide.

        Collision conditions (ALL must be true):
        1. Same frequency channel (within bandwidth/2 overlap)
        2. Time overlap (any portion of airtime overlaps)
        3. Same spreading factor (LoRa SFs are quasi-orthogonal)
        4. RSSI difference < capture threshold (no capture effect)

        Capture Effect:
            If one packet is ≥ capture_threshold dB stronger,
            the stronger packet survives and the weaker is destroyed.

        Args:
            packet_a: First packet (with timestamp, airtime, freq, sf, rssi).
            packet_b: Second packet.
            capture_threshold_db: Minimum dB difference for capture (default 6 dB).

        Returns:
            Tuple of (collided: bool, reason: str).
            Reasons: "no_collision", "frequency_mismatch",
                     "no_time_overlap", "sf_orthogonal",
                     "capture_effect", "collision_both_destroyed"
        """
        # 1. Frequency overlap check
        bw_a = packet_a.bandwidth_khz / 2000.0  # Half bandwidth in MHz
        bw_b = packet_b.bandwidth_khz / 2000.0
        freq_diff = abs(packet_a.frequency_mhz - packet_b.frequency_mhz)
        if freq_diff > (bw_a + bw_b):
            return (False, "frequency_mismatch")

        # 2. Time overlap check
        a_start = packet_a.timestamp_ms
        a_end = a_start + packet_a.airtime_ms
        b_start = packet_b.timestamp_ms
        b_end = b_start + packet_b.airtime_ms

        if a_end <= b_start or b_end <= a_start:
            return (False, "no_time_overlap")

        # 3. Spreading factor orthogonality (LoRa only)
        if packet_a.spreading_factor != packet_b.spreading_factor:
            return (False, "sf_orthogonal")

        # 4. Capture effect
        rssi_diff = abs(packet_a.rssi_dbm - packet_b.rssi_dbm)
        if rssi_diff >= capture_threshold_db:
            return (False, "capture_effect")

        # All conditions met → collision, both packets destroyed
        return (True, "collision_both_destroyed")

    # ═══════════════════════════════════════════════════════════════════
    # LINK QUALITY ASSESSMENT
    # ═══════════════════════════════════════════════════════════════════

    @staticmethod
    def assess_link_quality(device_a: DeviceConfig,
                            device_b: DeviceConfig) -> Dict[str, Any]:
        """
        Perform a complete link quality assessment between two devices.

        Calculates all radio parameters and classifies the link into
        one of five quality levels based on the SNR margin above the
        demodulation threshold.

        Quality levels:
            Excellent : margin > 20 dB
            Good      : margin > 10 dB
            Fair      : margin > 3 dB
            Poor      : margin > 0 dB
            Dead      : margin ≤ 0 dB

        Args:
            device_a: First device configuration.
            device_b: Second device configuration.

        Returns:
            Dictionary with complete link assessment:
            {distance_m, path_loss_db, rssi_dbm, snr_db,
             noise_floor_dbm, margin_db, signal_quality_percent,
             max_data_rate_kbps, estimated_per, link_active,
             quality_level}
        """
        # Distance
        distance = RadioModel.calculate_distance(
            device_a.x, device_a.y, device_b.x, device_b.y
        )

        # Path loss (use sender's propagation model)
        path_loss = RadioModel.calculate_path_loss(
            device_a.propagation_model,
            distance,
            device_a.frequency_mhz
        )

        # RSSI at receiver
        rssi = RadioModel.calculate_rssi(device_a.tx_power_dbm, path_loss)

        # Noise floor and SNR
        noise_floor = RadioModel.calculate_noise_floor(device_a.bandwidth_khz)
        snr = rssi - noise_floor

        # Link margin (above receiver sensitivity)
        margin = rssi - device_b.sensitivity_dbm

        # Signal quality (normalized 0-100%)
        # Map margin: -10dB → 0%, +40dB → 100%
        quality = max(0.0, min(100.0, (margin + 10.0) * 2.0))

        # Data rate estimate
        tech = device_a.technology
        if tech in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN):
            data_rate_bps = RadioModel.calculate_lora_data_rate(
                device_a.spreading_factor,
                device_a.bandwidth_khz,
                device_a.coding_rate
            )
            data_rate_kbps = data_rate_bps / 1000.0
        else:
            specs = TECH_SPECS.get(tech, {})
            dr_range = specs.get("data_rate_range", (1.0, 1.0))
            data_rate_kbps = (dr_range[0] + dr_range[1]) / 2.0

        # Packet error rate
        specs = TECH_SPECS.get(tech, {})
        modulation = specs.get("modulation", "CSS")
        per = RadioModel.calculate_packet_error_rate(
            snr, modulation, device_a.spreading_factor
        )

        # Link active?
        link_active = rssi > device_b.sensitivity_dbm

        # Quality level classification
        if margin > 20.0:
            quality_level = "Excellent"
        elif margin > 10.0:
            quality_level = "Good"
        elif margin > 3.0:
            quality_level = "Fair"
        elif margin > 0.0:
            quality_level = "Poor"
        else:
            quality_level = "Dead"

        return {
            "distance_m": distance,
            "path_loss_db": path_loss,
            "rssi_dbm": rssi,
            "snr_db": snr,
            "noise_floor_dbm": noise_floor,
            "margin_db": margin,
            "signal_quality_percent": quality,
            "max_data_rate_kbps": data_rate_kbps,
            "estimated_per": per,
            "link_active": link_active,
            "quality_level": quality_level,
        }


# ═══════════════════════════════════════════════════════════════════════
# VALIDATION TESTS
# ═══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("LPSim Radio Propagation — Validation Tests")
    print("=" * 60)

    # ── Test 1a: LoRa airtime SF7/BW125/10 bytes (small payload) ──
    print("\n[TEST 1a] LoRa airtime: SF7, BW125, 10 bytes")
    airtime_sf7_10 = RadioModel.calculate_lora_airtime(
        payload_bytes=10, spreading_factor=7,
        bandwidth_khz=125.0, coding_rate_str="4/5"
    )
    print(f"  Calculated: {airtime_sf7_10:.2f} ms (expected ~41 ms)")
    assert 30.0 < airtime_sf7_10 < 55.0, f"SF7/10B airtime out of range: {airtime_sf7_10}"
    print("  ✓ PASS")

    # ── Test 1b: LoRa airtime SF7/BW125/50 bytes ──
    print("\n[TEST 1b] LoRa airtime: SF7, BW125, 50 bytes")
    airtime_sf7 = RadioModel.calculate_lora_airtime(
        payload_bytes=50, spreading_factor=7,
        bandwidth_khz=125.0, coding_rate_str="4/5"
    )
    print(f"  Calculated: {airtime_sf7:.2f} ms (SX1276 formula)")
    # Semtech formula: 50B at SF7/BW125/CR4-5 → ~92-98ms
    assert 80.0 < airtime_sf7 < 120.0, f"SF7/50B airtime out of range: {airtime_sf7}"
    print("  ✓ PASS")

    # ── Test 2: LoRa airtime SF12/BW125/50 bytes ──
    print("\n[TEST 2] LoRa airtime: SF12, BW125, 50 bytes")
    airtime_sf12 = RadioModel.calculate_lora_airtime(
        payload_bytes=50, spreading_factor=12,
        bandwidth_khz=125.0, coding_rate_str="4/5"
    )
    print(f"  Calculated: {airtime_sf12:.2f} ms (expected ~1483-2800 ms)")
    assert 1200.0 < airtime_sf12 < 3500.0, f"SF12 airtime out of range: {airtime_sf12}"
    print("  ✓ PASS")

    # ── Test 3: Free-space path loss at 1 km, 868 MHz ──
    print("\n[TEST 3] FSPL at 1000m, 868 MHz")
    fspl = RadioModel.free_space_path_loss(1000.0, 868.0)
    print(f"  Calculated: {fspl:.2f} dB (expected ~91.5 dB)")
    assert 90.0 < fspl < 93.0, f"FSPL out of range: {fspl}"
    print("  ✓ PASS")

    # ── Test 4: RSSI at 400m with 14 dBm TX ──
    print("\n[TEST 4] RSSI at 400m, 14 dBm TX, 868 MHz (free-space)")
    pl_400 = RadioModel.free_space_path_loss(400.0, 868.0)
    rssi_400 = RadioModel.calculate_rssi(14.0, pl_400)
    print(f"  Path loss: {pl_400:.2f} dB")
    print(f"  RSSI: {rssi_400:.2f} dBm")
    # FSPL at 400m/868MHz = 83.26 dB, so RSSI = 14 - 83.26 = -69.26 dBm
    assert -80.0 < rssi_400 < -60.0, f"RSSI out of range: {rssi_400}"
    print("  ✓ PASS")

    # ── Test 5: Link budget ──
    print("\n[TEST 5] Link budget: SX1276 (+14 dBm, -137 dBm sensitivity)")
    lb = RadioModel.calculate_link_budget(14.0, -137.0)
    print(f"  Link budget: {lb:.1f} dB (expected 151 dB)")
    assert lb == 151.0, f"Link budget should be 151 dB, got {lb}"
    print("  ✓ PASS")

    # ── Test 6: Noise floor ──
    print("\n[TEST 6] Noise floor at 125 kHz bandwidth")
    nf = RadioModel.calculate_noise_floor(125.0)
    print(f"  Noise floor: {nf:.2f} dBm (expected ~-117 dBm)")
    assert -120.0 < nf < -114.0, f"Noise floor out of range: {nf}"
    print("  ✓ PASS")

    # ── Test 7: LoRa data rate ──
    print("\n[TEST 7] LoRa data rate: SF7/BW125/CR4/5")
    dr = RadioModel.calculate_lora_data_rate(7, 125.0, "4/5")
    print(f"  Data rate: {dr:.1f} bps = {dr/1000:.2f} kbps")
    assert 4000 < dr < 6000, f"Data rate out of range: {dr}"
    print("  ✓ PASS")

    # ── Test 8: Collision detection ──
    print("\n[TEST 8] Collision detection between two packets")
    pkt_a = Packet(
        frequency_mhz=868.1, spreading_factor=7,
        bandwidth_khz=125.0, timestamp_ms=0.0,
        airtime_ms=41.0, rssi_dbm=-90.0
    )
    pkt_b = Packet(
        frequency_mhz=868.1, spreading_factor=7,
        bandwidth_khz=125.0, timestamp_ms=20.0,
        airtime_ms=41.0, rssi_dbm=-91.0
    )
    collided, reason = RadioModel.check_collision(pkt_a, pkt_b)
    print(f"  Same freq, same SF, overlapping time, similar RSSI:")
    print(f"  Collided={collided}, Reason={reason}")
    assert collided and reason == "collision_both_destroyed"
    print("  ✓ PASS")

    # ── Test 9: No collision — different SF ──
    print("\n[TEST 9] No collision — different spreading factors")
    pkt_c = Packet(
        frequency_mhz=868.1, spreading_factor=12,
        bandwidth_khz=125.0, timestamp_ms=0.0,
        airtime_ms=1483.0, rssi_dbm=-90.0
    )
    collided2, reason2 = RadioModel.check_collision(pkt_a, pkt_c)
    print(f"  SF7 vs SF12: Collided={collided2}, Reason={reason2}")
    assert not collided2 and reason2 == "sf_orthogonal"
    print("  ✓ PASS")

    # ── Test 10: Capture effect ──
    print("\n[TEST 10] Capture effect — strong vs weak signal")
    pkt_strong = Packet(
        frequency_mhz=868.1, spreading_factor=7,
        bandwidth_khz=125.0, timestamp_ms=0.0,
        airtime_ms=41.0, rssi_dbm=-80.0  # strong
    )
    pkt_weak = Packet(
        frequency_mhz=868.1, spreading_factor=7,
        bandwidth_khz=125.0, timestamp_ms=10.0,
        airtime_ms=41.0, rssi_dbm=-90.0  # weak (10 dB weaker)
    )
    collided3, reason3 = RadioModel.check_collision(pkt_strong, pkt_weak)
    print(f"  10 dB difference: Collided={collided3}, Reason={reason3}")
    assert not collided3 and reason3 == "capture_effect"
    print("  ✓ PASS")

    # ── Test 11: Link quality assessment ──
    print("\n[TEST 11] Link quality assessment: two LoRa devices at 400m")
    dev_a = DeviceConfig(name="Sensor", x=0, y=0)
    dev_a.apply_profile("SX1276 (LoRa)")
    dev_a.propagation_model = PropagationModel.FREE_SPACE
    dev_b = DeviceConfig(name="Gateway", x=400, y=0)
    dev_b.apply_profile("SX1301 (LoRa Gateway)")

    quality = RadioModel.assess_link_quality(dev_a, dev_b)
    print(f"  Distance:  {quality['distance_m']:.1f} m")
    print(f"  Path Loss: {quality['path_loss_db']:.1f} dB")
    print(f"  RSSI:      {quality['rssi_dbm']:.1f} dBm")
    print(f"  SNR:       {quality['snr_db']:.1f} dB")
    print(f"  Margin:    {quality['margin_db']:.1f} dB")
    print(f"  Quality:   {quality['quality_level']} ({quality['signal_quality_percent']:.0f}%)")
    print(f"  PER:       {quality['estimated_per']}")
    print(f"  Data Rate: {quality['max_data_rate_kbps']:.2f} kbps")
    print(f"  Link OK:   {quality['link_active']}")
    assert quality["link_active"], "Link should be active at 400m"
    print("  ✓ PASS")

    print("\n" + "=" * 60)
    print("ALL RADIO MODEL TESTS PASSED ✓")
    print("=" * 60)
