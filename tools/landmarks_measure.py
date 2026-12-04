"""暫時的量測工具（量完就刪）：如果把亞洲有名景點的範圍內建進程式，檔案會多大

照 album.py 挑景點用的種類，只收有維基數據編號的（有名的），一國一國問 Overpass，
範圍簡化後估算寫成 TSV 的大小；很小的範圍（30 公尺內）只記中心點。只印數字，不產生資料檔。
"""
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
from aerodromes import URLS, UA, rings  # noqa: E402
from apmap import simplify  # noqa: E402

CCS = "TW HK MO JP KR SG VN TH MY KH PH ID LA MM BN TL MN NP LK MV BD BT IN CN".split()
KINDS = ('tourism~"^(attraction|museum|gallery|viewpoint|theme_park|zoo|aquarium|yes)$"',
         'historic~"^(monument|castle|temple|shrine|palace|ruins|archaeological_site|fort|city_gate|manor|church|building|heritage|yes)$"',
         'amenity~"^(place_of_worship|university|theatre|arts_centre|concert_hall|exhibition_centre|marketplace|ferry_terminal)$"',
         'leisure~"^(park|garden|nature_reserve|stadium|water_park|marina)$"', 'man_made~"^(lighthouse|tower|bridge|observatory|pier)$"',
         'natural~"^(peak|volcano|waterfall|beach|bay|cape|hot_spring|cave_entrance|cliff|island|islet|valley)$"',
         'shop~"^(mall|department_store)$"', 'landuse~"^(commercial|retail)$"', 'place~"^(quarter|neighbourhood|square)$"',
         'railway~"^(station|halt)$"', 'boundary~"^(national_park|protected_area)$"', "building")


def fetch(q):
    for i in range(6):
        for u in URLS:
            try:
                req = urllib.request.Request(u, data=urllib.parse.urlencode({"data": q}).encode(), headers=UA)
                with urllib.request.urlopen(req, timeout=400) as r:
                    j = json.load(r)
                if "error" in str(j.get("remark") or "").lower():
                    raise ValueError(j["remark"][:120])
                return j["elements"]
            except Exception as e:  # noqa: BLE001
                print("  重試", u.split("/")[2], str(e)[:100], flush=True)
        time.sleep(20 * (i + 1))
    return None


def size_m(r):
    xs, ys = [p[0] for p in r], [p[1] for p in r]
    c = math.cos(math.radians(sum(ys) / len(ys)))
    return math.hypot(max(ys) - min(ys), (max(xs) - min(xs)) * c) * 111195


def main():
    tot = {"筆": 0, "點": 0, "範圍": 0, "大範圍": 0, "位元組": 0, "沒中文": 0}
    t0 = time.time()
    for cc in CCS:
        if time.time() - t0 > 100 * 60:
            print(cc, "時間到了，沒量", flush=True)
            continue
        body = "".join(f"nwr[{k}][wikidata](area.a);" for k in KINDS)
        els = fetch(f'[out:json][timeout:360];area["ISO3166-1"="{cc}"]->.a;({body});out tags geom;')
        if els is None:
            print(cc, "伺服器沒回應，沒量", flush=True)
            continue
        n = {"筆": 0, "點": 0, "範圍": 0, "大範圍": 0, "位元組": 0, "沒中文": 0}
        for el in els:
            tg = el.get("tags") or {}
            if not tg.get("name"):
                continue
            n["筆"] += 1
            if not any(k.startswith("name:zh") for k in tg):
                n["沒中文"] += 1
            rs = [simplify(r, 15) for r in rings(el)] if el["type"] != "node" else []
            rs = [r for r in rs if len(r) >= 4]
            if not rs or max(size_m(r) for r in rs) < 30:
                n["點"] += 1
                n["位元組"] += 60
                continue
            n["範圍"] += 1
            if max(size_m(r) for r in rs) > 3000:
                n["大範圍"] += 1
            n["位元組"] += 60 + sum(len(r) for r in rs) * 18
        for k in tot:
            tot[k] += n[k]
        print(f"{cc}：{n['筆']} 個（點 {n['點']}、範圍 {n['範圍']}，其中超過 3 公里 {n['大範圍']}；地圖資料沒中文名 {n['沒中文']}）約 {n['位元組'] // 1024} KB", flush=True)
        time.sleep(3)
    print(f"合計：{tot['筆']} 個（點 {tot['點']}、範圍 {tot['範圍']}，超過 3 公里 {tot['大範圍']}；沒中文名 {tot['沒中文']}）約 {tot['位元組'] // 1024} KB", flush=True)


if __name__ == "__main__":
    main()
