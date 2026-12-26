"""機場起降：用假的飛機資料來源，確認看板會分成抵達、出發、地面，機場也找得到。"""
import gzip
import json
import os
import threading
import hashlib
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TPE = (25.0777, 121.2330)
AC = [
    # 從東京來、正在下降（在機場西南邊，朝東北飛）
    {"hex": "899001", "flight": "EVA2196 ", "r": "B-16781", "t": "B77W", "alt_baro": 3000, "gs": 160, "track": 53,
     "baro_rate": -800, "lat": TPE[0] - .08, "lon": TPE[1] - .1, "seen": 1},
    # 剛起飛（往東北飛遠）
    {"hex": "899002", "flight": "CAL101  ", "r": "B-18918", "t": "A359", "alt_baro": 4000, "gs": 200, "track": 53,
     "baro_rate": 2000, "lat": TPE[0] + .05, "lon": TPE[1] + .06, "seen": 1},
    # 在地面滑行
    {"hex": "899003", "flight": "UIA831  ", "r": "B-17881", "t": "A321", "alt_baro": "ground", "gs": 12, "track": 140,
     "lat": TPE[0] + .005, "lon": TPE[1], "seen": 1},
    # 緊急狀況
    {"hex": "899004", "flight": "CES2017 ", "r": "B-1234", "t": "A21N", "alt_baro": 2500, "gs": 150, "track": 53,
     "baro_rate": -700, "squawk": "7700", "lat": TPE[0] - .05, "lon": TPE[1] - .06, "seen": 1},
    # 聯邦快遞的貨機，不列出來
    {"hex": "899006", "flight": "FDX5300 ", "t": "B77L", "alt_baro": 2800, "gs": 150, "track": 53,
     "baro_rate": -700, "lat": TPE[0] - .06, "lon": TPE[1] - .07, "seen": 1},
    # 機場的地勤車（呼號剛好像盧森堡貨運 CV），不是飛機
    {"hex": "899337", "flight": "CV04    ", "r": "GND", "t": "GND", "alt_baro": "ground", "gs": 15, "track": 321,
     "lat": TPE[0] - .002, "lon": TPE[1] + .001, "seen": 1},
    {"hex": "899338", "flight": "FOLLOW1 ", "category": "C1", "alt_baro": "ground", "gs": 20, "track": 10,
     "lat": TPE[0] + .002, "lon": TPE[1] - .001, "seen": 1},
    # 從松山剛起飛（就在松山上空往東南爬升），不能算成桃園的
    {"hex": "899005", "flight": "EVA261  ", "alt_baro": 3200, "gs": 170, "track": 147, "baro_rate": 1500,
     "lat": 25.050, "lon": 121.570, "seen": 1},
]
# OpenSky：高雄附近愛好者收不到的，正要降落小港（在機場西邊往東飛、下降中）
SKY = [["8990b5", "EVA850  ", "Taiwan", 0, 0, 120.2387, 22.5805, 502.92, False, 99.85, 91.77, -3.9, None, 586.74, None, False, 0],
       ["780abe", "", "China", 0, 0, 120.341, 22.5733, None, True, 1.54, 115.31, None, None, None, None, False, 0]]


def tw(t):
    """時間戳 → 台灣時間的日期、時刻"""
    x = time.gmtime(t + 8 * 3600)
    return time.strftime("%Y/%m/%d", x), time.strftime("%H:%M:00", x)


def tpe_txt():
    now = time.time()
    rows = []
    for io, al, alz, num, gate, t, pc, en, zh, st in [
        ("A", "BR", "長榮航空", "2196", " C8", now + 600, "NRT", "Tokyo", "東京", "準時ON TIME"),
        ("A", "NH", "全日空", "5800", " C8", now + 600, "NRT", "Tokyo", "東京", "準時ON TIME"),     # 共掛
        ("A", "MM", "樂桃航空", " 621", " B9", now + 600, "NRT", "Tokyo", "東京", "準時ON TIME"),    # 同時間同地點、不同登機門：別家的另一班
        ("D", "CI", "中華航空", "  27", " A5", now + 1800, "HKG", "Hong Kong", "香港", "登機BOARDING"),
        ("D", "IT", "台灣虎航", " 200", " D1", now - 3 * 3600, "OKA", "Okinawa", "沖繩", "出發DEPARTED"),   # 太早了
        ("D", "B7", "立榮航空", " 831", " D3", now + 900, "KIX", "Osaka", "大阪", "準時ON TIME"),        # 在地面滑行的那班
        ("A", "MU", "東方航空", "2017", " B6", now + 300, "PVG", "Shanghai", "上海", "準時ON TIME"),
        ("D", "EK", "阿聯酋航空", " 367", " D6", now + 2400, "DXB", "Dubai", "杜拜(DXB)", "準時ON TIME"),   # 地名後面多了代碼
        ("A", "CI", "中華航空", "5225", "D5R", now + 600, "ANC", "Anchorage", "安克拉治", "準時ON TIME"),  # 貨機
    ]:
        d, h = tw(t)
        rows.append(f"2,{io},{al},{alz:20},{num},{gate},{d},{h},{d},{h},{pc},{en},{zh},{st:20},B777-300ER,,,,06 ,    ")
    return "\r\n".join(rows).encode("big5hkscs")


