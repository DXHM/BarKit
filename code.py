#!/usr/bin/env python3
"""兼容旧入口：原来的 code.py 现在只是转发到 BarKit。

保留这个文件是为了让你原来的命令还能跑：
    python code.py
等价于
    python barkit.py
"""

from barcode_tool.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
