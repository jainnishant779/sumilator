"""
Main Window Layout
==================
Main application window for LPSim. Layout inspired by Cisco Packet Tracer but modernized.
"""

import json

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QMenuBar, QMenu, QAction, QToolBar, QStatusBar,
    QDockWidget, QLabel, QSplitter, QSlider, QComboBox, QMessageBox, QFileDialog
)
from PyQt5.QtCore import Qt, pyqtSignal, pyqtSlot

from .canvas import SimulationCanvas
from .palette import DevicePalette
from .properties import PropertyPanel
from .sim_controls import SimulationControlPanel
from .results_panel import ResultsPanel
from .environment_dialog import EnvironmentDialog, EnvironmentSettings

from core.engine import SimulationEngine, SimulationThread
from core.models import DeviceConfig


class MainWindow(QMainWindow):
    """
    Main application window for LPSim.
    Layout inspired by Cisco Packet Tracer but modernized.
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("LPSim — Low Power IoT Network Simulator")
        self.setMinimumSize(1400, 900)
        
        # Internal state
        self.simulation_engine = None
        self.simulation_thread = None
        self.current_file = None
        self.is_modified = False
        self.beginner_mode = True
        self.environment_settings = EnvironmentSettings()
        
        self._setup_central_widget()
        self._setup_menu_bar()
        self._setup_toolbar()
        self._setup_dock_widgets()
        self._setup_status_bar()
        self._connect_signals()
        self._apply_theme()
        self._apply_beginner_mode()

    def _setup_central_widget(self):
        """Create SimulationCanvas as central widget."""
        self.canvas = SimulationCanvas()
        self.setCentralWidget(self.canvas)

    def _setup_menu_bar(self):
        """File, Edit, View, Simulation, Tools, Help."""
        menubar = self.menuBar()

        # File
        file_menu = menubar.addMenu("File")
        new_action = QAction("New", self)
        new_action.triggered.connect(self.new_project)
        file_menu.addAction(new_action)
        
        open_action = QAction("Open", self)
        open_action.triggered.connect(self.open_project)
        file_menu.addAction(open_action)

        save_action = QAction("Save", self)
        save_action.triggered.connect(self.save_project)
        file_menu.addAction(save_action)
        
        file_menu.addSeparator()
        
        export_action = QAction("Export Results", self)
        export_action.triggered.connect(self.export_results)
        file_menu.addAction(export_action)
        
        file_menu.addAction("Exit", self.close)

        # Edit
        edit_menu = menubar.addMenu("Edit")
        edit_menu.addAction("Clear Canvas", self.canvas.clear)

        # View
        view_menu = menubar.addMenu("View")
        view_menu.addAction("Toggle Palette").triggered.connect(self._toggle_dock_palette)
        view_menu.addAction("Toggle Properties").triggered.connect(self._toggle_dock_properties)
        view_menu.addAction("Toggle Results").triggered.connect(self._toggle_dock_results)
        view_menu.addSeparator()
        view_menu.addAction("Toggle Grid", self.canvas.toggle_grid)
        view_menu.addAction("Toggle Range Circles", self.canvas.toggle_range_circles)
        view_menu.addAction("Fit All", self.canvas.fit_all_in_view)

        # Tools
        tools_menu = menubar.addMenu("Tools")
        self.mode_action = QAction("Toggle Advanced Mode", self)
        self.mode_action.triggered.connect(self.toggle_mode)
        tools_menu.addAction(self.mode_action)
        tools_menu.addSeparator()

        env_action = QAction("Environment Settings", self)
        env_action.triggered.connect(self.open_environment_settings)
        tools_menu.addAction(env_action)

    def _setup_toolbar(self):
        """Create toolbar with file and sim controls."""
        self.toolbar = QToolBar("Main Toolbar")
        self.toolbar.setMovable(False)
        self.addToolBar(Qt.TopToolBarArea, self.toolbar)

        # File items
        self.toolbar.addAction("New", self.new_project)
        self.toolbar.addAction("Open", self.open_project)
        self.toolbar.addAction("Save", self.save_project)
        self.toolbar.addSeparator()

        self.toolbar.addAction("Environment", self.open_environment_settings)
        self.toolbar.addSeparator()

        # Sim Controls embedded
        self.sim_controls = SimulationControlPanel()
        self.toolbar.addWidget(self.sim_controls)

        self.toolbar.addSeparator()

        # Region
        self.region_combo = QComboBox()
        self.region_combo.addItems(["EU_868", "US_915", "IN_865", "AU_915", "GLOBAL_2400"])
        self.toolbar.addWidget(QLabel(" Region: "))
        self.toolbar.addWidget(self.region_combo)

    def _setup_dock_widgets(self):
        """Create Left, Right, Bottom docks."""
        
        # Left Palette
        self.palette_dock = QDockWidget("Device Palette", self)
        self.palette_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.device_palette = DevicePalette()
        self.device_palette.bind_canvas(self.canvas)
        self.palette_dock.setWidget(self.device_palette)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.palette_dock)

        # Right Properties
        self.properties_dock = QDockWidget("Property Panel", self)
        self.properties_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.property_panel = PropertyPanel()
        self.properties_dock.setWidget(self.property_panel)
        self.addDockWidget(Qt.RightDockWidgetArea, self.properties_dock)

        # Bottom Results
        self.results_dock = QDockWidget("Results Panel", self)
        self.results_dock.setAllowedAreas(Qt.BottomDockWidgetArea)
        self.results_panel = ResultsPanel()
        self.results_dock.setWidget(self.results_panel)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.results_dock)

    def _setup_status_bar(self):
        """Status bar with persistent labels."""
        self.statusbar = self.statusBar()
        
        self.status_time = QLabel("00:00:00.000")
        self.status_devices = QLabel("0 devices")
        self.status_links = QLabel("0 links")
        self.status_state = QLabel("Stopped")
        self.status_mode = QLabel("Beginner Mode")

        self.statusbar.addPermanentWidget(self.status_state)
        self.statusbar.addPermanentWidget(QLabel(" | "))
        self.statusbar.addPermanentWidget(self.status_devices)
        self.statusbar.addPermanentWidget(QLabel(" | "))
        self.statusbar.addPermanentWidget(self.status_links)
        self.statusbar.addPermanentWidget(QLabel(" | "))
        self.statusbar.addPermanentWidget(self.status_mode)
        self.statusbar.addPermanentWidget(QLabel(" | Time: "))
        self.statusbar.addPermanentWidget(self.status_time)

    def _connect_signals(self):
        """Connect all components together."""
        self.canvas.device_added.connect(self._on_device_added)
        self.canvas.device_selected.connect(self.property_panel.load_device)
        self.canvas.connection_added.connect(self._on_connection_added)
        self.canvas.canvas_clicked.connect(self.property_panel.clear)
        self.canvas.device_removed.connect(self._on_device_removed)
        self.canvas.connection_removed.connect(self._on_connection_removed)

        self.property_panel.property_changed.connect(self.canvas.update_device)

        self.sim_controls.start_requested.connect(self.start_simulation)
        self.sim_controls.pause_requested.connect(self.pause_simulation)
        self.sim_controls.stop_requested.connect(self.stop_simulation)
        self.sim_controls.step_requested.connect(self.step_simulation)

    def _apply_theme(self):
        """Set Catppuccin Mocha stylesheet styling."""
        mocha = """
            QMainWindow, QDockWidget { background-color: #1e1e2e; color: #cdd6f4; }
            QMenuBar { background-color: #181825; color: #cdd6f4; }
            QToolBar { background-color: #181825; border: none; }
            QStatusBar { background-color: #11111b; color: #a6adc8; }
            QLabel { color: #cdd6f4; }
        """
        self.setStyleSheet(mocha)

    @pyqtSlot(object)
    def _on_device_added(self, config):
        self._update_counts()

    @pyqtSlot(str)
    def _on_device_removed(self, dev_id):
        self._update_counts()

    @pyqtSlot(object)
    def _on_connection_added(self, config):
        self._update_counts()
        
    @pyqtSlot(str)
    def _on_connection_removed(self, conn_id):
        self._update_counts()

    def _update_counts(self):
        devices = len(self.canvas.get_all_devices())
        conns = len(self.canvas.get_all_connections())
        self.status_devices.setText(f"{devices} devices")
        self.status_links.setText(f"{conns} links")

    # Simulation Actions
    def start_simulation(self, config_options):
        """Start the simulation."""
        devices = self.canvas.get_all_devices()
        conns = self.canvas.get_all_connections()
        if len(devices) < 1:
            QMessageBox.warning(self, "Topology Error", "Add at least 1 device to simulate.")
            return

        if self.simulation_thread and self.simulation_thread.isRunning():
            QMessageBox.information(self, "Simulation", "Simulation is already running.")
            return

        # Pre-check regulatory legality for all devices before run.
        region = self.region_combo.currentText()
        self.simulation_engine = SimulationEngine()
        try:
            self.simulation_engine.initialize(
                devices=devices,
                connections=conns,
                duration_ms=float(config_options.get("duration_ms", 0.0)),
                energy_tier=str(config_options.get("energy_tier", "linear")),
                region=region,
                environment_settings=self.environment_settings.to_dict(),
            )
        except ValueError as exc:
            QMessageBox.critical(
                self,
                "Configuration Error",
                f"Simulation configuration is invalid:\n{exc}",
            )
            self.simulation_engine = None
            return

        self.simulation_engine.time_tick.connect(self.sim_controls.update_time)
        self.simulation_engine.time_tick.connect(lambda ms: self.status_time.setText(self._format_time(ms)))
        self.simulation_engine.packet_transmitted.connect(self.results_panel.log_packet)
        self.simulation_engine.packet_received.connect(self.results_panel.log_packet)
        self.simulation_engine.packet_lost.connect(self.results_panel.log_packet)
        self.simulation_engine.packet_collided.connect(self.results_panel.log_packet)
        self.simulation_engine.metrics_updated.connect(self.results_panel.update_graphs)
        self.simulation_engine.metrics_updated.connect(self.property_panel.update_metrics)
        self.simulation_engine.device_state_changed.connect(self.canvas.update_device_state)
        self.simulation_engine.device_died.connect(self.canvas.mark_device_dead)
        self.simulation_engine.regulatory_violation.connect(
            lambda dev_id, info: self.results_panel.add_violation({
                "device_id": dev_id,
                "time_ms": self.simulation_engine.sim_time_ms,
                "info": info,
            })
        )
        self.simulation_engine.simulation_finished.connect(self._on_simulation_finished)

        self.simulation_thread = SimulationThread(self.simulation_engine)
        self.simulation_thread.start()

        self.status_state.setText("Running")
        self.sim_controls.set_state("running")

    def pause_simulation(self):
        if self.simulation_engine:
            self.simulation_engine.pause()
        self.status_state.setText("Paused")
        self.sim_controls.set_state("paused")

    def stop_simulation(self):
        if self.simulation_engine:
            self.simulation_engine.stop()
        if self.simulation_thread and self.simulation_thread.isRunning():
            self.simulation_thread.wait(1500)
        self.status_state.setText("Stopped")
        self.sim_controls.set_state("stopped")

    def step_simulation(self):
        if self.simulation_engine:
            self.simulation_engine.step()

    # View toggles
    def _toggle_dock_palette(self):
        self.palette_dock.setVisible(not self.palette_dock.isVisible())
        
    def _toggle_dock_properties(self):
        self.properties_dock.setVisible(not self.properties_dock.isVisible())
        
    def _toggle_dock_results(self):
        self.results_dock.setVisible(not self.results_dock.isVisible())

    # File Actions
    def new_project(self):
        self.canvas.clear()
        self.current_file = None
        self.is_modified = False

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open LPSim Topology",
            "",
            "LPSim Files (*.json);;All Files (*.*)",
        )
        if not path:
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.canvas.load_topology(data)
            self.environment_settings = EnvironmentSettings.from_dict(
                data.get("environment_settings")
            )
            self.current_file = path
            self.is_modified = False
            self._update_counts()
            self._show_migration_warnings()
        except Exception as exc:
            QMessageBox.critical(self, "Open Failed", f"Failed to open project:\n{exc}")

    def save_project(self):
        path = self.current_file
        if not path:
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Save LPSim Topology",
                "topology.json",
                "LPSim Files (*.json);;All Files (*.*)",
            )
            if not path:
                return

        try:
            data = self.canvas.get_topology()
            data["environment_settings"] = self.environment_settings.to_dict()
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            self.current_file = path
            self.is_modified = False
        except Exception as exc:
            QMessageBox.critical(self, "Save Failed", f"Failed to save project:\n{exc}")

    def export_results(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Results",
            "results.json",
            "JSON Files (*.json);;All Files (*.*)",
        )
        if not path:
            return

        if not self.simulation_engine:
            QMessageBox.information(self, "No Data", "Run a simulation before exporting results.")
            return

        try:
            payload = {
                "sim_time_ms": self.simulation_engine.sim_time_ms,
                "events_processed": self.simulation_engine.events_processed,
                "metrics": self.simulation_engine.metrics.to_dict(),
                "packet_log": self.simulation_engine.packet_log,
                "environment_settings": self.environment_settings.to_dict(),
            }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", f"Failed to export results:\n{exc}")

    def open_environment_settings(self):
        dialog = EnvironmentDialog(self.environment_settings, self)
        if dialog.exec_():
            self.environment_settings = dialog.settings
            self.statusbar.showMessage(
                f"Environment updated: {self.environment_settings.environment}",
                4000,
            )

    def _show_migration_warnings(self):
        warnings = []
        for dev in self.canvas.get_all_devices().values():
            warnings.extend(getattr(dev, "migration_warnings", []))

        unique_warnings = sorted(set(warnings))
        if not unique_warnings:
            return

        preview = "\n".join(f"- {w}" for w in unique_warnings[:10])
        if len(unique_warnings) > 10:
            preview += f"\n- ... and {len(unique_warnings) - 10} more"
        QMessageBox.information(
            self,
            "Project Migration Notes",
            "Loaded legacy project defaults were applied:\n\n" + preview,
        )

    # Modes
    def toggle_mode(self):
        self.beginner_mode = not self.beginner_mode
        if self.beginner_mode:
            self._apply_beginner_mode()
        else:
            self._apply_advanced_mode()

    def _apply_beginner_mode(self):
        self.status_mode.setText("Beginner Mode")
        self.property_panel.set_beginner_mode(True)
        self.mode_action.setText("Switch to Advanced Mode")

    def _apply_advanced_mode(self):
        self.status_mode.setText("Advanced Mode")
        self.property_panel.set_beginner_mode(False)
        self.mode_action.setText("Switch to Beginner Mode")

    def closeEvent(self, event):
        if self.is_modified:
            reply = QMessageBox.question(
                self,
                "Unsaved Changes",
                "Save current project before closing?",
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
                QMessageBox.Yes,
            )
            if reply == QMessageBox.Cancel:
                event.ignore()
                return
            if reply == QMessageBox.Yes:
                self.save_project()

        if self.simulation_engine:
            self.simulation_engine.stop()
        if self.simulation_thread and self.simulation_thread.isRunning():
            self.simulation_thread.wait(1500)
        event.accept()

    def _on_simulation_finished(self, summary):
        self.status_state.setText("Stopped")
        self.sim_controls.set_state("stopped")
        self.results_panel.update_summary(summary.get("metrics", {}))

    @staticmethod
    def _format_time(time_ms: float) -> str:
        total_ms = max(0, int(time_ms))
        ms = total_ms % 1000
        total_s = total_ms // 1000
        s = total_s % 60
        total_m = total_s // 60
        m = total_m % 60
        h = total_m // 60
        return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"
