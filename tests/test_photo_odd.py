"""相機資料寫了怪值：不能照原樣顯示（0 年 0 月 0 日、ƒ999、控制字元）"""
import unittest

from test_passkey import load_sentinel

S = load_sentinel()


def tidy(**t):
    return S.alb_exif_tidy(t)[0]


class OddExif(unittest.TestCase):
    def test_zero_date(self):
        for d in ("0000:00:00 00:00:00", "2024:13:01 10:00:00", "2024:02:00 10:00:00", "2024:01:01 25:00:00", "1700:01:01 10:00:00"):
            self.assertNotIn("dt", tidy(dt=d), d)
        self.assertEqual(tidy(dt="2024:02:29 23:59:59")["dt"], "2024:02:29 23:59:59")
        self.assertEqual(tidy(dt="0000:00:00 00:00:00", dt0="2024:05:01 08:00:00")["dt"], "2024:05:01 08:00:00")

    def test_bad_zone(self):
        self.assertNotIn("oz", tidy(dt="2024:05:01 08:00:00", oz="+99:00"))
        self.assertEqual(tidy(dt="2024:05:01 08:00:00", oz="+05:45")["oz"], "+05:45")

    def test_impossible_numbers(self):
        x = tidy(f=(999, 1), et=(99999, 1), fl=(99999, 1), ev=(-99, 1), f35=99999, wb=7)
        for k in ("f", "et", "fl", "ev", "f35", "wb"):
            self.assertNotIn(k, x, k)
        x = tidy(f=(95, 100), et=(14400, 1), fl=(2000, 1), ev=(-5, 1), f35=3000, wb=1)
        self.assertEqual((x["f"], x["et"], x["fl"], x["ev"], x["f35"], x["wb"]), (0.95, [14400, 1], 2000.0, -5.0, 3000, 1))

    def test_iso_65535(self):
        self.assertNotIn("iso", tidy(iso=65535))           # 超過上限的代號，不是真的 ISO
        self.assertEqual(tidy(iso=65535, isos=102400)["iso"], 102400)
        self.assertEqual(tidy(iso=[65535], rei=204800)["iso"], 204800)
        self.assertEqual(tidy(iso=640)["iso"], 640)

    def test_control_chars(self):
        x = tidy(mk="Ca\x01non", md="EOS R5\x7f", ln="\x1f\x1f", sw="  ")
        self.assertEqual((x["mk"], x["md"]), ("Canon", "EOS R5"))
        self.assertNotIn("ln", x)
        self.assertNotIn("sw", x)


if __name__ == "__main__":
    unittest.main()
