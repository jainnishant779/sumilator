"""
LPSim — Low-Power IoT Network Simulator
==========================================

Final integrated main window bringing together:
  - Canvas + Device Palette + Property Panel
  - Simulation Controls + DES Engine
  - Results Dashboard
  - Menu bar (File, Simulation, Labs, Help)
  - Status bar with live metrics
  - Beginner / Advanced mode toggle

Launch command:
  python main.py

Author: LPSim Team
Version: 1.0.0
"""

import sys
import os
import json
from datetime import datetime

# Ensure PYTHONPATH includes project root
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QSplitter, QMenuBar, QMenu, QAction, QStatusBar, QLabel,
    QFileDialog, QMessageBox, QDockWidget, QToolBar, QTabWidget,
    QSizePolicy, QActionGroup, QDialog, QPushButton,
    QFormLayout, QComboBox, QSpinBox, QDialogButtonBox,
)
from PyQt5.QtCore import Qt, QTimer, pyqtSlot, QSize, QProcess
from PyQt5.QtGui import QFont, QColor, QIcon, QPalette, QBrush, QPen

from core.models import (
    DeviceConfig, Connection, DeviceType, DeviceState,
    WirelessTechnology, REAL_DEVICE_PROFILES,
)
from core.engine import SimulationEngine, SimulationThread
from core.validator import ConfigValidator
from gui.canvas import NetworkScene, NetworkView, DEVICE_COLORS
from gui.panels import DevicePalette, ConnectionListPanel
from gui.properties import PropertyPanel
from gui.controls import SimulationControls
from gui.dashboard import ResultsDashboard
from gui.environment_dialog import EnvironmentDialog, EnvironmentSettings
from gui.theme import apply_theme
from utils.project import ProjectManager, DataExporter, LabManager


# ═══════════════════════════════════════════════════════════════════════
# GLOBAL STYLESHEET
# ═══════════════════════════════════════════════════════════════════════

