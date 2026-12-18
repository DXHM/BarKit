# BarKit

轻量级条码 / 二维码**解码 + 生成**工具，命令行与交互式菜单双入口。
A lightweight barcode & QR code toolkit for the terminal — decode and generate in one place.

<p>
  <img alt="python" src="https://img.shields.io/badge/python-3.9%2B-blue">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="deps" src="https://img.shields.io/badge/dependencies-4-lightgrey">
</p>

## 为什么是 BarKit

- **一个脚本，两个方向**：既能把图片里的条码扫出来，也能按类型生成新的码。
- **零配置解码**：默认后端 `zxing-cpp`，Windows 上 `pip install` 就能用，不用折腾 zbar 的 DLL。
- **自动抢救模糊图**：原图扫不出时，自动尝试旋转 90°/180°/270°、放大、二值化、反色。
- **内容先校验再生成**：EAN-13 少一位、ITF 奇数位、Code 39 混了小写字母，都会直接告诉你错在哪。
- **终端可视化**：用 Unicode 半块字符 `█ ▀ ▄` 在终端里还原条码 / 二维码，不用开图片查看器。

## 安装

```bash
git clone https://github.com/DXHM/BarKit.git
cd BarKit
pip install -r requirements.txt
```

可选，装更多解码后端（任意组合，BarKit 会自动挑能用的）：

```bash
pip install -r requirements-optional.txt   # pyzbar + opencv
```

也可以当命令安装：

```bash
pip install -e .
barkit --version
```

## 快速上手

### 交互式菜单（什么都不用记）

```bash
python barkit.py
```

```text
============================================================
  BarKit · 条码 / 二维码工具  v1.0.0
  解码看内容、生成出新码，一个脚本搞定
============================================================
  1. 解码图片（条码 / 二维码）
  2. 生成条码 / 二维码
  3. 查看支持的类型
  q. 退出
------------------------------------------------------------
```

### 命令行

```bash
# 解码：会把类型、内容、使用的后端、码在图上的位置都打出来
barkit decode card.png

# 批量解码 + 输出 JSON，方便接脚本
barkit decode a.png b.png -j -o result.json

# 不想要终端预览
barkit decode card.png --no-preview

# 生成 Code 128（就是那张 ProStore 会员卡上的码）
barkit gen code128 9112191011277949 -o member.png

# 生成二维码
barkit gen qr "https://github.com/DXHM" -o site.png

# EAN-13 只输 12 位，校验位自动补齐
barkit gen ean13 690123456789

# 看看支持哪些类型
barkit types
```

解码结果示例：

```text
============================================================
文件：D:\cards\member.png
尺寸：1440×1920   格式：PNG
结果：共 1 个
------------------------------------------------------------
[1] 类型：Code128
    内容：9112191011277949
    后端：zxing-cpp
    位置：(640,1581) (667,569) (752,571) (725,1583)
------------------------------------------------------------
```

## 支持的类型

| 类型 | 说明 | 示例 |
| --- | --- | --- |
| CODE128 | 高密度，数字 / 字母 / 符号，会员卡、快递、票据最常用 | `9112191011277949` |
| CODE39 | 数字、大写字母和少量符号，老式仓储标签 | `BLACK007` |
| EAN13 | 13 位国际商品条码，输 12 位自动补校验位 | `690123456789` |
| EAN8 | 8 位短版商品条码 | `9638507` |
| UPCA | 北美 12 位商品条码 | `03600029145` |
| ITF | 交叉二五码，纯数字且位数必须为偶数 | `12345678` |
| CODABAR | 库德巴码，图书 / 血库 / 老会员卡 | `A40156B` |
| GS1128 | 带应用标识符的 Code 128，供应链标准 | `(01)09501101530003` |
| PZN | 德国药品条码，6 或 7 位数字 | `1234562` |
| ISSN | 期刊刊号，8 位，末位可为 X | `0317847X` |
| ISBN13 | 图书条码，13 位，通常 978 / 979 开头 | `978711112806` |
| QRCODE | 二维码，支持长文本、网址、vCard 等 | `https://github.com/DXHM` |

> 解码能力取决于后端：`zxing-cpp` 和 `pyzbar` 覆盖上表全部一维码与二维码。

