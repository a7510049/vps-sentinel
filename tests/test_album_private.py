"""私人分享：主機產生 16 位密碼、打開改成最強、關掉改回原本的、換一組（2026-12-10 使用者要求）"""
import re
import unittest
from unittest import mock

from test_passkey import load_sentinel

S = load_sentinel()


class GenPw(unittest.TestCase):
    def test_shape(self):
        seen = set()
        for _ in range(300):
            p = S.alb_gen_pw()
            seen.add(p)
            self.assertEqual(len(p), 16)
            for cls in (r"[A-Z]", r"[a-z]", r"[2-9]", r"[!@#$%&*?\-_+=]"):
                self.assertRegex(p, cls)
            self.assertIsNone(re.search(r"[0O1lI\s\"'\\/<>`]", p))
        self.assertEqual(len(seen), 300)


class Toggle(unittest.TestCase):
    def setUp(self):
        self.a = {"id": "x1", "name": "測試", "private": False, "dl": 2, "loc": True, "shy": False, "snap": False,
                  "pw": None, "k": "k0", "dev": 0, "devs": {}, "wm": ""}
        self.all = {"x1": self.a}
        self.p = [mock.patch.object(S, "alb_all", lambda: self.all), mock.patch.object(S, "alb_save", lambda d: None),
                  mock.patch.object(S, "alb_kick", lambda i: None)]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def edit(self, **kw):
        return S.alb_edit({"id": "x1", **kw})

    def test_on_then_off_restores(self):
        self.assertTrue(self.edit(private=True)[0])
        a = self.a
        self.assertEqual((a["dl"], a["loc"], a["shy"], a["snap"]), (0, False, True, True))
        self.assertEqual(len(a["pwt"]), 16)
        self.assertTrue(S.alb_pw_ok(a, a["pwt"]))
        self.assertTrue(self.edit(private=False)[0])
        self.assertEqual((a["dl"], a["loc"], a["shy"], a["snap"], a["pw"]), (2, True, False, False, None))
        self.assertNotIn("pwt", a)
        self.assertNotIn("pv0", a)

    def test_keeps_what_you_changed_while_private(self):
        self.edit(private=True)
        self.edit(loc=True)                                     # 私人分享期間自己打開地點
        self.edit(private=False)
        self.assertTrue(self.a["loc"])
        self.assertEqual(self.a["dl"], 2)

    def test_old_password_comes_back(self):
        self.edit(pw="old-pass")
        self.edit(private=True)
        self.assertFalse(S.alb_pw_ok(self.a, "old-pass"))
        self.edit(private=False)
        self.assertTrue(S.alb_pw_ok(self.a, "old-pass"))

    def test_regenerate_and_no_typed_pw(self):
        self.edit(private=True)
        p1, k1 = self.a["pwt"], self.a["k"]
        self.assertTrue(self.edit(pwnew=True)[0])
        self.assertNotEqual(self.a["pwt"], p1)
        self.assertNotEqual(self.a["k"], k1)                    # 舊密碼輸對的瀏覽器要重輸
        self.assertFalse(S.alb_pw_ok(self.a, p1))
        self.assertFalse(self.edit(pw="my-own-password-123")[0])

    def test_created_private_goes_normal(self):
        self.a.update(private=True, dl=0, loc=False, shy=True, snap=True, pwt="x", pv0=dict(S.ALB_PV0))
        self.edit(private=False)
        self.assertEqual((self.a["dl"], self.a["loc"], self.a["snap"]), (2, True, False))


if __name__ == "__main__":
    unittest.main()


class NoOutside(unittest.TestCase):
    """私人分享不連任何外面的服務：地名只查內建的機場、景點、城市；查不到就沒有"""
    def test_offline_place(self):
        boom = mock.Mock(side_effect=AssertionError("連外了"))
        with mock.patch.multiple(S, alb_geo_ask=boom, alb_poi_near=boom, alb_wikidata_zh=boom, alb_bdc_zh=boom), \
                mock.patch.object(S, "alb_places", lambda: {}):
            self.assertEqual(S.alb_place(25.0777, 121.2328, wait=True, off=True)["ap"], 1)    # 在機場裡
            self.assertEqual(S.alb_place(25.0340, 121.5645, off=True)["n"], "台北101")
            self.assertIsNone(S.alb_place(10.0, -150.0, wait=True, off=True))              # 太平洋中間：沒有就不寫
        boom.assert_not_called()

    def test_known_place_reused(self):
        with mock.patch.object(S, "alb_places", lambda: {f"{25.0340:.3f},{121.5645:.3f}": {"n": "某處", "a": "", "c": "台北", "cc": "TW", "v": 99}}):
            self.assertEqual(S.alb_place(25.0340, 121.5645, off=True)["n"], "某處")


class FfRedo(unittest.TestCase):
    """沒有 ffmpeg 時做不出小圖的照片，等有了 ffmpeg 自動重做（2026-12-10 使用者要求）"""
    def setUp(self):
        self.a = {"id": "ffx1", "name": "測試"}
        self.idx = {"ph": {"p1": {}, "p2": {"bad": 1}, "p3": {"bad": 2}, "p4": {"bad": 1, "rw": 1}, "p5": {"bad": "ff"}}}
        self.p = [mock.patch.object(S, "alb_all", lambda: {"ffx1": self.a}), mock.patch.object(S, "sec_dump", lambda *x: None),
                  mock.patch.dict(S.ALB["idx"], {"ffx1": self.idx})]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def test_mark_remembers_why(self):
        with mock.patch.object(S, "alb_ff", lambda: None):
            S.alb_mark_bad(self.a, "p1")
        self.assertEqual(self.idx["ph"]["p1"]["bad"], "ff")
        with mock.patch.object(S, "alb_ff", lambda: (["ffmpeg"], None)):
            S.alb_mark_bad(self.a, "p1")
        self.assertEqual(self.idx["ph"]["p1"]["bad"], 2)

    def test_redo_when_ffmpeg_arrives(self):
        with mock.patch.object(S, "alb_ff", lambda: None):
            S.alb_unbad(self.a, self.idx)
        self.assertEqual(self.idx["ph"]["p5"]["bad"], "ff")             # 還沒有 ffmpeg：不動
        with mock.patch.object(S, "alb_ff", lambda: (["ffmpeg"], None)), mock.patch.object(S, "log", lambda *x: None):
            S.alb_unbad(self.a, self.idx)
        ph = self.idx["ph"]
        self.assertNotIn("bad", ph["p2"])                                # 舊版記的：重做一次
        self.assertNotIn("bad", ph["p5"])
        self.assertEqual(ph["p3"]["bad"], 2)                             # 有 ffmpeg 還做不出來：真的壞，不重做
        self.assertEqual(ph["p4"]["bad"], 1)                             # 相機原始檔裡沒預覽：ffmpeg 也沒用

    def test_recheck_after_ten_minutes(self):
        with mock.patch.dict(S.ALB, {"ff": False, "ff_t": S.time.time() - 601}), mock.patch.dict(S.os.environ, {}, clear=False), \
                mock.patch.object(S, "alb_ff_find", lambda: S.ALB.__setitem__("ff", (["ffmpeg"], None)) or S.ALB["ff"]), \
                mock.patch.object(S, "alb_kick", mock.Mock()) as kick, mock.patch.object(S.threading, "Thread") as th:
            S.os.environ.pop("SENTINEL_ALB_FF", None)
            self.assertTrue(S.alb_ff())
            th.assert_called_once()                                      # 之前沒有、現在有：叫每本相簿重做
