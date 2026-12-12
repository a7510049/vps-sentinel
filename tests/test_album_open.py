"""相簿看大圖：從格子點開的那一下"""
import os
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(n):
    with open(os.path.join(WEB, n), encoding="utf-8") as f:
        return f.read()


class OpenFromTile(unittest.TestCase):
    def test_ios_hdr_failure_keeps_sdr_separate(self):
        js = read("album.js")
        lab = js[js.index("function hdrLab("):js.index("function openLb(")]
        queue = js[js.index("  function bigQ(){"):js.index("  function zbMake(){")]
        error = queue[queue.index("m.onerror = () =>"):]
        self.assertLess(error.index("m.src = standardHdr(m.src)"), error.index("loadSdrPreview(zw, m)"))
        self.assertLess(error.index("if (isPq(m.src)) return"), error.index("m.src = pqHdr(base)"))
        self.assertIn("if (zw !== cur()) return next()", queue)
        self.assertIn("preview.replaceWith(im)", js)
        self.assertIn('img?.dataset.sdr ? "SDR 大圖"', js)
        self.assertIn('D:standardHdr(url.href) + "&lab=uhdr"', lab)
        self.assertIn("im.src = standardHdr(im.src)", lab)
        self.assertIn("im.src = standardHdr(im.src)", js[js.index("  function xlGo(){"):])
        self.assertIn('type:"album-image-status"', read("album-sw.js"))
        self.assertIn('data?.type === "album-image-status"', js)

    def test_close_while_loading_keeps_visible_preview(self):
        js = read("album.js")
        close = js[js.index("  function close(flick){"):js.index("  S.close = close;")]
        self.assertIn("S.freeze = !oh && !jump && !isVid(p)", close)
        self.assertIn('track.querySelectorAll("img.s2[src]:not(.ok)").forEach(stopPending)', close)
        self.assertIn("S.pendingXL?.forEach(stopPending)", close)
        self.assertIn("unopened && S.freeze", close)
        load = js[js.index("      m.onload = () => {", js.index("  function bigQ(){")):]
        self.assertLess(load.index("if (S.closing"), load.index("m.decode()"))

    def test_fullscreen_hdr_and_resolution(self):
        js = read("album.js")
        queue = js[js.index("  function bigQ(){"):js.index("  function zbMake(){")]
        self.assertLess(queue.index("m.onerror = () =>"), queue.index("m.src = base;"))
        self.assertIn("if (zw === cur()) xlSoon()", queue)
        self.assertIn("if (moved) { stripAt(); xlSoon(); }", js)
        self.assertIn("delete zw.dataset.xl", js)
        self.assertIn('const big = zw.querySelector("img.s2.ok")', js)
        self.assertIn('im.src = src(p, "x")', js)
        self.assertIn('if (IOS && p.hdr && !isVid(p))', js)
        self.assertIn(".zw .s2.hdr-photo{dynamic-range-limit:no-limit}", read("album.css"))

    def test_reuse_tile_image(self):
        """格子上已經是清楚的圖（放大過的格子、精選、封面）：直接用同一張開始長大，不先換成糊的預覽和小圖再重抓大圖。
        以前比網址時多了 access 永遠對不上，第一次點開會「清楚→糊→清楚」閃一下（2026-12-11 使用者回報）"""
        js = read("album.js")
        self.assertNotIn("ti.currentSrc === lu", js)
        self.assertIn('bare = u => u.replace(/[?&]access=[^&]*/, "")', js)
        self.assertIn("if (big && tu && bare(tu) === bare(lu)) { const bu = big.dataset.src; big.src = tu;", js)
        self.assertIn("else if (sm && tu && tu !== sm.currentSrc && ti.naturalWidth > (sm.complete ? sm.naturalWidth : 0)) { const su = sm.src; sm.src = tu;", js)
        self.assertIn("sm.getAnimations().forEach(a => a.finish())", js)   # 小圖那層直接清楚，不另外關淡入（不算新增動畫）

    def test_hdr_and_decode_failure_keep_big_image(self):
        """HDR 照片不借格子（格子是一般亮度的那份），走原本的路載 HDR 大圖；借來的圖解不開就放回去照原本的路載，不會停在小圖（2026-12-11 使用者回報點開劣化、沒有 HDR）"""
        js = read("album.js")
        self.assertIn("const hdr = PH[i].hdr && !SDRK.l, tu = !hdr && ti", js)
        self.assertIn('big.removeAttribute("src"); big.dataset.src = bu; if (!S.hold) bigQ();', js)
        self.assertIn("if (!(sm.complete && sm.naturalWidth)) sm.src = su;", js)

    def test_tile_hidden_after_growth_starts(self):
        """點開時格子等放大的動畫真的開始（ready）才空出來；以前同一格就藏，iPhone 第一次畫大圖慢一兩格，格子變成黑洞閃一下（2026-12-11 使用者錄影）"""
        js = read("album.js")
        self.assertIn('{duration:360, easing:EASE}).ready.then(() => { if (LB === S && !S.closing) goneSet(); }, () => {});', js)
        self.assertNotIn('big.style.transition = ""; goneSet();', js)


if __name__ == "__main__":
    unittest.main()
