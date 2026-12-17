"""相簿照片資訊的海拔（web/album.js 的 altTxt）：手機 GPS 在海邊記成略低於海平面的數字時寫「海平面附近」，真的低於海平面的地方照實寫。
把 album.js 裡的函式拿出來用 node 跑（沒有 node 就跳過）。只用 Python 內建模組。"""
import json
import os
import re
import shutil
import subprocess
import unittest

from test_album_daysum import ROOT, i18n


@unittest.skipUnless(shutil.which("node"), "沒有 node")
class AltText(unittest.TestCase):
    def test_alt(self):
        """2026-12-09 使用者回報海拔 -4 公尺不對"""
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        js = i18n(src) + re.search(r"const altTxt = .*\n", src).group(0)
        vs = [-4, -0.4, -14.6, -15, -86, -430, 0, 3.6, 3776]
        out = subprocess.run(["node", "-e", js + f"process.stdout.write(JSON.stringify({json.dumps(vs)}.map(altTxt)));"],
                             capture_output=True, text=True, check=True, timeout=30).stdout
        self.assertEqual(json.loads(out), ["海平面附近", "海平面附近", "海平面附近", "-15 公尺", "-86 公尺", "-430 公尺",
                                           "0 公尺", "4 公尺", "3776 公尺"])


if __name__ == "__main__":
    unittest.main()
