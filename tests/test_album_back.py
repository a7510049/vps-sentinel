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
        rx = re.search(r"const ok = /(.+?)/\.test\([tk]\);", JS)[1]
        pat = re.compile(rx)
        for t in ("上傳完成", "上傳完成，經管理員確認後就會顯示在相簿中", "已刪除", "已複製座標", "已複製連結", "開始下載 3 個檔案"):
            self.assertTrue(pat.search(t), t)
            self.assertIn(t.split("，")[0].replace("3", "{n}") if "下載" in t else t.split("，")[0], JS)
        for t in ("已上傳 2 個檔案，另有 1 個檔案過大", "刪除失敗，請稍後再試", "無法複製座標", "上傳失敗，請再試一次"):
            self.assertFalse(pat.search(t), t)

    def test_toast_cross_for_refusals(self):
        """明確拒絕的通知打叉（2026-12-11 使用者同意的清單）；出錯可以再試、提醒的維持 i"""
        rx = re.compile(re.search(r"const no = /(.+?)/\.test\([tk]\);", JS)[1])
        PY = open(os.path.join(os.path.dirname(__file__), "..", "album.py"), encoding="utf-8").read()
        for t in ("上傳鎖定", "只能上傳照片和影片", "相簿已滿，無法再上傳", "你已達到上傳上限", "已達今日上傳上限，請明天再試",
                  "檔案太大（照片最多 50 MB、影片 500 MB）", "照片太大（最多 1 億像素）", "一次最多可選取 20 個檔案", "留言不能包含連結",
                  "留言只能包含文字和表情符號", "名字只能使用文字和表情符號", "申請次數過多，請稍後再試", "這台裝置不能請求"):
            self.assertTrue(rx.search(t), t)
            self.assertTrue(t[:5] in JS or t[:5] in PY, t)
        for t in ("送出失敗，請稍後再試", "無法連線，請稍後再試", "照片處理中，請稍候", "留言太頻繁，請稍後再試", "沒有檔案",
                  "已上傳 2 個檔案，另有 1 個檔案過大", "上傳完成"):
            self.assertFalse(rx.search(t), t)
        self.assertIn('I(ok ? "ck" : no ? "x" : "info")', JS)
        pmap = JS[JS.index("const P = {"):JS.index("};", JS.index("const P = {"))]
        for n in ("ck", "x", "info"):   # 圖示名稱要在相簿的圖示表裡（寫錯名字會畫出空白）
            self.assertRegex(pmap, r"(^|[\s{,])" + n + r":ICONS\[", n)


    def test_page_zoom_allowed(self):
        """相簿可以兩指放大整頁（WCAG 1.4.4，2026-12-11 使用者選的）；照片牆大小改用觸控螢幕的 ＋－ 鈕"""
        root = os.path.join(os.path.dirname(__file__), "..", "web")
        html = open(os.path.join(root, "album.html"), encoding="utf-8").read()
        css = open(os.path.join(root, "album.css"), encoding="utf-8").read()
        vp = re.search(r'name="viewport" content="([^"]+)"', html)[1]
        self.assertNotIn("user-scalable=no", vp)
        self.assertNotIn("maximum-scale", vp)
        self.assertNotRegex(css, r"html,body\{touch-action:(none|pan-x pan-y)")
        self.assertNotIn('"gesturestart", "gesturechange", "gestureend"].forEach(t => document.addEventListener(t, e => e.preventDefault()', JS)
        self.assertEqual(JS.count("TCH ? `"), 2)   # 選單和標題列的 ＋－ 鈕


    def test_bar_no_pop_after_cover(self):
        """慢慢往下捲過封面，標題列不能先冒出來再收（2026-12-11 使用者 iPhone 回報）；慢慢拖要累計距離"""
        body = JS[JS.index("const dy = y - LASTY;"):JS.index("const barOn = y > H - 90 && !BARDOWN;")]
        self.assertNotRegex(body, r"y <= H - 90 \|\|[^\n]*BARDOWN = false")   # 封面這段不能一律歸零
        self.assertIn("else if (y <= H - 90) { if (dy > 0) BARDOWN = true;", body)
        self.assertIn("BARACC > 14", body)
        self.assertIn("BARACC < -10", body)


    def test_option_press_same(self):
        """選項按下去一樣（2026-12-11 使用者要求）：選單、器材相機卡、鏡頭列、入口卡共用一條，底色亮一階、不縮小"""
        css = open(os.path.join(os.path.dirname(__file__), "..", "web", "album.css"), encoding="utf-8").read()
        self.assertIn(":is(.kmenu button,.lbm>*,.gbox .gcam,.glr,.ecard):active{background-color:var(--prs)}", css)
        for sel in (".kmenu button:active", ".lbm>*:active", ".gcam:active", ".ecard:active", ".glr:active"):
            self.assertNotIn(sel + "{", css, sel + " 不能再自己寫一套按下效果")


if __name__ == "__main__":
    unittest.main()
