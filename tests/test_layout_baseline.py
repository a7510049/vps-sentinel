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

    def test_audit_scope(self):
        la = json.loads(rd("tools/layout_audit.json"))
        a = self.base["audit"]
        self.assertLessEqual(la["tolerance_css_px"], a["tolerance_css_px"], "量測容差不能放寬")
        self.assertEqual([x for x in a["profiles"] if x not in [p["name"] for p in la["profiles"]]], [], "量測少了平台／寬度")
        groups = {f'{r["name"]}/{g["name"]}' for r in la["routes"] for g in r.get("groups", [])}
        rails = {f'{r["name"]}/{x["name"]}' for r in la["routes"] for x in r.get("rails", [])}
        self.assertEqual(sorted(set(a["groups"]) - groups), [], "量測少了群組")
        self.assertEqual(sorted(set(a["rails"]) - rails), [], "量測少了「同一條線」的檢查")


if __name__ == "__main__":
    unittest.main()
