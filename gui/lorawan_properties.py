"""LoRaWAN device properties widget for real-world parameter editing."""

from __future__ import annotations

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QLabel,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.models import (
    ActivationType,
    BuildingMaterial,
    CrystalType,
    DeviceClassType,
    DeviceConfig,
)
from protocols.lorawan import LoRaPHY


class LoRaWANDevicePropertiesWidget(QWidget):
    """Full LoRaWAN properties editor for a selected device."""

    config_changed = pyqtSignal(str, DeviceConfig)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._device_id = ""
        self._config = DeviceConfig()
        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.title_label = QLabel("No Device Selected")
        layout.addWidget(self.title_label)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        self.tabs.addTab(self._build_radio_tab(), "Radio")
        self.tabs.addTab(self._build_environment_tab(), "Environment")
        self.tabs.addTab(self._build_application_tab(), "Application")
        self.tabs.addTab(self._build_advanced_tab(), "Advanced")

        self.btn_apply = QPushButton("Apply Changes")
        layout.addWidget(self.btn_apply)

    def _build_radio_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)

        self.combo_class = QComboBox()
        self.combo_class.addItems(["Class A", "Class B", "Class C"])
        form.addRow("Device Class:", self.combo_class)

        self.combo_activation = QComboBox()
        self.combo_activation.addItems(["OTAA", "ABP"])
        form.addRow("Activation:", self.combo_activation)

        form.addRow(self._separator())

        self.combo_tx_power = QComboBox()
        for idx in range(8):
            pwr = 16 - (2 * idx)
            self.combo_tx_power.addItem(f"Index {idx}: {pwr} dBm", (idx, pwr))
        self.combo_tx_power.setCurrentIndex(1)
        form.addRow("TX Power:", self.combo_tx_power)

        self.combo_dr = QComboBox()
        self.combo_dr.addItems([
            "DR0: SF12/125",
            "DR1: SF11/125",
            "DR2: SF10/125",
            "DR3: SF9/125",
            "DR4: SF8/125",
            "DR5: SF7/125",
            "DR6: SF7/250",
        ])
        self.combo_dr.setCurrentIndex(5)
        form.addRow("Initial DR:", self.combo_dr)

        self.combo_cr = QComboBox()
        self.combo_cr.addItems(["4/5", "4/6", "4/7", "4/8"])
        form.addRow("Coding Rate:", self.combo_cr)

        self.check_adr = QCheckBox("Enable ADR")
        self.check_adr.setChecked(True)
        form.addRow("", self.check_adr)

        form.addRow(self._separator())

        self.spin_antenna_gain = QDoubleSpinBox()
        self.spin_antenna_gain.setRange(-5.0, 15.0)
        self.spin_antenna_gain.setDecimals(2)
        self.spin_antenna_gain.setValue(2.15)
        self.spin_antenna_gain.setSuffix(" dBi")
        form.addRow("Antenna Gain:", self.spin_antenna_gain)

        self.spin_cable_loss = QDoubleSpinBox()
        self.spin_cable_loss.setRange(0.0, 20.0)
        self.spin_cable_loss.setValue(0.0)
        self.spin_cable_loss.setSuffix(" dB")
        form.addRow("Cable Loss:", self.spin_cable_loss)

        self.label_eirp = QLabel("EIRP: 16.15 dBm")
        form.addRow("", self.label_eirp)

        return widget

    def _build_environment_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)

        self.spin_height = QDoubleSpinBox()
        self.spin_height.setRange(0.1, 200.0)
        self.spin_height.setValue(1.5)
        self.spin_height.setSuffix(" m")
        form.addRow("Antenna Height:", self.spin_height)

        self.check_indoor = QCheckBox("Device is Indoor")
        form.addRow("", self.check_indoor)

        self.combo_building = QComboBox()
        self.combo_building.addItem("None", BuildingMaterial.NONE.value)
        self.combo_building.addItem("Wood", BuildingMaterial.WOOD.value)
        self.combo_building.addItem("Glass", BuildingMaterial.GLASS.value)
        self.combo_building.addItem("Brick", BuildingMaterial.BRICK.value)
        self.combo_building.addItem("Concrete", BuildingMaterial.CONCRETE.value)
        self.combo_building.addItem("Reinforced Concrete", BuildingMaterial.REINFORCED_CONCRETE.value)
        form.addRow("Building:", self.combo_building)

        self.spin_foliage = QDoubleSpinBox()
        self.spin_foliage.setRange(0.0, 100.0)
        self.spin_foliage.setValue(0.0)
        self.spin_foliage.setSuffix(" m")
        form.addRow("Foliage Depth:", self.spin_foliage)

        self.label_env_loss = QLabel("Estimated extra loss: 0.0 dB")
        form.addRow("", self.label_env_loss)

        return widget

    def _build_application_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)

        self.spin_payload = QSpinBox()
        self.spin_payload.setRange(1, 222)
        self.spin_payload.setValue(20)
        self.spin_payload.setSuffix(" bytes")
        form.addRow("App Payload:", self.spin_payload)

        self.spin_interval = QDoubleSpinBox()
        self.spin_interval.setRange(1.0, 86400.0)
        self.spin_interval.setValue(60.0)
        self.spin_interval.setSuffix(" sec")
        form.addRow("TX Interval:", self.spin_interval)

        self.check_confirmed = QCheckBox("Confirmed Uplinks")
        form.addRow("", self.check_confirmed)

        self.spin_retries = QSpinBox()
        self.spin_retries.setRange(0, 8)
        self.spin_retries.setValue(3)
        form.addRow("Max Retries:", self.spin_retries)

        self.label_airtime = QLabel("Est. airtime: -- ms")
        self.label_duty = QLabel("Duty cycle: --%")
        form.addRow("", self.label_airtime)
        form.addRow("", self.label_duty)

        return widget

    def _build_advanced_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)

        self.combo_crystal = QComboBox()
        self.combo_crystal.addItems(["XTAL (+/-30 ppm)", "TCXO (+/-2 ppm)"])
        form.addRow("Crystal Type:", self.combo_crystal)

        self.label_guard = QLabel("RX1 guard time: ~65 ms")
        form.addRow("", self.label_guard)

        self.label_sensitivity = QLabel("RX Sensitivity: -123 dBm")
        self.label_link_budget = QLabel("Link Budget: -- dB")
        form.addRow("", self.label_sensitivity)
        form.addRow("", self.label_link_budget)

        return widget

    def _separator(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        return line

    def _connect_signals(self) -> None:
        self.btn_apply.clicked.connect(self._emit_config)
        self.combo_tx_power.currentIndexChanged.connect(self._update_indicators)
        self.spin_antenna_gain.valueChanged.connect(self._update_indicators)
        self.spin_cable_loss.valueChanged.connect(self._update_indicators)
        self.spin_foliage.valueChanged.connect(self._update_indicators)
        self.combo_building.currentIndexChanged.connect(self._update_indicators)
        self.combo_dr.currentIndexChanged.connect(self._update_indicators)
        self.spin_payload.valueChanged.connect(self._update_indicators)
        self.spin_interval.valueChanged.connect(self._update_indicators)
        self.combo_crystal.currentIndexChanged.connect(self._update_indicators)

    def load_config(self, device_id: str, config: DeviceConfig) -> None:
        self._device_id = device_id
        self._config = config
        self.title_label.setText(config.name)

        class_idx = {
            DeviceClassType.CLASS_A: 0,
            DeviceClassType.CLASS_B: 1,
            DeviceClassType.CLASS_C: 2,
        }
        self.combo_class.setCurrentIndex(class_idx.get(config.device_class_lorawan, 0))
        self.combo_activation.setCurrentIndex(0 if config.activation_mode == ActivationType.OTAA else 1)

        for i in range(self.combo_tx_power.count()):
            idx, pwr = self.combo_tx_power.itemData(i)
            if idx == config.tx_power_index or pwr == int(config.tx_power_dbm):
                self.combo_tx_power.setCurrentIndex(i)
                break

        self.combo_dr.setCurrentIndex(max(0, min(6, config.initial_data_rate)))
        self.combo_cr.setCurrentText(config.coding_rate)
        self.check_adr.setChecked(config.adr_enabled)
        self.spin_antenna_gain.setValue(config.antenna_gain_dbi)
        self.spin_cable_loss.setValue(config.cable_loss_db)

        self.spin_height.setValue(config.height_m)
        self.check_indoor.setChecked(config.is_indoor)
        for i in range(self.combo_building.count()):
            if self.combo_building.itemData(i) == config.building_material.value:
                self.combo_building.setCurrentIndex(i)
                break
        self.spin_foliage.setValue(config.foliage_depth_m)

        self.spin_payload.setValue(config.app_payload_bytes)
        self.spin_interval.setValue(config.packet_interval_sec)
        self.check_confirmed.setChecked(config.confirmed_uplinks)
        self.spin_retries.setValue(config.max_retries)
        self.combo_crystal.setCurrentIndex(1 if config.crystal_type == CrystalType.TCXO else 0)

        self._update_indicators()

    def _update_indicators(self) -> None:
        tx_idx, tx_power = self.combo_tx_power.currentData()
        eirp = float(tx_power) + self.spin_antenna_gain.value() - self.spin_cable_loss.value()
        self.label_eirp.setText(f"EIRP: {eirp:.2f} dBm")

        building_loss = {
            BuildingMaterial.NONE.value: 0.0,
            BuildingMaterial.WOOD.value: 4.0,
            BuildingMaterial.GLASS.value: 2.5,
            BuildingMaterial.BRICK.value: 10.0,
            BuildingMaterial.CONCRETE.value: 13.0,
            BuildingMaterial.REINFORCED_CONCRETE.value: 25.0,
        }
        extra_loss = self.spin_foliage.value() * 0.2
        if self.check_indoor.isChecked():
            extra_loss += building_loss.get(self.combo_building.currentData(), 0.0)
        self.label_env_loss.setText(f"Estimated extra loss: {extra_loss:.1f} dB")

        dr = self.combo_dr.currentIndex()
        dr_info = LoRaPHY.DATA_RATES.get(dr, {"sf": 7, "bw": 125})
        total_payload = self.spin_payload.value() + 13
        airtime_ms = LoRaPHY.calculate_airtime(total_payload, dr_info["sf"], dr_info["bw"], self.combo_cr.currentText())
        duty = (airtime_ms / (self.spin_interval.value() * 1000.0)) * 100.0
        self.label_airtime.setText(f"Est. airtime: {airtime_ms:.2f} ms")
        self.label_duty.setText(f"Duty cycle: {duty:.4f}%")

        ppm = 2.0 if self.combo_crystal.currentIndex() == 1 else 30.0
        guard_ms = 2.0 + ((1000.0 * ppm) / 1_000_000.0) * 2.0 * 1000.0
        self.label_guard.setText(f"RX1 guard time: ~{guard_ms:.0f} ms")

        sensitivity = LoRaPHY.get_sensitivity(dr_info["sf"], float(dr_info["bw"]))
        self.label_sensitivity.setText(f"RX Sensitivity: {sensitivity:.1f} dBm")
        self.label_link_budget.setText(f"Link Budget: {eirp - sensitivity:.1f} dB")

    def _emit_config(self) -> None:
        if not self._device_id:
            return

        cfg = DeviceConfig.from_dict(self._config.to_dict())

        class_map = {
            0: DeviceClassType.CLASS_A,
            1: DeviceClassType.CLASS_B,
            2: DeviceClassType.CLASS_C,
        }
        cfg.device_class_lorawan = class_map.get(self.combo_class.currentIndex(), DeviceClassType.CLASS_A)
        cfg.activation_mode = ActivationType.OTAA if self.combo_activation.currentIndex() == 0 else ActivationType.ABP

        tx_idx, tx_power = self.combo_tx_power.currentData()
        cfg.tx_power_index = int(tx_idx)
        cfg.tx_power_dbm = float(tx_power)

        cfg.initial_data_rate = self.combo_dr.currentIndex()
        dr_info = LoRaPHY.DATA_RATES.get(cfg.initial_data_rate, {"sf": 7, "bw": 125})
        cfg.spreading_factor = int(dr_info["sf"])
        cfg.bandwidth_khz = float(dr_info["bw"])

        cfg.coding_rate = self.combo_cr.currentText()
        cfg.adr_enabled = self.check_adr.isChecked()
        cfg.antenna_gain_dbi = self.spin_antenna_gain.value()
        cfg.cable_loss_db = self.spin_cable_loss.value()

        cfg.height_m = self.spin_height.value()
        cfg.is_indoor = self.check_indoor.isChecked()
        cfg.building_material = BuildingMaterial(self.combo_building.currentData())
        cfg.foliage_depth_m = self.spin_foliage.value()

        cfg.app_payload_bytes = self.spin_payload.value()
        cfg.packet_size_bytes = cfg.app_payload_bytes
        cfg.packet_interval_sec = self.spin_interval.value()
        cfg.confirmed_uplinks = self.check_confirmed.isChecked()
        cfg.max_retries = self.spin_retries.value()

        cfg.crystal_type = CrystalType.TCXO if self.combo_crystal.currentIndex() == 1 else CrystalType.XTAL

        self._config = cfg
        self.config_changed.emit(self._device_id, cfg)
