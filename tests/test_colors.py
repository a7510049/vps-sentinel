"""顏色對比檢查：淺色、深色 × 十二個主題色 × 三種配色風格，每一組「底色和上面的字」都要夠清楚（WCAG 對比度）。

style.css 的顏色系統是用 OKLCH 算的（一個色相、一個彩度，其他全部算出來），所以這裡不手抄任何顏色：
直接讀 style.css 裡的定義、照瀏覽器的做法（超出 sRGB 的顏色降低彩度）換成 sRGB，再量對比。
改了顏色定義、新增主題色，這個測試會自己量；不能為了通過放寬門檻，要改顏色。
只用 Python 內建模組。"""
import math
import os
import re
import unittest

CSS = open(os.path.join(os.path.dirname(__file__), "..", "web", "style.css"), encoding="utf-8").read()


def block(head):
    i = CSS.index(head)
    j = CSS.index("{", i)
    depth, k = 0, j
    while True:
        if CSS[k] == "{":
            depth += 1
        elif CSS[k] == "}":
            depth -= 1
            if depth == 0:
                return CSS[j + 1:k]
        k += 1


def decls(body):
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"--([a-z0-9-]+)\s*:\s*([^;]+);?", body)}


ACCENTS = {m.group(1): decls(m.group(2)) for m in re.finditer(r'\[data-accent="([a-z]+)"\]\{([^}]*--h:[^}]*)\}', CSS)}
TONES = {"soft": decls(block(':root,[data-tone="soft"]')), "vivid": decls(block('[data-tone="vivid"]')), "calm": decls(block('[data-tone="calm"]'))}
MODES = {"dark": decls(block('[data-mode="dark"],[data-mode="dark"] .sw [data-accent]')),
         "light": decls(block('[data-mode="light"],[data-mode="light"] .sw [data-accent]'))}
ROOT = decls(block(":root{"))


def num(expr, env):
    """把 var(--x)、calc(...) 換成數字"""
    expr = expr.strip()
    for _ in range(8):
        expr = re.sub(r"var\(--([a-z0-9-]+)\)", lambda m: "(" + str(env[m.group(1)]) + ")", expr)
    expr = re.sub(r"calc\(", "(", expr)
    if not re.fullmatch(r"[0-9.+\-*/() eE]+", expr):
        raise ValueError(expr)
    return float(eval(expr, {"__builtins__": {}}))


def split_args(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == " " and depth == 0:
            if cur:
                out.append(cur)
            cur = ""
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def oklch_to_srgb(L, C, H):
    """超出 sRGB 就降低彩度（瀏覽器的做法），回傳 0～1 的 sRGB"""
    def conv(c):
        a, b = c * math.cos(math.radians(H)), c * math.sin(math.radians(H))
        l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
        m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
        s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
        return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
                -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
                -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)
    lin = conv(C)
    if not all(-1e-4 <= v <= 1 + 1e-4 for v in lin):
        lo, hi = 0.0, C
        for _ in range(30):
            mid = (lo + hi) / 2
            if all(-1e-4 <= v <= 1 + 1e-4 for v in conv(mid)):
                lo = mid
            else:
                hi = mid
        lin = conv(lo)
    return tuple(min(1.0, max(0.0, v)) for v in lin)    # 線性 sRGB


