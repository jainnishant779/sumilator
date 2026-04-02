"""
LPSim Network Canvas
=====================

Interactive QGraphicsScene/View canvas for placing, connecting,
and animating IoT devices. Supports:
  - Drag-and-drop device placement from palette
  - Click-to-connect with animated signal lines
  - Real-time packet animation during simulation
  - Zoom/pan with mouse wheel and drag
  - Grid snapping and coordinate display
  - Context menus for device configuration

Author: LPSim Team
Version: 1.0.0
"""

from __future__ import annotations

import math
import uuid
from typing import Dict, Optional, List, Any

from PyQt5.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsItem,
    QGraphicsEllipseItem, QGraphicsLineItem, QGraphicsTextItem,
    QGraphicsRectItem, QGraphicsDropShadowEffect, QMenu, QAction,
    QGraphicsItemGroup, QToolTip,
)
from PyQt5.QtCore import (
    Qt, QPointF, QRectF, QLineF, QTimer, pyqtSignal, QMimeData,
    QPropertyAnimation, QVariantAnimation, QEasingCurve,
)
from PyQt5.QtGui import (
    QPen, QBrush, QColor, QFont, QPainter, QDragEnterEvent,
    QDropEvent, QMouseEvent, QWheelEvent, QPainterPath,
    QRadialGradient, QLinearGradient, QTransform,
)

from core.models import (
    DeviceConfig, DeviceType, DeviceState, WirelessTechnology,
    Connection, REAL_DEVICE_PROFILES,
)
from core.radio import RadioModel


# ═══════════════════════════════════════════════════════════════════════
# COLOR THEME
# ═══════════════════════════════════════════════════════════════════════

DEVICE_COLORS = {
    DeviceType.SENSOR:      QColor(0, 188, 212),     # Cyan
    DeviceType.ACTUATOR:    QColor(255, 152, 0),     # Orange
    DeviceType.GATEWAY:     QColor(76, 175, 80),     # Green
    DeviceType.RELAY:       QColor(156, 39, 176),    # Purple
    DeviceType.COORDINATOR: QColor(233, 30, 99),     # Pink
    DeviceType.END_DEVICE:  QColor(33, 150, 243),    # Blue
    DeviceType.CONTROLLER:  QColor(255, 87, 34),     # Deep Orange
    DeviceType.MOBILE_NODE: QColor(255, 235, 59),    # Yellow
}

STATE_COLORS = {
    DeviceState.SLEEP:        QColor(100, 100, 100, 120),
    DeviceState.IDLE:         QColor(200, 200, 200, 180),
    DeviceState.RECEIVING:    QColor(33, 150, 243, 200),
    DeviceState.TRANSMITTING: QColor(76, 175, 80, 200),
    DeviceState.PROCESSING:   QColor(255, 193, 7, 200),
    DeviceState.OFF:          QColor(60, 60, 60, 100),
}

SIGNAL_QUALITY_COLORS = {
    "Excellent": QColor(76, 175, 80),
    "Good":      QColor(139, 195, 74),
    "Fair":      QColor(255, 193, 7),
    "Poor":      QColor(255, 87, 34),
    "Dead":      QColor(244, 67, 54),
}

BG_COLOR = QColor(18, 18, 24)
GRID_COLOR = QColor(35, 35, 50)
GRID_MAJOR_COLOR = QColor(50, 50, 70)


# ═══════════════════════════════════════════════════════════════════════
# DEVICE GRAPHICS ITEM
# ═══════════════════════════════════════════════════════════════════════


