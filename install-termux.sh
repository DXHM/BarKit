#!/data/data/com.termux/files/usr/bin/bash
# BarKit 一键安装脚本（Termux / Android）
#
# 用法：
#   pkg install git
#   git clone https://github.com/DXHM/BarKit.git
#   cd BarKit
#   bash install-termux.sh
#
# 装完会：
#   1. 装好 python / termux-api / libzbar
#   2. pip 安装 barkit 命令
#   3. 申请存储权限（termux-setup-storage）
#   4. 在 ~/.shortcuts 生成 Termux:Widget 一键快捷方式

set -u

say()  { printf '\033[36m%s\033[0m\n' "$*"; }
warn() { printf '\033[33m%s\033[0m\n' "$*"; }
die()  { printf '\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

if [ -z "${TERMUX_VERSION:-}" ] && [ ! -d /data/data/com.termux ]; then
    die "这个脚本只能在 Termux 里运行。电脑上请用：pip install -r requirements.txt"
fi

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_DIR" || die "进不去目录：$REPO_DIR"

say "[1/5] 安装系统依赖"
pkg update -y >/dev/null 2>&1 || warn "pkg update 失败，继续尝试安装"
pkg install -y python termux-api libzbar >/dev/null 2>&1 \
    || warn "部分系统包没装上，后面可能需要手动补：pkg install python termux-api libzbar"

# Pillow 在 Termux 上有预编译包，优先用它，省掉源码编译
pkg install -y python-pillow >/dev/null 2>&1 || true

say "[2/5] 安装 Python 依赖"
python -m ensurepip --upgrade >/dev/null 2>&1 || true
python -m pip install --upgrade pip >/dev/null 2>&1 || true
python -m pip install -r requirements-termux.txt \
    || die "pip 安装失败，试试换镜像：pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements-termux.txt"

say "[3/5] 安装 barkit 命令"
python -m pip install -e . >/dev/null 2>&1 || python -m pip install -e . \
    || warn "可编辑安装失败，可以直接运行：python $REPO_DIR/barkit.py"

if command -v barkit >/dev/null 2>&1; then
    echo "命令就绪：$(command -v barkit)"
else
    warn "barkit 不在 PATH 里，用别名也成：alias barkit='python $REPO_DIR/barkit.py'"
fi

say "[4/5] 申请存储权限"
if [ ! -d "$HOME/storage" ]; then
    warn "马上会弹出存储授权，请点“允许”（否则相册读写用不了）"
    termux-setup-storage || warn "授权失败，稍后手动执行一次：termux-setup-storage"
else
    echo "存储已授权：$HOME/storage"
fi

say "[5/5] 生成 Termux:Widget 快捷方式"
SHORTCUT_DIR="$HOME/.shortcuts"
mkdir -p "$SHORTCUT_DIR"

write_shortcut() {
    name="$1"; shift
    path="$SHORTCUT_DIR/$name.sh"
    {
        echo '#!/data/data/com.termux/files/usr/bin/bash'
        echo "cd \"$REPO_DIR\" || exit 1"
        for line in "$@"; do
            echo "$line"
        done
    } >"$path"
    chmod +x "$path"
    echo "  已写入 $path"
}

write_shortcut "扫码" 'exec barkit scan'
write_shortcut "相册解码" 'exec barkit pick'
write_shortcut "最新照片" 'exec barkit recent'

write_shortcut "生成二维码" \
    'Q=$(termux-dialog -t "输入二维码内容" | sed -n "s/.*\"text\": *\"\([^\"]*\)\".*/\1/p")' \
    '[ -n "${Q:-}" ] || exit 0' \
    'exec barkit gen qr "$Q" --to-gallery'

cat <<'TIP'

安装完成，可以这样用：

  barkit                    进入交互式菜单（手机上最顺手）
  barkit scan               开相机拍一张，直接解出内容并复制到剪贴板
  barkit pick               从相册选一张图解码
  barkit recent             解相册里最新的那张照片
  barkit gen qr "内容" -g   生成二维码并保存到相册

想做成桌面一键按钮：装 F-Droid 上的 Termux:Widget，
长按桌面 → 小部件 → Termux:Widget，就能看到「扫码 / 相册解码 / 最新照片 / 生成二维码」。

TIP
