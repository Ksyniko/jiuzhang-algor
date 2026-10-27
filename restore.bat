@echo off
chcp 936 >nul
title 九章股票终端 - 数据恢复
echo ============================================
echo   九章股票终端  数据恢复（双击一键导入）
echo ============================================
echo.
echo 这个工具会把作者发给你的历史数据，恢复到你的电脑上。
echo 使用前，请把作者发的 jiuzhang_data_*.json 文件，放到本文件夹里
echo （和 server.py、data_manager.py 放在同一个文件夹）。
echo.

set PYTHONIOENCODING=utf-8
where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 没有检测到 Python 环境。
  echo         请联系作者要一个"带 Python 的整合包"，或先自行安装 Python 3。
  pause
  exit /b 1
)

echo 正在导入数据，请稍候......
python data_manager.py import > restore_log.txt 2>&1
if errorlevel 1 (
  echo.
  echo [失败] 导入未完成。请打开本文件夹里的 restore_log.txt，
  echo         把里面的内容截图发给作者帮你看看。
) else (
  echo.
  echo [成功] 数据已经导入！
  echo         接下来请"重启 server.py"（关掉黑窗口，再重新打开运行），
  echo         然后到网页设置里导入自选股配置（见教程第四步）。
)
echo.
echo 详细记录已保存到 restore_log.txt
pause
