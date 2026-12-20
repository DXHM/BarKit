"""barcode-py — 轻量级条码 / 二维码解码与生成工具。

模块划分：
    checks     内容格式校验与校验位计算
    registry   支持的条码类型与示例
    preview    终端图片预览
    decode     图片解码（多后端自动回退）
    generate   条码 / 二维码生成
    cli        命令行与交互式菜单
"""

from __future__ import annotations

__version__ = "1.1.0"
__author__ = "BLACK (DXHM)"

__all__ = ["__version__", "__author__"]