class DeviceGraphicsItem(QGraphicsEllipseItem):
    """
    Visual representation of a single IoT device on the canvas.

    Features:
      - Circular device icon with type-specific color
      - Name label below
      - Battery indicator bar
      - State glow ring (changes color during simulation)
      - Selectable and draggable
      - Hover tooltip with device info
      - Right-click context menu
    """

    RADIUS = 22
    GLOW_RADIUS = 30

    def __init__(self, config: DeviceConfig, parent=None):
        diameter = self.RADIUS * 2
        super().__init__(-self.RADIUS, -self.RADIUS, diameter, diameter, parent)

        self.config = config
        self.setPos(config.x, config.y)

        # Appearance
        self.base_color = DEVICE_COLORS.get(config.device_type, QColor(150, 150, 150))
        self.setBrush(QBrush(self.base_color))
        self.setPen(QPen(self.base_color.lighter(130), 2))

        # Interaction flags
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setZValue(10)

        # Shadow
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(0, 0, 0, 80))
        shadow.setOffset(3, 3)
        self.setGraphicsEffect(shadow)

        # Name label
        self.name_label = QGraphicsTextItem(config.name, self)
        self.name_label.setDefaultTextColor(QColor(220, 220, 230))
        font = QFont("Segoe UI", 8)
        self.name_label.setFont(font)
        self._center_label()

        # Battery bar (below name)
        self.battery_bar_bg = QGraphicsRectItem(-15, self.RADIUS + 18, 30, 4, self)
        self.battery_bar_bg.setBrush(QBrush(QColor(50, 50, 50)))
        self.battery_bar_bg.setPen(QPen(Qt.NoPen))

        self.battery_bar = QGraphicsRectItem(-15, self.RADIUS + 18, 30, 4, self)
        self.battery_bar.setBrush(QBrush(QColor(76, 175, 80)))
        self.battery_bar.setPen(QPen(Qt.NoPen))

        # State indicator (outer glow ring)
        self.glow_ring = QGraphicsEllipseItem(
            -self.GLOW_RADIUS, -self.GLOW_RADIUS,
            self.GLOW_RADIUS * 2, self.GLOW_RADIUS * 2, self
        )
        self.glow_ring.setBrush(QBrush(Qt.NoBrush))
        self.glow_ring.setPen(QPen(QColor(200, 200, 200, 50), 1, Qt.DashLine))
        self.glow_ring.setZValue(-1)

        # Type icon letter
        self.type_label = QGraphicsTextItem(self._get_type_letter(), self)
        self.type_label.setDefaultTextColor(QColor(255, 255, 255))
        type_font = QFont("Segoe UI", 12, QFont.Bold)
        self.type_label.setFont(type_font)
        br = self.type_label.boundingRect()
        self.type_label.setPos(-br.width() / 2, -br.height() / 2)

        # Connection references
        self.connection_lines: Dict[str, 'ConnectionLine'] = {}

        # Animation state
        self._pulse_timer = None
        self._is_transmitting = False

    def _get_type_letter(self) -> str:
        """Get a single letter to represent device type."""
        letters = {
            DeviceType.SENSOR: "S",
            DeviceType.ACTUATOR: "A",
            DeviceType.GATEWAY: "G",
            DeviceType.RELAY: "R",
            DeviceType.COORDINATOR: "C",
            DeviceType.END_DEVICE: "E",
            DeviceType.CONTROLLER: "⚙",
            DeviceType.MOBILE_NODE: "M",
        }
        return letters.get(self.config.device_type, "?")

    def _center_label(self):
        """Center the name label below the device circle."""
        br = self.name_label.boundingRect()
        self.name_label.setPos(-br.width() / 2, self.RADIUS + 4)

    def update_state(self, state: DeviceState):
        """Update visual state (glow ring color changes)."""
        self.config.state = state
        color = STATE_COLORS.get(state, QColor(150, 150, 150, 100))
        self.glow_ring.setPen(QPen(color, 2))

        if state == DeviceState.TRANSMITTING:
            self.glow_ring.setPen(QPen(QColor(76, 175, 80, 200), 3))
        elif state == DeviceState.RECEIVING:
            self.glow_ring.setPen(QPen(QColor(33, 150, 243, 200), 3))
        elif state == DeviceState.OFF:
            self.setOpacity(0.4)
        else:
            self.setOpacity(1.0)

    def update_battery(self, percent: float):
        """Update battery indicator bar."""
        width = max(0, min(30, 30 * percent / 100.0))
        self.battery_bar.setRect(-15, self.RADIUS + 18, width, 4)

        if percent > 50:
            self.battery_bar.setBrush(QBrush(QColor(76, 175, 80)))
        elif percent > 20:
            self.battery_bar.setBrush(QBrush(QColor(255, 193, 7)))
        else:
            self.battery_bar.setBrush(QBrush(QColor(244, 67, 54)))

    def update_name(self, name: str):
        """Update displayed name."""
        self.config.name = name
        self.name_label.setPlainText(name)
        self._center_label()

    def itemChange(self, change, value):
        """Track position changes to update connections."""
        if change == QGraphicsItem.ItemPositionHasChanged and self.scene():
            new_pos = value
            self.config.x = new_pos.x()
            self.config.y = new_pos.y()
            # Update connected lines
            for line in self.connection_lines.values():
                line.update_position()
        return super().itemChange(change, value)

    def hoverEnterEvent(self, event):
        """Show tooltip on hover."""
        self.setPen(QPen(self.base_color.lighter(170), 3))
        tooltip = (
            f"{self.config.name}\n"
            f"Type: {self.config.device_type.name}\n"
            f"Tech: {self.config.technology.name}\n"
            f"State: {self.config.state.name}\n"
            f"Battery: {self.config.get_battery_percent():.1f}%\n"
            f"TX Power: {self.config.tx_power_dbm} dBm\n"
            f"Position: ({self.config.x:.0f}, {self.config.y:.0f})"
        )
        self.setToolTip(tooltip)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        """Reset pen on hover leave."""
        self.setPen(QPen(self.base_color.lighter(130), 2))
        super().hoverLeaveEvent(event)

    def mouseDoubleClickEvent(self, event):
        """Double-click opens property panel (handled by canvas)."""
        scene = self.scene()
        if scene and hasattr(scene, 'device_double_clicked'):
            scene.device_double_clicked.emit(self.config.id)
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event):
        """Right-click context menu with quick actions for this device."""
        menu = QMenu()
        menu.setStyleSheet(
            "QMenu { background: #1a1a2e; color: #e0e0e8; border: 1px solid #2a2a4a; }"
            "QMenu::item:selected { background: #00bcd4; color: #000; }"
        )

        props_act = menu.addAction("Properties")
        connect_act = menu.addAction("Connect Mode From Here")
        delete_act = menu.addAction("Delete Device")

        chosen = menu.exec_(event.screenPos())
        scene = self.scene()
        if chosen == props_act and scene and hasattr(scene, "device_selected"):
            scene.device_selected.emit(self.config.id)
            if hasattr(scene, "device_double_clicked"):
                scene.device_double_clicked.emit(self.config.id)
        elif chosen == connect_act and scene and hasattr(scene, "start_connect_mode"):
            scene.start_connect_mode(self.config.id)
        elif chosen == delete_act and scene and hasattr(scene, "remove_device"):
            scene.remove_device(self.config.id)


