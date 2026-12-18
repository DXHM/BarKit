"""支持的条码类型注册表。

每一项都带有：展示名、说明、可直接试跑的示例、内容校验函数，
以及生成前需要做的内容规范化（例如 Codabar 自动补首尾 A）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from . import checks

__all__ = [
    "BarcodeSpec",
    "SPECS",
    "QR_KEY",
    "get_spec",
    "available_specs",
    "format_type_table",
    "normalize_key",
]

QR_KEY = "qr"


@dataclass(frozen=True)
class BarcodeSpec:
    """一个条码类型的完整描述。"""

    key: str
    label: str
    desc: str
    sample: str
    validate: Callable[[str], Optional[str]]
    normalize: Optional[Callable[[str], str]] = None
    two_dimensional: bool = False
    aliases: tuple = field(default_factory=tuple)
    # python-barcode 实际使用的类名 key，未指定时等于 key
    impl: Optional[str] = None

    @property
    def impl_key(self) -> str:
        return self.impl or self.key

    def normalize_content(self, content: str) -> str:
        return self.normalize(content) if self.normalize else content


def _codabar_normalize(text: str) -> str:
    """python-barcode 的 Codabar 需要首尾保护字符，缺失时补 A。"""
    if len(text) >= 2 and text[0] in "ABCD" and text[-1] in "ABCD":
        return text
    return f"A{text}A"


SPECS: tuple[BarcodeSpec, ...] = (
    BarcodeSpec(
        key="code128",
        label="CODE128",
        desc="高密度，支持数字 / 字母 / 符号，会员卡、快递、票据最常用",
        sample="9112191011277949",
        validate=checks.validate_any,
        aliases=("code-128", "128"),
    ),
    BarcodeSpec(
        key="code39",
        label="CODE39",
        desc="只支持数字、大写字母和少量符号，老式仓储 / 工业标签常见",
        sample="BLACK007",
        validate=checks.validate_code39,
        aliases=("code-39", "39"),
    ),
    BarcodeSpec(
        key="ean13",
        label="EAN13",
        desc="13 位国际商品条码，输 12 位会自动补校验位",
        sample="690123456789",
        validate=checks.validate_ean13,
        aliases=("ean-13", "ean"),
    ),
    BarcodeSpec(
        key="ean8",
        label="EAN8",
        desc="8 位短版商品条码，小包装商品常用",
        sample="9638507",
        validate=checks.validate_ean8,
        aliases=("ean-8",),
    ),
    BarcodeSpec(
        key="upca",
        label="UPCA",
        desc="北美 12 位商品条码，输 11 位会自动补校验位",
        sample="03600029145",
        validate=checks.validate_upca,
        aliases=("upc-a", "upc"),
    ),
    BarcodeSpec(
        key="itf",
        label="ITF",
        desc="交叉二五码，纯数字且位数必须为偶数，用于纸箱 / 物流",
        sample="12345678",
        validate=checks.validate_itf,
        aliases=("itf14", "interleaved2of5"),
    ),
    BarcodeSpec(
        key="codabar",
        label="CODABAR",
        desc="库德巴码，数字 + 少量符号，图书、血库、老会员卡",
        sample="A40156B",
        validate=checks.validate_codabar,
        normalize=_codabar_normalize,
        aliases=("codabar",),
    ),
    BarcodeSpec(
        key="gs1128",
        label="GS1128",
        desc="带应用标识符的 Code 128，供应链 / 物流标准",
        sample="(01)09501101530003",
        validate=checks.validate_gs1128,
        impl="gs1_128",
        aliases=("gs1-128", "gs1_128", "gs1"),
    ),
    BarcodeSpec(
        key="pzn",
        label="PZN",
        desc="德国药品条码，6 或 7 位数字",
        sample="1234562",
        validate=checks.validate_pzn,
    ),
    BarcodeSpec(
        key="issn",
        label="ISSN",
        desc="期刊国际标准刊号，8 位（末位可为 X）",
        sample="0317847X",
        validate=checks.validate_issn,
    ),
    BarcodeSpec(
        key="isbn13",
        label="ISBN13",
        desc="图书条码，13 位，通常以 978 / 979 开头",
        sample="978711112806",
        validate=checks.validate_ean13,
        aliases=("isbn", "isbn-13"),
    ),
    BarcodeSpec(
        key=QR_KEY,
        label="QRCODE",
        desc="二维码，支持文本、网址、Wi-Fi、vCard 等长内容",
        sample="https://github.com/DXHM",
        validate=checks.validate_any,
        two_dimensional=True,
        aliases=("qr", "qrcode", "二维码"),
    ),
)

_BY_KEY = {spec.key: spec for spec in SPECS}
_ALIAS_MAP = {}
for _spec in SPECS:
    _ALIAS_MAP[_spec.key] = _spec.key
    _ALIAS_MAP[_spec.label.lower()] = _spec.key
    for _alias in _spec.aliases:
        _ALIAS_MAP[_alias] = _spec.key


def normalize_key(raw: str) -> Optional[str]:
    """把用户输入的类型名 / 别名 / 序号以外的写法统一成内部 key。"""
    if not raw:
        return None
    text = raw.strip().lower().replace(" ", "").replace("_", "-")
    if text in _BY_KEY:
        return text
    if text in _ALIAS_MAP:
        return _ALIAS_MAP[text]
    # 宽松匹配：去掉连字符再比一次
    compact = text.replace("-", "")
    for key, spec in _BY_KEY.items():
        if compact in (key, spec.label.lower().replace("-", "")):
            return key
        for alias in spec.aliases:
            if compact == alias.replace("-", ""):
                return key
    return None


def get_spec(key: str) -> Optional[BarcodeSpec]:
    return _BY_KEY.get(key)


def _one_dimensional_available() -> set:
    """python-barcode 实际可用的一维码类型。"""
    try:
        import barcode

        return set(getattr(barcode, "PROVIDED_BARCODES", []) or [])
    except ImportError:
        return {spec.key for spec in SPECS if not spec.two_dimensional}


def _qrcode_available() -> bool:
    try:
        import qrcode  # noqa: F401

        return True
    except ImportError:
        return False


def available_specs() -> list:
    """过滤出当前环境真正能生成的类型，顺序保持不变。"""
    provided = _one_dimensional_available()
    qr_ok = _qrcode_available()
    result = []
    for spec in SPECS:
        if spec.two_dimensional:
            if qr_ok:
                result.append(spec)
            continue
        if spec.impl_key in provided:
            result.append(spec)
    return result


def format_type_table(specs: list = None, *, numbered: bool = True) -> str:
    """把类型列表渲染成终端表格文本。"""
    specs = specs if specs is not None else available_specs()
    lines = []
    for index, spec in enumerate(specs, start=1):
        prefix = f"{index:>2}. " if numbered else "    "
        label = spec.label.ljust(9)
        lines.append(f"{prefix}{label} {spec.desc}")
        if numbered:
            lines.append(f"      示例：{spec.sample}")
    return "\n".join(lines)
