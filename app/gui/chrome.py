"""无边框窗口外壳（极简）：静默标题 + 右侧细线最小化/关闭。"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QPoint, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLabel


class TitleBar(QWidget):
    """可拖动移动窗口的极简标题栏；双击切换最大化。"""

    def __init__(self, window: QWidget, title: str, icon_path: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("TitleBar")
        self._window = window
        self._drag_offset: QPoint | None = None
        self.setFixedHeight(40)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 10, 0)
        lay.setSpacing(8)

        if icon_path and os.path.exists(icon_path):
            logo = QLabel()
            logo.setPixmap(QIcon(icon_path).pixmap(QSize(18, 18)))
            lay.addWidget(logo, 0, Qt.AlignVCenter)

        self.title = QLabel(title, objectName="TitleText")
        lay.addWidget(self.title, 0, Qt.AlignVCenter)
        lay.addStretch(1)

        self.btn_min = QPushButton("−", objectName="WinBtn")    # 减号
        self.btn_close = QPushButton("✕", objectName="WinClose")  # 叉
        for b, tip in ((self.btn_min, "最小化"), (self.btn_close, "关闭")):
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            lay.addWidget(b, 0, Qt.AlignVCenter)

        self.btn_min.clicked.connect(self._window.showMinimized)
        self.btn_close.clicked.connect(self._window.close)

    # 拖动移动窗口
    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton and not self._window.isMaximized():
            self._drag_offset = event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self._window.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        self._drag_offset = None

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()
