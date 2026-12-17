"""相簿的相機名稱（web/album.js 的 camName）：型號代碼換成大家叫的名字、廠商名稱大小寫統一。
把 album.js 裡用到的幾個函式拿出來用 node 跑（沒有 node 就跳過）。只用 Python 內建模組。"""
import json
import os
import re
import shutil
import subprocess
import unittest

from test_album_daysum import ROOT, grab, i18n


@unittest.skipUnless(shutil.which("node"), "沒有 node")
class CamName(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        cls.js = "\n".join([
            i18n(src),
            re.search(r"const MKS = \{.*?\};\n", src, re.S).group(0),
            "const ownGet = (o, k) => Object.prototype.hasOwnProperty.call(o, k) ? o[k] : '';",
            re.search(r"const ROM = .*\n", src).group(0),
            grab(src, "function series(x)"),
            re.search(r"const CAM_ALIAS = \{.*?\n\};\n", src, re.S).group(0),
            grab(src, "function camAlias(x)"),
            "const CAM_C = new Map();",
            grab(src, "function camName(x)"),
            re.search(r"const BRAND = \{.*?\n\};\n", src, re.S).group(0),
            grab(src, "function brandName(x)"),
            grab(src, "function brandSvg(x)"),
            grab(src, "function camRest(x, cam)"),
        ])

    def names(self, xs):
        code = self.js + f"\nprocess.stdout.write(JSON.stringify({json.dumps(xs)}.map(camName)));"
        return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout)

    def test_codes(self):
        """只寫代碼的機型：換成產品名（查得到出處的才放）"""
        got = self.names([
            {"mk": "samsung", "md": "SM-S928B"}, {"mk": "samsung", "md": "SM-S911U1"}, {"mk": "samsung", "md": "SM-S937B"},
            {"mk": "DJI", "md": "FC3582"}, {"mk": "DJI", "md": "FC3411"},
            {"mk": "HUAWEI", "md": "VOG-L29"}, {"mk": "HUAWEI", "md": "ELE-L29"},
            {"mk": "Xiaomi", "md": "2211133G"},
        ])
        self.assertEqual(got, ["Samsung Galaxy S24 Ultra", "Samsung Galaxy S23", "Samsung Galaxy S25 Edge",
                               "DJI Mini 3 Pro", "DJI Air 2S", "Huawei P30 Pro", "Huawei P30", "Xiaomi 13"])

    def test_drone_and_gr(self):
        """2026-12-09 使用者的樣本：DJI Mavic 3 的相機寫廠商 Hasselblad、型號 L2D-20c（Mavic 3／Classic／Pro 都用，只寫系列）；GR IV 廠商名一長串"""
        self.assertEqual(self.names([{"mk": "Hasselblad", "md": "L2D-20c"}, {"mk": "Hasselblad", "md": "L1D-20c"},
                                     {"mk": "RICOH IMAGING COMPANY, LTD.", "md": "RICOH GR IV"}, {"mk": "RICOH IMAGING COMPANY, LTD.", "md": "GR III"}]),
                         ["DJI Mavic 3 系列", "DJI Mavic 2 Pro", "Ricoh GR IV", "Ricoh GR III"])

    def test_dji_codes(self):
        """大疆每顆鏡頭的代號不一樣（對照來源：Wikimedia Commons 的 DJI camera model names）：Mavic 4 Pro 主鏡頭寫 Hasselblad L3D-100c、兩顆望遠是 FC9284／FC9287"""
        self.assertEqual(self.names([{"mk": "DJI", "md": "FC9287"}, {"mk": "DJI", "md": "FC9284"}, {"mk": "Hasselblad", "md": "L3D-100c"},
                                     {"mk": "DJI", "md": "FC4370"}, {"mk": "DJI", "md": "FC9184"}, {"mk": "DJI", "md": "FC8482"}]),
                         ["DJI Mavic 4 Pro", "DJI Mavic 4 Pro", "DJI Mavic 4 Pro", "DJI Mavic 3 Pro", "DJI Air 3S", "DJI Mini 4 Pro"])

    def test_canon_mark(self):
        """Canon 新的無反寫「EOS R5m2」：照官方叫 EOS R5 Mark II；本來就寫 Mark II 的不動"""
        self.assertEqual(self.names([{"mk": "Canon", "md": "Canon EOS R5m2"}, {"mk": "Canon", "md": "Canon EOS R6m3"},
                                     {"mk": "Canon", "md": "Canon EOS R8 Mark II"}, {"mk": "Canon", "md": "Canon EOS R1"}]),
                         ["Canon EOS R5 Mark II", "Canon EOS R6 Mark III", "Canon EOS R8 Mark II", "Canon EOS R1"])

    def test_nikon_gen(self):
        """Nikon 第二、三代寫「Z 6_2」：換成 Z 6II，廠商名不要全大寫"""
        self.assertEqual(self.names([{"mk": "NIKON CORPORATION", "md": "NIKON Z 6_2"}, {"mk": "NIKON CORPORATION", "md": "NIKON Z6_3"},
                                     {"mk": "NIKON CORPORATION", "md": "NIKON Z 8"}]),
                         ["Nikon Z 6II", "Nikon Z6III", "Nikon Z 8"])

    def test_makers(self):
        """漏掉的廠商：大小寫照官方寫法"""
        self.assertEqual(self.names([{"mk": "motorola", "md": "moto g54 5G"}, {"mk": "HONOR", "md": "HONOR Magic6 Pro"},
                                     {"mk": "realme", "md": "RMX3700"}, {"mk": "Nothing", "md": "A063"}, {"mk": "SIGMA", "md": "fp"}]),
                         ["Motorola moto g54 5G", "HONOR Magic6 Pro", "realme RMX3700", "Nothing A063", "Sigma fp"])

    def test_unchanged(self):
        """查不到的代碼照原本寫；原本就對的不動"""
        self.assertEqual(self.names([{"mk": "samsung", "md": "SM-X999"}, {"mk": "SONY", "md": "ILCE-7M4"},
                                     {"mk": "Apple", "md": "iPhone 15 Pro"}, {"mk": "FUJIFILM", "md": "X-T5"}]),
                         ["Samsung SM-X999", "Sony α7 IV", "Apple iPhone 15 Pro", "Fujifilm X-T5"])

    def ev(self, expr):
        code = self.js + f"\nprocess.stdout.write(JSON.stringify({expr}));"
        return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout)

    def test_brand_logos(self):
        """2026-12-09 補的標誌（Simple Icons 沒有，用維基共享資源公眾領域的檔案）：EXIF 常見的廠商寫法都要有"""
        xs = [{"mk": "Canon"}, {"mk": "OLYMPUS IMAGING CORP."}, {"mk": "OLYMPUS CORPORATION"}, {"mk": "OM Digital Solutions"},
              {"mk": "POCO"}, {"mk": "realme"}, {"mk": "Redmi"}, {"mk": "Nothing"}, {"mk": "SIGMA"},
              {"mk": "GoPro"}, {"mk": "PENTAX Corporation"}, {"mk": "PENTAX"}]   # GoPro、Pentax 從官網的標誌檔轉的
        self.assertEqual(self.ev(f"{json.dumps(xs)}.map(x => brandSvg(x).includes('<path'))"), [True] * len(xs))
        om = {"mk": "OM Digital Solutions", "md": "OM-1"}
        self.assertEqual(self.ev(f"(x => [camName(x), camRest(x, camName(x))])({json.dumps(om)})"), ["OM System OM-1", "OM-1"])

    def test_phone_logo_labels(self):
        """有品牌圖示時只顯示型號，缺少品牌圖示或型號時不能把名稱清空。"""
        phones = [("Google", "Google Pixel 9 Pro"), ("Apple", "iPhone 16 Pro"), ("Xiaomi", "2211133G"),
                  ("HUAWEI", "VOG-L29"), ("OnePlus", "12"), ("motorola", "moto g54 5G"),
                  ("LGE", "V60"), ("Meizu", "21"), ("Fairphone", "5"), ("Google", "")]
        xs = [{"mk": mk, "md": md} for mk, md in phones]
        self.assertEqual(self.ev(f"{json.dumps(xs)}.map(x => camRest(x, camName(x)))"),
                         ["Pixel 9 Pro", "iPhone 16 Pro", "13", "P30 Pro", "12", "moto g54 5G",
                          "V60", "21", "Fairphone 5", "Google"])

    def test_drone_brand(self):
        """DJI 空拍機的相機寫 Hasselblad：標誌用 DJI、名稱前面的 DJI 拿掉（標誌已經寫了）"""
        x = {"mk": "Hasselblad", "md": "L2D-20c"}
        got = self.ev(f"(x => [brandSvg(x) === brandSvg({{mk: 'DJI'}}), camRest(x, camName(x))])({json.dumps(x)})")
        self.assertEqual(got, [True, "Mavic 3 系列"])


if __name__ == "__main__":
    unittest.main()


class EvMorph(unittest.TestCase):
    def test_ev_morph_matches_glyph(self):
        """曝光尺：換張動畫的刻度、三角形要跟靜態的圖（gEv）一樣，不然滑完會停在錯的位置（2026-12-09 漏改過）"""
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f: src = f.read()
        g = src[src.index("function gEv(ev){"):]; g = g[:g.index("\n}")]
        m = src[src.index('add(G("ev")'):]; m = m[:m.index("EV`, 0);")]
        step = lambda s, pat: re.search(pat, s).group(1).strip()
        self.assertEqual(step(g, r"X = i => 16 \+ i \* ([^,]+),"), step(m, r"Math\.min\(3, v\)\) \* ([^,]+),"))
        tri = r"(\d+(?:\.\d+)?l[\d.]+ [\d.]+h-[\d.]+Z)"
        self.assertEqual(re.search(r"\} " + tri, g).group(1), re.search(r"\} " + tri, m).group(1))
