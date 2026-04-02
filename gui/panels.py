"""
LPSim Device Palette & Property Panel
=======================================

Device Palette:
  - Draggable device thumbnails organized by protocol
  - Real device profiles from core/models.py
  - Drag-and-drop onto canvas

Property Panel:
  - Appears when a device is selected
  - Editable fields: name, position, technology, TX power, SF, etc.
  - Battery info, connection info
  - Real-time updates during simulation

Author: LPSim Team
Version: 1.0.0
"""

from __future__ import annotations

from typing import Optional, Dict, Any

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QFrame, QLineEdit, QComboBox, QSpinBox,
    QDoubleSpinBox, QGroupBox, QFormLayout, QSizePolicy,
    QTabWidget, QCheckBox, QSlider, QToolButton, QGridLayout,
)
from PyQt5.QtCore import Qt, QMimeData, pyqtSignal, QSize
from PyQt5.QtGui import (
    QDrag, QColor, QPalette, QFont, QPixmap, QPainter, QIcon,
)

from core.models import (
    DeviceConfig, DeviceType, DeviceState, WirelessTechnology,
    PropagationModel, MACProtocol, REAL_DEVICE_PROFILES, TECH_SPECS,
    BATTERY_SPECS,
)


# ═══════════════════════════════════════════════════════════════════════
# COMMON STYLES
# ═══════════════════════════════════════════════════════════════════════

PANEL_STYLE = """
QWidget {
    background-color: #1a1a2e;
    color: #e0e0e8;
    font-family: 'Segoe UI', Arial, sans-serif;
    font-size: 12px;
}
QGroupBox {
    border: 1px solid #2a2a4a;
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 18px;
    padding-left: 4px;
    padding-right: 4px;
    font-weight: bold;
    color: #b0b0c0;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: #12121a;
    border: 1px solid #2a2a4a;
    border-radius: 4px;
    padding: 6px 8px;
    color: #e0e0e8;
    min-height: 26px;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 1px solid #00bcd4;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: #12121a;
    border: 1px solid #2a2a4a;
    color: #e0e0e8;
    selection-background-color: #00bcd4;
}
QPushButton {
    background-color: #2a2a4a;
    border: 1px solid #3a3a5a;
    border-radius: 4px;
    padding: 6px 12px;
    color: #e0e0e8;
    min-height: 28px;
}
QPushButton:hover {
    background-color: #3a3a5a;
    border-color: #00bcd4;
}
QPushButton:pressed {
    background-color: #00bcd4;
    color: #000;
}
QScrollArea {
    border: none;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #2a2a4a;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #00bcd4;
    width: 14px;
    height: 14px;
    margin: -4px 0;
    border-radius: 7px;
}
QLabel {
    padding: 0;
    background: transparent;
    color: #cfd3e6;
}
QTabWidget::pane {
    border: 1px solid #2a2a4a;
    background: #1a1a2e;
}
QTabBar::tab {
    background: #12121a;
    color: #b0b0c0;
    padding: 6px 14px;
    border: 1px solid #2a2a4a;
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}
QTabBar::tab:selected {
    background: #1a1a2e;
    color: #00bcd4;
    border-bottom: 2px solid #00bcd4;
}
"""


# ═══════════════════════════════════════════════════════════════════════
# DRAGGABLE DEVICE BUTTON
# ═══════════════════════════════════════════════════════════════════════


