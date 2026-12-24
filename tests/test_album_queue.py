"""相簿背景工作的順序：每一本的小圖先做完，再查地名、轉影片（以前一本全部做完才輪到下一本，第二本要等好幾分鐘）"""
import os
import tempfile
import time
import unittest
from unittest import mock

from test_passkey import load_sentinel

S = load_sentinel()


class SmallFirst(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log, self.hook, self.delay = [], {}, 0       # hook：第一次做這種事時順便跑；delay：做一張小圖要多久
        self.albums = {i: {"id": i, "name": i, "dir": i, "loc": True} for i in "ab"}
        self.idx = {}
        for i in "ab":
            ph = {f"{i}{k}": {"n": f"{i}{k}.jpg", "w": 4, "h": 3, "g": [25 + k, 121], "vid": k == 3} for k in range(4)}
            self.idx[i] = {"ph": ph, "order": list(ph)}

        def make(a, pid, m, *_, **__):
            time.sleep(self.delay)
            self.log.append(("小圖", pid))
            open(self.small(pid), "w").close()
            return True

        def slow(kind):
            def run(*args, **_):
                self.log.append((kind, args[1] if kind == "影片" else args[0]))
                fn = self.hook.pop(kind, None)
                if fn:
                    fn()
                return True
            return run
        self.p = [mock.patch.object(S, n, v) for n, v in {
            "alb_all": lambda: self.albums, "alb_index": lambda a, scan=True: self.idx[a["id"]], "alb_ckey": lambda a, pid, m, *_: pid,
            "alb_cfile": lambda ck, kind: self.small(ck), "alb_make": make, "alb_place": slow("地名"), "alb_vmake": slow("影片"),
            "alb_unbad": lambda *_: None, "alb_qa_make": lambda *_: None, "alb_hid": lambda a: set(), "alb_up_who": lambda n: "", "alb_other": lambda m: False,
            "alb_wx_days": lambda *_: {}, "alb_raw_ok": lambda a: False, "alb_vinfo": lambda *_: None, "alb_cv_redo": lambda *_: None, "alb_gc": lambda: None}.items()]
        for x in self.p:
            x.start()

    def tearDown(self):
        self.albums.clear()
        self.done()
        for x in self.p:
            x.stop()
        self.tmp.cleanup()

    def small(self, pid):
        return os.path.join(self.tmp.name, pid)

    def done(self, sec=8):
        t = time.time()
        while time.time() - t < sec:
            with S.ALB_LOCK:
                if not S.ALB["q"]:
                    return True
            time.sleep(.02)
        return False

    def wait_small(self, *pids, sec=2):
        t = time.time()
        while time.time() - t < sec:
            if all(os.path.exists(self.small(p)) for p in pids):
                return True
            time.sleep(.02)
        return False

    def test_all_small_before_places(self):
        with S.ALB_LOCK:                                  # 兩本一起排進來
            S.alb_kick("a")
            S.alb_kick("b")
        self.assertTrue(self.done())
        kinds = [k for k, _ in self.log]
        self.assertEqual(kinds[:8], ["小圖"] * 8, self.log)     # 兩本的小圖都做完，才開始查地名
        self.assertEqual((kinds.count("地名"), kinds.count("影片")), (8, 2), self.log)

    def test_new_album_while_slow(self):
        for kind in ("地名", "影片"):                      # 第一本查地名、轉影片到一半才建立第二本：小圖馬上做，不等它
            with self.subTest(kind):
                got = []
                for p in list(self.idx["a"]["ph"]) + list(self.idx["b"]["ph"]):
                    if os.path.exists(self.small(p)):
                        os.remove(self.small(p))
                self.hook[kind] = lambda got=got: (S.alb_kick("b"), got.append(self.wait_small(*self.idx["b"]["order"])))
                S.alb_kick("a")
                self.assertTrue(self.done())
                self.assertEqual(got, [True], self.log)

    def test_new_photo_same_album(self):
        got = []

        def add():                                        # 查地名到一半，朋友又放了一張
            ph = dict(self.idx["a"]["ph"], a9={"n": "a9.jpg", "w": 4, "h": 3, "g": [40, 121]})
            self.idx["a"] = {"ph": ph, "order": list(ph)}
            S.alb_kick("a")
            got.append(self.wait_small("a9"))
        self.hook["地名"] = add
        S.alb_kick("a")
        self.assertTrue(self.done())
        self.assertEqual(got, [True], self.log)
        self.assertIn(("地名", 40), self.log)                  # 新的那張地名也會查

    def test_heavy_work_waits_for_small(self):
        self.idx["a"]["ph"]["a2"]["vid"] = True           # 第一本有兩支影片

        def second():                                     # 轉第一支時建立第二本；第一支轉完，下一支先等第二本的小圖（小主機不要兩邊一起搶）
            self.delay = .05
            S.alb_kick("b")
        self.hook["影片"] = second
        S.alb_kick("a")
        self.assertTrue(self.done())
        self.assertLess(self.log.index(("小圖", "b3")), self.log.index(("影片", "a3")), self.log)

    def test_redo_after_ffmpeg_installed(self):
        for p in self.idx["a"]["order"]:                  # 小圖都有了，只有一張是當初沒有轉檔程式做不出來的
            if p != "a1":
                open(self.small(p), "w").close()
        self.idx["a"]["ph"]["a1"]["bad"] = "ff"
        with mock.patch.object(S, "alb_unbad", lambda a, idx: idx["ph"]["a1"].pop("bad", None)):
            S.alb_kick("a", small=False)                  # 只補地名、影片的那種：一樣要發現它、重做
            self.assertTrue(self.done())
        self.assertIn(("小圖", "a1"), self.log)

    def test_removed_album_leaves_queue(self):
        self.delay = .05
        S.alb_kick("a")
        S.alb_kick("b")
        self.albums.pop("b")                              # 還在排隊就收回
        S.alb_kill("b")
        self.assertTrue(self.done())
        self.assertFalse([x for x in self.log if str(x[1]).startswith("b")], self.log)


if __name__ == "__main__":
    unittest.main()