def khh_json(io):
    t = time.time() + 900
    d, h = tw(t)
    if io == "arr":
        return [{"FDATE": d, "STA": f"{d.replace('/', '-')} {h}", "ATA": "", "arrtime": "", "airLineIATA": "BR", "airLineNum": "BR850",
                 "CodeShare": "", "DepartureAirportIATA": "HKG", "airPlaneType": "333", "Bay": "", "statusarr": 1, "notearr": ""},
                {"FDATE": d, "STA": f"{d.replace('/', '-')} {h}", "ATA": "", "arrtime": "", "airLineIATA": "CI", "airLineNum": "CI840",
                 "CodeShare": "PG4905;AE5320", "DepartureAirportIATA": "BKK", "airPlaneType": "32Q", "Bay": "", "statusarr": 1, "notearr": ""}]
    return [{"FDATE": d, "STD": f"{d.replace('/', '-')} {h}", "ATD": "", "deptime": "", "airLineIATA": "UO", "airLineNum": "UO135",
             "CodeShare": "", "ArrivalAirportIATA": "HKG", "airPlaneType": "320", "Bay": "", "statusdep": 3, "notedep": ""}]


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, obj, code=200, hd=None):
        b = json.dumps(obj).encode()
        self.send_response(code)
        for k, v in (hd or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/tpe":
            b = tpe_txt()
            self.send_response(200)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            return self.wfile.write(b)
        if self.path == "/slow":                     # 官網很慢：等 2 秒才回
            time.sleep(2)
            b = tpe_txt()
            self.send_response(200)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            return self.wfile.write(b)
        if self.path.startswith("/metar/"):          # 機場天氣
            b = b"RCTP 270530Z 05012G22KT 9999 -SHRA FEW020 28/22 Q1012 NOSIG\n"
            self.send_response(200)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            return self.wfile.write(b)
        if self.path.startswith("/khh/"):
            return self.reply(khh_json(self.path[5:8]))
        if self.path.startswith("/sky"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            t = int(time.time())
            acct = self.headers.get("Authorization") == "Bearer tok-good"      # 有登入：次數比較多
            return self.reply({"time": t, "states": [[*x[:3], t, t, *x[5:]] for x in SKY] if float(q["lamin"][0]) < 23 else None},
                              hd={"X-Rate-Limit-Remaining": "3999" if acct else "350"})
        if self.path.startswith("/own/"):            # adsbdb：飛機登記在哪家
            if self.path == "/own/B-1589":
                return self.reply({"response": {"aircraft": {"registration": "B-1589", "registered_owner_operator_flag_code": "CSS", "registered_owner": "SF Airlines"}}})
            if self.path == "/own/B-9999":
                return self.reply({"response": {"aircraft": {"registered_owner_operator_flag_code": "ZZZ", "registered_owner": "Some Leasing"}}})
            return self.reply({"response": "unknown aircraft"})
        if self.path.startswith("/ph/"):             # Planespotters 照片
            if self.path == "/ph/reg/B-16781":
                return self.reply({"photos": [{"thumbnail": {"src": "https://t.example/s.jpg"}, "thumbnail_large": {"src": "https://t.example/l.jpg"},
                                               "link": "https://www.planespotters.net/photo/1", "photographer": "某人"}]})
            if self.path == "/ph/reg/B-BAD":
                return self.reply({"photos": [{"thumbnail": {"src": "javascript:x"}, "link": "https://p/1"}]})
            return self.reply({"photos": []})
        if self.path.startswith("/tdb/"):            # 飛機資料庫的分檔（gzip 的 JSON；7 開頭的再分一層）
            d = {"/tdb/8.js": {"990B5": ["B-16331", "A333", "00", "AIRBUS A-330-300"]}, "/tdb/7.js": {"children": ["78"]},
                 "/tdb/78.js": {"0ABF": ["B-1", "A320", "00", ""]}}.get(self.path)
            if d is None:
                self.send_response(404)
                self.end_headers()
                return
            b = gzip.compress(json.dumps(d).encode())
            self.send_response(200)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            return self.wfile.write(b)
        if self.path.startswith("/cs/"):             # adsbdb：一班一班問
            if self.path == "/cs/CAL101":
                return self.reply({"response": {"flightroute": {"origin": {"iata_code": "TPE", "municipality": "Taipei"},
                                                                "destination": {"iata_code": "NRT", "municipality": "Tokyo"}}}})
            self.send_response(404)
            self.end_headers()
            return
        self.reply({"ac": AC + [{"hex": "bad", "lat": "x"}, "怪怪的", {"hex": "bad2", "lat": 25, "lon": 121, "alt_baro": 3000, "gs": "快"}]})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/auth":                     # OpenSky 換通行證
            q = urllib.parse.parse_qs(body.decode())
            if q.get("client_id") == ["good"] and q.get("client_secret") == ["s3cret"]:
                return self.reply({"access_token": "tok-good", "expires_in": 1800})
            return self.reply({"error": "invalid_client"}, 401)
        self.reply([{"callsign": "EVA2196", "plausible": 1, "_airports": [{"iata": "NRT", "location": "Tokyo"}, {"iata": "TPE", "location": "Taipei"}]}])


class Flights(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_passkey import load_sentinel
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{cls.srv.server_port}"
        cls.S = S = load_sentinel()
        S.FLY_SRC = [("測試", base + "/lat/{lat}/lon/{lon}/dist/{d}", "")]
        S.FLY_ROUTE = base + "/route"
        S.FLY_ROUTE2 = base + "/cs/"
        S.FLY_SKY = base + "/sky?lamin={la0}&lomin={lo0}&lamax={la1}&lomax={lo1}"
        S.FLY_SKY_AUTH = base + "/auth"
        S.FLY_TDB = base + "/tdb/"
        S.FLY_METAR = base + "/metar/{icao}"
        S.FLY_PHOTO_URL = base + "/ph/{by}/{key}"
        S.FLY_OWNER_URL = base + "/own/{key}"
        cls.night, S.fly_night = S.fly_night, lambda ap, now=None: False      # 測試不管現在幾點
        S.FLY_FIDS_URL.update({"TPE": base + "/tpe", "KHH": base + "/khh/", "RMQ": "http://127.0.0.1:9/", "TSA": "http://127.0.0.1:9/"})

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def get(self, q):
        return self.S.fly_api(urllib.parse.parse_qs(q, keep_blank_values=True))

    def test_not_share(self):
        """同時間從同一個地方來、登機門不同的兩家公司，不能被當成共掛班號（長榮配到樂桃的飛機）"""
        d = self.get("ap=TPE")
        br = next(p for p in d["arr"] if p["fn"] == "BR2196")
        self.assertEqual(br.get("share"), ["NH5800"])
        self.assertTrue(any(p["fn"] == "MM621" for p in d["arr"]))

    def test_apmap(self):
        """雷達底圖有機場的跑道、滑行道（OpenStreetMap）"""
        g = self.S.fly_geo("TPE")
        self.assertTrue(g["apm"]["rw"] and g["apm"]["tw"])
        self.assertTrue(all(len(a) >= 5 for a in g["apm"]["rw"]))

    def test_owner(self):
        """飛機登記在哪家：表上有的給中文名稱，沒有的給原文，查不到給空的，亂打的不問"""
        self.assertEqual(self.get("owner=B-1589&hex=")["op"], "CSS")
        self.assertEqual(self.get("owner=B-1589&hex=")["opn"], "順豐航空")
        self.assertEqual(self.get("owner=B-9999")["opn"], "Some Leasing")
        self.assertNotIn("op", self.get("owner=B-0000"))
        self.assertNotIn("op", self.get("owner=<x>&hex=zz"))
        self.assertEqual(self.S.FLY_AL["YZR"][1], "金鵬航空")

    def test_photo(self):
        """飛機照片：查得到給網址和攝影者，不是 https 的不給，亂打的註冊號不問"""
        d = self.get("photo=B-16781")
        self.assertEqual(d["big"], "https://t.example/l.jpg")
        self.assertEqual(d["by"], "某人")
        self.assertTrue(d["link"].startswith("https://www.planespotters.net/"))
        self.assertNotIn("src", self.get("photo=B-BAD"))
        self.assertNotIn("src", self.get("photo=&hex=899001"))
        self.assertEqual(self.get("photo=<x>"), {"ok": True})

    def test_hold(self):
        """盤旋：幾分鐘內一直往同一邊轉、轉滿一圈才算，直直飛、左右修正都不算"""
        S, t = self.S, 1e9
        for i in range(20):                          # 每 20 秒轉 30 度：4 分鐘轉兩圈
            h = S.fly_hold("aa0001", (i * 30) % 360, t + i * 20)
        self.assertTrue(h)
        for i in range(20):
            h = S.fly_hold("aa0002", 53 + (10 if i % 2 else -10), t + i * 20)
        self.assertFalse(h)
        for i in range(8):                           # 只轉半圈（一般進場轉彎）
            h = S.fly_hold("aa0003", 53 + i * 25, t + i * 20)
        self.assertFalse(h)
        self.assertTrue(S.fly_hold("aa0001", 0, t + 19 * 20 + 60))       # 剛轉完：先留著
        self.assertFalse(S.fly_hold("aa0001", 0, t + 19 * 20 + 400))

    def test_board(self):
        self.get("ap=TPE")
        for _ in range(50):                   # 航線在背景查，查到之後下一次就有
            if self.S.FLY["routes"].get("EVA2196") and "CAL101" in self.S.FLY["routes"]:
                break
            time.sleep(.1)
        self.S.FLY["cache"].clear()
        d = self.get("ap=TPE")
        self.assertTrue(d["ok"], d)
        self.assertEqual(d["ap"]["name"], "桃園機場")
        arr = {p["fn"]: p for p in d["arr"]}
        self.assertIn("BR2196", arr)
        self.assertEqual(arr["BR2196"]["al"], "長榮航空")
        self.assertEqual(arr["BR2196"]["model"], "777-300ER")
        self.assertEqual(arr["BR2196"]["org"]["name"], "東京")
        self.assertEqual(self.S.fly_route("CAL101", *TPE)[1], {"code": "NRT", "name": "東京"})      # adsb.lol 沒有的，adsbdb 補上
        self.assertEqual({p["fn"]: p for p in d["dep"]}["EK367"]["dst"]["name"], "杜拜")
        self.assertNotIn("CI101", [p["fn"] for p in d["dep"]])       # 官網表上沒有的不列
        self.assertEqual([p["fn"] for p in d["gnd"]], ["B7831"])
        self.assertEqual((d["gnd"][0]["st"], d["gnd"][0]["al"], d["gnd"][0]["dst"]["name"]), ("滑行中", "立榮航空", "大阪"))
        every = [p["fn"] for p in d["arr"] + d["dep"] + d["gnd"] + d["over"]]
        self.assertNotIn("CI5225", every)                          # 貨機不列
        self.assertNotIn("FX5300", every)
        allc = [p.get("cs") for k in ("arr", "dep", "gnd", "over", "rest", "cargo") for p in d.get(k) or []]
        self.assertNotIn("CV04", allc)                             # 地勤車不是飛機
        self.assertNotIn("FOLLOW1", allc)
        self.assertEqual(sorted(v["cs"] for v in d["veh"]), ["CV04", "FOLLOW1"])   # 另外給整頁雷達畫（地勤車開關）
        self.assertTrue(arr["MU2017"]["emg"])
        self.assertEqual(arr["MU2017"]["st"], "緊急狀況")
        self.assertNotIn("BR261", [p["fn"] for p in d["arr"] + d["dep"] + d["gnd"]])   # 松山的
        self.assertEqual([x[0] for x in d["srcs"]], ["桃園機場官網", "測試"])
        br = arr["BR2196"]                    # 官網的表定時間、登機門，加上收得到的即時位置
        self.assertTrue(br["fids"] and br["live"])
        self.assertTrue(all(p["use"] == "客機" for p in d["arr"] + d["dep"]), d["arr"] + d["dep"])   # 官網表上的都標客機
        self.assertEqual((br["gate"], br["share"], br["id"]), ("C8", ["NH5800"], "899001"))
        self.assertEqual(br["term"], "第二航廈")
        self.assertNotIn("NH5800", arr)
        cdep = {p["fn"]: p for p in d["dep"]}
        self.assertEqual((cdep["CI27"]["st"], cdep["CI27"]["dst"]["name"]), ("登機", "香港"))
        now = time.time(); day0 = now - (now + 8 * 3600) % 86400
        if now - 3 * 3600 >= day0:            # 今天（台灣時間）已經飛走的留著（收在「已飛 N 班」裡）；昨天的不顯示
            self.assertEqual(cdep["IT200"]["st"], "已飛")
        else:
            self.assertNotIn("IT200", cdep)

    def test_wx(self):
        """機場天氣：背景抓 METAR，整理成風、能見度、溫度"""
        self.S.FLY_WX.clear()
        self.S.fly_wx("TPE")
        for _ in range(50):
            if self.S.fly_wx("TPE"):
                break
            time.sleep(.1)
        w = self.S.fly_wx("TPE")
        self.assertEqual((w["wd"], w["ws"], w["wg"], w["vis"], w["tmp"], w["wx"]), (50, 12, 22, 9999, 28, "陣雨"))
        self.assertIsNone(self.S.fly_wx("NRT"))                   # 只有台灣四個機場
        m = self.S.fly_metar("RCKH 270530Z VRB03KT CAVOK M02/M05 Q1010")
        self.assertEqual((m["wd"], m["vis"], m["tmp"]), (-1, 10000, -2))
        self.assertEqual(self.S.fly_metar("RCSS 270530Z 36008KT 0800 FG 18/18 Q1015")["wx"], "起霧")

    def test_opensky(self):
        S = self.S
        S.FLY_SKYS["cache"].clear()
        d = self.get("ap=KHH")                # 愛好者那邊只有桃園附近的飛機
        self.assertTrue(d["ok"], d)
        br = [p for p in d["arr"] if p["fn"] == "BR850"][0]
        self.assertTrue(br["live"])
        self.assertEqual(br["model"], "A330-300")                # OpenSky 沒有機型：用官網的
        self.assertEqual(d["gnd"], [])            # 沒名字的停機不顯示
        self.assertEqual([x[0] for x in d["srcs"]], ["高雄機場官網", "測試", "OpenSky"])
        ci = [p for p in d["arr"] if p["fn"] == "CI840"][0]
        self.assertEqual((ci["org"]["code"], ci["share"], ci["st"]), ("BKK", ["PG4905", "AE5320"], "準時"))
        self.assertEqual([p["st"] for p in d["dep"] if p["fn"] == "UO135"], ["登機"])

    def test_seen(self):
        """停好關掉訊號的班機：還是查得到降落前收到的註冊號、機型，也知道幾點之後收不到"""
        S = self.S
        S.FLY["cache"].clear()
        d = self.get("ap=TPE")
        br = [p for p in d["arr"] if p["fn"] == "BR2196"][0]
        self.assertTrue(br.get("live"))
        gone = AC.pop(0)                      # 長榮那架關掉訊號了
        try:
            S.FLY["cache"].clear()
            d = self.get("ap=TPE")
            br = [p for p in d["arr"] if p["fn"] == "BR2196"][0]
            self.assertTrue(br.get("live"))   # 剛漏收一次：先照上一次的留著，狀態不倒退
            for k in S.FLY["keep"]["TPE"]:
                S.FLY["keep"]["TPE"][k] = (0, S.FLY["keep"]["TPE"][k][1])     # 過了 FLY_KEEP 秒
            S.FLY["cache"].clear()
            d = self.get("ap=TPE")
        finally:
            AC.insert(0, gone)
        br = [p for p in d["arr"] if p["fn"] == "BR2196"][0]
        self.assertFalse(br.get("live"))
        self.assertEqual(br["reg"], "B-16781")
        self.assertTrue(br.get("seen"))
        S.fly_seen_save()                     # 重新啟動後也記得
        S.FLY["seen"].clear()
        S.fly_seen_load()
        self.assertEqual(S.FLY["seen"]["arr:BR2196"]["reg"], "B-16781")

    def test_sky_budget(self):
        """OpenSky：照今天剩幾次分著問；用完了看板會說幾點恢復；填了帳號就用帳號問"""
        S = self.S
        S.FLY_SKYS.update(cache={}, until=0, out=0, left=None)
        S.FLY["cache"].clear()
        self.get("ap=KHH")
        self.assertEqual(S.FLY_SKYS["left"], 350)
        many = S.fly_sky_gap()
        S.FLY_SKYS["left"] = 10                # 剩很少：要隔很久才問（隔多久看離世界時間 0 點還多久）
        few = S.fly_sky_gap()
        self.assertGreaterEqual(few, many)
        self.assertGreaterEqual(few, min(900, (86400 - time.time() % 86400) * .3 / 10) - 1)
        S.FLY_SKYS.update(out=time.time() + 3600, until=time.time() + 3600)
        S.FLY["cache"].clear()
        d = self.get("ap=KHH")
        self.assertGreater(d["skyout"], time.time())
        ok, msg = S.sky_conf({"action": "save", "id": "good", "secret": "nope"})
        self.assertFalse(ok)
        self.assertFalse(S.C.get("OPENSKY_ID"))
        ok, st = S.sky_conf({"action": "save", "id": "good", "secret": "s3cret"})
        self.assertTrue(ok and st["on"], st)
        with open(S.CONF_PATH, encoding="utf-8") as f:
            line = next(x for x in f if x.startswith("OPENSKY_ID="))
        self.assertEqual(S.unseal_val("OPENSKY_ID", line.strip()[11:]), "good")   # 存的是加密過的
        S.FLY_SKYS["cache"].clear()
        S.FLY["cache"].clear()
        d = self.get("ap=KHH")
        self.assertEqual((S.FLY_SKYS["left"], d["skyout"]), (3999, 0))
        self.assertTrue(S.sky_conf({"action": "off"})[0])
        self.assertFalse(S.sky_conf({"action": "status"})[1]["on"])

    def test_hex(self):
        """OpenSky 只給飛機編號：背景查到註冊號、機型後補上，細節頁不會空白"""
        S = self.S
        S.FLY_SKYS.update(cache={}, until=0, out=0, left=None)
        S.FLY["cache"].clear()
        self.get("ap=KHH")
        for _ in range(40):
            if "8990b5" in S.FLY["hex"]:
                break
            time.sleep(.1)
        S.FLY["cache"].clear()
        d = self.get("ap=KHH")
        br = [p for p in d["arr"] if p["fn"] == "BR850"][0]
        self.assertEqual((br["reg"], br["t"]), ("B-16331", "A333"))
        self.assertEqual(S.FLY["hex"]["780abe"].get("r"), None)      # 查不到的也記住，不會一直問
        self.assertEqual(S.fly_tdb("780abf"), ("B-1", "A320"))          # 分好幾層的分檔
        self.assertTrue(os.path.exists(os.path.join(S.FLY_TDB_DIR, "8.js")))

    def test_cancelled_today_stays(self):
        """今天取消的班機整天都留在表上（以前過 90 分鐘就消失，想查「是不是取消了」會找不到）；昨天的不留"""
        S, now = self.S, time.time()
        ap, day0 = S.fly_db()["TPE"], now - (now + 8 * 3600) % 86400
        f = lambda fn, t, st: {"io": "dep", "fn": fn, "al": "", "sch": t, "est": t, "pc": "NRT", "pl": "東京", "gate": "", "term": "", "st": st, "type": ""}
        early = max(day0 + 60, now - 5 * 3600)
        got = [r["fn"] for r in S.fly_merge(ap, [f("BR1", early, "取消"), f("BR2", day0 - 7200, "取消"), f("BR3", early, "轉降"), f("BR4", now + 600, "準時")], [], "dep")]
        self.assertEqual(got, ["BR1", "BR3", "BR4"])
        r = S.fly_merge(ap, [f("BR3", early, "轉降")], [], "dep")[0]
        self.assertEqual((r.get("lag"), r["st"], r["at"]), (None, "轉降", early))          # 轉降的照原本的時間排，不會一直黏在現在這個小時

    def test_taoyuan_is_not_taipei(self):
        """桃園機場寫「桃園」：以前跟松山機場一樣寫「台北」，看不出是哪一個"""
        S = self.S
        self.assertEqual((S.fly_city("TPE"), S.fly_city("TSA")), ("桃園", "台北"))
        self.assertEqual((S.fly_zh_code("桃園"), S.fly_zh_code("台北"), S.fly_zh_code("台北桃園")), ("TPE", "TSA", "TPE"))   # 官網只寫「台北」的國內班機都是松山

    def test_zh_names(self):
        """出發地、目的地都用中文：常飛的機場有中文表，沒列到的從官網航班表學"""
        S = self.S
        self.assertEqual(S.fly_place({"iata": "CEB", "location": "Lapu-Lapu"})["name"], "宿霧")
        self.assertEqual(S.fly_place({"iata": "QQQ", "location": "Somewhere"})["name"], "Somewhere")
        S.fly_learn("QQQ", "某某")
        self.assertEqual(S.fly_place({"iata": "QQQ", "location": "Somewhere"})["name"], "某某")
        self.assertEqual(S.fly_zh_code("某某"), "QQQ")
        for n, c in (("熊本", "KMJ"), ("富國島", "PQC"), ("馬公", "MZG"), ("胡志明", "SGN")):   # 台中官網只給中文地名
            self.assertEqual(S.fly_zh_code(n), c)
        S.fly_learn("QQQ", "Somewhere")               # 英文的不學
        self.assertEqual(S.fly_city("QQQ"), "某某")

    def test_fids_route(self):
        """在別的機場看到同一班：從桃園官網的表補上從哪飛到哪，不會寫不明"""
        S = self.S
        self.get("ap=TPE")
        org, dst = S.fly_fids_route("CI27")
        self.assertEqual((org["code"], dst["code"], dst["name"]), ("TPE", "HKG", "香港"))
        org, dst = S.fly_fids_route("NH5800")             # 共掛班號也找得到
        self.assertEqual((org["code"], dst["code"]), ("NRT", "TPE"))
        self.assertIsNone(S.fly_fids_route("ZZ999"))

    def test_fix_type(self):
        """飛機資料庫說 A340、官網排的是 A321：照官網，註冊號不顯示"""
        S = self.S
        p = {"t": "A343", "model": "A340-300", "reg": "B-18807"}
        S.fly_fix_type(p, {"type": "A321"})
        self.assertEqual((p["t"], p["model"], p["reg"]), ("", "A321", ""))
        p = {"t": "A21N", "model": "A321neo", "reg": "B-18101"}
        S.fly_fix_type(p, {"type": "A321"})                  # 同一類：留著比較詳細的
        self.assertEqual(p["reg"], "B-18101")
        p = {"t": "AT76", "model": "ATR 72-600", "reg": "B-17011"}
        S.fly_fix_type(p, {"type": "A321"})                  # 星宇沒有 ATR
        self.assertEqual((p["t"], p["model"]), ("", "A321"))
        p = {"t": "AT76", "model": "ATR 72-600", "reg": "B-17011"}
        S.fly_fix_type(p, {"type": "ATR72-600"})
        self.assertEqual(p["reg"], "B-17011")
        p = {"t": "B77W", "model": "777-300ER", "reg": "B-18002"}
        S.fly_fix_type(p, {"type": ""})                      # 官網沒寫：不動
        self.assertEqual(p["t"], "B77W")

    def test_gate_change(self):
        """登機門被改了：記住原本的，改回原本的就不算"""
        S = self.S
        S.FLY["gate"].clear()
        r = lambda g: [{"io": "dep", "fn": "BR198", "sch": 1000.0, "gate": g}]
        a = r("A5"); S.fly_gate_track("TPE", a, 1000)
        self.assertNotIn("gate0", a[0])
        b = r(""); S.fly_gate_track("TPE", b, 1000)        # 暫時沒寫：不算改
        self.assertNotIn("gate0", b[0])
        c = r("D3"); S.fly_gate_track("TPE", c, 1000)
        self.assertEqual(c[0]["gate0"], "A5")
        d = r("D3"); S.fly_gate_track("TPE", d, 1000)       # 下一次抓還記得
        self.assertEqual(d[0]["gate0"], "A5")
        e = r("A5"); S.fly_gate_track("TPE", e, 1000)
        self.assertNotIn("gate0", e[0])
        t = lambda m: [{"io": "dep", "fn": "BR198", "sch": 1000.0, "gate": "A5", "type": m}]
        S.fly_gate_track("TPE", t("A321"), 1000)
        x = t("A321neo"); S.fly_gate_track("TPE", x, 1000)    # 同一類：不算換
        self.assertNotIn("type0", x[0])
        x = t("-"); S.fly_gate_track("TPE", x, 1000)
        self.assertNotIn("type0", x[0])
        x = t("A350-900"); S.fly_gate_track("TPE", x, 1000)
        self.assertEqual(x[0]["type0"], "A321neo")

    def test_lag(self):
        """官網慢半拍：過了時間還寫準時的改成還沒到／還沒飛，停在機場的改成已到，照現在的時間排"""
        S, now = self.S, time.time()
        ap = S.fly_db()["TPE"]
        f = lambda fn, io, t, st="準時": {"io": io, "fn": fn, "al": "", "sch": t, "est": t, "pc": "NRT", "pl": "東京", "gate": "", "term": "", "st": st, "type": ""}
        pl = lambda fn, ph, **k: {"fn": fn, "id": fn, "cs": fn, "reg": "", "t": "", "model": "", "alt": None, "spd": 0, "vr": 0, "d": 1, "eta": None,
                                  "trk": 0, "x": 0, "y": 0, "sq": "", "emg": False, "mil": False, "rare": False, "ph": ph, "st": "", **k}
        fids = [f("BR1", "arr", now - 900), f("BR2", "arr", now - 600, "已到"), f("BR3", "arr", now - 1200), f("BR4", "dep", now - 900),
                f("BR5", "dep", now - 600, "登機"), f("BR6", "dep", now - 300), f("BR7", "arr", now + 600)]
        live = [pl("BR3", "gnd"), pl("BR6", "gnd", spd=20)]
        arr = {r["fn"]: r for r in S.fly_merge(ap, fids, live, "arr")}
        dep = {r["fn"]: r for r in S.fly_merge(ap, fids, live, "dep")}
        self.assertEqual((arr["BR1"]["st"], arr["BR1"].get("lag")), ("還沒到", True))
        self.assertEqual(arr["BR2"]["st"], "已到")
        self.assertEqual(arr["BR3"]["st"], "已到")          # 雷達看到已經停在機場
        self.assertNotIn("lag", arr["BR7"])
        self.assertEqual(dep["BR4"]["st"], "還沒飛")
        self.assertEqual((dep["BR5"]["st"], dep["BR5"].get("lag")), ("登機", True))
        self.assertEqual(dep["BR6"]["st"], "滑行中")
        order = [r["fn"] for r in S.fly_merge(ap, fids, live, "arr")]
        self.assertLess(order.index("BR2"), order.index("BR1"))   # 已經到的排在還沒到的前面

    def test_far_and_landed(self):
        """不在範圍裡、別的機場收得到的國內班機寫「飛行中」和幾點到；「已到」寫雷達看到落地的時間"""
        S, now = self.S, time.time()
        ap = S.fly_db()["TSA"]
        f = lambda fn, io, t, st="準時": {"io": io, "fn": fn, "al": "", "sch": t, "est": t, "pc": "MZG", "pl": "澎湖", "gate": "", "term": "", "st": st, "type": ""}
        far = {"at": now, "lat": ap[3] - 1.2, "lon": ap[4] - .3, "spd": 450, "trk": 10, "gnd": False, "reg": "B-17001", "t": "AT76", "model": "ATR 72-600"}
        S.FLY["far"].update({"B78612": far, "B78613": {**far, "lat": ap[3] + .6, "trk": 20}, "B78614": far})
        fids = [f("B78612", "arr", now - 600, "延誤"), f("B78613", "dep", now - 300), f("B78614", "dep", now + 600)]
        arr = {r["fn"]: r for r in S.fly_merge(ap, fids, [], "arr")}
        dep = {r["fn"]: r for r in S.fly_merge(ap, fids, [], "dep")}
        self.assertEqual(arr["B78612"]["st"], "飛行中")
        self.assertGreater(arr["B78612"]["est"], now + 10 * 60)
        self.assertFalse(arr["B78612"].get("lag"))
        self.assertEqual(arr["B78612"]["reg"], "B-17001")
        self.assertEqual(dep["B78613"]["st"], "已飛")        # 背著松山飛、已經在天上
        self.assertNotEqual(dep["B78614"]["st"], "已飛")     # 朝松山飛的是飛來的那段，不是這班出發
        S.FLY["far"]["B78612"] = {**far, "at": now - 300}   # 太久沒收到：不算
        self.assertNotEqual({r["fn"]: r for r in S.fly_merge(ap, fids, [], "arr")}["B78612"]["st"], "飛行中")
        pl = lambda ph, **k: {"fn": "BR2196", "id": "x1", "cs": "EVA2196", "reg": "", "t": "", "model": "", "alt": 300, "spd": 250, "vr": -4, "d": 5, "eta": 1,
                              "trk": 0, "x": 0, "y": 0, "sq": "", "emg": False, "mil": False, "rare": False, "ph": ph, "st": "即將降落", **k}
        fids = [f("BR2196", "arr", now - 600, "已到")]                # 官網的「已到」時間是舊的
        row = S.fly_merge(ap, fids, [pl("arr")], "arr")[0]
        self.assertEqual(row["st"], "即將降落")                  # 官網提早寫已到，雷達上還在進場：照雷達
        row = S.fly_merge(ap, fids, [pl("gnd", alt=0, spd=60, d=1, st="在跑道上")], "arr")[0]
        self.assertEqual(row["st"], "已到")
        self.assertAlmostEqual(row["est"], time.time(), delta=5)

    def test_next_leg(self):
        """同一班號降落後接著飛下一段：正在降落的不配給出發那筆；寫已飛但排隊很久才剛起飛的，看板上還留著"""
        S, now = self.S, time.time()
        ap = S.fly_db()["TPE"]
        f = lambda fn, io, t, st="準時": {"io": io, "fn": fn, "al": "", "sch": t, "est": t, "pc": "NGO", "pl": "名古屋", "gate": "", "term": "", "st": st, "type": ""}
        pl = lambda fn, ph, **k: {"fn": fn, "id": fn, "cs": fn, "reg": "", "t": "", "model": "", "alt": 1900, "spd": 300, "vr": 0, "d": 40, "eta": 8,
                                  "trk": 0, "x": 0, "y": 0, "sq": "", "emg": False, "mil": False, "rare": False, "ph": ph, "st": "", **k}
        fids = [f("CX530", "arr", now + 900), f("CX530", "dep", now + 5400), f("CI831", "dep", now - 2400, "已飛")]
        live = [pl("CX530", "arr", vr=-4), pl("CI831", "dep", vr=10, st="剛起飛")]
        arr = {r["fn"]: r for r in S.fly_merge(ap, fids, live, "arr")}
        dep = {r["fn"]: r for r in S.fly_merge(ap, fids, live, "dep")}
        self.assertTrue(arr["CX530"].get("live"))
        self.assertFalse(dep["CX530"].get("live"))
        self.assertTrue(dep["CI831"].get("live"))
        self.assertEqual(dep["CI831"]["st"], "已飛")
        fids = [f("AK1511", "arr", now - 300, "已到"), f("AK1511", "dep", now + 3600)]   # 剛降落、還在跑道上：不算下一段的出發
        live = [pl("AK1511", "gnd", alt=0, spd=40, d=.8)]
        self.assertFalse({r["fn"]: r for r in S.fly_merge(ap, fids, live, "dep")}["AK1511"].get("live"))
        fids = [f("BR809", "dep", now - 300, "已飛")]              # 官網推出就寫已飛，其實還在滑行道上
        self.assertEqual(S.fly_merge(ap, fids, [pl("BR809", "gnd", alt=0, spd=30, d=.9)], "dep")[0]["st"], "滑行中")
        self.assertEqual(S.fly_merge(ap, fids, [pl("BR809", "gnd", alt=0, spd=0, d=1.7)], "dep")[0]["st"], "還沒飛")   # 還停在機坪

    def test_sky_need(self):
        """非必要不問 OpenSky：沒有班機要起降、或愛好者都收得到時不問"""
        S = self.S
        ap = S.fly_db()["KHH"]
        now = time.time()
        soon = [{"io": "arr", "fn": "BR850", "sch": now + 900, "est": None, "st": "準時"}]
        self.assertTrue(S.fly_sky_need(ap, soon, []))
        self.assertFalse(S.fly_sky_need(ap, [], []))
        self.assertFalse(S.fly_sky_need(ap, [{**soon[0], "sch": now + 5 * 3600}], []))      # 還很久
        heard = [{"lat": ap[3] + .1, "lon": ap[4], "alt_baro": 3000}]
        self.assertFalse(S.fly_sky_need(ap, soon, heard))

    def test_bg(self):
        """背景抓：沒人在看的機場不花 OpenSky 的次數"""
        S = self.S
        S.FLY_SKYS.update(cache={}, until=0, out=0, left=None)
        S.FLY["cache"].clear()
        S.FLY["view"].pop("KHH", None)
        d = S.fly_board("KHH", True)
        self.assertTrue(d["ok"])
        self.assertNotIn("KHH", S.FLY_SKYS["cache"])
        self.assertIsNone(S.FLY_SKYS["left"])

    def test_search(self):
        d = self.get("q=")
        self.assertEqual([a["code"] for a in d["pin"]], ["TPE", "TSA", "RMQ", "KHH"])
        self.assertEqual([a["code"] for a in self.get("q=nrt")["list"]], ["TPE", "TSA", "RMQ", "KHH"])   # 只有台灣的機場
        self.S.FLY["cache"].clear()
        self.assertEqual(self.get("ap=NRT")["ap"]["code"], "TPE")                   # 國外機場換成桃園

    def test_fn(self):
        f = self.S.fly_fn
        self.assertEqual([f("CI054"), f("BR015"), f("CI504D"), f("B78690")], ["CI54", "BR15", "CI504D", "B78690"])   # 呼號補的 0 拿掉才對得上官網表

    def test_geo(self):
        d = self.get("geo=TPE")
        self.assertTrue(d["coast"].startswith("M"))                                  # 雷達底圖有海岸線
        self.assertIn("桃園", [t[0] for t in d["towns"]])
        self.assertIn("高雄", [t[0] for t in self.get("geo=KHH")["towns"]])
        self.assertIn("高雄", [t[0] for t in d["towns"]])                              # 整座台灣都有，不只機場附近
        self.assertTrue(d["far"].startswith("M") and "廈門" in [t[0] for t in d["towns"]])   # 附近的陸地和地名
        self.assertNotIn("鳳山", [t[0] for t in d["towns"]])                          # 太遠的鄉鎮不放
        self.assertIn("大園", [t[0] for t in d["towns"] if t[3] == 2])               # 放大後才出現的鄉鎮
        self.assertIn("TSA", [a[0] for a in d["aps"]])                               # 附近的機場
        self.assertNotIn("TPE", [a[0] for a in d["aps"]])

    def test_share(self):
        S = self.S
        code, secs = S.share_new()
        self.assertEqual(secs, 3600)
        self.assertFalse(S.share_ok(code + ":"))
        dev, left, ap = S.share_claim(code, "")                     # 第一支手機打開
        self.assertTrue(dev and left > 3500)
        self.assertEqual(ap, "")
        self.assertTrue(S.share_ok(code + ":" + dev))
        self.assertEqual(S.share_claim(code, dev)[0], dev)          # 同一支手機再打開
        self.assertEqual(S.share_claim(code, ""), (None, "這個連結已經在別的手機打開過", ""))
        self.assertIsNone(S.share_claim(code, "別人的")[0])
        self.assertFalse(S.share_ok(code + ":別人的"))
        self.assertEqual(S.share_claim("fs_亂打", ""), (None, "連結已經失效", ""))
        d = S.share_load()
        for e in d.values():
            e["exp"] = time.time() - 1                              # 過了一小時
        S.share_save(d)
        self.assertFalse(S.share_ok(code + ":" + dev))

    def test_share_opts(self):
        S = self.S
        code, secs = S.share_new(86400, 3, "khh", "小明\n")          # 一天、三支手機、只看高雄
        self.assertEqual(secs, 86400)
        self.assertEqual(S.share_new(999)[1], 3600)                 # 不在清單裡的時間：用預設
        devs = [S.share_claim(code, "")[0] for _ in range(3)]
        self.assertTrue(all(devs) and len(set(devs)) == 3)
        self.assertEqual(S.share_claim(code, "")[1], "這個連結已經有 3 支手機打開過")
        self.assertEqual(S.share_ok(code + ":" + devs[2])["ap"], "KHH")
        it = [x for x in S.share_list() if x["name"] == "小明"][0]
        self.assertEqual((it["max"], it["used"], it["ap"]), (3, 3, "KHH"))
        self.assertRegex(code, r"^fs_[A-Za-z0-9]{8}$")             # 網址 /s/八碼
        h = S.share_page()                                          # 朋友打開的網頁：直接是機場起降
        self.assertIn("<title>機場起降</title>", h)
        self.assertNotIn('id="splash"', h)
        self.assertNotIn("manifest", h)
        c2 = S.share_new(3600, 0)[0]                                # 不限幾支手機
        self.assertTrue(all(S.share_claim(c2, "")[0] for _ in range(5)))
        self.assertTrue(S.share_del(it["id"]))                     # 提前收回
        self.assertIsNone(S.share_ok(code + ":" + devs[0]))
        self.assertFalse(S.share_del("亂打"))
        d = S.share_load()                                          # 舊版存的（一支手機、dev 是字串）照樣能用
        h = hashlib.sha256(b"fs_old").hexdigest()
        d[h] = {"exp": time.time() + 60, "dev": hashlib.sha256(b"d1").hexdigest()}
        S.share_save(d)
        self.assertTrue(S.share_ok("fs_old:d1"))

    def test_night(self):
        S, night = self.S, type(self).night
        ap = S.fly_db()["KHH"]
        day = 1793016000 - 1793016000 % 86400
        noon, three = day + 4 * 3600, day + 19 * 3600       # 台灣時間中午 12 點、半夜 3 點
        self.assertFalse(night(ap, noon))
        self.assertTrue(night(ap, three))
        self.assertFalse(night(S.fly_db()["TPE"], three))           # 桃園半夜也有班機
        self.assertFalse(night(S.fly_db()["NRT"], three))
        tsa, rmq = S.fly_db()["TSA"], S.fly_db()["RMQ"]
        self.assertTrue(night(tsa, day + 15.5 * 3600))             # 松山 23:30 已經不起降
        self.assertFalse(night(tsa, day + 22.5 * 3600))            # 松山 6:30 開了
        self.assertTrue(night(rmq, day + 22.5 * 3600))             # 台中 7 點才開
        self.assertFalse(night(ap, day + 15.5 * 3600))             # 高雄 23:30 還有班機
        old = S.FLY_FIDS.get("KHH")
        try:                                                        # 延誤到半夜、還沒到的照常抓
            S.FLY_FIDS["KHH"] = {"rows": [{"fn": "IT1", "io": "arr", "st": "延誤", "sch": day + 15.8 * 3600, "est": day + 16.5 * 3600},
                                          {"fn": "IT2", "io": "dep", "st": "準時", "sch": day + 22.9 * 3600, "est": None}]}
            self.assertFalse(night(ap, day + 16.2 * 3600))
            self.assertTrue(night(ap, day + 19 * 3600))
            self.assertEqual(S.fly_first("KHH", day + 19 * 3600), day + 22.9 * 3600)
            S.FLY_FIDS["KHH"]["rows"] = [{"fn": "IT3", "io": "dep", "st": "取消", "sch": day + 23 * 3600}]
            self.assertEqual(S.fly_first("KHH", day + 19 * 3600), day + 22 * 3600)     # 表上沒有：6 點
        finally:
            if old is None:
                S.FLY_FIDS.pop("KHH", None)
            else:
                S.FLY_FIDS["KHH"] = old

    def test_fids_wait(self):
        """官網表第一次還沒抓到：先回「等一下」，抓到了才一次給全部（不會先秀幾架、等一下又冒出一大堆）"""
        S = self.S
        S.FLY_FIDS.pop("TPE", None)
        try:
            os.remove(os.path.join(S.DATA_DIR, "fids", "TPE.json"))
        except OSError:
            pass
        S.FLY["cache"].clear()
        old = S.FLY_FIDS_URL["TPE"]
        S.FLY_FIDS_URL["TPE"] = old.rsplit("/", 1)[0] + "/slow"
        try:
            d = self.get("ap=TPE")
            self.assertTrue(d["ok"] and d.get("loading"), d)
            self.assertEqual(d["arr"], [])
            for _ in range(40):
                d = self.get("ap=TPE")
                if not d.get("loading"):
                    break
                time.sleep(.2)
            self.assertFalse(d.get("loading"))
            self.assertTrue(d["fids"] and d["arr"], d)
            S.FLY_FIDS.pop("TPE", None)                # 重新啟動後：用存下來的表，不用再等
            S.FLY["cache"].clear()
            d = self.get("ap=TPE")
            self.assertFalse(d.get("loading"))
            self.assertTrue(d["arr"], d)
        finally:
            S.FLY_FIDS_URL["TPE"] = old

    def test_source_down(self):
        S = self.S
        old, S.FLY_SRC = S.FLY_SRC, [("壞掉", "http://127.0.0.1:9/{lat}{lon}{d}", "")]
        sky, S.FLY_SKY = S.FLY_SKY, "http://127.0.0.1:9/{la0}{lo0}{la1}{lo1}"
        S.FLY_SKYS["cache"].clear()
        S.FLY["cache"].clear()
        try:
            d = self.get("ap=RMQ")                # 台中官網也連不上
        finally:
            S.FLY_SRC, S.FLY_SKY = old, sky
            S.FLY_SKYS["until"] = 0
        self.assertFalse(d["ok"])
        self.assertIn("暫時拿不到", d["error"])


if __name__ == "__main__":
    unittest.main()


class Kinds(unittest.TestCase):
    def test_eta(self):
        """幾分後落地：還沒對準跑道的要先繞到延長線上，不能比已經在跑道延長線上、更近的那架還早"""
        import math
        from test_passkey import load_sentinel
        e, h = load_sentinel().fly_eta, math.radians(53)
        final = e("TPE", -8 * math.sin(h), -8 * math.cos(h), 250)          # 桃園 05 跑道延長線上 8 公里
        abeam = e("TPE", -10.5, 2.5, 460)                                   # 在機場西北邊，還沒轉進來
        self.assertLess(final, 2.5)
        self.assertGreater(abeam, final)
        self.assertGreater(abeam, math.hypot(10.5, 2.5) / 460 * 60 * 1.5)  # 不是直線距離÷速度
        S = load_sentinel()
        hdg, ln, off = S.FLY_RWY["TPE"][0]
        cx, cy = -off * math.cos(math.radians(hdg)), off * math.sin(math.radians(hdg))
        self.assertEqual(e("TPE", cx, cy, 180), 0)                          # 已經落在跑道上：不能寫 7 分鐘後
        x, y = 15.8 * math.sin(h), 15.8 * math.cos(h)                      # 機場東北邊 15.8 公里、往西南飛（像在進 23 跑道）
        S.FLY["rdir"]["TPE"] = (53, time.time())                            # 其他飛機都往 05 降落：這架是順風邊，要飛過去再繞回來
        self.assertGreater(S.fly_eta("TPE", x, y, 560, 233, 1859), 6)
        S.FLY["rdir"].clear()
        S.fly_rdir(S.fly_db()["TPE"], [{"ph": "arr", "trk": 50, "alt": 300, "d": 6}, {"ph": "dep", "trk": 52, "alt": 400, "d": 4}, {"ph": "arr", "trk": 230, "alt": 2000, "d": 10}])
        self.assertEqual(S.FLY["rdir"]["TPE"][0], 53)
        S.FLY["rdir"].clear()

    def test_slim(self):
        """看板只傳有變的班機：沒變的列只給代號；版本對不上、代號重複就整張／整段給"""
        from test_passkey import load_sentinel
        S = load_sentinel()
        b = lambda t, eta: {"ok": True, "t": t, "ap": {"code": "TPE"}, "arr": [{"id": "a", "eta": eta}, {"id": "b", "st": "準時"}], "dep": [], "gnd": [{"id": "g"}, {"id": "g"}]}  # noqa: E731
        o1 = S.fly_slim(b(100.0, 5), "")
        self.assertEqual((o1["v"], "base" in o1, o1["arr"][1]), ("100.000", False, {"id": "b", "st": "準時"}))
        o2 = S.fly_slim(b(110.0, 4), o1["v"])
        self.assertEqual((o2["base"], o2["arr"]), ("100.000", [{"id": "a", "eta": 4}, "b"]))
        self.assertEqual(o2["gnd"], [{"id": "g"}, {"id": "g"}])            # 代號重複：照整段給
        self.assertNotIn("base", S.fly_slim(b(120.0, 3), "99.000"))        # 主機沒記這一版：整張給
        self.assertEqual(S.fly_slim({"ok": True, "loading": True}, "100.000"), {"ok": True, "loading": True})

    def test_fids_fill(self):
        """查到的航線只好用猜的（「可能是」），官網表又有這班：照官網表寫；同班號的別段不換"""
        from test_passkey import load_sentinel
        f = load_sentinel().fly_fids_fill
        r = {"io": "arr", "pc": "IST", "pl": "伊斯坦堡", "fn": "TK24"}
        p = {"ph": "arr", "org": {"code": "IST", "name": "伊斯坦堡", "guess": True}, "dst": {"code": "TPE", "name": "台北"}}
        f(p, "TPE", "TPE", r)
        self.assertEqual((p["org"], p["dst"]["code"]), ({"code": "IST", "name": "伊斯坦堡"}, "TPE"))
        p = {"ph": "dep", "org": {"code": "TPE", "name": "台北", "guess": True}, "dst": None}
        f(p, "TPE", "TPE", r)                                              # 抵達那段的表，配到正在起飛的：不換
        self.assertTrue(p["org"]["guess"])
        p = {"ph": "over", "org": None, "dst": None}
        f(p, "TSA", "TPE", r)                                              # 在松山看到飛去桃園的
        self.assertEqual((p["org"]["code"], p["dst"]["code"]), ("IST", "TPE"))

    def test_kind(self):
        from test_passkey import load_sentinel
        k = load_sentinel().fly_kind
        for t, m, c, want in [("B77W", "", "", "wb"), ("A388", "", "", "q4"), ("A21N", "", "", "nb"), ("AT76", "", "", "tp"),
                              ("EC35", "", "", "heli"), ("C172", "", "", "ga"), ("", "B777-300", "", "wb"), ("", "ATR72", "", "tp"),
                              ("", "", "A7", "heli"), ("ZZZZ", "", "", "")]:
            self.assertEqual(k(t, m, c), want, (t, m, c))

    def test_use(self):
        from test_passkey import load_sentinel
        u = load_sentinel().fly_use
        al = ["CX", "國泰航空"]
        for args, want in [(("CPA9D", al, "B748", "A5", False), "貨機"), (("CPA451", al, "A35K", "A5", False), "客機"),
                           (("FDX12", None, "B77L", "A5", False), "貨機"), (("", None, "C172", "A1", False), "小飛機"),
                           (("N123", None, "GLF6", "A2", False), "私人／公務機"), (("", None, "EC35", "A7", False), "直升機"),
                           (("RCAF1", None, "C130", "A5", True), "軍機"), (("", None, "B412", "A7", False, "National Airborne Service Corps"), "公務飛機"),
                           (("", None, "ZZZZ", "", False), ""), (("KAL17", ["KE", "大韓航空"], "B748", "A5", False), "客機"),
                           (("JAL1", ["JL", "日本航空"], "B763", "A5", False), "客機"),
                           (("HKE601", ["UO", "香港快運"], "A21N", "A3", False, "Hong Kong Express Airways"), "客機")]:
            self.assertEqual(u(*args), want, args)

    def test_cargo_model(self):
        """貨機的型號寫成貨機版本（華航 747-400 貨機寫 747-400F），原本已經是貨機版本的不動"""
        from test_passkey import load_sentinel
        S = load_sentinel()
        self.assertEqual(S.fly_cargo_model("B744", "747-400"), "747-400F")
        self.assertEqual(S.fly_cargo_model("B77L", "777-200LR"), "777F")
        self.assertEqual(S.fly_cargo_model("B744", "747-409F"), "747-409F")
        self.assertEqual(S.fly_cargo_model("B738", "737-800BCF"), "737-800BCF")
        self.assertEqual(S.fly_cargo_model("C172", "Cessna 172"), "Cessna 172")

    def test_biz_jet(self):
        """私人噴射機（呼號 TWY42）不能被當成首爾航空；首爾航空的呼號是 ASV；機型名稱不切掉數字"""
        from test_passkey import load_sentinel
        S = load_sentinel()
        self.assertNotIn("TWY", S.FLY_AL)
        self.assertEqual(S.FLY_AL["ASV"][0], "RS")
        self.assertEqual(S.fly_use("TWY42", S.FLY_AL.get("TWY"), "GL7T", "A3", False), "私人／公務機")
        self.assertEqual(S.FLY_TYPES["GL7T"], "Global 7500")
        self.assertEqual(S.fly_cut("Bombardier Bd-700 Global 7000 Extra Long Name", 32), "Bombardier Bd-700 Global 7000")
        self.assertEqual(S.fly_cut("Short", 32), "Short")
        for t, k in [("A319", "nb"), ("A318", "nb"), ("A310", "wb"), ("H25B", "nb"), ("H60", "heli"), ("H160", "heli"), ("GL7T", "nb"),
                     ("C56X", "nb"), ("GA7C", "nb"), ("MU2", "tp"), ("B77W", "wb"), ("C208", "tp")]:
            self.assertEqual(S.fly_kind(t), k, t)                  # A319 不是廣體機、Hawker 不是直升機
        self.assertEqual(S.fly_use("", None, "H25B", "", False), "私人／公務機")
        self.assertEqual(S.fly_use("", None, "C56X", "", False), "私人／公務機")
        self.assertNotEqual(S.fly_use("FFM1", None, "AT76", "", False, "Firefly"), "公務飛機")
        for t, k in [("DH82", "ga"), ("C295", "tp"), ("FA24", "ga"), ("B52", "q4"), ("MD11", "wb"), ("V22", "tp"), ("EC35", "heli"), ("UHEL", "heli")]:
            self.assertEqual(S.fly_kind(t), k, t)                  # 照國際民航組織的機型分類
        self.assertEqual(S.fly_use("", None, "C510", "", False), "私人／公務機")     # 輕型噴射機


class Logos(unittest.TestCase):
    def test_fallback(self):
        """Google 給假圖的航空公司：換下一個標誌庫；看板上沒出現過的不抓"""
        from test_passkey import load_sentinel
        S = load_sentinel()
        png = lambda s: b"\x89PNG\r\n\x1a\n" + s
        web = {"g/0Q": png(b"fake"), "g/Q0": png(b"fake"), "g/ZZ": png(b"fake"), "g/BR": png(b"br"), "k/ZZ": png(b"zz")}

        def get(url, timeout=10):
            if url not in web:
                raise S.urllib.error.HTTPError(url, 404, "", {}, None)
            return web[url]
        S.fly_get, S.FLY_LGSRC = get, ["g/{c}", "k/{c}"]
        self.assertIsNone(S.fly_logo("ZZ"))                        # 還沒出現在看板上
        S.fly_logo_new([{"fn": "ZZ988"}, {"fn": "BR12"}])
        time.sleep(.3)
        self.assertEqual(S.fly_logo("ZZ")[0], png(b"zz"))
        self.assertEqual(S.fly_logo("BR")[0], png(b"br"))
        self.assertTrue({"ZZ", "BR"} <= S.FLY_LGOK)


class Legs(unittest.TestCase):
    def test_wrong_leg(self):
        """查到的航線是別的航段：很低、正要降落／剛起飛的照飛的樣子算"""
        from test_passkey import load_sentinel
        S = load_sentinel()
        ap = S.fly_db()["TPE"]
        S.fly_route = lambda cs, lat, lon: [{"code": "DFW", "name": "達拉斯"}, {"code": "ANC", "name": "安克拉治"}]
        a = {"hex": "8990aa", "flight": "EVA697 ", "t": "B77L", "alt_baro": 1700, "gs": 135, "track": 53, "baro_rate": -700,
             "lat": TPE[0] - .06, "lon": TPE[1] - .08, "seen": 1}
        p = S.fly_plane(a, ap)
        self.assertEqual(p["ph"], "arr")
        self.assertEqual((p["org"]["code"], p["org"].get("guess"), p["dst"]["code"]), ("ANC", True, "TPE"))
        b = {**a, "baro_rate": 1800, "lat": TPE[0] + .03, "lon": TPE[1] + .04}   # 機場東北邊、往東北爬升：剛起飛
        p = S.fly_plane(b, ap)
        self.assertEqual((p["ph"], p["org"]["code"], p["dst"]), ("dep", "TPE", None))
        S.fly_route = lambda cs, lat, lon: [{"code": "KIX", "name": "大阪"}, {"code": "TPE", "name": "台北"}]   # 同一個班號的上一段
        e = {**a, "flight": "AXM177 ", "alt_baro": 12000, "baro_rate": 2500, "lat": TPE[0] + .12, "lon": TPE[1] + .15}
        p = S.fly_plane(e, ap)
        self.assertEqual((p["ph"], p["org"]["code"], p["dst"]), ("dep", "TPE", None))
        S.fly_route = lambda cs, lat, lon: [{"code": "DFW", "name": "達拉斯"}, {"code": "ANC", "name": "安克拉治"}]
        c = {**a, "alt_baro": 30000, "baro_rate": 0}           # 高空路過：照查到的航線
        self.assertEqual(S.fly_plane(c, ap)["ph"], "over")
        g = {**a, "flight": "UPS95 ", "alt_baro": "ground", "gs": 80, "baro_rate": 0, "lat": TPE[0] + .003, "lon": TPE[1] + .003}
        p = S.fly_plane(g, ap)                                 # 停在這裡、航線兩頭都不是這裡：不寫錯的航線
        self.assertEqual((p["ph"], p["org"], p["dst"]), ("gnd", None, None))
        S.fly_route = lambda cs, lat, lon: [{"code": "TPE", "name": "台北"}, {"code": "HKG", "name": "香港"}]   # 查到的是下一段
        h = {**a, "flight": "CPA451 ", "alt_baro": 6600, "baro_rate": -700, "track": 53, "lat": TPE[0] + .09, "lon": TPE[1] + .09}
        self.assertEqual(S.fly_plane(h, ap)["ph"], "arr")     # 順風邊往下降、機頭背著機場：是飛來的，不是剛起飛


class Midnight(unittest.TestCase):
    def test_next_day(self):
        """跨過半夜：預計時間少一天的補回來；同一班號今天、明天都在表上，天上那架只配給今天的"""
        from test_passkey import load_sentinel
        S = load_sentinel()
        now = time.time()
        S.FLY_FIDS_GET["TPE"] = lambda: [
            {"io": "dep", "fn": "CI61", "al": "中華航空", "sch": now - 3600, "est": now - 600, "pc": "FRA", "pl": "法蘭克福", "gate": "A5", "term": "", "st": "已飛", "type": ""},
            {"io": "dep", "fn": "CI61", "al": "中華航空", "sch": now + 22 * 3600, "est": now + 900, "pc": "FRA", "pl": "法蘭克福", "gate": "A5", "term": "", "st": "時間更改", "type": ""}]
        hit = {"rows": [], "busy": True, "done": False}
        S.fly_fids_pull("TPE", hit)
        self.assertEqual(hit["rows"][1]["est"], now + 900 + 86400)
        ap = S.fly_db()["TPE"]
        live = {"id": "abc", "fn": "CI61", "cs": "CAL61", "reg": "B-1", "t": "A359", "model": "A350-900", "alt": 3000, "spd": 500, "vr": 10,
                "d": 20, "eta": None, "trk": 230, "x": 0, "y": 0, "sq": "", "emg": False, "mil": False, "rare": False, "ph": "dep", "st": "剛起飛"}
        out = S.fly_merge(ap, hit["rows"], [live], "dep")
        self.assertEqual([o.get("live", False) for o in out], [True])     # 明天那班超過 12 小時不列，今天的配上天上那架
        hit["rows"][1]["est"] = hit["rows"][1]["sch"] = now + 3 * 3600     # 就算兩筆都在表上，也只配一筆
        out = S.fly_merge(ap, hit["rows"], [live], "dep")
        self.assertEqual(sum(1 for o in out if o.get("live")), 1)


class CargoHubs(unittest.TestCase):
    def test_city(self):
        """常飛過台灣的貨機轉運中心：地名寫中文"""
        from test_passkey import load_sentinel
        S = load_sentinel()
        self.assertEqual(S.fly_city("MEM"), "曼非斯")
        self.assertEqual(S.fly_city("LGG"), "列日")

    def test_world(self):
        """常用表沒有的機場：用資料檔裡的中文城市名"""
        from test_passkey import load_sentinel
        S = load_sentinel()
        self.assertEqual(S.fly_city("HOU"), "休士頓")
        self.assertEqual(S.fly_city("ZZZ"), "")


class BoardBits(unittest.TestCase):
    def test_bx_and_use(self):
        """行李轉盤／報到櫃檯的寫法、ATR 不算小飛機"""
        from test_passkey import load_sentinel
        S = load_sentinel()
        self.assertEqual(S.fly_bx(True, "04", "8"), "轉盤 4")
        self.assertEqual(S.fly_bx(False, "", "1A"), "櫃檯 1A")
        self.assertEqual(S.fly_bx(True, "", "8"), "")
        self.assertEqual(S.fly_use("B16858", "", "AT76", "", False), "客機")
        self.assertEqual(S.fly_use("N123AB", "", "C172", "A1", False), "小飛機")

    def test_rare(self):
        """少見：還沒記滿 7 天用固定的表；記滿後照這個機場實際看到的天數"""
        import time
        from test_passkey import load_sentinel
        S = load_sentinel()
        S.FLY["types"].pop("XXX", None); S.FLY_RARE_OK.pop("XXX", None)
        self.assertFalse(S.fly_rare("B77L", "XXX"))
        self.assertTrue(S.fly_rare("B763", "XXX"))
        days = [time.strftime("%Y%m%d", time.localtime(time.time() - i * 86400)) for i in range(10)]
        S.FLY["types"]["XXX"] = {"A339": set(days), "B763": set(days[:8]), "B744": set(days[:2])}
        S.FLY_RARE_OK.pop("XXX", None)
        self.assertFalse(S.fly_rare("A339", "XXX"))
        self.assertFalse(S.fly_rare("B763", "XXX"))
        self.assertTrue(S.fly_rare("B744", "XXX"))
        self.assertTrue(S.fly_rare("A388", "XXX"))

    def test_sched_cargo(self):
        """桃園機場客貨機班表：寫貨機的班次算貨機，看不懂的表不影響"""
        from test_passkey import load_sentinel
        S = load_sentinel()
        got = S.fly_sched_parse("班機性質,航空公司代碼,班次,預定時間\n貨機,CI,0123,0100\n客機,BR,0002,0200\n")
        self.assertEqual(got, {"CI123"})
        self.assertEqual(S.fly_sched_parse("a,b,c\n1,2,3\n"), set())
        S.FLY_SCHED["cargo"] = got
        self.assertTrue(S.fly_cargo("CI123"))
        self.assertFalse(S.fly_cargo("CI124"))
