"""相簿地名：景點要抓得到、地址照亞洲習慣由大到小排。只用 Python 內建模組。

地址資料是 2026-12-03 從 OpenStreetMap 的 Nominatim 實際抓回來的（只留地址那幾層）。"""
import os
import shutil
import tempfile
import time
import unittest

from test_passkey import S

TPE101 = {"category": "place", "type": "house", "name": "", "address": {"house_number": "7號", "road": "信義路五段", "neighbourhood": "西村里", "suburb": "信義區", "village": "信義商圈", "city": "臺北市", "country": "臺灣", "country_code": "tw"}}
SUNMOON = {"category": "highway", "type": "primary", "name": "中山路", "address": {"road": "中山路", "hamlet": "向山", "city_district": "水社村", "town": "魚池鄉", "county": "南投縣", "country": "臺灣", "country_code": "tw"}}
KIYOMIZU = {"category": "emergency", "type": "defibrillator", "name": "", "address": {"road": "常盤橋", "neighbourhood": "清水一丁目", "hamlet": "辰巳町", "suburb": "東山区", "city": "京都市", "province": "京都府", "country": "日本", "country_code": "jp"}}
BUND = {"category": "highway", "type": "cycleway", "name": "东岸绿道", "address": {"road": "东岸绿道", "quarter": "陆家嘴", "suburb": "陆家嘴街道", "city": "浦东新区", "state": "上海市", "country": "中国", "country_code": "cn"}}
GBG = {"category": "information", "type": "board", "name": "", "address": {"road": "삼청로", "quarter": "昌成洞", "suburb": "淸雲孝子洞", "borough": "鍾路區", "city": "首尔特别市", "country": "韩国 / 南韓", "country_code": "kr"}}
TST = {"category": "tourism", "type": "viewpoint", "name": "九龍公眾碼頭", "address": {"tourism": "九龍公眾碼頭", "road": "梳士巴利道", "quarter": "尖沙咀", "suburb": "油尖旺區", "region": "九龍", "city": "香港", "country": "中国", "country_code": "cn", "ISO3166-2-lvl3": "CN-HK"}}
MYEONG = {"category": "tourism", "type": "hotel", "name": "소테츠 프레사 인 서울 명동", "address": {"tourism": "소테츠 프레사 인 서울 명동", "house_number": "48", "road": "명동길", "quarter": "明洞2街", "suburb": "明洞", "borough": "中區", "city": "首尔特别市", "country": "韩国 / 南韓", "country_code": "kr"}}
FUZHOU = {"category": "tourism", "type": "museum", "name": "福建省非物质文化遗产博览苑", "address": {"tourism": "福建省非物质文化遗产博览苑", "road": "南后街", "suburb": "南街街道", "city": "鼓楼区", "state": "福建省", "ISO3166-2-lvl4": "CN-FJ", "country": "中国", "country_code": "cn"}}
BKK = {"category": "highway", "type": "footway", "name": "", "address": {"road": "สนามราชกิจ", "neighbourhood": "ท่าเตียน", "quarter": "大皇宫区", "suburb": "เขตพระนคร", "city": "曼谷", "country": "泰国;泰國", "country_code": "th"}}
ARUN = {"category": "place", "type": "house", "name": "", "address": {"house_number": "158", "road": "ถนนวังเดิม", "quarter": "แขวงวัดอรุณ", "suburb": "เขตบางกอกใหญ่", "city": "曼谷", "country": "泰国;泰國", "country_code": "th"}}
PATONG = {"category": "place", "type": "house", "name": "", "address": {"house_number": "162/4", "road": "ถนนราษฎร์อุทิศ200ปี 1", "town": "巴东", "city": "ตำบลป่าตอง", "county": "อำเภอกะทู้", "province": "普吉府", "country": "泰国;泰國", "country_code": "th"}}
HANOI = {"category": "amenity", "type": "restaurant", "name": "Nhà hàng Lục Thuỷ", "address": {"amenity": "Nhà hàng Lục Thuỷ", "house_number": "16", "road": "黎太祖街", "neighbourhood": "Tổ dân phố Hàng Trống 1", "suburb": "Phường Hoàn Kiếm", "city": "河内市", "country": "越南", "country_code": "vn"}}
ANGKOR = {"category": "tourism", "type": "attraction", "name": "សាលនៃអេកូ", "address": {"tourism": "សាលនៃអេកូ", "road": "ប្រាសាទអង្គរវត្ត ស្ពានហាល", "city": "暹粒市", "county": "សៀមរាប", "state": "暹粒省", "country": "柬埔寨", "country_code": "kh"}}
MANILA = {"category": "amenity", "type": "restaurant", "name": "Ristorante delle Mitre", "address": {"amenity": "Ristorante delle Mitre", "road": "General Luna Street", "city_block": "Barangay 655", "quarter": "王城", "city_district": "Fifth District", "city": "马尼拉;馬尼拉", "state_district": "Capital District", "region": "马尼拉大都会;馬尼拉大都會", "country": "菲律宾;菲律賓", "country_code": "ph"}}
BALI = {"category": "highway", "type": "primary", "name": "Jalan Raya Ubud", "address": {"road": "Jalan Raya Ubud", "suburb": "乌布", "town": "乌布", "region": "吉安雅", "state": "巴厘省", "country": "印度尼西亚 / 印度尼西亞", "country_code": "id"}}
ASAKUSA = {"category": "information", "type": "map", "name": "西境内案内図", "address": {"information": "西境内案内図", "administrative": "浅草二丁目", "quarter": "浅草", "city": "臺東區", "ISO3166-2-lvl4": "JP-13", "country": "日本", "country_code": "jp"}}
KOBE = {"category": "highway", "type": "primary", "name": "", "address": {"suburb": "中央区", "city": "神户市", "province": "兵库县/兵庫縣", "ISO3166-2-lvl4": "JP-28", "country": "日本", "country_code": "jp"}}
NAGOYA = {"category": "highway", "type": "primary", "name": "", "address": {"quarter": "椿町", "suburb": "中村区", "city": "名古屋市", "province": "爱知县", "ISO3166-2-lvl4": "JP-23", "country": "日本", "country_code": "jp"}}
BUSAN = {"category": "natural", "type": "beach", "name": "海雲台沙灘", "address": {"natural": "海雲台沙灘", "road": "해운대해변로", "suburb": "佑1洞", "borough": "海雲臺區", "city": "釜山廣域市", "country": "韩国 / 南韓", "country_code": "kr"}}
HCMC = {"category": "amenity", "type": "hospital", "name": "Bệnh viện Răng Hàm Mặt", "address": {"amenity": "Bệnh viện Răng Hàm Mặt", "house_number": "263 - 265", "road": "陈兴道路", "neighbourhood": "Khu phố 15", "suburb": "梂翁領", "city": "胡志明市", "ISO3166-2-lvl4": "VN-SG", "country": "越南", "country_code": "vn"}}
BENTHANH = {"category": "shop", "type": "florist", "name": "", "address": {"road": "Công trường Quách Thị Trang", "neighbourhood": "Khu phố 1", "suburb": "濱城坊", "city": "胡志明市", "ISO3166-2-lvl4": "VN-SG", "country": "越南", "country_code": "vn"}}
TPE_T2 = {"category": "highway", "type": "bus_stop", "name": "桃園機場第2航廈;桃園機場第二航廈", "address": {"highway": "桃園機場第2航廈;桃園機場第二航廈", "house_number": "9", "road": "航站南路", "suburb": "埔心里", "town": "大園區", "city": "桃園市", "ISO3166-2-lvl4": "TW-TAO", "country": "臺灣", "country_code": "tw"}}
PARIS = {"category": "highway", "type": "elevator", "name": "", "address": {"road": "Avenue Gustave Eiffel", "quarter": "格罗斯卡尤街区", "suburb": "第七区;第七區", "city_district": "巴黎", "city": "巴黎", "state": "法兰西岛大区;法蘭西島大區", "country": "法国;法國", "country_code": "fr"}}


