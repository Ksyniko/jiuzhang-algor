# -*- coding: utf-8 -*-
"""
股票终端 启动器（替代 run.bat，避免安全软件拦截 .bat）
双击本文件即可启动后端；窗口保持打开 = 运行中。
"""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)

# 清空本地代理, 走直连(避免死代理 127.0.0.1:7877 导致腾讯接口失败回退 demo)
for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(k, None)

# ── 自动切换到 WorkBuddy 托管的干净 python ──────────────────────────────
# 本机 python(D:\python 等)可能装了会与 server 的 Chromium/V8 组件冲突的库
# (如 py_mini_racer), 导致启动时 PartitionAlloc 崩溃(FATAL: ... Initialized)。
# 托管 python 环境受控、已验证可正常启动, 故优先用它运行本启动器。
_MANAGED = r"C:\Users\11412\.workbuddy\binaries\python\versions\3.13.12\python.exe"

def _under_debugger():
    # debugpy / VSCode 调试器会通过环境变量(pydevd/debugpy/vscode)注入自身。
    # 此时若用 os.execv 把进程换成另一个 python, 调试器注入层会被连根拔掉 ->
    # VSCode 弹"进程已退出/连接断开"(看似崩溃, 实则服务器照常运行), 且断点全失效。
    # 故在调试器下跳过 execv, 直接在当前(被调试)进程里跑 server, 保住断点与调试。
    if "pydevd" in sys.modules or "debugpy" in sys.modules:
        return True
    for _k in os.environ:
        if _k.startswith(("PYDEVD_", "DEBUGPY_", "VSCODE_")):
            return True
    return False

try:
    _cur = os.path.normcase(os.path.abspath(sys.executable))
    _managed = os.path.normcase(os.path.abspath(_MANAGED))
    if _under_debugger():
        # 调试器下不换进程: 保住断点, 不再弹"进程已退出"假错。
        # 主进程已无 Chromium(社媒改子进程), 故本机 python 直接跑服务端是安全的。
        print("[提示] 检测到调试器(debugpy), 跳过 python 切换以保住断点, 直接在调试进程中运行。")
    elif os.path.exists(_MANAGED) and _cur != _managed:
        # 用 os.execv 原地替换当前进程为托管 python 运行本文件(继承同样的命令行参数)。
        # 注意: 必须用 execv 而非 subprocess.run —— 后者会 spawn 子进程并永久阻塞等待,
        # 在 VSCode/调试器里停止会话时父进程的 wait() 被中断会抛出一长串 traceback。
        # execv 不产生子进程、不阻塞等待, 调试器断开也只是结束这一个服务端进程, 无报错。
        os.execv(_MANAGED, [_MANAGED, __file__] + sys.argv[1:])
except Exception as _e:
    # 切换失败(如托管 python 缺失)时回退当前 python 继续, 不阻断启动
    print(f"[提示] 无法用托管 python 启动(已回退当前 python): {_e}")

print("=" * 60)
print("  股票终端 启动器 (替代 run.bat / 不会被安全软件拦截)")
print("=" * 60)
print("  正在启动后端服务器, 这个窗口保持打开 = 正在运行, 不要关闭。")
print("  浏览器会自动打开。社媒首次抓取需十几秒, 稍等即可。")
print("-" * 60)

try:
    import server
    server.main()
except SystemExit:
    raise
except KeyboardInterrupt:
    print("\n已停止。")
except Exception:
    traceback.print_exc()
    print("\n[启动失败] 上方红色文字即原因。请把这些文字发给我(不用截图)。")
    try:
        input("按回车关闭窗口...")
    except Exception:
        pass
