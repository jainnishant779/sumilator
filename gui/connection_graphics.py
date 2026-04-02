"""
Connection Graphics Component
=============================
Visual line items representing wireless links on the canvas.
"""

import math
from PyQt5.QtWidgets import QGraphicsLineItem, QGraphicsTextItem, QMenu, QAction
from PyQt5.QtCore import Qt, QLineF, QPointF
from PyQt5.QtGui import QColor, QPen, QFont, QPainter

from core.models import Connection
# Avoid circular import by doing type hinting string if we wanted to
# but device_a_item is known to have scenePos() etc.

class ConnectionGraphicsItem(QGraphicsLineItem):
    """
    Visual representation of a wireless link between devices.
    """

    QUALITY_COLORS = {
        "excellent": QColor("#a6e3a1"),  # bright green
        "good": QColor("#94e2d5"),       # light green
        "fair": QColor("#f9e2af"),       # yellow
        "poor": QColor("#fab387"),       # orange
        "dead": QColor("#f38ba8")        # red (dashed line)
    }

    def __init__(self, connection: Connection,
                 device_a_item,
                 device_b_item, parent=None):
        super().__init__(parent)
        self.connection = connection
        self.device_a = device_a_item
        self.device_b = device_b_item
        self.setZValue(5)  # Below devices

        # Interaction flags
        self.setFlag(QGraphicsLineItem.ItemIsSelectable, True)
        self.setAcceptHoverEvents(True)

        self.dist_label = QGraphicsTextItem("", self)
        self.dist_label.setFont(QFont("Segoe UI", 8))
        self.rssi_label = QGraphicsTextItem("", self)
        self.rssi_label.setFont(QFont("Segoe UI", 7))

        self.update_position()
        self.update_quality()

    def update_position(self):
        """Set line endpoints from device positions."""
        p1 = self.device_a.scenePos()
        p2 = self.device_b.scenePos()
        line = QLineF(p1, p2)
        self.setLine(line)

        # Labels
        mid = QPointF((p1.x() + p2.x()) / 2, (p1.y() + p2.y()) / 2)
        self.dist_label.setPos(mid.x() - self.dist_label.boundingRect().width() / 2, mid.y() - 20)
        self.rssi_label.setPos(mid.x() - self.rssi_label.boundingRect().width() / 2, mid.y() + 5)

        # Update text if it needs redrawing
        dist = math.hypot(p2.x() - p1.x(), p2.y() - p1.y())
        self.connection.distance_m = dist
        self.dist_label.setPlainText(f"{dist:.0f}m")

    def update_quality(self, rssi: float = -90.0, margin: float = 10.0):
        """
        Recalculate link quality. Margin mapping logic simplified for visuals:
        >20 margin: excellent. 10-20: good. 5-10: fair. 0-5: poor. <0: dead
        """
        self.connection.rssi_dbm = rssi

        if margin >= 20: quality = "excellent"
        elif margin >= 10: quality = "good"
        elif margin >= 5: quality = "fair"
        elif margin > 0: quality = "poor"
        else: quality = "dead"

        base_color = self.QUALITY_COLORS.get(quality, QColor("#bac2de"))
        
        pen_style = Qt.DashLine if quality == "dead" or not self.connection.is_active else Qt.SolidLine
        thickness = 3 if self.isSelected() else 2
        
        self.setPen(QPen(base_color, thickness, pen_style))
        self.dist_label.setDefaultTextColor(base_color)
        self.rssi_label.setDefaultTextColor(base_color.darker(120))
        self.rssi_label.setPlainText(f"{rssi:.0f}dBm")

        # Reposition to center
        self.update_position()

    def paint(self, painter: QPainter, option, widget):
        """
        Custom paint to draw an arrow in the center.
        """
        super().paint(painter, option, widget)
        
        # Draw Arrow
        line = self.line()
        if line.length() < 20: return
        
        mid = line.center()
        angle = math.radians(line.angle())
        
        arrow_size = 8
        p1 = QPointF(mid.x() - arrow_size * math.cos(angle - math.pi / 6),
                     mid.y() + arrow_size * math.sin(angle - math.pi / 6))
        p2 = QPointF(mid.x() - arrow_size * math.cos(angle + math.pi / 6),
                     mid.y() + arrow_size * math.sin(angle + math.pi / 6))
        
        painter.setBrush(self.pen().color())
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(mid, p1, p2)

    def contextMenuEvent(self, event):
        menu = QMenu()
        menu.setStyleSheet("QMenu { background: #181825; color: #cdd6f4; }")
        
        details = menu.addAction("Link Details...")
        delete = menu.addAction("Delete Connection")
        
        action = menu.exec_(event.screenPos())
        if action == delete:
            view = self.scene().views()[0] if self.scene().views() else None
            if view:
                view.remove_connection(self.connection.id)
        elif action == details:
            print(self.show_link_details())

    def show_link_details(self) -> str:
        """Format complete link budget info."""
        return (
            f"Link Budget:\n"
            f"Distance: {self.connection.distance_m:.1f} m\n"
            f"RSSI: {self.connection.rssi_dbm:.1f} dBm\n"
        )
