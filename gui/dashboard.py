"""
LPSim Results Dashboard
=========================

Tabbed results panel with PyQtGraph-embedded graphs:
  - Overview: KPIs (PDR, throughput, energy, collisions)
  - Energy: Battery drain timeline, per-device energy, state breakdown
  - Network: PDR over time, delay histogram, throughput
  - Radio: RSSI heatmap, SNR distribution, collision map
  - Log: Packet event log table

Uses PyQtGraph for ultra-fast, GPU-accelerated embedding inside PyQt5 instead of matplotlib.

Author: LPSim Team
Version: 1.1.0
"""

from __future__ import annotations

from typing import Dict, List, Optional, Any
import numpy as np

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTabWidget,
    QFrame, QGridLayout, QScrollArea, QTableWidget,
    QTableWidgetItem, QHeaderView, QSizePolicy, QPushButton,
    QFileDialog, QAbstractItemView,
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont, QColor

import pyqtgraph as pg

from gui.panels import PANEL_STYLE
from gui.error_panel import ErrorPanel

# ── Performance settings for PyQtGraph ──
pg.setConfigOption('background', '#1a1a2e')
pg.setConfigOption('foreground', '#b0b0c0')
pg.setConfigOptions(antialias=True)
pg.setConfigOption('leftButtonPan', False)


# ═══════════════════════════════════════════════════════════════════════
# KPI CARD
# ═══════════════════════════════════════════════════════════════════════


