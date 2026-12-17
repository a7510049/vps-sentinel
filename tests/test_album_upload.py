"""相簿：朋友上傳不收的檔案在手機上先擋、失敗寫出原因；打不開的檔案朋友那頁不放"""
import json
import os
import re
import shutil
import subprocess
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

    @unittest.skipUnless(shutil.which("node"), "沒有 node")
    def test_reasons_shown(self):
        """放完的提示：只算照片、影片（放好幾個、幾個怎樣），不是照片影片的不算數、最後提一句；只放一個就直接說原因"""
        src = JS[JS.index("const UPS ="):JS.index("const upLim")].replace("const UPS", "var UPS")
        cases = [[1, {"只能上傳照片和影片": 1, "打不開這個檔案": 1}, False], [0, {"只能上傳照片和影片": 2}, False], [0, {"不是照片或影片": 1}, True], [2, {"只能上傳照片和影片": 3}, False],
                 [0, {"檔案太大（照片最多 50 MB、影片 500 MB）": 1}, True], [3, {"相簿已滿，無法再上傳": 2}, False], [1, {"檔案太大（照片最多 50 MB、影片 500 MB）": 2}, False], [0, {"打不開這個檔案": 1, "上傳失敗，請再試一次": 1}, False], [2, {}, False]]
        from test_album_daysum import i18n
        js = i18n(JS) + src + "\nconst D = {up: 2};\nfor (const [ok, w, one] of " + json.dumps(cases, ensure_ascii=False) + ") console.log(upSum(ok, new Map(Object.entries(w)), one));"
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual(out, ["已上傳 1 個檔案，另有 1 個檔案打不開，只能上傳照片和影片", "只能上傳照片和影片", "只能上傳照片和影片",
                               "已上傳 2 個檔案，只能上傳照片和影片", "檔案太大（照片最多 50 MB、影片 500 MB）", "已上傳 3 個檔案，另有 2 個檔案沒傳上去（相簿已滿，無法再上傳）",
                               "已上傳 1 個檔案，另有 2 個檔案過大", "有 1 個檔案打不開，有 1 個檔案沒傳上去", "上傳完成"])
        body = JS[JS.index("async function upGo"):JS.index("addEventListener(\"beforeunload\"")]
        self.assertIn("toast(upSum(ok, why, one))", body)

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