class Address(unittest.TestCase):
    def test_asia_big_to_small(self):
        self.assertEqual(S.alb_place_fmt(TPE101, "台北101")["a"], "台北市信義區信義路五段")
        self.assertEqual(S.alb_place_fmt(SUNMOON, "向山遊客中心")["a"], "南投縣魚池鄉水社村中山路")
        self.assertEqual(S.alb_place_fmt(KIYOMIZU, "清水寺")["a"], "京都府京都市東山區清水一丁目")      # 日本不寫路名
        self.assertEqual(S.alb_place_fmt(BUND, "外灘")["a"], "上海市浦東新區陸家嘴街道東岸綠道")      # 「陸家嘴」已經在「陸家嘴街道」裡
        self.assertEqual(S.alb_place_fmt(GBG, "景福宮")["a"], "首爾特別市鍾路區清雲孝子洞昌成洞")     # 韓文的路名不混進來；舊字形「淸」寫成台灣的「清」（2026-12-04 使用者要求）
        p = S.alb_place_fmt(TST)
        self.assertEqual((p["n"], p["a"], p["cc"]), ("九龍公眾碼頭", "香港九龍油尖旺區尖沙咀梳士巴利道", "HK"))

    def test_city_missing(self):
        """大陸常把「區」放在城市欄、沒有地級市：地址補上另外查到的城市（三坊七巷那張少了「福州市」）"""
        self.assertEqual(S.alb_place_fmt(FUZHOU, "三坊七巷", "福州")["a"], "福建省福州市鼓樓區南街街道南後街")
        self.assertEqual(S.alb_place_fmt(BUND, "外灘", "上海")["a"], "上海市浦東新區陸家嘴街道東岸綠道")   # 已經有就不重複
        self.assertEqual(S.alb_place_fmt(KIYOMIZU, "清水寺", "京都")["a"], "京都府京都市東山區清水一丁目")
        self.assertEqual(S.alb_place_fmt(FUZHOU, "三坊七巷", "台江區")["a"], "福建省鼓樓區南街街道南後街")   # 只查到區：不亂補

    def test_southeast_asia(self):
        """泰國、越南這些地方：每一層挑有中文的，泰文、越南文、高棉文、英文不混進來，由大到小用「・」隔開（2026-12-03 實際抓的資料）"""
        def f(j, poi=""):
            p = S.alb_place_fmt(j, poi)
            return p["n"], p["a"], p["c"]
        self.assertEqual(f(BKK), ("大皇宮區", "曼谷・大皇宮區", "曼谷"))
        self.assertEqual(f(BKK, "大皇宮"), ("大皇宮", "曼谷・大皇宮區", "曼谷"))
        self.assertEqual(f(ARUN), ("曼谷", "泰國", "曼谷"))
        self.assertEqual(f(PATONG), ("巴東", "普吉府・巴東", "巴東"))
        self.assertEqual(f(HANOI), ("河內市", "越南", "河內市"))       # 路名不寫（2026-12-04 使用者要求：越南、泰國的路名台灣人不認得）
        self.assertEqual(f(ANGKOR), ("暹粒市", "暹粒省・暹粒市", "暹粒市"))      # 高棉文的景點名稱不用
        self.assertEqual(f(ANGKOR, "吳哥窟"), ("吳哥窟", "暹粒省・暹粒市", "暹粒市"))
        self.assertEqual(f(MANILA), ("王城", "馬尼拉大都會・王城", "馬尼拉"))
        self.assertEqual(f(BALI), ("烏布", "巴釐省・吉安雅・烏布", "烏布"))

    def test_japan(self):
        """日本：簡體、日本新字體都換成台灣用字；東京 23 區的地址資料沒有「東京都」，照都道府縣代碼補上（2026-12-03 實際抓的資料）"""
        self.assertEqual(S.alb_place_fmt(ASAKUSA, "淺草寺")["a"], "東京都台東區淺草")
        self.assertEqual(S.alb_place_fmt(KOBE)["a"], "兵庫縣神戶市中央區")
        yoko = {"quarter": "港町", "neighbourhood": "港町一丁目", "suburb": "中区", "city": "横滨市", "province": "神奈川縣", "region": "北海道地方", "country_code": "jp"}
        self.assertEqual(S.alb_place_fmt({"address": yoko})["a"], "神奈川縣橫濱市中區港町一丁目")   # 不寫「港町港町一丁目」、不寫「…地方」
        p = S.alb_place_fmt(NAGOYA)
        self.assertEqual((p["n"], p["a"], p["c"]), ("中村區", "愛知縣名古屋市中村區椿町", "名古屋市"))

    def test_korea_city(self):
        """韓國的「特別市」「廣域市」：城市分組寫「首爾」「釜山」，不是「首爾特別」「釜山廣域」"""
        self.assertEqual(S.alb_city_name(GBG), "首尔")
        self.assertEqual(S.alb_city_name(BUSAN), "釜山")
        self.assertEqual(S.alb_city_name(MYEONG), "首尔")
        self.assertEqual(S.alb_city_name({"address": {"city": "世宗特別自治市"}}), "世宗")
        self.assertEqual(S.alb_city_name(KIYOMIZU), "京都")

    def test_tai(self):
        """「臺」一律寫「台」（台灣習慣；2026-12-03 使用者要求）：台北、台東區、海雲台"""
        self.assertEqual(S.alb_place_fmt(BUSAN)["a"], "釜山廣域市海雲台區佑1洞")
        p = S.alb_place_fmt(TPE101)
        self.assertNotIn("臺", p["n"] + p["a"] + p["c"])

    def test_trail(self):
        """登山步道：地圖資料把它當成一條路（「象山永春崗步道」），以前只寫「信義區」"""
        xs = {"category": "tourism", "type": "viewpoint", "name": "", "address": {"road": "象山永春崗步道", "suburb": "信義區", "city": "臺北市", "country": "臺灣", "country_code": "tw"}}
        p = S.alb_place_fmt(xs)
        self.assertEqual((p["n"], p["a"]), ("象山永春崗步道", "台北市信義區象山永春崗步道"))
        fw = {"category": "highway", "type": "footway", "name": "象山親山步道", "address": {"road": "象山親山步道", "suburb": "信義區", "city": "臺北市", "country_code": "tw"}}
        self.assertEqual(S.alb_place_fmt(fw)["n"], "象山親山步道")
        road = {"category": "highway", "type": "primary", "name": "信義路五段", "address": {"road": "信義路五段", "suburb": "信義區", "city": "臺北市", "country_code": "tw"}}
        self.assertEqual(S.alb_place_fmt(road)["n"], "信義區")              # 一般的路不算

    def test_vietnam_ward(self):
        """越南的坊、社：地圖上的「中文名」是越南的喃字（「梂翁領」＝Cầu Ông Lãnh），台灣人看不懂，標題、地址都不用（2026-12-03 使用者回報）"""
        def f(j):
            p = S.alb_place_fmt(j)
            return p["n"], p["a"], p["c"]
        self.assertEqual(f(HCMC), ("胡志明市", "越南", "胡志明市"))     # 路名不寫（2026-12-04 使用者要求）
        self.assertEqual(f(BENTHANH), ("胡志明市", "越南", "胡志明市"))
        self.assertEqual(S.alb_place_fmt(BENTHANH, "", "胡志明")["n"], "胡志明")      # 標題跟城市分組寫法一樣（以前敘述寫「胡志明市」、地點寫「胡志明」）

    def test_tw_village(self):
        """台灣的「里」「村」太小、沒人認得，不當標題，用鄉鎮市區（桃園機場第二航廈外面原本寫「埔心里」）"""
        p = S.alb_place_fmt(TPE_T2)
        self.assertEqual((p["n"], p["a"]), ("大園區", "桃園市大園區埔心里航站南路"))

    def test_no_spot(self):
        p = S.alb_place_fmt(TPE101)                   # 沒有景點：標題是區，地址還是完整的
        self.assertEqual((p["n"], p["a"], p["c"]), ("信義區", "台北市信義區信義路五段", "台北市"))

    def test_hotel_not_spot(self):
        self.assertEqual(S.alb_place_fmt(MYEONG)["n"], "明洞")        # 飯店、小店不當地點名稱

    def test_multi_value(self):
        p = S.alb_place_fmt(PARIS, "艾菲爾鐵塔")         # 「第七区;第七區」這種一欄好幾個寫法的只留一個
        self.assertNotIn(";", p["a"])
        self.assertEqual(p["a"], "第七區・巴黎・法蘭西島大區")
        self.assertEqual(S.alb_place_fmt(PARIS)["n"], "第七區")
        self.assertEqual(S.alb_place_fmt(GBG)["a"].count("韓"), 0)


