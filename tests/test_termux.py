"""Termux 集成的降级行为测试。

在电脑上运行时，验证手机专用能力不会“假装成功”，
避免出现把文件写进莫名其妙的 ~/storage 目录这类副作用。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from barcode_tool import termux  # noqa: E402


def test_phone_only_commands_raise_on_desktop():
    if termux.is_termux():
        return  # 真机 Termux 上这组用例跳过
    for func in (termux.capture_photo, termux.pick_file, termux.recent_images):
        try:
            func()
        except termux.TermuxError:
            continue
        raise AssertionError(f"{func.__name__} 在电脑上不应该执行成功")


def test_clipboard_disabled_on_desktop():
    if termux.is_termux():
        return
    assert termux.clipboard_set("barkit") is False


def test_resolve_input_keeps_unknown_path():
    result = termux.resolve_input("definitely-not-here-1234.png")
    assert result.endswith("definitely-not-here-1234.png")


def test_resolve_input_returns_existing_file(tmp_path=None):
    path = os.path.abspath(__file__)
    assert termux.resolve_input(path) == path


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
