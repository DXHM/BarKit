"""终端图片预览。

三种渲染模式：
    blocks  使用 Unicode 半块字符 █ ▀ ▄，分辨率是 ASCII 的 2 倍，适合条码 / 二维码
    color   真彩色半块渲染，需要终端支持 ANSI truecolor（Windows Terminal 支持）
    ascii   纯 ASCII 字符画，兼容任何终端

关键点：终端字符单元大约是“宽:高 = 1:2”，
所以纵向像素要乘 2 再折算，否则图片会被压扁。
"""

from __future__ import annotations

from typing import Optional

from PIL import Image

__all__ = [
    "otsu_threshold",
    "render_blocks",
    "render_ascii",
    "render_color",
    "render",
    "CELL_ASPECT",
]

#: 终端字符高宽比（字符高度 ≈ 2 倍宽度）
CELL_ASPECT = 2.0

_ASCII_RAMP = "@%#*+=-:. "
_BLOCK_FULL = "\u2588"  # █
_BLOCK_TOP = "\u2580"  # ▀
_BLOCK_BOTTOM = "\u2584"  # ▄


# --------------------------------------------------------------------------- #
# 工具
# --------------------------------------------------------------------------- #
def otsu_threshold(gray: Image.Image) -> int:
    """Otsu 自适应阈值，条码这类双峰图像效果很好。

    注意：黑白分明的图片（条码、二维码）在两个峰之间是一整段“平顶”，
    直接返回使类间方差最大的灰度级会得到 0，导致整张图被判成白色。
    这里改成返回该点两类均值的中间值，稳定得多。
    """
    histogram = gray.histogram()
    total = sum(histogram)
    if total == 0:
        return 127

    sum_all = sum(level * count for level, count in enumerate(histogram))
    weight_bg = 0
    sum_bg = 0.0
    best_variance = -1.0
    best_pair = (0.0, 255.0)

    for level in range(256):
        weight_bg += histogram[level]
        if weight_bg == 0:
            continue
        weight_fg = total - weight_bg
        if weight_fg == 0:
            break
        sum_bg += level * histogram[level]
        mean_bg = sum_bg / weight_bg
        mean_fg = (sum_all - sum_bg) / weight_fg
        variance = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
        if variance > best_variance:
            best_variance = variance
            best_pair = (mean_bg, mean_fg)

    mean_bg, mean_fg = best_pair
    threshold = int(round((mean_bg + mean_fg) / 2))
    return max(1, min(254, threshold))


def _resize(gray: Image.Image, width: int, rows_per_char: int) -> Image.Image:
    """按终端字符比例缩放，保证高宽比正确。"""
    src_width, src_height = gray.size
    if src_width <= 0 or src_height <= 0:
        return gray

    width = max(1, width)
    pixel_rows = round(
        width * src_height * rows_per_char / (CELL_ASPECT * src_width)
    )
    pixel_rows = max(rows_per_char, pixel_rows)

    # 半块渲染时，行数必须是 2 的整数倍
    if rows_per_char > 1:
        pixel_rows += pixel_rows % rows_per_char

    return gray.resize((width, pixel_rows), Image.LANCZOS)


def _trim(line: str) -> str:
    stripped = line.rstrip()
    return "" if not stripped.strip() else stripped


# --------------------------------------------------------------------------- #
# 渲染
# --------------------------------------------------------------------------- #
def render_blocks(
    image: Image.Image,
    width: int = 64,
    *,
    invert: bool = False,
    threshold: Optional[int] = None,
) -> str:
    """黑白半块渲染，条码 / 二维码首选。"""
    gray = image.convert("L")
    if threshold is None:
        threshold = otsu_threshold(gray)

    small = _resize(gray, width, rows_per_char=2)
    pixel_width, pixel_height = small.size
    pixels = list(small.getdata())

    lines = []
    for y in range(0, pixel_height, 2):
        chars = []
        row_top = y * pixel_width
        row_bottom = (y + 1) * pixel_width

        for x in range(pixel_width):
            top_dark = pixels[row_top + x] < threshold
            if y + 1 < pixel_height:
                bottom_dark = pixels[row_bottom + x] < threshold
            else:
                bottom_dark = top_dark

            if invert:
                top_dark, bottom_dark = not top_dark, not bottom_dark

            if top_dark and bottom_dark:
                chars.append(_BLOCK_FULL)
            elif top_dark:
                chars.append(_BLOCK_TOP)
            elif bottom_dark:
                chars.append(_BLOCK_BOTTOM)
            else:
                chars.append(" ")

        lines.append(_trim("".join(chars)))

    return "\n".join(lines)


def render_ascii(image: Image.Image, width: int = 72) -> str:
    """灰度字符画，兼容性最好，但条码细节会糊。"""
    gray = image.convert("L")
    small = _resize(gray, width, rows_per_char=1)
    pixel_width, pixel_height = small.size
    pixels = list(small.getdata())
    ramp = _ASCII_RAMP

    lines = []
    for y in range(pixel_height):
        offset = y * pixel_width
        chars = [
            ramp[min(pixels[offset + x] * len(ramp) // 256, len(ramp) - 1)]
            for x in range(pixel_width)
        ]
        lines.append(_trim("".join(chars)))

    return "\n".join(lines)


def render_color(image: Image.Image, width: int = 64) -> str:
    """真彩色半块渲染：上半个字符显示上方像素色，下半个显示下方像素色。"""
    rgb = image.convert("RGB")
    small = _resize(rgb, width, rows_per_char=2)
    pixel_width, pixel_height = small.size
    pixels = list(small.getdata())

    reset = "\x1b[0m"
    lines = []
    for y in range(0, pixel_height, 2):
        parts = []
        for x in range(pixel_width):
            top = pixels[y * pixel_width + x]
            if y + 1 < pixel_height:
                bottom = pixels[(y + 1) * pixel_width + x]
            else:
                bottom = top
            parts.append(
                f"\x1b[38;2;{top[0]};{top[1]};{top[2]}m"
                f"\x1b[48;2;{bottom[0]};{bottom[1]};{bottom[2]}m{_BLOCK_TOP}"
            )
        lines.append("".join(parts) + reset)

    return "\n".join(lines)


def render(
    image: Image.Image,
    width: int = 64,
    *,
    mode: str = "blocks",
    invert: bool = False,
) -> str:
    """统一入口，mode 取 blocks / ascii / color。"""
    if mode == "ascii":
        return render_ascii(image, width)
    if mode == "color":
        return render_color(image, width)
    return render_blocks(image, width, invert=invert)