class DraggableDeviceButton(QPushButton):
    """
    A button in the palette that can be dragged onto the canvas.

    Starts a QDrag with the profile name as MIME text data.
    """

    COLORS = {
        "LoRa":   QColor(0, 188, 212),
        "Zigbee": QColor(255, 152, 0),
        "BLE":    QColor(33, 150, 243),
        "Gateway":QColor(76, 175, 80),
    }

    def __init__(self, profile_name: str, category: str = "LoRa",
                 parent=None):
        super().__init__(parent)
        self.profile_name = profile_name
        self.category = category
        self.setText(profile_name)
        self.setFixedHeight(36)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.OpenHandCursor)

        color = self.COLORS.get(category, QColor(150, 150, 150))
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {color.darker(300).name()};
                border: 1px solid {color.darker(200).name()};
                border-left: 3px solid {color.name()};
                text-align: left;
                padding-left: 12px;
                color: #e0e0e8;
                font-size: 11px;
            }}
            QPushButton:hover {{
                background-color: {color.darker(250).name()};
                border-color: {color.name()};
            }}
        """)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            drag = QDrag(self)
            mime = QMimeData()
            mime.setText(self.profile_name)
            drag.setMimeData(mime)

            # Create drag pixmap
            pixmap = QPixmap(120, 30)
            pixmap.fill(QColor(0, 0, 0, 0))
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)
            color = self.COLORS.get(self.category, QColor(150, 150, 150))
            painter.setBrush(color)
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(0, 0, 120, 30, 4, 4)
            painter.setPen(QColor(255, 255, 255))
            painter.setFont(QFont("Segoe UI", 9))
            painter.drawText(pixmap.rect(), Qt.AlignCenter,
                           self.profile_name.split("(")[0].strip())
            painter.end()
            drag.setPixmap(pixmap)

            drag.exec_(Qt.CopyAction)
        else:
            super().mousePressEvent(event)


# ═══════════════════════════════════════════════════════════════════════
# DEVICE PALETTE
# ═══════════════════════════════════════════════════════════════════════


class DevicePalette(QWidget):
    """
    Left sidebar palette with draggable device thumbnails.

    Organized by protocol category:
      - LoRa/LoRaWAN devices
      - Zigbee/802.15.4 devices
      - BLE devices
      - Gateways & Coordinators
    """

    device_clicked = pyqtSignal(str)  # profile_name

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(200)
        self.setStyleSheet(PANEL_STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        # Title
        title = QLabel("📡 Device Palette")
        title.setFont(QFont("Segoe UI", 11, QFont.Bold))
        title.setStyleSheet("color: #00bcd4; padding: 8px 4px;")
        layout.addWidget(title)

        # Scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        scroll_layout.setContentsMargins(2, 2, 2, 2)
        scroll_layout.setSpacing(3)

        # Categorize profiles
        categories = {
            "LoRa":    [],
            "Zigbee":  [],
            "BLE":     [],
            "Gateway": [],
        }

        for name, specs in REAL_DEVICE_PROFILES.items():
            tech = specs.get("technology", "")
            if "Gateway" in name or "SX1301" in name:
                categories["Gateway"].append(name)
            elif tech in ("LORA", "LORAWAN"):
                categories["LoRa"].append(name)
            elif tech == "ZIGBEE":
                categories["Zigbee"].append(name)
            elif tech == "BLE":
                categories["BLE"].append(name)
            else:
                categories["LoRa"].append(name)  # default

        for cat_name, profiles in categories.items():
            if not profiles:
                continue

            # Category header
            header = QLabel(f"  {cat_name}")
            header.setStyleSheet(
                "color: #888; font-size: 10px; font-weight: bold; "
                "padding: 6px 0 2px 0; background: transparent;"
            )
            scroll_layout.addWidget(header)

            for profile in profiles:
                btn = DraggableDeviceButton(profile, cat_name)
                btn.clicked.connect(lambda checked, p=profile: self.device_clicked.emit(p))
                scroll_layout.addWidget(btn)

        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)

        # Quick-add buttons
        quick_layout = QHBoxLayout()
        btn_sensor = QPushButton("+ Sensor")
        btn_sensor.setStyleSheet("QPushButton { background: #00bcd4; color: #000; font-weight: bold; }")
        btn_sensor.clicked.connect(lambda: self.device_clicked.emit("SX1276 (LoRa)"))
        quick_layout.addWidget(btn_sensor)

        btn_gw = QPushButton("+ Gateway")
        btn_gw.setStyleSheet("QPushButton { background: #4caf50; color: #000; font-weight: bold; }")
        btn_gw.clicked.connect(lambda: self.device_clicked.emit("SX1301 (LoRa Gateway)"))
        quick_layout.addWidget(btn_gw)

        layout.addLayout(quick_layout)


# ═══════════════════════════════════════════════════════════════════════
# PROPERTY PANEL
# ═══════════════════════════════════════════════════════════════════════


class PropertyPanel(QWidget):
    """
    Right sidebar property editor.

    Shows and edits properties of the currently selected device:
      - General: name, type, technology
      - Radio: TX power, frequency, SF, BW, coding rate
      - Energy: battery type, capacity, current draw
      - Protocol: MAC, packet size, interval
    """

    config_changed = pyqtSignal(str, dict)  # device_id, changed_fields

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(300)
        self.setMaximumWidth(420)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.setStyleSheet(PANEL_STYLE)
        self.current_device: Optional[DeviceConfig] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Title
        title = QLabel("⚙ Properties")
        title.setFont(QFont("Segoe UI", 11, QFont.Bold))
        title.setStyleSheet("color: #00bcd4; padding: 8px 4px;")
        layout.addWidget(title)

        self.selected_device_label = QLabel("No device selected")
        self.selected_device_label.setStyleSheet("color: #8a90a8; padding: 0 4px 4px 4px;")
        layout.addWidget(self.selected_device_label)

        # Scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        self.scroll_widget = QWidget()
        self.form_layout = QVBoxLayout(self.scroll_widget)
        self.form_layout.setContentsMargins(6, 6, 6, 6)
        self.form_layout.setSpacing(8)

        # ── General group ──
        gen_group = QGroupBox("General")
        gen_form = QFormLayout()
        gen_form.setSpacing(8)
        gen_form.setContentsMargins(4, 2, 4, 2)

        self.name_edit = QLineEdit()
        self.name_edit.editingFinished.connect(self._on_name_changed)
        gen_form.addRow("Name:", self.name_edit)

        self.type_combo = QComboBox()
        for dt in DeviceType:
            self.type_combo.addItem(dt.name, dt)
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)
        gen_form.addRow("Type:", self.type_combo)

        self.tech_combo = QComboBox()
        for wt in WirelessTechnology:
            self.tech_combo.addItem(wt.name, wt)
        self.tech_combo.currentIndexChanged.connect(self._on_tech_changed)
        gen_form.addRow("Technology:", self.tech_combo)

        self.x_spin = QDoubleSpinBox()
        self.x_spin.setRange(-9999, 9999)
        self.x_spin.setSuffix(" m")
        self.x_spin.valueChanged.connect(self._on_pos_changed)
        gen_form.addRow("X:", self.x_spin)

        self.y_spin = QDoubleSpinBox()
        self.y_spin.setRange(-9999, 9999)
        self.y_spin.setSuffix(" m")
        self.y_spin.valueChanged.connect(self._on_pos_changed)
        gen_form.addRow("Y:", self.y_spin)

        gen_group.setLayout(gen_form)
        self.form_layout.addWidget(gen_group)

        # ── Radio group ──
        radio_group = QGroupBox("Radio")
        radio_form = QFormLayout()
        radio_form.setSpacing(8)
        radio_form.setContentsMargins(4, 2, 4, 2)

        self.tx_power_spin = QDoubleSpinBox()
        self.tx_power_spin.setRange(-10, 30)
        self.tx_power_spin.setSuffix(" dBm")
        self.tx_power_spin.valueChanged.connect(self._on_radio_changed)
        radio_form.addRow("TX Power:", self.tx_power_spin)

        self.freq_spin = QDoubleSpinBox()
        self.freq_spin.setRange(100, 6000)
        self.freq_spin.setDecimals(1)
        self.freq_spin.setSuffix(" MHz")
        self.freq_spin.valueChanged.connect(self._on_radio_changed)
        radio_form.addRow("Frequency:", self.freq_spin)

        self.sf_spin = QSpinBox()
        self.sf_spin.setRange(6, 12)
        self.sf_spin.valueChanged.connect(self._on_radio_changed)
        radio_form.addRow("Spreading Factor:", self.sf_spin)

        self.bw_combo = QComboBox()
        self.bw_combo.addItems(["125", "250", "500"])
        self.bw_combo.currentIndexChanged.connect(self._on_radio_changed)
        radio_form.addRow("Bandwidth (kHz):", self.bw_combo)

        self.cr_combo = QComboBox()
        self.cr_combo.addItems(["4/5", "4/6", "4/7", "4/8"])
        self.cr_combo.currentIndexChanged.connect(self._on_radio_changed)
        radio_form.addRow("Coding Rate:", self.cr_combo)

        self.prop_combo = QComboBox()
        for pm in PropagationModel:
            self.prop_combo.addItem(pm.name, pm)
        self.prop_combo.currentIndexChanged.connect(self._on_radio_changed)
        radio_form.addRow("Propagation:", self.prop_combo)

        radio_group.setLayout(radio_form)
        self.form_layout.addWidget(radio_group)

        # ── Energy group ──
        energy_group = QGroupBox("Energy")
        energy_form = QFormLayout()
        energy_form.setSpacing(8)
        energy_form.setContentsMargins(4, 2, 4, 2)

        self.battery_label = QLabel("—")
        energy_form.addRow("Battery:", self.battery_label)

        self.capacity_label = QLabel("—")
        energy_form.addRow("Capacity:", self.capacity_label)

        self.voltage_label = QLabel("—")
        energy_form.addRow("Voltage:", self.voltage_label)

        self.energy_label = QLabel("—")
        energy_form.addRow("Consumed:", self.energy_label)

        energy_group.setLayout(energy_form)
        self.form_layout.addWidget(energy_group)

        # ── Protocol group ──
        proto_group = QGroupBox("Protocol")
        proto_form = QFormLayout()
        proto_form.setSpacing(8)
        proto_form.setContentsMargins(4, 2, 4, 2)

        self.mac_combo = QComboBox()
        for mp in MACProtocol:
            self.mac_combo.addItem(mp.name, mp)
        self.mac_combo.currentIndexChanged.connect(self._on_proto_changed)
        proto_form.addRow("MAC:", self.mac_combo)

        self.pkt_size_spin = QSpinBox()
        self.pkt_size_spin.setRange(1, 255)
        self.pkt_size_spin.setSuffix(" bytes")
        self.pkt_size_spin.valueChanged.connect(self._on_proto_changed)
        proto_form.addRow("Packet Size:", self.pkt_size_spin)

        self.interval_spin = QDoubleSpinBox()
        self.interval_spin.setRange(0.1, 86400)
        self.interval_spin.setSuffix(" sec")
        self.interval_spin.valueChanged.connect(self._on_proto_changed)
        proto_form.addRow("TX Interval:", self.interval_spin)

        self.duty_spin = QDoubleSpinBox()
        self.duty_spin.setRange(0.01, 100)
        self.duty_spin.setSuffix(" %")
        self.duty_spin.valueChanged.connect(self._on_proto_changed)
        proto_form.addRow("Duty Cycle:", self.duty_spin)

        proto_group.setLayout(proto_form)
        self.form_layout.addWidget(proto_group)

        # ── Status group ──
        self.status_group = QGroupBox("Status")
        status_form = QFormLayout()

        self.state_label = QLabel("—")
        status_form.addRow("State:", self.state_label)

        self.pkts_sent_label = QLabel("0")
        status_form.addRow("Packets Sent:", self.pkts_sent_label)

        self.pkts_recv_label = QLabel("0")
        status_form.addRow("Packets Rcvd:", self.pkts_recv_label)

        self.conn_label = QLabel("0")
        status_form.addRow("Connections:", self.conn_label)

        self.status_group.setLayout(status_form)
        self.form_layout.addWidget(self.status_group)

        self.form_layout.addStretch()
        scroll.setWidget(self.scroll_widget)
        layout.addWidget(scroll)

        # Empty state
        self.empty_label = QLabel("Select a device from canvas\nto edit properties")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setStyleSheet("color: #555; font-size: 13px;")
        layout.addWidget(self.empty_label)
        self.scroll_widget.hide()

    def load_device(self, config: DeviceConfig):
        """Populate all fields from a DeviceConfig."""
        self.current_device = config
        self.selected_device_label.setText(
            f"Selected: {config.name} ({config.device_type.name})"
        )
        self.empty_label.hide()
        self.scroll_widget.show()

        # Block signals during population
        for w in [self.name_edit, self.type_combo, self.tech_combo,
                  self.x_spin, self.y_spin, self.tx_power_spin,
                  self.freq_spin, self.sf_spin, self.bw_combo,
                self.cr_combo, self.prop_combo, self.mac_combo,
                self.pkt_size_spin,
                  self.interval_spin, self.duty_spin]:
            w.blockSignals(True)

        self.name_edit.setText(config.name)

        idx = self.type_combo.findData(config.device_type)
        if idx >= 0:
            self.type_combo.setCurrentIndex(idx)

        idx = self.tech_combo.findData(config.technology)
        if idx >= 0:
            self.tech_combo.setCurrentIndex(idx)
        self._sync_radio_controls_for_technology(config.technology)

        self.x_spin.setValue(config.x)
        self.y_spin.setValue(config.y)
        self.tx_power_spin.setValue(config.tx_power_dbm)
        self.freq_spin.setValue(config.frequency_mhz)
        self.sf_spin.setValue(config.spreading_factor)

        bw_text = str(int(config.bandwidth_khz))
        bw_idx = self.bw_combo.findText(bw_text)
        self.bw_combo.setCurrentIndex(bw_idx if bw_idx >= 0 else 0)

        cr_idx = {"4/5": 0, "4/6": 1, "4/7": 2, "4/8": 3}.get(
            config.coding_rate, 0
        )
        self.cr_combo.setCurrentIndex(cr_idx)

        idx = self.prop_combo.findData(config.propagation_model)
        if idx >= 0:
            self.prop_combo.setCurrentIndex(idx)

        idx = self.mac_combo.findData(config.mac_protocol)
        if idx >= 0:
            self.mac_combo.setCurrentIndex(idx)

        self.pkt_size_spin.setValue(config.packet_size_bytes)
        self.interval_spin.setValue(config.packet_interval_sec)
        self.duty_spin.setValue(config.duty_cycle_percent)

        # Energy (read-only)
        self.battery_label.setText(config.battery_type)
        self.capacity_label.setText(f"{config.battery_capacity_mah:.0f} mAh")
        self.voltage_label.setText(f"{config.battery_voltage:.1f} V")
        self.energy_label.setText(f"{config.total_energy_consumed_mj:.2f} mJ")

        # Status
        self.state_label.setText(config.state.name)
        self.pkts_sent_label.setText(str(config.packets_sent))
        self.pkts_recv_label.setText(str(config.packets_received))
        self.conn_label.setText(str(len(config.connections)))

        for w in [self.name_edit, self.type_combo, self.tech_combo,
                  self.x_spin, self.y_spin, self.tx_power_spin,
                  self.freq_spin, self.sf_spin, self.bw_combo,
                  self.cr_combo, self.prop_combo, self.mac_combo,
                  self.pkt_size_spin,
                  self.interval_spin, self.duty_spin]:
            w.blockSignals(False)

    def _sync_radio_controls_for_technology(self, technology: WirelessTechnology):
        """Adjust radio control availability/options based on selected technology."""
        specs = TECH_SPECS.get(technology, {})
        is_lora_family = technology in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN)

        self.sf_spin.setEnabled(is_lora_family)
        self.cr_combo.setEnabled(is_lora_family)

        sf_values = specs.get("spreading_factors")
        if sf_values:
            self.sf_spin.setRange(min(sf_values), max(sf_values))

        bw_values = specs.get("bandwidth_khz")
        if bw_values:
            current_bw = self.bw_combo.currentText()
            self.bw_combo.blockSignals(True)
            self.bw_combo.clear()
            self.bw_combo.addItems([str(int(v)) for v in bw_values])
            idx = self.bw_combo.findText(current_bw)
            self.bw_combo.setCurrentIndex(idx if idx >= 0 else 0)
            self.bw_combo.blockSignals(False)

    def clear(self):
        """Show empty state."""
        self.current_device = None
        self.selected_device_label.setText("No device selected")
        self.scroll_widget.hide()
        self.empty_label.show()

    def update_runtime_stats(self, config: DeviceConfig):
        """Update only the dynamic fields during simulation."""
        if not self.current_device or self.current_device.id != config.id:
            return
        self.state_label.setText(config.state.name)
        self.pkts_sent_label.setText(str(config.packets_sent))
        self.pkts_recv_label.setText(str(config.packets_received))
        self.energy_label.setText(f"{config.total_energy_consumed_mj:.2f} mJ")

        pct = config.get_battery_percent()
        color = "#4caf50" if pct > 50 else "#ffc107" if pct > 20 else "#f44336"
        self.battery_label.setText(
            f"{config.battery_type} ({pct:.1f}%)"
        )
        self.battery_label.setStyleSheet(f"color: {color};")

    def _on_name_changed(self):
        if self.current_device:
            self.current_device.name = self.name_edit.text()
            self.config_changed.emit(self.current_device.id, {"name": self.name_edit.text()})

    def _on_type_changed(self, idx):
        if self.current_device:
            self.current_device.device_type = self.type_combo.currentData()
            self.config_changed.emit(self.current_device.id, {"device_type": self.type_combo.currentData()})

    def _on_tech_changed(self, idx):
        if self.current_device:
            technology = self.tech_combo.currentData()
            self.current_device.technology = technology
            self._sync_radio_controls_for_technology(technology)
            self.config_changed.emit(self.current_device.id, {"technology": technology})

    def _on_pos_changed(self):
        if self.current_device:
            self.current_device.x = self.x_spin.value()
            self.current_device.y = self.y_spin.value()
            self.config_changed.emit(
                self.current_device.id,
                {"x": self.current_device.x, "y": self.current_device.y},
            )

    def _on_radio_changed(self):
        if self.current_device:
            self.current_device.tx_power_dbm = self.tx_power_spin.value()
            self.current_device.frequency_mhz = self.freq_spin.value()
            self.current_device.spreading_factor = self.sf_spin.value()
            bw_map = {0: 125.0, 1: 250.0, 2: 500.0}
            self.current_device.bandwidth_khz = bw_map.get(
                self.bw_combo.currentIndex(), 125.0
            )
            self.current_device.coding_rate = self.cr_combo.currentText()
            pm = self.prop_combo.currentData()
            if pm:
                self.current_device.propagation_model = pm
            bw_text = self.bw_combo.currentText().strip()
            if bw_text:
                self.current_device.bandwidth_khz = float(bw_text)
            self.config_changed.emit(
                self.current_device.id,
                {
                    "tx_power_dbm": self.current_device.tx_power_dbm,
                    "frequency_mhz": self.current_device.frequency_mhz,
                    "spreading_factor": self.current_device.spreading_factor,
                    "bandwidth_khz": self.current_device.bandwidth_khz,
                    "coding_rate": self.current_device.coding_rate,
                    "propagation_model": self.current_device.propagation_model,
                },
            )

    def _on_proto_changed(self):
        if self.current_device:
            mac = self.mac_combo.currentData()
            if mac:
                self.current_device.mac_protocol = mac
            self.current_device.packet_size_bytes = self.pkt_size_spin.value()
            self.current_device.packet_interval_sec = self.interval_spin.value()
            self.current_device.duty_cycle_percent = self.duty_spin.value()
            self.config_changed.emit(
                self.current_device.id,
                {
                    "mac_protocol": self.current_device.mac_protocol,
                    "packet_size_bytes": self.current_device.packet_size_bytes,
                    "packet_interval_sec": self.current_device.packet_interval_sec,
                    "duty_cycle_percent": self.current_device.duty_cycle_percent,
                },
            )


# ═══════════════════════════════════════════════════════════════════════
# CONNECTION LIST PANEL
# ═══════════════════════════════════════════════════════════════════════


class ConnectionListPanel(QWidget):
    """
    Panel showing all connections with link quality details.
    """

    connection_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(PANEL_STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)

        title = QLabel("🔗 Connections")
        title.setFont(QFont("Segoe UI", 10, QFont.Bold))
        title.setStyleSheet("color: #00bcd4; padding: 4px;")
        layout.addWidget(title)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)

        self.list_widget = QWidget()
        self.list_layout = QVBoxLayout(self.list_widget)
        self.list_layout.setContentsMargins(2, 2, 2, 2)
        self.list_layout.setSpacing(3)
        self.list_layout.addStretch()

        self.scroll.setWidget(self.list_widget)
        layout.addWidget(self.scroll)

        self.conn_widgets: Dict[str, QFrame] = {}

    def add_connection(self, conn_id: str, name_a: str, name_b: str,
                       rssi: float = 0, distance: float = 0,
                       quality: str = "Good"):
        """Add a connection entry to the list."""
        frame = QFrame()
        frame.setStyleSheet("""
            QFrame {
                background: #12121a;
                border: 1px solid #2a2a4a;
                border-radius: 4px;
                padding: 6px;
            }
            QFrame:hover {
                border-color: #00bcd4;
            }
        """)

        fl = QVBoxLayout(frame)
        fl.setContentsMargins(6, 4, 6, 4)
        fl.setSpacing(2)

        link_label = QLabel(f"{name_a} ↔ {name_b}")
        link_label.setStyleSheet("font-weight: bold; color: #e0e0e8; font-size: 11px;")
        fl.addWidget(link_label)

        detail_label = QLabel(f"RSSI: {rssi:.0f} dBm | {distance:.0f}m | {quality}")
        detail_label.setStyleSheet("color: #888; font-size: 10px;")
        fl.addWidget(detail_label)

        frame.detail_label = detail_label

        # Insert before the stretch
        idx = self.list_layout.count() - 1
        self.list_layout.insertWidget(idx, frame)
        self.conn_widgets[conn_id] = frame

    def update_connection(self, conn_id: str, rssi: float,
                          distance: float, quality: str):
        """Update an existing connection's display."""
        frame = self.conn_widgets.get(conn_id)
        if frame and hasattr(frame, 'detail_label'):
            frame.detail_label.setText(
                f"RSSI: {rssi:.0f} dBm | {distance:.0f}m | {quality}"
            )

    def remove_connection(self, conn_id: str):
        """Remove a connection from the list."""
        frame = self.conn_widgets.get(conn_id)
        if frame:
            self.list_layout.removeWidget(frame)
            frame.deleteLater()
            del self.conn_widgets[conn_id]

    def clear(self):
        """Remove all connection entries."""
        for conn_id in list(self.conn_widgets.keys()):
            self.remove_connection(conn_id)
