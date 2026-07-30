# -*- coding: utf-8 -*-
"""
社媒真实抓取模块（基于 Playwright 无头浏览器）。
原理：纯 HTTP 请求会被雪球/小红书/抖音的 WAF/签名/滑块反爬拦截；
Playwright 渲染真实浏览器、执行 JS 过 WAF，带登录 cookie 即可拿到真实数据。

注意：本沙箱(datacenter IP)访问雪球会触发「滑块验证」，但在用户本机
(residential IP + 真实 cookie) 通常不触发。代码内置滑块检测 + 尽力拖动，
若仍被风控则如实返回 status=fail/noconf，不伪造数据。

每个社媒源独立启动自己的浏览器实例并在当前线程内完成所有操作，
避免 Playwright 对象跨线程使用导致 "cannot switch to a different thread"。
"""
import os
import json
import time
import threading
from datetime import datetime

_GOOD_W = ["涨", "利好", "买入", "加仓", "突破", "新高", "盈利", "看多", "牛市", "机会", "反弹", "强势"]
_BAD_W = ["跌", "利空", "卖出", "减仓", "爆雷", "下滑", "看空", "熊市", "风险", "套牢", "割肉", "弱势"]


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _load_auth():
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "social_auth.json")
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _cookie_list(domain, cookie_str):
    out = []
    for part in (cookie_str or "").split(";"):
        part = part.strip()
        if "=" in part:
            n, v = part.split("=", 1)
            out.append({"name": n.strip(), "value": v.strip(), "domain": domain, "path": "/"})
    return out


def _new_context(browser, cookie_str, domain):
    ctx = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        viewport={"width": 1366, "height": 768}, locale="zh-CN"
    )
    # 基础 stealth
    ctx.add_init_script(
        "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
        "try{window.chrome={runtime:{}};}catch(e){}"
    )
    if cookie_str:
        try:
            ctx.add_cookies(_cookie_list(domain, cookie_str))
        except Exception:
            pass
    return ctx


def _is_captcha(page):
    try:
        return page.query_selector("text=请按住滑块") is not None or \
               page.query_selector(".aliyunCaptcha-sliding-slider, #aliyunCaptcha-sliding-slider") is not None
    except Exception:
        return False


def _try_solve_slider(page):
    """尽力拖动阿里云滑块。返回是否尝试过。"""
    try:
        slider = page.query_selector(".aliyunCaptcha-sliding-slider, #aliyunCaptcha-sliding-slider, [class*='sliding-slider']")
        if not slider:
            return False
        box = slider.bounding_box()
        if not box:
            return False
        sx = box["x"] + box["width"] / 2
        sy = box["y"] + box["height"] / 2
        page.mouse.move(sx, sy)
        page.mouse.down()
        target = sx + 300
        steps = 28
        for i in range(1, steps + 1):
            x = sx + (target - sx) * i / steps
            y = sy + (i % 3 - 1) * 2   # 轻微抖动，模拟人类
            page.mouse.move(x, y)
            time.sleep(0.025)
        page.mouse.up()
        page.wait_for_timeout(2500)
        return True
    except Exception:
        return False


def _sentiment(texts):
    g = sum(t.count(w) for t in texts for w in _GOOD_W)
    b = sum(t.count(w) for t in texts for w in _BAD_W)
    tot = g + b or 1
    return round(g / tot * 100), g, b


def _launch_browser():
    """在当前线程内启动 Playwright + Chromium。返回 (playwright, browser)。"""
    from playwright.sync_api import sync_playwright
    p = sync_playwright().start()
    browser = p.chromium.launch(
        headless=True,
        timeout=12000,
        args=["--no-sandbox", "--disable-dev-shm-usage",
              "--disable-blink-features=AutomationControlled", "--disable-infobars"]
    )
    return p, browser


def _run_pw(name, cookie_key, domain, url, selector, wait_ms=6000):
    """通用 Playwright 社媒抓取，全程在当前线程完成，不跨线程共享浏览器。"""
    auth = _load_auth()
    ck = auth.get(cookie_key, "")
    if not ck:
        return {"status": "noconf", "score": None, "count": 0, "updatedAt": _now(),
                "note": f"未配置 {cookie_key}"}

    p = browser = ctx = page = None
    try:
        p, browser = _launch_browser()
        ctx = _new_context(browser, ck, domain)
        page = ctx.new_page()
        page.goto(url, timeout=30000, wait_until="domcontentloaded")
        page.wait_for_timeout(wait_ms)
        if _is_captcha(page):
            _try_solve_slider(page)
            page.wait_for_timeout(3500)
        if _is_captcha(page):
            return {"status": "fail", "score": None, "count": 0, "updatedAt": _now(),
                    "note": f"{name}触发滑块验证(被风控/IP异常)，需人工或换网络"}
        texts = page.eval_on_selector_all(
            selector,
            "els => {const s=new Set();"
            "for(const e of els){const t=(e.innerText||'').replace(/\\s+/g,' ').trim();"
            "if(t&&t.length>4)s.add(t);}return Array.from(s).slice(0,40);}"
        )
        if not texts:
            return {"status": "fail", "score": None, "count": 0, "updatedAt": _now(),
                    "note": f"{name}拉取为空(反爬/需有效cookie)"}
        score, g, bd = _sentiment(texts)
        return {"status": "live", "score": score, "count": len(texts), "updatedAt": _now(),
                "note": f"{name}真实讨论 看多 {g}/共 {g+bd}", "sample": texts[:5]}
    except Exception as e:
        return {"status": "fail", "score": None, "count": 0, "updatedAt": _now(),
                "note": f"{name}异常:{str(e)[:80]}"}
    finally:
        try:
            if ctx: ctx.close()
        except Exception:
            pass
        try:
            if browser: browser.close()
        except Exception:
            pass
        try:
            if p: p.stop()
        except Exception:
            pass


def pw_available():
    """检查是否已安装 playwright 包（不实际启动浏览器）。"""
    try:
        import playwright
        return True
    except Exception:
        return False


# ---------------- 雪球 ----------------
def pw_xueqiu():
    return _run_pw(
        "雪球", "xueqiu_cookie", ".xueqiu.com",
        "https://xueqiu.com/S/SH600519",
        "article,[class*='status'],[class*='content'],[class*='timeline']",
        wait_ms=5000
    )


# ---------------- 小红书 ----------------
def pw_xhs():
    return _run_pw(
        "小红书", "xiaohongshu_cookie", ".xiaohongshu.com",
        "https://www.xiaohongshu.com/search_result?keyword=%E8%82%A1%E7%A5%A8",
        "[class*='note-item'],[class*='content'],[class*='title']",
        wait_ms=6000
    )


# ---------------- 抖音 ----------------
def pw_douyin():
    return _run_pw(
        "抖音", "douyin_cookie", ".douyin.com",
        "https://www.douyin.com/search/%E8%82%A1%E7%A5%A8",
        "[class*='video'] [class*='title'],[class*='desc'],[data-e2e*='title']",
        wait_ms=6000
    )
