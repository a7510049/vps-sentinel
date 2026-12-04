"""相簿地名稽核：用真實的地名伺服器（Nominatim、Overpass）把常去的景點跑一遍，列出抓錯的。

GitHub 上的 place-audit 每週自動跑一次，也可以手動執行；這台開發機連不到 Overpass 正式伺服器，所以放在 GitHub 上跑。
有抓錯就結束代碼 1（GitHub 會標紅、寄信）；伺服器三分之一以上沒回應也算失敗。
清單只放公開的景點座標，不放住家這類個人地點（專案是公開的）。只用 Python 內建模組。"""
import os
import re
import sys
import time

# 地點、緯度、經度、國家／地區、可以接受的標題、地址要有的字（空字串不檢查）、城市分組要寫的（空字串不檢查）
# 2026-12-03 在對話裡逐一實測過；以後看到抓錯的地方就加進來（tests/test_place_audit.py 會檢查格式）
PLACES = (
    # 還沒在真的伺服器上驗過的排前面（伺服器不穩，常常跑不完；2026-12-04 兩次都沒跑到這幾個）
    ("東京鐵塔", 35.6586, 139.7454, "JP", ("東京鐵塔",), "東京都港區", ""),
    ("北京故宮", 39.9163, 116.3972, "CN", ("故宮", "故宮博物院", "紫禁城"), "北京市", "北京"),
    ("新加坡魚尾獅", 1.28680, 103.85453, "SG", ("魚尾獅公園", "魚尾獅"), "新加坡", ""),
    ("吉隆坡雙子星塔", 3.15785, 101.71165, "MY", ("國油雙峰塔", "雙子塔", "石油雙塔", "雙峰塔"), "吉隆坡", ""),
    ("戰爭遺跡博物館", 10.7795, 106.6921, "VN", ("戰爭遺跡博物館",), "胡志明", "胡志明"),
    ("濱城市場", 10.7725, 106.6980, "VN", ("濱城市場",), "胡志明", "胡志明"),
    ("新山一機場", 10.8133, 106.6625, "VN", ("新山一國際機場",), "", ""),
    ("峴港龍橋", 16.0612, 108.2272, "VN", ("龍橋",), "峴港", ""),
    ("馬尼拉王城", 14.5896, 120.9747, "PH", ("王城", "西班牙王城", "馬尼拉王城"), "馬尼拉", ""),
    ("峇里島海神廟", -8.6212, 115.0868, "ID", ("海神廟", "塔納羅特寺", "海神廟寺"), "", ""),
    ("金邊王宮", 11.5637, 104.9311, "KH", ("金邊王宮", "柬埔寨王宮", "王宮"), "金邊", ""),
    ("台北101", 25.0336, 121.5648, "TW", ("台北101",), "台北市信義區", ""),
    ("中正紀念堂", 25.0347, 121.5218, "TW", ("中正紀念堂",), "台北市中正區", ""),
    ("台北車站", 25.0478, 121.5170, "TW", ("台北車站",), "台北市", ""),
    ("西門町徒步區", 25.0436, 121.5068, "TW", ("西門町商圈", "西門町"), "台北市萬華區", ""),
    ("士林夜市", 25.0880, 121.5241, "TW", ("士林夜市",), "台北市士林區", ""),
    ("象山步道", 25.0275, 121.5762, "TW", ("象山永春崗步道", "象山親山步道", "象山步道"), "台北市信義區", ""),
    ("九份老街", 25.1092, 121.8448, "TW", ("九份老街",), "新北市瑞芳區", ""),
    ("草嶺古道", 24.99112, 121.92415, "TW", ("草嶺古道",), "新北市貢寮區", ""),
    ("砂卡礑步道", 24.17598, 121.62430, "TW", ("砂卡礑步道",), "花蓮縣秀林鄉", ""),
    ("桃園機場登機門", 25.0760, 121.2270, "TW", ("台灣桃園國際機場",), "桃園市大園區", ""),
    ("淺草寺", 35.7148, 139.7967, "JP", ("金龍山 淺草寺", "淺草寺"), "東京都台東區", ""),
    ("清水寺", 34.9948, 135.7851, "JP", ("清水寺",), "京都府京都市東山區", ""),
    ("伏見稻荷", 34.9671, 135.7727, "JP", ("伏見稻荷大社",), "京都府京都市伏見區深草稻荷御前町", ""),
    ("橫濱", 35.4437, 139.6380, "JP", (), "神奈川縣橫濱市", ""),
    ("沖繩那霸", 26.2149, 127.6792, "JP", (), "沖繩縣那霸市", ""),
    ("景福宮", 37.5796, 126.9770, "KR", ("景福宮",), "首爾特別市鍾路區", "首爾"),
    ("首爾明洞", 37.5636, 126.9850, "KR", ("明洞天主教堂", "明洞"), "首爾特別市中區", "首爾"),
    ("尖沙咀", 22.2933, 114.1694, "HK", ("九龍公眾碼頭", "尖沙咀鐘樓"), "香港九龍油尖旺區", ""),
    ("三坊七巷", 26.08481, 119.29214, "CN", ("三坊七巷",), "福建省福州市鼓樓區", "福州"),
    ("曼谷鄭王廟", 13.7437, 100.4888, "TH", ("鄭王廟",), "曼谷", "曼谷"),
    ("普吉芭東", 7.8961, 98.2967, "TH", (), "普吉府", ""),
    ("河內還劍湖", 21.0287, 105.8524, "VN", ("還劍湖",), "河內市", ""),
    ("胡志明梂翁領坊", 10.7630, 106.6911, "VN", (), "胡志明市", "胡志明"),
    ("吳哥窟", 13.4125, 103.8670, "KH", ("吳哥窟",), "暹粒", ""),
    ("巴黎鐵塔", 48.8584, 2.2945, "FR", ("艾菲爾鐵塔", "埃菲爾鐵塔"), "巴黎", ""),
    # 2026-12-04 使用者要求先聚焦亞洲、擴大檢查範圍；第一次稽核後校正：外灘、魚尾獅、雙子星塔的位置改準，海雲台沙灘、擎天樹叢也算對，太平山、大三巴照使用者選的常用名
    ("大阪城", 34.6873, 135.5262, "JP", ("大阪城", "大阪城天守閣", "大阪城公園"), "大阪府大阪市", ""),
    ("道頓堀", 34.6687, 135.5013, "JP", ("道頓堀", "道頓堀川", "戎橋"), "大阪府大阪市", ""),
    ("金閣寺", 35.0394, 135.7292, "JP", ("金閣寺", "鹿苑寺"), "京都府京都市北區", ""),
    ("奈良公園", 34.6851, 135.8430, "JP", ("奈良公園",), "奈良縣奈良市", ""),
    ("嚴島神社", 34.2959, 132.3197, "JP", ("嚴島神社",), "廣島縣廿日市市", ""),
    ("札幌時計台", 43.0626, 141.3536, "JP", ("札幌市時計台", "時計台", "札幌鐘樓"), "北海道札幌市", ""),
    ("美麗海水族館", 26.6943, 127.8779, "JP", ("沖繩美麗海水族館", "美麗海水族館"), "沖繩縣", ""),
    ("南山首爾塔", 37.5512, 126.9882, "KR", ("N首爾塔", "南山首爾塔", "首爾塔", "南山公園"), "首爾特別市", "首爾"),
    ("釜山海雲台", 35.1587, 129.1604, "KR", ("海雲台海水浴場", "海雲台", "海雲台沙灘"), "釜山廣域市", "釜山"),
    ("太平山頂", 22.2759, 114.1455, "HK", ("太平山", "太平山頂", "山頂廣場", "凌霄閣"), "香港", ""),
    ("大三巴", 22.1975, 113.5409, "MO", ("大三巴", "大三巴牌坊"), "澳門", ""),
    ("上海外灘", 31.2380, 121.4890, "CN", ("外灘", "中山東一路"), "上海市", "上海"),
    ("濱海灣花園", 1.2816, 103.8636, "SG", ("濱海灣花園", "擎天樹叢"), "新加坡", ""),
    ("曼谷唐人街", 13.73981, 100.51084, "TH", ("耀華力路", "唐人街"), "曼谷", "曼谷"),
    ("曼谷大皇宮", 13.7500, 100.4913, "TH", ("大皇宮", "曼谷大皇宮"), "曼谷", "曼谷"),
    ("暹羅百麗宮", 13.7462, 100.5347, "TH", ("暹羅百麗宮",), "曼谷", "曼谷"),
    ("ICONSIAM", 13.7265, 100.5100, "TH", ("暹羅天地",), "曼谷", "曼谷"),
    ("素萬那普機場", 13.6900, 100.7501, "TH", ("素萬那普國際機場",), "", ""),
    ("清邁塔佩門", 18.7877, 98.9933, "TH", ("塔佩門",), "清邁", ""),
)

