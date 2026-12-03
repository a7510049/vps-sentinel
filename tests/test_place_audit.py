"""相簿地名稽核（tools/place_audit.py）本身：清單格式對、檢查規則抓得到以前真的出過的錯、不會把對的當錯。只用 Python 內建模組。"""
import importlib.util
import os
import unittest

from test_passkey import S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("place_audit", os.path.join(ROOT, "tools", "place_audit.py"))
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)
SAFE = S.alb_s2t()[1]


class Audit(unittest.TestCase):
    def test_list(self):
        names = [x[0] for x in A.PLACES]
        self.assertEqual(len(names), len(set(names)))
        for name, lat, lon, cc, want, addr, city in A.PLACES:
            self.assertTrue(-90 <= lat <= 90 and -180 <= lon <= 180, name)
            self.assertRegex(cc, r"^[A-Z]{2}$")
            self.assertIsInstance(want, tuple)
            self.assertTrue(want or addr, name)                     # 至少檢查一樣
            for s in want + (addr, city):                           # 期待的字本身也要守規則
                self.assertEqual(A.text_problems({"n": s}, SAFE, cc in S.ALB_ZH_ONLY and bool(s)), [], s)

    def test_catches_old_bugs(self):
        """這次對話裡真的出過的錯，稽核都要抓得到"""
        bad = [({"n": "เขตบางกอกใหญ่", "a": "曼谷・泰國", "c": "曼谷"}, True),
               ({"n": "Phường Hoàn Kiếm", "a": "河內市", "c": "河內市"}, True),
               ({"n": "淸雲孝子洞", "a": "首尔特别市", "c": "首爾"}, True),
               ({"n": "第七區;第七區", "a": "巴黎", "c": "巴黎"}, False),
               ({"n": "港町", "a": "神奈川縣橫濱市中區港町港町一丁目", "c": "橫濱"}, True),
               ({"n": "景福宮", "a": "首爾特別市鍾路區", "c": "首爾特別"}, True),
               ({"n": "台北101", "a": "臺北市信義區", "c": "台北"}, True),
               ({"n": "差甲瓦區", "a": "曼谷・差甲瓦區", "c": "曼谷"}, True),        # 2026-12-04 地址最後一段又寫一次標題
               ({"n": "麥理浩徑第7段", "a": "香港新界荃灣區麥理浩徑第7段", "c": "香港"}, True),
               ({"n": "楼門", "a": "京都府", "c": "京都"}, True)]
        for p, asia in bad:
            self.assertTrue(A.text_problems(p, SAFE, asia), p)
        self.assertTrue(A.check({"n": "福建省非物質文化遺產博覽苑", "a": "福建省鼓樓區", "c": "福州"}, ("三坊七巷",), "福建省福州市", ""))
        self.assertTrue(A.check({"n": "淺草", "a": "東京都台東區", "c": "東京"}, ("淺草寺",), "", ""))

    def test_good_passes(self):
        good = [({"n": "清水寺", "a": "京都府京都市東山區清水一丁目", "c": "京都"}, True),
                ({"n": "金龍山 淺草寺", "a": "東京都台東區淺草", "c": "東京"}, True),
                ({"n": "台北101", "a": "台北市信義區信義路五段", "c": "台北"}, True),
                ({"n": "麥理浩徑第7段", "a": "香港新界荃灣區", "c": "香港"}, True),
                ({"n": "艾菲爾鐵塔", "a": "第七區・巴黎・法蘭西島大區", "c": "巴黎"}, False)]
        for p, asia in good:
            self.assertEqual(A.text_problems(p, SAFE, asia), [], p)
        self.assertEqual(A.check({"n": "清水寺", "a": "京都府京都市東山區清水一丁目", "c": "京都"}, ("清水寺",), "京都府京都市東山區", ""), [])


if __name__ == "__main__":
    unittest.main()