# ═══════════════════════════════════════════════════════════════════════
# CONNECTION LINE
# ═══════════════════════════════════════════════════════════════════════


class ConnectionLine(QGraphicsLineItem):
    """
    Visual representation of a wireless link between two devices.

    Features:
      - Dashed line with signal-quality-based color
      - RSSI label at midpoint
      - Distance label
      - Animated packet dots during simulation
    """

    def __init__(self, device_a: DeviceGraphicsItem,
                 device_b: DeviceGraphicsItem,
                 connection: Connection, parent=None):
        super().__init__(parent)

        self.device_a = device_a
        self.device_b = device_b
        self.connection = connection

        # Default pen
        self.quality_color = QColor(100, 200, 100, 150)
        self.setPen(QPen(self.quality_color, 1.5, Qt.DashLine))
        self.setZValue(1)

        # Labels
        self.rssi_label = QGraphicsTextItem("", self)
        self.rssi_label.setDefaultTextColor(QColor(180, 180, 190))
        self.rssi_label.setFont(QFont("Segoe UI", 7))

        self.dist_label = QGraphicsTextItem("", self)
        self.dist_label.setDefaultTextColor(QColor(140, 140, 150))
        self.dist_label.setFont(QFont("Segoe UI", 7))

        # Register with devices
        device_a.connection_lines[connection.id] = self
        device_b.connection_lines[connection.id] = self

        self.update_position()

    def update_position(self):
        """Update line endpoints to follow device positions."""
        p1 = self.device_a.scenePos()
        p2 = self.device_b.scenePos()
        self.setLine(QLineF(p1, p2))

        # Update labels at midpoint
        mid = QPointF((p1.x() + p2.x()) / 2, (p1.y() + p2.y()) / 2)
        self.rssi_label.setPos(mid.x() + 5, mid.y() - 15)
        self.dist_label.setPos(mid.x() + 5, mid.y() + 2)

    def update_quality(self, rssi_dbm: float, distance_m: float,
                       quality_level: str = "Good"):
        """Update visual based on link quality."""
        self.connection.rssi_dbm = rssi_dbm
        self.connection.distance_m = distance_m

        color = SIGNAL_QUALITY_COLORS.get(quality_level, QColor(150, 150, 150))
        self.quality_color = color
        self.setPen(QPen(color, 1.5, Qt.DashLine))

        self.rssi_label.setPlainText(f"{rssi_dbm:.0f} dBm")
        self.dist_label.setPlainText(f"{distance_m:.0f}m")


