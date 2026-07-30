# -*- coding: utf-8 -*-
"""
Cookie 管理器
============
解决"社媒 cookie 需要手动复制、刷新/重启后失效"的痛点。

设计原则（对齐用户诉求）：
  - 用户在自己常用的浏览器(Chrome/Edge)里登录雪球/小红书/抖音后，
    本模块可直接从本机浏览器读取已登录站点的 cookie（依赖 browser_cookie3，
    它会自动处理 Windows DPAPI / macOS 钥匙串解密），写入 social_auth.json。
    => "我登录之后，你自动拉一下" 就是这个意思。
  - 也支持"手动粘贴 cookie 字符串"（设置页文本框），兼容无法读浏览器的环境。
  - 能拉多少拉多少，拉不到（浏览器没装/没登录/解密失败）明确返回 note，不抛异常、不断全局。
  - 持久化只更新对应 key，保留 social_auth.json 里其它配置。
"""
import os
import json

HERE = os.path.dirname(os.path.abspath(__file__))

# 平台 -> (cookie 作用域名, 浏览器登录地址)
PLATFORMS = {
    "xueqiu": ("xueqiu.com", "https://xueqiu.com/"),
    "xhs":    ("xiaohongshu.com", "https://www.xiaohongshu.com/"),
    "douyin": ("douyin.com", "https://www.douyin.com/"),
    "baidu":  ("baidu.com", "https://www.baidu.com/"),
}
# 平台 -> social_auth.json 中的字段名（与 server.py / social_pw.py 兼容）
COOKIE_KEY = {
    "xueqiu": "xueqiu_cookie",
    "xhs":    "xiaohongshu_cookie",
    "douyin": "douyin_cookie",
    "baidu":  "baidu_cookie",
}

_bc3 = None  # None=未尝试; False=不可用; 否则为模块


def _load_bc3():
    global _bc3
    if _bc3 is not None:
        return _bc3
    try:
        import browser_cookie3 as m  # 自动处理各浏览器 cookie 解密
        _bc3 = m
    except Exception:
        _bc3 = False
    return _bc3


def _auth_path():
    return os.path.join(HERE, "social_auth.json")


def load_auth():
    try:
        p = _auth_path()
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
                if isinstance(d, dict):
                    return d
    except Exception:
        pass
    return {}


def save_auth(d):
    try:
        with open(_auth_path(), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def _cookie_to_str(cj):
    """把 browser_cookie3 的 CookieJar / 可迭代 morsel 转成 'n1=v1; n2=v2' 字符串。"""
    parts = []
    seen = set()
    try:
        items = cj
        for c in items:
            name = getattr(c, "name", None)
            val = getattr(c, "value", None)
            if name is None:
                # 可能是 dict 形式
                name = c.get("name") if isinstance(c, dict) else None
                val = c.get("value") if isinstance(c, dict) else None
            if not name:
                continue
            if name in seen:
                continue
            seen.add(name)
            parts.append("%s=%s" % (name, val))
    except Exception:
        pass
    return "; ".join(parts)


def harvest(domain, browser=None):
    """从浏览器读取 domain 的 cookie 字符串。失败返回 ('', note)。"""
    m = _load_bc3()
    if not m:
        return "", "未安装 browser_cookie3（将尝试后台自动安装；亦可到设置页手动粘贴 cookie）"
    try:
        # 注意: browser_cookie3 的 chrome()/edge() 第一个位置参数是 cookie_file,
        # 必须用关键字 domain_name= 指定域名过滤, 否则会把域名当成文件路径。
        if browser == "edge":
            cj = m.edge(domain_name=domain)
        elif browser == "chrome":
            cj = m.chrome(domain_name=domain)
        else:
            try:
                cj = m.chrome(domain_name=domain)
            except Exception:
                cj = m.edge(domain_name=domain)
        s = _cookie_to_str(cj)
        if s:
            return s, "ok"
        return "", "浏览器中未找到该站点登录 cookie（请先在该浏览器登录 %s）" % domain
    except Exception as e:
        msg = str(e)
        if "No such file" in msg or "Cookies" in msg:
            note = "未在本机找到 Chrome/Edge 的 cookie 文件(可能未安装该浏览器, 或未在该浏览器登录过)"
        else:
            note = "读取浏览器 cookie 失败: %s" % msg[:100]
        return "", note


def harvest_platform(platform, browser=None):
    info = PLATFORMS.get(platform)
    if not info:
        return {"ok": False, "platform": platform, "note": "未知平台"}
    domain, _ = info
    s, note = harvest(domain, browser)
    if s:
        auth = load_auth()
        auth[COOKIE_KEY[platform]] = s
        save_auth(auth)
        return {"ok": True, "platform": platform,
                "note": "已从本机浏览器读取并保存 %s cookie（%d 字符）" % (platform, len(s))}
    return {"ok": False, "platform": platform, "note": note}


def save_manual(platform, cookie_str):
    info = PLATFORMS.get(platform)
    if not info:
        return {"ok": False, "platform": platform, "note": "未知平台"}
    cookie_str = (cookie_str or "").strip()
    if not cookie_str:
        return {"ok": False, "platform": platform, "note": "cookie 为空"}
    auth = load_auth()
    auth[COOKIE_KEY[platform]] = cookie_str
    save_auth(auth)
    return {"ok": True, "platform": platform, "note": "已保存 %s cookie（手动）" % platform}


def status():
    auth = load_auth()
    out = []
    for p, (domain, url) in PLATFORMS.items():
        ck = auth.get(COOKIE_KEY[p], "")
        out.append({
            "platform": p,
            "domain": domain,
            "loginUrl": url,
            "configured": bool(ck),
            "len": len(ck),
        })
    return out


def get_cookie(platform):
    """给 server.py 的社媒函数用：返回该平台 cookie 字符串（可能为空）。"""
    key = COOKIE_KEY.get(platform)
    if not key:
        return ""
    return load_auth().get(key, "")
