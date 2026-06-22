# -*- coding: utf-8 -*-
"""生成 README 用截图 assets/screenshot.png（离屏渲染，隔离设置、不读写真实配置）。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 隔离设置文件，避免动到用户真实配置
import app.settings as S
S.SETTINGS_PATH = os.path.join(tempfile.mkdtemp(), "settings.json")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QPainter, QLinearGradient, QColor, QBrush, QFontDatabase
from PySide6.QtCore import QRect
from app.gui.main_window import MainWindow
from app.gui.theme import apply_theme

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "screenshot.png")

app = QApplication(sys.argv)
for p in (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\msyh.ttc"):
    if os.path.exists(p):
        QFontDatabase.addApplicationFont(p)
apply_theme(app)

w = MainWindow()
w.resize(1060, 700)
w.folder_edit.setText(r"D:\\footage\\2026-summer\\mood")
w._loading = True
w.table.setRowCount(0)
samples = [
    ("IMG_2381.mp4", "2026-06-21_1830_女孩望向窗外_室内逆光_孤独.mp4", "完成", False),
    ("IMG_2382.mov", "2026-06-21_0700_海浪拍打礁石_海边清晨_平静.mov", "完成", False),
    ("clip_old_03.mp4", "2026-05-12_2030_男人独自抽烟_雨夜街头_压抑.mp4", "已命名", True),
    ("DJI_0099.mp4", "2026-06-21_1715_连绵山脉_黄昏远景_空旷.mp4", "完成", False),
    ("sub\\空镜_04.mkv", "", "未命名", False),
]
for o, n, s, dim in samples:
    w._append_row(o, n, s, dim=dim)
w._loading = False
w.progress.setMaximum(5)
w.progress.setValue(4)
w.progress_label.setText("第 4 / 共 5")
w.start_btn.setEnabled(True)
w.undo_btn.setEnabled(True)
w.show()
app.processEvents()
app.processEvents()

shot = w.grab()
bg = QPixmap(shot.width(), shot.height())
p = QPainter(bg)
grad = QLinearGradient(0, 0, bg.width(), bg.height())
grad.setColorAt(0.0, QColor("#e7ecf3"))
grad.setColorAt(1.0, QColor("#d8dde6"))
p.fillRect(QRect(0, 0, bg.width(), bg.height()), QBrush(grad))
p.drawPixmap(0, 0, shot)
p.end()
bg.save(OUT, "PNG")
print("saved", OUT)
