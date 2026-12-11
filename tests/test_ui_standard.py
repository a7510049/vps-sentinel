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

    def test_toast_one_at_a_time(self):
        # 通知一次只放一則：舊的先收再出新的
        self.assertRegex(APP_JS, r"function toast\(msg[^)]*\)\{\n  if \(TOASTQ\)")
        self.assertRegex(ALB_JS, r"if \(TQ !== null\) \{ TQ = t; return; \}")

    def test_floating_no_border_glow(self):
        # 電腦上浮起來的東西無邊線、發光：通知、視窗、選單、資訊欄都在同一條規則裡
        m = re.search(r":root :is\(([^)]*)\)\{border-color:transparent;box-shadow:var\(--sh-win\)\}", ALB_CSS)
        self.assertIsNotNone(m, "album.css 少了浮層發光那條共用規則")
        for c in (".ov-box", ".inf", ".lbm", ".kmenu", ".sh", ".smc", ".upb", ".toast"):
            self.assertIn(c, m.group(1).split(","), f"{c} 要用發光、不畫邊線")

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
