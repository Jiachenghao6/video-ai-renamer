"""生成应用图标：极简「视频 + 命名」主题（黑底圆角 + 白色播放三角 + 文件名线条）。

输出 assets/icon.ico（多尺寸）和 assets/icon.png。
用法：python scripts/make_icon.py
"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

INK = (17, 17, 17, 255)       # 近黑（与界面主题一致）
WHITE = (255, 255, 255, 255)
DIM = (255, 255, 255, 235)


def render(size: int = 512) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size

    # 黑色圆角底
    pad = int(s * 0.055)
    radius = int(s * 0.22)
    d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=radius, fill=INK)

    # 播放三角（视频）—— 居中偏上
    cx, cy = s * 0.5, s * 0.40
    r = s * 0.155
    tri = [
        (cx - r * 0.80, cy - r),
        (cx - r * 0.80, cy + r),
        (cx + r * 1.05, cy),
    ]
    d.polygon(tri, fill=WHITE)

    # 文件名线条（命名）—— 下方三条递减
    line_h = int(s * 0.035)
    x0 = int(s * 0.30)
    widths = [0.40, 0.30, 0.22]
    y = int(s * 0.605)
    gap = int(s * 0.075)
    for i, w in enumerate(widths):
        x1 = x0 + int(s * w)
        col = WHITE if i == 0 else DIM
        d.rounded_rectangle([x0, y, x1, y + line_h], radius=line_h // 2, fill=col)
        y += gap
    return img


def main() -> None:
    os.makedirs(ASSETS, exist_ok=True)
    base = render(512)
    base.save(os.path.join(ASSETS, "icon.png"))
    sizes = [16, 24, 32, 48, 64, 128, 256]
    base.save(os.path.join(ASSETS, "icon.ico"), sizes=[(x, x) for x in sizes])
    print("wrote", os.path.join(ASSETS, "icon.ico"))
    print("wrote", os.path.join(ASSETS, "icon.png"))


if __name__ == "__main__":
    main()
