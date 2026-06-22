"""极简主义（Minimalism）主题。

设计原则：少即是多。纯白画布、发丝级细线、黑白灰为主，近黑作为唯一重点色。
不靠边框/阴影/渐变/卡片组织信息，而靠留白、网格与排版层级。交互克制——
hover 仅改变边框/文字颜色或背景，不做缩放或炫光。质感来自版面秩序，而非表面效果。
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QWidget

# --- 调色板（黑白灰单色）---
INK = "#111111"          # 近黑：正文与唯一重点色
INK_HOVER = "#333333"
GRAY = "#8A8A8E"         # 辅助文字、标签
GRAY_SOFT = "#AEAEB2"    # 更弱的提示
LINE = "#E6E6E6"         # 发丝分隔线
LINE_SOFT = "#F0F0F0"    # 行间更浅的线
FIELD_BORDER = "#DADADA"
HOVER_BG = "#F4F4F5"
SURFACE = "#FFFFFF"

FONT_FAMILIES = [
    "SF Pro Text", "-apple-system", "Segoe UI",
    "PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei", "sans-serif",
]

QSS = f"""
* {{
    font-size: 13px;
    color: {INK};
    outline: none;
}}

/* 窗口表面：纯白，发丝边框，极小圆角 */
#Surface {{
    background-color: {SURFACE};
    border: 1px solid {LINE};
    border-radius: 10px;
}}

/* 标题栏 */
#TitleBar {{ background: transparent; }}
#TitleText {{
    color: {GRAY};
    font-size: 12px;
    font-weight: 500;
    letter-spacing: 0.4px;
}}

/* 窗口控制（最小化/关闭）：扁平、仅 hover 变色 */
#WinBtn, #WinClose {{
    background: transparent;
    border: none;
    color: {GRAY};
    font-size: 14px;
    border-radius: 6px;
    min-width: 30px; max-width: 30px;
    min-height: 24px; max-height: 24px;
}}
#WinBtn:hover {{ background-color: {HOVER_BG}; color: {INK}; }}
#WinClose:hover {{ background-color: #F0E0E0; color: #C0392B; }}

/* 标签 */
QLabel {{ background: transparent; }}
#SectionLabel {{
    color: {GRAY};
    font-size: 12px;
    font-weight: 500;
    letter-spacing: 0.3px;
}}
#TitleHeading {{
    color: {INK};
    font-size: 15px;
    font-weight: 600;
}}

