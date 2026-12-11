"""產生 data/landmarks.tsv：亞洲有名景點的位置、範圍和中文名（相簿照片查景點時，景點伺服器沒回應就用這份，不用連網）

目前收 album.py 的 ALB_ZH_ONLY 那些國家（亞洲）。只收有維基數據編號的（有名的）景點，種類照 album.py 挑景點用的。
來源是 OpenStreetMap（© OpenStreetMap 貢獻者，ODbL 授權），用 Overpass 一國一國、一類一類查；地圖資料沒有中文名的再問維基數據（CC0），
還是沒有就不收（沒中文名的商場留英文名）。伺服器很常沒回應：每一國每一類查好就存在 LM_CACHE 指的資料夾（GitHub Actions 用 cache 留到下次），
這次沒查完的國家，資料檔裡原本那一國的資料照舊留著；重跑會接著抓。
每行一個景點：外框（南,西,北,東）、維基數據編號、國家、名字、種類（鍵=值;…）、形狀
（p 經度,緯度＝一個點；l 經度,緯度 …＝一條線；a 經度,緯度 … | …＝範圍，好幾圈用 | 隔開）。
形狀簡化到每圈最多 MAXP 個點、最多 MAXR 圈（2026-12-07：完整形狀整份 131 MB，超過 GitHub 單檔 100 MB 上限，主機更新也太重）。
只在開發時跑（GitHub Actions 的 landmarks）；主機上查照片完全不連這些網站。只用 Python 內建模組。
"""
import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
from aerodromes import URLS, UA, rings  # noqa: E402
from apmap import simplify  # noqa: E402

OUT = os.path.join(HERE, "data", "landmarks.tsv")
CCS = "TW HK MO JP KR SG VN TH MY KH PH ID LA MM BN TL MN NP LK MV BD BT IN CN".split()   # 台灣人常去的先抓
GROUPS = (                                                    # 一次查一類，查詢輕一點伺服器比較不會逾時
    ('tourism~"^(attraction|museum|gallery|viewpoint|theme_park|zoo|aquarium|yes)$"',),
    ('historic~"^(monument|castle|temple|shrine|palace|ruins|archaeological_site|fort|city_gate|lighthouse|tower|manor|bridge|church|building|heritage|yes)$"',),
    ('amenity~"^(place_of_worship|university|theatre|arts_centre|concert_hall|exhibition_centre|planetarium|marketplace|ferry_terminal)$"',),
    ('leisure~"^(park|garden|nature_reserve|stadium|water_park|marina)$"', 'boundary~"^(national_park|protected_area)$"'),
    ('natural~"^(peak|volcano|waterfall|beach|bay|cape|glacier|hot_spring|cave_entrance|cliff|island|islet|valley)$"',),
    ('man_made~"^(lighthouse|tower|bridge|observatory|pier)$"', 'shop~"^(mall|department_store)$"', 'landuse~"^(commercial|retail)$"'),
    ('railway~"^(station|halt)$"', 'place~"^(quarter|neighbourhood|square)$"'),
    ("building",),
)
KEYS = ("tourism", "historic", "amenity", "leisure", "boundary", "natural", "man_made", "shop", "landuse", "railway", "place", "building")
ZH = re.compile(r"[一-鿿]")
ZH_KEYS = ("name:zh-TW", "name:zh-Hant", "name:zh-HK", "name:zh", "name:zh-Hans", "name:zh-CN")
CJK_NAME = {"TW", "HK", "MO", "CN", "JP"}                    # 這些地方 name 本身就是漢字（日本的假名到程式裡再處理）
CACHE = os.environ.get("LM_CACHE") or ""
MAXP, MAXR = 32, 3                                            # 每圈最多幾個點、最多幾圈（群島只留最大的幾個島）
BUDGET = float(os.environ.get("LM_MINUTES") or 300) * 60


def fetch(q):
    for i in range(4):
        for u in URLS:
            try:
                req = urllib.request.Request(u, data=urllib.parse.urlencode({"data": q}).encode(), headers=UA)
                with urllib.request.urlopen(req, timeout=330) as r:
                    j = json.load(r)
                if "error" in str(j.get("remark") or "").lower():
                    raise ValueError(j["remark"][:120])
                return j["elements"]
            except Exception as e:  # noqa: BLE001
                print("  重試", u.split("/")[2], str(e)[:100], flush=True)
        time.sleep(20 * (i + 1))
    return None


def cache_path(name):
    return CACHE and os.path.join(CACHE, name)