# ═══════════════════════════════════════════════════════════════════════
# PACKET ANIMATION DOT
# ═══════════════════════════════════════════════════════════════════════


class PacketDot(QGraphicsEllipseItem):
    """Small animated dot representing a packet in transit."""

    def __init__(self, color: QColor = QColor(76, 175, 80), parent=None):
        super().__init__(-4, -4, 8, 8, parent)
        self.setBrush(QBrush(color))
        self.setPen(QPen(color.lighter(150), 1))
        self.setZValue(20)


# ═══════════════════════════════════════════════════════════════════════
# NETWORK SCENE
# ═══════════════════════════════════════════════════════════════════════


class NetworkScene(QGraphicsScene):
    """
    Custom QGraphicsScene for the IoT network canvas.

    Signals:
      - device_added(str): device_id when new device placed
      - device_selected(str): device_id when device clicked
      - device_double_clicked(str): for opening property editor
      - connection_added(str): connection_id when link created
      - device_moved(str, float, float): device_id, x, y
    """

    device_added = pyqtSignal(str)
    device_selected = pyqtSignal(str)
    device_double_clicked = pyqtSignal(str)
    connection_added = pyqtSignal(str)
    device_moved = pyqtSignal(str, float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSceneRect(-2000, -2000, 4000, 4000)
        self.setBackgroundBrush(QBrush(BG_COLOR))

        self.device_items: Dict[str, DeviceGraphicsItem] = {}
        self.connection_lines: Dict[str, ConnectionLine] = {}
        self.devices: Dict[str, DeviceConfig] = {}
        self.connections: Dict[str, Connection] = {}

        # Connection mode
        self._connecting = False
        self._connect_source: Optional[DeviceGraphicsItem] = None
        self._temp_line: Optional[QGraphicsLineItem] = None

        # Packet animation
        self._packet_dots: List[PacketDot] = []
        self._animation_timer = QTimer()
        self._animation_timer.timeout.connect(self._animate_packets)

        # Draw grid
        self._draw_grid()

    def _draw_grid(self):
        """Draw a subtle background grid (50px spacing = 50m)."""
        pen_minor = QPen(GRID_COLOR, 0.5)
        pen_major = QPen(GRID_MAJOR_COLOR, 1.0)

        for x in range(-2000, 2001, 50):
            pen = pen_major if x % 200 == 0 else pen_minor
            line = self.addLine(x, -2000, x, 2000, pen)
            line.setZValue(-10)

        for y in range(-2000, 2001, 50):
            pen = pen_major if y % 200 == 0 else pen_minor
            line = self.addLine(-2000, y, 2000, y, pen)
            line.setZValue(-10)

    def add_device(self, config: DeviceConfig) -> DeviceGraphicsItem:
        """
        Add a device to the scene.

        Args:
            config: Device configuration.

        Returns:
            The created DeviceGraphicsItem.
        """
        item = DeviceGraphicsItem(config)
        self.addItem(item)
        self.device_items[config.id] = item
        self.devices[config.id] = config
        self.device_added.emit(config.id)
        return item

    def remove_device(self, device_id: str):
        """Remove a device and its connections from the scene."""
        item = self.device_items.get(device_id)
        if not item:
            return

        # Remove connections
        conn_ids = list(item.connection_lines.keys())
        for conn_id in conn_ids:
            self.remove_connection(conn_id)

        self.removeItem(item)
        del self.device_items[device_id]
        del self.devices[device_id]

    def add_connection(self, device_a_id: str,
                       device_b_id: str) -> Optional[Connection]:
        """
        Create a wireless connection between two devices.

        Args:
            device_a_id: First device ID.
            device_b_id: Second device ID.

        Returns:
            The Connection object, or None if invalid.
        """
        item_a = self.device_items.get(device_a_id)
        item_b = self.device_items.get(device_b_id)
        if not item_a or not item_b:
            return None

        # Check for duplicate
        for conn in self.connections.values():
            if ((conn.device_a_id == device_a_id and conn.device_b_id == device_b_id) or
                (conn.device_a_id == device_b_id and conn.device_b_id == device_a_id)):
                return None

        conn = Connection(
            device_a_id=device_a_id,
            device_b_id=device_b_id,
        )

        # Calculate initial link quality
        link = RadioModel.assess_link_quality(
            self.devices[device_a_id], self.devices[device_b_id]
        )
        conn.rssi_dbm = link["rssi_dbm"]
        conn.snr_db = link["snr_db"]
        conn.distance_m = link["distance_m"]
        conn.path_loss_db = link["path_loss_db"]
        conn.signal_quality_percent = link["signal_quality_percent"]
        conn.is_active = link["link_active"]

        line = ConnectionLine(item_a, item_b, conn)
        line.update_quality(link["rssi_dbm"], link["distance_m"],
                           link["quality_level"])
        self.addItem(line)

        self.connection_lines[conn.id] = line
        self.connections[conn.id] = conn

        # Update device connection lists
        self.devices[device_a_id].connections.append(device_b_id)
        self.devices[device_b_id].connections.append(device_a_id)

        self.connection_added.emit(conn.id)
        return conn

    def remove_connection(self, conn_id: str):
        """Remove a connection from the scene."""
        line = self.connection_lines.get(conn_id)
        conn = self.connections.get(conn_id)
        if not line or not conn:
            return

        # Clean up device references
        a_item = self.device_items.get(conn.device_a_id)
        b_item = self.device_items.get(conn.device_b_id)
        if a_item and conn_id in a_item.connection_lines:
            del a_item.connection_lines[conn_id]
        if b_item and conn_id in b_item.connection_lines:
            del b_item.connection_lines[conn_id]

        # Remove from device connection lists
        dev_a = self.devices.get(conn.device_a_id)
        dev_b = self.devices.get(conn.device_b_id)
        if dev_a and conn.device_b_id in dev_a.connections:
            dev_a.connections.remove(conn.device_b_id)
        if dev_b and conn.device_a_id in dev_b.connections:
            dev_b.connections.remove(conn.device_a_id)

        self.removeItem(line)
        del self.connection_lines[conn_id]
        del self.connections[conn_id]

    def start_connect_mode(self, source_device_id: Optional[str] = None):
        """Enable connection drawing mode, optionally preselecting source device."""
        self._connecting = True
        self._connect_source = None
        if source_device_id:
            self._connect_source = self.device_items.get(source_device_id)

    def stop_connect_mode(self):
        """Disable connection drawing mode."""
        self._connecting = False
        self._connect_source = None
        if self._temp_line:
            self.removeItem(self._temp_line)
            self._temp_line = None

    def update_device_state(self, device_id: str, state_name: str):
        """Update device visual state."""
        item = self.device_items.get(device_id)
        if item:
            try:
                state = DeviceState[state_name]
                item.update_state(state)
            except KeyError:
                pass

    def update_device_battery(self, device_id: str, percent: float):
        """Update device battery indicator."""
        item = self.device_items.get(device_id)
        if item:
            item.update_battery(percent)

    def animate_packet(self, source_id: str, dest_id: str,
                       color: QColor = QColor(76, 175, 80)):
        """Animate a packet dot from source to destination device."""
        src = self.device_items.get(source_id)
        dst = self.device_items.get(dest_id)
        if not src or not dst:
            return

        dot = PacketDot(color)
        dot.setPos(src.scenePos())
        self.addItem(dot)
        self._packet_dots.append(dot)

        # Simple linear interpolation animation
        dot._start = src.scenePos()
        dot._end = dst.scenePos()
        dot._progress = 0.0
        dot._speed = 0.05

        if not self._animation_timer.isActive():
            self._animation_timer.start(16)  # ~60 FPS

    def _animate_packets(self):
        """Update packet dot positions."""
        to_remove = []
        for dot in self._packet_dots:
            dot._progress += dot._speed
            if dot._progress >= 1.0:
                to_remove.append(dot)
                continue
            t = dot._progress
            x = dot._start.x() + (dot._end.x() - dot._start.x()) * t
            y = dot._start.y() + (dot._end.y() - dot._start.y()) * t
            dot.setPos(x, y)

        for dot in to_remove:
            self.removeItem(dot)
            self._packet_dots.remove(dot)

        if not self._packet_dots:
            self._animation_timer.stop()

    def update_all_connections(self):
        """Recalculate link quality for all connections."""
        for conn_id, conn in self.connections.items():
            dev_a = self.devices.get(conn.device_a_id)
            dev_b = self.devices.get(conn.device_b_id)
            if dev_a and dev_b:
                link = RadioModel.assess_link_quality(dev_a, dev_b)
                conn.rssi_dbm = link["rssi_dbm"]
                conn.distance_m = link["distance_m"]
                conn.signal_quality_percent = link["signal_quality_percent"]
                conn.is_active = link["link_active"]

                line = self.connection_lines.get(conn_id)
                if line:
                    line.update_quality(
                        link["rssi_dbm"], link["distance_m"],
                        link["quality_level"]
                    )

    def clear_all(self):
        """Remove all devices and connections."""
        for conn_id in list(self.connections.keys()):
            self.remove_connection(conn_id)
        for dev_id in list(self.device_items.keys()):
            self.remove_device(dev_id)

    def get_topology(self):
        """Return current devices and connections dicts."""
        return dict(self.devices), dict(self.connections)

    def mousePressEvent(self, event):
        """Handle click events for connection mode."""
        clicked_item = self.itemAt(event.scenePos(), QTransform())

        if self._connecting and event.button() == Qt.LeftButton:
            item = clicked_item
            if isinstance(item, DeviceGraphicsItem):
                if self._connect_source is None:
                    self._connect_source = item
                    self._temp_line = QGraphicsLineItem()
                    self._temp_line.setPen(QPen(QColor(100, 200, 255, 150), 2, Qt.DashLine))
                    self.addItem(self._temp_line)
                else:
                    if item != self._connect_source:
                        self.add_connection(
                            self._connect_source.config.id,
                            item.config.id,
                        )
                    self.stop_connect_mode()
                return
            # Handle clicking on child items (labels etc.)
            parent = item.parentItem() if item else None
            if isinstance(parent, DeviceGraphicsItem):
                if self._connect_source is None:
                    self._connect_source = parent
                    self._temp_line = QGraphicsLineItem()
                    self._temp_line.setPen(QPen(QColor(100, 200, 255, 150), 2, Qt.DashLine))
                    self.addItem(self._temp_line)
                else:
                    if parent != self._connect_source:
                        self.add_connection(
                            self._connect_source.config.id,
                            parent.config.id,
                        )
                    self.stop_connect_mode()
                return

        super().mousePressEvent(event)

        # Emit selection signal reliably for device body OR child labels/icons.
        selected = self.selectedItems()
        for s_item in selected:
            if isinstance(s_item, DeviceGraphicsItem):
                self.device_selected.emit(s_item.config.id)
                return
            parent = s_item.parentItem() if s_item else None
            if isinstance(parent, DeviceGraphicsItem):
                self.device_selected.emit(parent.config.id)
                return

        # Fallback: use directly clicked item when selection list is empty.
        if isinstance(clicked_item, DeviceGraphicsItem):
            self.device_selected.emit(clicked_item.config.id)
        else:
            parent = clicked_item.parentItem() if clicked_item else None
            if isinstance(parent, DeviceGraphicsItem):
                self.device_selected.emit(parent.config.id)

    def mouseMoveEvent(self, event):
        """Update temp connection line while drawing."""
        if self._temp_line and self._connect_source:
            p1 = self._connect_source.scenePos()
            p2 = event.scenePos()
            self._temp_line.setLine(QLineF(p1, p2))
        super().mouseMoveEvent(event)


# ═══════════════════════════════════════════════════════════════════════
# NETWORK VIEW (with zoom/pan and drag-drop)
# ═══════════════════════════════════════════════════════════════════════


class NetworkView(QGraphicsView):
    """
    QGraphicsView with zoom/pan controls and drag-drop device placement.

    Controls:
      - Mouse wheel: zoom in/out
      - Middle-button drag: pan
      - Drag from palette: place new device
    """

    def __init__(self, scene: NetworkScene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHints(
            QPainter.Antialiasing |
            QPainter.SmoothPixmapTransform |
            QPainter.TextAntialiasing
        )
        self.setViewportUpdateMode(QGraphicsView.SmartViewportUpdate)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)

        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self._zoom_level = 1.0
        self._panning = False
        self._pan_start = QPointF()

        self.setAcceptDrops(True)

        # Styling
        self.setStyleSheet("""
            QGraphicsView {
                border: 1px solid #2a2a3a;
                background: #12121a;
            }
        """)

    def wheelEvent(self, event: QWheelEvent):
        """Zoom with mouse wheel."""
        factor = 1.15
        if event.angleDelta().y() > 0:
            if self._zoom_level < 5.0:
                self.scale(factor, factor)
                self._zoom_level *= factor
        else:
            if self._zoom_level > 0.2:
                self.scale(1 / factor, 1 / factor)
                self._zoom_level /= factor

    def mousePressEvent(self, event: QMouseEvent):
        """Start pan with middle button."""
        if event.button() == Qt.MiddleButton:
            self._panning = True
            self._pan_start = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        """Pan with middle button drag."""
        if self._panning:
            delta = event.pos() - self._pan_start
            self._pan_start = event.pos()
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - delta.x()
            )
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - delta.y()
            )
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        """End pan."""
        if event.button() == Qt.MiddleButton:
            self._panning = False
            self.setCursor(Qt.ArrowCursor)
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent):
        """Accept drags with device data."""
        if event.mimeData().hasText():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        """Accept drag move."""
        if event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        """Handle device drop from palette."""
        if event.mimeData().hasText():
            profile_name = event.mimeData().text()
            scene_pos = self.mapToScene(event.pos())

            # Create device from profile
            config = DeviceConfig(
                name=profile_name.split("(")[0].strip(),
                x=scene_pos.x(),
                y=scene_pos.y(),
            )
            if profile_name in REAL_DEVICE_PROFILES:
                config.apply_profile(profile_name)

            scene = self.scene()
            if isinstance(scene, NetworkScene):
                scene.add_device(config)

            event.acceptProposedAction()

    def fit_all(self):
        """Zoom to fit all items in view."""
        self.fitInView(self.scene().itemsBoundingRect(), Qt.KeepAspectRatio)
        self._zoom_level = self.transform().m11()

    def reset_zoom(self):
        """Reset to 1:1 zoom."""
        self.resetTransform()
        self._zoom_level = 1.0


