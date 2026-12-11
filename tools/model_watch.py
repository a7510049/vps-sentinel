"""相機、手機新型號：每個月自動收集一次，列出上個月以來新出的，累積在 GitHub 的一張待辦單，再定期補進 web/album.js 的 CAM_ALIAS。

GitHub 上的 model-watch 每月 1 號自動跑（也可以手動執行）；上一次的清單存在 GitHub 的附件（model-snapshot），比對後只列新的。
來源（都公開、免金鑰）：
  手機：Google Play 的支援裝置表（廠商、產品名、型號代碼），只留旗艦系列（SERIES）照片裡寫代碼的（像 SM-S928B、2211133G），CAM_ALIAS 已經有的不列
  相機：ExifTool 的機型表（Sony、Canon、Pentax／理光），相機照片多半直接寫看得懂的型號，這裡是看有沒有新的命名方式要加規則
用法：model_watch.py 舊清單.json 新清單.json 報告.md（舊清單不存在＝第一次，只記下目前清單）。只用 Python 內建模組。"""
import csv
import io
import json
import os
import re
import sys
import urllib.request

PLAY = "https://storage.googleapis.com/play_public/supported_devices.csv"
ET = "https://raw.githubusercontent.com/exiftool/exiftool/master/lib/Image/ExifTool/"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 只看旗艦、常見的系列（2026-12-09 使用者選的：全部列太長、大多用不到）；品牌是 Google Play 表上的寫法（小寫），產品名照這個開頭才列
SERIES = {
    "samsung": r"Galaxy (S\d|Z |A\d)",
    "xiaomi": r"(Xiaomi |Mi )?\d", "redmi": r"(?!.*Pad)", "poco": r"(?!.*Pad)",
    "huawei": r"(HUAWEI )?(Mate|P\d|Pura)", "honor": r"(HONOR )?Magic",
    "oppo": r"(OPPO )?Find", "vivo": r"(vivo )?X", "oneplus": r"(OnePlus )?\d", "realme": r"(realme )?GT",
    "google": r"Pixel", "nothing": r"", "sony": r"Xperia (1|5)", "motorola": r"(motorola )?(edge|razr)",
}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "model-watch"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def parse_play(raw):
    """Google Play 的表（UTF-16）→ {"品牌\\t代碼": 產品名}；只留旗艦系列（SERIES）裡代碼跟產品名不一樣、有數字的"""
    out = {}
    for r in csv.DictReader(io.StringIO(raw.decode("utf-16"))):
        b, m, n = (r.get("Retail Branding") or "").strip(), (r.get("Model") or "").strip(), (r.get("Marketing Name") or "").strip()
        pat = SERIES.get(b.lower())
        if pat is None or not m or not n or n.lower() in m.lower() or not re.search(r"\d", m) or not re.match(pat, n, re.I):
            continue
        out[f"{b}\t{m}"] = n
    return out


def parse_exiftool(name, text):
    """ExifTool 的機型表 → 型號名稱清單（照出現順序、不重複）"""
    if name == "Canon":
        m = re.search(r"%canonModelID = \((.*?)\n\);", text, re.S)
        part = m.group(1) if m else ""
        pat = r"=>\s*'([^']+)'"
    elif name == "Pentax":
        m = re.search(r"%pentaxModelID = \((.*?)\n\);", text, re.S)
        part = m.group(1) if m else ""
        pat = r"=>\s*'([^']+)'"
    else:                                          # Sony：型號表在 SonyModelID 那個標籤裡，用型號開頭認
        part = text
        pat = r"^\s+\d+ => '((?:ILCE|ILCA|ILME|DSC|SLT|NEX|ZV)-[^']+)'"
    seen = []
    for v in re.findall(pat, part, re.M):
        for one in v.split(" / "):
            one = one.strip()
            if one and one not in seen:
                seen.append(one)
    return seen


def known_alias(js):
    """web/album.js 的 CAM_ALIAS 有的代碼（大寫）"""
    m = re.search(r"const CAM_ALIAS = \{(.*?)\n\};", js, re.S)
    return {a or b for a, b in re.findall(r'(?:"([^"]+)"|\b([A-Z0-9][A-Za-z0-9-]*))\s*:', m.group(1))} if m else set()


def covered(code, known):
    """跟 album.js 的 camAlias 同一套：完整代碼、三星 SM-X999 開頭、華為三個字母開頭"""
    c = code.upper()
    if c in known:
        return True
    m = re.match(r"(SM-[A-Z]\d{3})", c)
    if m and m.group(1) in known:
        return True
    m = re.match(r"([A-Z]{3})-[A-Z0-9]+$", c)
    return bool(m and m.group(1) in known)


def report(old, new, known):
    """新清單比舊清單多的 → 給人看的中文報告（手機照品牌、產品名分組）"""
    lines = []
    ph = {k: v for k, v in new["phone"].items() if k not in old.get("phone", {}) and not covered(k.split("\t")[1], known)}
    if ph:
        grp = {}
        for k, v in ph.items():
            b, m = k.split("\t")
            grp.setdefault((b, v), []).append(m)
        lines.append(f"## 手機（{len(grp)} 款）")
        for (b, v), ms in sorted(grp.items(), key=lambda x: (x[0][0].lower(), x[0][1])):
            lines.append(f"- {v if v.lower().startswith(b.lower()) else b + ' ' + v}：{'、'.join(sorted(ms))}")
    for mk, names in new["camera"].items():
        add = [n for n in names if n not in old.get("camera", {}).get(mk, [])]
        if add:
            lines.append(f"## {mk} 相機（{len(add)} 款）")
            lines += [f"- {n}" for n in add]
    return "\n".join(lines)


def main():
    old_p, new_p, rep_p = sys.argv[1:4]
    new = {"phone": parse_play(get(PLAY)), "camera": {}}
    for mk, mod in (("Sony", "Sony"), ("Canon", "Canon"), ("Pentax／理光", "Pentax")):
        new["camera"][mk] = parse_exiftool(mod, get(ET + mod + ".pm").decode("utf-8", "replace"))
    if len(new["phone"]) < 300 or any(len(v) < 20 for v in new["camera"].values()):
        sys.exit(f"來源看起來不完整（手機 {len(new['phone'])} 筆、相機 {[len(v) for v in new['camera'].values()]}），這次不更新")
    with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
        known = known_alias(f.read())
    with open(new_p, "w", encoding="utf-8") as f:
        json.dump(new, f, ensure_ascii=False)
    if not os.path.exists(old_p):
        txt = f"第一次執行，先記下目前的清單（手機 {len(new['phone'])} 筆、相機 {sum(len(v) for v in new['camera'].values())} 款），下個月起列出新出的。"
    else:
        with open(old_p, encoding="utf-8") as f:
            txt = report(json.load(f), new, known)
    if len(txt) > 60000:                           # GitHub 一則留言最多 65536 字
        txt = txt[:60000].rsplit("\n", 1)[0] + "\n…（太長，後面省略）"
    with open(rep_p, "w", encoding="utf-8") as f:
        f.write(txt)
    print(txt or "這個月沒有新型號")


if __name__ == "__main__":
    main()
