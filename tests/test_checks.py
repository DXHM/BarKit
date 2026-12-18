"""内容校验与校验位的基础测试。

运行：
    python -m pytest tests -q
或：
    python tests/test_checks.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from barcode_tool import checks  # noqa: E402


def test_ean_check_digit():
    # 690123456789 -> 校验位 7，即 EAN-13 6901234567892 的规则
    assert checks.ean_check_digit("690123456789") == "2"
    assert checks.ean_check_digit("03600029145") == "2"
    assert checks.ean_check_digit("9638507") == "4"


def test_digits_helpers():
    assert checks.is_digits("123")
    assert not checks.is_digits("12a")
    assert not checks.is_digits("")


def test_code39_rejects_lowercase():
    assert checks.validate_code39("BLACK007") is None
    assert checks.validate_code39("black007") is not None


def test_ean13_lengths():
    assert checks.validate_ean13("690123456789") is None
    assert checks.validate_ean13("6901234567892") is None
    assert checks.validate_ean13("123") is not None
    assert checks.validate_ean13("69012345678a") is not None


def test_itf_requires_even_length():
    assert checks.validate_itf("12345678") is None
    assert checks.validate_itf("1234567") is not None


def test_codabar_allows_guards():
    assert checks.validate_codabar("A40156B") is None
    assert checks.validate_codabar("40156") is None
    assert checks.validate_codabar("40#156") is not None


if __name__ == "__main__":
    failures = 0
    for name, func in sorted(globals().items()):
        if name.startswith("test_") and callable(func):
            try:
                func()
                print(f"PASS  {name}")
            except AssertionError as exc:
                failures += 1
                print(f"FAIL  {name}: {exc}")
    raise SystemExit(1 if failures else 0)