class SimulationCanvas(NetworkView):
    """
    Compatibility wrapper used by the newer MainWindow API.

    Internally this reuses NetworkScene + NetworkView and translates
    scene-level signals (IDs) into richer object-based signals where needed.
    """

    device_added = pyqtSignal(object)       # DeviceConfig
    device_selected = pyqtSignal(object)    # DeviceConfig | None
    device_removed = pyqtSignal(str)        # device_id
    connection_added = pyqtSignal(object)   # Connection
    connection_removed = pyqtSignal(str)    # connection_id
    canvas_clicked = pyqtSignal()

    def __init__(self, parent=None):
        self.network_scene = NetworkScene()
        super().__init__(self.network_scene, parent)

        self.show_grid_enabled = True
        self.show_range_enabled = False

        self.network_scene.device_added.connect(self._on_scene_device_added)
        self.network_scene.device_selected.connect(self._on_scene_device_selected)
        self.network_scene.connection_added.connect(self._on_scene_connection_added)

    def _on_scene_device_added(self, device_id: str):
        config = self.network_scene.devices.get(device_id)
        if config is not None:
            self.device_added.emit(config)

    def _on_scene_device_selected(self, device_id: str):
        config = self.network_scene.devices.get(device_id)
        if config is not None:
            self.device_selected.emit(config)

    def _on_scene_connection_added(self, connection_id: str):
        conn = self.network_scene.connections.get(connection_id)
        if conn is not None:
            self.connection_added.emit(conn)

    def mousePressEvent(self, event: QMouseEvent):
        item = self.itemAt(event.pos())
        super().mousePressEvent(event)
        if item is None and event.button() == Qt.LeftButton:
            self.canvas_clicked.emit()

    def create_connection(self, source_id: str, target_id: str):
        conn = self.network_scene.add_connection(source_id, target_id)
        if conn is not None:
            self.connection_added.emit(conn)

    def auto_connect_by_range(self):
        """Connect all pairs of devices that have an active radio link."""
        ids = list(self.network_scene.devices.keys())
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                dev_a = self.network_scene.devices[ids[i]]
                dev_b = self.network_scene.devices[ids[j]]
                link = RadioModel.assess_link_quality(dev_a, dev_b)
                if link.get("link_active", False):
                    self.create_connection(ids[i], ids[j])

    def add_device(self, config: DeviceConfig) -> str:
        item = self.network_scene.add_device(config)
        self.device_added.emit(item.config)
        return item.config.id

    def remove_device(self, device_id: str):
        self.network_scene.remove_device(device_id)
        self.device_removed.emit(device_id)

    def remove_connection(self, connection_id: str):
        self.network_scene.remove_connection(connection_id)
        self.connection_removed.emit(connection_id)

    def update_device_state(self, device_id: str, state_name: str):
        self.network_scene.update_device_state(device_id, state_name)

    def mark_device_dead(self, device_id: str):
        self.network_scene.update_device_state(device_id, DeviceState.OFF.name)

    def update_connection_quality(self, conn_id: str, rssi: float):
        line = self.network_scene.connection_lines.get(conn_id)
        if line is not None:
            margin = rssi - (-100.0)
            line.update_quality(rssi, line.connection.distance_m, "Good" if margin >= 10 else "Fair")

    def toggle_grid(self):
        self.show_grid_enabled = not self.show_grid_enabled
        # Grid lines are scene items with negative Z; hide/show them in place.
        for item in self.network_scene.items():
            if isinstance(item, QGraphicsLineItem) and item.zValue() <= -10:
                item.setVisible(self.show_grid_enabled)

    def toggle_range_circles(self):
        self.show_range_enabled = not self.show_range_enabled
        for item in self.network_scene.device_items.values():
            item.set_show_range(self.show_range_enabled)

    def fit_all_in_view(self):
        self.fit_all()

    def get_topology(self) -> Dict[str, Any]:
        return {
            "devices": [dev.to_dict() for dev in self.network_scene.devices.values()],
            "connections": [conn.to_dict() for conn in self.network_scene.connections.values()],
            "view": {
                "center_x": self.mapToScene(self.viewport().rect().center()).x(),
                "center_y": self.mapToScene(self.viewport().rect().center()).y(),
                "zoom_level": self._zoom_level,
            },
        }

    def load_topology(self, data: Dict[str, Any]):
        self.clear()
        for dev_data in data.get("devices", []):
            dev = DeviceConfig.from_dict(dev_data)
            self.network_scene.add_device(dev)

        for conn_data in data.get("connections", []):
            conn = Connection.from_dict(conn_data)
            self.network_scene.add_connection(conn.device_a_id, conn.device_b_id)

    def clear(self):
        self.network_scene.clear_all()

    def get_all_devices(self) -> Dict[str, DeviceConfig]:
        return dict(self.network_scene.devices)

    def get_all_connections(self) -> Dict[str, Connection]:
        return dict(self.network_scene.connections)

    def update_device(self, config: DeviceConfig):
        if not config or config.id not in self.network_scene.devices:
            return

        self.network_scene.devices[config.id] = config
        item = self.network_scene.device_items.get(config.id)
        if item is not None:
            item.config = config
            item.update_name(config.name)
            item.update_battery(config.get_battery_percent())
            item.setPos(config.x, config.y)
