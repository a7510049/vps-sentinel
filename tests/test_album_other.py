"""相簿：截圖、網路圖片判斷（收在最後的「其他圖片」）"""
import os
import shutil
import subprocess
import tempfile
import unittest

from test_passkey import load_sentinel

S = load_sentinel()


def other(t, n="IMG_0001.jpg", **m):
    x, _, _ = S.alb_exif_tidy(t)
    return S.alb_other({"n": n, "x": x, **m})


class AlbumOther(unittest.TestCase):
    def test_camera_photo(self):
        """相機、手機拍的：有型號或拍攝時間就是照片"""
        self.assertFalse(other({"mk": "Canon", "md": "EOS R5", "dt": "2026:01:02 03:04:05"}))
        self.assertFalse(other({"dt": "2026:01:02 03:04:05"}))                       # 型號被拿掉、拍攝時間還在
        self.assertFalse(other({"mk": "Apple", "dt0": "2026:01:02 03:04:05"}))       # 有型號：修改時間也照用

    def test_only_modify_time_is_web_image(self):
        """只有修改時間（Photoshop、Canva 存出來的網路圖片）：以前當成那天拍的照片"""
        self.assertTrue(other({"sw": "Adobe Photoshop 25.0 (Windows)", "dt0": "2026:01:02 03:04:05"}))
        self.assertTrue(other({"dt0": "2026:01:02 03:04:05"}))
        x, _, _ = S.alb_exif_tidy({"dt0": "2026:01:02 03:04:05"})
        self.assertEqual(x.get("dt"), "2026:01:02 03:04:05")                        # 日期照樣留著給「其他圖片」顯示

    def test_screenshot(self):
        """截圖：iPhone 註解、截圖檔名、截圖程式寫在 Software"""
        self.assertTrue(other({"uc": list(b"ASCII\x00\x00\x00Screenshot"), "dt": "2026:01:02 03:04:05"}))
        self.assertTrue(other({"dt": "2026:01:02 03:04:05"}, n="Screenshot_20260102-030405.png"))
        for sw in ("Snipping Tool", "ShareX", "Greenshot", "Screenshot"):
            self.assertTrue(other({"sw": sw, "dt": "2026:01:02 03:04:05"}), sw)
        self.assertFalse(other({"sw": "Adobe Lightroom", "mk": "SONY", "dt": "2026:01:02 03:04:05"}))   # 修過的相機照片不算

    def test_no_info(self):
        """什麼都沒有（聊天軟體存下來的、網路圖片）"""
        self.assertTrue(other({}))
        self.assertFalse(other({}, vid=1))                                           # 影片不分

    def test_filename_date(self):
        """檔名裡的日期：手機相機、三星、Pixel、WhatsApp（只有日期）；不合理、未來、截圖檔名不算"""
        f = S.alb_fn_dt
        self.assertEqual(f("IMG_20250601_101010.jpg"), ("2025:06:01 10:10:10", False))
        self.assertEqual(f("PXL_20250601_101010123.jpg"), ("2025:06:01 10:10:10", False))
        self.assertEqual(f("20250601_101010.jpg"), ("2025:06:01 10:10:10", False))
        self.assertEqual(f("IMG-20250601-WA0001.jpg"), ("2025:06:01 12:00:00", True))
        for n in ("IMG-20251399-WA0001.jpg", "IMG_20991231_101010.jpg", "S__12345.jpg", "IMG_1234.JPG", "1717200000000.jpg", "Screenshot_20250601-101010.png"):
            self.assertEqual(f(n), (None, False), n)

    @unittest.skipUnless(shutil.which("ffmpeg"), "沒有 ffmpeg")
    def test_stripped_photo_goes_back_to_its_day(self):
        """拍攝資料被拿掉、檔名有日期：照檔名放回那天（不收在其他圖片）；WhatsApp 只有日期記 dtd"""
        d = tempfile.mkdtemp()
        try:
            for n in ("IMG-20250601-WA0001.jpg", "20250602_080910.jpg", "S__123.jpg", "Screenshot_20250601-101010.jpg"):
                subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=64x48", "-frames:v", "1", os.path.join(d, n)], check=True)
            meta = {n: S.alb_meta(os.path.join(d, n)) for n in os.listdir(d)}
            wa, sm = meta["IMG-20250601-WA0001.jpg"], meta["20250602_080910.jpg"]
            self.assertEqual((wa["x"]["dt"], wa["x"].get("dtd"), wa["x"].get("dtn")), ("2025:06:01 12:00:00", 1, 1))
            self.assertEqual((sm["x"]["dt"], sm["x"].get("dtd")), ("2025:06:02 08:09:10", None))
            for n, want in (("IMG-20250601-WA0001.jpg", False), ("20250602_080910.jpg", False), ("S__123.jpg", True), ("Screenshot_20250601-101010.jpg", True)):
                self.assertEqual(S.alb_other({"n": n, **meta[n]}), want, n)
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
