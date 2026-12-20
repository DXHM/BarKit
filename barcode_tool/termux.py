"""Termux（Android）集成。

把 Android 的“相机、相册、剪贴板、分享”这些能力包成普通函数，
上层 CLI 只负责调用，不用关心 `termux-*` 命令的存在性。

所有依赖 termux-api 的命令在缺失时都会抛 :class:`TermuxError`，
并附带一条能直接照抄的安装提示。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional

__all__ = [
    "TermuxError",
    "is_termux",
    "has_command",
    "storage_root",
    "ensure_storage",
    "gallery_dir",
    "capture_photo",
    "pick_file",
    "recent_images",
    "resolve_input",
    "save_to_gallery",
    "media_scan",
    "clipboard_set",
    "toast",
    "open_file",
]

API_HINT = "缺少 Termux:API 命令，请执行：pkg install termux-api（并在 F-Droid 安装 Termux:API 应用）"


class TermuxError(RuntimeError):
    """Termux 环境相关错误，消息可直接展示给用户。"""


# --------------------------------------------------------------------------- #
# 环境探测
# --------------------------------------------------------------------------- #
def is_termux() -> bool:
    """是否运行在 Termux 里。"""
    if os.environ.get("TERMUX_VERSION"):
        return True
    if "com.termux" in os.environ.get("PREFIX", ""):
        return True
    return Path("/data/data/com.termux/files/usr").exists()


def has_command(name: str) -> bool:
    return shutil.which(name) is not None


def _ensure_phone(what: str) -> None:
    """防止在电脑上误用手机专用能力（比如写到奇怪的 ~/storage 目录）。"""
    if not is_termux():
        raise TermuxError(f"{what} 只能在 Termux（安卓）里用，电脑上请直接用文件路径。")


def _require(name: str, hint: str = API_HINT) -> str:
    path = shutil.which(name)
    if not path:
        raise TermuxError(f"{hint}\n（缺少命令：{name}）")
    return path


def _run(args, *, timeout: int = 120, check: bool = True) -> subprocess.CompletedProcess:
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as exc:
        raise TermuxError(f"命令不可用：{exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise TermuxError(f"命令超时：{args[0]}") from exc

    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise TermuxError(f"{Path(args[0]).name} 执行失败：{detail or proc.returncode}")
    return proc


# --------------------------------------------------------------------------- #
# 存储
# --------------------------------------------------------------------------- #
def storage_root() -> Optional[Path]:
    """共享存储根目录，未授权时返回 None。"""
    home = Path.home()
    for candidate in (
        home / "storage" / "shared",
        Path("/sdcard"),
        Path("/storage/emulated/0"),
    ):
        if candidate.exists():
            return candidate
    return None


def ensure_storage() -> Path:
    root = storage_root()
    if root is None:
        raise TermuxError(
            "还没有授权存储访问，请先在 Termux 里执行一次：termux-setup-storage，然后点“允许”。"
        )
    return root


def gallery_dir() -> Path:
    """条码图片保存目录，默认 <相册>/BarKit，可用 BARKIT_GALLERY_DIR 覆盖。"""
    override = os.environ.get("BARKIT_GALLERY_DIR")
    if override:
        return Path(override).expanduser()

    home = Path.home()
    base = home / "storage" / "pictures"
    if not base.exists():
        root = storage_root()
        base = (root / "Pictures") if root else base
    return base / "BarKit"


# --------------------------------------------------------------------------- #
# 相机 / 文件选择
# --------------------------------------------------------------------------- #
def capture_photo(camera: int = 0, dest: Optional[Path] = None) -> Path:
    """调用系统相机拍一张，返回照片路径。camera=0 后置，1 前置。"""
    _ensure_phone("调用相机")
    _require("termux-camera-photo")

    if dest is None:
        cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "barkit"
        cache.mkdir(parents=True, exist_ok=True)
        dest = cache / f"scan-{int(time.time())}.jpg"
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists():
        dest.unlink()

    _run(["termux-camera-photo", "-c", str(camera), str(dest)], timeout=180)

    if not dest.exists() or dest.stat().st_size == 0:
        raise TermuxError(
            "相机没有返回照片，请检查权限：设置 → 应用 → Termux:API → 权限 → 相机，允许。"
        )
    return dest


def pick_file(dest: Optional[Path] = None) -> Path:
    """打开 Android 文件选择器（SAF），把选中的文件复制到临时目录。"""
    _ensure_phone("调用文件选择器")
    _require("termux-storage-get")

    if dest is None:
        cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "barkit"
        cache.mkdir(parents=True, exist_ok=True)
        dest = cache / f"picked-{int(time.time())}.img"
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        dest.unlink()

    _run(["termux-storage-get", str(dest)], timeout=300)

    if not dest.exists() or dest.stat().st_size == 0:
        raise TermuxError("没有选择文件，或选择器被取消。")
    return dest


def recent_images(limit: int = 10) -> list:
    """列出相册里最近的图片，用于快速解码（不用每次点选择器）。"""
    _ensure_phone("读取相册")
    root = storage_root()
    if root is None:
        raise TermuxError("还没有授权存储访问，请先执行：termux-setup-storage")

    candidates = [
        Path.home() / "storage" / "dcim" / "Camera",
        Path.home() / "storage" / "pictures" / "Screenshots",
        Path.home() / "storage" / "pictures",
        root / "DCIM" / "Camera",
        root / "Pictures",
    ]
    suffixes = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}

    seen = set()
    files = []
    for folder in candidates:
        if not folder.is_dir():
            continue
        try:
            entries = folder.iterdir()
        except OSError:
            continue
        for entry in entries:
            if not entry.is_file() or entry.suffix.lower() not in suffixes:
                continue
            key = str(entry.resolve())
            if key in seen:
                continue
            seen.add(key)
            files.append(entry)

    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files[:limit]


def resolve_input(path: str) -> str:
    """把用户输入的短路径补全成真实路径。

    在 Termux 里敲 `barkit decode Shot.png` 时，会依次尝试相册、相机、下载目录。
    """
    expanded = Path(path).expanduser()
    if expanded.exists():
        return str(expanded)

    root = storage_root()
    if root is None:
        return str(expanded)

    candidates = [
        Path.home() / "storage" / "dcim" / "Camera" / path,
        Path.home() / "storage" / "pictures" / path,
        Path.home() / "storage" / "downloads" / path,
        root / "DCIM" / "Camera" / path,
        root / "Pictures" / path,
        root / "Download" / path,
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return str(expanded)


# --------------------------------------------------------------------------- #
# 相册 / 系统交互
# --------------------------------------------------------------------------- #
def media_scan(path) -> bool:
    """通知媒体库有新文件，否则相册里看不到。"""
    if not has_command("termux-media-scan"):
        return False
    return _run(["termux-media-scan", "-v", str(path)], check=False).returncode == 0


def save_to_gallery(src, album: str = "BarKit") -> Path:
    """把生成的图片复制到相册目录并触发媒体扫描，返回最终路径。"""
    _ensure_phone("保存到相册")
    src = Path(src)
    if not src.is_file():
        raise TermuxError(f"源文件不存在：{src}")

    target_dir = gallery_dir() if album == "BarKit" else (gallery_dir().parent / album)
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / src.name

    if src.resolve() != dest.resolve():
        shutil.copy2(src, dest)

    media_scan(dest)
    return dest


def clipboard_set(text: str) -> bool:
    """把文本放进系统剪贴板（仅 Termux）。"""
    if not is_termux() or not has_command("termux-clipboard-set"):
        return False
    try:
        proc = subprocess.run(
            ["termux-clipboard-set"], input=text, capture_output=True, text=True, timeout=30
        )
        return proc.returncode == 0
    except Exception:
        return False


def toast(message: str, short: bool = True) -> bool:
    """弹一个 Android Toast，用来给快捷方式反馈。"""
    if not has_command("termux-toast"):
        return False
    args = ["termux-toast"]
    if short:
        args.append("-s")
    try:
        return _run(args + [message], check=False, timeout=20).returncode == 0
    except Exception:
        return False


def open_file(path) -> bool:
    """用系统默认应用打开图片。"""
    if not has_command("termux-open"):
        return False
    return _run(["termux-open", str(path)], check=False, timeout=30).returncode == 0
