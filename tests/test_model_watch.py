"""相機、手機新型號收集（tools/model_watch.py）：讀來源、跳過已經對照的、只列新的。不連網，只用 Python 內建模組。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import model_watch as W  # noqa: E402


class ModelWatch(unittest.TestCase):
    def test_play(self):
        """Google Play 的表是 UTF-16；只留旗艦系列裡照片寫代碼的（平板、入門機、照片本來就寫名字的不列）"""
        raw = ('Retail Branding,Marketing Name,Device,Model\n"Samsung","Galaxy S25","pa1q","SM-S931B"\n'
               '"Google","Pixel 9","tokay","Pixel 9"\n"Acme","Phone 1","x","AC-100"\n"Xiaomi","Xiaomi 13","fuxi","2211133G"\n'
               '"Samsung","Galaxy Tab S9","gts9","SM-X710"\n"Samsung","Galaxy M15","m15","SM-M156B"\n"Redmi","Redmi Pad SE","xun","23073RPBFG"\n').encode("utf-16")
        self.assertEqual(W.parse_play(raw), {"Samsung\tSM-S931B": "Galaxy S25", "Xiaomi\t2211133G": "Xiaomi 13"})

    def test_exiftool(self):
        """ExifTool 的三種機型表；「A / B」拆成兩款"""
        canon = "%canonModelID = (\n    0x80000480 => 'EOS R5',\n    0x80000481 => 'EOS R6',\n);\n"
        pentax = "my %pentaxModelID = (\n    0x132e0 => 'GR IV',\n    0x13330 => 'GR IV Monochrome',\n);\n"
        sony = "            302 => 'ILCE-3000 / ILCE-3500', #JR\n            388 => 'ILCE-7M4', #IB\n            14 => 'Nikkor Z 85mm',\n"
        self.assertEqual(W.parse_exiftool("Canon", canon), ["EOS R5", "EOS R6"])
        self.assertEqual(W.parse_exiftool("Pentax", pentax), ["GR IV", "GR IV Monochrome"])
        self.assertEqual(W.parse_exiftool("Sony", sony), ["ILCE-3000", "ILCE-3500", "ILCE-7M4"])

    def test_known(self):
        """album.js 的 CAM_ALIAS 有的不列：完整代碼、三星前綴、華為三個字母，跟 camAlias 同一套"""
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            k = W.known_alias(f.read())
        self.assertEqual([W.covered(c, k) for c in ("SM-S928B", "VOG-L29", "FC3582", "2211133G", "SM-A566B", "CPH2451")],
                         [True, True, True, True, False, False])

    def test_report(self):
        """只列新的；同一款手機的代碼寫在一起，產品名有品牌的不再重複寫"""
        old = {"phone": {"Samsung\tSM-A555F": "Galaxy A55"}, "camera": {"Sony": ["ILCE-7M4"]}}
        new = {"phone": {"Samsung\tSM-A555F": "Galaxy A55", "Samsung\tSM-A566B": "Galaxy A56 5G", "Samsung\tSM-A566E": "Galaxy A56 5G",
                         "Samsung\tSM-S928B": "Galaxy S24 Ultra", "Xiaomi\t25010PN30G": "Xiaomi 15 Ultra"},
               "camera": {"Sony": ["ILCE-7M4", "ILCE-7RM6"]}}
        rep = W.report(old, new, {"SM-S928"})
        self.assertIn("- Samsung Galaxy A56 5G：SM-A566B、SM-A566E", rep)
        self.assertIn("- Xiaomi 15 Ultra：25010PN30G", rep)
        self.assertIn("- ILCE-7RM6", rep)
        self.assertNotIn("A55", rep)
        self.assertNotIn("S24", rep)
        self.assertEqual(W.report(new, new, set()), "")


if __name__ == "__main__":
    unittest.main()
