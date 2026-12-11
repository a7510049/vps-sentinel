"""相簿名稱最多 20 字、封面介紹最多 80 字（使用者 2026-12-10 決定）：主機和網頁輸入框要一致"""
import os
import re
import unittest

from test_passkey import load_sentinel

S = load_sentinel()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Limits(unittest.TestCase):
    def test_server(self):
        self.assertEqual((S.ALB_NAME, S.ALB_INTRO), (20, 80))
        self.assertEqual(S.alb_clean_name("京" * 50), "京" * 20)
        self.assertEqual(S.alb_clean_name("", "資料夾" * 20), ("資料夾" * 20)[:20])   # 用資料夾名稱當預設也一樣

    def test_page_inputs_match(self):
        js = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
        names = re.findall(r'data-almk="name" maxlength="(\d+)"', js)
        intros = re.findall(r'data-almk="intro"[^>]*maxlength="(\d+)"', js)
        self.assertTrue(names and intros)
        self.assertEqual(set(names), {"20"})
        self.assertEqual(set(intros), {"80"})
        self.assertIn("最多 80 字", js)


if __name__ == "__main__":
    unittest.main()