class KPICard(QFrame):
    """A single KPI display card (big number + label)."""

    def __init__(self, title: str, value: str = "—",
                 color: str = "#00bcd4", parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background: #12121a;
                border: 1px solid #2a2a4a;
                border-radius: 8px;
                border-top: 3px solid {color};
                padding: 8px;
            }}
        """)
        self.setMinimumHeight(80)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        self.title_label = QLabel(title)
        self.title_label.setStyleSheet("color: #888; font-size: 10px; background: transparent;")
        layout.addWidget(self.title_label)

        self.value_label = QLabel(value)
        self.value_label.setFont(QFont("Segoe UI", 22, QFont.Bold))
        self.value_label.setStyleSheet(f"color: {color}; background: transparent;")
        layout.addWidget(self.value_label)

    def set_value(self, value: str):
        self.value_label.setText(value)


# ═══════════════════════════════════════════════════════════════════════
# PYQTGRAPH CHART WIDGET
# ═══════════════════════════════════════════════════════════════════════


class ChartWidget(QWidget):
    """Reusable pyqtgraph chart embedded in a QWidget."""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.plot_widget = pg.PlotWidget(title=title)
        self.plot_widget.showGrid(x=True, y=True, alpha=0.3)
        self.plot_widget.getPlotItem().setTitle(title, color="#e0e0e8", size="11pt")
        layout.addWidget(self.plot_widget)

    def clear(self):
        self.plot_widget.clear()

    def refresh(self):
        # pyqtgraph handles display updates natively without tight_layout crashes
        pass


# ═══════════════════════════════════════════════════════════════════════
# RESULTS DASHBOARD
# ═══════════════════════════════════════════════════════════════════════


class ResultsDashboard(QWidget):
    """
    Tabbed results panel with KPIs and pyqtgraph charts.
    """

    export_requested = pyqtSignal(str)  # format: "csv" or "png"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(PANEL_STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # Header with export buttons
        header = QHBoxLayout()
        title = QLabel("📊 Results Dashboard")
        title.setFont(QFont("Segoe UI", 12, QFont.Bold))
        title.setStyleSheet("color: #00bcd4; padding: 4px;")
        header.addWidget(title)
        header.addStretch()

        export_csv_btn = QPushButton("📥 Export CSV")
        export_csv_btn.setStyleSheet("""
            QPushButton { background: #2a2a4a; border-radius: 4px; padding: 4px 10px; }
            QPushButton:hover { background: #3a3a5a; }
        """)
        export_csv_btn.clicked.connect(lambda: self.export_requested.emit("csv"))
        header.addWidget(export_csv_btn)

        export_png_btn = QPushButton("🖼 Export PNG")
        export_png_btn.setStyleSheet("""
            QPushButton { background: #2a2a4a; border-radius: 4px; padding: 4px 10px; }
            QPushButton:hover { background: #3a3a5a; }
        """)
        export_png_btn.clicked.connect(lambda: self.export_requested.emit("png"))
        header.addWidget(export_png_btn)

        layout.addLayout(header)

        # Tabs
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        # ── Tab 1: Overview ──
        self.overview_tab = QWidget()
        self.overview_tab.setStyleSheet("background: #1a1a2e;")
        ov_layout = QVBoxLayout(self.overview_tab)

        # KPI cards grid
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(8)

        self.kpi_pdr = KPICard("Packet Delivery Ratio", "—", "#4caf50")
        self.kpi_throughput = KPICard("Throughput", "—", "#00bcd4")
        self.kpi_energy = KPICard("Total Energy", "—", "#ff9800")
        self.kpi_collisions = KPICard("Collision Rate", "—", "#f44336")
        self.kpi_lifetime = KPICard("Network Lifetime", "—", "#9c27b0")
        self.kpi_delay = KPICard("Avg Delay", "—", "#2196f3")

        kpi_grid.addWidget(self.kpi_pdr, 0, 0)
        kpi_grid.addWidget(self.kpi_throughput, 0, 1)
        kpi_grid.addWidget(self.kpi_energy, 0, 2)
        kpi_grid.addWidget(self.kpi_collisions, 1, 0)
        kpi_grid.addWidget(self.kpi_lifetime, 1, 1)
        kpi_grid.addWidget(self.kpi_delay, 1, 2)

        ov_layout.addLayout(kpi_grid)

        # Summary chart
        self.overview_chart = ChartWidget("Packets Summary")
        ov_layout.addWidget(self.overview_chart)

        self.tabs.addTab(self.overview_tab, "📊 Overview")

        # ── Tab 2: Energy ──
        self.energy_tab = QWidget()
        self.energy_tab.setStyleSheet("background: #1a1a2e;")
        en_layout = QHBoxLayout(self.energy_tab)

        self.battery_chart = ChartWidget("Battery Levels")
        en_layout.addWidget(self.battery_chart)

        self.energy_pie_chart = ChartWidget("Energy Status (Future)")
        en_layout.addWidget(self.energy_pie_chart)

        self.tabs.addTab(self.energy_tab, "🔋 Energy")

        # ── Tab 3: Network ──
        self.network_tab = QWidget()
        self.network_tab.setStyleSheet("background: #1a1a2e;")
        net_layout = QGridLayout(self.network_tab)

        self.pdr_chart = ChartWidget("PDR Over Time")
        net_layout.addWidget(self.pdr_chart, 0, 0)

        self.delay_chart = ChartWidget("Packet Delay Distribution")
        net_layout.addWidget(self.delay_chart, 0, 1)

        self.throughput_chart = ChartWidget("Throughput Over Time")
        net_layout.addWidget(self.throughput_chart, 1, 0)

        self.per_node_chart = ChartWidget("Per-Node Packets")
        net_layout.addWidget(self.per_node_chart, 1, 1)

        self.tabs.addTab(self.network_tab, "🌐 Network")

        # ── Tab 4: Radio ──
        self.radio_tab = QWidget()
        self.radio_tab.setStyleSheet("background: #1a1a2e;")
        radio_layout = QHBoxLayout(self.radio_tab)

        self.rssi_chart = ChartWidget("RSSI Distribution (Future)")
        radio_layout.addWidget(self.rssi_chart)

        self.collision_chart = ChartWidget("Collision Timeline (Future)")
        radio_layout.addWidget(self.collision_chart)

        self.tabs.addTab(self.radio_tab, "📡 Radio")

        # ── Tab 5: Log ──
        self.log_tab = QWidget()
        self.log_tab.setStyleSheet("background: #1a1a2e;")
        log_layout = QVBoxLayout(self.log_tab)

        self.log_table = QTableWidget()
        self.log_table.setColumnCount(7)
        self.log_table.setHorizontalHeaderLabels([
            "Time (ms)", "Source", "Dest", "RSSI", "SNR",
            "Status", "Size (B)",
        ])
        self.log_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )
        self.log_table.setAlternatingRowColors(True)
        self.log_table.setSortingEnabled(True)
        self.log_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.log_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.log_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.log_table.verticalHeader().setVisible(False)
        self.log_table.setStyleSheet("""
            QTableWidget {
                background: #12121a; color: #e0e0e8;
                gridline-color: #2a2a4a; border: none;
                font-size: 11px;
            }
            QTableWidget::item {
                padding: 3px 6px;
            }
            QHeaderView::section {
                background: #1a1a2e; color: #00bcd4;
                border: 1px solid #2a2a4a; padding: 4px;
                font-weight: bold;
            }
            QTableWidget::item:selected {
                background: #00bcd4; color: #000;
            }
        """)
        log_layout.addWidget(self.log_table)

        self.tabs.addTab(self.log_tab, "📋 Log")

        # ── Tab 6: Per-Device ──
        self.per_device_tab = QWidget()
        self.per_device_tab.setStyleSheet("background: #1a1a2e;")
        pd_layout = QVBoxLayout(self.per_device_tab)

        self.per_device_table = QTableWidget()
        self.per_device_table.setColumnCount(8)
        self.per_device_table.setHorizontalHeaderLabels([
            "Device", "Type", "Sent", "Delivered", "PDR", "Energy (mJ)", "Battery %", "Relayed",
        ])
        self.per_device_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.per_device_table.setAlternatingRowColors(True)
        self.per_device_table.setSortingEnabled(True)
        self.per_device_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.per_device_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.per_device_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.per_device_table.verticalHeader().setVisible(False)
        self.per_device_table.setStyleSheet(self.log_table.styleSheet())
        pd_layout.addWidget(self.per_device_table)

        self.tabs.addTab(self.per_device_tab, "🧩 Per-Device")

        # ── Tab 7: Validation ──
        self.validation_panel = ErrorPanel()
        self.tabs.addTab(self.validation_panel, "⚠ Validation")

        # Data storage for time-series
        self.pdr_history: List[float] = []
        self.throughput_history: List[float] = []
        self.time_history: List[float] = []
        self.collision_times: List[float] = []

    def show_validation_results(self, results: List[Dict[str, Any]]):
        """Display validator outputs and focus validation tab."""
        self.validation_panel.show_results(results)
        self.tabs.setCurrentWidget(self.validation_panel)

    def update_metrics(self, metrics: Dict[str, Any]):
        """
        Update all dashboard elements from SimulationMetrics dict.
        """
        # KPI cards
        pdr = metrics.get("packet_delivery_ratio", 0) * 100
        self.kpi_pdr.set_value(f"{pdr:.1f}%")

        tp = metrics.get("throughput_bps", 0)
        if tp > 1000:
            self.kpi_throughput.set_value(f"{tp/1000:.1f} kbps")
        else:
            self.kpi_throughput.set_value(f"{tp:.0f} bps")

        energy = metrics.get("total_energy_consumed_mj", 0)
        if energy > 1000:
            self.kpi_energy.set_value(f"{energy/1000:.2f} J")
        else:
            self.kpi_energy.set_value(f"{energy:.1f} mJ")

        cr = metrics.get("collision_rate", 0) * 100
        self.kpi_collisions.set_value(f"{cr:.2f}%")

        lifetime = metrics.get("network_lifetime_hours", 0)
        if lifetime > 24:
            self.kpi_lifetime.set_value(f"{lifetime/24:.1f} days")
        else:
            self.kpi_lifetime.set_value(f"{lifetime:.1f} hrs")

        delay = metrics.get("average_delay_ms", 0)
        self.kpi_delay.set_value(f"{delay:.1f} ms")

        # Track time-series
        t = metrics.get("timestamp_ms", 0) / 1000.0
        self.time_history.append(t)
        self.pdr_history.append(pdr)
        self.throughput_history.append(tp)

        # Per-device breakdown table
        per_device = metrics.get("per_device_metrics", {})
        if per_device:
            self.per_device_table.setRowCount(0)
            for dev_id, dev_m in per_device.items():
                row = self.per_device_table.rowCount()
                self.per_device_table.insertRow(row)

                vals = [
                    dev_m.get("name", dev_id),
                    dev_m.get("type", "-"),
                    str(dev_m.get("packets_originated", 0)),
                    str(dev_m.get("packets_delivered", 0)),
                    f"{float(dev_m.get('pdr', 0.0))*100:.1f}%",
                    f"{float(dev_m.get('energy_consumed_mj', 0.0)):.2f}",
                    f"{float(dev_m.get('battery_remaining_percent', 0.0)):.1f}",
                    str(dev_m.get("packets_relayed", 0)),
                ]
                for col, text in enumerate(vals):
                    item = QTableWidgetItem(text)
                    item.setTextAlignment(Qt.AlignCenter)
                    self.per_device_table.setItem(row, col, item)

    def update_charts(self, metrics: Dict[str, Any],
                      battery_data: Optional[Dict] = None,
                      delay_samples: Optional[List[float]] = None,
                      packet_log: Optional[List[Dict]] = None):
        """
        Refresh all charts with current data using pyqtgraph.
        """
        # ── Overview chart ──
        try:
            self.overview_chart.clear()
            sent = metrics.get("total_packets_sent", 0)
            recv = metrics.get("total_packets_received", 0)
            coll = metrics.get("total_packets_collided", 0)
            lost = metrics.get("total_packets_lost", 0)
            
            x = [1, 2, 3, 4]
            y = [sent, recv, coll, lost]
            
            # Using PlotDataItem with stepMode=False for bars 
            # or BarGraphItem
            bg1 = pg.BarGraphItem(x=x, height=y, width=0.6, brushes=['#00bcd4', '#4caf50', '#f44336', '#ff9800'])
            self.overview_chart.plot_widget.addItem(bg1)
            
            axis = self.overview_chart.plot_widget.getAxis('bottom')
            axis.setTicks([[(1, 'Sent'), (2, 'Received'), (3, 'Collided'), (4, 'Lost')]])
        except Exception:
            pass

        # ── PDR over time ──
        try:
            if len(self.time_history) > 1:
                self.pdr_chart.clear()
                self.pdr_chart.plot_widget.plot(self.time_history, self.pdr_history, pen=pg.mkPen('#4caf50', width=2))
                self.pdr_chart.plot_widget.setLabel('bottom', "Time (s)")
                self.pdr_chart.plot_widget.setLabel('left', "PDR (%)")
                self.pdr_chart.plot_widget.setYRange(0, 105)
        except Exception:
            pass

        # ── Throughput over time ──
        try:
            if len(self.time_history) > 1:
                self.throughput_chart.clear()
                self.throughput_chart.plot_widget.plot(self.time_history, self.throughput_history, pen=pg.mkPen('#00bcd4', width=2))
                self.throughput_chart.plot_widget.setLabel('bottom', "Time (s)")
                self.throughput_chart.plot_widget.setLabel('left', "bps")
        except Exception:
            pass

        # ── Delay histogram ──
        try:
            if delay_samples and len(delay_samples) > 0:
                self.delay_chart.clear()
                y, x = np.histogram(delay_samples, bins=30)
                # PyQtGraph BarGraphItem
                bg = pg.BarGraphItem(x0=x[:-1], x1=x[1:], height=y, brush='#2196f3')
                self.delay_chart.plot_widget.addItem(bg)
                self.delay_chart.plot_widget.setLabel('bottom', "Delay (ms)")
                self.delay_chart.plot_widget.setLabel('left', "Count")
        except Exception:
            pass

        # ── Battery drain ──
        try:
            if battery_data:
                self.battery_chart.clear()
                colors_cycle = ['#00bcd4', '#4caf50', '#ff9800', '#f44336', '#9c27b0', '#2196f3']
                y_pos = list(range(len(battery_data)))
                pcts = list(battery_data.values())
                brushes = [colors_cycle[i % len(colors_cycle)] for i in range(len(battery_data))]
                
                bg = pg.BarGraphItem(x=y_pos, height=pcts, width=0.6, brushes=brushes)
                self.battery_chart.plot_widget.addItem(bg)
                self.battery_chart.plot_widget.setLabel('left', "Battery %")
                self.battery_chart.plot_widget.setYRange(0, 105)
                
                axis = self.battery_chart.plot_widget.getAxis('bottom')
                labels = [(i, name[:12]) for i, name in enumerate(battery_data.keys())]
                axis.setTicks([labels])
        except Exception:
            pass

        # ── Per-node packets ──
        try:
            per_node = metrics.get("per_node_energy", {})
            if per_node:
                self.per_node_chart.clear()
                names = [n[:12] for n in per_node.keys()]
                values = list(per_node.values())
                x = list(range(len(names)))
                bg = pg.BarGraphItem(x=x, height=values, width=0.6, brush='#ff9800')
                self.per_node_chart.plot_widget.addItem(bg)
                self.per_node_chart.plot_widget.setLabel('left', "Energy (mJ)")
                
                axis = self.per_node_chart.plot_widget.getAxis('bottom')
                axis.setTicks([[(i, name) for i, name in enumerate(names)]])
        except Exception:
            pass

    def add_log_entry(self, packet_info: Dict[str, Any]):
        """Add a packet event to the log table."""
        sorting_enabled = self.log_table.isSortingEnabled()
        if sorting_enabled:
            self.log_table.setSortingEnabled(False)

        row = self.log_table.rowCount()
        self.log_table.insertRow(row)

        time_ms = packet_info.get("timestamp_ms", 0)
        source = packet_info.get("source_id", "—")[:15]
        dest = packet_info.get("destination_id", "—")[:15]
        rssi = packet_info.get("rssi_dbm", 0)
        snr = packet_info.get("snr_db", 0)
        size = packet_info.get("size_bytes", 0)

        if packet_info.get("collided"):
            status = "COLLIDED"
            status_color = QColor(244, 67, 54)
        elif packet_info.get("error"):
            status = "ERROR"
            status_color = QColor(255, 152, 0)
        elif packet_info.get("received"):
            status = "OK"
            status_color = QColor(76, 175, 80)
        else:
            status = "TX"
            status_color = QColor(0, 188, 212)

        items = [
            f"{time_ms:.1f}", source, dest,
            f"{rssi:.0f}", f"{snr:.1f}", status, str(size),
        ]

        for col, text in enumerate(items):
            item = QTableWidgetItem(text)
            item.setForeground(status_color if col == 5 else QColor(220, 220, 230))
            item.setTextAlignment(Qt.AlignCenter)
            self.log_table.setItem(row, col, item)

        if sorting_enabled:
            self.log_table.setSortingEnabled(True)
        self.log_table.scrollToBottom()

    def clear_all(self):
        """Reset all charts and data."""
        self.pdr_history.clear()
        self.throughput_history.clear()
        self.time_history.clear()
        self.collision_times.clear()

        self.log_table.setRowCount(0)
        self.per_device_table.setRowCount(0)

        for chart in [self.overview_chart, self.battery_chart,
                      self.energy_pie_chart, self.pdr_chart,
                      self.delay_chart, self.throughput_chart,
                      self.per_node_chart, self.rssi_chart,
                      self.collision_chart]:
            chart.clear()

        self.kpi_pdr.set_value("—")
        self.kpi_throughput.set_value("—")
        self.kpi_energy.set_value("—")
        self.kpi_collisions.set_value("—")
        self.kpi_lifetime.set_value("—")
        self.kpi_delay.set_value("—")
