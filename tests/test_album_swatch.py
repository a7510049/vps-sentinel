"""相簿色票的細線（web/album.js 的 swEdge）：只有跟卡片底色差不多、看不出邊的那格加線；有顏色的、比卡片暗很多或亮很多的不加。
2026-12-09 使用者兩次回報色票框不對（每格一圈框、深藍和亮藍多一圈框），改成用 OKLab 差距判斷，這裡用將近一萬個顏色一起驗。
把 album.js 裡的函式拿出來用 node 跑（沒有 node 就跳過）。只用 Python 內建模組。"""
import json
import os
import re
import shutil
import subprocess
import unittest

from test_album_daysum import ROOT, grab

# 真的頁面上量到的卡片底色（Chromium，照片染色 oklch(.67 .137 245)），算出來的要跟它一樣
REAL = {"d": [0.245776, -0.00168893, -0.0154228], "l": [0.959283, -0.000269688, -0.0019634]}


@unittest.skipUnless(shutil.which("node"), "沒有 node")
class Swatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        cls.js = "\n".join([re.search(r"const SW_T = .*\n", src).group(0), grab(src, "function swOk(c)"), grab(src, "function swEdge(p)")])

    def run_js(self, body):
        out = subprocess.run(["node", "-e", self.js + "\n" + body], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_known(self):
        """使用者看過的幾種顏色"""
        cases = {
            "rgb(13,20,46)": "", "rgb(0,16,170)": "", "rgb(0,0,0)": "",      # 深藍、亮藍、黑：分得出來，不加
            "rgb(30,32,40)": "d", "rgb(25,25,25)": "d",                      # 跟深色卡片差不多的灰
            "rgb(255,255,255)": "l", "rgb(245,245,247)": "l", "color(display-p3 1 1 1)": "l",   # 淺色卡片上的白
            "rgb(40,40,40)": "d",                                           # 卡片被照片染色後亮一點，這種深灰也看不出邊
            "rgb(128,128,128)": "", "rgb(60,60,60)": "",
        }
        got = self.run_js(f"const e = swEdge({{_tint:[0,'oklch(.67 .137 245)']}}); process.stdout.write(JSON.stringify({json.dumps(list(cases))}.map(e)));")
        self.assertEqual(dict(zip(cases, got)), cases)

    def test_card_matches_page(self):
        """算的卡片底色跟頁面上量到的一樣（差不到 0.002）"""
        got = self.run_js("""const mx = (a, b, t) => a.map((x, k) => x * t + b[k] * (1 - t)), g2 = swOk('oklch(.67 .137 245)');
process.stdout.write(JSON.stringify({d: mx(swOk('#f1f2f6'), mx(g2, swOk('#121318'), .05), .045), l: mx(swOk('#15161c'), mx(g2, swOk('#ffffff'), .015), .045)}));""")
        for k in "dl":
            for a, b in zip(got[k], REAL[k]):
                self.assertAlmostEqual(a, b, delta=.002, msg=k)

    def test_sweep(self):
        """整個色彩空間（一般螢幕 17³＋P3 9³，四種照片染色）：加線的一定跟卡片很近、不加的一定分得出來；同一個顏色兩種寫法結果一樣"""
        r = self.run_js("""
const mx = (a, b, t) => a.map((x, k) => x * t + b[k] * (1 - t)), D = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const st = [], cs = [], bad = [];
for (let r = 0; r <= 16; r++) for (let g = 0; g <= 16; g++) for (let b = 0; b <= 16; b++) cs.push(`rgb(${[r, g, b].map(v => Math.min(255, v * 16)).join(",")})`);
for (let r = 0; r <= 8; r++) for (let g = 0; g <= 8; g++) for (let b = 0; b <= 8; b++) cs.push(`color(display-p3 ${r / 8} ${g / 8} ${b / 8})`);
let nd = 0, nl = 0;
for (const t of [null, 'oklch(.67 .137 245)', 'oklch(.67 .185 30)', 'oklch(.67 .1 140)']) {
  const e = swEdge(t ? {_tint:[0, t]} : {}), g2 = t ? swOk(t) : [.67, 0, 0];
  const cd = mx(swOk('#f1f2f6'), mx(g2, swOk('#121318'), .05), .045), cl = mx(swOk('#15161c'), mx(g2, swOk('#ffffff'), .015), .045);
  for (const c of cs) {
    const k = e(c), o = swOk(c), dd = D(o, cd), dl = D(o, cl);
    if (k === 'd') nd++; if (k === 'l') nl++;
    if (k === 'd' && dd >= .042 || k === 'l' && dl >= .042 || k === '' && (dd < .042 || dl < .042) || !['', 'd', 'l'].includes(k)) bad.push(c + ' ' + t + ' ' + k);
    if (k && (dd > .06 && k === 'd' || dl > .06 && k === 'l')) bad.push('太遠還加線 ' + c);
  }
}
for (let r = 0; r <= 255; r += 51) for (let g = 0; g <= 255; g += 51) for (let b = 0; b <= 255; b += 51) {   // 同一個顏色用 rgb 和 P3 寫：差距要一樣
  const a = swOk(`rgb(${r},${g},${b})`), L = v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4, G = v => v <= .0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - .055;
  const [R, Gg, B] = [r, g, b].map(L), p3 = [.8224621 * R + .177538 * Gg, .0331941 * R + .9668058 * Gg, .0170827 * R + .0723974 * Gg + .9105199 * B].map(G);
  if (D(a, swOk(`color(display-p3 ${p3.map(v => v.toFixed(5)).join(" ")})`)) > .002) bad.push('P3 寫法不一樣 ' + [r, g, b]);
}
for (const c of ['', 'transparent', 'rgb(a,b)', 'oklch(x)']) if (swEdge({})(c) !== '') bad.push('壞掉的顏色字串 ' + c);
process.stdout.write(JSON.stringify({n: cs.length * 4, nd, nl, bad: bad.slice(0, 20), nbad: bad.length}));""")
        self.assertEqual(r["nbad"], 0, r["bad"])
        self.assertGreater(r["n"], 9000)
        self.assertGreater(r["nd"], 0)
        self.assertGreater(r["nl"], 0)


if __name__ == "__main__":
    unittest.main()
