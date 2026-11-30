"""生成软件简约图标 assets/app.ico（圆角蓝底 + 白色播放三角）。"""
from pathlib import Path
from PIL import Image, ImageDraw

SIZE = 256
RADIUS = 58
TOP = (37, 99, 235)      # #2563eb
BOTTOM = (30, 58, 138)   # #1e3a8a


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def make_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 圆角矩形遮罩
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size - 1, size - 1], radius=int(RADIUS * size / 256), fill=255
    )

    # 纵向渐变背景
    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = bg.load()
    for y in range(size):
        col = lerp(TOP, BOTTOM, y / (size - 1))
        for x in range(size):
            px[x, y] = (*col, 255)
    img.paste(bg, (0, 0), mask)

    # 白色播放三角（居中略偏右）
    d = ImageDraw.Draw(img)
    c = size / 2
    tri_w = size * 0.34
    tri_h = size * 0.40
    left = c - tri_w * 0.18
    right = left + tri_w
    top = c - tri_h / 2
    bottom = c + tri_h / 2
    d.polygon(
        [(left, top), (right, c), (left, bottom)],
        fill=(255, 255, 255, 255),
    )
    return img


def main():
    out = Path(__file__).resolve().parent / "assets" / "app.ico"
    sizes = [16, 24, 32, 48, 64, 128, 256]
    base = make_icon(256)
    base.save(out, format="ICO", sizes=[(s, s) for s in sizes])
    print(f"图标已生成: {out}")


if __name__ == "__main__":
    main()
