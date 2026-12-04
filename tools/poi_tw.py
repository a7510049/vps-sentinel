"""產生 data/poi_tw.tsv：亞洲景點的台灣叫法，照維基數據編號對（相簿照片的景點名稱用）

來源是 tools/poi_tw_src.txt（外部 AI 整理、使用者挑過的候選）。每一筆用英文名問維基數據（CC0），
候選的國家要對、而且中文名（各種中文的名稱和別名，轉成繁體比）裡要有清單列的寫法，才算找到；
只有英文名完全一樣、國家也對、而且只有一個時也收，但在報告裡標「只對到英文」。找不到、或兩筆對到同一個編號的不收，印出來給人看。
程式只照維基數據編號換名字（OpenStreetMap 的景點有 wikidata 標記），不照名字換，同名的別的地方不會被換錯。
只在開發時跑（GitHub Actions 的 poi-tw）；主機上查照片不連這些網站。只用 Python 內建模組。
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "tools", "poi_tw_src.txt")
OUT = os.path.join(HERE, "data", "poi_tw.tsv")
API = "https://www.wikidata.org/w/api.php"
UA = {"User-Agent": "vps-sentinel poi_tw (+https://github.com/a7510049/vps-sentinel)"}
COUNTRY = {"TW": {"Q865"}, "HK": {"Q148", "Q8646"}, "MO": {"Q148", "Q14773"}, "CN": {"Q148"}, "JP": {"Q17"}, "KR": {"Q884"},
           "TH": {"Q869"}, "VN": {"Q881"}, "SG": {"Q334"}, "MY": {"Q833"}, "KH": {"Q424"}, "PH": {"Q928"}, "ID": {"Q252"},
           "LA": {"Q819"}, "MM": {"Q836"}}
ZH_LANGS = ("zh-tw", "zh-hant", "zh-hk", "zh-mo", "zh", "zh-cn", "zh-hans", "zh-sg", "zh-my")


def s2t_table():
    """data/s2t.tsv 的單字表（簡體、日本新字體 → 繁體），比對中文名用"""
    m = {}
    with open(os.path.join(HERE, "data", "s2t.tsv"), encoding="utf-8") as f:
        for ln in f:
            t = ln.rstrip("\n").split("\t")
            if not ln.startswith("#") and len(t) >= 2 and len(t[0]) == 1:
                m.setdefault(t[0], t[1])
    return m


S2T = s2t_table()


def norm(s):
    """比對用：轉繁體、臺→台、拿掉空白和標點、英文小寫"""
    s = "".join(S2T.get(c, c) for c in str(s)).replace("臺", "台").lower()
    return re.sub(r"[\s・·．.\-－–—'’()（）]", "", s)


def names(cell):
    """「A、B（註記）」→ [A, B]"""
    return [x for x in (re.sub(r"（[^）]*）|\([^)]*\)", "", v).strip() for v in cell.split("、")) if x]


def get(params):
    q = urllib.parse.urlencode({**params, "format": "json"})
    for n in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{API}?{q}", headers=UA), timeout=60) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            print("  維基數據重試", str(e)[:100], file=sys.stderr)
            time.sleep(10 * (n + 1))
    return {}


def entities(ids):
    out = {}
    for i in range(0, len(ids), 50):
        out.update(get({"action": "wbgetentities", "ids": "|".join(ids[i:i + 50]), "props": "labels|aliases|claims",
                        "languages": "|".join(ZH_LANGS + ("en",))}).get("entities") or {})
        time.sleep(1)
    return out


def zh_names(e):
    lb = [v.get("value", "") for k, v in (e.get("labels") or {}).items() if k.startswith("zh")]
    al = [a.get("value", "") for k, vs in (e.get("aliases") or {}).items() if k.startswith("zh") for a in vs]
    xs = [x for x in lb + al if x]
    return {norm(x) for x in xs} | {norm(re.sub(r"（[^）]*）|\([^)]*\)", "", x)) for x in xs}   # 「龍橋 (峴港)」也算「龍橋」


def countries(e):
    return {((c.get("mainsnak") or {}).get("datavalue") or {}).get("value", {}).get("id") for c in (e.get("claims") or {}).get("P17") or []}


def zh_label(e):
    lb = e.get("labels") or {}
    return next((lb[k]["value"] for k in ZH_LANGS if k in lb), "")


def main():
    rows = []
    with open(SRC, encoding="utf-8") as f:
        for ln in f:
            if ln.strip() and not ln.startswith("#"):
                p = [x.strip() for x in ln.rstrip("\n").split("|")]
                if len(p) == 6:
                    rows.append(p)
    got, only_en, miss, dup = {}, [], [], []
    for n, (cc, tw, other, en, qid, conf) in enumerate(rows, 1):
        want = {norm(x) for x in [tw] + names(other)}
        cands = [qid] if qid else []
        if not qid:
            for term in dict.fromkeys([en, re.split(r"[,(]", en)[0].strip()]):
                hits = get({"action": "wbsearchentities", "search": term, "language": "en", "type": "item", "limit": 10}).get("search") or []
                cands += [h["id"] for h in hits if h.get("id") not in cands]
                time.sleep(0.5)
            for term in [tw] + names(other)[:3]:            # 英文名查不到的（「Notre-Dame Cathedral Basilica of Saigon」）：用中文名再查
                hits = get({"action": "wbsearchentities", "search": term, "language": "zh", "type": "item", "limit": 5}).get("search") or []
                cands += [h["id"] for h in hits if h.get("id") not in cands]
                time.sleep(0.5)
        es = entities(cands) if cands else {}
        ok = [q for q in cands if q in es and countries(es[q]) & COUNTRY[cc] and zh_names(es[q]) & want]
        how = "中文名對得上"
        if not ok:
            ens = [q for q in cands if q in es and countries(es[q]) & COUNTRY[cc]
                   and norm(((es[q].get("labels") or {}).get("en") or {}).get("value", "")) == norm(en)]
            if len(ens) == 1:
                ok, how = ens, "只對到英文"
        if not ok:
            miss.append(f"{cc} {tw}（{en}）")
            print(f"{n}/{len(rows)} ✗ {cc} {tw}：找不到", flush=True)
            continue
        q = ok[0]
        if q in got:
            dup.append(f"{cc} {tw} 跟 {got[q][1]} 對到同一個 {q}")
            print(f"{n}/{len(rows)} ✗ {cc} {tw}：跟 {got[q][1]} 對到同一個 {q}", flush=True)
            continue
        got[q] = (cc, tw, en)
        if how != "中文名對得上":
            only_en.append(f"{cc} {tw} → {q}（維基數據中文名：{zh_label(es[q]) or '沒有'}）")
        print(f"{n}/{len(rows)} ✓ {cc} {tw} → {q}（{how}；維基數據中文名：{zh_label(es[q]) or '沒有'}）", flush=True)
    lines = ["# 維基數據編號\t國家\t台灣叫法\t英文名（亞洲景點的台灣叫法；tools/poi_tw.py 從 tools/poi_tw_src.txt 查維基數據產生，CC0；相簿照維基數據編號換景點名稱）"]
    lines += [f"{q}\t{cc}\t{tw}\t{en}" for q, (cc, tw, en) in sorted(got.items(), key=lambda x: (x[1][0], x[1][1]))]
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\n寫好 {len(got)} 筆（{len(rows)} 筆候選）；只對到英文 {len(only_en)} 筆、找不到 {len(miss)} 筆、重複 {len(dup)} 筆")
    for title, xs in (("只對到英文（要人看一下）", only_en), ("找不到", miss), ("重複", dup)):
        if xs:
            print(f"\n{title}：\n" + "\n".join("  " + x for x in xs))


if __name__ == "__main__":
    main()