DARK_STYLE = """
QMainWindow {
    background-color: #12121a;
}
QMenuBar {
    background-color: #0a0a14;
    color: #e0e0e8;
    border-bottom: 1px solid #2a2a4a;
    padding: 2px;
    font-size: 12px;
}
QMenuBar::item:selected {
    background-color: #2a2a4a;
}
QMenu {
    background-color: #1a1a2e;
    color: #e0e0e8;
    border: 1px solid #2a2a4a;
}
QMenu::item:selected {
    background-color: #00bcd4;
    color: #000;
}
QMenu::separator {
    height: 1px;
    background: #2a2a4a;
    margin: 4px 10px;
}
QStatusBar {
    background-color: #0a0a14;
    color: #888;
    border-top: 1px solid #2a2a4a;
    font-size: 11px;
}
QToolBar {
    background-color: #12121a;
    border: none;
    spacing: 4px;
    padding: 2px;
}
QToolBar QToolButton {
    background: #2a2a4a;
    border: 1px solid #3a3a5a;
    border-radius: 4px;
    padding: 4px 8px;
    color: #e0e0e8;
    font-size: 13px;
    min-width: 32px;
    min-height: 32px;
}
QToolBar QToolButton:hover {
    background: #3a3a5a;
    border-color: #00bcd4;
}
QToolBar QToolButton:checked {
    background: #00bcd4;
    color: #000;
}
QDockWidget {
    color: #e0e0e8;
    titlebar-close-icon: none;
}
QDockWidget::title {
    background: #1a1a2e;
    border: 1px solid #2a2a4a;
    padding: 4px;
    font-weight: bold;
}
QSplitter::handle {
    background: #2a2a4a;
    width: 2px;
    height: 2px;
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
# MAIN WINDOW
# ═══════════════════════════════════════════════════════════════════════


class LPSimMainWindow(QMainWindow):
    """
    Main application window for LPSim.

    Layout:
    ┌──────────────────────────────────────────────────────────┐
    │ Menu Bar                                                  │
    ├──────────┬───────────────────────────────┬───────────────┤
    │ Device   │                               │ Property      │
    │ Palette  │     Network Canvas            │ Panel         │
    │          │                               │               │
    │          │                               ├───────────────┤
    │          │                               │ Connections   │
    ├──────────┴───────────────────────────────┴───────────────┤
    │ Simulation Controls                                       │
    ├──────────────────────────────────────────────────────────┤
    │ Results Dashboard (Tabbed)                                │
    ├──────────────────────────────────────────────────────────┤
    │ Status Bar                                                │
    └──────────────────────────────────────────────────────────┘
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("LPSim — IoT Network Simulator v1.0")
        
        # Auto-detect screen size and layout
        from PyQt5.QtWidgets import QDesktopWidget
        screen = QDesktopWidget().availableGeometry()
        w = int(screen.width() * 0.90)
        h = int(screen.height() * 0.90)
        
        self.setMinimumSize(1024, 768)
        self.resize(w, h)
        self.move(int((screen.width() - w) / 2), int((screen.height() - h) / 2))

        # State
        self.project_filepath: str = ""
        self.is_advanced_mode: bool = True
        self.metrics_history = []
        self.selected_device_id: str = ""
        self.chart_update_counter = 0
        self.research_process = None
        self._research_output_buffer = ""
        self._last_research_output_dir = ""
        self.environment_settings = EnvironmentSettings()

        # ── Core components ──
        self.engine = SimulationEngine()
        self.sim_thread = None
        self.lab_manager = LabManager()

        # ── Build UI ──
        self._build_canvas()
        self._build_panels()
        self._build_controls()
        self._build_dashboard()
        self._build_layout()
        self._build_menus()
        self._build_toolbar()
        self._build_statusbar()
        self._connect_signals()

        # App-level theme is applied in main() for consistent styling.

        # Update timer for status bar
        self._status_timer = QTimer()
        self._status_timer.timeout.connect(self._update_status)
        self._status_timer.start(500)

    # ═════════════════════════════════════════════════════════
    # UI CONSTRUCTION
    # ═════════════════════════════════════════════════════════

    def _build_canvas(self):
        self.scene = NetworkScene()
        self.canvas_view = NetworkView(self.scene)

    def _build_panels(self):
        self.palette_panel = DevicePalette()
        self.property_panel = PropertyPanel()
        self.connection_panel = ConnectionListPanel()

        self.property_window = QDialog(self)
        self.property_window.setWindowTitle("Device Properties (Esc to close)")
        self.property_window.setModal(False)
        self.property_window.setWindowFlag(Qt.WindowCloseButtonHint, True)
        self.property_window.resize(460, 760)
        self.property_window.setMinimumWidth(380)
        self.property_window.hide()

        property_window_layout = QVBoxLayout(self.property_window)
        property_window_layout.setContentsMargins(0, 0, 0, 8)
        property_window_layout.setSpacing(8)

        self.property_window_panel = PropertyPanel()
        property_window_layout.addWidget(self.property_window_panel)

        close_row = QHBoxLayout()
        close_row.setContentsMargins(8, 0, 8, 0)
        close_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.setToolTip("Close properties window (Esc)")
        close_btn.clicked.connect(self.property_window.close)
        close_row.addWidget(close_btn)
        property_window_layout.addLayout(close_row)

    def _build_controls(self):
        self.sim_controls = SimulationControls()

    def _build_dashboard(self):
        self.dashboard = ResultsDashboard()

    def _build_layout(self):
        """Assemble the main window layout."""
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Top area: palette + canvas + property panel
        top_splitter = QSplitter(Qt.Horizontal)
        self._top_splitter = top_splitter

        top_splitter.addWidget(self.palette_panel)
        top_splitter.addWidget(self.canvas_view)

        # Right panel: property + connections stacked
        right_panel = QWidget()
        self._right_panel = right_panel
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        self.property_panel.setMinimumWidth(260)
        right_layout.addWidget(self.property_panel, stretch=3)
        right_layout.addWidget(self.connection_panel, stretch=1)
        top_splitter.addWidget(right_panel)

        top_splitter.setSizes([200, 800, 280])

        # Main vertical splitter: top area + dashboard
        v_splitter = QSplitter(Qt.Vertical)
        v_splitter.addWidget(top_splitter)

        # Bottom: controls + dashboard
        bottom_widget = QWidget()
        bottom_layout = QVBoxLayout(bottom_widget)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(0)
        bottom_layout.addWidget(self.sim_controls)
        bottom_layout.addWidget(self.dashboard)
        v_splitter.addWidget(bottom_widget)

        v_splitter.setSizes([550, 350])

        main_layout.addWidget(v_splitter)

    def _build_menus(self):
        """Build menu bar."""
        menubar = self.menuBar()

        # ── File menu ──
        file_menu = menubar.addMenu("&File")

        new_act = QAction("🆕 New Project", self)
        new_act.setShortcut("Ctrl+N")
        new_act.triggered.connect(self._on_new_project)
        file_menu.addAction(new_act)

        open_act = QAction("📂 Open...", self)
        open_act.setShortcut("Ctrl+O")
        open_act.triggered.connect(self._on_open)
        file_menu.addAction(open_act)

        save_act = QAction("💾 Save", self)
        save_act.setShortcut("Ctrl+S")
        save_act.triggered.connect(self._on_save)
        file_menu.addAction(save_act)

        save_as_act = QAction("💾 Save As...", self)
        save_as_act.setShortcut("Ctrl+Shift+S")
        save_as_act.triggered.connect(self._on_save_as)
        file_menu.addAction(save_as_act)

        file_menu.addSeparator()

        export_csv_act = QAction("📥 Export Results CSV...", self)
        export_csv_act.triggered.connect(self._on_export_csv)
        file_menu.addAction(export_csv_act)

        export_topo_act = QAction("📥 Export Topology JSON...", self)
        export_topo_act.triggered.connect(self._on_export_topology)
        file_menu.addAction(export_topo_act)

        file_menu.addSeparator()

        exit_act = QAction("❌ Exit", self)
        exit_act.setShortcut("Ctrl+Q")
        exit_act.triggered.connect(self.close)
        file_menu.addAction(exit_act)

        # ── Simulation menu ──
        sim_menu = menubar.addMenu("&Simulation")

        run_act = QAction("▶ Run", self)
        run_act.setShortcut("F5")
        run_act.setStatusTip("Start simulation")
        run_act.triggered.connect(self._on_run_simulation)
        sim_menu.addAction(run_act)

        stop_act = QAction("⏹ Stop", self)
        stop_act.setShortcut("Shift+F5")
        stop_act.setStatusTip("Stop simulation")
        stop_act.triggered.connect(self._on_stop_simulation)
        sim_menu.addAction(stop_act)

        pause_act = QAction("⏸ Pause/Resume", self)
        pause_act.setShortcut("Space")
        pause_act.setStatusTip("Pause or resume simulation")
        pause_act.triggered.connect(self._on_pause_simulation)
        sim_menu.addAction(pause_act)

        sim_menu.addSeparator()

        connect_act = QAction("🔗 Connect Mode", self)
        connect_act.setShortcut("C")
        connect_act.setStatusTip("Connect two devices by clicking them")
        connect_act.triggered.connect(self._on_connect_mode)
        sim_menu.addAction(connect_act)

        auto_connect_act = QAction("⚡ Auto-Connect All", self)
        auto_connect_act.setStatusTip("Connect each node to its nearest gateway")
        auto_connect_act.triggered.connect(self._on_auto_connect)
        sim_menu.addAction(auto_connect_act)

        sim_menu.addSeparator()

        env_act = QAction("🌍 Environment Settings...", self)
        env_act.setStatusTip("Configure propagation, weather, and collision settings")
        env_act.triggered.connect(self._on_open_environment_settings)
        sim_menu.addAction(env_act)

        validate_act = QAction("⚡ Validate Configuration", self)
        validate_act.setShortcut("F6")
        validate_act.setStatusTip("Run preflight validation and show actionable issues")
        validate_act.triggered.connect(self._on_validate_configuration)
        sim_menu.addAction(validate_act)

        # ── Labs menu ──
        labs_menu = menubar.addMenu("🧪 &Labs")

        for lab in self.lab_manager.get_lab_list():
            lab_act = QAction(f"{lab['id']}: {lab['title']}", self)
            lab_id = lab["id"]
            lab_act.triggered.connect(lambda checked, lid=lab_id: self._on_load_lab(lid))
            labs_menu.addAction(lab_act)

        # ── Research menu ──
        research_menu = menubar.addMenu("&Research")

        run_research_act = QAction("Run Research Study...", self)
        run_research_act.setShortcut("Alt+R")
        run_research_act.setStatusTip("Run headless research studies")
        run_research_act.triggered.connect(self._on_run_research_dialog)
        research_menu.addAction(run_research_act)

        open_research_output_act = QAction("Open Last Research Output", self)
        open_research_output_act.setStatusTip("Open folder of latest research output")
        open_research_output_act.triggered.connect(self._on_open_research_output)
        research_menu.addAction(open_research_output_act)

        # ── View menu ──
        view_menu = menubar.addMenu("&View")

        mode_group = QActionGroup(self)
        beginner_act = QAction("🟢 Beginner Mode", self, checkable=True)
        advanced_act = QAction("🔴 Advanced Mode", self, checkable=True)
        advanced_act.setChecked(True)
        mode_group.addAction(beginner_act)
        mode_group.addAction(advanced_act)
        beginner_act.triggered.connect(lambda: self._set_mode(False))
        advanced_act.triggered.connect(lambda: self._set_mode(True))
        view_menu.addAction(beginner_act)
        view_menu.addAction(advanced_act)

        view_menu.addSeparator()

        open_props_window_act = QAction("Open Properties Window", self)
        open_props_window_act.setShortcut("Alt+P")
        open_props_window_act.setStatusTip(
            "Open popup properties window for selected device"
        )
        open_props_window_act.triggered.connect(self._open_properties_window)
        view_menu.addAction(open_props_window_act)

        fit_act = QAction("🔍 Fit All", self)
        fit_act.setShortcut("Ctrl+0")
        fit_act.triggered.connect(self.canvas_view.fit_all)
        view_menu.addAction(fit_act)

        reset_zoom_act = QAction("🔍 Reset Zoom", self)
        reset_zoom_act.setShortcut("Ctrl+1")
        reset_zoom_act.triggered.connect(self.canvas_view.reset_zoom)
        view_menu.addAction(reset_zoom_act)

        # ── Help menu ──
        help_menu = menubar.addMenu("&Help")

        about_act = QAction("About LPSim", self)
        about_act.triggered.connect(self._on_about)
        help_menu.addAction(about_act)

        shortcuts_act = QAction("Keyboard Shortcuts", self)
        shortcuts_act.setShortcut("F1")
        shortcuts_act.setStatusTip("Show common LPSim keyboard shortcuts")
        shortcuts_act.triggered.connect(self._on_keyboard_shortcuts)
        help_menu.addAction(shortcuts_act)

    def _build_toolbar(self):
        """Build quick-access toolbar."""
        toolbar = QToolBar("Quick Actions")
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(24, 24))
        self.addToolBar(toolbar)

        actions = [
            ("🔗", "Connect Mode (C)", self._on_connect_mode),
            ("⚡", "Auto-Connect All", self._on_auto_connect),
            ("🗑", "Clear All", self._on_clear_all),
            ("🔍", "Fit All (Ctrl+0)", self.canvas_view.fit_all),
        ]

        for text, tooltip, callback in actions:
            act = QAction(text, self)
            act.setToolTip(tooltip)
            act.setStatusTip(tooltip)
            act.triggered.connect(callback)
            toolbar.addAction(act)

    def _build_statusbar(self):
        """Build status bar with live metrics."""
        self.status_bar = self.statusBar()

        self.status_devices = QLabel("Devices: 0")
        self.status_connections = QLabel("Links: 0")
        self.status_runtime = QLabel("State: Idle")
        self.status_packets = QLabel("Packets: 0/0")
        self.status_pdr = QLabel("PDR: —")
        self.status_energy = QLabel("Energy: —")

        for label in [self.status_devices, self.status_connections,
                      self.status_runtime,
                      self.status_packets, self.status_pdr, self.status_energy]:
            label.setStyleSheet("padding: 0 10px; color: #616161;")
            self.status_bar.addPermanentWidget(label)

    # ═════════════════════════════════════════════════════════
    # SIGNAL CONNECTIONS
    # ═════════════════════════════════════════════════════════

    def _connect_signals(self):
        """Wire up all signals between components."""

        # Canvas → Property Panel
        self.scene.device_selected.connect(self._on_device_selected)
        self.scene.device_double_clicked.connect(
            self._on_device_properties_requested
        )
        self.scene.device_added.connect(self._on_device_added)
        self.scene.connection_added.connect(self._on_connection_added)

        # Palette → Canvas
        self.palette_panel.device_clicked.connect(self._on_palette_device_clicked)

        # Property Panel → Canvas
        self.property_panel.config_changed.connect(self._on_config_changed)
        self.property_window_panel.config_changed.connect(self._on_config_changed)

        # Simulation Controls
        self.sim_controls.play_clicked.connect(self._on_run_simulation)
        self.sim_controls.pause_clicked.connect(self._on_pause_simulation)
        self.sim_controls.stop_clicked.connect(self._on_stop_simulation)
        self.sim_controls.step_clicked.connect(self._on_step_simulation)
        self.sim_controls.speed_changed.connect(self._on_speed_changed)
        self.sim_controls.duration_changed.connect(self._on_duration_changed)
        self.sim_controls.energy_tier_changed.connect(self._on_energy_tier_changed)

        # Engine signals
        self.engine.time_tick.connect(self._on_time_tick)
        self.engine.metrics_updated.connect(self._on_metrics_updated)
        self.engine.packet_transmitted.connect(self._on_packet_tx)
        self.engine.packet_received.connect(self._on_packet_rx)
        self.engine.packet_collided.connect(self._on_packet_collided)
        self.engine.device_state_changed.connect(self._on_device_state_changed)
        self.engine.device_died.connect(self._on_device_died)
        self.engine.simulation_finished.connect(self._on_simulation_finished)
        self.engine.log_message.connect(self._on_log_message)

        # Dashboard export
        self.dashboard.export_requested.connect(self._on_dashboard_export)

    # ═════════════════════════════════════════════════════════
    # SLOT HANDLERS
    # ═════════════════════════════════════════════════════════

    @pyqtSlot(str)
    def _on_device_selected(self, device_id: str):
        dev = self.scene.devices.get(device_id)
        if not dev:
            return

        self.selected_device_id = device_id
        self._ensure_property_panel_visible()
        self._sync_property_views(dev)
        self.statusBar().showMessage(f"Selected {dev.name}", 2000)

    @pyqtSlot(str)
    def _on_device_properties_requested(self, device_id: str):
        self._on_device_selected(device_id)
        self._open_properties_window()

    def _open_properties_window(self):
        if not self.selected_device_id:
            QMessageBox.information(
                self,
                "No Device Selected",
                "Select a device first, then open the Properties Window.",
            )
            return

        dev = self.scene.devices.get(self.selected_device_id)
        if not dev:
            QMessageBox.information(
                self,
                "No Device Selected",
                "The selected device no longer exists.",
            )
            self._clear_property_views()
            return

        self._sync_property_views(dev, source=self.property_panel)
        self.property_window.show()
        self.property_window.raise_()
        self.property_window.activateWindow()
        self.statusBar().showMessage(
            f"Properties window opened for {dev.name}", 2000
        )

    def _sync_property_views(self, device: DeviceConfig, source=None):
        """Keep side panel and popup panel synchronized safely."""
        if source is self.property_panel:
            self.property_window_panel.load_device(device)
            return

        if source is self.property_window_panel:
            self.property_panel.load_device(device)
            return

        # Default behavior for single-click selection: side panel only.
        self.property_panel.load_device(device)

    def _clear_property_views(self):
        self.selected_device_id = ""
        self.property_panel.clear()
        self.property_window_panel.clear()

    def _ensure_property_panel_visible(self):
        """Force property panel area to be visible when a device is selected."""
        self.property_panel.show()
        if hasattr(self, "_right_panel"):
            self._right_panel.show()

        if not hasattr(self, "_top_splitter"):
            return

        sizes = self._top_splitter.sizes()
        if len(sizes) != 3:
            return

        palette_w, canvas_w, right_w = sizes
        min_right = 280
        if right_w >= min_right:
            return

        deficit = min_right - right_w
        # Borrow mostly from canvas, then from palette if needed.
        take_from_canvas = min(deficit, max(0, canvas_w - 420))
        canvas_w -= take_from_canvas
        deficit -= take_from_canvas

        if deficit > 0:
            take_from_palette = min(deficit, max(0, palette_w - 140))
            palette_w -= take_from_palette
            deficit -= take_from_palette

        right_w = min_right - deficit
        self._top_splitter.setSizes([palette_w, canvas_w, right_w])

    @pyqtSlot(str)
    def _on_device_added(self, device_id: str):
        self._update_status()

    @pyqtSlot(str)
    def _on_connection_added(self, conn_id: str):
        conn = self.scene.connections.get(conn_id)
        if conn:
            dev_a = self.scene.devices.get(conn.device_a_id)
            dev_b = self.scene.devices.get(conn.device_b_id)
            if dev_a and dev_b:
                self.connection_panel.add_connection(
                    conn_id,
                    dev_a.name, dev_b.name,
                    conn.rssi_dbm, conn.distance_m,
                )
        self._update_status()

    @pyqtSlot(str)
    def _on_palette_device_clicked(self, profile_name: str):
        """Place device at center of view when clicked (not dragged)."""
        center = self.canvas_view.mapToScene(
            self.canvas_view.viewport().rect().center()
        )
        config = DeviceConfig(
            name=profile_name.split("(")[0].strip(),
            x=center.x(), y=center.y(),
        )
        if profile_name in REAL_DEVICE_PROFILES:
            config.apply_profile(profile_name)
        self.scene.add_device(config)

    @pyqtSlot(str, dict)
    def _on_config_changed(self, device_id: str, changes: dict):
        item = self.scene.device_items.get(device_id)
        if item:
            if "name" in changes:
                item.update_name(changes["name"])

            if "x" in changes or "y" in changes:
                x = changes.get("x", item.config.x)
                y = changes.get("y", item.config.y)
                item.setPos(x, y)

            if "device_type" in changes:
                dev_type = changes["device_type"]
                color = DEVICE_COLORS.get(dev_type, QColor(150, 150, 150))
                item.base_color = color
                item.setBrush(QBrush(color))
                item.setPen(QPen(color.lighter(130), 2))
                if hasattr(item, "type_label") and hasattr(item, "_get_type_letter"):
                    item.type_label.setPlainText(item._get_type_letter())
                    br = item.type_label.boundingRect()
                    item.type_label.setPos(-br.width() / 2, -br.height() / 2)

        self.scene.update_all_connections()
        dev = self.scene.devices.get(device_id)
        if dev:
            self._sync_property_views(dev, source=self.sender())
        self._update_status()

    @pyqtSlot(float)
    def _on_time_tick(self, sim_time_ms: float):
        self.sim_controls.update_time_display(
            sim_time_ms, self.engine.events_processed
        )
        duration = self.sim_controls.duration_spin.value() * 1000.0
        if duration > 0:
            pct = min(100, sim_time_ms / duration * 100)
            self.sim_controls.update_progress(pct)

    @pyqtSlot(dict)
    def _on_metrics_updated(self, metrics: dict):
        self.metrics_history.append(metrics)
        self.dashboard.update_metrics(metrics)
        self._update_status()

        self.chart_update_counter += 1
        if self.chart_update_counter % 5 == 0:
            battery_data = metrics.get("per_node_battery_percent", {})
            self.dashboard.update_charts(
                metrics,
                battery_data=battery_data,
                delay_samples=self.engine.delay_samples,
                packet_log=self.engine.packet_log,
            )

        # Update battery bars on canvas
        for dev_id, pct in metrics.get("per_node_battery_percent", {}).items():
            self.scene.update_device_battery(dev_id, pct)

    @pyqtSlot(dict)
    def _on_packet_tx(self, pkt: dict):
        self.dashboard.add_log_entry(pkt)

    @pyqtSlot(dict)
    def _on_packet_rx(self, pkt: dict):
        source = pkt.get("source_id", "")
        dest = pkt.get("destination_id", "")
        if source and dest:
            self.scene.animate_packet(source, dest, QColor(76, 175, 80))
        self.dashboard.add_log_entry(pkt)

    @pyqtSlot(dict)
    def _on_packet_collided(self, pkt: dict):
        source = pkt.get("source_id", "")
        dest = pkt.get("destination_id", "")
        if source and dest:
            self.scene.animate_packet(source, dest, QColor(244, 67, 54))
        self.dashboard.add_log_entry(pkt)

    @pyqtSlot(str, str)
    def _on_device_state_changed(self, device_id: str, state_name: str):
        self.scene.update_device_state(device_id, state_name)
        if device_id != self.selected_device_id:
            return

        dev = self.scene.devices.get(device_id)
        if dev:
            self.property_panel.update_runtime_stats(dev)
            self.property_window_panel.update_runtime_stats(dev)

    @pyqtSlot(str)
    def _on_device_died(self, device_id: str):
        self.scene.update_device_state(device_id, "OFF")
        dev = self.scene.devices.get(device_id)
        if dev:
            self.statusBar().showMessage(
                f"⚡ {dev.name} battery depleted!", 5000
            )

    @pyqtSlot(dict)
    def _on_simulation_finished(self, summary: dict):
        self.sim_controls.set_running_state(False)
        self.sim_thread = None
        self.sim_controls.update_progress(100)

        events = summary.get("events_processed", 0)
        real_time = summary.get("real_time_seconds", 0)
        self.statusBar().showMessage(
            f"✅ Simulation complete: {events:,} events in {real_time:.1f}s", 10000
        )

        # Final chart update
        metrics = summary.get("metrics", {})
        battery_data = metrics.get("per_node_battery_percent", {})
        self.dashboard.update_charts(
            metrics,
            battery_data=battery_data,
            delay_samples=self.engine.delay_samples,
            packet_log=self.engine.packet_log,
        )

        # Auto-save simulation outputs for reproducibility.
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        results_hist_path = f"results_{timestamp}.json"
        results_latest_path = "results.json"
        results_csv_path = f"results_{timestamp}.csv"
        energy_csv_path = f"results_energy_{timestamp}.csv"
        per_device_csv_path = f"results_per_device_{timestamp}.csv"

        results_payload = {
            "simulation_id": timestamp,
            "sim_time_ms": summary.get("simulation_time_ms", 0),
            "events_processed": summary.get("events_processed", 0),
            "real_time_seconds": summary.get("real_time_seconds", 0),
            "metrics": summary.get("metrics", {}),
            "per_device_summary": summary.get("per_device_summary", {}),
            "environment_settings": summary.get(
                "environment_settings", self.environment_settings.to_dict()
            ),
            "device_configs": {
                dev_id: dev.to_dict() for dev_id, dev in self.engine.devices.items()
            },
        }

        try:
            with open(results_hist_path, "w", encoding="utf-8") as f:
                json.dump(results_payload, f, indent=2, default=str)
            with open(results_latest_path, "w", encoding="utf-8") as f:
                json.dump(results_payload, f, indent=2, default=str)

            # Export timeline CSV if available.
            if self.metrics_history:
                DataExporter.export_metrics_csv(results_csv_path, self.metrics_history)

            # Export per-device energy summary.
            per_dev = summary.get("per_device_summary", {})
            if per_dev:
                DataExporter.export_energy_csv(energy_csv_path, per_dev)

            per_dev_metrics = summary.get("metrics", {}).get("per_device_metrics", {})
            if per_dev_metrics:
                DataExporter.export_per_device_csv(per_device_csv_path, per_dev_metrics)

            self.statusBar().showMessage(
                f"✅ Simulation complete. Results saved: {results_hist_path}",
                12000,
            )
        except Exception as exc:
            self.statusBar().showMessage(
                f"⚠ Simulation finished, but auto-save failed: {exc}",
                12000,
            )

    @pyqtSlot(str)
    def _on_log_message(self, msg: str):
        pass  # Can be routed to a log console widget

    # ═════════════════════════════════════════════════════════
    # SIMULATION CONTROL
    # ═════════════════════════════════════════════════════════

    def _on_run_simulation(self):
        devices, connections = self.scene.get_topology()
        if not devices:
            QMessageBox.warning(self, "No Devices",
                              "Place at least one device on the canvas.")
            return

        validation_results = self._run_preflight_validation(devices, connections)
        errors = [r for r in validation_results if r.get("severity") == "error"]
        if errors:
            QMessageBox.warning(
                self,
                "Configuration Errors",
                "Fix validation errors before starting simulation."
                "\nSee the Validation tab for details.",
            )
            return

        if self.sim_thread and self.sim_thread.isRunning():
            QMessageBox.information(self, "Simulation Running",
                                    "A simulation is already running.")
            return

        # Clear previous
        self.metrics_history.clear()
        self.chart_update_counter = 0
        self.dashboard.clear_all()

        duration_ms = self.sim_controls.duration_spin.value() * 1000.0
        energy_tier = self.sim_controls.tier_combo.currentText()

        try:
            self.engine.initialize(
                devices, connections,
                duration_ms=duration_ms,
                energy_tier=energy_tier,
                environment_settings=self.environment_settings.to_dict(),
            )
        except ValueError as exc:
            QMessageBox.critical(
                self,
                "Configuration Error",
                f"Simulation configuration is invalid:\n{exc}",
            )
            return

        self.sim_thread = SimulationThread(self.engine)
        self.sim_controls.set_running_state(True)
        self.statusBar().showMessage("▶ Simulation started", 3000)
        self.sim_thread.start()
        self._update_status()

    def _on_pause_simulation(self):
        self.engine.pause()
        self.sim_controls.set_running_state(True, paused=self.engine.paused)
        if self.engine.paused:
            self.statusBar().showMessage("⏸ Simulation paused", 3000)
        else:
            self.statusBar().showMessage("▶ Simulation resumed", 3000)
        self._update_status()

    def _on_stop_simulation(self):
        self.engine.stop()
        if self.sim_thread and self.sim_thread.isRunning():
            self.sim_thread.wait(1500)
        self.sim_thread = None
        self.sim_controls.set_running_state(False)
        self.statusBar().showMessage("⏹ Simulation stopped", 3000)
        self._update_status()

    @pyqtSlot(float)
    def _on_speed_changed(self, speed: float):
        self.engine.sim_speed = max(1.0, speed)
        if not self.engine.running:
            self.statusBar().showMessage(f"Speed set to {speed:.0f}x", 2000)

    @pyqtSlot(float)
    def _on_duration_changed(self, duration_ms: float):
        # Keep the engine and controls in sync even before a run starts.
        self.engine.sim_duration_ms = max(0.0, duration_ms)
        if not self.engine.running:
            self.statusBar().showMessage(
                f"Duration set to {duration_ms / 1000.0:.0f} sec", 2000
            )

    @pyqtSlot(str)
    def _on_energy_tier_changed(self, tier: str):
        self.engine.energy_model_tier = tier
        if not self.engine.running:
            self.statusBar().showMessage(f"Battery model set to '{tier}'", 2000)

    def _on_step_simulation(self):
        if not self.engine.running:
            devices, connections = self.scene.get_topology()
            if devices:
                self.engine.initialize(
                    devices, connections,
                    duration_ms=self.sim_controls.duration_spin.value() * 1000.0,
                    energy_tier=self.sim_controls.tier_combo.currentText(),
                    environment_settings=self.environment_settings.to_dict(),
                )
                self.engine.running = True
                self.sim_controls.set_running_state(True, paused=True)
        self.engine.step()

    def _on_open_environment_settings(self):
        dialog = EnvironmentDialog(self.environment_settings, self)
        if dialog.exec_():
            self.environment_settings = dialog.settings
            self.statusBar().showMessage(
                f"Environment updated: {self.environment_settings.environment}",
                4000,
            )

    def _on_validate_configuration(self):
        devices, connections = self.scene.get_topology()
        results = self._run_preflight_validation(devices, connections)

        n_errors = sum(1 for r in results if r.get("severity") == "error")
        n_warnings = sum(1 for r in results if r.get("severity") == "warning")

        if n_errors == 0 and n_warnings == 0:
            self.statusBar().showMessage("Configuration valid", 4000)
        elif n_errors == 0:
            self.statusBar().showMessage(f"Validation complete: {n_warnings} warning(s)", 5000)
        else:
            self.statusBar().showMessage(
                f"Validation complete: {n_errors} error(s), {n_warnings} warning(s)",
                6000,
            )

    def _run_preflight_validation(self, devices, connections):
        """Run validator and push results into dashboard validation tab."""
        results = ConfigValidator.validate_topology(
            devices,
            connections,
            region=self.environment_settings.region,
        )
        as_dict = [r.to_dict() for r in results]
        self.dashboard.show_validation_results(as_dict)
        return as_dict

    # ═════════════════════════════════════════════════════════
    # FILE OPERATIONS
    # ═════════════════════════════════════════════════════════

    def _on_new_project(self):
        self.scene.clear_all()
        self._clear_property_views()
        self.connection_panel.clear()
        self.dashboard.clear_all()
        self.project_filepath = ""
        self.setWindowTitle("LPSim — IoT Network Simulator v1.0")
        self.statusBar().showMessage("New project created", 3000)

    def _on_open(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Open Project", "",
            "LPSim Projects (*.lpsim.json);;All Files (*.*)"
        )
        if filepath:
            result = ProjectManager.load(filepath)
            if result:
                self.scene.clear_all()
                self._clear_property_views()
                for dev in result["devices"].values():
                    self.scene.add_device(dev)
                for conn in result["connections"].values():
                    self.scene.add_connection(conn.device_a_id, conn.device_b_id)
                self.project_filepath = filepath
                name = result["metadata"].get("name", "Untitled")
                self.setWindowTitle(f"LPSim — {name}")
                self.canvas_view.fit_all()
                self.statusBar().showMessage(f"Opened: {filepath}", 5000)
                warnings = []
                for dev in result["devices"].values():
                    warnings.extend(getattr(dev, "migration_warnings", []))
                unique_warnings = sorted(set(warnings))
                if unique_warnings:
                    preview = "\n".join(f"- {w}" for w in unique_warnings[:10])
                    if len(unique_warnings) > 10:
                        preview += f"\n- ... and {len(unique_warnings) - 10} more"
                    QMessageBox.information(
                        self,
                        "Project Migration Notes",
                        "Loaded legacy defaults were applied:\n\n" + preview,
                    )
            else:
                QMessageBox.critical(self, "Error", "Failed to load project file.")

    def _on_save(self):
        if self.project_filepath:
            self._save_to(self.project_filepath)
        else:
            self._on_save_as()

    def _on_save_as(self):
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Save Project", "",
            "LPSim Projects (*.lpsim.json)"
        )
        if filepath:
            self._save_to(filepath)

    def _save_to(self, filepath: str):
        devices, connections = self.scene.get_topology()
        ok = ProjectManager.save(filepath, devices, connections)
        if ok:
            self.project_filepath = filepath
            self.statusBar().showMessage(f"Saved: {filepath}", 5000)
        else:
            QMessageBox.critical(self, "Error", "Failed to save project.")

    def _on_export_csv(self):
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Export CSV", "", "CSV Files (*.csv)"
        )
        if filepath:
            ok = DataExporter.export_metrics_csv(filepath, self.metrics_history)
            if ok:
                self.statusBar().showMessage(f"Exported: {filepath}", 5000)

    def _on_export_topology(self):
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Export Topology", "", "JSON Files (*.json)"
        )
        if filepath:
            devices, connections = self.scene.get_topology()
            ok = DataExporter.export_topology_json(filepath, devices, connections)
            if ok:
                self.statusBar().showMessage(f"Exported: {filepath}", 5000)

    def _on_dashboard_export(self, fmt: str):
        if fmt == "csv":
            self._on_export_csv()
        elif fmt == "png":
            filepath, _ = QFileDialog.getSaveFileName(
                self, "Export Chart", "", "PNG Images (*.png)"
            )
            if filepath:
                # Save the overview chart via PyQtGraph ImageExporter
                import pyqtgraph as pg
                import pyqtgraph.exporters
                exporter = pg.exporters.ImageExporter(self.dashboard.overview_chart.plot_widget.scene())
                exporter.export(filepath)
                self.statusBar().showMessage(f"Chart saved: {filepath}", 5000)

    def _on_run_research_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Run Research Study")
        form = QFormLayout(dialog)

        study_combo = QComboBox(dialog)
        study_combo.addItems([
            "sf-duty",
            "routing-energy",
            "node-scalability",
            "fading-comparison",
            "meshtastic-reliability",
            "all",
        ])

        replicates_spin = QSpinBox(dialog)
        replicates_spin.setRange(1, 50)
        replicates_spin.setValue(3)

        duration_spin = QSpinBox(dialog)
        duration_spin.setRange(30, 86400)
        duration_spin.setValue(600)

        energy_combo = QComboBox(dialog)
        energy_combo.addItems(["linear", "state", "rv"])
        energy_combo.setCurrentText("state")

        region_combo = QComboBox(dialog)
        region_combo.addItems(["EU_868", "US_915"])
        region_combo.setCurrentText("EU_868")

        form.addRow("Study", study_combo)
        form.addRow("Replicates", replicates_spin)
        form.addRow("Duration sec", duration_spin)
        form.addRow("Energy tier", energy_combo)
        form.addRow("Region", region_combo)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            parent=dialog,
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)

        if dialog.exec_() == QDialog.Accepted:
            self._start_research_process(
                study_combo.currentText(),
                replicates_spin.value(),
                duration_spin.value(),
                energy_combo.currentText(),
                region_combo.currentText(),
            )

    def _start_research_process(
        self,
        study: str,
        replicates: int,
        duration_sec: int,
        energy_tier: str,
        region: str,
    ):
        if self.research_process and self.research_process.state() != QProcess.NotRunning:
            QMessageBox.information(
                self,
                "Research Running",
                "A research run is already in progress.",
            )
            return

        runner_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "research_runner.py",
        )
        if not os.path.exists(runner_path):
            QMessageBox.warning(
                self,
                "Research Runner Missing",
                f"Could not find research runner at:\n{runner_path}",
            )
            return

        args = [
            runner_path,
            "--study", str(study),
            "--replicates", str(replicates),
            "--duration-sec", str(duration_sec),
            "--energy-tier", str(energy_tier),
            "--region", str(region),
        ]

        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        proc.readyReadStandardOutput.connect(self._on_research_process_output)
        proc.finished.connect(self._on_research_process_finished)

        self.research_process = proc
        self._research_output_buffer = ""
        self._last_research_output_dir = ""
        proc.start(sys.executable, args)
        self.statusBar().showMessage("Research started...", 5000)

    def _on_research_process_output(self):
        if not self.research_process:
            return

        chunk = bytes(self.research_process.readAllStandardOutput()).decode(
            "utf-8", errors="replace"
        )
        if not chunk:
            return

        self._research_output_buffer += chunk
        self.statusBar().showMessage("Research output streaming...", 1000)

    def _on_research_process_finished(self, exit_code, exit_status):
        marker = "Study complete. Outputs saved in:"
        output_dir = ""

        for line in self._research_output_buffer.splitlines():
            if marker in line:
                output_dir = line.split(marker, 1)[1].strip()

        if output_dir:
            output_dir = os.path.normpath(output_dir)
            if not os.path.isabs(output_dir):
                output_dir = os.path.normpath(
                    os.path.join(os.path.dirname(os.path.abspath(__file__)), output_dir)
                )
        self._last_research_output_dir = output_dir

        success = (exit_status == QProcess.NormalExit and exit_code == 0)
        if success:
            if output_dir:
                QMessageBox.information(
                    self,
                    "Research Complete",
                    f"Study completed successfully.\n\nOutputs saved in:\n{output_dir}",
                )
            else:
                QMessageBox.information(
                    self,
                    "Research Complete",
                    "Study completed successfully.",
                )
        else:
            tail = "\n".join(self._research_output_buffer.strip().splitlines()[-12:])
            QMessageBox.warning(
                self,
                "Research Failed",
                f"Research process exited with code {exit_code}.\n\nLast output:\n{tail}",
            )

        if self.research_process:
            self.research_process.deleteLater()
        self.research_process = None

    def _on_open_research_output(self):
        if not self._last_research_output_dir:
            QMessageBox.information(
                self,
                "No Research Output",
                "No research output directory is known yet.",
            )
            return

        out_dir = self._last_research_output_dir
        if not os.path.exists(out_dir):
            QMessageBox.information(
                self,
                "Output Not Found",
                f"The last research output directory does not exist:\n{out_dir}",
            )
            return

        opened = False
        if hasattr(os, "startfile"):
            try:
                os.startfile(out_dir)
                opened = True
            except OSError:
                opened = False

        if not opened:
            QFileDialog.getExistingDirectory(self, "Research Output", out_dir)

    # ═════════════════════════════════════════════════════════
    # CANVAS TOOLS
    # ═════════════════════════════════════════════════════════

    def _on_connect_mode(self):
        self.scene.start_connect_mode()
        self.statusBar().showMessage(
            "🔗 Connection mode: Click two devices to connect them. "
            "Click empty space to cancel.",
            10000,
        )

    def _on_auto_connect(self):
        """Auto-connect all devices to nearest gateway/coordinator."""
        devices = self.scene.devices
        gateways = [
            dev for dev in devices.values()
            if dev.device_type in (DeviceType.GATEWAY, DeviceType.COORDINATOR)
        ]
        sensors = [
            dev for dev in devices.values()
            if dev.device_type not in (DeviceType.GATEWAY, DeviceType.COORDINATOR)
        ]

        if not gateways:
            QMessageBox.information(self, "No Gateway",
                                   "Place a gateway first, then auto-connect.")
            return

        count = 0
        for sensor in sensors:
            # Find nearest gateway
            best_gw = None
            best_dist = float('inf')
            for gw in gateways:
                dist = ((sensor.x - gw.x) ** 2 + (sensor.y - gw.y) ** 2) ** 0.5
                if dist < best_dist:
                    best_dist = dist
                    best_gw = gw

            if best_gw:
                conn = self.scene.add_connection(sensor.id, best_gw.id)
                if conn:
                    count += 1
                    self.connection_panel.add_connection(
                        conn.id, sensor.name, best_gw.name,
                        conn.rssi_dbm, conn.distance_m,
                    )

        self.statusBar().showMessage(
            f"⚡ Auto-connected {count} devices to gateways", 5000
        )

    def _on_clear_all(self):
        reply = QMessageBox.question(
            self, "Clear All",
            "Remove all devices and connections?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.scene.clear_all()
            self._clear_property_views()
            self.connection_panel.clear()
            self._update_status()

    # ═════════════════════════════════════════════════════════
    # LAB EXPERIMENTS
    # ═════════════════════════════════════════════════════════

    def _on_load_lab(self, lab_id: str):
        details = self.lab_manager.get_lab_details(lab_id)
        if not details:
            return

        reply = QMessageBox.question(
            self, f"Load {lab_id}",
            f"<b>{details['title']}</b><br><br>"
            f"<i>{details['objective']}</i><br><br>"
            f"{details['description']}<br><br>"
            f"Difficulty: {details['difficulty']}<br>"
            f"Duration: {details['duration_sec']}s<br><br>"
            f"This will clear the current canvas. Continue?",
            QMessageBox.Yes | QMessageBox.No,
        )

        if reply == QMessageBox.Yes:
            result = self.lab_manager.setup_lab(lab_id)
            if result:
                self.scene.clear_all()
                self._clear_property_views()
                self.connection_panel.clear()

                for dev in result["devices"].values():
                    self.scene.add_device(dev)
                for conn in result["connections"].values():
                    new_conn = self.scene.add_connection(
                        conn.device_a_id, conn.device_b_id
                    )
                    if new_conn:
                        dev_a = self.scene.devices.get(conn.device_a_id)
                        dev_b = self.scene.devices.get(conn.device_b_id)
                        if dev_a and dev_b:
                            self.connection_panel.add_connection(
                                new_conn.id, dev_a.name, dev_b.name,
                                new_conn.rssi_dbm, new_conn.distance_m,
                            )

                # Apply settings
                settings = result.get("settings", {})
                if "duration_ms" in settings:
                    self.sim_controls.duration_spin.setValue(
                        int(settings["duration_ms"] / 1000)
                    )
                if "energy_tier" in settings:
                    idx = self.sim_controls.tier_combo.findText(
                        settings["energy_tier"]
                    )
                    if idx >= 0:
                        self.sim_controls.tier_combo.setCurrentIndex(idx)

                self.canvas_view.fit_all()
                self.statusBar().showMessage(
                    f"🧪 {lab_id} loaded — {details['title']}", 8000
                )

    # ═════════════════════════════════════════════════════════
    # VIEW MODE
    # ═════════════════════════════════════════════════════════

    def _set_mode(self, advanced: bool):
        """Toggle between beginner and advanced mode."""
        self.is_advanced_mode = advanced
        if advanced:
            self.connection_panel.show()
            self.dashboard.tabs.setTabVisible(3, True)  # Radio tab
            self.dashboard.tabs.setTabVisible(4, True)  # Log tab
            self.statusBar().showMessage("🔴 Advanced mode enabled", 3000)
        else:
            self.connection_panel.hide()
            self.dashboard.tabs.setTabVisible(3, False)
            self.dashboard.tabs.setTabVisible(4, False)
            self.statusBar().showMessage("🟢 Beginner mode — simplified view", 3000)

    # ═════════════════════════════════════════════════════════
    # STATUS & ABOUT
    # ═════════════════════════════════════════════════════════

    def _update_status(self):
        """Update status bar counters."""
        n_dev = len(self.scene.devices)
        n_conn = len(self.scene.connections)
        self.status_devices.setText(f"Devices: {n_dev}")
        self.status_connections.setText(f"Links: {n_conn}")

        if self.engine.running:
            m = self.engine.metrics
            state = "Paused" if self.engine.paused else "Running"
            self.status_runtime.setText(f"State: {state}")
            self.status_packets.setText(
                f"TX: {m.total_packets_sent} | RX: {m.total_packets_received}"
            )
            pdr = m.packet_delivery_ratio * 100
            self.status_pdr.setText(f"PDR: {pdr:.1f}%")
            self.status_energy.setText(
                f"Energy: {m.total_energy_consumed_mj:.1f} mJ"
            )
        else:
            self.status_runtime.setText("State: Idle")
            self.status_packets.setText("TX: 0 | RX: 0")
            self.status_pdr.setText("PDR: —")
            self.status_energy.setText("Energy: —")

    def _on_keyboard_shortcuts(self):
        QMessageBox.information(
            self,
            "Keyboard Shortcuts",
            "<h3>LPSim Keyboard Shortcuts</h3>"
            "<ul>"
            "<li><b>F5</b> - Run simulation</li>"
            "<li><b>Shift+F5</b> - Stop simulation</li>"
            "<li><b>Space</b> - Pause/Resume simulation</li>"
            "<li><b>C</b> - Enter connect mode</li>"
            "<li><b>Ctrl+N</b> - New project</li>"
            "<li><b>Ctrl+O</b> - Open project</li>"
            "<li><b>Ctrl+S</b> - Save project</li>"
            "<li><b>Ctrl+Shift+S</b> - Save project as</li>"
            "<li><b>Ctrl+0</b> - Fit all devices</li>"
            "<li><b>Ctrl+1</b> - Reset zoom</li>"
            "<li><b>Alt+R</b> - Run research study</li>"
            "<li><b>Alt+P</b> - Open properties window</li>"
            "<li><b>Esc</b> - Close properties popup</li>"
            "</ul>"
        )

    def _on_about(self):
        QMessageBox.about(
            self, "About LPSim",
            "<h2>LPSim v1.0</h2>"
            "<p><b>Low-Power IoT Network Simulator</b></p>"
            "<p>A research-grade tool for simulating LoRa, Zigbee, "
            "and BLE networks with true discrete event simulation, "
            "non-linear battery models, and protocol-accurate "
            "implementations.</p>"
            "<hr>"
            "<p><b>Features:</b></p>"
            "<ul>"
            "<li>6 Radio Propagation Models</li>"
            "<li>3-Tier Battery Model (Linear, State, R-V)</li>"
            "<li>LoRaWAN Class A + ADR</li>"
            "<li>Zigbee IEEE 802.15.4 + BLE 5.x</li>"
            "<li>ALOHA / CSMA/CA / TDMA MAC</li>"
            "<li>RPL / LEACH / AODV Routing</li>"
            "<li>8 Guided Lab Experiments</li>"
            "</ul>"
            "<p>Built with Python + PyQt5 + Matplotlib</p>"
        )


# ═══════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════

def main():
    """Launch LPSim application."""
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    apply_theme(app)

    window = LPSimMainWindow()
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
