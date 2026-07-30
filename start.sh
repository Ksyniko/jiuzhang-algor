#!/usr/bin/env bash
# 九章 · 多智能体量化投研平台 启动器（Mac / Linux / WSL）
set -e

cd "$(dirname "$0")"

echo "============================================================"
echo "  九章 · 多智能体量化投研平台 启动器 (本地/内网版)"
echo "============================================================"
echo "提示：在自己原电脑使用推荐双击 launch.py（会自动用托管 Python）。"
echo "      这台电脑没有托管环境时，用这个 start.sh。"
echo ""

echo "检查 Python..."
PY="python3"
if ! command -v python3 >/dev/null 2>&1; then
    if command -v python >/dev/null 2>&1; then
        PY="python"
    else
        echo "[错误] 未找到 python3 / python，请先安装 Python 3.10+"
        exit 1
    fi
fi
$PY -c "import sys; v=sys.version_info; assert v.major>=3 and v.minor>=10, '需要 Python 3.10+'; print(f'Python {v.major}.{v.minor}.{v.micro}')"

echo "清空本地代理（避免死代理导致腾讯接口失败）..."
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy ALL_PROXY all_proxy

echo "安装/更新依赖（首次 1~3 分钟，请耐心等待）..."
$PY -m pip install --upgrade pip
$PY -m pip install -r requirements.txt --upgrade --timeout 120 || {
    echo "[错误] 依赖安装失败。常见原因：网络不通/代理异常。关闭 VPN 或代理后重试。"
    exit 1
}

if $PY -c "import playwright" >/dev/null 2>&1; then
    echo "检查 Chromium 浏览器（用于社媒抓取，可选）..."
    $PY -m playwright install chromium || echo "[提示] Chromium 下载失败，社媒抓取不可用，其他功能正常。"
else
    echo "[提示] playwright 未安装，社媒抓取不可用，其他功能正常。"
fi

echo ""
echo "============================================================"
echo "  正在启动服务器，本终端保持打开 = 运行中，不要关闭"
echo "============================================================"
$PY server.py
