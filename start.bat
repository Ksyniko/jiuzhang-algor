@echo off
chcp 65001 >nul
setlocal
pushd "%~dp0"

echo ============================================================
echo   九章 · 多智能体量化投研平台 启动器 (本地/内网版)
echo ============================================================
echo 提示：继续在自己原电脑使用，推荐双击 launch.py，它会自动用干净的托管 Python。
echo       这台电脑没有托管环境时，用这个 start.bat。
echo.

echo 检查 Python...
python -c "import sys; v=sys.version_info; assert v.major>=3 and v.minor>=10, '需要 Python 3.10+'; print(f'Python {v.major}.{v.minor}.{v.micro}')" >nul 2>&1
if errorlevel 1 (
    echo [错误] 没找到 Python，或版本低于 3.10！
    echo         1. 访问 https://www.python.org/downloads/ 下载 Python 3.13
    echo         2. 安装时务必勾选 "Add python.exe to PATH"
    pause
    exit /b 1
)
echo 清空本地代理（避免死代理导致腾讯接口失败）...
set HTTP_PROXY=
set HTTPS_PROXY=
set http_proxy=
set https_proxy=
set ALL_PROXY=
set all_proxy=

echo 安装/更新依赖（首次 1~3 分钟，请耐心等待）...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt --upgrade --timeout 120
if errorlevel 1 (
    echo [错误] 依赖安装失败。常见原因：网络不通/代理异常。关闭 VPN 或代理后重试。
    pause
    exit /b 1
)

python -c "import playwright" >nul 2>&1
if errorlevel 1 (
    echo [提示] playwright 未安装，社媒抓取功能不可用（其他功能正常）。
) else (
    dir /b "%LOCALAPPDATA%\ms-playwright\chromium-*" >nul 2>&1
    if errorlevel 1 (
        echo 下载 Chromium 浏览器（约 150MB，用于社媒抓取）...
        set PLAYWRRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright
        python -m playwright install chromium
        set PLAYWRRIGHT_DOWNLOAD_HOST=
    )
)

echo.
echo ============================================================
echo   正在启动服务器，黑框保持打开 = 运行中，不要关闭
echo ============================================================
python server.py
if errorlevel 1 (
    echo.
    echo [服务器已停止] 退出码 %errorlevel%
    echo 若上方有红色报错，请把报错文字复制发给我。
    pause
)
popd