def load_cache(name):
    fn = cache_path(name)
    if fn and os.path.exists(fn):
        with open(fn, encoding="utf-8") as f:
            return json.load(f)
    return None


def save_cache(name, data):
    fn = cache_path(name)
    if fn:
        os.makedirs(CACHE, exist_ok=True)
        with open(fn, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)


def size_m(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    c = math.cos(math.radians(sum(ys) / len(ys)))
    return math.hypot(max(ys) - min(ys), (max(xs) - min(xs)) * c) * 111195


def thin(pts, tol):
    """簡化到 MAXP 個點以內：點太多就把容許誤差加倍再簡化"""
    out = simplify(pts, tol)
    while len(out) > MAXP:
        tol *= 2
        out = simplify(pts, tol)
    return out


def shape(el):
    """（種類字母, [[(經度, 緯度), …], …]）；拿不到形狀回 None"""
    if el["type"] == "node":
        return ("p", [[(el["lon"], el["lat"])]]) if "lon" in el else None
    rs = rings(el)
    if rs:
        rs = sorted(rs, key=size_m, reverse=True)[:MAXR]
        tol = 8 if size_m(rs[0]) < 1000 else 25
        rs = [thin(r, tol) for r in rs]
        return "a", [r for r in rs if len(r) >= 4]
    if el["type"] == "way":                                   # 沒圍起來（橋、步道、長條的景點）：一條線
        g = [(p["lon"], p["lat"]) for p in el.get("geometry") or [] if p]
        if len(g) >= 2:
            return "l", [thin(g, 8)]
    if el.get("bounds"):                                      # 關係組不成範圍：只記中心點
        b = el["bounds"]
        return "p", [[((b["minlon"] + b["maxlon"]) / 2, (b["minlat"] + b["maxlat"]) / 2)]]
    return None


def zh_name(tg, cc):
    v = next((str(tg[k]).split(";")[0].strip() for k in ZH_KEYS if ZH.search(str(tg.get(k) or ""))), "")
    if not v and cc in CJK_NAME and ZH.search(str(tg.get("name") or "")):
        v = str(tg["name"]).split(";")[0].strip()
    return v


def wikidata(qids):
    """維基數據的中文名（台灣 → 繁體 → 香港 → 中文 → 簡體），問過的記在快取"""
    done = load_cache("wd.json") or {}
    todo = [q for q in dict.fromkeys(qids) if q not in done and re.fullmatch(r"Q\d+", q)]
    print(f"維基數據：要問 {len(todo)} 個", flush=True)
    for i in range(0, len(todo), 50):
        q = urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(todo[i:i + 50]), "props": "labels",
                                    "languages": "zh-tw|zh-hant|zh-hk|zh|zh-cn|zh-hans", "format": "json"})
        ents = None
        for n in range(5):
            try:
                with urllib.request.urlopen(urllib.request.Request("https://www.wikidata.org/w/api.php?" + q, headers=UA), timeout=60) as r:
                    ents = json.load(r).get("entities") or {}
                break
            except Exception as e:  # noqa: BLE001
                print("  維基數據重試", str(e)[:100], flush=True)
                time.sleep(15 * (n + 1))
        if ents is None:
            continue
        for qid in todo[i:i + 50]:
            lb = (ents.get(qid) or {}).get("labels") or {}
            done[qid] = next((lb[k]["value"] for k in ("zh-tw", "zh-hant", "zh-hk", "zh", "zh-cn", "zh-hans") if k in lb and ZH.search(lb[k]["value"])), "")
        if i % 1000 == 0:
            save_cache("wd.json", done)
        time.sleep(1)
    save_cache("wd.json", done)
    return done


def mall_en(tg):
    if str(tg.get("shop") or "") not in ("mall", "department_store"):
        return ""
    for k in ("name:en", "name"):
        v = str(tg.get(k) or "").strip()
        if re.search(r"[A-Za-z]{3}", v):
            return v
    return ""


def old_rows():
    """資料檔裡原本的資料：國家 → [行]（這次沒查完的國家照舊留著）"""
    out = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            for line in f:
                x = line.rstrip("\n").split("\t")
                if not line.startswith("#") and len(x) >= 6:
                    out.setdefault(x[2], []).append(line.rstrip("\n"))
    return out


