# -*- coding: utf-8 -*-
"""
刷新每日市场报告缓存。
由 WorkBuddy 自动化每 10 分钟调用一次；交易日 09:30 前会强制刷新盘前早报。
逻辑：通过本地 HTTP 接口触发 server 后台生成报告，避免重复 import server 导致资源冲突。
"""
import os, sys, urllib.request, urllib.error, socket

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(_k, None)

url = "http://127.0.0.1:8000/api/market_report?force=1"
try:
    req = urllib.request.Request(url, headers={"User-Agent": "market-report-refresh/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read().decode("utf-8", errors="replace")
    print(f"[market-report] refreshed via {url}, len={len(data)}")
    sys.exit(0)
except urllib.error.URLError as e:
    # 服务器未启动时正常失败，不抛异常退出码
    print(f"[market-report] server not ready or refresh failed: {e}")
    sys.exit(0)
except socket.timeout:
    print("[market-report] refresh timeout")
    sys.exit(0)
except Exception as e:
    print(f"[market-report] unexpected: {e}")
    sys.exit(0)
