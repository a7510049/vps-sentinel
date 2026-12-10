"""相簿：返回鍵、全螢幕、通知打勾（2026-12-10 跑相簿找到的）"""
import os
import re
import unittest

JS = open(os.path.join(os.path.dirname(__file__), "..", "web", "album.js"), encoding="utf-8").read()


class AlbumBack(unittest.TestCase):
    def test_back_closes_panel_first(self):
        """手機開著資訊、留言、「⋯」選單按返回：只收那一層、照片留著（以前整個大圖關掉，再按一次就離開相簿）"""
        pop = JS[JS.index('addEventListener("popstate"'):]
        pop = pop[:pop.index("\n});") + 4]
        self.assertIn("LB.sub && LB.sub()", pop)
        self.assertIn("histPush({lb:1})", pop)
        sub = re.search(r"S\.sub = \(\) => \{(.+?)\};", JS)
        self.assertTrue(sub, "大圖要有 S.sub")
        for k in ('"mo"', "lbMenu(false)", "S.info", "setInfo(false)"):
            self.assertIn(k, sub[1])

    def test_fullscreen_exit_closes_slideshow(self):
        """電腦播放回憶：Esc 被瀏覽器拿去退出全螢幕時，播放回憶一起關（以前要按兩次）"""
        i = JS.index("el.requestFullscreen().then(")
        body = JS[i:i + 800]
        self.assertIn('"fullscreenchange"', body)
        self.assertIn("lbBack(S)", body)
        self.assertIn("removeEventListener(\"fullscreenchange\"", body)

    def test_toast_checkmark_matches_texts(self):
        """做完的事打勾：判斷用的字要跟真的通知文字對得上（改字後「上傳完成」「已刪除」沒打勾過）"""
        rx = re.search(r"const ok = /(.+?)/\.test\(t\);", JS)[1]
        pat = re.compile(rx)
        for t in ("上傳完成", "上傳完成，經管理員確認後就會顯示在相簿中", "已刪除", "已複製座標", "已複製連結", "開始下載 3 個檔案"):
            self.assertTrue(pat.search(t), t)
            self.assertIn(t.split("，")[0].replace("3", "${n}") if "下載" in t else t.split("，")[0], JS)
        for t in ("已上傳 2 個檔案，另有 1 個檔案過大", "刪除失敗，請稍後再試", "無法複製座標", "上傳失敗，請再試一次"):
            self.assertFalse(pat.search(t), t)


if __name__ == "__main__":
    unittest.main()