BUDGET = 50 * 60                # 最多跑 50 分鐘（place-audit.yml 上限 60 分鐘，超過會被砍掉、什麼都看不到）

# 亞洲的地名裡不該出現的文字：韓文、泰文、寮文、高棉文、緬甸文、越南文的拼音字母
FOREIGN = re.compile(r"[ᄀ-ᇿ가-힯฀-໿ក-៿က-႟À-ɏḀ-ỿ]")
CJK = re.compile(r"[぀-ヿ一-鿿]")


def text_problems(p, safe, asia):
    """每個地點都要守的規則（不管是哪裡）：回傳有問題的地方"""
    out = []
    for k, label in (("n", "標題"), ("a", "地址"), ("c", "城市")):
        v = str(p.get(k) or "")
        if not v:
            continue
        if asia and (FOREIGN.search(v) or not CJK.search(v)) and not (k == "n" and re.fullmatch(r"[A-Za-z0-9&'.+\- ]+", v)):   # 沒中文名的商場寫英文名（使用者同意）
            out.append(f"{label}混進外文：{v}")
        if v.translate(safe) != v:
            out.append(f"{label}還有簡體字：{v}")
        if "臺" in v:
            out.append(f"{label}寫成「臺」：{v}")
        if re.search(r"[;/]", v):
            out.append(f"{label}有兩種寫法沒拆開：{v}")
        if re.search(r"(.{2,})\1", v):
            out.append(f"{label}有重複：{v}")
    n, a = str(p.get("n") or ""), str(p.get("a") or "")
    if n and a != n and a.endswith(n):
        out.append(f"地址最後一段又寫一次標題：{n}｜{a}")
    if re.search(r"(特別|特别|廣域|广域)$", str(p.get("c") or "")):
        out.append(f"城市名被切壞：{p.get('c')}")
    return out


