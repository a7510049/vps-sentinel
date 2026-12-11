"""相片風格：各家的對照表照 ExifTool 13.67；分不出來的寫「標準或自訂」；OM、Sigma、賓得士交給 ExifTool 補"""
import unittest

from test_passkey import load_sentinel

S = load_sentinel()


class Style(unittest.TestCase):
    def test_tables(self):
        self.assertEqual(S.PIC_RICOH_ST[33024], "標準或自訂")          # GR IV Monochrome：自訂 1～3 也寫 33024
        self.assertEqual(S.PIC_PANA_ST[1], "標準或自訂")
        self.assertEqual(S.PIC_FUJI_FM[0xC00], "FORTE CHROME")
        self.assertEqual(S.PIC_CANON_ST[0x41], "下載的風格 1")
        self.assertEqual(S.PIC_SONY_ST["Real"], "真實")

    def nikon(self, name, base, ver=b"0100"):
        """做一個 Nikon 製造商資料的 PictureControlData（版本 01／02 名字在 4、基礎在 24；03 在 8、28）"""
        o, ob = (8, 28) if ver[:2] == b"03" else (4, 24)
        d = bytearray(58)
        d[:4] = ver
        d[o:o + len(name)] = name
        d[ob:ob + len(base)] = base
        return bytes(d)

    def test_nikon_custom(self):
        """Nikon 自己存的優化校準：寫「自訂（以○○為基礎）」；創意優化校準、認不得的基礎都不寫"""
        st = S.pic_nikon_style
        self.assertEqual(st(self.nikon(b"STANDARD", b"STANDARD")), "標準")
        self.assertEqual(st(self.nikon(b"MY TRAVEL", b"VIVID")), "自訂（以鮮豔為基礎）")
        self.assertEqual(st(self.nikon(b"MY TRAVEL", b"VIVID", b"0300")), "自訂（以鮮豔為基礎）")
        self.assertIsNone(st(self.nikon(b"DREAM", b"STANDARD")))
        self.assertIsNone(st(self.nikon(b"MY TRAVEL", b"SOMETHING")))
        self.assertIsNone(st(b"\0" * 10))

    def test_om(self):
        """OM／Olympus：圖像模式；用了藝術濾鏡就寫濾鏡（真的 OM-1、OM-3、TG-7 原始檔 ExifTool 給的是「Natural; 2」）"""
        f = S.pic_et_style
        self.assertEqual(f({"PictureMode": "Natural; 2", "ArtFilter": "Off; 0; 0; 0"}, "OM Digital Solutions OM-1"), {"sl": "圖像模式", "st": "自然"})
        self.assertEqual(f({"PictureMode": "i-Enhance; 2"}, "OLYMPUS CORPORATION E-M1"), {"sl": "圖像模式", "st": "i-Finish"})
        self.assertEqual(f({"PictureMode": "Art Mode; 2", "ArtFilter": "Pop Art II; 0; 0; 0"}, "OLYMPUS"), {"sl": "藝術濾鏡", "st": "普普藝術 II"})
        self.assertEqual(f({"PictureMode": "Art Mode", "ArtFilter": "Watercolor I; 0; 0; 0"}, "OM SYSTEM"), {"sl": "藝術濾鏡", "st": "水彩 I"})
        self.assertEqual(f({"PictureMode": "Something New"}, "OLYMPUS"), {})

    def test_sigma_pentax(self):
        f = S.pic_et_style
        self.assertEqual(f({"PictureMode": "Vivid"}, "SIGMA sd Quattro"), {"sl": "色彩模式", "st": "鮮豔"})
        self.assertEqual(f({"PictureMode": "FOV Classic Blue"}, "SIGMA fp"), {"sl": "色彩模式", "st": "FOV 經典藍"})
        # 賓得士的 PictureMode 是曝光模式，不能拿來當風格；風格在 ImageTone
        self.assertEqual(f({"PictureMode": "Aperture Priority; 1/3 EV steps", "ImageTone": "Natural"}, "RICOH IMAGING COMPANY, LTD. PENTAX KP"),
                         {"sl": "自訂影像", "st": "自然"})
        self.assertEqual(f({"PictureMode": "Natural"}, "FUJIFILM X-T5"), {})             # 別家的 PictureMode 不算
        self.assertEqual(f({"PictureMode": "Vivid"}, "Canon EOS R5"), {})

    def test_et_map_keeps_style(self):
        out = S.pic_et_map({"PictureMode": "Vivid"}, "SIGMA fp")
        self.assertEqual((out.get("sl"), out.get("st")), ("色彩模式", "鮮豔"))
        self.assertIn("PictureMode", S.PIC_ET_TAGS)
        self.assertIn("ImageTone", S.PIC_ET_TAGS)
        self.assertTrue(S.PIC_ET_MAKES.search("SIGMA"))


if __name__ == "__main__":
    unittest.main()
