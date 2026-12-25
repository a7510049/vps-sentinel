"""相簿每天那一句話（web/album.js 的 daySum）：搭飛機的那段不算「走了／移動了」幾公里、要寫「飛到」。
把 album.js 裡用到的幾個函式拿出來用 node 跑（沒有 node 就跳過）。只用 Python 內建模組。"""
import json
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def grab(src, head):
    """從 head 開始，抓到大括號對完為止的那一段"""
    i = src.index(head)
    j, n = src.index("{", i), 0
    for k in range(j, len(src)):
        n += {"{": 1, "}": -1}.get(src[k], 0)
        if n == 0:
            return src[i:k + 1]
    raise ValueError(head)


def i18n(src):
    """相簿的多國語言 TX()、TXC()、capFirst：照繁體中文跑（原文照樣回傳），抓 album.js 裡真的那份"""
    return "\n".join([
        'let LANG = "zh-Hant", TR = null, PLR = null; const TXR = new Map(), LOC = () => "zh-TW";',
        re.search(r"const TX = \(s, v\) => \{.*?\n\};\n", src, re.S).group(0),
        re.search(r"const TXC = s => \{.*?\n\};\n", src, re.S).group(0),
        re.search(r"^const capFirst = .*$", src, re.M).group(0), ""])


@unittest.skipUnless(shutil.which("node"), "沒有 node")
class DaySum(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        cls.js = "\n".join([
            i18n(src),
            re.search(r"const WD = .*\n", src).group(0),
            grab(src, "function pd(s)"),
            grab(src, "function gdist(a, b)"),
            re.search(r"const FLY_ONLY = .*\n", src).group(0),
            re.search(r"const THE_CC = .*\n", src).group(0),
            re.search(r"const sumWrap = .*\n", src).group(0),
            grab(src, "function daySum(k, list)"),
            "const esc = s => s;",
        ])

    def say(self, rows, city=None, lang=None):
        """rows：(時間, 地點名稱, 緯度, 經度[, 國家[, 在機場裡]])；city：地點名稱 → 城市；lang：用哪個語言檔"""
        city = city or {}
        ph = [{"x": {"dt": f"2026:04:18 {r[0]}:00"}, "p": {"n": r[1], "cc": r[4] if len(r) > 4 else "TW", **({"ap": 1} if len(r) > 5 else {}),
                                                         **({"c": city[r[1]]} if r[1] in city else {})},
               "g": [r[2], r[3]]} for r in rows]
        tr = ""
        if lang:
            with open(os.path.join(ROOT, "web", "i18n", f"album-{lang}.json"), encoding="utf-8") as f:
                tr = f'\nLANG = "{lang}"; PLR = new Intl.PluralRules(LANG); TR = {f.read()};'
        code = self.js + tr + f"\nconst PH = {json.dumps(ph, ensure_ascii=False)};\nprocess.stdout.write(daySum('20260418'));"
        return subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout

    def test_flight(self):
        """早上在桃園機場、飛到胡志明、下午在市區走走：寫「飛到」，公里數只算走路的（2026-12-03 使用者回報「移動了 2217 公里」很好笑）"""
        rows = [("07:10", "台灣桃園國際機場", 25.0777, 121.2328, "TW", 1), ("07:40", "台灣桃園國際機場", 25.0760, 121.2270, "TW", 1),
                ("12:30", "胡志明", 10.7630, 106.6911, "VN"), ("13:10", "胡志明", 10.7700, 106.6950, "VN"),
                ("15:00", "濱城市場", 10.7725, 106.6980, "VN"), ("16:20", "濱城市場", 10.7760, 106.7010, "VN")]
        s = self.say(rows)
        self.assertIn("早上在台灣桃園國際機場，中午飛到胡志明", s)
        self.assertNotIn("移動了", s)
        self.assertRegex(s, r"走了 [\d.]+ 公里$")

    def test_flight_no_airport_photo(self):
        """台灣出國只能搭飛機：沒拍到機場也寫「飛到」"""
        rows = [("08:00", "台北車站", 25.0478, 121.5170, "TW"), ("08:30", "台北車站", 25.0480, 121.5172, "TW"),
                ("15:00", "淺草寺", 35.7148, 139.7967, "JP"), ("16:00", "淺草寺", 35.7150, 139.7970, "JP")]
        self.assertIn("早上在台北車站，下午飛到淺草寺", self.say(rows))

    def test_airport_domestic(self):
        """國內線：拍到機場（出發或降落那邊）就寫「飛到」"""
        rows = [("08:00", "北京首都國際機場", 40.0799, 116.6031, "CN", 1), ("08:20", "北京首都國際機場", 40.0801, 116.6035, "CN", 1),
                ("13:00", "西湖", 30.2460, 120.1500, "CN"), ("14:00", "西湖", 30.2470, 120.1510, "CN")]
        self.assertIn("早上在北京首都國際機場，中午飛到西湖", self.say(rows))

    def test_rail(self):
        """大陸高鐵、日本新幹線一天跑上千公里：沒拍到機場就寫「到」，不寫「飛到」，也不算進走了幾公里（2026-12-03 使用者說高鐵搭過去總不能寫飛）"""
        rows = [("08:00", "北京南站", 39.8652, 116.3786, "CN"), ("08:30", "北京南站", 39.8655, 116.3790, "CN"),
                ("15:00", "外灘", 31.2400, 121.4900, "CN"), ("16:00", "外灘", 31.2420, 121.4910, "CN")]
        s = self.say(rows)
        self.assertIn("早上在北京南站，下午到外灘", s)
        self.assertNotIn("飛", s)
        self.assertNotIn("公里", s)                                                    # 高鐵那段不算走路
        rows = [("08:00", "東京車站", 35.6812, 139.7671, "JP"), ("08:20", "東京車站", 35.6815, 139.7675, "JP"),
                ("13:00", "原爆圓頂館", 34.3955, 132.4536, "JP"), ("14:00", "原爆圓頂館", 34.3960, 132.4540, "JP")]
        self.assertNotIn("飛", self.say(rows))

    def test_walk(self):
        """沒搭飛機：照舊寫「到」和走了幾公里"""
        rows = [("09:00", "中正紀念堂", 25.0347, 121.5218), ("09:30", "中正紀念堂", 25.0350, 121.5220),
                ("15:00", "台北101", 25.0336, 121.5648), ("16:00", "台北101", 25.0340, 121.5650)]
        self.assertEqual(self.say(rows), "早上在中正紀念堂，下午到台北101，走了 4.4 公里")

    def test_other_languages(self):
        """其他語言（2026-12-25）：「到」「飛到」是人已經在那裡拍照，英文不能寫成 heading to（還在路上）；英文的菲律賓、美國前面要有 the；泰文晚上是 ค่ำ 不是傍晚的 เย็น"""
        rows = [("08:00", "{0}", 14.5086, 121.0194, "PH", 1), ("08:30", "{0}", 14.5090, 121.0200, "PH", 1),
                ("19:00", "{1}", 40.6413, -73.7781, "US"), ("20:00", "{1}", 40.6416, -73.7785, "US")]
        for lang, a, b, want in (("en", "Philippines", "United States", "Morning in the Philippines, flew to the United States in the evening"),
                                 ("ja", "フィリピン", "アメリカ合衆国", "朝はフィリピン、夜の便でアメリカ合衆国へ"),
                                 ("ko", "필리핀", "미국", "아침엔 필리핀, 저녁 비행기로 미국 도착"),
                                 ("th", "ฟิลิปปินส์", "สหรัฐอเมริกา", "เช้าที่ฟิลิปปินส์ ค่ำบินไปสหรัฐอเมริกา"),
                                 ("vi", "Philippines", "Hoa Kỳ", "Sáng ở Philippines, tối bay đến Hoa Kỳ")):
            with self.subTest(lang=lang):
                self.assertEqual(self.say([(r[0], r[1].format(a, b), *r[2:]) for r in rows], lang=lang), want)
        self.assertIn("arrived in Japan in the afternoon", self.say([
            ("08:00", "South Korea", 35.1, 129.0, "KR"), ("08:30", "South Korea", 35.1, 129.001, "KR"),
            ("15:00", "Japan", 34.3, 129.3, "JP"), ("16:00", "Japan", 34.3, 129.301, "JP")], lang="en"))

    def test_drive(self):
        """開車、坐車一天跑一兩百公里：照舊寫「移動了」"""
        rows = [("08:00", "台北車站", 25.0478, 121.5170), ("09:30", "宜蘭", 24.75, 121.75), ("10:30", "宜蘭", 24.76, 121.76),
                ("15:00", "花蓮", 23.99, 121.60), ("16:00", "花蓮", 23.98, 121.61)]
        s = self.say(rows)
        self.assertIn("移動了", s)
        self.assertNotIn("飛到", s)


    def test_same_city(self):
        """一整天都在胡志明、沒認出景點：不寫「早上在胡志明，中午到胡志明市，晚上到胡志明」，只寫幾公里（2026-12-03 使用者回報）"""
        c = {"胡志明": "胡志明", "胡志明市": "胡志明"}
        rows = [("08:00", "胡志明", 10.7630, 106.6911, "VN"), ("08:40", "胡志明", 10.7660, 106.6930, "VN"),
                ("12:00", "胡志明市", 10.7700, 106.6950, "VN"), ("12:50", "胡志明市", 10.7725, 106.6980, "VN"),
                ("19:00", "胡志明", 10.7760, 106.7010, "VN"), ("19:30", "胡志明", 10.7790, 106.7030, "VN")]
        self.assertRegex(self.say(rows, c), r"^走了 [\d.]+ 公里$")
        rows[2:4] = [("12:00", "戰爭遺跡博物館", 10.7795, 106.6921, "VN"), ("12:50", "戰爭遺跡博物館", 10.7796, 106.6922, "VN")]
        s = self.say(rows, {**c, "戰爭遺跡博物館": "胡志明"})
        self.assertTrue(s.startswith("早上在胡志明，中午到戰爭遺跡博物館，"), s)
        self.assertNotIn("晚上到胡志明", s)

    def test_flight_city(self):
        """飛到另一個城市、只認得城市名：還是要寫「飛到胡志明」"""
        rows = [("07:10", "台灣桃園國際機場", 25.0777, 121.2328, "TW", 1), ("07:40", "台灣桃園國際機場", 25.0760, 121.2270, "TW", 1),
                ("12:30", "胡志明", 10.7630, 106.6911, "VN"), ("13:10", "胡志明", 10.7700, 106.6950, "VN")]
        self.assertIn("中午飛到胡志明", self.say(rows, {"台灣桃園國際機場": "桃園", "胡志明": "胡志明"}))

    def test_taxi(self):
        """市區坐計程車：兩張之間比走路快，寫「移動了」不寫「走了」（2026-12-03 使用者說一天走 20 公里不合理）"""
        rows = [("09:00", "濱城市場", 10.7725, 106.6980, "VN"), ("09:20", "濱城市場", 10.7727, 106.6982, "VN"),
                ("10:00", "胡志明", 10.8500, 106.7700, "VN"), ("10:30", "胡志明", 10.8505, 106.7705, "VN")]
        self.assertRegex(self.say(rows), r"移動了 [\d.]+ 公里$")

    def test_trip_header(self):
        """旅程標題「走了約幾公里」：胡志明飛曼谷那段不算（2026-12-03 使用者回報「走了約 849 公里」）"""
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
            fn = i18n(src) + grab(src, "function route(el, pts, W, H)")
        pts = [[10.7630, 106.6911], [10.7725, 106.6980], [13.6900, 100.7501], [13.7437, 100.4888]]
        code = (fn + "\nconst kmEl = {textContent: ''}, $ = q => q === '[data-km]' ? kmEl : null, el = {parentNode: {querySelectorAll: () => []}};"
                f"\nroute(el, {json.dumps([{'x': 0, 'y': 0, 'g': g} for g in pts])}, 300, 300); process.stdout.write(kmEl.textContent);")
        s = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout
        self.assertEqual(s, "移動了約 30.1 公里")                                    # 市區走走＋機場坐車到市區，飛機那段 750 公里不算


    def test_trip_days(self):
        """旅程地圖泡泡下的「第幾天」：胡志明待了三天要寫「第 1–3 天」，不能只寫最後一天（2026-12-03 使用者回報胡志明只寫「第 3 天」）"""
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        js = "\n".join([i18n(src), grab(src, "function route(el, pts, W, H)"), "let DAYN = null;", grab(src, "function dayNum(k)")])
        rows = [("20260419", 50, [10.7630, 106.6911]), ("20260420", 50, [10.7700, 106.6950]), ("20260421", 50, [10.7725, 106.6980]),
                ("20260422", 200, [13.7437, 100.4888]), ("20260423", 200, [13.7450, 100.4900]), ("20260425", 200, [13.6900, 100.7501])]
        ph = [{"x": {"dt": f"{d[:4]}:{d[4:6]}:{d[6:]} 10:00:00"}} for d, _, _ in rows]
        pts = [{"x": x, "y": x, "g": g, "i": i, "d": {"k": d}} for i, (d, x, g) in enumerate(rows)]
        code = js + f"""
const PH = {json.dumps(ph)}, ALL = PH, esc = s => s, fday = d => d.k, $ = () => null, I = () => "";
const pd = s => {{ const k = s.slice(0, 10).replace(/:/g, ""); return {{k}}; }};
const bub = [{{dataset: {{cl: "0,1,2"}}, style: {{left: "50px", top: "50px"}}}}, {{dataset: {{cl: "3,4,5"}}, style: {{left: "200px", top: "200px"}}}}];
let out = "";
const el = {{parentNode: {{querySelectorAll: () => []}}, querySelectorAll: q => q === ".mk" ? bub : [], insertAdjacentHTML: (w, h) => {{ out = h; throw 0; }}}};
try {{ route(el, {json.dumps(pts)}, 300, 300); }} catch (e) {{ if (e !== 0) throw e; }}
process.stdout.write([...out.matchAll(/class="dayn[^>]*>([^<]*)</g)].map(m => m[1]).join("|"));"""
        s = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout
        self.assertEqual(s, "第 1–3 天|第 4、5、7 天")



class DayHeader(unittest.TestCase):
    def test_refresh_target(self):
        """地名在背景查到後更新每天標題：只能改地點那一行，不能抓「第一個 span」（那是天氣的溫度，2026-12-03 使用者回報天氣旁邊又寫一次地名）"""
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        i = src.index('document.querySelectorAll(".dh[data-day]").forEach(h =>')
        body = src[i:src.index("});", i)]
        self.assertNotIn('h.querySelector("span")', body)
        self.assertIn(":scope > span", body)

if __name__ == "__main__":
    unittest.main()
