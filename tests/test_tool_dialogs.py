"""工具視窗一套規則（DESIGN.md 第 10-1 節，2026-12-04 使用者同意）：每個工具不能各做各的。"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = ("bkModal", "dlModal", "abModal", "notesModal", "albumModal")


def body(src, name):
    """從 function 名字到下一個最外層 function 的那一段。"""
    m = re.search(r"^function %s\(" % name, src, re.M)
    assert m, name
    n = re.search(r"^(?:async\s+)?function\s+\w+\(", src[m.end():], re.M)
    return src[m.start(): m.end() + (n.start() if n else len(src))]


class ToolDialogs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8") as f:
            cls.src = f.read()
        cls.parts = {t: body(cls.src, t) for t in TOOLS}

    def test_no_empty_status_words(self):
        """標題列膠囊、工具方塊不放沒資訊的狀態字。"""
        for t, b in self.parts.items():
            for w in ("運作中", "已開啟", "自動備份\", \"ok", "待命"):
                self.assertNotIn(f'"{w}"', b, f"{t} 還有「{w}」")

    def test_shared_empty_and_loading(self):
        """沒東西用 tNone、讀取中用 tLoad，不再各畫一種。"""
        for t, b in self.parts.items():
            self.assertNotIn("tcard dlempty", b, f"{t} 的空狀態要用 tNone")
            self.assertNotIn('<span class="spin"></span><span>讀取中…</span>', b, f"{t} 的讀取中要用 tLoad")

    def test_loading_keeps_height(self):
        """讀得慢先開「讀取中」：每個視窗都用 mountLate 先留好高度，內容換上來才不會突然長高（2026-12-25 使用者同意；實際高度 ui_e2e 的 U06 量）。"""
        for t, b in self.parts.items():
            self.assertRegex(b, r"mountLate\(v, ck, .*\d", f"{t} 要給記高度的名字和第一次估多高")
            self.assertIn("tLoad()", b, t)
            self.assertNotIn("setTimeout(mount", b, f"{t} 不要自己另外寫一套")
        css = open(os.path.join(ROOT, "web", "style.css"), encoding="utf-8").read()
        self.assertIn(".tdlg .form>:has(>.abjob:only-child)", css, "「讀取中」要在留好的高度中間")

    def test_error_stops_spinner(self):
        """讀不到、寫了原因：「讀取中」的圈圈要收掉，不然看起來還在讀（畫面 ui_e2e 的 U06 量）。"""
        css = open(os.path.join(ROOT, "web", "style.css"), encoding="utf-8").read()
        self.assertTrue(".tdlg .form:has(>.msg:not(:empty))>*>.abjob:only-child{display:none}" in css, "寫了原因就不要再轉圈圈")

    def test_one_solid_button_at_bottom(self):
        """實心按鈕（不是 sm、不是 ghost）只能在最下面的按鈕列。"""
        for t, b in self.parts.items():
            for m in re.finditer(r'class="ubtn"[^>]*>', b):
                before = b[max(0, m.start() - 200): m.start()]
                self.assertIn("tfootbar", before, f"{t} 有一顆實心按鈕不在最下面：{b[m.start():m.start()+60]}")

    def test_switch_for_on_off(self):
        """服務開關用開關列（tSwitch），不是兩顆按鈕。"""
        for t in ("bkModal", "notesModal", "abModal"):
            self.assertIn("tSwitch(", self.parts[t], t)
        self.assertNotIn('data-nt="on"', self.parts["notesModal"])
        self.assertNotIn('data-ab="off"', self.parts["abModal"])

    def test_copy_shared(self):
        for t, b in self.parts.items():
            self.assertNotIn("clipboard.writeText", b, f"{t} 複製要用 copyText")

    def test_album_back_one_level(self):
        """相簿視窗裡每一層記一筆瀏覽紀錄，返回、Esc 只退一層。"""
        b = self.parts["albumModal"]
        self.assertIn("histMark(", b)
        self.assertIn("histDrop(", b)
        self.assertRegex(b, r"v\._esc = \(\) => MK\.length \? upLevel\(\) : done\(\)")


if __name__ == "__main__":
    unittest.main()
