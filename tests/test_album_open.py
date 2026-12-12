"""相簿看大圖：從格子點開的那一下"""
import os
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(n):
    with open(os.path.join(WEB, n), encoding="utf-8") as f:
        return f.read()


class OpenFromTile(unittest.TestCase):
    def test_hdr_only_for_current_fullscreen_photo(self):
        js = read("album.js")
        queue = js[js.index("  function bigQ(){"):js.index("  function zbMake(){")]
        self.assertIn('const large = fullPhoto(p)', js)
        self.assertNotIn("&hdr=", js)
        self.assertLess(queue.index("zw !== cur()"), queue.index("m.src = base;"))
        self.assertIn("preview?.currentSrc !== fallback", queue)
        self.assertIn("nextSlide(sdr(p), true)", js)
        self.assertIn("nextSlide(sdr(PH[it.i]))", js)
        self.assertNotIn("data-hdrlab", js)

    def test_hdr_tag_follows_decoded_image(self):
        js = read("album.js")
        self.assertIn('data-hdr-tag hidden', js)
        self.assertIn('p.hdr && !SDRK.l && !isVid(p) ? "&gain=1"', js)
        self.assertIn('S.infP === PH[S.i]', js)
        self.assertIn('hdrScreen.matches', js)
        self.assertIn('img?.dataset.hdrDecoded === "1"', js)
        self.assertIn('zw.classList.contains("s2ok")', js)
        self.assertIn('if (entering && anim()) tag.animate([{opacity:0}, {opacity:1}]', js)
        self.assertIn('.tag.hdr[hidden]{display:inline-block;visibility:hidden}', read("album.css"))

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
        self.assertIn("if (need <= resolution && zoom < 1.5) return", js)
        self.assertIn("previous <= S.xlAt && s > S.xlAt", js)
        self.assertIn("S.z?.s > 1.02 ? 0 : 450", js)
        xl = js[js.index("  function xlGo(){"):js.index("  S.fitAll =")]
        self.assertIn("IOS && !(S.z?.s > 1.02)", xl)
        self.assertIn("big.replaceWith(im)", xl)
        self.assertIn("big.before(im)", xl)
        self.assertIn('big.className = "xl-cover"', xl)
        self.assertIn("runAn(big, [{opacity:1}, {opacity:0}]", xl)
        self.assertIn("if (!anim()", xl)
        self.assertIn("im.decode().then", xl)
        self.assertNotIn("im.decode && !IOS", xl)
        self.assertIn('track.querySelectorAll(".xl-cover")', js)
        self.assertNotIn("big.src =", xl)
        self.assertLess(xl.index("im.onload = () =>"), xl.index('im.src = big._xlRetry'))
        self.assertIn('m.classList.contains("hdr-photo") && tries === 0', queue)
        self.assertLess(queue.index('m.src = base + "&r=1"'), queue.index('m.classList.remove("hdr-photo")'))
        self.assertIn('sdrOnly ? sdr(p, true) : fullPhoto(p, "x")', js)
        self.assertIn('if (p.hdr && !SDRK.l && !isVid(p))', js)
        self.assertIn(".zw .s2.hdr-photo{dynamic-range-limit:no-limit}", read("album.css"))

    def test_hdr_fades_preview_and_can_reverse_on_close(self):
        js = read("album.js")
        queue = js[js.index("  function bigQ(){"):js.index("  function zbMake(){")]
        self.assertIn('m.classList.contains("hdr-photo") && anim() && zw === cur()', queue)
        self.assertLess(queue.index('cover.classList.add("hdr-cover")'), queue.index('m.classList.add("ok")'))
        self.assertIn('m.classList.remove("hdr-photo")', queue)
        self.assertIn('.s1:not(.hdr-cover){visibility:hidden}', read("album.css"))
        self.assertIn('runAn(cover, [{opacity:coverOpacity}, {opacity:1}]', js)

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
