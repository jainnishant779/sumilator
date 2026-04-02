"""Real-time packet and device animations for LPSim."""

from __future__ import annotations

from typing import List, Dict, Any

from PyQt5.QtCore import QPointF, QVariantAnimation, QEasingCurve, QAbstractAnimation, QTimer, Qt
from PyQt5.QtGui import QColor, QBrush, QPen
from PyQt5.QtWidgets import QGraphicsScene, QGraphicsEllipseItem


class PacketDot(QGraphicsEllipseItem):
    """Small animated dot representing a packet in transit."""

    def __init__(self, color: QColor, size: float = 8):
        super().__init__(-size / 2.0, -size / 2.0, size, size)
        self.setBrush(QBrush(color))
        self.setPen(QPen(Qt.NoPen))
        self.setZValue(20)


class PulseEffect(QGraphicsEllipseItem):
    """Expanding ring effect for TX/RX/collision visualization."""

    def __init__(self, center: QPointF, color: QColor, max_radius: float = 50):
        super().__init__(-2, -2, 4, 4)
        self.setPos(center)
        self.max_radius = max_radius
        self.base_color = QColor(color)
        self.setBrush(QBrush(Qt.NoBrush))
        self.setPen(QPen(self.base_color, 2))
        self.setZValue(18)


class PacketAnimationManager:
    """Manages animated packet dots moving along connection lines."""

    PACKET_COLORS = {
        "DATA": QColor("#89b4fa"),
        "ACK": QColor("#a6e3a1"),
        "BEACON": QColor("#f9e2af"),
        "CONTROL": QColor("#cdd6f4"),
        "COLLISION": QColor("#f38ba8"),
    }

    def __init__(self, scene: QGraphicsScene):
        self.scene = scene
        self.active_animations: List[QVariantAnimation] = []
        self.animation_speed = 1.0

    def animate_packet(self, source_item, target_item, packet_type: str, duration_ms: float, success: bool):
        """Create and start a packet animation from source to target."""
        start = source_item.scenePos()
        end = target_item.scenePos()
        color = self.PACKET_COLORS.get(packet_type.upper(), self.PACKET_COLORS["DATA"])

        dot = PacketDot(color, size=8)
        dot.setPos(start)
        self.scene.addItem(dot)

        scaled_duration = max(120, int(duration_ms / max(self.animation_speed, 0.05)))

        anim = QVariantAnimation()
        anim.setDuration(scaled_duration)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.InOutCubic)

        def _on_update(v):
            t = float(v)
            dot.setPos(
                start.x() + (end.x() - start.x()) * t,
                start.y() + (end.y() - start.y()) * t,
            )

        def _on_finished():
            if success:
                self._pulse(end, QColor("#a6e3a1"))
            else:
                mid = QPointF((start.x() + end.x()) / 2.0, (start.y() + end.y()) / 2.0)
                self._pulse(mid, QColor("#f38ba8"))
            self.scene.removeItem(dot)
            if anim in self.active_animations:
                self.active_animations.remove(anim)

        anim.valueChanged.connect(_on_update)
        anim.finished.connect(_on_finished)
        self.active_animations.append(anim)
        anim.start(QAbstractAnimation.DeleteWhenStopped)

    def animate_collision(self, position: QPointF):
        """Show red burst animation at collision point."""
        self._pulse(position, QColor("#f38ba8"), max_radius=60)

    def animate_state_change(self, device_item, new_state: str):
        """Pulse ring when device state changes."""
        state = (new_state or "").upper()
        center = device_item.scenePos()
        if state in ("TRANSMITTING", "TX"):
            self._pulse(center, QColor("#89b4fa"), max_radius=55)
        elif state in ("RECEIVING", "RX"):
            self._pulse(center, QColor("#a6e3a1"), max_radius=45)
        elif state == "SLEEP":
            device_item.setOpacity(0.75)
        elif state in ("WAKE", "IDLE"):
            device_item.setOpacity(1.0)

    def set_speed(self, speed: float):
        """Adjust animation speed."""
        self.animation_speed = max(0.1, float(speed))

    def clear_all(self):
        """Stop and clear active animations."""
        for anim in list(self.active_animations):
            anim.stop()
        self.active_animations.clear()

    def _pulse(self, center: QPointF, color: QColor, max_radius: float = 50):
        effect = PulseEffect(center=center, color=color, max_radius=max_radius)
        self.scene.addItem(effect)

        anim = QVariantAnimation()
        anim.setDuration(max(180, int(450 / max(self.animation_speed, 0.05))))
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)

        def _on_update(v):
            t = float(v)
            r = 2.0 + (max_radius - 2.0) * t
            effect.setRect(-r, -r, r * 2.0, r * 2.0)
            c = QColor(color)
            c.setAlpha(max(0, int(255 * (1.0 - t))))
            effect.setPen(QPen(c, 2))

        def _on_finished():
            self.scene.removeItem(effect)
            if anim in self.active_animations:
                self.active_animations.remove(anim)

        anim.valueChanged.connect(_on_update)
        anim.finished.connect(_on_finished)
        self.active_animations.append(anim)
        anim.start(QAbstractAnimation.DeleteWhenStopped)


class DeviceStateAnimator:
    """Handles smooth transitions of device visual properties."""

    def __init__(self):
        self.timers: Dict[str, QTimer] = {}

    def update_battery_indicator(self, device_item, percent):
        """Smoothly update battery UI by delegating to device item method."""
        try:
            device_item.update_battery(float(percent))
        except Exception:
            return

    def update_state_indicator(self, device_item, state):
        """Update state ring using the item's state update function."""
        try:
            device_item.update_state(state)
        except Exception:
            return