def lum(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def contrast(a, b):
    la, lb = lum(a), lum(b)
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


def color_of(name, vars_, env):
    """--名稱 的值換成線性 sRGB；半透明、color-mix 這類疊在別的顏色上的，回傳 None（不量）"""
    v = vars_.get(name) or ROOT.get(name)
    if v is None:
        raise KeyError(name)
    v = v.strip()
    m = re.fullmatch(r"var\(--([a-z0-9-]+)\)", v)
    if m:
        return color_of(m.group(1), vars_, env)
    if v.lower() in ("#fff", "#ffffff"):
        return (1.0, 1.0, 1.0)
    m = re.fullmatch(r"oklch\((.*)\)", v)
    if m:
        body = m.group(1)
        if "/" in body:
            return None
        L, C, H = (num(x, env) for x in split_args(body))
        return oklch_to_srgb(L, C, H)
    return None


# （文字色, 底色, 最低對比）：一般文字 4.5；圖案和大字 3
PAIRS = [("tx", "bg", 7), ("tx", "s1", 7), ("tx", "s2", 7), ("tx2", "bg", 4.5), ("tx2", "s1", 4.5), ("tx3", "bg", 4.5), ("tx3", "s1", 4.5), ("tx3", "s2", 4.5),
         ("p", "bg", 4.5), ("p", "s1", 4.5), ("p", "s2", 4.5), ("on-p", "pf", 4.5), ("on-pc", "pc", 4.5), ("on-sc", "sc", 4.5), ("on-tc", "tc-bg", 4.5),
         ("ok", "s1", 4.5), ("warn", "s1", 4.5), ("bad", "s1", 4.5), ("ok", "bg", 4.5), ("warn", "bg", 4.5), ("bad", "bg", 4.5),
         ("on-ok", "ok", 4.5), ("on-warn", "warn", 4.5), ("on-bad", "bad", 4.5),
         ("on-okc", "okc", 4.5), ("on-warnc", "warnc", 4.5), ("on-badc", "badc", 4.5),
         ("on-pc", "s1", 3)]   # 容器和面要分得出來


class ColorContrast(unittest.TestCase):
    def test_pairs(self):
        self.assertEqual(len(ACCENTS), 12)
        bad = []
        for mode, mv in MODES.items():
            for acc, av in ACCENTS.items():
                for tone, tv in TONES.items():
                    env = {k: float(v) for k, v in {**ROOT, **tv, **av}.items() if re.fullmatch(r"-?[0-9.]+", v)}
                    vars_ = {**mv}
                    for fg, bg, need in PAIRS[:-1]:
                        a, b = color_of(fg, vars_, env), color_of(bg, vars_, env)
                        if a is None or b is None:
                            continue
                        r = contrast(a, b)
                        if r < need:
                            bad.append(f"{mode}／{acc}／{tone}：{fg} 在 {bg} 上 {r:.2f}（要 {need}）")
        self.assertFalse(bad, "\n".join(bad[:40]) + f"\n共 {len(bad)} 組不夠")

    def test_solid_icons(self):
        """設定裡實心圖示方塊：白圖案在主色、配角色、灰底上都要 3:1 以上"""
        bad = []
        for mode, mv in MODES.items():
            for acc, av in ACCENTS.items():
                for tone, tv in TONES.items():
                    env = {k: float(v) for k, v in {**ROOT, **tv, **av}.items() if re.fullmatch(r"-?[0-9.]+", v)}
                    L = oklch_to_srgb(0.5, num("calc(var(--ac) * var(--vc))", env), env["h"])
                    T = oklch_to_srgb(0.5, num("calc(var(--ac) * var(--vc))", env), env["h"] + 60)
                    G = color_of("ico-gray", {}, env)
                    for nm, c in (("主色", L), ("配角色", T), ("灰", G)):
                        r = contrast((1, 1, 1), c)
                        if r < 3:
                            bad.append(f"{mode}／{acc}／{tone}：白圖案在{nm}底上 {r:.2f}")
        self.assertFalse(bad, "\n".join(bad[:30]))

    def test_surfaces_distinct(self):
        """面和面之間要分得出來：容器比面深（淺色）或比面亮（深色），至少差 1.05 倍"""
        bad = []
        for mode, mv in MODES.items():
            for acc, av in ACCENTS.items():
                env = {k: float(v) for k, v in {**ROOT, **TONES["soft"], **av}.items() if re.fullmatch(r"-?[0-9.]+", v)}
                for a, b in (("bg", "s1"), ("s1", "s2"), ("s2", "s3")) if mode == "dark" else (("s1", "bg"), ("s1", "s3")):
                    ca, cb = color_of(a, mv, env), color_of(b, mv, env)
                    if contrast(ca, cb) < 1.04:
                        bad.append(f"{mode}／{acc}：{a} 和 {b} 分不出來 {contrast(ca, cb):.3f}")
        self.assertFalse(bad, "\n".join(bad[:20]))


    # 2026-12-11 對照 Material Design 3、Apple 深色模式規範、WCAG 1.4.11（非文字 3:1）後使用者同意的五項
    def envs(self, tones=None):
        for mode, mv in MODES.items():
            for acc, av in ACCENTS.items():
                for tone, tv in (tones or TONES).items():
                    yield mode, acc, tone, mv, {k: float(v) for k, v in {**ROOT, **tv, **av}.items() if re.fullmatch(r"-?[0-9.]+", v)}

    def test_input_border(self):
        """輸入框的外框跟框裡、框外都要 3:1，才看得出哪裡可以打字（WCAG 1.4.11）"""
        bad = [f"{m}／{a}／{t}：--in-b 在 {b} 上 {contrast(color_of('in-b', mv, e), color_of(b, mv, e)):.2f}"
               for m, a, t, mv, e in self.envs() for b in ("s1", "bg") if contrast(color_of("in-b", mv, e), color_of(b, mv, e)) < 3]
        self.assertFalse(bad, "\n".join(bad[:20]))

    def test_day_pill(self):
        """紀錄的日期膠囊（捲動時停在泡泡上面）底色是兩色混的，字一樣要 4.5:1：以前淺色模式是淺灰底白字，只有 1.66，看不清楚"""
        enc = lambda v: 12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055
        dec = lambda v: v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
        v = r"var\(--([a-z0-9-]+)\)"
        rule = r"\.tlday>\.svc\.day>span\{background:color-mix\(in srgb," + v + r" (\d+)%," + v + r" \d+%\);color:" + v + r"\}"
        got = {"light": re.search(r"(?m)^" + rule, CSS), "dark": re.search(r'(?m)^\[data-mode="dark"\] ' + rule, CSS)}
        self.assertTrue(all(got.values()), "找不到日期膠囊的樣式")
        bad = []
        for m, a, t, mv, e in self.envs():
            x, k, y, fg = got[m].groups()
            mix = tuple(dec(enc(p) * int(k) / 100 + enc(q) * (1 - int(k) / 100)) for p, q in zip(color_of(x, mv, e), color_of(y, mv, e)))
            r = contrast(color_of(fg, mv, e), mix)
            if r < 4.5:
                bad.append(f"{m}／{a}／{t}：日期的字只有 {r:.2f}")
        self.assertFalse(bad, "\n".join(bad[:10]) + f"\n共 {len(bad)} 組不夠")

    def test_chart_lines(self):
        """圖表的線（處理器、記憶體、下載、上傳）在卡片和底色上都要 3:1（WCAG 1.4.11 圖形）"""
        bad = []
        for m, mv in MODES.items():
            for c in ("c-cpu", "c-mem", "c-rx", "c-tx"):
                for b in ("s1", "bg"):
                    r = contrast(color_of(c, mv, {}), color_of(b, mv, {"h": 255, "vs": 1}))
                    if r < 3:
                        bad.append(f"{m}：{c} 在 {b} 上 {r:.2f}")
        self.assertFalse(bad, "\n".join(bad))

    def test_dark_text_not_glaring(self):
        """深色模式的主要字用偏白、不用接近純白（Material 用 90% 左右的白）：跟底色的對比不超過 15"""
        bad = [f"{a}／{t}：{contrast(color_of('tx', mv, e), color_of('bg', mv, e)):.2f}" for m, a, t, mv, e in self.envs() if m == "dark" and contrast(color_of("tx", mv, e), color_of("bg", mv, e)) > 15]
        self.assertFalse(bad, "\n".join(bad[:10]))

    def test_dark_cards_stand_out(self):
        """深色模式沒有陰影，卡片要比底色亮一階才分得出層次（Material 的面 6 → 容器 12）：至少 1.15 倍"""
        bad = [f"{a}／{t}：{contrast(color_of('s1', mv, e), color_of('bg', mv, e)):.3f}" for m, a, t, mv, e in self.envs() if m == "dark" and contrast(color_of("s1", mv, e), color_of("bg", mv, e)) < 1.15]
        self.assertFalse(bad, "\n".join(bad[:10]))

    def test_dark_status_calm(self):
        """深色底上紅、橘、綠不要太鮮豔（會像浮起來）：彩度不超過 0.15"""
        bad = []
        for k in ("ok", "warn", "bad", "inv-ok", "inv-bad"):
            m = re.fullmatch(r"oklch\(([0-9.]+) ([0-9.]+) ([0-9.]+)\)", MODES["dark"][k])
            self.assertTrue(m, k)
            if float(m.group(2)) > .15:
                bad.append(f"{k} 彩度 {m.group(2)}")
        self.assertFalse(bad, "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
