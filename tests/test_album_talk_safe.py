"""留言、名字只能是文字和表情：網址（各種變體）、網頁程式碼都不收，舊的也不顯示"""
import unittest

from test_passkey import load_sentinel

S = load_sentinel()


def bad(s):
    t = S.alb_clean_txt(s, 300)
    return S.alb_has_link(t) or S.alb_has_code(t)


class TalkSafe(unittest.TestCase):
    def test_links_blocked(self):
        for s in ("https://evil.com", "evil.com", "ｅｖｉｌ．ｃｏｍ", "ｈｔｔｐｓ：／／ｅｖｉｌ", "ⓔⓥⓘⓛ.ⓒⓞⓜ", "evil․com",
                  "evil dot com", "evil點com", "evil 點 tw", "e v i l . c o m", "192.168.1.1", "1.2.3.4:8080",
                  "evil.store", "evil.page", "evil.ws", "Evil.Shop", "LINE: line.me/ti/p/x"):
            self.assertTrue(bad(s), s)

    def test_code_blocked(self):
        for s in ("<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "</div>", "<svg/onload=x>", "<!--x-->", "＜script＞"):
            self.assertTrue(bad(s), s)

    def test_plain_ok(self):
        for s in ("好美喔😍👍", "哈哈 ^_^ (≧▽≦)", "我愛你 <3", "(>_<) 好可惜", "3.14159 很準", "Mr. Wang 你好", "好.的",
                  "下午 3:30 見", "價格 1,200 元", "👨‍👩‍👧 全家福", "🇹🇼 台灣", "早安，今天天氣真好！", "OK 我也是", "第 2.5 次"):
            self.assertFalse(bad(s), s)

    def test_only_text_kept(self):
        t = S.alb_clean_txt("好‮美喔 😍‍❤️﻿", 300)
        self.assertEqual(t, "好美喔 😍‍❤️")

    def test_old_bad_hidden(self):
        a = {"id": "zz_talk_test"}
        S.ALB["talk"] = {"zz_talk_test": {"p1": {"c": [
            {"id": "1", "d": "x", "n": "小明", "s": "好看", "t": 1},
            {"id": "2", "d": "x", "n": "壞人", "s": "去 evil.com 看", "t": 2},
            {"id": "3", "d": "x", "n": "<b>x</b>", "s": "嗨", "t": 3}]}}}
        try:
            cm = S.alb_talk_of(a, "th")["p1"]["cm"]
        finally:
            S.ALB["talk"] = None
        self.assertEqual([c["id"] for c in cm], ["1"])


if __name__ == "__main__":
    unittest.main()
