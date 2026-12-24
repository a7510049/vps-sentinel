#!/usr/bin/env python3
"""把相簿的中文字型（LINE Seed TW）切成很多小塊，朋友的瀏覽器只抓畫面上用得到的字。

    python3 tools/seed_split.py 一般.woff2 粗體.woff2        要先裝 fonttools、brotli（只有開發時用，主機上不用裝）

完整的兩個檔在 git 紀錄裡：git show 0b5bdeb:web/seed-rg.woff2 > 一般.woff2，粗體是 web/seed-bd.woff2。
產生三個檔，主機的 alb_seed 會讀：
  web/seed.txt      一行一塊，寫這塊有哪些字（就是樣式裡的 unicode-range）
  web/seed-rg.bin   一般粗細的每一塊，照 seed.txt 的順序接在一起（每塊開頭自己寫了長度，主機照那個拆開）
  web/seed-bd.bin   粗體，同上
分法：每本開場都有的字一塊，再來介面的字、其他的字（地名常用的排前面，SIZE 個字一塊），假名、全形各一塊。"""
import collections
import logging
import os
import re
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

from fontTools import subset

logging.getLogger("fontTools").setLevel(logging.ERROR)             # 原本的粗體檔有一格標示沒寫對，每塊都會提醒一次
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZE = 60                                                           # 越小：開場要抓的越少，但檔案數越多（25 字 24 個檔、60 字 17 個、100 字 14 個）
OPEN = "正在準備高畫質預覽年月日週一二三四五六上午下張影片支原況照個城市約公里台相機顆鏡頭天旅程地圖拍攝統計留言簿走了移動小時後失效快要等中文字點景區縣鄉鎮東西南北京大阪高雄新灣國本機場車站朋友放的器材習慣精選回憶播搜尋下載"
FULL = "！（），．：；？～／％＋－"                                          # 中文句子常用的全形標點，跟開場那塊放一起
WHERE = {"TW": 45, "JP": 33, "KR": 7, "HK": 3, "CN": 3, "TH": 3, "VN": 2, "SG": 2, "MY": 1, "PH": 1}   # 地名用字的比重：台灣人常去的國家


def rows(name):
    with open(os.path.join(ROOT, "data", name), encoding="utf-8") as f:
        return [x.rstrip("\n").split("\t") for x in f if not x.startswith("#")]


def usage():
    """每個字在景點名、城市名裡多常出現"""
    names = collections.defaultdict(list)
    for r in rows("landmarks.tsv"):
        if len(r) > 3:
            names[r[2]].append((r[3], 1))
    for r in rows("airports.tsv"):
        if len(r) > 7 and r[7]:
            names[r[3]].append((r[7], 20))                          # 城市名每一頁都會出現，算重一點
    n = collections.Counter()
    for cc, w in WHERE.items():
        c = collections.Counter()
        for name, k in names[cc]:
            for x in name:
                c[ord(x)] += k
        for x, k in c.items():
            n[x] += w * k / sum(c.values())
    return n


def plan(have):
    """回傳每一塊有哪些字"""
    with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
        js = re.sub(r"(?m)(^|\s)//\s.*$|/\*(?s:.*?)\*/", "", f.read())      # 註解的字不算
    n = usage()
    han = {c for c in have if 0x3400 <= c <= 0x9FFF}
    kana = {c for c in have if 0x3040 <= c <= 0x30FF}
    wide = {c for c in have if c >= 0xFF00} - set(map(ord, FULL))
    first = set(map(ord, OPEN)) & han
    ui = {ord(c) for c in js} & han - first
    out = [first | (have - han - kana - wide)]
    for pool in (ui, han - first - ui):
        o = sorted(pool, key=lambda c: (-n[c], c))
        out += [set(o[i:i + SIZE]) for i in range(0, len(o), SIZE)]
    return out + [kana, wide]


def css_range(cs):
    out = []
    for c in sorted(cs):
        if out and out[-1][1] == c - 1:
            out[-1][1] = c
        else:
            out.append([c, c])
    return ",".join(f"U+{a:x}" if a == b else f"U+{a:x}-{b:x}" for a, b in out)


def cut(job):
    src, cs = job
    o = subset.Options(flavor="woff2", layout_features=["*"], notdef_outline=True, name_IDs=[0, 1, 2, 3, 4, 5, 6, 13, 14])   # 13、14：授權說明留在每一塊裡
    f = subset.load_font(src, o)
    s = subset.Subsetter(o)
    s.populate(unicodes=cs)
    s.subset(f)
    with tempfile.NamedTemporaryFile(suffix=".woff2") as t:
        subset.save_font(f, t.name, o)
        with open(t.name, "rb") as fh:
            return fh.read()


def main(rg, bd):
    tmp = tempfile.TemporaryDirectory()
    for i, src in enumerate((rg, bd)):                              # 先解開成沒壓縮的字型，每一塊就不用各解一次（3 分鐘 → 半分鐘）
        f = subset.load_font(src, subset.Options())
        f.flavor = None
        f.save(os.path.join(tmp.name, f"{i}.ttf"))
    rg, bd = (os.path.join(tmp.name, f"{i}.ttf") for i in (0, 1))
    have = set(subset.load_font(rg, subset.Options()).getBestCmap())
    if have != set(subset.load_font(bd, subset.Options()).getBestCmap()):
        sys.exit("兩個粗細的字不一樣多，不能用同一種切法")
    parts = plan(have)
    assert sum(map(len, parts)) == len(have) == len(set().union(*parts))
    with open(os.path.join(ROOT, "web", "seed.txt"), "w", encoding="ascii") as f:
        f.write("".join(css_range(p) + "\n" for p in parts))
    with ProcessPoolExecutor() as ex:
        for w, src in (("rg", rg), ("bd", bd)):
            bs = list(ex.map(cut, [(src, p) for p in parts]))
            with open(os.path.join(ROOT, "web", f"seed-{w}.bin"), "wb") as f:
                f.write(b"".join(bs))
            print(f"{w}：{len(bs)} 塊，共 {sum(map(len, bs)) // 1024} KB，第一塊 {len(bs[0]) // 1024} KB，其他 {min(map(len, bs[1:])) // 1024}～{max(map(len, bs[1:])) // 1024} KB")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