SEP = {"type": "sep"}


def node(tags, lat, lon):
    return {"type": "node", "lat": lat, "lon": lon, "tags": tags}


def way(tags, lat, lon, half=0.0002, typ="way"):
    return {"type": typ, "bounds": {"minlat": lat - half, "minlon": lon - half, "maxlat": lat + half, "maxlon": lon + half}, "tags": tags}


class Pick(unittest.TestCase):
    """Overpass 回來的資料：{"type": "sep"} 前面是站在它範圍裡面的，後面是 300 公尺內的（2026-12-03 真實查詢清水寺、淺草寺、伏見稻荷的樣子）"""
    LA, LO = 34.9948, 135.7851

    def pick(self, els, cc="JP"):
        return S.alb_poi_pick(els, self.LA, self.LO, cc)

    def test_inside_beats_station(self):
        els = [way({"amenity": "place_of_worship", "name": "清水寺"}, self.LA, self.LO, 0.002), SEP,
               node({"railway": "station", "name": "清水五条"}, self.LA + 0.0003, self.LO)]
        self.assertEqual(self.pick(els), "清水寺")

    def test_airport(self):
        """在機場裡：寫整個機場的名字，不寫航廈、登機廊廳（機場範圍好幾公里也一樣）"""
        la, lo = 25.0760, 121.2270
        els = [way({"aeroway": "aerodrome", "wikidata": "Q15296", "name": "台灣桃園國際機場"}, la, lo, 0.02),
               way({"aeroway": "terminal", "name": "第三航廈北登機廊廳"}, la, lo, 0.0008), SEP,
               node({"aeroway": "terminal", "name": "第二航廈"}, la + 0.001, lo)]
        self.assertEqual(S.alb_poi_pick(els, la, lo, "TW"), "台灣桃園國際機場")

    def test_inside_biggest(self):
        hall = way({"building": "shrine", "historic": "yes", "wikidata": "Q107020576", "name": "本堂"}, self.LA, self.LO, 0.0002)
        temple = way({"amenity": "place_of_worship", "historic": "yes", "tourism": "attraction", "wikidata": "Q221716", "name": "清水寺"}, self.LA, self.LO, 0.002)
        heritage = way({"historic": "heritage", "wikidata": "Q874027", "name": "古都京都の文化財"}, self.LA, self.LO, 0.2, "relation")
        self.assertEqual(self.pick([hall, temple, heritage, SEP]), "清水寺")

    def test_inside_by_shape(self):
        """伺服器沒把範圍算進「在裡面」（北京故宮）：自己用形狀判斷，不能量到外牆、輸給旁邊的小景點（2026-12-04 地名稽核寫成「陳獨秀故居」）"""
        la, lo = 39.9163, 116.3972
        ring = [{"lat": la + dy, "lon": lo + dx} for dy, dx in ((-.004, -.005), (-.004, .004), (.007, .004), (.007, -.005), (-.004, -.005))]
        palace = {"type": "way", "bounds": {"minlat": la - .004, "minlon": lo - .005, "maxlat": la + .007, "maxlon": lo + .004}, "geometry": ring,
                  "tags": {"tourism": "attraction", "wikidata": "Q80290", "name": "故宫"}}
        house = node({"tourism": "museum", "name": "陈独秀故居"}, la, lo + .0012)
        self.assertEqual(S.alb_poi_pick([SEP, house, palace], la, lo, "CN"), "故宮")

    def test_kana(self):
        """日文假名的名字（「東京タワー」）：先問維基數據的中文名；問不到才用日文（2026-12-04 地名稽核）"""
        keep = S.alb_wikidata_zh
        try:
            tower = way({"man_made": "tower", "tourism": "attraction", "wikidata": "Q186309", "name": "東京タワー"}, self.LA, self.LO, 0.0006)
            S.alb_wikidata_zh = lambda q, cc="": "東京鐵塔" if q == "Q186309" else ""
            self.assertEqual(self.pick([tower, SEP]), "東京鐵塔")
            S.alb_wikidata_zh = lambda q, cc="": ""
            self.assertEqual(self.pick([tower, SEP]), "東京タワー")
            park = way({"leisure": "park", "name": "芝公園"}, self.LA, self.LO, 0.003)
            self.assertEqual(self.pick([tower, park, SEP]), "芝公園")                     # 有中文名的先用
        finally:
            S.alb_wikidata_zh = keep

    def test_tw_name(self):
        """台灣叫法表（data/poi_tw.tsv）：照維基數據編號換（金邊的「皇宮」→「金邊王宮」），同名的別的地方不換（2026-12-04 使用者選的叫法）"""
        keep = S.ALB.get("poi_tw")
        try:
            S.ALB["poi_tw"] = {"Q420618": "金邊王宮"}
            palace = way({"historic": "palace", "tourism": "attraction", "wikidata": "Q420618", "name": "皇宫"}, self.LA, self.LO, 0.001)
            self.assertEqual(self.pick([palace, SEP], "KH"), "金邊王宮")
            other = way({"historic": "palace", "tourism": "attraction", "wikidata": "Q1", "name": "皇宫"}, self.LA, self.LO, 0.001)
            self.assertEqual(self.pick([other, SEP], "KH"), "皇宮")
        finally:
            S.ALB["poi_tw"] = keep

    def test_mall_en(self):
        """站在沒中文名的商場裡：寫英文名，越南文那段拿掉；附近的商場不算（2026-12-04 胡志明 Vincom Megamall 裡的照片寫成 150 公尺外的安富站，使用者同意用英文）"""
        mall = way({"shop": "mall", "name": "Vincom Megamall Thảo Điền"}, self.LA, self.LO, 0.001)
        station = node({"railway": "station", "wikidata": "Q60314166", "name": "An Phú", "name:zh": "安富站"}, self.LA, self.LO + 0.0014)
        self.assertEqual(self.pick([mall, SEP, station], "VN"), "Vincom Megamall")
        self.assertEqual(self.pick([SEP, station, way({"shop": "mall", "name": "Vincom Megamall Thảo Điền"}, self.LA, self.LO + 0.004, 0.0005)], "VN"), "安富站附近")
        self.assertEqual(self.pick([way({"shop": "mall", "name": "เซ็นทรัล"}, self.LA, self.LO, 0.001), SEP, station], "TH"), "安富站附近")   # 只有泰文：不用
        self.assertEqual(self.pick([way({"shop": "mall", "name": "暹羅百麗宮", "name:en": "Siam Paragon"}, self.LA, self.LO, 0.001), SEP], "TH"), "暹羅百麗宮")   # 有中文名照舊用中文

    def test_ovp_failover(self):
        """景點伺服器第一台沒回應就換下一台，失敗的那台十分鐘內先跳過（2026-12-04 使用者同意用其他網站查）"""
        import io
        import json as _j
        import urllib.request as ur
        asked, keep = [], (S.ALB_OVP, S.ALB_OVP_MORE, ur.urlopen, dict(S.ALB_WXF), os.environ.get("SENTINEL_ALB_OVP"))

        def fake(req, timeout=0):
            asked.append(req.full_url)
            if "one" in req.full_url:
                raise OSError("502")
            return io.BytesIO(_j.dumps({"elements": [way({"tourism": "museum", "name": "故宫"}, self.LA, self.LO, 0.001), SEP]}).encode())
        try:
            S.ALB_OVP, S.ALB_OVP_MORE, ur.urlopen = "https://one/api", ("https://two/api",), fake
            os.environ["SENTINEL_ALB_OVP"] = "test"
            S.ALB_WXF.clear()
            self.assertEqual(S.alb_poi_near(self.LA, self.LO, "CN"), "故宮")
            self.assertEqual(asked, ["https://one/api", "https://two/api"])
            asked.clear()
            self.assertEqual(S.alb_poi_near(self.LA, self.LO, "CN"), "故宮")
            self.assertEqual(asked, ["https://two/api"])                              # 剛失敗的那台先跳過
        finally:
            S.ALB_OVP, S.ALB_OVP_MORE, ur.urlopen = keep[:3]
            S.ALB_WXF.clear()
            S.ALB_WXF.update(keep[3])
            if keep[4] is None:
                os.environ.pop("SENTINEL_ALB_OVP", None)
            else:
                os.environ["SENTINEL_ALB_OVP"] = keep[4]

    def test_wikidata_down(self):
        """維基數據沒回應（太頻繁被擋）：不能跳過博物館挑旁邊的公園，要當作伺服器沒回應、一小時後再問（2026-12-04 胡志明戰爭遺跡博物館）"""
        keep, tw = S.alb_wikidata_zh, S.ALB.get("poi_tw")
        S.ALB["poi_tw"] = {}                                                     # 不靠台灣叫法表（博物館已經在表裡）
        try:
            museum = way({"tourism": "museum", "wikidata": "Q703871", "name": "Bảo tàng Chứng tích Chiến tranh"}, self.LA, self.LO, 0.0004)
            park = way({"leisure": "park", "name": "Công viên 30 Tháng 4", "name:zh": "4月30日公园"}, self.LA, self.LO + 0.002, 0.0004)
            S.alb_wikidata_zh = lambda q, cc="": None
            self.assertIsNone(self.pick([museum, park, SEP], "VN"))
            S.alb_wikidata_zh = lambda q, cc="": "戰爭遺跡博物館"
            self.assertEqual(self.pick([museum, park, SEP], "VN"), "戰爭遺跡博物館")
        finally:
            S.alb_wikidata_zh, S.ALB["poi_tw"] = keep, tw

    def test_wikidata_cache(self):
        """問到的維基數據中文名記在地名檔，同一個景點不重問；被擋過一分鐘內不再問"""
        keep = (S.ALB_PL["d"], dict(S.ALB_WXF), os.environ.pop("SENTINEL_ALB_GEO", None))
        try:
            S.ALB_PL["d"], S.ALB_WXF["wd"] = {"qQ703871": "戰爭遺跡博物館"}, 0
            self.assertEqual(S.alb_wikidata_zh("Q703871", "VN"), "戰爭遺跡博物館")
            S.ALB_PL["d"]["qQ10800886"] = "聖斐理伯宗徒堂 (胡志明市)"                 # 區分同名的括號拿掉（2026-12-04 使用者回報）
            self.assertEqual(S.alb_wikidata_zh("Q10800886", "VN"), "聖斐理伯宗徒堂")
            self.assertEqual(S.alb_wd_trim("（某某）"), "（某某）")                     # 整個名字就是括號的不動
            S.ALB_WXF["wd"] = time.time()
            self.assertIsNone(S.alb_wikidata_zh("Q1", "VN"))                       # 剛被擋過：不連網，直接說沒回應
        finally:
            S.ALB_PL["d"] = keep[0]
            S.ALB_WXF.clear()
            S.ALB_WXF.update(keep[1])
            if keep[2] is not None:
                os.environ["SENTINEL_ALB_GEO"] = keep[2]

    def test_alias(self):
        """台灣比較知道的叫法：「扯旗山」寫「太平山」、聖保祿教堂遺址寫「大三巴」（2026-12-04 使用者選的）"""
        self.assertEqual(self.pick([way({"natural": "peak", "name": "扯旗山"}, self.LA, self.LO, 0.003), SEP], "HK"), "太平山")
        ruin = way({"historic": "ruins", "tourism": "attraction", "name": "聖保祿學院天主之母教堂遺址"}, self.LA, self.LO, 0.0005)
        self.assertEqual(self.pick([ruin, SEP], "MO"), "大三巴")

    def test_park_with_tourism(self):
        """公園也標了景點（戰神廣場）：站在鐵塔底下要寫鐵塔"""
        park = way({"leisure": "park", "tourism": "attraction", "name": "Champ de Mars", "name:zh-Hant": "戰神廣場"}, self.LA, self.LO, 0.005)
        tower = way({"man_made": "tower", "tourism": "attraction", "name": "Tour Eiffel", "name:zh-Hant": "艾菲爾鐵塔"}, self.LA, self.LO, 0.0006)
        self.assertEqual(self.pick([park, tower, SEP], "FR"), "艾菲爾鐵塔")
        self.assertEqual(self.pick([park, SEP, tower], "FR"), "艾菲爾鐵塔")

    def test_spot_beats_station(self):
        els = [SEP, node({"railway": "station", "name": "某某站"}, self.LA + 0.0010, self.LO),
               node({"tourism": "attraction", "name": "某景點"}, self.LA + 0.0015, self.LO)]
        self.assertEqual(self.pick(els), "某景點附近")
        els[1]["lat"] = self.LA + 0.0002                   # 人就在車站旁邊：車站
        self.assertEqual(self.pick(els), "某某站")

    def test_small_things_skipped(self):
        els = [SEP, node({"tourism": "information", "name": "境内案内図"}, self.LA, self.LO),
               node({"tourism": "artwork", "name": "出世大黒天"}, self.LA, self.LO),
               node({"historic": "boundary_stone", "name": "境界標"}, self.LA, self.LO),
               node({"historic": "memorial", "name": "常夜燈"}, self.LA, self.LO),
               way({"tourism": "hotel", "building": "yes", "wikidata": "Q111866085", "name": "旅館浅草指月"}, self.LA, self.LO),
               way({"natural": "water", "name": "Koi Fish Pond"}, self.LA, self.LO)]
        self.assertEqual(self.pick(els), "")

    def test_big_area_last(self):
        park = way({"boundary": "national_park", "name": "太魯閣國家公園"}, self.LA, self.LO, 0.3, "relation")
        self.assertEqual(self.pick([park, SEP], "TW"), "太魯閣國家公園")
        self.assertEqual(self.pick([park, SEP, node({"natural": "waterfall", "name": "某瀑布"}, self.LA + 0.001, self.LO)], "TW"), "某瀑布附近")

    def test_park_vs_near(self):
        park = way({"leisure": "park", "name": "某公園"}, self.LA, self.LO, 0.003)
        self.assertEqual(self.pick([park, SEP, node({"tourism": "museum", "name": "某博物館"}, self.LA + 0.0020, self.LO)]), "某公園")
        self.assertEqual(self.pick([park, SEP, node({"tourism": "museum", "name": "某博物館"}, self.LA + 0.0004, self.LO)]), "某博物館")

    def test_sea_name(self):
        """泰國的寺廟只有泰文名、沒維基數據：不用；有中文名就用"""
        els = [SEP, node({"amenity": "place_of_worship", "name": "วัดเล็ก"}, 13.7437, 100.4888),
               node({"tourism": "attraction", "name": "วัดอรุณราชวราราม", "name:zh": "郑王庙"}, 13.7440, 100.4888)]
        self.assertEqual(S.alb_poi_pick(els, 13.7437, 100.4888, "TH"), "鄭王廟")

    def test_shopping_area(self):
        """商圈、夜市（西門町是商業區、士林夜市是零售區，都有維基數據）：站在裡面就寫它；附近 100 公尺內有地標時寫地標"""
        ximen = way({"landuse": "commercial", "name": "西門町", "wikidata": "Q63227"}, self.LA, self.LO, 0.003)
        self.assertEqual(self.pick([ximen, SEP], "TW"), "西門町")
        self.assertEqual(self.pick([way({"landuse": "retail", "name": "士林夜市", "wikidata": "Q697118"}, self.LA, self.LO, 0.002), SEP], "TW"), "士林夜市")
        self.assertEqual(self.pick([ximen, SEP, way({"historic": "building", "name": "西門紅樓", "wikidata": "Q7304386"}, self.LA + 0.0004, self.LO)], "TW"), "西門紅樓")
        self.assertEqual(self.pick([way({"landuse": "commercial", "name": "某商業區"}, self.LA, self.LO, 0.003), SEP], "TW"), "")   # 沒維基數據的一般商業區不算
        temple = {"type": "way", "tags": {"amenity": "place_of_worship", "name": "台北天后宮", "wikidata": "Q2313150"},
                  "geometry": [{"lat": self.LA - 0.00055, "lon": self.LO - 0.0002}, {"lat": self.LA - 0.00055, "lon": self.LO + 0.0002}]}   # 61 公尺（2026-12-03 西門町徒步區實測抓成它）
        self.assertEqual(self.pick([ximen, SEP, temple], "TW"), "西門町")    # 站在商圈裡：旁邊的廟要 50 公尺內才算
        self.assertEqual(self.pick([SEP, node({"place": "quarter", "name": "旺角", "wikidata": "Q1207691"}, self.LA + 0.001, self.LO)], "HK"), "旺角")

    def test_temple_heritage(self):
        """寺廟、神社範圍常一起標「文化遺產」「保護區」：照寺廟算，不能排到最後被池子、舞台搶走（2026-12-04 金閣寺、嚴島神社實際資料）"""
        pond = way({"natural": "water", "name": "鏡湖池"}, self.LA + 0.0004, self.LO, 0.0004, "relation")
        kinkaku = way({"amenity": "place_of_worship", "historic": "heritage", "heritage": "1", "landuse": "religious", "name": "金閣寺", "wikidata": "Q270983"}, self.LA, self.LO, 0.002)
        self.assertEqual(self.pick([kinkaku, SEP, pond]), "金閣寺")
        stage = way({"amenity": "stage", "building": "shrine", "name": "能舞台", "wikidata": "Q134598528"}, self.LA + 0.0002, self.LO, 0.0001)
        itsuku = way({"boundary": "protected_area", "heritage": "1", "landuse": "religious", "protect_class": "22", "name": "嚴島神社", "wikidata": "Q191763"}, self.LA, self.LO, 0.0015)
        self.assertEqual(self.pick([itsuku, SEP, stage]), "嚴島神社")
        reserve = way({"boundary": "protected_area", "name": "某保護區"}, self.LA, self.LO, 0.0015)   # 一般的保護區照舊排最後
        self.assertEqual(self.pick([reserve, SEP, stage]), "能舞台")
        kyoto = way({"historic": "heritage", "heritage": "1", "name": "古京都遺址", "wikidata": "Q874027"}, self.LA, self.LO, 0.0015)
        self.assertEqual(self.pick([kyoto, SEP, stage]), "能舞台")    # 只是文化遺產的一大片照舊排最後

    def test_big_park(self):
        """公園可以很大（奈良公園外框 5 公里）：超過 3 公里也照公園算，不被 24 公尺外的小庭園搶走；國家公園、保護區照舊排最後"""
        nara = way({"leisure": "park", "name": "奈良公園", "wikidata": "Q1186358"}, self.LA, self.LO, 0.017)
        garden = way({"leisure": "garden", "name": "甍庭園"}, self.LA + 0.0004, self.LO, 0.0002)
        self.assertEqual(self.pick([nara, SEP, garden]), "奈良公園")
        self.assertEqual(self.pick([way({"leisure": "park", "name": "某大公園"}, self.LA, self.LO, 0.04), SEP, garden]), "甍庭園")   # 超過 10 公里照舊排最後

    def test_bridge_not_over_park(self):
        """站在公園裡：旁邊的一般橋、碼頭、街區再近也不蓋過公園（魚尾獅公園旁的海濱橋、紅燈碼頭）；有景點標記的橋照舊算"""
        park = way({"leisure": "park", "name": "魚尾獅公園", "wikidata": "Q3305442"}, self.LA, self.LO, 0.0008)
        bridge = way({"man_made": "bridge", "name": "海濱橋", "wikidata": "Q7393996"}, self.LA + 0.0003, self.LO, 0.0001)
        pier = node({"place": "neighbourhood", "name": "紅燈碼頭", "wikidata": "Q5132956"}, self.LA + 0.0002, self.LO)
        self.assertEqual(self.pick([park, SEP, bridge, pier], "SG"), "魚尾獅公園")
        bridge["tags"]["tourism"] = "attraction"
        self.assertEqual(self.pick([park, SEP, bridge, pier], "SG"), "海濱橋")

    def test_peak_not_inside_park(self):
        """沒站在公園裡：旁邊的山頂照距離算，不輸給更遠一點的電台（太平山頂 16 公尺的扯旗山、22 公尺的無線電台，2026-12-04 稽核）"""
        peak = node({"natural": "peak", "name": "扯旗山", "wikidata": "Q17541"}, self.LA + 0.000144, self.LO)
        radio = way({"building": "yes", "man_made": "tower", "name": "山頂無線電台"}, self.LA + 0.0003, self.LO, 0.0001)
        self.assertEqual(self.pick([SEP, peak, radio], "HK"), "太平山")

    def test_mall_building(self):
        """有維基數據的商場大樓照商場算：站在雙子星塔下面的陽光廣場、2 公尺外就是塔，寫塔（2026-12-04 稽核）；旁邊沒地標照舊寫商場"""
        suria = way({"building": "yes", "shop": "mall", "name": "陽光廣場", "wikidata": "Q1306924"}, self.LA, self.LO, 0.0015)
        towers = {"type": "way", "tags": {"building": "office", "tourism": "attraction", "name": "雙子星塔", "wikidata": "Q83063"},
                  "geometry": [{"lat": self.LA + 0.00002, "lon": self.LO - 0.0005}, {"lat": self.LA + 0.00002, "lon": self.LO + 0.0005}]}
        self.assertEqual(self.pick([suria, SEP, towers], "MY"), "雙子星塔")
        self.assertEqual(self.pick([suria, SEP], "MY"), "陽光廣場")
        tower101 = way({"building": "yes", "name": "台北101", "wikidata": "Q48467"}, self.LA, self.LO, 0.0004)   # 沒標商場的大樓照舊是地標
        self.assertEqual(self.pick([tower101, SEP, node({"tourism": "attraction", "name": "某觀景台"}, self.LA + 0.0001, self.LO)], "TW"), "台北101")

    def test_relation_box_not_inside(self):
        """斜斜長長的公園（關係，只有外框）：外框蓋到街上、伺服器沒算站在裡面，不能量成 0 公尺（九月二十三日公園外的麵包店，2026-12-04 使用者回報）"""
        park = {"type": "relation", "tags": {"leisure": "park", "name": "9月23日公園", "wikidata": "Q10752046"},
                "bounds": {"minlat": self.LA - 0.0035, "minlon": self.LO - 0.0022, "maxlat": self.LA + 0.0003, "maxlon": self.LO + 0.0055}}
        self.assertEqual(self.pick([SEP, park], "VN"), "")
        small = way({"leisure": "park", "name": "某小公園", "wikidata": "Q1"}, self.LA + 0.0006, self.LO, 0.0002, "relation")   # 外框外面 44 公尺：照舊量到外框
        self.assertEqual(self.pick([SEP, small], "VN"), "某小公園")
        lane = {"type": "relation", "tags": {"amenity": "marketplace", "tourism": "attraction", "name": "薩彭巷市場", "wikidata": "Q139293171"},
                "bounds": {"minlat": self.LA - 0.0057, "minlon": self.LO - 0.0066, "maxlat": self.LA - 0.0001, "maxlon": self.LO - 0.0001}}
        road = {"type": "way", "tags": {"highway": "primary", "tourism": "attraction", "name": "ถนนเยาวราช", "wikidata": "Q1518029"},
                "geometry": [{"lat": self.LA + 0.00007, "lon": self.LO - 0.003}, {"lat": self.LA + 0.00007, "lon": self.LO + 0.003}]}
        S.ALB["poi_tw"] = {"Q1518029": "曼谷唐人街"}
        try:                                        # 1 公里長的市場外框外面幾公尺：照中心算，不蓋過正站著的耀華力路（2026-12-04 使用者回報）
            self.assertEqual(self.pick([SEP, lane, road], "TH"), "曼谷唐人街")
        finally:
            S.ALB["poi_tw"] = None

    def test_near_suffix(self):
        """沒站在景點裡、又超過 50 公尺：寫「某某附近」，不要看起來像去過（7-Eleven 寫成旁邊的教堂，2026-12-04 使用者同意）；
        站在裡面、50 公尺內、街區的中心點都不加"""
        church = way({"amenity": "place_of_worship", "name": "聖斐理伯宗徒堂", "wikidata": "Q10800886"}, self.LA + 0.0008, self.LO, 0.0001)
        self.assertEqual(self.pick([SEP, church], "VN"), "聖斐理伯宗徒堂附近")          # 外框邊 78 公尺
        church = way({"amenity": "place_of_worship", "name": "聖斐理伯宗徒堂", "wikidata": "Q10800886"}, self.LA + 0.0004, self.LO, 0.0001)
        self.assertEqual(self.pick([SEP, church], "VN"), "聖斐理伯宗徒堂")              # 33 公尺：就在旁邊
        self.assertEqual(self.pick([way({"amenity": "place_of_worship", "name": "聖斐理伯宗徒堂"}, self.LA, self.LO, 0.0004), SEP], "VN"), "聖斐理伯宗徒堂")   # 站在裡面
        self.assertEqual(self.pick([SEP, node({"place": "quarter", "name": "旺角", "wikidata": "Q1207691"}, self.LA + 0.001, self.LO)], "HK"), "旺角")   # 街區中心 111 公尺

    def test_gps_tie(self):
        """差不到 10 公尺的兩條街分不出來：寫比較長的（道頓堀 3 公尺、戎橋筋商店街 3 公尺，2026-12-04 實際資料）"""
        def street(nm, half, dla):
            return {"type": "way", "tags": {"highway": "pedestrian", "tourism": "attraction", "name": nm},
                    "geometry": [{"lat": self.LA + dla, "lon": self.LO - half}, {"lat": self.LA + dla, "lon": self.LO + half}]}
        els = [SEP, street("戎橋筋商店街", 0.0008, 0.000026), street("道頓堀", 0.003, -0.000028)]
        self.assertEqual(self.pick(els), "道頓堀")
        self.assertEqual(self.pick([SEP, street("戎橋筋商店街", 0.0008, 0.000026), street("道頓堀", 0.003, -0.0002)]), "戎橋筋商店街")   # 差 20 公尺：近的

    def test_plaque(self):
        """只是一個點的古蹟（石碑、原址牌子）要很近才算，不然寫旁邊真正的景點"""
        stone = node({"historic": "monument", "name": "某石碑"}, self.LA + 0.0005, self.LO)
        church = way({"amenity": "place_of_worship", "tourism": "attraction", "name": "明洞聖堂", "wikidata": "Q492380"}, self.LA + 0.0012, self.LO)
        self.assertEqual(self.pick([SEP, stone, church], "KR"), "明洞聖堂附近")
        stone["lat"] = self.LA + 0.0001                    # 就站在石碑前面：石碑
        self.assertEqual(self.pick([SEP, stone, church], "KR"), "某石碑")

    def test_minor_place(self):
        """沒有維基數據的小教會、小廟要近一點才算：西門圓環旁邊 122 公尺的小教會，輸給 99 公尺、有維基數據的「西門」站（2026-12-03 實際資料）"""
        els = [SEP, node({"amenity": "place_of_worship", "name": "台北真道教會"}, self.LA + 0.0011, self.LO),
               node({"railway": "station", "name": "西門", "wikidata": "Q698004"}, self.LA + 0.0009, self.LO)]
        self.assertEqual(self.pick(els, "TW"), "西門附近")

    def test_no_zh_next(self):
        """韓國附近最近的東西只有韓文名、維基數據也查不到中文：換下一個有中文的"""
        keep = S.alb_wikidata_zh
        S.alb_wikidata_zh = lambda q, cc="": ""
        try:
            els = [SEP, node({"historic": "monument", "name": "이재명의사의거터", "wikidata": "Q1"}, 37.5636, 126.985),
                   node({"tourism": "attraction", "name": "明洞聖堂", "wikidata": "Q2"}, 37.5646, 126.985)]
            self.assertEqual(S.alb_poi_pick(els, 37.5636, 126.985, "KR"), "明洞聖堂附近")
            self.assertEqual(S.alb_poi_pick(els[:2], 37.5636, 126.985, "KR"), "")
            self.assertEqual(S.alb_poi_pick([SEP, node({"tourism": "attraction", "name": "Tour Eiffel", "wikidata": "Q3"}, 37.5636, 126.985)], 37.5636, 126.985, "FR"), "Tour Eiffel")
        finally:
            S.alb_wikidata_zh = keep

    def test_trail_pick(self):
        """走在步道上寫步道；站在山頂寫山（步道是一條線：量到線上最近的點）"""
        trail = {"type": "way", "tags": {"highway": "path", "name": "某某古道"},
                 "geometry": [{"lat": self.LA - 0.003, "lon": self.LO + 0.0002}, {"lat": self.LA, "lon": self.LO + 0.0002}, {"lat": self.LA + 0.003, "lon": self.LO + 0.0002}]}
        peak = node({"natural": "peak", "name": "某某山"}, self.LA + 0.0014, self.LO)
        self.assertEqual(self.pick([SEP, peak, trail], "TW"), "某某古道")
        peak["lat"] = self.LA + 0.00005
        self.assertEqual(self.pick([SEP, peak, trail], "TW"), "某某山")
        far = {**trail, "geometry": [{"lat": self.LA + 0.0025, "lon": self.LO}, {"lat": self.LA + 0.004, "lon": self.LO}]}
        self.assertEqual(self.pick([SEP, far], "TW"), "")                    # 離步道 280 公尺：不算
        self.assertEqual(self.pick([SEP, {**trail, "tags": {"highway": "footway", "name": "信義路人行道"}}], "TW"), "")   # 名字不是步道的不算

    def test_far_area(self):
        """沒站在裡面的大範圍：量到真正的邊（geometry）。以前一律當 280 公尺，大景點就在旁邊也輸給 60 公尺外的小景點"""
        ring = [{"lat": self.LA + 0.0002, "lon": self.LO - 0.005}, {"lat": self.LA + 0.0002, "lon": self.LO + 0.005},
                {"lat": self.LA + 0.009, "lon": self.LO + 0.005}, {"lat": self.LA + 0.009, "lon": self.LO - 0.005}, {"lat": self.LA + 0.0002, "lon": self.LO - 0.005}]
        zoo = {"type": "way", "tags": {"tourism": "zoo", "name": "某動物園", "wikidata": "Q9"}, "geometry": ring}   # 邊在 22 公尺外
        small = node({"tourism": "attraction", "name": "某小景點", "wikidata": "Q5"}, self.LA - 0.00055, self.LO)    # 61 公尺
        self.assertEqual(self.pick([SEP, small, zoo], "TW"), "某動物園")
        far = {**zoo, "geometry": [{**g, "lat": g["lat"] + 0.0024} for g in ring]}                                 # 邊在 289 公尺外
        self.assertEqual(self.pick([SEP, small, far], "TW"), "某小景點附近")
        big = way({"tourism": "attraction", "name": "某大景點", "wikidata": "Q8"}, self.LA + 0.006, self.LO, 0.0035, "relation")   # 關係沒有線、範圍大：照中心 670 公尺，不算
        self.assertEqual(self.pick([SEP, big], "TW"), "")

    def test_dense_city(self):
        """大城市（300 公尺內景點很多）只看 150 公尺內；鄉下、觀光區照樣看到 300 公尺"""
        spot = node({"tourism": "attraction", "name": "某景點", "wikidata": "Q7"}, self.LA + 0.0018, self.LO)   # 200 公尺
        self.assertEqual(self.pick([SEP, spot], "TW"), "某景點附近")
        crowd = [node({"amenity": "place_of_worship", "name": f"小廟{i}"}, self.LA - 0.0024, self.LO + i * 0.0001) for i in range(9)]
        self.assertEqual(self.pick([SEP, spot] + crowd, "TW"), "")
        close = node({"tourism": "attraction", "name": "近的景點", "wikidata": "Q6"}, self.LA + 0.0009, self.LO)   # 100 公尺
        self.assertEqual(self.pick([SEP, spot, close] + crowd, "TW"), "近的景點附近")

    def test_zh_name(self):
        els = [way({"historic": "castle", "name": "경복궁", "name:zh": "景福宫", "name:zh-Hant": "景福宮"}, 37.5796, 126.977, 0.003), SEP]
        self.assertEqual(S.alb_poi_pick(els, 37.5796, 126.977, "KR"), "景福宮")

    def test_no_sep(self):
        """伺服器不認得 make（沒有分隔）：全部當成附近的"""
        self.assertEqual(self.pick([node({"tourism": "attraction", "name": "某景點"}, self.LA + 0.001, self.LO)]), "某景點附近")


