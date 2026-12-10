# -*- coding: utf-8 -*-
"""生成应用图标 assets/icon.ico（无第三方素材，纯绘制）。

用法：python tools/make_icon.py
"""
import os
import sys

from PIL import Image, ImageDraw

BLUE = (59, 91, 253, 255)
DEEP = (37, 64, 220, 255)
WHITE = (255, 255, 255, 255)


def draw(size=1024):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 圆角底板（渐变用两层叠出层次）
    r = int(size * 0.24)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=r, fill=DEEP)
    d.rounded_rectangle([0, 0, size - 1, int(size * 0.82)], radius=r, fill=BLUE)

    # 漏斗：上宽下窄，中间留一道缝表示"筛"
    cx = size / 2
    top = size * 0.26
    neck = size * 0.60
    half_top = size * 0.245
    half_neck = size * 0.085

    d.polygon(
        [
            (cx - half_top, top),
            (cx + half_top, top),
            (cx + half_neck, neck),
            (cx - half_neck, neck),
        ],
        fill=WHITE,
    )
    # 漏斗口
    d.rounded_rectangle(
        [cx - half_neck * 1.9, neck, cx + half_neck * 1.9, neck + size * 0.075],
        radius=int(size * 0.02),
        fill=WHITE,
    )
    # 筛掉的一滴
    drop_r = size * 0.042
    d.ellipse(
        [cx - drop_r, size * 0.745, cx + drop_r, size * 0.745 + drop_r * 2],
        fill=(255, 255, 255, 210),
    )
    return img


def _utf8_stdout():
    """Windows CI 的控制台是 cp1252，打印中文会 UnicodeEncodeError。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

def main():
    _utf8_stdout()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root, "assets")
    os.makedirs(out_dir, exist_ok=True)
    big = draw(1024)
    ico = os.path.join(out_dir, "icon.ico")
    big.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    png = os.path.join(out_dir, "icon.png")
    big.resize((256, 256), Image.LANCZOS).save(png)
    print("wrote", ico, os.path.getsize(ico), "bytes")
    print("wrote", png, os.path.getsize(png), "bytes")


if __name__ == "__main__":
    main()
