"""
Device Graphics Component
=========================
Custom QGraphicsItem representing an IoT device node.
"""

from PyQt5.QtWidgets import (
    QGraphicsItem, QGraphicsEllipseItem, QGraphicsTextItem,
    QGraphicsRectItem, QGraphicsDropShadowEffect, QMenu, QGraphicsScene
)
from PyQt5.QtCore import Qt, QRectF, QPointF
from PyQt5.QtGui import QColor, QBrush, QPen, QFont, QPainter

from core.models import DeviceConfig, DeviceType, DeviceState

class DeviceGraphicsItem(QGraphicsItem):
    """
    Visual representation of a network device on the canvas.
    """

    DEVICE_COLORS = {
        DeviceType.SENSOR: QColor("#89b4fa"),
        DeviceType.GATEWAY: QColor("#a6e3a1"),
        DeviceType.RELAY: QColor("#fab387"),
        DeviceType.COORDINATOR: QColor("#cba6f7"),
        DeviceType.ACTUATOR: QColor("#f38ba8"),
        DeviceType.CONTROLLER: QColor("#94e2d5"),
        DeviceType.END_DEVICE: QColor("#f9e2af"),
        DeviceType.MOBILE_NODE: QColor("#74c7ec"),
    }

    DEVICE_ICONS = {
        DeviceType.SENSOR: "S",
        DeviceType.GATEWAY: "G",
        DeviceType.RELAY: "R",
        DeviceType.COORDINATOR: "C",
        DeviceType.ACTUATOR: "A",
        DeviceType.CONTROLLER: "⚙",
        DeviceType.END_DEVICE: "E",
        DeviceType.MOBILE_NODE: "M",
    }

    def __init__(self, config: DeviceConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self.radius = 25
        self.show_range = False
        self.is_dead = False
        self.pulse_animation = False
        self.connected_lines = []
        self._pulse_radius = self.radius

        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setPos(config.x, config.y)
        self.setZValue(10)

        # Effect
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(0, 0, 0, 150))
        shadow.setOffset(2, 2)
        self.setGraphicsEffect(shadow)

    def boundingRect(self) -> QRectF:
        max_rad = self.get_range_pixels() if self.show_range else (self.radius + 10)
        max_rad = max(max_rad, self._pulse_radius)
        return QRectF(-max_rad, -max_rad - 10, max_rad * 2, max_rad * 2 + 50)

    def paint(self, painter: QPainter, option, widget):
        painter.setRenderHint(QPainter.Antialiasing)

        # 1. Range Circle
        if self.show_range:
            range_px = self.get_range_pixels()
            painter.setPen(QPen(QColor(255, 255, 255, 30), 1, Qt.DashLine))
            painter.setBrush(QColor(255, 255, 255, 5))
            painter.drawEllipse(QPointF(0, 0), range_px, range_px)

        # 2. Main Circle
        color = self.DEVICE_COLORS.get(self.config.device_type, QColor("#bac2de"))
        if self.is_dead:
            color = QColor("#45475a")

        painter.setBrush(QBrush(color))
        pen = QPen(QColor("#cdd6f4") if self.isSelected() else color.darker(150), 3 if self.isSelected() else 2)
        painter.setPen(pen)
        painter.drawEllipse(QPointF(0, 0), self.radius, self.radius)

        # 4. Icon
        painter.setPen(QColor("#11111b"))
        font = QFont("Segoe UI", 14, QFont.Bold)
        painter.setFont(font)
        icon = self.DEVICE_ICONS.get(self.config.device_type, "?")
        if self.is_dead:
            icon = "X"
        painter.drawText(QRectF(-self.radius, -self.radius, self.radius * 2, self.radius * 2), Qt.AlignCenter, icon)

        # 5. Name
        painter.setPen(QColor("#cdd6f4"))
        font = QFont("Segoe UI", 9)
        painter.setFont(font)
        name_rect = QRectF(-100, self.radius + 5, 200, 20)
        painter.drawText(name_rect, Qt.AlignCenter, self.config.name)

        # 6. Battery indicator
        batt_pct = self.config.get_battery_percent()
        b_color = QColor("#a6e3a1") if batt_pct > 50 else QColor("#f9e2af") if batt_pct > 20 else QColor("#f38ba8")
        if self.is_dead:
            b_color = QColor("#1e1e2e")
        painter.setBrush(b_color)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(self.radius * 0.7, -self.radius * 0.7), 6, 6)

        # 7. State ring
        state_color = QColor(0, 0, 0, 0)
        if self.config.state == DeviceState.TRANSMITTING:
            state_color = QColor("#89b4fa")  # Blue pulse
        elif self.config.state == DeviceState.RECEIVING:
            state_color = QColor("#a6e3a1")  # Green ring
        elif self.config.state == DeviceState.SLEEP:
            state_color = QColor("#45475a")  # Gray ring
            painter.setBrush(QColor("#1e1e2e", 150))
            painter.drawEllipse(QPointF(0, 0), self.radius, self.radius)
        elif self.is_dead:
            state_color = QColor("#11111b")

        if state_color.alpha() > 0:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(state_color, 4))
            painter.drawEllipse(QPointF(0, 0), self.radius + 2, self.radius + 2)

        # 8. Pulse animation
        if self.pulse_animation:
            painter.setBrush(Qt.NoBrush)
            anim_color = QColor("#89b4fa")
            anim_color.setAlpha(max(0, 255 - int(255 * (self._pulse_radius - self.radius) / 20)))
            painter.setPen(QPen(anim_color, 2))
            painter.drawEllipse(QPointF(0, 0), self._pulse_radius, self._pulse_radius)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged and self.scene():
            self.config.x = value.x()
            self.config.y = value.y()
            for line in self.connected_lines:
                line.update_position()
        return super().itemChange(change, value)

    def hoverEnterEvent(self, event):
        tt = (f"{self.config.name} ({self.config.device_type.name})\n"
              f"Freq: {self.config.frequency_mhz} MHz | Power: {self.config.tx_power_dbm} dBm\n"
              f"Battery: {self.config.get_battery_percent():.1f}%\n"
              f"State: {self.config.state.name}")
        self.setToolTip(tt)
        super().hoverEnterEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu()
        menu.setStyleSheet("QMenu { background: #1e1e2e; color: #cdd6f4; border: 1px solid #313244; }")
        
        cfg_act = menu.addAction("Configure...")
        conn_act = menu.addAction("Connect to...")
        range_act = menu.addAction("Toggle Range Circle")
        dup_act = menu.addAction("Duplicate")
        del_act = menu.addAction("Delete")
        
        action = menu.exec_(event.screenPos())
        
        if action == cfg_act:
            if hasattr(self.scene(), 'views') and len(self.scene().views()) > 0:
                self.scene().views()[0].device_selected.emit(self.config)
        elif action == conn_act:
            if hasattr(self.scene(), 'views') and len(self.scene().views()) > 0:
                self.scene().views()[0].start_connection_mode(self)
        elif action == range_act:
            self.set_show_range(not self.show_range)
        elif action == del_act:
            if hasattr(self.scene(), 'views') and len(self.scene().views()) > 0:
                self.scene().views()[0].remove_device(self.config.id)

    def update_state(self, state_name: str):
        try:
            self.config.state = DeviceState[state_name]
            self.update()
        except KeyError:
            pass

    def mark_dead(self):
        self.is_dead = True
        self.config.state = DeviceState.OFF
        self.update()

    def set_show_range(self, show: bool):
        self.show_range = show
        self.update()

    def get_range_pixels(self) -> float:
        # Scale range by a factor for visuals so it fits on screen nicely.
        # Max bounds = tx_power_dbm - sensitivity_dbm
        budget = self.config.tx_power_dbm - self.config.sensitivity_dbm
        return max(50.0, budget * 3.0)
