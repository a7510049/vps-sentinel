"""相簿的鏡頭名稱（web/album.js 的 lensName）：松下、OM 的相機只寫簡稱，換成原廠官方的叫法；其他牌子相機寫的就是官方名稱，不動。
把 album.js 裡用到的幾個函式拿出來用 node 跑（沒有 node 就跳過）。只用 Python 內建模組。"""
import json
import os
import re
import shutil
import subprocess
import unittest

from test_album_daysum import ROOT, grab, i18n


@unittest.skipUnless(shutil.which("node"), "沒有 node")
class LensName(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        cls.js = "\n".join([
            i18n(src),
            "const ownGet = (o, k) => Object.prototype.hasOwnProperty.call(o, k) ? o[k] : '';",
            re.search(r"const PHONES = .*\n", src).group(0),
            re.search(r"const XPERIA = .*\n", src).group(0),
            grab(src, "function isPhone(x)"),
            re.search(r"const FOCB = .*\n", src).group(0),
            grab(src, "function zoomOf(x)"),
            grab(src, "function appleLens(x)"),
            grab(src, "function phoneLens(x)"),
            re.search(r"const manLens = .*\n", src).group(0),
            re.search(r"const PANA_PRO = .*\n", src).group(0),
            grab(src, "function panaLens(l)"),
            re.search(r"const OM_LENS = \{.*?\};\n", src, re.S).group(0),
            grab(src, "function omLens(l)"),
            re.search(r"const lensStd = .*\n", src).group(0),
            grab(src, "function lensName(x)"),
        ])

    def names(self, mk, lns):
        xs = [{"mk": mk, "md": "TEST-1", "ln": l} for l in lns]
        code = self.js + f"\nprocess.stdout.write(JSON.stringify({json.dumps(xs)}.map(lensName)));"
        return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout)

    def test_phone_lens_categories(self):
        pixel = {"mk": "Google", "md": "Pixel 9 Pro", "ln": "Pixel 9 Pro back camera 6.9mm f/1.68", "fl": 6.9}
        cases = [({**pixel, "f35": f}, label) for f, label in [
            (13, "超廣角"), (20, "廣角"), (24, "廣角"), (31, "廣角"), (35, "標準"),
            (50, "標準"), (70, "中望遠"), (135, "望遠"), (0, ""), (None, "")]]
        cases.extend([
            (pixel, ""),
            ({"md": "Pixel 9 Pro", "ln": "6.9mm f/1.68"}, ""),
            ({"ln": "back camera 6.9mm f/1.68", "f35": 48}, "標準"),
            ({"mk": "Unknown", "ln": "rear ultra wide camera 2mm f/2"}, "超廣角"),
            ({"mk": "Apple", "ln": "iPhone front camera 2mm f/2", "f35": 23}, "前置相機"),
            ({"mk": "Sony", "md": "XQ-DQ72", "ln": "6mm F1.8", "f35": 24}, "廣角"),
            ({"mk": "Sony", "md": "ILCE-7M4", "ln": "FE 50mm F1.8", "f35": 50}, "FE 50mm F1.8"),
        ])
        code = self.js + f"\nprocess.stdout.write(JSON.stringify({json.dumps([x for x, _ in cases])}.map(lensName)));"
        got = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout)
        self.assertEqual(got, [label for _, label in cases])

    def test_panasonic(self):
        """2026-12-09 使用者回報「LUMIX S 24-70/F2.8」不對：照松下官方韌體下載頁的鏡頭表改"""
        got = self.names("Panasonic", ["LUMIX S 24-70/F2.8", "Lumix S 50/F1.4", "LUMIX S 70-300/F4.5-5.6", "LUMIX S 100mm F2.8 MACRO",
                                       "LEICA DG 12-35/F2.8", "LEICA DG NOCTICRON 42.5/F1.2 ", "LUMIX G VARIO 35-100/F2.8II",
                                       "LUMIX G X VARIO PZ 14-42/F3.5-5.6", "LEICA DG MACRO-ELMARIT 45/F2.8", "LEICA DG 100-400/F4.0-6.3II",
                                       "Lumix S 16-35/F4", "LUMIX S 24-60/F2.8", "LUMIX G MACRO 30/F2.8", "LUMIX S PRO 70-200mm F2.8 O.I.S."])
        self.assertEqual(got, ["LUMIX S PRO 24-70mm F2.8", "LUMIX S PRO 50mm F1.4", "LUMIX S 70-300mm F4.5-5.6", "LUMIX S 100mm F2.8 MACRO",
                               "LEICA DG 12-35mm F2.8", "LEICA DG 42.5mm F1.2", "LUMIX G 35-100mm F2.8 II",
                               "LUMIX G 14-42mm F3.5-5.6 PZ", "LEICA DG 45mm F2.8 MACRO", "LEICA DG 100-400mm F4.0-6.3 II",
                               "LUMIX S PRO 16-35mm F4", "LUMIX S 24-60mm F2.8", "LUMIX G 30mm F2.8 MACRO", "LUMIX S PRO 70-200mm F2.8"])

    def test_zoom_ring_phone(self):
        """變焦環只給相機的變焦鏡頭：定焦、手機（含 Sony Xperia、清單裡的各牌手機）都不顯示；Sony 相機照常顯示"""
        cases = [({"mk": "SONY", "md": "ILCE-7M4", "fl": 35, "zr": [24, 70]}, True), ({"mk": "SONY", "md": "DSC-RX100M7", "fl": 50, "zr": [9, 72]}, True),
                 ({"mk": "Panasonic", "md": "DC-S9", "fl": 50, "ln": "LUMIX S 24-70/F2.8"}, True),
                 ({"mk": "SONY", "md": "FE 50mm", "fl": 50, "zr": [50, 50]}, False),
                 ({"mk": "Sony", "md": "XQ-DQ72", "fl": 6, "zr": [2.3, 9.5]}, False), ({"mk": "Sony", "md": "J9110", "fl": 6, "zr": [2.3, 9.5]}, False),
                 ({"mk": "Sony", "md": "SO-51D", "fl": 6, "zr": [2.3, 9.5]}, False), ({"mk": "asus", "md": "ASUS_AI2401", "fl": 6, "zr": [2.3, 9.5]}, False),
                 ({"mk": "SHARP", "md": "SH-51D", "fl": 6, "zr": [2.3, 9.5]}, False), ({"mk": "LGE", "md": "LM-G900", "fl": 6, "zr": [2.3, 9.5]}, False),
                 ({"mk": "Apple", "md": "iPhone 16 Pro", "fl": 6.8, "zr": [2.2, 15.7]}, False), ({"mk": "HMD Global", "md": "Nokia 8.3", "fl": 5, "zr": [2, 6]}, False)]
        code = self.js + f"\nprocess.stdout.write(JSON.stringify({json.dumps([c for c, _ in cases])}.map(x => !!zoomOf(x))));"
        got = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout)
        self.assertEqual(got, [w for _, w in cases])

    def test_om(self):
        """OM／Olympus：認得出是哪一支的換全名，有好幾代的（14-42）不改"""
        got = self.names("OM Digital Solutions", ["OLYMPUS M.45mm F1.2", "OLYMPUS M.12-40mm F2.8", "OLYMPUS M.8-25mm F4.0",
                                                  "OM SYSTEM M.20mm F1.4", "OLYMPUS M.14-42mm F3.5-5.6"])
        self.assertEqual(got, ["M.Zuiko Digital ED 45mm F1.2 PRO", "M.Zuiko Digital ED 12-40mm F2.8 PRO", "M.Zuiko Digital ED 8-25mm F4.0 PRO",
                               "M.Zuiko Digital ED 20mm F1.4 PRO", "OLYMPUS M.14-42mm F3.5-5.6"])

    def test_others_untouched(self):
        """其他牌子相機寫的本來就是官方名稱、第三方鏡頭（Sigma）不動"""
        ls = ["RF135mm F1.8 L IS USM", "NIKKOR Z 24-70mm f/2.8 S", "XF16-80mmF4 R OIS WR", "FE 24-70mm F2.8 GM II", "24-70mm F2.8 DG DN | Art 019"]
        self.assertEqual(self.names("Canon", ls), ls)


if __name__ == "__main__":
    unittest.main()
