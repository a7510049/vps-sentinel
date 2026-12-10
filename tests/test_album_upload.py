"""相簿：朋友上傳不收的檔案在手機上先擋、失敗寫出原因；打不開的檔案朋友那頁不放"""
import os
import re
import unittest

from test_passkey import load_sentinel

S = load_sentinel()
JS = open(os.path.join(os.path.dirname(__file__), "..", "web", "album.js"), encoding="utf-8").read()


class Upload(unittest.TestCase):
    def test_client_list_matches_host(self):
        """手機上擋的副檔名跟主機收的一模一樣（MTS 不收）"""
        rx = re.search(r"const UPX = /(.+?)/i;", JS)[1]
        pat = re.compile(rx, re.I)
        host = (S.ALB_EXT | S.ALB_VID) - S.ALB_VTS
        cand = host | S.ALB_VTS | S.ALB_EXT2 | {".pdf", ".zip", ".svg", ".bmp", ".tif", ".txt", ".jpgx", ".heix"}
        for ext in cand:
            self.assertEqual(bool(pat.search("a" + ext)), ext in host, ext)
            self.assertEqual(bool(pat.search("A" + ext.upper())), ext in host, ext)

    def test_reasons_shown(self):
        """有成功也有失敗時寫原因；不收的、太大的都算進沒放上去的"""
        body = JS[JS.index("async function upGo"):JS.index("addEventListener(\"beforeunload\"")]
        self.assertIn("files.length + big.length + no.length - ok", body)
        self.assertIn("沒放上去：${why.join", body)
        self.assertIn('why.push("只能放照片、影片")', body)

    def test_gone(self):
        """做不出小圖的：只有 WebP、AVIF 又開放下載原圖才留著讓瀏覽器試，其他朋友看不到"""
        ok = {"n": "a.jpg"}
        bad_jpg = {"n": "a.jpg", "bad": 1}
        bad_raw = {"n": "a.cr3", "bad": 1}
        bad_up = {"n": f"{S.ALB_UPDIR}/某人/a.jpg", "bad": 1}
        self.assertFalse(S.alb_gone(ok, False, True))
        self.assertTrue(S.alb_gone(bad_jpg, False, True))
        self.assertTrue(S.alb_gone(bad_jpg, True, True))            # JPG ffmpeg 打不開，瀏覽器也打不開
        self.assertFalse(S.alb_gone({"n": "a.avif", "bad": 1}, True, True))   # AVIF 看 ffmpeg 版本：開放原圖時讓瀏覽器試
        self.assertTrue(S.alb_gone({"n": "a.avif", "bad": 1}, False, True))
        self.assertTrue(S.alb_gone(bad_raw, True, True))
        self.assertTrue(S.alb_gone(bad_up, True, True))
        self.assertFalse(S.alb_gone(bad_raw, False, False))        # 主機沒有 ffmpeg：每張都做不出小圖，照舊列出來


if __name__ == "__main__":
    unittest.main()
