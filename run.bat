@echo off
chcp 936 >nul
setlocal
cd /d "%~dp0"
echo ============================================================
echo   股票终端 启动器 [2026-07-26 净版/无杀进程命令]
echo ============================================================
echo 检查 Python...
python -c "import sys; print(sys.version)" >nul 2>&1
if errorlevel 1 (
    echo [错误] 没找到 Python! 请安装 Python 3.10+ 并勾选 "Add python.exe to PATH"。
    echo 下载: https://www.python.org/downloads/
    pause
    exit /b
)
echo 清空本地代理(走直连)...
set HTTP_PROXY=
set HTTPS_PROXY=
set http_proxy=
set https_proxy=
set ALL_PROXY=
set all_proxy=
echo 安装/更新依赖(首次较慢请耐心看进度)...
python -m pip install -i https://mirrors.aliyun.com/pypi/simple/ --timeout 120 -r requirements.txt
python -c "import playwright" >nul 2>&1
if errorlevel 1 (
    echo 安装 Playwright(阿里镜像)...
    python -m pip install -i https://mirrors.aliyun.com/pypi/simple/ --timeout 180 playwright
)
dir /b "%LOCALAPPDATA%\ms-playwright\chromium-*" >nul 2>&1
if errorlevel 1 (
    echo 下载 Chromium(约150MB, 请耐心等进度)...
    set PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright
    python -m playwright install chromium
    set PLAYWRIGHT_DOWNLOAD_HOST=
)
echo.
echo ============================================================
echo  正在启动服务器(黑框保持打开 = 运行中, 不要关闭)
echo ============================================================
python server.py
echo.
echo [服务器已停止] 退出码 %errorlevel%
echo 若上方有红色报错, 请把报错文字复制发给我(不用截图)。
echo.
pause