def check(p, want, addr, city):
    """這個地點有沒有抓對：回傳有問題的地方"""
    out = []
    if want and p.get("n") not in want:
        out.append(f"標題「{p.get('n')}」，應該是「{'／'.join(want)}」")
    if addr and addr not in str(p.get("a") or ""):
        out.append(f"地址「{p.get('a')}」裡沒有「{addr}」")
    if city and p.get("c") != city:
        out.append(f"城市「{p.get('c')}」，應該是「{city}」")
    return out


# 公開的景點伺服器（Overpass）：只拿來看 GitHub 連得到哪幾台；稽核先問程式設定的那台（album.py 的 ALB_OVP），連不到才改用 AUDIT_OVP
OVP_OTHERS = ("https://overpass.private.coffee/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
              "https://maps.mail.ru/osm/tools/overpass/api/interpreter")


def ask(S, url, data=None):
    """問一次：回傳（連得到嗎, 說明）"""
    import json
    import urllib.request
    ua = {"User-Agent": f"vps-sentinel/{S.VERSION} (+https://github.com/a7510049/vps-sentinel)"}
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=ua), timeout=30) as r:
            json.loads(r.read(1 << 20))
        return True, f"連得到（{time.time() - t:.1f} 秒）"
    except Exception as e:  # noqa: BLE001
        return False, f"連不到（{time.time() - t:.1f} 秒，{str(e)[:120]}）"


