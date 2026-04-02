"""Property panel compatibility layer for the task-based GUI API."""

from __future__ import annotations

from typing import Dict, Any, Optional

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QGroupBox, QLabel

from core.models import DeviceConfig, WirelessTechnology
from gui.panels import PropertyPanel as LegacyPropertyPanel
from gui.lorawan_properties import LoRaWANDevicePropertiesWidget


class PropertyPanel(LegacyPropertyPanel):
    """
    Wraps the existing property panel and adapts signal semantics.

    Legacy panel emits granular changes as (device_id, changed_fields).
    Task-oriented API expects a full DeviceConfig object snapshot.
    """

    property_changed = pyqtSignal(object)  # DeviceConfig

    def __init__(self, parent=None):
        super().__init__(parent)
        self.config_changed.connect(self._on_legacy_config_changed)

        # Real-world LoRaWAN editor sits below legacy controls and is
        # shown only when LoRa/LoRaWAN technologies are selected.
        self.lorawan_title = QLabel("LoRaWAN Real-World Settings")
        self.lorawan_title.setStyleSheet("color: #00bcd4; font-weight: bold; padding: 4px 0;")
        self.lorawan_widget = LoRaWANDevicePropertiesWidget(self)
        self.lorawan_widget.config_changed.connect(self._on_lorawan_config_changed)

        layout = self.layout()
        if layout is not None:
            layout.addWidget(self.lorawan_title)
            layout.addWidget(self.lorawan_widget)

        self.lorawan_title.hide()
        self.lorawan_widget.hide()

    def _on_legacy_config_changed(self, _device_id: str, _changed: Dict[str, Any]):
        if self.current_device is not None:
            self._sync_lorawan_visibility(self.current_device)
            self.property_changed.emit(self.current_device)

    def _on_lorawan_config_changed(self, _device_id: str, config: DeviceConfig):
        if self.current_device is None:
            return
        self.current_device = config
        self.property_changed.emit(self.current_device)

    def _sync_lorawan_visibility(self, config: Optional[DeviceConfig]):
        is_lora_family = bool(
            config and config.technology in (WirelessTechnology.LORA, WirelessTechnology.LORAWAN)
        )
        self.lorawan_title.setVisible(is_lora_family)
        self.lorawan_widget.setVisible(is_lora_family)
        if is_lora_family and config is not None:
            self.lorawan_widget.load_config(config.id, config)

    def load_device(self, config: DeviceConfig):
        super().load_device(config)
        self._sync_lorawan_visibility(config)

    def clear(self):
        super().clear()
        self.lorawan_title.hide()
        self.lorawan_widget.hide()

    def update_metrics(self, metrics_dict: Dict[str, Any]):
        """Update live metric labels when the selected device has metric data."""
        if not self.current_device:
            return

        per_node_energy = metrics_dict.get("per_node_energy", {})
        per_node_battery = metrics_dict.get("per_node_battery_percent", {})

        if self.current_device.id in per_node_energy:
            self.current_device.total_energy_consumed_mj = float(
                per_node_energy[self.current_device.id]
            )
        if self.current_device.id in per_node_battery:
            pct = float(per_node_battery[self.current_device.id])
            self.current_device.battery_remaining_mah = (
                self.current_device.battery_capacity_mah * pct / 100.0
            )

        self.update_runtime_stats(self.current_device)

    def set_beginner_mode(self, beginner: bool):
        """Hide or show advanced sections."""
        groups = self.findChildren(QGroupBox)
        for group in groups:
            title = (group.title() or "").strip().lower()
            if beginner and title in {"protocol", "energy", "status"}:
                group.setVisible(False)
            else:
                group.setVisible(True)

    # Compatibility methods requested by task specification.
    def _on_technology_changed(self, _tech_name):
        pass

    def _on_profile_changed(self, _profile_name):
        pass

    def _on_battery_changed(self, _battery_name):
        pass

    def _on_any_value_changed(self):
        if self.current_device is not None:
            self.property_changed.emit(self.current_device)

    def _validate_field(self, field_name, value) -> bool:
        if field_name == "tx_power_dbm":
            return -30.0 <= float(value) <= 30.0
        if field_name == "frequency_mhz":
            return 100.0 <= float(value) <= 6000.0
        if field_name == "packet_interval_sec":
            return float(value) > 0.0
        return True
