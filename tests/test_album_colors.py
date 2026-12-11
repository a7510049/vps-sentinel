"""相簿的顏色對比（WCAG 2.2 AA）：最淡的灰字在深淺色、頁面和照片資訊視窗上都要有 4.5 倍，資訊視窗裡的開關關著時要有 3 倍。

相簿的底色會跟封面照片微微染色（--g2，任何顏色都可能），照片資訊視窗是半透明的、後面可能是全白或全黑的照片，
所以這裡用幾種極端的染色和極端的照片去算「最差的情況」。顏色直接從 web/album.css 讀，不手抄；
不能為了通過放寬門檻，要改顏色（2026-12-11 使用者同意照建議調整）。只用 Python 內建模組。"""
import os
import re
import unittest

CSS = open(os.path.join(os.path.dirname(__file__), "..", "web", "album.css"), encoding="utf-8").read()

# 封面照片可能染出來的顏色：預設、黑、白、紅、綠、藍、黃、青、洋紅
TINTS = ["#ff5c86", "#000000", "#ffffff", "#ff0000", "#00ff00", "#0000ff", "#ffff00", "#00ffff", "#ff00ff"]


def hexrgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def lin(c):
    return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4


def unlin(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055


def to_oklab(rgb):
    r, g, b = (lin(c) for c in rgb)
    l = (.4122214708 * r + .5363325363 * g + .0514459929 * b) ** (1 / 3)
    m = (.2119034982 * r + .6806995451 * g + .1073969566 * b) ** (1 / 3)
    s = (.0883024619 * r + .2817188376 * g + .6299787005 * b) ** (1 / 3)
    return (.2104542553 * l + .7936177850 * m - .0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + .4505937099 * s,
            .0259040371 * l + .7827717662 * m - .8086757660 * s)


def from_oklab(lab):
    L, a, b = lab
    l = (L + .3963377774 * a + .2158037573 * b) ** 3
    m = (L - .1055613458 * a - .0638541728 * b) ** 3
    s = (L - .0894841775 * a - 1.2914855480 * b) ** 3
    return tuple(unlin(v) for v in (4.0767416621 * l - 3.3077115913 * m + .2309699292 * s,
                                     -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s,
                                     -.0041960863 * l - .7034186147 * m + 1.7076147010 * s))


def mix(c1, p, c2):
    """color-mix(in oklab, c1 p%, c2)"""
    a, b = to_oklab(c1), to_oklab(c2)
    k = p / 100
    return from_oklab(tuple(x * k + y * (1 - k) for x, y in zip(a, b)))


def over(c, alpha, back):
    """半透明疊在後面的顏色上（瀏覽器在 sRGB 裡疊）"""
    return tuple(x * alpha + y * (1 - alpha) for x, y in zip(c, back))


def lum(rgb):
    r, g, b = (lin(c) for c in rgb)
    return .2126 * r + .7152 * g + .0722 * b


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + .05) / (lb + .05)


def var(body, name):
    m = re.search(r"--" + name + r"\s*:\s*([^;}]+)", body)
    return m.group(1).strip()


def rule(head):
    i = CSS.index(head)
    return CSS[i:CSS.index("}", i)]


# 暖色版（相簿自己的樣子）蓋過前面的預設色
DARK_BASE = rule("--seed:var(--g2);")
LIGHT_WARM = rule("--bg:#fbf7f6;")
DARK_TX = [m for m in re.finditer(r"--tx3:(#[0-9a-f]{6})", CSS)][0].group(1)   # 第一個 :root 的深色最淡灰字
TINTED_DARK = rule("--bg:color-mix(in oklab,var(--g2) 3.5%,#08090c);")
TINTED_LIGHT = rule("--bg:color-mix(in oklab,var(--g2) 3%,#f6f6f8);")


def tinted(body, name, g2):
    m = re.match(r"color-mix\(in oklab,var\(--g2\) ([0-9.]+)%,(#[0-9a-f]{3,6})\)", var(body, name))
    return mix(hexrgb(g2), float(m.group(1)), hexrgb(m.group(2)))


def card_f(body_tx, bg):
    p = float(re.search(r"--card-f:color-mix\(in oklab,var\(--tx\) ([0-9.]+)%,transparent\)", CSS).group(1))
    return over(hexrgb(body_tx), p / 100, bg)


def panel(mode):
    head = ".lb .inf{" if mode == "dark" else ':root:not([data-mode="dark"]) .lb .inf{'
    body = rule(head)
    a = float(re.search(r"--glass-modal:color-mix\(in oklab,var\(--s1\) ([0-9.]+)%,transparent\)", body).group(1))
    return a / 100, var(body, "tx3")


class AlbumContrast(unittest.TestCase):
    def check(self, fg, bg, need, what):
        r = ratio(fg, bg)
        self.assertGreaterEqual(r, need, f"{what}：對比 {r:.2f}，至少要 {need}")

    def test_page_grey_text(self):
        """頁面上最淡的灰字：底色、卡片、次一層底色，不管封面染成什麼顏色"""
        for mode, body, tx3, tx in (("深色", TINTED_DARK, DARK_TX, "#f1f2f6"),
                                    ("淺色", TINTED_LIGHT, var(LIGHT_WARM, "tx3"), var(LIGHT_WARM, "tx"))):
            for g2 in TINTS:
                for name in ("bg", "s1", "s2"):
                    bg = tinted(body, name, g2)
                    self.check(hexrgb(tx3), bg, 4.5, f"{mode} {name}（染 {g2}）上的最淡灰字")
                    if name != "s2":   # 卡片只放在頁面底和視窗底上，不會疊在次一層底色上
                        self.check(hexrgb(tx3), card_f(tx, bg), 4.5, f"{mode} {name}（染 {g2}）上卡片裡的最淡灰字")

    def test_info_panel(self):
        """照片資訊視窗：半透明，後面是最亮或最暗的照片也要看得清楚"""
        for mode, body, tx in (("dark", TINTED_DARK, "#f1f2f6"), ("light", TINTED_LIGHT, var(LIGHT_WARM, "tx"))):
            a, tx3 = panel(mode)
            for g2 in TINTS:
                s1 = tinted(body, "s1", g2)
                for photo in ("#ffffff", "#000000", "#808080"):
                    bg = over(s1, a, hexrgb(photo))
                    self.check(hexrgb(tx3), bg, 4.5, f"{mode} 資訊視窗（染 {g2}、照片 {photo}）的最淡灰字")
                    self.check(hexrgb(tx3), card_f(tx, bg), 4.5, f"{mode} 資訊視窗卡片（染 {g2}、照片 {photo}）的最淡灰字")
                    p = float(re.search(r"\.ngb \.sw\{[^}]*background:color-mix\(in oklab,var\(--tx\) ([0-9.]+)%,var\(--s1\)\)", CSS).group(1))
                    track = mix(hexrgb(tx), p, s1)
                    self.check(track, bg, 3, f"{mode} 資訊視窗開關關著的底（染 {g2}、照片 {photo}）")
                    self.check((1, 1, 1), track, 3, f"{mode} 開關關著時白色圓點和底")

    def test_no_extra_fade(self):
        """最淡灰字不能再額外調淡（以前日期旁的「N 張」又加了透明度）"""
        body = rule(".dh>span .dc{")
        self.assertNotIn("opacity", body)


if __name__ == "__main__":
    unittest.main()
