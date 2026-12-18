"""内容格式校验与校验位计算。

每个 ``validate_*`` 函数接收待编码文本：
    通过   -> 返回 ``None``
    不通过 -> 返回中文错误提示（str）

这样调用方只需要一句 ``if err := spec.validate(text):`` 就能得到可直接展示的提示。
"""

from __future__ import annotations

from typing import Optional

__all__ = [
    "is_digits",
    "is_ascii",
    "ean_check_digit",
    "with_check_digit",
    "validate_any",
    "validate_code39",
    "validate_code93",
    "validate_digits",
    "validate_ean13",
    "validate_ean8",
    "validate_upca",
    "validate_itf",
    "validate_codabar",
    "validate_pzn",
    "validate_issn",
    "validate_gs1128",
]

_DIGITS = frozenset("0123456789")


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #
def is_digits(text: str) -> bool:
    """是否全为 ASCII 数字。"""
    return bool(text) and all(ch in _DIGITS for ch in text)


def is_ascii(text: str) -> bool:
    """是否为可打印 ASCII。"""
    return bool(text) and all(32 <= ord(ch) <= 126 for ch in text)


def ean_check_digit(body: str) -> str:
    """按 GS1 规则计算校验位。

    从右往左数：与校验位相邻的第一位权重 3，第二位权重 1，交替累加，
    再用 (−总和) mod 10 得到校验位。
    适用于 EAN-8 / EAN-13 / UPC-A / GTIN-14 / ITF 等纯数字码。
    """
    if not is_digits(body):
        raise ValueError("校验位只能对纯数字计算")
    total = 0
    for position, char in enumerate(reversed(body)):
        total += int(char) * (3 if position % 2 == 0 else 1)
    return str((-total) % 10)


def with_check_digit(body: str) -> str:
    """在去掉校验位的数字串后补上校验位。"""
    return body + ean_check_digit(body)


# --------------------------------------------------------------------------- #
# 通用校验
# --------------------------------------------------------------------------- #
def validate_any(text: str) -> Optional[str]:
    """Code 128 / 二维码等：几乎任意内容都允许，只禁止空串。"""
    if not text:
        return "内容不能为空。"
    if len(text) > 2953:
        return "内容过长，二维码建议不超过 2953 个字节。"
    return None


_CODE39_CHARS = set("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. $/+%")


def validate_code39(text: str) -> Optional[str]:
    invalid = sorted({ch for ch in text if ch not in _CODE39_CHARS})
    if invalid:
        hint = ""
        if any(ch.islower() for ch in text):
            hint = "（Code 39 不支持小写字母，可改用 Code 128）"
        return (
            "Code 39 只能包含数字、大写字母和 - . 空格 $ / + %，"
            f"不支持：{' '.join(invalid)}{hint}"
        )
    if len(text) > 43:
        return "Code 39 内容过长，建议不超过 43 个字符。"
    return None


def validate_code93(text: str) -> Optional[str]:
    if not is_ascii(text):
        return "Code 93 只支持可打印 ASCII 字符。"
    if len(text) > 40:
        return "Code 93 内容过长，建议不超过 40 个字符。"
    return None


def validate_digits(
    text: str,
    *,
    lengths: tuple = (),
    min_len: int = 1,
    max_len: int = 64,
    name: str = "该类型",
) -> Optional[str]:
    """纯数字 + 长度约束的通用校验。"""
    if not is_digits(text):
        return f"{name} 只能包含数字 0-9，当前内容含有非数字字符。"
    n = len(text)
    if lengths and n not in lengths:
        want = " 或 ".join(str(v) for v in lengths)
        return f"{name} 需要 {want} 位数字，当前 {n} 位。"
    if not lengths and (n < min_len or n > max_len):
        return f"{name} 长度应为 {min_len}-{max_len} 位，当前 {n} 位。"
    return None


def validate_ean13(text: str) -> Optional[str]:
    return validate_digits(text, lengths=(12, 13), name="EAN-13")


def validate_ean8(text: str) -> Optional[str]:
    return validate_digits(text, lengths=(7, 8), name="EAN-8")


def validate_upca(text: str) -> Optional[str]:
    return validate_digits(text, lengths=(11, 12), name="UPC-A")


def validate_itf(text: str) -> Optional[str]:
    err = validate_digits(text, min_len=2, max_len=80, name="ITF")
    if err:
        return err
    if len(text) % 2:
        return f"ITF 需要偶数位数字，当前 {len(text)} 位（可补 0 或去掉一位）。"
    return None


_CODABAR_BODY = set("0123456789-$:/.+")


def validate_codabar(text: str) -> Optional[str]:
    body = text
    if len(body) >= 2 and body[0] in "ABCD" and body[-1] in "ABCD":
        body = body[1:-1]
    if not body:
        return "Codabar 内容不能为空。"
    invalid = sorted({ch for ch in body if ch not in _CODABAR_BODY})
    if invalid:
        return (
            "Codabar 只能包含数字和 - $ : / . +（首尾可选 A/B/C/D），"
            f"不支持：{' '.join(invalid)}"
        )
    return None


def validate_pzn(text: str) -> Optional[str]:
    return validate_digits(text, lengths=(6, 7), name="PZN")


def validate_issn(text: str) -> Optional[str]:
    core = text.replace("-", "")
    if len(core) == 8 and core[:7].isdigit() and core[7] in "0123456789Xx":
        return None
    return "ISSN 需要 8 位，前 7 位为数字，最后一位为数字或 X。"


def validate_gs1128(text: str) -> Optional[str]:
    if "(" not in text or ")" not in text:
        return "GS1-128 需要括号形式的应用标识符，例如 (01)09501101530003。"
    return None
