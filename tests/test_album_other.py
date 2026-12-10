"""相簿：截圖、網路圖片判斷（收在最後的「其他圖片」）"""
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


if __name__ == "__main__":
    unittest.main()