/* 输入框 / 下拉框：白底、细线、无填充感 */
QLineEdit, QComboBox {{
    background-color: {SURFACE};
    border: 1px solid {FIELD_BORDER};
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 20px;
    selection-background-color: {INK};
    selection-color: white;
}}
QLineEdit:focus, QComboBox:focus {{ border: 1px solid {INK}; }}
QLineEdit:read-only {{ background-color: #FAFAFA; color: {GRAY}; }}

QSpinBox {{
    background-color: {SURFACE};
    border: 1px solid {FIELD_BORDER};
    border-radius: 6px;
    padding: 4px 6px;
    min-height: 20px;
    selection-background-color: {INK};
    selection-color: white;
}}
QSpinBox:focus {{ border: 1px solid {INK}; }}
QSpinBox:disabled {{ background-color: #FAFAFA; color: {GRAY_SOFT}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 16px; border: none; background: transparent; }}
QSpinBox::up-arrow {{
    image: none; border-left: 3px solid transparent; border-right: 3px solid transparent;
    border-bottom: 4px solid {GRAY}; width: 0; height: 0;
}}
QSpinBox::down-arrow {{
    image: none; border-left: 3px solid transparent; border-right: 3px solid transparent;
    border-top: 4px solid {GRAY}; width: 0; height: 0;
}}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {GRAY};
    margin-right: 8px;
}}
QComboBox QAbstractItemView {{
    background-color: {SURFACE};
    border: 1px solid {FIELD_BORDER};
    border-radius: 6px;
    padding: 4px;
    selection-background-color: {HOVER_BG};
    selection-color: {INK};
}}

/* 次要按钮：浅灰实底 + 细线，看得出是按钮；hover 描边变深、底色加深 */
QPushButton {{
    background-color: #F5F5F6;
    border: 1px solid #D6D6D6;
    border-radius: 6px;
    padding: 6px 16px;
    min-height: 22px;
    color: {INK};
    font-weight: 500;
}}
QPushButton:hover {{ background-color: {HOVER_BG}; border: 1px solid {INK}; }}
QPushButton:pressed {{ background-color: #E8E8EA; }}
QPushButton:disabled {{ background-color: #FAFAFA; color: {GRAY_SOFT}; border-color: {LINE}; }}

/* 紧凑图标按钮（如刷新/增删）：小内边距，保证符号不被裁掉 */
QPushButton#IconBtn {{
    padding: 6px 6px;
    font-size: 15px;
    font-weight: 600;
}}

/* 主按钮：近黑实底，唯一重点 */
QPushButton#PrimaryBtn {{
    background-color: {INK};
    border: 1px solid {INK};
    color: white;
    font-weight: 600;
    padding: 7px 22px;
}}
QPushButton#PrimaryBtn:hover {{ background-color: {INK_HOVER}; border-color: {INK_HOVER}; }}
QPushButton#PrimaryBtn:pressed {{ background-color: #000000; }}
QPushButton#PrimaryBtn:disabled {{ background-color: #C8C8C8; border-color: #C8C8C8; color: white; }}

/* 复选框：细线方框，选中填近黑 */
QCheckBox {{ spacing: 8px; background: transparent; color: {INK}; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border-radius: 4px;
    border: 1px solid #C6C6C6;
    background-color: {SURFACE};
}}
QCheckBox::indicator:hover {{ border: 1px solid {GRAY}; }}
QCheckBox::indicator:checked {{
    background-color: {INK};
    border: 1px solid {INK};
}}

/* 发丝分隔线 */
#Divider {{ background-color: {LINE}; border: none; }}

/* 表格：无网格、无卡片，靠细线与留白 */
QTableWidget {{
    background-color: transparent;
    border: none;
    gridline-color: transparent;
}}
QTableWidget::item {{
    padding: 9px 8px;
    border: none;
    border-bottom: 1px solid {LINE_SOFT};
}}
QTableWidget::item:selected {{
    background-color: {HOVER_BG};
    color: {INK};
}}
QHeaderView::section {{
    background-color: transparent;
    color: {GRAY};
    border: none;
    border-bottom: 1px solid {LINE};
    padding: 8px;
    font-weight: 500;
    font-size: 12px;
}}
QTableCornerButton::section {{ background: transparent; border: none; }}

/* 进度条：细线，近黑填充 */
QProgressBar {{
    background-color: #EEEEEE;
    border: none;
    border-radius: 3px;
    height: 6px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{ background-color: {INK}; border-radius: 3px; }}

/* 滚动条：细、安静 */
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 4px 2px 4px 0; }}
QScrollBar::handle:vertical {{ background: #D2D2D4; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {GRAY_SOFT}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 0 4px 2px 4px; }}
QScrollBar::handle:horizontal {{ background: #D2D2D4; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QMessageBox {{ background-color: {SURFACE}; }}
QToolTip {{
    background-color: {INK}; color: white;
    border: none; border-radius: 5px; padding: 5px 8px;
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    f = QFont()
    f.setFamilies(FONT_FAMILIES)  # 逐字回退，保证中文正常显示
    f.setPointSize(10)
    app.setFont(f)
    app.setStyleSheet(QSS)


def soft_shadow(widget: QWidget, *, blur: int = 28, y: int = 6, alpha: int = 26) -> None:
    """极轻投影，仅用于把纯白窗口从桌面上轻微托起（克制、几乎无感）。"""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, y)
    effect.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(effect)