class Landmarks(unittest.TestCase):
    """內建亞洲有名景點（data/landmarks.tsv）：景點伺服器全部沒回應時用，不連網"""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        fn = os.path.join(self.d, "lm.tsv")
        with open(fn, "w", encoding="utf-8") as f:
            f.write("# 外框\t編號\t國家\t名字\t種類\t形狀\n"
                    "10.77660,106.69500,10.77750,106.69590\tQ933384\tVN\t統一宮\thistoric=building;tourism=attraction\t"
                    "a 106.69500,10.77660 106.69590,10.77660 106.69590,10.77750 106.69500,10.77750 106.69500,10.77660\n"
                    "10.77990,106.69900,10.77990,106.69900\tQ428129\tVN\t聖母教堂\tamenity=place_of_worship\tp 106.69900,10.77990\n"
                    "10.79000,106.70000,10.79000,106.70000\tQ999999\tVN\t西海岸 (新加坡)\ttourism=attraction\tp 106.70000,10.79000\n")
        S.ALB["lm"], S.ALB["lm_fn"] = None, fn

    def tearDown(self):
        S.ALB["lm"] = None
        S.ALB.pop("lm_fn", None)
        shutil.rmtree(self.d, ignore_errors=True)

    def test_pick(self):
        self.assertEqual(S.alb_lm_pick(10.7770, 106.6955, "VN"), "獨立宮")                # 站在裡面；台灣叫法表照編號換
        self.assertEqual(S.alb_lm_pick(10.7791, 106.6990, "VN"), "聖母教堂附近")           # 89 公尺：只是附近
        self.assertEqual(S.alb_lm_pick(10.7800, 106.6990, "VN"), "聖母教堂")
        self.assertEqual(S.alb_lm_pick(10.80, 106.75, "VN"), "")                           # 附近沒有
        self.assertEqual(S.alb_lm_pick(10.7900, 106.7000, "VN"), "西海岸")                 # 區分同名的括號拿掉

    def test_fallback(self):
        """景點伺服器全部沒回應：用內建的，但還是一小時後再問伺服器"""
        keep = (S.alb_poi_near, S.alb_geo_ask)
        try:
            S.alb_poi_near = lambda la, lo, cc="": None
            S.alb_geo_ask = lambda la, lo, z: {"category": "place", "type": "house", "name": "", "address": {"road": "Nam Kỳ Khởi Nghĩa", "city": "胡志明市", "country": "越南", "country_code": "vn"}}
            S.ALB_PL["d"] = {}
            p = S.alb_place(10.7770, 106.6955, wait=True)
            self.assertEqual(p["n"], "獨立宮")
            self.assertTrue(S.alb_places()[f"{10.7770:.3f},{106.6955:.3f}"].get("tmp"))
        finally:
            S.alb_poi_near, S.alb_geo_ask = keep