## 终端预览说明

`barkit decode site.png` 的二维码预览实际长这样：

```text
图片预览（330×330）：

     ▄▄▄▄▄▄▄▄  ▄ ▄ ▄▄ ▄    ▄▄▄▄▄▄▄▄
     █  ▄▄▄ █  █▀▄   █▄ ▀  █ ▄▄▄  █
     █ ████ █    ▀█  ███▄  █ ████ █
     █ ▀▀▀▀ █  ▀▀▄▄▄▄██ ▀  █ ▀▀▀▀ █
     ▀▀▀▀▀▀▀▀  ▀▄█ ██ ▀▄▀  ▀▀▀▀▀▀▀▀
     ▄  ▄▄▄▄▄▄▄▄▀ █ ▀█▄██▄▄  ▄ ▄▄▄▄
     ▀ ██▄  ▄▀▀█▀▀▄▀▀ ▀█ ▄▄ █▀██▀▀▄
     ▄▄ ██▄ ▄  █▀ ▀█▄▄ ▀▄  ██ ▀▀▀▀█
     █▀  ▀█ ▀  ▀▄   ▀  ▄▀█▄▀▀▄▄  ▄▀
     █▀██▀▄ ▀   ▀██▀▀▀▄██▀▀█▄▀███▀█
     ▀ ▀▀  ▀▀▀██▄▄ ▄▄  ▀██▀▀▀█ ▀██
     ▄▄▄▄▄▄▄▄  ██▀█▀▀█▄ █  ▄ █  ▀▀▄
     █ ▄▄▄▄ █  █ ▀ ██████▄▄▄▄█   █▄
     █ ████ █  ███  ██▀▀███▀  ▄▄▄██
     █  ▀▀▀ █   ▄▀    ▄▄ ██ ▄█▀▀███
     ▀▀▀▀▀▀▀▀  ▀▀  ▀▀▀▀ ▀▀▀▀  ▀▀  ▀
```

- 默认 `blocks` 模式：`█ ▀ ▄` 半块渲染，一个字符顶两个像素，条码不会糊成一片。
- `--ascii`：纯 ASCII 字符画，兼容老旧终端。
- `--color`：真彩色渲染，需要终端支持 ANSI truecolor（Windows Terminal、iTerm2、VS Code 终端都可以）。
- 条码这类宽扁图会自动加宽列数，避免细条被压缩成一团黑块。
- 预览只是“看一眼对不对”，真要扫码还是用手机或扫码枪；解码结果本身由后端直接给出，不依赖预览。

## 三种后端怎么选

| 后端 | 安装 | 优点 | 注意 |
| --- | --- | --- | --- |
| zxing-cpp | `pip install zxing-cpp` | 纯轮子、格式识别最准、速度快 | 默认推荐 |
| pyzbar | `pip install pyzbar` | 老牌稳定 | Windows 需额外 zbar DLL |
| OpenCV | `pip install opencv-python-headless` | 体量大但通用 | 一维码识别率一般 |

BarKit 会按上面顺序自动探测，只调用装了的后端，扫不出结果再换下一个。

## 项目结构

```text
BarKit/
├── barkit.py                  # 入口
├── code.py                    # 兼容旧入口（转发到 barkit）
├── barcode_tool/
│   ├── __init__.py            # 版本信息
│   ├── checks.py              # 内容校验 + GS1 校验位
│   ├── registry.py            # 类型表 / 别名 / 示例
│   ├── preview.py             # 终端渲染（块 / ASCII / 彩色）
│   ├── decode.py              # 多后端解码 + 旋转/二值化重试
│   ├── generate.py            # 一维码与二维码生成
│   └── cli.py                 # argparse + 交互菜单
├── tests/test_checks.py       # 校验规则单元测试
├── requirements.txt
├── requirements-optional.txt
├── pyproject.toml
└── LICENSE
```

## 开发

```bash
pip install -e ".[dev]"
python -m pytest tests -q
```

## 免责声明

本工具仅用于条码的学习、测试与自有系统调试。请勿用于伪造商品条码、票据或规避任何平台的风控与核验机制。

## License

[MIT](LICENSE) © 2026 BLACK (DXHM)
