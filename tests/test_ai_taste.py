"""去 AI 味（2026-12-04 使用者同意：參考 Google Stitch 的 taste-design，只取跟既有決定不衝突、能自動檢查的幾條；規則在 DESIGN.md 第 17 節）。
主畫面（style.css、fly.css、app.js、fly.js、nav.js、index.html）適用；相簿是另一套設計，不在這裡。"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = ["web/style.css", "web/fly.css"]
JS = ["web/app.js", "web/fly.js", "web/nav.js", "web/index.html"]
# 空泛的宣傳詞、沒資訊的客套話：網頁上一句都不要（CLAUDE.md「新增或修改任何文字都要簡單扼要」）
EMPTY = ["無縫", "賦能", "極致", "革命性", "新一代", "全方位", "一站式", "立即體驗", "探索更多", "點這裡", "一切平靜",
         "運作正常", "一切正常", "都正常", "敬請期待", "哎呀", "糟糕", "歡迎使用", "往下捲看更多"]


def rd(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def code(p):
    """拿掉註解：只看畫面上會出現的字和真的會套用的樣式"""
    s = re.sub(r"/\*[\s\S]*?\*/", "", rd(p))
    s = re.sub(r"<!--[\s\S]*?-->", "", s)
    return re.sub(r"(^|[\s;{}(),])//[^\n]*", r"\1", s)


class AiTaste(unittest.TestCase):
    def test_no_empty_words(self):
        for p in JS:
            s = code(p)
            for w in EMPTY:
                self.assertNotIn(w, s, f"{p} 有空泛的字「{w}」：只寫使用者要知道或要做的事")

    def test_no_gradient_text(self):
        for p in CSS:
            self.assertNotRegex(code(p), r"background-clip:\s*text", f"{p} 用了漸層字（AI 生成網頁最常見的樣子）")

    def test_no_pure_black_text(self):
        for p in CSS:
            self.assertNotRegex(code(p), r"(?<![-\w])color:\s*(#000\b|#000000|black\b)", f"{p} 的字用了純黑：用 --tx 這類變數")

    def test_no_custom_cursor(self):
        for p in CSS:
            self.assertNotRegex(code(p), r"cursor:\s*url\(", f"{p} 用了自訂滑鼠游標")

    def test_full_height_uses_dvh(self):
        """100vh 在手機上會把網址列算進去，畫面多出一截：要同時寫 100dvh"""
        for p in CSS:
            for ln in code(p).splitlines():
                if re.search(r"100vh", ln):
                    self.assertIn("100dvh", ln, f"{p} 只寫了 100vh：{ln.strip()[:80]}")


if __name__ == "__main__":
    unittest.main()