class Place(unittest.TestCase):
    """alb_place：每一個點都問附近景點；問不到（伺服器失敗）就一小時後再問，不把區名永遠記成答案"""

    def setUp(self):
        self.near = S.alb_near_city
        self.keep = (S.ALB_PL["d"], S.alb_geo_ask, S.alb_poi_near, S.alb_wikidata_zh, S.alb_bdc_zh, S.sec_dump)
        S.ALB_PL["d"] = {}
        S.alb_geo_ask = lambda la, lo, z: TPE101 if z == 18 else None
        S.alb_wikidata_zh = lambda *a, **k: ""
        S.alb_bdc_zh = lambda *a, **k: ("", "")
        S.sec_dump = lambda *a, **k: None

    def tearDown(self):
        S.ALB_PL["d"], S.alb_geo_ask, S.alb_poi_near, S.alb_wikidata_zh, S.alb_bdc_zh, S.sec_dump = self.keep

    def test_spot(self):
        S.alb_poi_near = lambda la, lo, cc="": "台北101"
        p = S.alb_place(25.0336, 121.5648, wait=True)
        self.assertEqual((p["n"], p["a"]), ("台北101", "台北市信義區信義路五段"))
        self.assertNotIn("tmp", p)

    def test_city_in_address(self):
        S.alb_geo_ask = lambda la, lo, z: FUZHOU if z == 18 else {"address": FUZHOU["address"]}
        S.alb_near_city = lambda la, lo: {"n": "福州", "a": "", "c": "福州", "cc": "CN"}
        try:
            S.alb_poi_near = lambda la, lo, cc="": "三坊七巷"
            p = S.alb_place(26.0848, 119.2921, wait=True)
            self.assertEqual((p["n"], p["a"], p["c"]), ("三坊七巷", "福建省福州市鼓樓區南街街道南後街", "福州"))
            S.ALB_PL["d"] = {}
            S.alb_poi_near = lambda la, lo, cc="": ""
            p = S.alb_place(26.0848, 119.2921, wait=True)
            self.assertEqual((p["n"], p["a"]), ("福建省非物質文化遺產博覽苑", "福建省福州市鼓樓區南街街道南後街"))
        finally:
            S.alb_near_city = self.near

    def test_city_one_name(self):
        S.alb_geo_ask = lambda la, lo, z: MANILA
        S.alb_poi_near = lambda la, lo, cc="": "王城"
        p = S.alb_place(14.5896, 120.9747, wait=True)
        self.assertEqual((p["n"], p["a"], p["c"]), ("王城", "馬尼拉大都會", "馬尼拉"))   # 地址最後一段的「王城」就是標題，不再寫兩次

    def test_far_airport(self):
        """地名伺服器沒回應時：最近的機場城市要在 30 公里內才用，太遠不亂寫"""
        S.alb_geo_ask = lambda la, lo, z: None
        keep = S.alb_ap_rows
        try:
            S.alb_ap_rows = lambda: [(25.0, 121.5, "某城", "TW")]
            self.assertIsNotNone(S.alb_place(25.1, 121.5, wait=True))          # 11 公里
            S.ALB_PL["d"], S.ALB_WXF = {}, {}
            self.assertIsNone(S.alb_place(25.6, 121.5, wait=True))             # 67 公里
            self.assertEqual(S.alb_near_city(25.6, 121.5)["c"], "某城")        # 城市分組那邊照舊（同一國、只有區的時候）
        finally:
            S.alb_ap_rows = keep

    def test_fail_retry(self):
        S.alb_poi_near = lambda la, lo, cc="": None
        S.ALB["lm"] = {"cells": {}, "big": [], "fn": ""}     # 內建景點也沒有（有的話寫台北101，見 Landmarks.test_fallback）
        try:
            p = S.alb_place(25.0336, 121.5648, wait=True)
        finally:
            S.ALB["lm"] = None
        self.assertEqual(p["n"], "信義區")
        self.assertTrue(p.get("tmp"))
        self.assertLessEqual(abs(p["tmp_t"] - time.time()), 5)


