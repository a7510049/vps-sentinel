"""大圖換張：資訊跟照片一起換、工具列底色跟按鈕一起伸縮、下面的格子滑過去不跳（2026-12-11 使用者錄影）"""
import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(n):
    with open(os.path.join(WEB, n), encoding="utf-8") as f:
        return f.read()


class LbSwap(unittest.TestCase):
    def test_interrupted_slide_closes_from_visible_position(self):
        js = read("album.js")
        slide = js[js.index("  function go(d, vx){"):js.index("  function curX(){")]
        # 前一次 cancel 的回呼不能提前結束下一次滑動。
        self.assertIn("if (S.busy === settle) settle()", slide)
        self.assertLess(slide.index("firstChild.getBoundingClientRect()"), slide.index("a.cancel()"))
        self.assertLess(slide.index("if (S.closing)"), slide.index("fill(sl["))
        close = js[js.index("  function close(flick){"):js.index("  S.close = close;")]
        self.assertIn("const slideRect = finish()", close)
        self.assertIn("slideRect || zw.getBoundingClientRect()", close)
        self.assertIn('clipPath:clip === "none" ? NOCLIP : clip', close)

    def test_info_switches_with_slide(self):
        js = read("album.js")
        go = js[js.index("  function go(d, vx){"):]
        go = go[:go.index("const span = W() + GAPX")]
        self.assertIn("infSet(PH[n], d, PH[S.i])", go)                 # 放開手指、照片開始滑就換資訊，不等滑完
        self.assertIn('S.info === "info" && S.infP !== p) infSet(p, dir, was)', js)   # 滑完不再換第二次
        body = js[js.index("  function infSet(p, dir, q){"):]
        self.assertTrue(body.split("\n")[1].strip().startswith("S.infP = p;"))
        self.assertNotIn("PH[S.i] !== p) return;", js[js.index("function morph("):js.index("function infoMap(")])   # 數字轉動看資訊是哪一張，不看 S.i（滑的途中還是上一張）

    def test_camera_rows_transition_from_visible_height(self):
        js = read("album.js")
        swap = js[js.index("  function swapCamera("):js.index("  function leafText(")]
        self.assertIn("head?.getBoundingClientRect().height", swap)
        self.assertIn('const timing = {duration:T.mid, easing:"linear"}', swap)
        self.assertIn("if (key(prev) === key(next)) return", swap)
        self.assertIn("prev.inert = true", swap)
        self.assertIn("fade.onfinish = fade.oncancel = () => prev.remove()", swap)
        self.assertIn("dir && anim()", swap)
        self.assertIn('v.e.closest("[data-mv],[data-hdr-tag]")', swap)

    def test_toolbar_stays_icon_only(self):
        js, css = read("album.js"), read("album.css")
        self.assertIn('<div class="tbar"><i class="tbg" aria-hidden="true"></i>', js)
        self.assertIn(".tbar>.tbg{position:absolute;inset:-1px;z-index:-1;", css)
        self.assertNotRegex(css, r"(^|[,}])\.tbar[,{][^}]*background:var\(--btn-f\)")   # 底色只在 .tbg：按鈕滑的時候底色一起伸縮
        toolbar = js.split('<div class="tbar">', 1)[1].split("</div>", 1)[0]
        self.assertNotIn('class="num"', toolbar)
        self.assertNotIn('data-rx', toolbar)
        self.assertIn('data-lk', toolbar)
        self.assertIn('rxPick(i, heart, social)', js)

    def test_cards_slide_not_jump(self):
        js = read("album.js")
        fl = js[js.index("  function infFlip(fn, on){"):]
        fl = fl[:fl.index("\n  }\n")]
        self.assertNotIn("<= 120)", fl)                                  # 以前超過 120px 直接跳過去


if __name__ == "__main__":
    unittest.main()
