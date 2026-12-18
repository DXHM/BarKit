"""条码 / 二维码生成。

一维码走 python-barcode（支持 PNG / SVG），二维码走 qrcode。
生成完成后会校验文件是否真的落盘，避免出现“提示成功但没有文件”的情况。
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

__all__ = ["generate", "generate_barcode", "generate_qr", "safe_filename"]


_SAFE_RE = re.compile(r"[^0-9A-Za-z._-]+")


def safe_filename(text: str, limit: int = 40) -> str:
    """把编码内容变成可用的文件名片段。"""
    name = _SAFE_RE.sub("_", text).strip("._-")
    return (name or "code")[:limit]


def _qr_error_level(name: str):
    import qrcode.constants as constants

    mapping = {
        "L": constants.ERROR_CORRECT_L,
        "M": constants.ERROR_CORRECT_M,
        "Q": constants.ERROR_CORRECT_Q,
        "H": constants.ERROR_CORRECT_H,
    }
    return mapping.get(name.upper(), constants.ERROR_CORRECT_M)


def generate_qr(
    content: str,
    output: str,
    *,
    box_size: int = 10,
    border: int = 4,
    ecc: str = "M",
    fill: str = "black",
    back: str = "white",
) -> str:
    """生成二维码图片，返回实际写入的绝对路径。"""
    import qrcode

    qr = qrcode.QRCode(
        version=None,
        error_correction=_qr_error_level(ecc),
        box_size=box_size,
        border=border,
    )
    qr.add_data(content)
    qr.make(fit=True)

    image = qr.make_image(fill_color=fill, back_color=back)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target)
    return str(target.resolve())


def generate_barcode(
    key: str,
    content: str,
    output: str,
    *,
    draw_text: bool = True,
    module_width: float = 0.25,
    module_height: float = 15.0,
    font_size: int = 10,
    quiet_zone: float = 6.5,
    dpi: int = 300,
) -> str:
    """生成一维条码，返回实际写入的绝对路径。"""
    from barcode import get_barcode_class

    barcode_class = get_barcode_class(key)
    target = Path(output).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)

    suffix = target.suffix.lower()
    stem = target.with_suffix("") if suffix else target

    if suffix == ".svg":
        from barcode.writer import SVGWriter

        writer = SVGWriter()
        barcode_obj = barcode_class(content, writer=writer)
        written = Path(barcode_obj.save(str(stem)))
    else:
        from barcode.writer import ImageWriter

        writer = ImageWriter()
        options = {
            "module_width": module_width,
            "module_height": module_height,
            "write_text": draw_text,
            "font_size": font_size,
            "text_distance": 4.0,
            "quiet_zone": quiet_zone,
            "dpi": dpi,
        }
        barcode_obj = barcode_class(content, writer=writer)
        written = Path(barcode_obj.save(str(stem), options))

    if not written.exists():
        raise RuntimeError(f"生成结束但找不到文件：{written}")
    return str(written.resolve())


def generate(
    key: str,
    content: str,
    output: Optional[str] = None,
    *,
    draw_text: bool = True,
    module_width: float = 0.25,
    module_height: float = 15.0,
    font_size: int = 10,
    box_size: int = 10,
    border: int = 4,
    ecc: str = "M",
) -> str:
    """统一入口：按 key 分发到二维码或一维码。"""
    from .registry import QR_KEY, get_spec

    spec = get_spec(key)
    if spec is None:
        raise ValueError(f"未知的条码类型：{key}")

    content = spec.normalize_content(content)

    if output is None:
        suffix = ".png"
        output = f"{key}-{safe_filename(content)}{suffix}"

    if key == QR_KEY:
        return generate_qr(
            content,
            output,
            box_size=box_size,
            border=border,
            ecc=ecc,
        )

    return generate_barcode(
        spec.impl_key,
        content,
        output,
        draw_text=draw_text,
        module_width=module_width,
        module_height=module_height,
        font_size=font_size,
    )
