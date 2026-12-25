"""DESIGN.md 第 7-1、9、10 節（2026-12-11 整理）裡能自動檢查的規則：寫回舊的做法就擋下來。"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALB_CSS = (ROOT / "web/album.css").read_text(encoding="utf-8")
ALB_JS = (ROOT / "web/album.js").read_text(encoding="utf-8")
CSS = (ROOT / "web/style.css").read_text(encoding="utf-8")
APP_JS = (ROOT / "web/app.js").read_text(encoding="utf-8")


def rules(css, sel):
    """選擇器剛好是 sel 的規則（不含 .toast.on 這種）"""
    return re.findall(r"(?:^|[}\n])\s*" + re.escape(sel) + r"\{", css)


class UiStandard(unittest.TestCase):
    def test_one_toast_style(self):
        # 同一個元件只寫一套樣式（相簿通知以前有兩套，主頁通知的位置寫了三次）
        self.assertEqual(len(rules(ALB_CSS, ".toast")), 1, "album.css 的 .toast 只能有一套")
        self.assertEqual(len(rules(CSS, ".toast")), 1, "style.css 的 .toast 只能有一套")
        self.assertEqual(len(rules(CSS, ".toasts")), 1, "style.css 的 .toasts 只能有一套")
        self.assertNotIn(":root .toasts", CSS)
        self.assertNotIn(":root .toast{", CSS)

    def test_page_change_no_blank_frame(self):
        """換分頁、推進、返回：舊畫面當場拿掉，新的要從半透明開始；從全透明開始會先閃過一格空白（2026-12-25 使用者同意）"""
        css = (ROOT / "design-system/motion.presets.css").read_text(encoding="utf-8")
        for k in ("sm-page-push", "sm-page-pop", "sm-tab-in"):
            m = re.search(r"@keyframes " + k + r" \{\s*from \{ opacity: ([\d.]+);", css)
            self.assertTrue(m, k)
            self.assertEqual(float(m.group(1)), .5, k)

    def test_toast_one_at_a_time(self):
        # 通知一次只放一則：舊的先收再出新的
        self.assertRegex(APP_JS, r"function toast\(msg[^)]*\)\{\n  if \(TOASTQ\)")
        self.assertRegex(ALB_JS, r"if \(TQ !== null\) \{ TQ = t; return; \}")

    def test_floating_no_border_glow(self):
        # 電腦上浮起來的東西無邊線、發光：通知、視窗、選單、資訊欄都在同一條規則裡
        m = re.search(r":root :is\(([^)]*)\)\{border-color:transparent;box-shadow:var\(--sh-win\)\}", ALB_CSS)
        self.assertIsNotNone(m, "album.css 少了浮層發光那條共用規則")
        for c in (".ov-box", ".inf", ".lbm", ".kmenu", ".sh", ".smc", ".upb", ".toast", ".selb", ".preph", ".lbmsg", ".vstat"):
            self.assertIn(c, m.group(1).split(","), f"{c} 要用發光、不畫邊線")

    def test_floating_glow_one_source(self):
        # 2026-12-11 盤點：邊緣光主頁、相簿各存一份，數值要一樣；浮層不能另外寫自己的陰影（一個元件一套）
        dark_a = re.search(r":root\{--sh-win:([^}]+)\}", ALB_CSS)[1]
        light_a = re.search(r':root:not\(\[data-mode="dark"\]\)\{--sh-win:([^}]+)\}', ALB_CSS)[1]
        dark_m = re.search(r'\[data-mode="dark"\]\{--sh-win:([^}]+)\}', CSS)[1]
        light_m = re.search(r'\[data-mode="light"\]\{--sh-win:([^}]+)\}', CSS)[1]
        self.assertEqual(dark_a, dark_m, "深色邊緣光：相簿和主頁要一樣")
        self.assertEqual(light_a, light_m, "淺色邊緣光：相簿和主頁要一樣")
        self.assertIn(':root :is(.lmenu,.dialog,.frcard){box-shadow:var(--sh-win)}', CSS)
        self.assertNotRegex(CSS, r"@media \(hover:hover\) and \(pointer:fine\)\{\s*\[data-mode=\"dark\"\]\{--sh-win", "手機電腦一樣，不能只給電腦")
        for c in ("ov-box", "inf", "lbm", "kmenu", "sh", "smc", "upb", "toast", "selb", "preph"):
            for m in re.finditer(r"(?:^|[}\n,>\s])\." + re.escape(c) + r"\{([^}]*)\}", ALB_CSS):
                if "var(--sh-win)" not in m.group(1):   # 手機資訊欄往下延伸的實底要連邊緣光一起寫
                    self.assertNotIn("box-shadow", m.group(1), f".{c} 不能另外寫陰影（共用規則會蓋掉，看不到又容易各做各的）")
        for c in ("lmenu", "dialog"):
            for m in re.finditer(r"(?:^|[}\n,>\s])\." + re.escape(c) + r"\{([^}]*)\}", CSS):
                self.assertNotIn("box-shadow", m.group(1), f".{c} 不能另外寫陰影")
        sb = re.search(r"--sh-btn:([^;]+);", ALB_CSS)[1].strip()
        self.assertEqual(sb, re.search(r'\[data-mode="dark"\]\{--sh-btn:([^}]+)\}', CSS)[1].strip(), "照片上的按鈕陰影跟主頁深色一樣")
        self.assertNotIn("box-shadow:0 8px 24px -10px", ALB_CSS, "按鈕陰影用 var(--sh-btn)，不要寫死")

    def test_glass_not_over_photo(self):
        # 看大圖上方的毛玻璃不能往下延伸去蓋照片（只到 × 下面 8px）
        m = re.search(r"\.lbt::before\{([^}]*)\}", ALB_CSS)
        self.assertIsNotNone(m)
        self.assertNotRegex(m.group(1), r"bottom:-", "看大圖上方的毛玻璃不能往下伸到照片上")

    def test_glass_parent_not_faded(self):
        # 毛玻璃的父層不能淡：.lbt 藏起來時不能寫 opacity
        m = re.search(r"\.lb\.bare \.lbt,\.lb\.zm \.lbt,\.lb\.calm \.lbt\{([^}]*)\}", ALB_CSS)
        self.assertIsNotNone(m)
        self.assertNotIn("opacity", m.group(1), "淡裡面的字、按鈕和玻璃，不要淡整條（模糊會等淡完才出現）")

    def test_mobile_info_toolbar_glass(self):
        # 手機資訊和留言共用 .info，整排淡入會讓玻璃在末幀才恢復。
        for rule in re.findall(r"\.lb\.info \.lbb\{([^}]*)\}", ALB_CSS):
            self.assertNotIn("opacity", rule)
        self.assertRegex(ALB_CSS, r"\.lb\.info \.lbb :is\([^)]*\.tbg[^)]*\.sb[^)]*\)\{opacity:0")

    def test_top_bar_glass_past_edges(self):
        # 貼頂的毛玻璃左右上伸出畫面（Safari 邊緣變黑落在畫面外）
        m = re.search(r"\.bar::before\{([^}]*)\}", ALB_CSS)
        self.assertIsNotNone(m)
        for side in ("left", "right", "top"):
            self.assertRegex(m.group(1), side + r":-\d+px", f".bar::before 的 {side} 要伸出畫面")

    def test_parked_panel_past_glow(self):
        # 藏在畫面外的資訊欄要推到光的外面（--sh-win 最遠約 42px）
        m = re.search(r"transform:translate3d\(calc\(100% \+ (\d+)px\),0,0\);padding:18px 20px 24px\}", ALB_CSS)
        self.assertIsNotNone(m, "找不到電腦版資訊欄藏起來的位置")
        self.assertGreaterEqual(int(m.group(1)), 48)

    def test_row_styles_not_leaking(self):
        # 一行文字的樣式用直接子層，不要套到裡面天氣的 span
        self.assertNotRegex(ALB_CSS, r"\.dh span", "用 .dh>span，不要用 .dh span")
        self.assertNotRegex(ALB_CSS, r"\.smc span", "用 .smc .smct>span，不要用 .smc span")


if __name__ == "__main__":
    unittest.main()
