"""Device palette compatibility layer for the task-based GUI API."""

from __future__ import annotations

import math

from PyQt5.QtWidgets import QHBoxLayout, QLabel, QPushButton, QInputDialog
from PyQt5.QtCore import pyqtSignal

from core.models import DeviceConfig
from gui.panels import DevicePalette as LegacyDevicePalette


class DevicePalette(LegacyDevicePalette):
    """
    Wrapper around the existing palette implementation.

    The current legacy panel already supports categorized draggable
    device entries and click-to-add shortcuts, so this class simply
    exposes it under the expected module path.
    """

    topology_requested = pyqtSignal(str, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._canvas = None

        extra = QHBoxLayout()
        extra.addWidget(QLabel("Quick:"))

        btn_star = QPushButton("Star")
        btn_mesh = QPushButton("Mesh")
        btn_line = QPushButton("Line")
        btn_ring = QPushButton("Ring")

        btn_star.clicked.connect(lambda: self._request_topology("star"))
        btn_mesh.clicked.connect(lambda: self._request_topology("mesh"))
        btn_line.clicked.connect(lambda: self._request_topology("line"))
        btn_ring.clicked.connect(lambda: self._request_topology("ring"))

        for btn in (btn_star, btn_mesh, btn_line, btn_ring):
            btn.setMaximumWidth(48)
            extra.addWidget(btn)

        self.layout().addLayout(extra)

    def bind_canvas(self, canvas):
        self._canvas = canvas

    def _request_topology(self, topology: str):
        count, ok = QInputDialog.getInt(self, "Quick Topology", "Node count:", 5, 2, 64)
        if not ok:
            return

        self.topology_requested.emit(topology, count)
        if self._canvas is not None:
            self.generate_topology(topology, count)

    def generate_topology(self, topology: str, count: int):
        if self._canvas is None:
            return

        canvas = self._canvas
        if topology == "star":
            gw = DeviceConfig(name="LoRa Gateway", x=0, y=0)
            gw.apply_profile("SX1301 (LoRa Gateway)")
            gw_id = canvas.add_device(gw)
            for i in range(count):
                angle = (2 * math.pi * i) / max(1, count)
                dev = DeviceConfig(name=f"LoRa Sensor {i + 1}", x=220 * math.cos(angle), y=220 * math.sin(angle))
                dev.apply_profile("SX1276 (LoRa)")
                dev_id = canvas.add_device(dev)
                canvas.create_connection(gw_id, dev_id)
            return

        ids = []
        if topology == "line":
            for i in range(count):
                dev = DeviceConfig(name=f"Node {i + 1}", x=i * 160, y=0)
                dev.apply_profile("Generic Device")
                ids.append(canvas.add_device(dev))
            for i in range(len(ids) - 1):
                canvas.create_connection(ids[i], ids[i + 1])
            return

        if topology == "ring":
            radius = 220
            for i in range(count):
                angle = (2 * math.pi * i) / max(1, count)
                dev = DeviceConfig(name=f"Node {i + 1}", x=radius * math.cos(angle), y=radius * math.sin(angle))
                dev.apply_profile("Generic Device")
                ids.append(canvas.add_device(dev))
            for i in range(len(ids)):
                canvas.create_connection(ids[i], ids[(i + 1) % len(ids)])
            return

        # mesh
        cols = max(2, int(math.sqrt(count)))
        spacing = 140
        for i in range(count):
            r = i // cols
            c = i % cols
            dev = DeviceConfig(name=f"Mesh Node {i + 1}", x=c * spacing, y=r * spacing)
            dev.apply_profile("Generic Device")
            ids.append(canvas.add_device(dev))
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                canvas.create_connection(ids[i], ids[j])
