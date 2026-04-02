"""
LPSim Simulation Controls
===========================

Bottom toolbar with:
  - Play / Pause / Stop / Step buttons
  - Speed slider (1x–100x)
  - Time display (sim time + real time)
  - Energy tier selector
  - Duration input
  - Progress bar

Author: LPSim Team
Version: 1.0.0
"""

from __future__ import annotations

from PyQt5.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QLabel,
    QSlider, QComboBox, QDoubleSpinBox, QProgressBar,
    QFrame, QSizePolicy, QSpinBox,
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer
from PyQt5.QtGui import QFont, QColor

from gui.panels import PANEL_STYLE


class SimulationControls(QWidget):
    """
    Simulation control toolbar.

    Signals:
      - play_clicked()
      - pause_clicked()
      - stop_clicked()
      - step_clicked()
      - speed_changed(float)
      - duration_changed(float)
      - energy_tier_changed(str)
    """

    play_clicked = pyqtSignal()
    pause_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    step_clicked = pyqtSignal()
    speed_changed = pyqtSignal(float)
    duration_changed = pyqtSignal(float)
    energy_tier_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(70)
        self.setStyleSheet(PANEL_STYLE + """
            QWidget {
                background-color: #12121a;
                border-top: 1px solid #2a2a4a;
            }
        """)

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(10, 6, 10, 6)
        main_layout.setSpacing(8)

        # ── Transport controls ──
        btn_style_play = """
            QPushButton {
                background: #00bcd4; color: #000;
                font-size: 16px; font-weight: bold;
                border-radius: 6px; min-width: 44px; min-height: 44px;
            }
            QPushButton:hover { background: #26c6da; }
            QPushButton:disabled { background: #333; color: #666; }
        """
        btn_style_stop = """
            QPushButton {
                background: #f44336; color: #fff;
                font-size: 16px; font-weight: bold;
                border-radius: 6px; min-width: 44px; min-height: 44px;
            }
            QPushButton:hover { background: #e53935; }
            QPushButton:disabled { background: #333; color: #666; }
        """
        btn_style_step = """
            QPushButton {
                background: #2a2a4a; color: #e0e0e8;
                font-size: 14px; border-radius: 6px;
                min-width: 44px; min-height: 44px;
            }
            QPushButton:hover { background: #3a3a5a; }
            QPushButton:disabled { background: #222; color: #555; }
        """

        self.play_btn = QPushButton("▶")
        self.play_btn.setStyleSheet(btn_style_play)
        self.play_btn.setToolTip("Start simulation (F5)")
        self.play_btn.clicked.connect(self.play_clicked)
        main_layout.addWidget(self.play_btn)

        self.pause_btn = QPushButton("⏸")
        self.pause_btn.setStyleSheet(btn_style_step)
        self.pause_btn.setToolTip("Pause / Resume (Space)")
        self.pause_btn.clicked.connect(self.pause_clicked)
        self.pause_btn.setEnabled(False)
        main_layout.addWidget(self.pause_btn)

        self.stop_btn = QPushButton("⏹")
        self.stop_btn.setStyleSheet(btn_style_stop)
        self.stop_btn.setToolTip("Stop simulation (Shift+F5)")
        self.stop_btn.clicked.connect(self.stop_clicked)
        self.stop_btn.setEnabled(False)
        main_layout.addWidget(self.stop_btn)

        self.step_btn = QPushButton("⏭")
        self.step_btn.setStyleSheet(btn_style_step)
        self.step_btn.setToolTip("Step (1 event)")
        self.step_btn.clicked.connect(self.step_clicked)
        main_layout.addWidget(self.step_btn)

        # Separator
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setStyleSheet("color: #2a2a4a;")
        main_layout.addWidget(sep)

        # ── Time display ──
        time_layout = QVBoxLayout()
        time_layout.setSpacing(1)

        self.sim_time_label = QLabel("⏱ Sim: 0.000 s")
        self.sim_time_label.setFont(QFont("Consolas", 12, QFont.Bold))
        self.sim_time_label.setStyleSheet("color: #00bcd4; background: transparent;")
        time_layout.addWidget(self.sim_time_label)

        self.events_label = QLabel("Events: 0 | Speed: 1.0x")
        self.events_label.setFont(QFont("Consolas", 9))
        self.events_label.setStyleSheet("color: #888; background: transparent;")
        time_layout.addWidget(self.events_label)

        main_layout.addLayout(time_layout)

        # Separator
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.VLine)
        sep2.setStyleSheet("color: #2a2a4a;")
        main_layout.addWidget(sep2)

        # ── Speed slider ──
        speed_layout = QVBoxLayout()
        speed_layout.setSpacing(1)

        speed_lbl = QLabel("Speed")
        speed_lbl.setStyleSheet("color: #a8a8b8; font-size: 11px; font-weight: 600; background: transparent;")
        speed_layout.addWidget(speed_lbl)

        self.speed_slider = QSlider(Qt.Horizontal)
        self.speed_slider.setRange(1, 100)
        self.speed_slider.setValue(1)
        self.speed_slider.setFixedWidth(120)
        self.speed_slider.setToolTip("Simulation speed multiplier (1x to 100x)")
        self.speed_slider.valueChanged.connect(self._on_speed_changed)
        speed_layout.addWidget(self.speed_slider)

        speed_hint = QLabel("1x <-> 100x")
        speed_hint.setStyleSheet("color: #7f7f90; font-size: 10px; background: transparent;")
        speed_hint.setAlignment(Qt.AlignCenter)
        speed_layout.addWidget(speed_hint)

        main_layout.addLayout(speed_layout)

        # ── Duration ──
        dur_layout = QVBoxLayout()
        dur_layout.setSpacing(1)

        dur_lbl = QLabel("Duration")
        dur_lbl.setStyleSheet("color: #a8a8b8; font-size: 11px; font-weight: 600; background: transparent;")
        dur_layout.addWidget(dur_lbl)

        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(1, 999999)
        self.duration_spin.setValue(3600)
        self.duration_spin.setSuffix(" sec")
        self.duration_spin.setFixedWidth(110)
        self.duration_spin.setToolTip("Target simulation duration in seconds")
        self.duration_spin.valueChanged.connect(
            lambda v: self.duration_changed.emit(v * 1000.0)
        )
        dur_layout.addWidget(self.duration_spin)

        main_layout.addLayout(dur_layout)

        # ── Energy tier ──
        tier_layout = QVBoxLayout()
        tier_layout.setSpacing(1)

        tier_lbl = QLabel("Battery Model")
        tier_lbl.setStyleSheet("color: #a8a8b8; font-size: 11px; font-weight: 600; background: transparent;")
        tier_layout.addWidget(tier_lbl)

        self.tier_combo = QComboBox()
        self.tier_combo.addItems(["linear", "state", "rv"])
        self.tier_combo.setFixedWidth(90)
        self.tier_combo.setToolTip("Battery discharge model used by the engine")
        self.tier_combo.currentTextChanged.connect(self.energy_tier_changed)
        tier_layout.addWidget(self.tier_combo)

        main_layout.addLayout(tier_layout)

        # ── Progress bar ──
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFixedWidth(140)
        self.progress.setFixedHeight(18)
        self.progress.setStyleSheet("""
            QProgressBar {
                background: #2a2a4a; border: none; border-radius: 4px;
                text-align: center; color: #e0e0e8; font-size: 10px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #00bcd4, stop:1 #4caf50);
                border-radius: 4px;
            }
        """)
        main_layout.addWidget(self.progress)

        main_layout.addStretch()

    def set_running_state(self, running: bool, paused: bool = False):
        """Update button states based on simulation state."""
        self.play_btn.setEnabled(not running or paused)
        self.pause_btn.setEnabled(running)
        self.stop_btn.setEnabled(running)
        self.step_btn.setEnabled(not running or paused)
        self.duration_spin.setEnabled(not running)
        self.tier_combo.setEnabled(not running)

        if paused:
            self.pause_btn.setText("▶")
            self.pause_btn.setToolTip("Resume simulation (Space)")
        else:
            self.pause_btn.setText("⏸")
            self.pause_btn.setToolTip("Pause simulation (Space)")

    def update_time_display(self, sim_time_ms: float, events: int = 0):
        """Update time and event counter."""
        if sim_time_ms < 1000:
            time_str = f"{sim_time_ms:.1f} ms"
        elif sim_time_ms < 60000:
            time_str = f"{sim_time_ms/1000:.3f} s"
        elif sim_time_ms < 3600000:
            time_str = f"{sim_time_ms/60000:.2f} min"
        else:
            time_str = f"{sim_time_ms/3600000:.2f} hr"

        self.sim_time_label.setText(f"⏱ Sim: {time_str}")
        speed = self.speed_slider.value()
        self.events_label.setText(f"Events: {events:,} | Speed: {speed}x")

    def update_progress(self, percent: float):
        """Update progress bar (0-100)."""
        self.progress.setValue(int(percent))

    def _on_speed_changed(self, value: int):
        self.speed_changed.emit(float(value))
