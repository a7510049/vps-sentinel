#!/usr/bin/env python3
"""圖示資產快照（來自 Sentinel Layout Review v1.0 的 icon_guard.py，改成這個專案的寫法）

這個專案的圖示不是一個一個 SVG 檔，而是 web/icons.js 裡的 ICONS（名字 → 線條），
加上 pin.js 抄的一份退格鍵。所以每個圖示各算一個 SHA-256，存在 tools/icon-baseline.json：
  python3 tools/icon_guard.py capture   第一次建立快照（已經有就拒絕覆寫）
  python3 tools/icon_guard.py verify    比對：有改過、刪掉、新增的圖示都列出來，有差就回 1（tests/test_webjs.py 也會跑）
圖示系統已經驗收：改線條、刪圖示、加圖示都要使用者同意，再手動刪掉快照重建，並在提交訊息寫清楚原因。
這只是「有沒有被動過」的檢查，不是權限機制。只用 Python 內建模組。"""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "tools", "icon-baseline.json")


def icons():
    """{名字: 線條} ：web/icons.js 的 ICONS，再加 pin.js 的退格鍵（pin:backspace）"""
    with open(os.path.join(ROOT, "web", "icons.js"), encoding="utf-8") as f:
        src = f.read()
    got = dict(re.findall(r'^\s*"([a-z0-9-]+)": \'(.*?)\',(?:\s*//.*)?$', src, re.M))
    with open(os.path.join(ROOT, "web", "pin.js"), encoding="utf-8") as f:
        m = re.search(r"del:'<svg[^>]*>(.*?)</svg>'", f.read())
    if m:
        got["pin:backspace"] = m.group(1)
    return got


def digest():
    return {k: hashlib.sha256(v.encode("utf-8")).hexdigest() for k, v in sorted(icons().items())}


def verify():
    """回傳 (圖示數, {名字: [快照, 現在]})；沒有快照時丟 FileNotFoundError"""
    with open(BASE, encoding="utf-8") as f:
        want = json.load(f)
    now = digest()
    return len(now), {k: [want.get(k), now.get(k)] for k in sorted(set(want) | set(now)) if want.get(k) != now.get(k)}


def main(argv):
    if len(argv) != 2 or argv[1] not in ("capture", "verify"):
        print(__doc__)
        return 2
    if argv[1] == "capture":
        now = digest()
        if not now:
            print("找不到任何圖示，不建立快照")
            return 1
        try:
            with open(BASE, "x", encoding="utf-8") as f:
                json.dump(now, f, ensure_ascii=False, indent=1, sort_keys=True)
                f.write("\n")
        except FileExistsError:
            print(f"已經有快照（{BASE}），不覆寫；真的要重建請先取得使用者同意、手動刪掉再跑")
            return 1
        print(f"記下 {len(now)} 個圖示")
        return 0
    n, diff = verify()
    for k, (a, b) in diff.items():
        print(f"{k}：{'新增' if a is None else '刪掉' if b is None else '線條改過'}")
    print(f"{n} 個圖示，{'沒有變動' if not diff else f'{len(diff)} 個跟快照不一樣'}")
    return 1 if diff else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
