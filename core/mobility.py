"""Mobility models for dynamic node movement in LPSim."""

from __future__ import annotations

import math
import random
from typing import Tuple


class MobilityModel:
    """Base class for node movement models."""

    def __init__(self, device_config, bounds):
        self.config = device_config
        self.bounds = bounds  # (x_min, y_min, x_max, y_max)
        self.speed_mps = float(getattr(device_config, "mobility_speed_mps", 0.0))

    def update_position(self, dt_ms: float) -> Tuple[float, float]:
        raise NotImplementedError

    def _clamp(self, x: float, y: float) -> Tuple[float, float]:
        x_min, y_min, x_max, y_max = self.bounds
        return max(x_min, min(x, x_max)), max(y_min, min(y, y_max))


class RandomWaypointMobility(MobilityModel):
    """Random Waypoint movement with pause intervals."""

    def __init__(self, device_config, bounds):
        super().__init__(device_config, bounds)
        self.pause_time_ms = float(getattr(device_config, "mobility_pause_sec", 5.0)) * 1000.0
        self.remaining_pause_ms = 0.0
        self.target = (device_config.x, device_config.y)
        self._pick_target()

    def _pick_target(self):
        x_min, y_min, x_max, y_max = self.bounds
        self.target = (random.uniform(x_min, x_max), random.uniform(y_min, y_max))

    def update_position(self, dt_ms: float) -> Tuple[float, float]:
        if self.speed_mps <= 0.0:
            return self.config.x, self.config.y

        if self.remaining_pause_ms > 0.0:
            self.remaining_pause_ms = max(0.0, self.remaining_pause_ms - dt_ms)
            return self.config.x, self.config.y

        x, y = self.config.x, self.config.y
        tx, ty = self.target
        dx, dy = tx - x, ty - y
        dist = math.hypot(dx, dy)

        if dist < 1e-6:
            self.remaining_pause_ms = self.pause_time_ms
            self._pick_target()
            return self.config.x, self.config.y

        step = self.speed_mps * (dt_ms / 1000.0)
        if step >= dist:
            nx, ny = tx, ty
            self.remaining_pause_ms = self.pause_time_ms
            self._pick_target()
        else:
            nx = x + dx / dist * step
            ny = y + dy / dist * step

        nx, ny = self._clamp(nx, ny)
        self.config.x, self.config.y = nx, ny
        return nx, ny


class GaussMarkovMobility(MobilityModel):
    """Gauss-Markov smooth correlated movement."""

    def __init__(self, device_config, bounds, alpha: float = 0.75):
        super().__init__(device_config, bounds)
        self.alpha = alpha
        self.mean_speed = self.speed_mps if self.speed_mps > 0 else 1.0
        self.mean_dir = random.uniform(0, 2 * math.pi)
        self.current_speed = self.mean_speed
        self.current_dir = self.mean_dir

    def update_position(self, dt_ms: float) -> Tuple[float, float]:
        if self.speed_mps <= 0.0:
            return self.config.x, self.config.y

        sigma = math.sqrt(max(1e-9, 1.0 - self.alpha * self.alpha))
        self.current_speed = (
            self.alpha * self.current_speed +
            (1.0 - self.alpha) * self.mean_speed +
            sigma * random.gauss(0, 0.5)
        )
        self.current_dir = (
            self.alpha * self.current_dir +
            (1.0 - self.alpha) * self.mean_dir +
            sigma * random.gauss(0, 0.3)
        )

        dist = max(0.0, self.current_speed) * (dt_ms / 1000.0)
        nx = self.config.x + dist * math.cos(self.current_dir)
        ny = self.config.y + dist * math.sin(self.current_dir)
        nx, ny = self._clamp(nx, ny)
        self.config.x, self.config.y = nx, ny
        return nx, ny


class LinearMobility(MobilityModel):
    """Straight-line movement with boundary bounce."""

    def __init__(self, device_config, bounds):
        super().__init__(device_config, bounds)
        self.heading = random.uniform(0, 2 * math.pi)

    def update_position(self, dt_ms: float) -> Tuple[float, float]:
        if self.speed_mps <= 0.0:
            return self.config.x, self.config.y

        step = self.speed_mps * (dt_ms / 1000.0)
        nx = self.config.x + step * math.cos(self.heading)
        ny = self.config.y + step * math.sin(self.heading)
        x_min, y_min, x_max, y_max = self.bounds

        if nx < x_min or nx > x_max:
            self.heading = math.pi - self.heading
            nx = self.config.x + step * math.cos(self.heading)
        if ny < y_min or ny > y_max:
            self.heading = -self.heading
            ny = self.config.y + step * math.sin(self.heading)

        nx, ny = self._clamp(nx, ny)
        self.config.x, self.config.y = nx, ny
        return nx, ny
