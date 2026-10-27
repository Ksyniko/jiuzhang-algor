# -*- coding: utf-8 -*-
"""
九章 · ALGOR —— 数据迁移工具
================================
解决"别人部署后 / 换机后 历史 K线 + 预设数据丢失"问题。

导出(export): 把本机已有的真实落盘数据打包成一个独立 JSON 文件, 便于迁移 / 备份。
  包含:  K线缓存(data/kline_cache.json)、股票全量索引缓存(_universe_cache.json)、
         盘后市场报告(market_report.json)。

导入(import): 把打包文件里的数据恢复到新部署环境; 导入前自动把同名原文件
             备份为 .bak, 出错可回滚, 不会覆盖丢数据。

用法:
  python data_manager.py export [输出路径.json]
  python data_manager.py import <打包文件.json>

重要说明:
  1) 浏览器端"自选股(fav) / 背景配置(bgConf)"存在前端 localStorage, 不在后端,
     请用前端设置面板的「导出/导入本地配置」按钮(见 app.js), 与本工具互补。
  2) 本工具只处理后端落盘数据, 绝不触碰源码与敏感凭证(social_auth.json 等)。
  3) 若某类数据本机还没有(例如从未联网取到真实 K线), 对应字段会被跳过并提示。
"""
import os
import sys
import json
import shutil
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))

# 各数据文件相对 HERE 的路径
_KLINE_CACHE_FILE = os.path.join(HERE, "data", "kline_cache.json")
_UNIVERSE_CACHE_FILE = os.path.join(HERE, "_universe_cache.json")
_REPORT_FILE = os.path.join(HERE, "market_report.json")

# 导出包内的键名 -> 实际文件路径
_SLOTS = {
    "kline_cache": _KLINE_CACHE_FILE,
    "universe_cache": _UNIVERSE_CACHE_FILE,
    "market_report": _REPORT_FILE,
}


def _read_json(path):
    """读取 JSON 文件, 不存在或损坏返回 None。"""
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"  [警告] 读取 {path} 失败: {e}")
        return None


def _backup(path):
    """把已存在的数据文件备份为 .bak(同名覆盖前的安全网)。"""
    if os.path.exists(path):
        bak = path + ".bak"
        # 若已有 .bak, 先轮转成 .bak.1 避免覆盖更早的备份
        if os.path.exists(bak):
            try:
                shutil.copyfile(bak, bak + ".1")
            except Exception:
                pass
        try:
            shutil.copyfile(path, bak)
            return bak
        except Exception as e:
            print(f"  [警告] 备份 {path} 失败: {e}")
    return None


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


def do_export(out_path=None):
    if out_path is None:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = os.path.join(HERE, f"jiuzhang_data_{ts}.json")
    out_path = os.path.abspath(out_path)

    pack = {
        "meta": {
            "tool": "jiuzhang-algor data_manager",
            "version": 1,
            "exported_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "note": "后端落盘数据备份, 前端 localStorage 配置请用前端设置面板导出",
        },
        "slots": {},
    }
    print("导出数据:")
    for key, fpath in _SLOTS.items():
        obj = _read_json(fpath)
        if obj is None:
            print(f"  - {key}: 跳过(无数据或读取失败) -> {os.path.relpath(fpath, HERE)}")
            continue
        # 粗略统计条数, 便于用户确认
        if key == "kline_cache" and isinstance(obj, dict):
            cnt = len(obj)
        elif key == "universe_cache" and isinstance(obj, dict):
            cnt = len(obj)
        elif key == "market_report" and isinstance(obj, dict) and "data" in obj:
            cnt = 1
        else:
            cnt = "?"
        pack["slots"][key] = obj
        print(f"  + {key}: 已打包({cnt} 项) <- {os.path.relpath(fpath, HERE)}")

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(pack, f, ensure_ascii=False)
    size = os.path.getsize(out_path)
    print(f"\n导出完成: {out_path}\n文件大小: {size/1024:.1f} KB")
    print("把此文件拷贝到目标机器, 运行: python data_manager.py import <此文件>")
    return out_path


def do_import(in_path):
    in_path = os.path.abspath(in_path)
    if not os.path.exists(in_path):
        print(f"[错误] 找不到打包文件: {in_path}")
        return False
    try:
        with open(in_path, "r", encoding="utf-8") as f:
            pack = json.load(f)
    except Exception as e:
        print(f"[错误] 解析打包文件失败: {e}")
        return False

    slots = pack.get("slots", {})
    if not slots:
        print("[错误] 打包文件内没有可导入的数据 slots。")
        return False

    print(f"导入数据(来源: {in_path}):")
    for key, fpath in _SLOTS.items():
        if key not in slots:
            print(f"  - {key}: 打包中无此项, 跳过")
            continue
        obj = slots[key]
        bak = _backup(fpath)
        if bak:
            print(f"  * 已备份原文件 -> {os.path.relpath(bak, HERE)}")
        try:
            _write_json(fpath, obj)
            print(f"  + {key}: 已恢复 -> {os.path.relpath(fpath, HERE)}")
        except Exception as e:
            print(f"  [错误] 写入 {key} 失败: {e}")
            # 尝试回滚
            if bak and os.path.exists(bak):
                shutil.copyfile(bak, fpath)
                print(f"  * 已回滚 {key} 到备份")
    print("\n导入完成。重启 server.py 后生效(启动时自动读取这些数据)。")
    print("提示: 前端自选股/背景配置请用前端设置面板的「导入本地配置」恢复。")
    return True


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("export", "import"):
        print(__doc__)
        print("示例:")
        print("  python data_manager.py export")
        print("  python data_manager.py import jiuzhang_data_20240101_120000.json")
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "export":
        out = sys.argv[2] if len(sys.argv) > 2 else None
        do_export(out)
    else:
        target = None
        if len(sys.argv) > 2:
            target = sys.argv[2]
        else:
            # 小白友好: 不传文件名时, 自动找当前目录里最新的 jiuzhang_data_*.json
            import glob
            cands = sorted(
                glob.glob(os.path.join(HERE, "jiuzhang_data_*.json")),
                key=os.path.getmtime, reverse=True,
            )
            cands = [c for c in cands
                     if not c.endswith(".bak") and not c.endswith(".bak.1")]
            if cands:
                target = cands[0]
                print(f"[自动] 找到数据文件: {os.path.basename(target)}")
            else:
                print("[错误] 未指定文件, 且当前目录找不到 jiuzhang_data_*.json")
                print("        请把作者发你的数据文件放到本目录, 或运行:")
                print("        python data_manager.py import <文件路径>")
                sys.exit(1)
        ok = do_import(target)
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
