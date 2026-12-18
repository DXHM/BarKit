#!/usr/bin/env python3
"""BarKit 入口脚本。

用法：
    python barkit.py            # 交互式菜单
    python barkit.py decode x.png
    python barkit.py gen qr "hello"
"""

from barcode_tool.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
