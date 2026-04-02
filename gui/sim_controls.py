"""Simulation controls compatibility layer for the task-based GUI API."""

from __future__ import annotations

from typing import Dict, Any

from PyQt5.QtCore import pyqtSignal

from gui.controls import SimulationControls as LegacySimulationControls


class SimulationControlPanel(LegacySimulationControls):
    """
    Wraps the existing simulation controls with task-requested signals/methods.
    """

    start_requested = pyqtSignal(dict)
    pause_requested = pyqtSignal()
    stop_requested = pyqtSignal()
    step_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.play_clicked.connect(lambda: self.start_requested.emit(self.get_config()))
        self.pause_clicked.connect(self.pause_requested)
        self.stop_clicked.connect(self.stop_requested)
        self.step_clicked.connect(self.step_requested)

    def update_time(self, time_ms: float):
        self.update_time_display(time_ms)

    def set_state(self, state: str):
        state = (state or "stopped").lower()
        if state == "running":
            self.set_running_state(True, False)
        elif state == "paused":
            self.set_running_state(True, True)
        else:
            self.set_running_state(False, False)

    def get_config(self) -> Dict[str, Any]:
        return {
            "duration_ms": float(self.duration_spin.value()) * 1000.0,
            "energy_tier": self.tier_combo.currentText(),
            "speed": float(self.speed_slider.value()),
        }

    def reset(self):
        self.set_state("stopped")
        self.update_time(0.0)
        self.update_progress(0.0)
