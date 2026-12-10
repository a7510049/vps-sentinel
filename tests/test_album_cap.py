"""相簿大圖上面的日期、下面的說明：手機寬度置中；每一行有固定的格子，換到行數不同的照片字不會跳"""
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


    def test_fixed_slots(self):
        """上面固定兩格（日期、時間）、下面固定三格（地點、天氣風格、相機）：行數變了其他行不移動，列的高度也不變"""
        s = open(CSS, encoding="utf-8").read()
        self.assertRegex(s, r"\.lbt \.ttl\{[^}]*grid-template-rows:calc\(var\(--fs-m\) \* 1\.25\) calc\(var\(--fs-xs\) \* 1\.25\)")
        self.assertRegex(s, r"\.lbb \.cap\{[^}]*grid-template-rows:calc\(var\(--fs-s\) \* 1\.25\) repeat\(2,calc\(var\(--fs-xs\) \* 1\.25\)\)")
        self.assertRegex(s, r"\.lbb \.cap span\{display:contents")     # 天氣、相機兩行直接放進說明的三格裡
        js = open(os.path.join(os.path.dirname(CSS), "album.js"), encoding="utf-8").read()
        body = js[js.index("function slideRow("):js.index("function capSet(")]
        self.assertIn("e.dataset.r || row", body, "舊字要留在原本的格子淡出")
        self.assertNotIn("querySelectorAll(`.tgh", body, "淡出中的舊字只清自己的，不能把別行的一起清掉")
        cap = js[js.index("function capSet("):js.index("function scenesOf(")]
        self.assertIn("slideRow(c1, low ? 3 : 2", cap, "一般照片的天氣那行固定在第 2 格；只有截圖的大小・格式放第 3 格")
        self.assertIn("slideRow(c2, 3,", cap, "相機固定在第 3 格")
        self.assertIn("capSet(cs, capLine(p), cam, p.x, go, dir, !!p.o)", js)
        line = js[js.index("function capLine("):js.index("function slideRow(")]
        self.assertNotRegex(line.split("\n")[1], r"p\.w|toUpperCase", "截圖、網路圖片下面不寫大小、格式（使用者同意拿掉）")


if __name__ == "__main__":
    unittest.main()
