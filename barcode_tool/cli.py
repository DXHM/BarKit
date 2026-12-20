"""命令行与交互式菜单。

两种用法：

    barkit                       # 无参数，进入交互式菜单
    barkit decode card.png       # 直接解码
    barkit gen code128 12345678  # 直接生成

所有错误都会转成中文提示，不会把 traceback 甩给用户。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from PIL import Image

from . import __version__, registry, termux
from .decode import available_backends, decode_image
from .generate import generate, safe_filename
from .preview import render

__all__ = ["main", "build_parser"]

BRAND = "BarKit"


# --------------------------------------------------------------------------- #
# 终端基础
# --------------------------------------------------------------------------- #
def _setup_console() -> None:
    """Windows 控制台：开启 ANSI 与 UTF-8，保证 █ ▀ ▄ 和中文正常显示。"""
    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
        except Exception:
            pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass


def _hr(char: str = "-", width: int = 60) -> str:
    return char * width


def _preview(
    path: str,
    *,
    width: int = 64,
    mode: str = "blocks",
    title: str = "图片预览",
) -> None:
    try:
        with Image.open(path) as image:
            # 条码是“宽扁”图，列数太少会把细条糊成一片，这里自动加宽
            aspect = image.height / image.width if image.width else 1.0
            effective = width
            if mode != "ascii" and aspect < 0.6 and width < 110:
                effective = min(160, max(110, image.width // 5))
            print(f"\n{title}（{image.width}×{image.height}）：")
            print(render(image, effective, mode=mode))
    except Exception as exc:
        print(f"预览失败：{exc}")


# --------------------------------------------------------------------------- #
# 结果输出
# --------------------------------------------------------------------------- #
def _print_outcome(outcome, *, preview: bool, width: int, mode: str) -> None:
    print()
    print(_hr("="))
    print(f"文件：{outcome.image}")
    if os.path.isfile(outcome.image):
        try:
            with Image.open(outcome.image) as image:
                print(f"尺寸：{image.width}×{image.height}   格式：{image.format}")
        except Exception:
            pass

    if not outcome.results:
        print("结果：未识别到条码或二维码")
        for error in outcome.errors[:5]:
            print(f"  警告：{error}")
        print("建议：换清晰、正面、无反光、含完整静区的图片，或先裁剪再扫。")
        return

    print(f"结果：共 {len(outcome.results)} 个")
    print(_hr())
    for index, item in enumerate(outcome.results, start=1):
        print(f"[{index}] 类型：{item.fmt}")
        print(f"    内容：{item.text}")
        print(f"    后端：{item.backend}")
        if item.polygon:
            points = " ".join(f"({x:.0f},{y:.0f})" for x, y in item.polygon)
            print(f"    位置：{points}")
        print(_hr("."))

    if preview:
        _preview(outcome.image, width=width, mode=mode)


def _outcomes_to_json(outcomes) -> list:
    payload = []
    for outcome in outcomes:
        payload.append(
            {
                "image": outcome.image,
                "success": outcome.ok,
                "results": [item.as_dict() for item in outcome.results],
                "errors": outcome.errors,
            }
        )
    return payload


def _copy_first_result(outcome) -> None:
    """把第一条结果丢进剪贴板（Termux 下很实用）。"""
    if not outcome.ok:
        return
    text = outcome.results[0].text
    if termux.clipboard_set(text):
        print(f"\n已复制到剪贴板：{text}")


# --------------------------------------------------------------------------- #
# 子命令
# --------------------------------------------------------------------------- #
def cmd_types(_args) -> int:
    specs = registry.available_specs()
    print()
    print(f"支持的类型（当前环境 {len(specs)} 种）：")
    print(_hr("=", 70))
    print(registry.format_type_table(specs))
    print(_hr("=", 70))
    missing = len(registry.SPECS) - len(specs)
    if missing:
        print(f"另有 {missing} 种因依赖缺失未列出，可执行 pip install python-barcode qrcode 补齐。")
    print(f"解码后端：{', '.join(available_backends()) or '未安装（pip install zxing-cpp）'}")
    return 0


def cmd_decode(args) -> int:
    outcomes = []
    for raw_path in args.images:
        path = termux.resolve_input(raw_path)
        outcome = decode_image(path)
        outcomes.append(outcome)
        if not args.json:
            _print_outcome(
                outcome,
                preview=not args.no_preview,
                width=args.width,
                mode="ascii" if args.ascii else ("color" if args.color else "blocks"),
            )
            if args.clipboard:
                _copy_first_result(outcome)

    if args.json or args.output:
        payload = json.dumps(_outcomes_to_json(outcomes), ensure_ascii=False, indent=2)
        if args.output:
            Path(args.output).write_text(payload, encoding="utf-8")
            print(f"\nJSON 已写入：{Path(args.output).resolve()}")
        else:
            print(payload)

    success = any(outcome.ok for outcome in outcomes)
    return 0 if success or args.json else 1


def cmd_gen(args) -> int:
    key = registry.normalize_key(args.type)
    if key is None:
        print(f"未知类型：{args.type}")
        print("可用类型：")
        print(registry.format_type_table(registry.available_specs()))
        return 2

    spec = registry.get_spec(key)
    error = spec.validate(args.content)
    if error:
        print(f"内容不合规：{error}")
        print(f"参考示例：{spec.sample}")
        return 2

    try:
        written = generate(
            key,
            args.content,
            args.output,
            draw_text=not args.no_text,
            module_width=args.module_width,
            module_height=args.height,
            font_size=args.font_size,
            box_size=args.box_size,
            ecc=args.ecc,
        )
    except ImportError as exc:
        print(f"缺少依赖：{exc}")
        print("请执行：pip install python-barcode qrcode pillow")
        return 3
    except Exception as exc:
        print(f"生成失败：{exc}")
        print("请检查内容是否符合该类型格式，或换一个输出路径。")
        return 1

    print(f"已生成：{written}")
    print(f"类型：{spec.label}    内容：{spec.normalize_content(args.content)}")

    if getattr(args, "to_gallery", False):
        try:
            saved = termux.save_to_gallery(written)
            print(f"已保存到相册：{saved}")
            termux.toast(f"已保存到相册：{Path(saved).name}")
        except termux.TermuxError as exc:
            print(f"保存到相册失败：{exc}")
            return 1

    if args.preview:
        _preview(written, width=args.width, mode="blocks")
    return 0


def _require_phone(command: str) -> bool:
    if termux.is_termux():
        return True
    print(f"{command} 只能在 Termux（安卓）里用。")
    print("电脑上请用：barkit decode <图片路径>")
    return False


def cmd_scan(args) -> int:
    """相机扫码：拍一张 -> 解码 -> 复制 / Toast 反馈。"""
    if not _require_phone("scan"):
        return 2

    try:
        print(f"正在打开相机（camera={args.camera}），请对准条码…")
        photo = termux.capture_photo(args.camera)
    except termux.TermuxError as exc:
        print(exc)
        return 2

    print(f"照片：{photo}")
    outcome = decode_image(str(photo))
    _print_outcome(
        outcome,
        preview=not args.no_preview,
        width=args.width,
        mode="blocks",
    )

    if outcome.ok:
        if not args.no_clipboard:
            _copy_first_result(outcome)
        termux.toast("扫码成功：" + outcome.results[0].text[:40])
    else:
        termux.toast("没扫出来，靠近一点、避开反光再试")

    if args.keep:
        print(f"照片已保留：{photo}")
    else:
        try:
            Path(photo).unlink()
        except OSError:
            pass

    return 0 if outcome.ok else 1


def cmd_pick(args) -> int:
    """从相册（系统文件选择器）选一张图解码。"""
    if not _require_phone("pick"):
        return 2

    try:
        print("请在弹出的选择器里选一张图片…")
        picked = termux.pick_file()
    except termux.TermuxError as exc:
        print(exc)
        return 2

    print(f"已选择：{picked}")
    outcome = decode_image(str(picked))
    _print_outcome(
        outcome, preview=not args.no_preview, width=args.width, mode="blocks"
    )
    if outcome.ok and not args.no_clipboard:
        _copy_first_result(outcome)

    try:
        Path(picked).unlink()
    except OSError:
        pass
    return 0 if outcome.ok else 1


def cmd_recent(args) -> int:
    """直接解码相册里最新的图片，省掉选择器这一步。"""
    if not _require_phone("recent"):
        return 2

    try:
        images = termux.recent_images(args.limit)
    except termux.TermuxError as exc:
        print(exc)
        return 2

    if not images:
        print("相册里没找到图片。")
        return 1

    print("最近的图片：")
    for index, image in enumerate(images, start=1):
        print(f"  {index}. {image}")
    print(f"正在解码第 1 张：{images[0]}")

    outcome = decode_image(str(images[0]))
    _print_outcome(
        outcome, preview=not args.no_preview, width=args.width, mode="blocks"
    )
    if outcome.ok and not args.no_clipboard:
        _copy_first_result(outcome)
    return 0 if outcome.ok else 1


# --------------------------------------------------------------------------- #
# 交互模式
# --------------------------------------------------------------------------- #
def _banner() -> str:
    lines = [
        "",
        "=" * 60,
        f"  {BRAND} · 条码 / 二维码工具  v{__version__}",
        "  解码看内容、生成出新码，一个脚本搞定",
        "=" * 60,
        "  1. 解码图片（条码 / 二维码）",
        "  2. 生成条码 / 二维码",
        "  3. 查看支持的类型",
    ]
    if termux.is_termux():
        lines += [
            "  4. 相机扫码（拍一张直接解）",
            "  5. 相册里最近的照片",
        ]
    lines += ["  q. 退出", "-" * 60]
    return "\n".join(lines)


def _ask(prompt: str) -> str:
    return input(prompt).strip().strip('"').strip("'")


def _interactive_decode() -> None:
    path = _ask("\n图片路径（留空返回）：")
    if not path:
        return
    path = termux.resolve_input(path)
    if not os.path.isfile(path):
        print(f"找不到文件：{path}")
        return

    outcome = decode_image(path)
    _print_outcome(outcome, preview=True, width=64, mode="blocks")

    if outcome.ok:
        text = "\n".join(item.text for item in outcome.results)
        if termux.clipboard_set(text):
            print("已复制到剪贴板。")
            return
        answer = _ask("\n把结果复制进剪贴板？(y/N)：").lower()
        if answer == "y":
            try:
                import subprocess

                subprocess.run("clip", input=text.encode("utf-16le"), shell=True, check=False)
                print("已复制。")
            except Exception as exc:
                print(f"复制失败：{exc}")


def _interactive_generate() -> None:
    specs = registry.available_specs()
    print("\n可选类型：")
    print(_hr("=", 70))
    print(registry.format_type_table(specs))
    print(_hr("=", 70))

    raw = _ask(f"选择类型（序号 1-{len(specs)}，或输入名称，留空返回）：")
    if not raw:
        return

    spec = None
    if raw.isdigit():
        index = int(raw)
        if 1 <= index <= len(specs):
            spec = specs[index - 1]
    else:
        key = registry.normalize_key(raw)
        if key:
            spec = registry.get_spec(key)

    if spec is None:
        print("类型无效，已返回主菜单。")
        return

    print(f"\n已选 {spec.label} —— {spec.desc}")
    print(f"示例内容：{spec.sample}")

    content = ""
    for _ in range(3):
        content = _ask("请输入内容：")
        if not content:
            return
        error = spec.validate(content)
        if not error:
            break
        print(f"内容不合规：{error}")
    else:
        print("多次输入不合规，已返回主菜单。")
        return

    suffix = ".png"
    default_name = f"{spec.key}-{content[:24].replace(' ', '_').replace('/', '_')}{suffix}"
    output = _ask(f"输出文件名（回车使用 {default_name}）：") or default_name
    if not Path(output).suffix:
        output += suffix

    try:
        written = generate(spec.key, content, output)
    except ImportError as exc:
        print(f"缺少依赖：{exc}")
        return
    except Exception as exc:
        print(f"生成失败：{exc}")
        return

    print(f"\n已生成：{written}")
    print(f"内容：{spec.normalize_content(content)}")

    if termux.is_termux():
        answer = _ask("保存到相册？(Y/n)：").lower()
        if answer in ("", "y", "yes"):
            try:
                saved = termux.save_to_gallery(written)
                print(f"已保存到相册：{saved}")
                termux.toast("BarKit：已保存到相册")
            except termux.TermuxError as exc:
                print(f"保存失败：{exc}")

    _preview(written, width=72, mode="blocks")


def interactive() -> int:
    print(_banner())
    on_phone = termux.is_termux()
    options = "[1/2/3/4/5/q]" if on_phone else "[1/2/3/q]"
    while True:
        try:
            choice = input(f"\n请选择 {options}：").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n已退出。")
            return 0

        if choice in ("q", "quit", "exit", "0"):
            print("已退出。")
            return 0
        if choice == "1":
            _interactive_decode()
        elif choice == "2":
            _interactive_generate()
        elif choice == "3":
            cmd_types(None)
        elif choice == "4" and on_phone:
            cmd_scan(
                argparse.Namespace(
                    camera=0, keep=False, no_preview=False, width=48, no_clipboard=False
                )
            )
        elif choice == "5" and on_phone:
            cmd_recent(
                argparse.Namespace(
                    limit=5, width=48, no_preview=False, no_clipboard=False
                )
            )
        else:
            print(f"无效输入，请输入 {options}。")


# --------------------------------------------------------------------------- #
# 参数解析
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="barkit",
        description=f"{BRAND} — 轻量级条码 / 二维码解码与生成工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  barkit                                进入交互式菜单\n"
            "  barkit decode card.png                解码图片\n"
            "  barkit decode a.png b.png --json       批量解码并输出 JSON\n"
            "  barkit gen code128 9112191011277949   生成 Code 128\n"
            "  barkit gen qr https://github.com/DXHM -o my.png\n"
            "  barkit types                          查看支持的类型\n"
            "\n手机（Termux）：\n"
            "  barkit scan                           打开相机拍一张直接解\n"
            "  barkit pick                           从相册选一张解\n"
            "  barkit recent                         解相册里最新的图\n"
            "  barkit gen qr hello --to-gallery      生成并保存到相册\n"
        ),
    )
    parser.add_argument("-V", "--version", action="version", version=f"{BRAND} {__version__}")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("types", help="列出支持的类型与示例")

    decode_parser = sub.add_parser("decode", help="解码图片中的条码 / 二维码")
    decode_parser.add_argument("images", nargs="+", help="图片路径，可一次传多张")
    decode_parser.add_argument("-j", "--json", action="store_true", help="以 JSON 输出")
    decode_parser.add_argument("-o", "--output", help="把 JSON 结果写入文件")
    decode_parser.add_argument("--no-preview", action="store_true", help="不打印图片预览")
    decode_parser.add_argument("-w", "--width", type=int, default=64, help="预览宽度（字符列数）")
    decode_parser.add_argument("--ascii", action="store_true", help="用 ASCII 字符画预览")
    decode_parser.add_argument("--color", action="store_true", help="真彩色预览")
    decode_parser.add_argument(
        "-c", "--clipboard", action="store_true", help="把第一条结果复制到剪贴板（Termux）"
    )

    gen_parser = sub.add_parser("gen", help="生成条码 / 二维码")
    gen_parser.add_argument("type", help="类型，如 code128 / qr，见 barkit types")
    gen_parser.add_argument("content", help="要编码的内容")
    gen_parser.add_argument("-o", "--output", help="输出文件，默认 <类型>-<内容>.png")
    gen_parser.add_argument("--no-text", action="store_true", help="条码下方不打印可读文字")
    gen_parser.add_argument("--module-width", type=float, default=0.25, help="最窄条宽（mm）")
    gen_parser.add_argument("--height", type=float, default=15.0, help="条高（mm）")
    gen_parser.add_argument("--font-size", type=int, default=10, help="文字字号")
    gen_parser.add_argument("--box-size", type=int, default=10, help="二维码像素块大小")
    gen_parser.add_argument("--ecc", default="M", choices=list("LMQH"), help="二维码容错等级")
    gen_parser.add_argument("--preview", action="store_true", help="生成后打印预览")
    gen_parser.add_argument(
        "-g", "--to-gallery", action="store_true", help="生成后保存到手机相册（Termux）"
    )
    gen_parser.add_argument("-w", "--width", type=int, default=72, help="预览宽度")

    scan_parser = sub.add_parser("scan", help="调用手机相机拍一张并解码（Termux）")
    scan_parser.add_argument("--camera", type=int, default=0, help="摄像头编号，0 后置，1 前置")
    scan_parser.add_argument("--keep", action="store_true", help="保留拍到的照片")
    scan_parser.add_argument("--no-preview", action="store_true", help="不打印图片预览")
    scan_parser.add_argument("--no-clipboard", action="store_true", help="不把结果复制到剪贴板")
    scan_parser.add_argument("-w", "--width", type=int, default=48, help="预览宽度")

    pick_parser = sub.add_parser("pick", help="从手机相册选一张图解码（Termux）")
    pick_parser.add_argument("--no-preview", action="store_true", help="不打印图片预览")
    pick_parser.add_argument("--no-clipboard", action="store_true", help="不把结果复制到剪贴板")
    pick_parser.add_argument("-w", "--width", type=int, default=48, help="预览宽度")

    recent_parser = sub.add_parser("recent", help="解码相册里最新的图片（Termux）")
    recent_parser.add_argument("-n", "--limit", type=int, default=5, help="列出最近几张")
    recent_parser.add_argument("--no-preview", action="store_true", help="不打印图片预览")
    recent_parser.add_argument("--no-clipboard", action="store_true", help="不把结果复制到剪贴板")
    recent_parser.add_argument("-w", "--width", type=int, default=48, help="预览宽度")

    return parser


def main(argv=None) -> int:
    _setup_console()
    parser = build_parser()
    args = parser.parse_args(argv)

    handlers = {
        "types": cmd_types,
        "decode": cmd_decode,
        "gen": cmd_gen,
        "scan": cmd_scan,
        "pick": cmd_pick,
        "recent": cmd_recent,
    }

    if not args.command:
        return interactive()

    handler = handlers.get(args.command)
    if handler is None:
        parser.print_help()
        return 0
    return handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
