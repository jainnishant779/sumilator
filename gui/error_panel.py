"""Validation and configuration issue panel."""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)


class ErrorPanel(QWidget):
    """Show configuration validation issues with suggested fixes."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        header = QHBoxLayout()
        self.title = QLabel("Configuration Validation")
        self.title.setStyleSheet("font-size: 14px; font-weight: 700;")
        header.addWidget(self.title)
        header.addStretch()

        self.summary = QLabel("")
        self.summary.setStyleSheet("font-weight: 600;")
        header.addWidget(self.summary)

        self.btn_recheck = QPushButton("Re-validate")
        self.btn_recheck.setProperty("primary", "true")
        header.addWidget(self.btn_recheck)

        layout.addLayout(header)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Status", "Parameter", "Problem", "Solution"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(False)

        hv = self.tree.header()
        hv.setStretchLastSection(True)
        hv.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hv.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hv.setSectionResizeMode(2, QHeaderView.Stretch)
        hv.setSectionResizeMode(3, QHeaderView.Stretch)

        layout.addWidget(self.tree)

    def show_results(self, results):
        self.tree.clear()

        n_errors = 0
        n_warnings = 0
        n_info = 0

        for r in results:
            severity = r.get("severity", "info")
            item = QTreeWidgetItem()

            if severity == "error":
                item.setText(0, "Error")
                item.setForeground(0, QColor("#C62828"))
                n_errors += 1
            elif severity == "warning":
                item.setText(0, "Warning")
                item.setForeground(0, QColor("#E65100"))
                n_warnings += 1
            else:
                item.setText(0, "Info")
                item.setForeground(0, QColor("#1565C0"))
                n_info += 1

            item.setText(1, r.get("parameter", ""))
            item.setText(2, r.get("message", ""))
            item.setText(3, r.get("solution", ""))

            if severity == "error":
                f = QFont()
                f.setBold(True)
                for col in range(4):
                    item.setFont(col, f)

            self.tree.addTopLevelItem(item)

        if n_errors > 0:
            self.summary.setText(f"{n_errors} error(s), {n_warnings} warning(s)")
            self.summary.setStyleSheet("font-weight: 600; color: #C62828;")
        elif n_warnings > 0:
            self.summary.setText(f"{n_warnings} warning(s)")
            self.summary.setStyleSheet("font-weight: 600; color: #E65100;")
        else:
            self.summary.setText("All checks passed")
            self.summary.setStyleSheet("font-weight: 600; color: #2E7D32;")

    def clear(self):
        self.tree.clear()
        self.summary.setText("")