def rows_of(cc, els, wd):
    out, seen = [], set()
    for el in els:
        tg = el.get("tags") or {}
        qid = str(tg.get("wikidata") or "").split(";")[0].strip()
        if not re.fullmatch(r"Q\d+", qid) or (el["type"], el["id"]) in seen:
            continue
        seen.add((el["type"], el["id"]))
        nm = zh_name(tg, cc) or wd.get(qid, "") or mall_en(tg)
        if cc == "JP" and not nm:
            nm = str(tg.get("name") or "").strip()            # 日本只有假名的：程式裡問不到中文才用
        sh = shape(el)
        if not nm or not sh or not sh[1]:
            continue
        kind = ";".join(f"{k}={tg[k]}" for k in KEYS if tg.get(k))
        geo = " | ".join(" ".join(f"{x:.5f},{y:.5f}" for x, y in r) for r in sh[1])
        pts = [p for r in sh[1] for p in r]
        box = f"{min(p[1] for p in pts):.5f},{min(p[0] for p in pts):.5f},{max(p[1] for p in pts):.5f},{max(p[0] for p in pts):.5f}"
        nm = re.sub(r"[\t\n]", " ", nm)[:60]
        out.append(f"{box}\t{qid}\t{cc}\t{nm}\t{kind}\t{sh[0]} {geo}")   # 一個景點只寫一行（以前跨幾格就重複幾行）
    return out


def main():
    t0, got, els_of = time.time(), {}, {}
    for cc in CCS:
        els, ok = [], True
        for gi, grp in enumerate(GROUPS):
            name = f"{cc}-{gi}.json"
            part = load_cache(name)
            if part is None:
                if time.time() - t0 > BUDGET:
                    ok = False
                    break
                body = "".join(f"nwr[{k}][wikidata](area.a);" for k in grp)
                part = fetch(f'[out:json][timeout:300];area["ISO3166-1"="{cc}"]->.a;({body});out geom;')
                if part is None and len(grp) > 1:                # 大國一次查一類還是太重：拆成一種一種查
                    part = []
                    for ki, k in enumerate(grp):
                        sub = load_cache(f"{cc}-{gi}-{ki}.json")
                        if sub is None:
                            sub = fetch(f'[out:json][timeout:300];area["ISO3166-1"="{cc}"]->.a;(nwr[{k}][wikidata](area.a););out geom;')
                            if sub is None:
                                part = None
                                break
                            sub = [{x: e[x] for x in ("type", "id", "tags", "lat", "lon", "geometry", "members", "bounds") if x in e} for e in sub]
                            save_cache(f"{cc}-{gi}-{ki}.json", sub)
                            time.sleep(3)
                        part += sub
                if part is None:
                    print(f"{cc} 第 {gi + 1} 類：伺服器沒回應，下次再抓", flush=True)
                    ok = False
                    continue
                part = [{k: e[k] for k in ("type", "id", "tags", "lat", "lon", "geometry", "members", "bounds") if k in e} for e in part]
                save_cache(name, part)
                time.sleep(3)
            els += part
        print(f"{cc}：{'抓完' if ok else '還沒抓完'}，{len(els)} 筆", flush=True)
        if ok:
            els_of[cc] = els
    need = [str((e.get("tags") or {}).get("wikidata") or "") for cc, els in els_of.items() for e in els
            if not zh_name(e.get("tags") or {}, cc)]
    wd = wikidata(need)
    old = {cc: rs for cc, rs in old_rows().items() if rs and rs[0].split("\t")[0].count(",") == 3}   # 舊格式（一度一格）的不留
    for cc in CCS:
        if cc in els_of:
            got[cc] = rows_of(cc, els_of[cc], wd)
        elif cc in old:
            got[cc] = old[cc]
    lines = [r for cc in got for r in got[cc]]
    lines.sort(key=lambda r: (tuple(float(v) for v in r.split("\t")[0].split(",")), r))
    hdr = ("# 外框（南,西,北,東）\t維基數據編號\t國家\t名字\t種類\t形狀（p 點、l 線、a 範圍；經度,緯度）"
           f"（亞洲有名景點，目前有：{' '.join(cc for cc in CCS if cc in got)}；© OpenStreetMap 貢獻者，ODbL；中文名缺的用維基數據 CC0；tools/landmarks.py 產生）")
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join([hdr] + lines) + "\n")
    print(f"寫好 {len(lines)} 行，{os.path.getsize(OUT) // 1024} KB；有資料的國家：{' '.join(cc for cc in CCS if cc in got)}；"
          f"這次沒抓完：{' '.join(cc for cc in CCS if cc not in els_of)}")


if __name__ == "__main__":
    main()
