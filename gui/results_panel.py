"""Results panel compatibility layer for the task-based GUI API."""

from __future__ import annotations

import csv
import json
from typing import Dict, Any, List, Optional

from gui.dashboard import ResultsDashboard


class ResultsPanel(ResultsDashboard):
    """
    Wrapper around the existing dashboard with task-oriented method names.
    """

    def update_graphs(self, metrics: Dict[str, Any]):
        self.update_metrics(metrics)
        self.update_charts(metrics, battery_data=metrics.get("per_node_battery_percent", {}))

    def log_packet(self, packet_info: Dict[str, Any]):
        self.add_log_entry(packet_info)

    def add_packet_event(self, packet_info: Dict[str, Any]):
        self.add_log_entry(packet_info)

    def clear_log(self):
        self.log_table.setRowCount(0)

    def set_filter(self, device_id=None, status=None):
        """Filter packet log rows by source/destination and status text."""
        for row in range(self.log_table.rowCount()):
            src = self.log_table.item(row, 1).text() if self.log_table.item(row, 1) else ""
            dst = self.log_table.item(row, 2).text() if self.log_table.item(row, 2) else ""
            st = self.log_table.item(row, 5).text() if self.log_table.item(row, 5) else ""

            visible = True
            if device_id is not None:
                visible = visible and (device_id in src or device_id in dst)
            if status is not None:
                visible = visible and (status.lower() in st.lower())
            self.log_table.setRowHidden(row, not visible)

    def update_summary(self, metrics: Dict[str, Any]):
        self.update_metrics(metrics)

    def add_violation(self, violation: Dict[str, Any]):
        row = {
            "timestamp_ms": violation.get("time_ms", 0.0),
            "source_id": violation.get("device_id", "-"),
            "destination_id": "REG",
            "rssi_dbm": 0.0,
            "snr_db": 0.0,
            "size_bytes": 0,
            "error": True,
            "received": False,
            "collided": False,
        }
        self.add_log_entry(row)

    def update_duty_cycles(self, _duty_data: Dict[str, Any]):
        # Dedicated duty gauge tab is not available in the legacy dashboard yet.
        pass

    def update_recommendations(self, _recommendations: List[str]):
        # Reserved for upcoming regulatory tab expansion.
        pass

    def clear(self):
        self.clear_all()

    def export_graphs(self, _filepath: str):
        # Export is driven by dashboard export signals handled by main window.
        pass

    def export_log(self, filepath: str):
        if not filepath:
            return
        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            headers = [self.log_table.horizontalHeaderItem(i).text() for i in range(self.log_table.columnCount())]
            writer.writerow(headers)
            for row in range(self.log_table.rowCount()):
                if self.log_table.isRowHidden(row):
                    continue
                writer.writerow([
                    self.log_table.item(row, col).text() if self.log_table.item(row, col) else ""
                    for col in range(self.log_table.columnCount())
                ])

    def export_summary(self, filepath: str):
        if not filepath:
            return
        summary = {
            "pdr": self.kpi_pdr.value_label.text(),
            "throughput": self.kpi_throughput.value_label.text(),
            "energy": self.kpi_energy.value_label.text(),
            "collisions": self.kpi_collisions.value_label.text(),
            "lifetime": self.kpi_lifetime.value_label.text(),
            "delay": self.kpi_delay.value_label.text(),
        }
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
