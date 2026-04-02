"""Application theme helpers for LPSim GUI."""

LIGHT_THEME = """
QMainWindow, QWidget {
    background-color: #F5F5F5;
    color: #212121;
    font-family: "Segoe UI", "Arial", sans-serif;
    font-size: 12px;
}
QMenuBar {
    background-color: #FFFFFF;
    color: #212121;
    border-bottom: 1px solid #E0E0E0;
}
QMenuBar::item:selected {
    background-color: #E3F2FD;
    color: #1565C0;
}
QMenu {
    background-color: #FFFFFF;
    color: #212121;
    border: 1px solid #E0E0E0;
}
QMenu::item:selected {
    background-color: #E3F2FD;
    color: #1565C0;
}
QMenu::separator {
    height: 1px;
    background: #E0E0E0;
    margin: 4px 8px;
}
QStatusBar {
    background-color: #FFFFFF;
    color: #616161;
    border-top: 1px solid #E0E0E0;
    font-size: 11px;
}
QToolBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E0E0E0;
    spacing: 4px;
    padding: 2px;
}
QToolBar QToolButton {
    background: #FFFFFF;
    border: 1px solid #D0D0D0;
    border-radius: 6px;
    padding: 4px 8px;
    color: #424242;
    font-size: 13px;
    min-width: 32px;
    min-height: 32px;
}
QToolBar QToolButton:hover {
    background: #E3F2FD;
    border-color: #90CAF9;
    color: #1565C0;
}
QToolBar QToolButton:checked {
    background: #BBDEFB;
    border-color: #64B5F6;
    color: #0D47A1;
}
QDockWidget::title {
    background: #F5F5F5;
    color: #424242;
    border: 1px solid #E0E0E0;
    padding: 4px;
    font-weight: bold;
}
QSplitter::handle {
    background: #E0E0E0;
    width: 2px;
    height: 2px;
}
QTabWidget::pane {
    border: 1px solid #E0E0E0;
    background: #FFFFFF;
}
QTabBar::tab {
    background: #F5F5F5;
    color: #616161;
    padding: 6px 14px;
    border: 1px solid #E0E0E0;
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}
QTabBar::tab:selected {
    background: #FFFFFF;
    color: #1565C0;
    border-bottom: 2px solid #1976D2;
}
QGroupBox {
    border: 1px solid #E0E0E0;
    border-radius: 6px;
    margin-top: 10px;
    background: #FFFFFF;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: #1565C0;
    font-weight: 600;
}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background: #FFFFFF;
    color: #212121;
    border: 1px solid #BDBDBD;
    border-radius: 4px;
    padding: 4px 6px;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 1px solid #1976D2;
}
QPushButton {
    background: #FFFFFF;
    color: #424242;
    border: 1px solid #BDBDBD;
    border-radius: 6px;
    padding: 6px 12px;
}
QPushButton:hover {
    background: #E3F2FD;
    border-color: #90CAF9;
    color: #1565C0;
}
QTableWidget, QTableView {
    background: #FFFFFF;
    color: #212121;
    alternate-background-color: #FAFAFA;
    gridline-color: #EEEEEE;
    border: 1px solid #E0E0E0;
}
QHeaderView::section {
    background: #F5F5F5;
    color: #616161;
    border: none;
    border-bottom: 1px solid #E0E0E0;
    padding: 6px 8px;
    font-weight: 600;
}
QGraphicsView {
    background-color: #FAFAFA;
    border: 1px solid #E0E0E0;
}
"""


def apply_theme(app):
    """Apply the professional light theme."""
    app.setStyleSheet(LIGHT_THEME)
