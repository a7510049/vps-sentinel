"""版面正式基準（2026-11-28 鎖定）：web/style.css 的版面變數、tools/layout_audit.json 的量測範圍要跟 tools/layout-baseline.json 一樣。
要改得先取得使用者同意，改 layout-baseline.json 並在 DESIGN.md 第 16 節「基準變更紀錄」寫舊值、新值、原因；不能為了通過放寬容差、刪平台或刪群組。"""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rd(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


class LayoutBaseline(unittest.TestCase):
    def setUp(self):
        self.base = json.loads(rd("tools/layout-baseline.json"))
        self.css = rd("web/style.css")

    def vars_of(self, sel):
        """這個選擇器（整行開頭）所有區塊裡寫的變數"""
        got = {}
        for m in re.finditer(r"^" + re.escape(sel) + r"\{([^}]*)\}", self.css, re.M):
            got.update(re.findall(r"(--[\w-]+):\s*([^;]+?)\s*(?:;|$)", m.group(1)))
        return got

    def test_tokens(self):
        for plat, want in self.base["tokens"].items():
            got = self.vars_of(":root" if plat == "root" else f'[data-plat="{plat}"]')
            for k, v in want.items():
                self.assertEqual(got.get(k), v, f"{plat} 的 {k} 跟正式基準不一樣")

    def test_widths(self):
        self.assertIn(f"--readw:{self.base['readw']}", self.css, "主機資訊最寬跟正式基準不一樣")
        self.assertRegex(self.css, r"\.mwrap\{max-width:" + re.escape(self.base["mwrap"]), "主機頁最寬跟正式基準不一樣")

    def test_right_column_filled(self):
        """右欄比一欄圖表寬就左右並排、填滿（2026-12-25 使用者同意：以前要到 1,300，1366～1680 的螢幕右邊空一條）"""
        want = self.base["hosts"]
        m = re.search(r"@container desktop-workspace \(min-width:(\d+)px\)\{((?:[^{}]*\{[^{}]*\})*)\s*\}", re.sub(r"/\*.*?\*/", "", self.css, flags=re.S))
        self.assertTrue(m, "右欄照寬度並排的規則不見了")
        self.assertEqual(int(m.group(1)), want["two_from"], "幾 px 開始左右並排跟正式基準不一樣")
        self.assertEqual(int(m.group(1)), int(self.base["mwrap"][:-2]) + 1, "要接在一欄的最寬後面，中間才不會空一條")
        self.assertIn(".host-monitor .mwrap{max-width:" + want["max"] + "}", m.group(2), "右欄最寬跟正式基準不一樣")

    def test_audit_scope(self):
        la = json.loads(rd("tools/layout_audit.json"))
        a = self.base["audit"]
        self.assertLessEqual(la["tolerance_css_px"], a["tolerance_css_px"], "量測容差不能放寬")
        self.assertEqual([x for x in a["profiles"] if x not in [p["name"] for p in la["profiles"]]], [], "量測少了平台／寬度")
        groups = {f'{r["name"]}/{g["name"]}' for r in la["routes"] for g in r.get("groups", [])}
        rails = {f'{r["name"]}/{x["name"]}' for r in la["routes"] for x in r.get("rails", [])}
        self.assertEqual(sorted(set(a["groups"]) - groups), [], "量測少了群組")
        self.assertEqual(sorted(set(a["rails"]) - rails), [], "量測少了「同一條線」的檢查")

    def test_iron_rule(self):
        """對齊鐵律（2026-12-03 使用者要求：橫的、直的都不能看起來突出或差一點沒對齊）不能關、範圍不能縮小"""
        la = json.loads(rd("tools/layout_audit.json"))
        want, got = self.base["audit"]["iron"], la.get("iron", {})
        self.assertNotEqual(got.get("on", True), False, "對齊鐵律不能關掉")
        for k in ("near_px", "v_near_px"):
            self.assertGreaterEqual(got.get(k, 0), want[k], f"對齊鐵律的 {k} 不能調小（調小等於放寬）")
        js = rd("tools/layout_audit.js")
        self.assertIn("function iron(", js, "版面量測少了對齊鐵律")
        self.assertRegex(js, r"if \(IRON\.on\) \{ const r = await p\.evaluate\(iron,", "版面量測沒有跑對齊鐵律")
        self.assertIn("對齊鐵律", rd("CLAUDE.md"), "CLAUDE.md 要寫對齊鐵律")

    def test_tap_size(self):
        """手機上能點的東西至少 44×44（2026-12-04 使用者同意）：不能關、不能調小"""
        la = json.loads(rd("tools/layout_audit.json"))
        got = la.get("tap", {})
        self.assertNotEqual(got.get("on", True), False, "手指點的範圍檢查不能關掉")
        self.assertGreaterEqual(got.get("min_px", 0), self.base["audit"]["tap"]["min_px"], "手指點的範圍不能調小")
        js = rd("tools/layout_audit.js")
        self.assertIn("function taps(", js, "版面量測少了手指點的範圍")
        self.assertIn("if (prof.touch && TAP.on) rec.issues.push(...await p.evaluate(taps,", js, "版面量測沒有量手指點的範圍")
        self.assertIn("對齊鐵律", rd("DESIGN.md"), "DESIGN.md 要寫對齊鐵律")

    def test_row_same(self):
        """同一張清單卡片裡每一列一樣大（2026-12-04 使用者要求：選項間距不同、明顯看得出大小不一樣，以後要避免）：不能拿掉"""
        js = rd("tools/layout_audit.js")
        self.assertIn("function rowsame(", js, "版面量測少了「列一樣大」")
        self.assertIn("rec.issues.push(...await p.evaluate(rowsame, {tol}));", js, "版面量測沒有跑「列一樣大」")
        for k in ("上內距", "下內距", "最矮高度", "標題字", "說明小字", "不是共用列"):
            self.assertIn(k, js, f"「列一樣大」少量了{k}")


if __name__ == "__main__":
    unittest.main()
