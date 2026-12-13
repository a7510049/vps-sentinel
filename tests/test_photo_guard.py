"""照片資訊存起來之前的最後一關：只有固定幾種值的欄位只收那幾種，數字有上下限，字有長度上限"""
import math
import unittest

from test_passkey import load_sentinel

S = load_sentinel()


def guard(x=None, **top):
    return S.alb_guard({"w": 4000, "h": 3000, "x": x or {}, "g": None, "ori": 1, "mv": S.ALB_MV, "gs": [], **top})


class Guard(unittest.TestCase):
    def test_focus_sources(self):
        pts = [(100, 200, 1000, 1000, .06), (750, 600, 1000, 1000, .04)]
        x = S.alb_focus({}, {"fp": pts[0], "fps": pts}, 6, 0, 1000, 1000)
        self.assertEqual(guard(x)["x"]["afps"], [[.8, .1, .06], [.4, .75, .04]])
        self.assertIsNone(S.alb_qa_point(guard(x)))
        area = S.alb_focus({"sa": [250, 500]}, {}, 1, 0, 1000, 1000)
        self.assertEqual(area["afkind"], "subject")
        self.assertIsNone(S.alb_qa_point(guard(area)))
        for kind in ("area", "selected"):
            self.assertIsNone(S.alb_qa_point(guard({"afp": x["afp"], "afkind": kind})))
        self.assertIsNone(S.alb_qa_point(guard({"afp": x["afp"], "ms": {"af": "手動對焦"}})))
        self.assertEqual(S.alb_qa_point(guard({"afp": x["afp"]})), x["afp"])

    def test_fixed_values(self):
        x = guard({"ep": 9, "mm": 7, "sc": 4, "em": 3, "wb": 2, "fla": 0x80, "f35e": 5})["x"]
        self.assertEqual(x, {})
        x = guard({"ep": 8, "mm": 255, "sc": 3, "em": 2, "wb": 1, "fla": 0x5F, "f35e": 1})["x"]
        self.assertEqual(x, {"ep": 8, "mm": 255, "sc": 3, "em": 2, "wb": 1, "fla": 0x5F, "f35e": 1})
        self.assertEqual(guard(ori=9)["ori"], 1)

    def test_numbers(self):
        x = guard({"et": [1, 4294967295], "f": 999.0, "fl": 1e300, "ev": float("nan"), "iso": 10 ** 12, "f35": -5,
                   "fps": 1e9, "vb": -1, "fd": float("inf"), "zr": [10, 1e9], "rs": [0, 10 ** 9], "afp": [2, .5, .1],
                   "fcs": [[.5, .5, .1, .1], [9, 9, 9, 9]], "dr": {"ra": 1e12, "sp": float("nan"), "gp": -45.0},
                   "ms": {"k": 99999, "ws": [99, 0, "ab"], "bk": 10 ** 15}})["x"]
        self.assertEqual(x, {"fcs": [[.5, .5, .1, .1]], "dr": {"gp": -45.0}})
        x = guard({"et": [1, 8000], "f": 1.4, "fl": 50.0, "ev": -0.7, "iso": 409600, "f35": 75, "fps": 239.76, "vb": 150.2,
                   "fd": 3.2, "zr": [24.0, 70.0], "rs": [8192, 5464], "afp": [.4, .5, .05], "ms": {"k": 5200, "ws": [-3, 2, "ab"]}})["x"]
        self.assertEqual(x["et"], [1, 8000])
        self.assertEqual(x["ms"], {"k": 5200, "ws": [-3, 2, "ab"]})
        self.assertEqual(len(x), 13)

    def test_top_level(self):
        m = guard(w=10 ** 9, h=-3, dur=1e12, g=[91, 0, None, None], sz=float("inf"), hd=1e9)
        self.assertEqual((m["w"], m["h"]), (4, 3))
        self.assertNotIn("dur", m)
        self.assertIsNone(m["g"])
        self.assertNotIn("sz", m)
        self.assertNotIn("hd", m)
        g = guard(g=[25.0, 121.5, 1e9, 725.0])["g"]
        self.assertEqual(g, [25.0, 121.5, None, 5.0])     # 方向轉成 0～360；海拔不可能就不寫

    def test_text_and_shape(self):
        x = guard({"mk": "A" * 5000, "md": ["不是字"], "ms": {"st": "\x01" + "風" * 500, "fx": ["x" * 300] * 100, "zz": {"a": {"b": {"c": 1}}}}})["x"]
        self.assertEqual(len(x["mk"]), 80)
        self.assertNotIn("md", x)
        self.assertEqual(x["ms"]["st"], "風" * 120)
        self.assertEqual(len(x["ms"]["fx"]), 16)
        self.assertEqual(len(x["ms"]["fx"][0]), 120)
        self.assertNotIn("zz", x["ms"])                    # 太深的不留

    def test_unknown_numbers_finite(self):
        x = guard({"ms": {"q1": float("nan"), "q2": 1e300, "q3": 42, "q4": True}})["x"]
        self.assertEqual(x["ms"], {"q3": 42, "q4": True})

    def test_meta_uses_guard(self):
        import os, tempfile
        d = tempfile.mkdtemp()
        f = os.path.join(d, "a.jpg")
        with open(f, "wb") as o:
            o.write(b"\xff\xd8\xff\xd9")
        m = S.alb_meta(f)
        self.assertTrue(all(isinstance(v, (int, float)) and math.isfinite(v) for v in (m["w"], m["h"])))


if __name__ == "__main__":
    unittest.main()
