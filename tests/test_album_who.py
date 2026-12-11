"""相簿朋友分頁那排：切換有淡進淡出、不整排重畫、光暈不被切；跑馬燈在朋友分頁也點得到（2026-12-11 使用者回報）"""
import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(n):
    with open(os.path.join(WEB, n), encoding="utf-8") as f:
        return f.read()


class WhoRow(unittest.TestCase):
    def test_highlights_share_wall_preview_and_keep_upgraded_cards(self):
        js = read("album.js")
        cards = js[js.index("function highlights(){"):js.index("function hlArrows(")]
        self.assertIn('hi.src = src(p, "s")', cards)
        self.assertIn('revealThumbnail(hi, () => sharp(card)), {once:true}', cards)
        self.assertIn('SIO.observe(card)', cards)
        self.assertIn('SIO.unobserve(card)', cards)
        # 換上大圖後，切回主相簿仍應以同一版本找到原卡片。
        self.assertIn('card.dataset.version = url', cards)
        self.assertIn('[card.dataset.version, card]', cards)

    def test_short_page_bottom_no_bar(self):
        js = read("album.js")
        f = js[js.index("function onScroll(){"):][:2200]
        self.assertIn("longPg = maxY - H > innerHeight * 2", f)          # 照片少的朋友分頁：一往下捲就到底，不能因為「到底」冒出標題列（2026-12-11 使用者回報）
        self.assertIn("if ((end && longPg) || BARHOVER", f)
        self.assertIn("if (dy > 0) BARDOWN = true; else if (dy < 0 && y < maxY - 2", f)   # iPhone 回彈不算往上捲

    def test_marquee_hidden_on_friend_tab(self):
        js, css = read("album.js"), read("album.css")
        self.assertIn('fm.hidden = !!WHO;', js[js.index("function whoBar(){"):][:400])   # 看朋友放的照片時跑馬燈藏起來（2026-12-11 使用者要求）
        self.assertIn('<div class="fmarq"${WHO ? " hidden" : ""}>', js)
        self.assertNotRegex(css, r"\.fmarq\{[^}]*display:")              # 不能被樣式蓋掉 hidden
        self.assertIn(".foot:has(.fmarq:not([hidden]))::before", css)

    def test_switch_in_place_with_fade(self):
        js, css = read("album.js"), read("album.css")
        self.assertIn('old.forEach((b, k) => { b.classList.toggle("on", tabs[k][0] === WHO);', js)   # 同一排：原地換，不重畫（不然沒動畫、捲的位置跳回最左邊）
        self.assertIn(".who .chip.on::before{opacity:1}", css)
        self.assertNotRegex(css, r"\.who \.chip\.on\{[^}]*background")      # 選到的底色在 ::before 淡進淡出，不在按鈕本身換（漸層沒辦法漸變）

    def test_glow_room(self):
        css = read("album.css")
        m = re.search(r"\.whr\{[^}]*padding:(\d+)px var\(--pad\) (\d+)px;margin:-(\d+)px 0 -(\d+)px\}", css)
        self.assertTrue(m)
        top, bot, mt, mb = map(int, m.groups())
        self.assertGreaterEqual(bot, 26)                                     # 光暈往下 8+26-8＝26px
        self.assertEqual((top - mt, bot - mb), (2, 6))                       # 拉回原本的位置，版面不動

    def test_row_stays_in_place(self):
        js = read("album.js")
        self.assertIn("n0 = $(\".who\"), y0 = n0 && !n0.hidden ? n0.getBoundingClientRect().top : null", js)
        self.assertIn("const d = nav.getBoundingClientRect().top - y0; if (Math.abs(d) > 1) scrollTo(", js)

    def test_marquee_switches_tab(self):
        js = read("album.js")
        self.assertIn("const p = ALL.find(q => q.i === hc.dataset.hl), w = p ? p.u || \"\" : null;", js)
        self.assertIn("return whoSet(w, w === WHO).then(", js)


if __name__ == "__main__":
    unittest.main()
