"""图片解码：多后端自动回退。

后端优先级（装哪个用哪个，第一个能出结果的就够）：
    1. zxing-cpp   —— 纯 Python 轮子，Windows 免折腾，格式识别最准
    2. pyzbar      —— 经典方案，Windows 需要 zbar 动态库
    3. OpenCV      —— 兜底，支持常见二维码与一维码

找不到结果时会自动重试：旋转 90°/180°/270°、放大 2 倍、Otsu 二值化、反色。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Iterable, Optional

from PIL import Image, ImageOps

from .preview import otsu_threshold

__all__ = [
    "ScanResult",
    "DecodeOutcome",
    "available_backends",
    "decode_image",
    "decode_images",
]


@dataclass
class ScanResult:
    """单条扫码结果。"""

    text: str
    fmt: str
    backend: str
    polygon: Optional[list] = None
    raw: bytes = b""

    def as_dict(self) -> dict:
        return {
            "text": self.text,
            "format": self.fmt,
            "backend": self.backend,
            "polygon": [list(point) for point in self.polygon] if self.polygon else None,
        }


@dataclass
class DecodeOutcome:
    """一张图片的解码结果。"""

    image: str
    results: list = field(default_factory=list)
    variants_tried: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.results)


# --------------------------------------------------------------------------- #
# 后端实现
# --------------------------------------------------------------------------- #
def _backend_zxingcpp(image: Image.Image) -> list:
    import zxingcpp

    found = []
    for item in zxingcpp.read_barcodes(image):
        text = getattr(item, "text", "") or ""
        if not text:
            continue
        fmt = getattr(getattr(item, "format", None), "name", None) or str(
            getattr(item, "format", "")
        )
        polygon = None
        position = getattr(item, "position", None)
        if position is not None:
            corners = (
                getattr(position, "top_left", None),
                getattr(position, "top_right", None),
                getattr(position, "bottom_right", None),
                getattr(position, "bottom_left", None),
            )
            if all(corner is not None for corner in corners):
                polygon = [(float(c.x), float(c.y)) for c in corners]
        found.append(
            ScanResult(
                text=text,
                fmt=fmt.replace(" ", "") or "UNKNOWN",
                backend="zxing-cpp",
                polygon=polygon,
            )
        )
    return found


def _backend_pyzbar(image: Image.Image) -> list:
    from pyzbar.pyzbar import decode as zbar_decode

    found = []
    for item in zbar_decode(image):
        text = item.data.decode("utf-8", errors="replace")
        polygon = (
            [(float(p.x), float(p.y)) for p in item.polygon] if item.polygon else None
        )
        found.append(
            ScanResult(
                text=text,
                fmt=item.type,
                backend="pyzbar",
                polygon=polygon,
                raw=item.data,
            )
        )
    return found


def _backend_opencv(image: Image.Image) -> list:
    import cv2
    import numpy as np

    array = np.array(image.convert("RGB"))
    bgr = cv2.cvtColor(array, cv2.COLOR_RGB2BGR)
    found = []

    # 二维码
    try:
        detector = cv2.QRCodeDetector()
        ok, texts, points, _ = detector.detectAndDecodeMulti(bgr)
        if ok:
            for index, text in enumerate(texts or []):
                if text:
                    polygon = None
                    if points is not None and len(points) > index:
                        polygon = [(float(x), float(y)) for x, y in points[index]]
                    found.append(
                        ScanResult(text=text, fmt="QRCODE", backend="opencv", polygon=polygon)
                    )
    except Exception:
        pass

    # 一维码
    try:
        bar_detector = cv2.barcode.BarcodeDetector()
        ok, infos, types, _ = bar_detector.detectAndDecodeWithType(bgr)
        if ok:
            for index, info in enumerate(infos or []):
                if not info:
                    continue
                fmt = ""
                if types is not None and len(types) > index:
                    fmt = str(types[index])
                found.append(
                    ScanResult(text=info, fmt=fmt or "1D", backend="opencv")
                )
    except Exception:
        pass

    return found


_BACKENDS = (
    ("zxing-cpp", _backend_zxingcpp, "zxingcpp"),
    ("pyzbar", _backend_pyzbar, "pyzbar"),
    ("opencv", _backend_opencv, "cv2"),
)


def available_backends() -> list:
    """返回当前环境可用后端名列表。"""
    import importlib

    names = []
    for name, _func, module in _BACKENDS:
        try:
            importlib.import_module(module)
        except Exception:
            continue
        names.append(name)
    return names


# --------------------------------------------------------------------------- #
# 重试策略
# --------------------------------------------------------------------------- #
def _binarize(image: Image.Image) -> Image.Image:
    gray = image.convert("L")
    threshold = otsu_threshold(gray)
    return gray.point(lambda value: 255 if value >= threshold else 0).convert("RGB")


def _variants(image: Image.Image) -> Iterable[tuple]:
    """依次产出 (说明, 图像) 的候选变体。"""
    base = ImageOps.exif_transpose(image).convert("RGB")
    yield "原图", base

    for angle, label in ((270, "旋转 90°"), (180, "旋转 180°"), (90, "旋转 270°")):
        yield label, base.rotate(angle, expand=True)

    width, height = base.size
    if max(width, height) < 1200:
        yield "放大 2 倍", base.resize((width * 2, height * 2), Image.LANCZOS)

    yield "二值化", _binarize(base)
    yield "反色", ImageOps.invert(base)


# --------------------------------------------------------------------------- #
# 对外接口
# --------------------------------------------------------------------------- #
def decode_image(
    path: str,
    *,
    backends: Optional[list] = None,
    try_variants: bool = True,
) -> DecodeOutcome:
    """解码单张图片，返回该图片上的全部条码 / 二维码。"""
    outcome = DecodeOutcome(image=os.fspath(path))

    if not os.path.isfile(path):
        outcome.errors.append(f"文件不存在：{path}")
        return outcome

    try:
        image = Image.open(path)
        image.load()
    except Exception as exc:  # 图片损坏 / 格式不支持
        outcome.errors.append(f"无法读取图片：{exc}")
        return outcome

    selected = backends or available_backends()
    if not selected:
        outcome.errors.append(
            "没有可用的解码后端，请先安装：pip install zxing-cpp（推荐）或 pyzbar"
        )
        return outcome

    funcs = {name: func for name, func, _ in _BACKENDS}
    variants = _variants(image) if try_variants else iter([("原图", image.convert("RGB"))])

    seen = set()
    for label, candidate in variants:
        outcome.variants_tried.append(label)
        # 同一张变体图只信任优先级最高的那个后端：
        # OpenCV 的一维码检测容易报假阳性，不能让它的结果混进来
        variant_hits = []
        for backend in selected:
            func = funcs.get(backend)
            if func is None:
                continue
            try:
                variant_hits = func(candidate)
            except Exception as exc:
                outcome.errors.append(f"{backend} 在「{label}」失败：{exc}")
                variant_hits = []
                continue
            if variant_hits:
                break

        for item in variant_hits:
            key = (item.text, item.fmt)
            if key in seen:
                continue
            seen.add(key)
            outcome.results.append(item)

        if outcome.results:
            break

    return outcome


def decode_images(paths: Iterable[str], **kwargs) -> list:
    """批量解码。"""
    return [decode_image(path, **kwargs) for path in paths]
