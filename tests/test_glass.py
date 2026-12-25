"""毛玻璃檢查：全站只准兩種（DESIGN.md 第 7 節），不能再各頁各寫一套。

- 列（--blur-bar）：標題列、分頁列、機場雷達上的按鈕
- 浮層（--blur-pop）：對話框、選單、通知、提示框、機場雷達上的卡片

這裡擋：寫死模糊值、多出第三種、沒登記的地方偷加毛玻璃、少了 Safari 要的 -webkit- 寫法、
「減少透明度」打開時沒換成實色，以及最難讀的情況（頁面上會滑到玻璃後面的大塊顏色）字不夠清楚。
新增要用毛玻璃的地方：先照 DESIGN.md 判斷是哪一種，再加進 GLASS。
相簿（web/album.css）還沒統一，等相簿重新設計時一起改（2026-12-04 使用者說之後再討論）。
只用 Python 內建模組。"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_colors import ACCENTS, MODES, ROOT, TONES, color_of, contrast  # noqa: E402

WEB = os.path.join(os.path.dirname(__file__), "..", "web")
FILES = ["style.css", "fly.css", "motion.css"]
SRC = {f: open(os.path.join(WEB, f), encoding="utf-8").read() for f in FILES}
CSS = SRC["style.css"]

# 登記過的毛玻璃：選擇器 → 哪一種
GLASS = {
    ".lmenu": "pop",
    "#ctip": "pop",
    ".toast": "pop",
    ".dialog": "pop",
    ".frcard,.frlist": "pop",
    ".fmini,.rbox .rfull,.frtop .icbtn,.frzm .icbtn,.frchips": "bar",
    ":root .tabbar": "bar",
    ".dash.m .scr>.tbar:not(.pagebar)": "bar",   # 只有手機：電腦版的標題列一律實色（DESIGN.md 第 7 節），兩欄才同一個顏色
}


def strip_comments(s):
    """拿掉註解和 @supports 的條件（條件裡的 backdrop-filter 只是問瀏覽器支不支援）"""
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    return re.sub(r"@supports[^{]*\{", "@supports{", s)


def uses():
    """每一個 backdrop-filter：(檔案, 選擇器, 屬性名, 值)"""
    out = []
    for f, s in SRC.items():
        s = strip_comments(s)
        for m in re.finditer(r"(-webkit-)?backdrop-filter\s*:\s*([^;}]+)", s):
            j = s.rindex("{", 0, m.start())
            i = max(s.rindex("}", 0, j) if "}" in s[:j] else -1, s.rindex("{", 0, j) if "{" in s[:j] else -1)
            out.append((f, s[i + 1:j].strip(), (m.group(1) or "") + "backdrop-filter", m.group(2).strip()))
    return out


def srgb_enc(v):
    return 12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055


def srgb_dec(v):
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def over(fg, a, back):
    """半透明的 fg（不透明度 a）疊在 back 上，瀏覽器在 sRGB 裡混"""
    return tuple(srgb_dec(a * srgb_enc(x) + (1 - a) * srgb_enc(y)) for x, y in zip(fg, back))


BLACK, WHITE = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)


class Glass(unittest.TestCase):
    def test_only_two_kinds(self):
        """模糊值只寫在 :root 的 --blur-bar、--blur-pop，其他地方只准用這兩個變數"""
        root = re.search(r":root\{([^}]*)\}", strip_comments(CSS)).group(1)
        self.assertEqual(sorted(re.findall(r"--(blur-[a-z]+)\s*:", root)), ["blur-bar", "blur-pop"])
        for f, s in SRC.items():
            defs = re.findall(r"--blur-[a-z-]+\s*:\s*blur", strip_comments(s))
            self.assertEqual(len(defs), 2 if f == "style.css" else 0, f"{f} 多定義了模糊值")
        bad = [f"{f}：{sel} → {v}" for f, sel, _, v in uses() if v not in ("var(--blur-bar)", "var(--blur-pop)", "none")]
        self.assertFalse(bad, "毛玻璃只能用 var(--blur-bar) 或 var(--blur-pop)：\n" + "\n".join(bad))

    def test_registered(self):
        """用到毛玻璃的地方都要登記在 GLASS，種類也要對"""
        bad = []
        for f, sel, prop, v in uses():
            if v == "none":
                continue
            kind = GLASS.get(sel)
            if kind is None:
                bad.append(f"{f}：{sel} 沒登記")
            elif v != f"var(--blur-{kind})":
                bad.append(f"{f}：{sel} 應該是 {kind}，寫成 {v}")
        self.assertFalse(bad, "\n".join(bad))
        found = {sel for _, sel, _, v in uses() if v != "none"}
        self.assertEqual(found, set(GLASS), "GLASS 登記了但沒用到的要拿掉")

    def test_webkit_pair(self):
        """Safari 要 -webkit- 那份，兩份的值要一樣"""
        seen = {}
        for f, sel, prop, v in uses():
            seen.setdefault((f, sel), {})[prop] = v
        bad = [f"{f}：{sel}" for (f, sel), d in seen.items() if d.get("backdrop-filter") != d.get("-webkit-backdrop-filter")]
        self.assertFalse(bad, "少了 -webkit-backdrop-filter 或值不一樣：\n" + "\n".join(bad))

    def test_reduced_transparency(self):
        """系統開了「減少透明度」：兩種模糊都變 none、玻璃底色換實色"""
        m = re.search(r"@media \(prefers-reduced-transparency:reduce\)\{(.*?)\n\}", strip_comments(CSS), re.S)
        self.assertTrue(m)
        body = re.sub(r"\s", "", m.group(1))
        for need in ("--blur-bar:none", "--blur-pop:none", "--glass-bg:var(--s1)", "--glass-bg0:var(--bg)"):
            self.assertIn(need, body)

    # 頁面上會滑到玻璃後面的大塊顏色（2026-12-04 使用者同意：原本用全黑、全白算，玻璃幾乎不透明、看不出來）
    # 細線、小字、小圖示被模糊掉，不算；新增會滑到標題列、分頁列底下的大塊顏色要加進來
    BACKS = ["bg", "s1", "s2", "s3", "s4", "pf", "pc", "warnc", "badc", "okc"]

    def test_readable_worst_case(self):
        """頁面上任何大塊顏色滑到玻璃後面，上面的字照樣要清楚（門檻跟實色一樣，不放寬）；通知還是用全黑、全白算"""
        need = {"tx": 7, "tx2": 4.5, "tx3": 4.5, "p": 4.5}
        bad = []
        for mode, mv in MODES.items():
            alpha = {}
            for name, surf in (("glass-bg", "s1"), ("glass-bg0", "bg")):
                m = re.fullmatch(r"color-mix\(in oklab,var\(--" + surf + r"\) ([0-9.]+)%,transparent\)", mv.get(name, ""))
                self.assertTrue(m, f"{mode} 的 --{name} 要寫成 color-mix(in oklab,var(--{surf}) N%,transparent)")
                alpha[surf] = float(m.group(1)) / 100
            inv = re.fullmatch(r"rgba\((\d+),(\d+),(\d+),([0-9.]+)\)", mv["inv"])
            inv_c = tuple(srgb_dec(int(inv.group(i)) / 255) for i in (1, 2, 3))
            inv_a = float(inv.group(4))
            for acc, av in ACCENTS.items():
                for tone, tv in TONES.items():
                    env = {k: float(v) for k, v in {**ROOT, **tv, **av}.items() if re.fullmatch(r"-?[0-9.]+", v)}
                    for surf, a in alpha.items():
                        for bk_name in self.BACKS:
                            g = over(color_of(surf, mv, env), a, color_of(bk_name, mv, env))
                            for t, n in need.items():
                                r = contrast(color_of(t, mv, env), g)
                                if r < n:
                                    bad.append(f"{mode}／{acc}／{tone}：{t} 在 {surf} 玻璃（後面是 --{bk_name}）上 {r:.2f}（要 {n}）")
                    for bk_name, bk in (("全黑", BLACK), ("全白", WHITE)):
                        g = over(inv_c, inv_a, bk)
                        for t, n in (("on-inv", 4.5), ("inv-ok", 3), ("inv-bad", 3)):   # 字 4.5；成功、失敗只用在圖示上，圖案 3
                            r = contrast(color_of(t, mv, env), g)
                            if r < n:
                                bad.append(f"{mode}／{acc}／{tone}：通知的 {t}（後面{bk_name}）{r:.2f}（要 {n}）")
        self.assertFalse(bad, "\n".join(sorted(set(bad))[:40]) + f"\n共 {len(bad)} 組不夠")


if __name__ == "__main__":
    unittest.main()