AUDIT_OVP = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"


def probe(S):
    """先問地名伺服器、景點伺服器連不連得到（GitHub 上跑不出結果時看這裡）。
    程式用的景點伺服器試三次都不行：改用 AUDIT_OVP 稽核（2026-12-04 使用者同意：只有稽核這些公開景點會用它，主機上的照片照舊只問程式用的那台）；
    兩台都不行回傳 False"""
    q = b"data=%5Bout%3Ajson%5D%3Bnode%281%29%3Bout%3B"
    print("地名伺服器：" + ask(S, "https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=25.0336&lon=121.5648&zoom=18")[1])
    for u in OVP_OTHERS:
        print(f"備用景點伺服器 {u.split('/')[2]}：" + ask(S, u, q)[1])
    for n in range(3):
        ok, msg = ask(S, S.ALB_OVP, q)
        print(f"景點伺服器 {S.ALB_OVP.split('/')[2]}（程式用的）：{msg}")
        if ok:
            return True
        if n < 2:
            time.sleep(30)
    for n in range(3):
        ok, msg = ask(S, AUDIT_OVP, q)
        print(f"改用 {AUDIT_OVP.split('/')[2]} 稽核：{msg}")
        if ok:
            S.ALB_OVP = AUDIT_OVP
            return True
        if n < 2:
            time.sleep(30)
    return False


def main():
    sys.stdout.reconfigure(line_buffering=True)            # 一行一行印出來：被中斷也看得到跑到哪
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests"))
    from test_passkey import load_sentinel
    S = load_sentinel()
    for k in ("SENTINEL_ALB_GEO", "SENTINEL_ALB_OVP"):        # 一定要問真的伺服器
        os.environ.pop(k, None)
    S.sec_dump = lambda *a, **k: None                       # 不寫檔
    safe = S.alb_s2t()[1]
    if not probe(S):
        print("\n景點伺服器都連不到，這次沒辦法稽核")
        sys.exit(1)
    bad, quiet, t0 = 0, 0, time.time()
    for i, (name, lat, lon, cc, want, addr, city) in enumerate(PLACES):
        if time.time() - t0 > BUDGET:                       # 時間快到了：剩下的不跑，算沒回應
            quiet += len(PLACES) - i
            print(f"？ 時間到了，剩下 {len(PLACES) - i} 個沒跑")
            break
        p, t = None, time.time()
        for n in range(3):                                  # 伺服器沒回應：等一下再問，最多三次
            S.ALB_PL["d"] = {}
            S.ALB_WXF.clear()
            p = S.alb_place(lat, lon, wait=True)
            if p and not p.get("tmp"):
                break
            if n < 2:
                time.sleep(20 * (n + 1))
        if not p or p.get("tmp"):
            quiet += 1
            print(f"？ {name}：伺服器沒回應（{p and p.get('n')}，{time.time() - t:.0f} 秒）")
            continue
        probs = check(p, want, addr, city) + text_problems(p, safe, cc in S.ALB_ZH_ONLY)
        if p.get("cc") != cc:
            probs.append(f"地區代碼 {p.get('cc')}，應該是 {cc}")
        bad += bool(probs)
        print(f"{'✗' if probs else '✓'} {name}：{p.get('n')}｜{p.get('a')}｜{p.get('c')}（{time.time() - t:.0f} 秒）")
        for x in probs:
            print(f"    {x}")
    print(f"\n{len(PLACES)} 個地點：抓錯 {bad} 個，伺服器沒回應 {quiet} 個")
    if bad or quiet * 3 > len(PLACES):
        sys.exit(1)

if __name__ == "__main__":
    main()
