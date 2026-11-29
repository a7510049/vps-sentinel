"""圖示顏色（照 Telegram 設定頁：實心方塊配白圖案）：七種固定色相，每個圖示只有一個顏色，白圖案在每一色上都要看得清楚。
顏色只寫在 web/style.css 的一份對照表裡（.ico 和 .svi 共用）；只用 Python 內建模組。"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_colors import oklch_to_srgb, contrast  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = open(os.path.join(ROOT, "web", "style.css"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
MAP = re.findall(r":is\(\.ico,\.svi\):is\(([^)]*)\)\{--ig:var\(--ig-([a-z]+)\)\}", CSS)


def names_of(group):
    return re.findall(r"\.([a-z]+)", group)


class IconColors(unittest.TestCase):
    def test_white_glyph_contrast(self):
        """每個漸層的兩端，白圖案都要 3:1 以上（非文字圖形的標準）"""
        grads = re.findall(r"--ig-([a-z]+):linear-gradient\(oklch\(([^)]*)\),oklch\(([^)]*)\)\)", CSS)
        self.assertEqual(len(grads), 7, "要有七種固定色相")
        bad = []
        for name, a, b in grads:
            for stop in (a, b):
                L, C, H = (float(x) for x in stop.split())
                r = contrast((1, 1, 1), oklch_to_srgb(L, C, H))
                if r < 3:
                    bad.append(f"{name}（{stop}）白圖案只有 {r:.2f}")
        self.assertFalse(bad, "\n".join(bad))

    def test_no_status_hues(self):
        """紅、橘、綠是狀態色，圖示色相不能落在這幾個區間（色相：紅 10～45、橘 45～95、綠 125～170）"""
        for name, a, _ in re.findall(r"--ig-([a-z]+):linear-gradient\(oklch\(([^)]*)\),oklch\(([^)]*)\)\)", CSS):
            if name == "gray":
                continue
            h = float(a.split()[2])
            self.assertFalse(10 <= h <= 170, f"{name} 的色相 {h} 跟狀態色撞到了")

    def test_every_icon_has_one_color(self):
        icons = set(re.findall(r'\b([a-z]+):\["([a-z]+)","[a-z]+"\]', JS))
        keys = {cls for _, cls in icons}
        listed = [n for g, _ in MAP for n in names_of(g)]
        dup = {n for n in listed if listed.count(n) > 1}
        self.assertFalse(dup, f"同一個圖示出現在兩個顏色裡：{sorted(dup)}")
        missing = sorted(k for k in keys if k not in listed and k not in ("warn", "bad"))
        self.assertFalse(missing, f"這些圖示沒有顏色：{missing}")
        # 首頁工具列用的 .svi 名字
        for n in re.findall(r'it\("[a-z]+", "[a-z]+", "([a-z]+)"', JS):
            self.assertIn(n, listed, f"工具圖示「{n}」沒有顏色")

    def test_status_icons_use_status_colors(self):
        self.assertIn(".ico.warn{background:var(--warn)", CSS)
        self.assertIn(".ico.bad{background:var(--bad)", CSS)


if __name__ == "__main__":
    unittest.main()
