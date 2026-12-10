"""相簿大圖下面的相機說明：手機寬度置中、疊在工具列上面（置中的規則要寫在基本規則後面，不然會被 justify-items:start 蓋掉）"""
import os
import re
import unittest

CSS = os.path.join(os.path.dirname(__file__), "..", "web", "album.css")


class CapCenter(unittest.TestCase):
    def test_phone_center_after_base(self):
        s = open(CSS, encoding="utf-8").read()
        base = [m.start() for m in re.finditer(r"(?m)^\.lbb \.cap\{[^}]*justify-items:start", s)]
        phone = [m.start() for m in re.finditer(r"@media \(max-width:599px\)\{[^@]*?\.lbb \.cap\{[^}]*justify-items:center", s)]
        self.assertEqual(len(base), 1, "找不到 .lbb .cap 的基本規則")
        self.assertTrue(phone, "手機寬度要把 .lbb .cap 置中")
        self.assertGreater(max(phone), base[0], "手機置中的規則要寫在 .lbb .cap 基本規則後面")


if __name__ == "__main__":
    unittest.main()
