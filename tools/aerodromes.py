"""產生 data/aerodromes.tsv：機場的範圍和中文名（相簿照片在機場範圍裡就寫機場名，不用連網查）

來源是 OpenStreetMap（© OpenStreetMap 貢獻者，ODbL 授權），用 Overpass 查 aeroway=aerodrome、有 iata 代碼的機場範圍；
沒有中文名的再問維基數據（CC0）。收哪些機場：OurAirports（公有領域）標「有定期航班」的（國內線、國際線都有，私人跑道、軍用的不收），
加上 data/airports.tsv 裡亞洲的全部、名字有 International 的。
每抓好一批先存在 AERO_CACHE 指的資料夾（有設才存），伺服器斷掉重跑會接著抓；亞洲先抓，AERO_ONLY=asia 只抓亞洲（其他用存好的）。
每行：機場代碼、國家、中文名（查不到空著）、範圍（經度,緯度 … 一圈一段，好幾圈用 | 隔開）。範圍先簡化（60 公尺內的彎拿掉）。
只在開發時跑（GitHub Actions 的 aerodromes，或連得到 Overpass 的電腦）；主機上查照片完全不連這些網站。只用 Python 內建模組。
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
from apmap import simplify  # noqa: E402

OUT = os.path.join(HERE, "data", "aerodromes.tsv")
ASIA = set("TW HK MO CN JP KR TH VN SG MY ID PH KH LA MM BN TL IN NP LK MV BD BT MN".split())
URLS = ["https://overpass-api.de/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
        "https://overpass.private.coffee/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
UA = {"User-Agent": "vps-sentinel aerodromes (+https://github.com/a7510049/vps-sentinel)"}
ZH = re.compile(r"[一-鿿]")
ZH_KEYS = ("name:zh-Hant", "name:zh-TW", "name:zh-HK", "name:zh", "name:zh-Hans", "name:zh-CN", "name:ja", "name")


def scheduled():
    """OurAirports 標「有定期航班」的機場代碼（水上飛機、直升機場不算）；下載不到回空的"""
    import csv
    import io
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request("https://davidmegginson.github.io/ourairports-data/airports.csv", headers=UA), timeout=120) as r:
                rows = csv.DictReader(io.StringIO(r.read().decode("utf-8")))
                return {x["iata_code"]: x["iso_country"] for x in rows if x.get("scheduled_service") == "yes"
                        and re.fullmatch(r"[A-Z]{3}", x.get("iata_code") or "") and x.get("type") not in ("seaplane_base", "heliport")}
        except Exception as e:  # noqa: BLE001
            print("OurAirports 重試", e, file=sys.stderr)
            time.sleep(10 * (n + 1))
    raise SystemExit("OurAirports 下載不到")


def codes():
    """要收的機場：代碼 → 國家"""
    out = dict(scheduled())
    with open(os.path.join(HERE, "data", "airports.tsv"), encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) >= 4 and re.fullmatch(r"[A-Z]{3}", p[0]) and (p[3] in ASIA or "International" in p[1]):
                out[p[0]] = p[3]
    return out


def fetch(q):
    for i in range(8):
        for u in URLS:
            try:
                req = urllib.request.Request(u, data=urllib.parse.urlencode({"data": q}).encode(), headers=UA)
                with urllib.request.urlopen(req, timeout=200) as r:
                    j = json.load(r)
                if "error" in str(j.get("remark") or "").lower():
                    raise ValueError(j["remark"][:120])
                return j["elements"]
            except Exception as e:  # noqa: BLE001
                print("重試", u.split("/")[2], str(e)[:120], file=sys.stderr)
        time.sleep(15 * (i + 1))
    raise SystemExit("Overpass 連不上")


def rings(el):
    """一個機場的範圍：每一圈是 [(經度, 緯度), …]，頭尾同一點"""
    if el["type"] == "way":
        g = [(p["lon"], p["lat"]) for p in el.get("geometry") or [] if p]
        return [g] if len(g) >= 4 and g[0] == g[-1] else []
    segs = [[(p["lon"], p["lat"]) for p in m.get("geometry") or [] if p] for m in el.get("members") or []
            if m.get("type") == "way" and m.get("role") in ("outer", "")]
    segs = [s for s in segs if len(s) >= 2]
    out = []
    while segs:                                   # 關係的外圈常常拆成好幾段：頭尾接起來
        cur = segs.pop(0)
        grown = True
        while cur[0] != cur[-1] and grown:
            grown = False
            for k, s in enumerate(segs):
                if s[0] == cur[-1]:
                    cur += s[1:]
                elif s[-1] == cur[-1]:
                    cur += s[::-1][1:]
                elif s[-1] == cur[0]:
                    cur = s + cur[1:]
                elif s[0] == cur[0]:
                    cur = s[::-1] + cur[1:]
                else:
                    continue
                segs.pop(k)
                grown = True
                break
        if len(cur) >= 4 and cur[0] == cur[-1]:
            out.append(cur)
    return out


def area(r):
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(r, r[1:]))) / 2


def zh_name(tg):
    return next((str(tg[k]).split(";")[0].strip() for k in ZH_KEYS if tg.get(k) and ZH.search(str(tg[k]))), "")


def wikidata(qids):
    """維基數據的中文名（台灣 → 繁體 → 香港 → 中文）"""
    out = {}
    qids = [q for q in qids if re.fullmatch(r"Q\d+", q)]
    for i in range(0, len(qids), 50):
        q = urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(qids[i:i + 50]), "props": "labels",
                                    "languages": "zh-tw|zh-hant|zh-hk|zh|zh-cn", "format": "json"})
        for n in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request("https://www.wikidata.org/w/api.php?" + q, headers=UA), timeout=60) as r:
                    ents = json.load(r).get("entities") or {}
                break
            except Exception as e:  # noqa: BLE001
                print("維基數據重試", e, file=sys.stderr)
                time.sleep(10 * (n + 1))
        else:
            continue
        for qid, e in ents.items():
            lb = e.get("labels") or {}
            v = next((lb[k]["value"] for k in ("zh-tw", "zh-hant", "zh-hk", "zh", "zh-cn") if k in lb), "")
            if v:
                out[qid] = v
        time.sleep(1)
    return out


def main():
    want = codes()
    best = {}                                     # 代碼 → (面積, 中文名, wikidata, 範圍)
    cache = os.environ.get("AERO_CACHE")
    only = os.environ.get("AERO_ONLY", "")        # 只抓某些國家（例如 asia 或 TW,JP），其他的用已經存好的
    els_all, done = [], set()
    for fn in sorted(os.listdir(cache)) if cache and os.path.isdir(cache) else []:
        with open(os.path.join(cache, fn), encoding="utf-8") as f:
            j = json.load(f)
        if isinstance(j, dict):                   # 新格式：記著這批查了哪些代碼
            done |= set(j["codes"])
            els_all += j["els"]
        else:                                     # 舊格式：檔名是照字母排的頭尾代碼
            a, b = fn[:-5].split("-")
            done |= {c for c in want if a <= c <= b}
            els_all += j
    keep = ASIA if only.lower() == "asia" else set(only.split(",")) if only else None
    ks = sorted((c for c in want if c not in done and (keep is None or want[c] in keep)), key=lambda c: (want[c] not in ASIA, c))
    print(f"要收 {len(want)} 個機場，存好的 {len(done)} 個，這次抓 {len(ks)} 個（亞洲先抓）", flush=True)
    for i in range(0, len(ks), 20):             # 一次 20 個：一次查太多，公開的 Overpass 會超時
        part = ks[i:i + 20]
        q = f'[out:json][timeout:180];nwr[aeroway=aerodrome][iata~"^({"|".join(part)})$"];out tags geom;'
        els = fetch(q)
        els_all += els
        if cache:
            os.makedirs(cache, exist_ok=True)
            with open(os.path.join(cache, f"p{part[0]}-{part[-1]}.json"), "w", encoding="utf-8") as f:
                json.dump({"codes": part, "els": els}, f)
        time.sleep(2)
        print(f"{i + len(part)}/{len(ks)}", flush=True)
    for el in els_all:
        tg = el.get("tags") or {}
        code = str(tg.get("iata") or "").strip().upper()
        rs = [simplify(r, 60) for r in rings(el)] if el["type"] != "node" else []
        rs = [r for r in rs if len(r) >= 4]
        if code not in want or not rs:
            continue
        a = sum(area(r) for r in rs)
        if code not in best or a > best[code][0]:
            best[code] = (a, zh_name(tg), str(tg.get("wikidata") or ""), rs)
    wd = wikidata(sorted({v[2] for v in best.values() if not v[1] and v[2]}))
    lines = ["# 機場\t國家\t中文名\t範圍（經度,緯度…；好幾圈用 | 隔開）（© OpenStreetMap 貢獻者，ODbL；中文名缺的用維基數據 CC0；tools/aerodromes.py 產生）"]
    for code in sorted(best):
        _, nm, qid, rs = best[code]
        nm = nm or wd.get(qid, "")
        lines.append(f"{code}\t{want[code]}\t{nm}\t" + "|".join(" ".join(f"{x:.4f},{y:.4f}" for x, y in r) for r in rs))
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"寫好 {len(best)} 個機場，{os.path.getsize(OUT) // 1024} KB")


if __name__ == "__main__":
    main()
