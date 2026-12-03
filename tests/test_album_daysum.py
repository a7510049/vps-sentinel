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


@unittest.skipUnless(shutil.which("node"), "沒有 node")
class DaySum(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        cls.js = "\n".join([
            re.search(r"const WD = .*\n", src).group(0),
            grab(src, "function pd(s)"),
            grab(src, "function gdist(a, b)"),
            re.search(r"const sumWrap = .*\n", src).group(0),
            grab(src, "function daySum(k, list)"),
            "const esc = s => s;",
        ])

    def say(self, rows):
        """rows：(時間, 地點名稱, 緯度, 經度)"""
        ph = [{"x": {"dt": f"2026:04:18 {t}:00"}, "p": {"n": n}, "g": [la, lo]} for t, n, la, lo in rows]
        code = self.js + f"\nconst PH = {json.dumps(ph, ensure_ascii=False)};\nprocess.stdout.write(daySum('20260418'));"
        return subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout

    def test_flight(self):
        """早上在桃園機場、飛到胡志明、下午在市區走走：寫「飛到」，公里數只算走路的（2026-12-03 使用者回報「移動了 2217 公里」很好笑）"""
        rows = [("07:10", "台灣桃園國際機場", 25.0777, 121.2328), ("07:40", "台灣桃園國際機場", 25.0760, 121.2270),
                ("12:30", "胡志明", 10.7630, 106.6911), ("13:10", "胡志明", 10.7700, 106.6950),
                ("15:00", "濱城市場", 10.7725, 106.6980), ("16:20", "濱城市場", 10.7760, 106.7010)]
        s = self.say(rows)
        self.assertIn("早上在台灣桃園國際機場，中午飛到胡志明", s)
        self.assertNotIn("移動了", s)
        self.assertRegex(s, r"走了 [\d.]+ 公里$")

    def test_walk(self):
        """沒搭飛機：照舊寫「到」和走了幾公里"""
        rows = [("09:00", "中正紀念堂", 25.0347, 121.5218), ("09:30", "中正紀念堂", 25.0350, 121.5220),
                ("15:00", "台北101", 25.0336, 121.5648), ("16:00", "台北101", 25.0340, 121.5650)]
        self.assertEqual(self.say(rows), "早上在中正紀念堂，下午到台北101，走了 4.4 公里")

    def test_drive(self):
        """開車、坐車一天跑一兩百公里：照舊寫「移動了」"""
        rows = [("08:00", "台北車站", 25.0478, 121.5170), ("09:30", "宜蘭", 24.75, 121.75), ("10:30", "宜蘭", 24.76, 121.76),
                ("15:00", "花蓮", 23.99, 121.60), ("16:00", "花蓮", 23.98, 121.61)]
        s = self.say(rows)
        self.assertIn("移動了", s)
        self.assertNotIn("飛到", s)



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