# 機場範圍（簡化過的四邊形）：桃園機場、松山機場
SQ = lambda lo0, la0, lo1, la1: [[(lo0, la0), (lo1, la0), (lo1, la1), (lo0, la1), (lo0, la0)]]
AERO = [(25.06, 121.19, 25.10, 121.25, "TPE", "TW", "臺灣桃園國際機場", SQ(121.19, 25.06, 121.25, 25.10)),
        (25.06, 121.53, 25.08, 121.57, "TSA", "TW", "", SQ(121.53, 25.06, 121.57, 25.08)),
        (35.75, 140.37, 35.80, 140.40, "NRT", "JP", "成田国際空港", SQ(140.37, 35.75, 140.40, 35.80)),
        (43.88, 87.45, 43.93, 87.52, "URC", "CN", "ウルムチ天山国際空港", SQ(87.45, 43.88, 87.52, 43.93))]


class Airport(unittest.TestCase):
    """內建的機場範圍（data/aerodromes.tsv）：照片在機場裡就寫機場名，不用連網（2026-12-03 使用者回報桃園、曼谷、胡志明機場都只寫地名；使用者要求不送座標到別的網站）"""

    def setUp(self):
        self.keep = S.ALB.get("aero")
        S.ALB["aero"] = AERO

    def tearDown(self):
        S.ALB["aero"] = self.keep

    def test_inside(self):
        self.assertEqual(S.alb_airport_at(25.0777, 121.2328), ("台灣桃園國際機場", "TW"))
        self.assertEqual(S.alb_airport_at(35.77, 140.38), ("成田國際機場", "JP"))        # 日文名：「空港」寫成「機場」
        self.assertIsNone(S.alb_airport_at(25.0550, 121.5640))                           # 松山機場範圍外面一點點不算
        self.assertIsNone(S.alb_airport_at(25.0336, 121.5648))

    def test_kana(self):
        """機場表的名字是日文片假名（「ウルムチ天山国際空港」）：不用，改寫城市加「機場」；舊的記錄讀出來也換（2026-12-04 檢查時發現 37 個）"""
        n = S.alb_airport_at(43.9071, 87.4742)
        self.assertIsNotNone(n)
        self.assertNotRegex(n[0], r"[\u3040-\u30ff]")
        self.assertEqual(n, ("烏魯木齊機場", "CN"))
        r = S.alb_place_out({"n": "ウルムチ天山国際空港", "a": "", "c": "烏魯木齊", "cc": "CN", "ap": 1, "v": S.ALB_PLV}, 43.9071, 87.4742)
        self.assertEqual(r["n"], "烏魯木齊機場")

    def test_no_name(self):
        """沒有中文名：用機場城市加「機場」，城市也沒有就不寫"""
        n = S.alb_airport_at(25.07, 121.55)
        self.assertTrue(n is None or n[0].endswith("機場"))

    def test_city(self):
        """在機場裡的照片，城市卡片寫機場服務的城市（2026-12-04 使用者回報素萬那普的照片變成「邦普里縣」一張卡片）"""
        self.assertEqual(S.alb_airport_city(25.0777, 121.2328), "桃園")                  # 機場表寫「台灣桃園」
        self.assertEqual(S.alb_airport_city(35.77, 140.38), "東京")                       # 成田
        self.assertEqual(S.alb_airport_city(25.0336, 121.5648), "")
        keep = (S.ALB_PL["d"], S.alb_geo_ask, S.sec_dump)
        try:
            S.ALB_PL["d"], S.ALB_WXF = {"35.770,140.380": {"n": "成田國際機場", "a": "千葉縣成田市", "c": "成田", "cc": "JP", "ap": 1, "v": S.ALB_PLV}}, {}
            S.sec_dump = lambda *a, **k: None
            self.assertEqual(S.alb_place(35.77, 140.38)["c"], "東京")                     # 舊記錄讀出來就換，不用重查
        finally:
            S.ALB_PL["d"], S.alb_geo_ask, S.sec_dump = keep

    def test_place(self):
        """查地名時：在機場範圍裡就不問景點伺服器（伺服器沒回應也一樣寫得出機場）"""
        keep = (S.ALB_PL["d"], S.alb_geo_ask, S.alb_poi_near, S.sec_dump)
        try:
            S.ALB_PL["d"] = {}
            S.alb_geo_ask = lambda la, lo, z: TPE_T2 if z == 18 else None
            S.alb_poi_near = lambda *a, **k: self.fail("機場裡不該問景點伺服器")
            S.sec_dump = lambda *a, **k: None
            p = S.alb_place(25.0777, 121.2328, wait=True)
            self.assertEqual((p["n"], p["a"]), ("台灣桃園國際機場", "桃園市大園區埔心里航站南路"))
            self.assertNotIn("tmp", p)
            self.assertEqual(p.get("ap"), 1)                                              # 網頁要知道這張在機場裡（一天那句話寫「飛到」）
            S.ALB_PL["d"], S.ALB_WXF = {}, {}
            S.alb_geo_ask = lambda la, lo, z: None                                        # 地名伺服器也沒回應
            self.assertEqual(S.alb_place(25.0777, 121.2328, wait=True)["n"], "台灣桃園國際機場")
        finally:
            S.ALB_PL["d"], S.alb_geo_ask, S.alb_poi_near, S.sec_dump = keep

    def test_data_file(self):
        """內建資料檔：真的機場位置要認得出來，旁邊的市區不能算進去（資料檔還沒產生就跳過）"""
        S.ALB["aero"] = None
        if not S.alb_aerodromes():
            self.skipTest("data/aerodromes.tsv 還沒產生")
        self.assertGreater(len(S.alb_aerodromes()), 500)
        for la, lo, want in [(25.0777, 121.2328, "桃園"), (25.0760, 121.2270, "桃園"), (10.8130, 106.6630, "新山一"),
                             (13.6900, 100.7501, "素萬那普"), (21.2187, 105.8042, "內排")]:
            n = S.alb_airport_at(la, lo)
            self.assertTrue(n and want in n[0], (la, lo, n))
        for la, lo in [(25.0600, 121.5640), (25.0336, 121.5648), (10.7725, 106.6980), (13.7437, 100.4888)]:
            self.assertIsNone(S.alb_airport_at(la, lo), (la, lo))
        self.assertEqual(S.alb_airport_city(13.6900, 100.7501), "曼谷")                  # 素萬那普在邦普里縣
        self.assertEqual(S.alb_airport_city(10.8130, 106.6630), "胡志明")

class CityName(unittest.TestCase):
    def test_same_spelling(self):
        """標題只到城市時跟城市分組同一個寫法：「胡志明市」→「胡志明」（舊記錄讀出來也會換，2026-12-03 使用者回報兩種寫法混著出現）"""
        self.assertEqual(S.alb_place_zh({"n": "胡志明市", "a": "越南", "c": "胡志明", "cc": "VN"})["n"], "胡志明")
        self.assertEqual(S.alb_place_zh({"n": "濱城市場", "a": "", "c": "胡志明", "cc": "VN"})["n"], "濱城市場")
        self.assertEqual(S.alb_place_zh({"n": "台北市", "a": "", "c": "台北", "cc": "TW"})["n"], "台北市")   # 台灣照舊

    def test_alias_any_source(self):
        """景點伺服器沒回應、名字來自地名伺服器時，也換成台灣常講的叫法（2026-12-04 稽核：大三巴寫回「聖保祿學院天主之母教堂遺址」）"""
        self.assertEqual(S.alb_place_zh({"n": "聖保祿學院天主之母教堂遺址", "a": "澳門花王堂區", "c": "澳門", "cc": "MO"})["n"], "大三巴")

    def test_no_repeat(self):
        """地址最後一段就是標題時拿掉（2026-12-03 使用者回報「差甲瓦區」下面又寫「曼谷・差甲瓦區」）"""
        self.assertEqual(S.alb_place_zh({"n": "差甲瓦區", "a": "曼谷・差甲瓦區", "c": "曼谷", "cc": "TH"})["a"], "曼谷")
        self.assertEqual(S.alb_place_zh({"n": "信義區", "a": "台北市信義區", "c": "台北市", "cc": "TW"})["a"], "台北市")
        self.assertEqual(S.alb_place_zh({"n": "台北101", "a": "台北市信義區", "c": "台北市", "cc": "TW"})["a"], "台北市信義區")
        self.assertEqual(S.alb_place_zh({"n": "東京", "a": "東京", "c": "東京", "cc": "JP"})["a"], "東京")   # 只剩標題：不拿成空的


class MapCities(unittest.TestCase):
    def test_big_first(self):
        """旅程地圖疊的中文地名：大城市先放（2026-12-03 使用者回報胡志明＋曼谷的地圖上都是湄索、坤敬、洛司馬威這種小地方）"""
        S.ALB["city_rank"] = None
        names = [x[2] for x in S.alb_map_cities([[10.7630, 106.6911], [13.7437, 100.4888]])]
        top = names[:15]
        self.assertIn("曼谷", top)
        self.assertIn("胡志明", top)
        for small in ("湄索", "坤敬", "洛司馬威"):
            self.assertNotIn(small, top)
        self.assertIn("普吉", names)                                                # 泰國的「府」拿掉
        self.assertNotIn("春蓬府", names)
        self.assertIn("金邊", top)                                                # 機場表把金邊新機場的城市寫成「德崇」
        self.assertNotIn("德崇", names)
        self.assertFalse([n for n in names if "基地" in n])                         # 空軍基地不是城市


if __name__ == "__main__":
    unittest.main()
