"""相簿的中文字型切成小塊：朋友只抓畫面上用得到的（以前兩個檔共 2.1 MB，第一次打開都在等它），開場先抓封面、其他字閒下來再載"""
import json
import os
import re
import shutil
import struct
import subprocess
import unittest

from test_passkey import load_sentinel

S = load_sentinel()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPEN = "正在準備高畫質預覽…2026年6月1日－7日週一二三四五六上午下張照片影片支旅程地圖拍攝統計個城市約公里台相機顆鏡頭天走了移動留言簿後失效"   # 每本開場都有的字
TRIP = "九州家族旅行 福岡・熊本・由布市 太宰府天滿宮 櫛田神社 熊本城 阿蘇神社 草千里 金鱗湖 湯之坪街道 別府地獄溫泉"


def js(*names):
    with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
        src = f.read()
    return "".join(re.search(r"^(?:async )?function " + n + r"\(.*?^\}\n", src, re.M | re.S).group(0) for n in names)


def node(code):
    exe = shutil.which("node")
    if not exe:
        raise unittest.SkipTest("沒有 node")
    return json.loads(subprocess.run([exe, "-e", code], capture_output=True, text=True, check=True).stdout)


class Parts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        css, cls.files = S.alb_seed()
        cls.css = css.decode()
        cls.rules = {"100 549": [], "550 900": []}
        for wt, url, rng in re.findall(r"font-weight:(\d+ \d+);[^}]*?url\(([^)]+)\)[^}]*?unicode-range:([^}]+)\}", cls.css):
            chars = set()
            for r in rng.split(","):
                a, _, b = r[2:].partition("-")
                chars |= set(range(int(a, 16), int(b or a, 16) + 1))
            cls.rules[wt].append((url, chars))

    def need(self, wt, text):
        return [u for u, c in self.rules[wt] if c & {ord(x) for x in text}]

    def test_every_part_is_there(self):
        rg, bd = self.rules["100 549"], self.rules["550 900"]
        self.assertEqual([c for _, c in rg], [c for _, c in bd])                    # 一般、粗體切法一樣
        allc = [x for _, c in rg for x in c]
        self.assertEqual(len(allc), len(set(allc)))                                 # 一個字只在一塊裡
        self.assertGreater(len(allc), 5800)                                         # 字沒有變少
        for u, _ in rg + bd:
            b = self.files[u.split("?")[0]]
            self.assertEqual((b[:4], struct.unpack(">I", b[8:12])[0]), (b"wOF2", len(b)), u)
            self.assertRegex(u, r"\?v=[0-9a-f]{10}$")                               # 字型換了網址就跟著變，不會用到舊的
        self.assertEqual(len(self.files), len(rg) + len(bd))

    def test_opening_is_small(self):
        for wt in self.rules:
            self.assertEqual(len(self.need(wt, OPEN + "0123 abc,.()")), 1)          # 開場一定有的字都在同一塊
        kb = sum(len(self.files[u.split("?")[0]]) for wt in self.rules for u in self.need(wt, OPEN + TRIP)) / 1024
        self.assertLess(kb, 500)                                                    # 一趟旅行的開場（以前 2121 KB）

    def test_ui_text_listed(self):
        ui = re.search(r'--seed-ui:"([^"\\]+)"', self.css).group(1)                  # 介面用到的字：開場後閒下來先載好
        self.assertGreater(len(ui), 400)
        self.assertFalse(set("搜尋光圈快門地圖下載") - set(ui))

    def test_missing_file_still_works(self):
        old, S.HERE = S.HERE, "/nonexistent"
        try:
            self.assertEqual(S.alb_seed(), (b"", {}))                               # 檔案不見：用手機自己的字型，網頁照開
        finally:
            S.HERE = old
        self.assertTrue(S.alb_seed()[1])


class Opening(unittest.TestCase):
    def test_thumbs_wait_for_cover(self):
        """開場時先只抓封面（以前幾十張一起搶，封面糊好幾秒）；封面好了小圖三張接力，好一張放一張，線路不空著、打開那一刻也不會一次忙一堆；開場收掉全部放行"""
        r = node(js("holdOn", "holdGo") + """
            let HOLDQ = null, SPLQ = [], spl = true, gate = null, timers = [], on = {}, seen = [], tiles;
            const PIO = {observe:x => seen.push(x.n)}, addEventListener = (k, f) => { on[k] = f; }, setTimeout = (f, ms) => timers.push([f, ms]);
            const document = {getElementById:id => id === "spl" && spl}, $ = s => s === ".gate.out" && gate, out = {};
            const img = complete => ({complete, ev:{}, addEventListener(k, f){ this.ev[k] = f; }});
            const start = () => { seen = []; SPLQ = []; const hi = img(false); holdOn(hi); tiles = [1, 2, 3, 4, 5, 6].map(n => { const im = img(false); return {n, im, querySelector:() => im}; }); HOLDQ.push(...tiles); return hi; };
            holdOn(img(true)); out.cached = HOLDQ;                                       // 封面已經有了：不用等
            let hi = start(); out.load = [seen.length]; hi.ev.load(); out.load.push(seen.slice());
            tiles[1].im.ev.load(); out.load.push(seen.slice()); tiles[0].im.ev.error(); out.load.push(seen.slice());   // 好了、抓不到都換下一張
            SPLQ.forEach(f => f()); holdGo(); tiles[2].im.ev.load(); out.load.push(seen, HOLDQ);
            for (const k of ["error", "scroll", "time"]) {                               // 抓不到、開始往下捲、等太久：全部放行，只放一次
              hi = start(); k === "scroll" ? on.scroll() : k === "time" ? timers.at(-1)[0]() : hi.ev[k]();
              out[k] = seen.slice(); hi.ev.load(); SPLQ.forEach(f => f()); out[k + "2"] = seen.length;
            }
            out.ms = timers[0][1];
            hi = start(); spl = null; hi.ev.load(); out.late = seen;                     // 開場已經收掉封面才到：全部放行
            holdOn(img(false)); out.later = HOLDQ;                                       // 開場過後再重畫：照平常的抓法
            gate = {}; hi = start(); hi.ev.load(); out.gate = seen;                      // 剛輸入完密碼：一樣先抓封面
            console.log(JSON.stringify(out));""")
        al = [1, 2, 3, 4, 5, 6]
        self.assertEqual((r["cached"], r["later"]), (None, None))
        self.assertEqual(r["load"], [0, al[:3], al[:4], al[:5], al, None])
        for k in ("error", "scroll", "time"):
            self.assertEqual((r[k], r[k + "2"]), (al, 6), k)
        self.assertEqual((r["late"], r["gate"]), (al, al))
        self.assertLessEqual(r["ms"], 4000)

    def test_sample_draws(self):
        """電腦開場先畫一次的光圈、快門這些小圖：數字都要算得出來（以前快門給錯格式，每次打開背景都有一個畫圖錯誤）"""
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        call = re.search(r"\+ (gIris\(.*)\n", js("prepareDetails")).group(1)
        const = "".join(re.search(rf"^const {n} = .*\n", src, re.M).group(0) for n in ("lg", "SV"))
        r = node(const + "let FVID = 0;" + js("gIris", "gShut", "gIso", "gFov", "gEv") + f"console.log(JSON.stringify({call}));")
        self.assertEqual(r.count("<svg"), 5)
        self.assertNotRegex(r, "NaN|undefined")

    def test_photos_before_extras(self):
        """牆上的照片先抓：輪播的下一張封面（5.8 秒後才換）、先載的字都晚 2 秒，不跟照片搶線路"""
        self.assertIn("setTimeout(() => { if (!dead && !idx) pre(1); }, 2000);", js("heroReel"))
        self.assertIn("afterSpl(() => setTimeout(seedWarm, 2000));", js("draw"))


class Warm(unittest.TestCase):
    """開場後先載好介面、地名會用到的字：到齊才一次換上（一塊一塊換，每塊整頁的字都要重排，剛打開就滑會卡），也不會抓兩次"""
    setUpClass = classmethod(Parts.setUpClass.__func__)
    need = Parts.need

    def run_js(self, set_):
        return node(js("seedWarm") + "const CSS = " + json.dumps(self.css) + """;
            let now = 0, most = 0, log = [], fail = "", save = false, seed = true, LANG = "zh-Hant", D = {name:"九州家族旅行", mc:[[1, 2, "龘靐齉"]], photos:[{q:"鑿籲", p:{n:"淺草寺"}}, {p:{n:"金鱗湖"}, u:"小明"}]};
            const navigator = {get connection(){ return {saveData:save}; }}, SEED = () => seed, afterSpl = f => f();
            // 照瀏覽器讀出來的寫法：名字有引號、範圍大寫加空格、粗細是「100 549」這種一段
            const rules = [{selectorText:":root"}, ...[...CSS.matchAll(/@font-face\\{([^}]*)\\}/g)].map(m => { const g = k => m[1].match(new RegExp("(?:^|;)" + k + ":([^;]+)"))[1];
              const o = {"font-family":g("font-family"), "font-weight":g("font-weight"), "unicode-range":g("unicode-range").toUpperCase().replace(/,/g, ", "), src:g("src").replace(/url\\(([^)]+)\\)/, 'url("$1")')}; return {style:{getPropertyValue:k => o[k] || ""}}; })];
            const first = rules[1].style.getPropertyValue("unicode-range").split(", ").map(x => x.slice(2).split("-").map(n => parseInt(n, 16)));
            const document = {documentElement:{}, styleSheets:[{cssRules:rules}], fonts:{add:f => log.push("換上" + f.u),
              check(f, t){ if (!/^\\d{3} 16px "LINE Seed TW"$/.test(f)) throw SyntaxError("看不懂的字型寫法 " + f); return first.some(([a, b = a]) => t.charCodeAt(0) >= a && t.charCodeAt(0) <= b); }}};   // 開場那一塊已經載好
            const getComputedStyle = () => ({getPropertyValue:k => CSS.match(new RegExp(k + ':("[^"]+")'))[1]});
            const fetch = async u => { most = Math.max(most, ++now); await null; await null; now--; if (fail === "斷線") throw 1; log.push(u); return {arrayBuffer:async () => u}; };
            class FontFace { constructor(f, b, o){ this.u = b; this.ok = f === "LINE Seed TW" && rules.some(r => r.style && r.style.getPropertyValue("src").includes(b) && r.style.getPropertyValue("font-weight") === o.weight && r.style.getPropertyValue("unicode-range") === o.unicodeRange) && fail !== "壞檔"; } async load(){ if (!this.ok) throw 1; return this; } }
            (async () => { """ + set_ + """ await seedWarm(); console.log(JSON.stringify({log, most})); })();""")

    def want(self, text):
        return sorted(u for wt in self.rules for u in self.need(wt, text)[:99] if "-0.woff2" not in u)

    def test_warm_all_at_once(self):
        ui = re.search(r'--seed-ui:"([^"\\]+)"', self.css).group(1)
        trip = "九州家族旅行淺草寺金鱗湖小明"
        r = self.run_js("")
        n = len(r["log"]) // 2
        self.assertEqual(sorted(r["log"][:n]), self.want(ui + trip))                          # 小縮圖（q）、地圖上全部城市的名字（mc，打開地圖才看得到，多 700 KB）、開場就載好的那塊都不抓
        self.assertEqual(sorted(r["log"][n:]), sorted("換上" + u for u in r["log"][:n]))       # 全部抓好才一次換上
        self.assertLessEqual(r["most"], 3)                                                    # 一次最多抓三塊，不跟照片搶、不佔滿主機的連線
        en = self.run_js('LANG = "en";')["log"]
        self.assertEqual(sorted(en[:len(en) // 2]), self.want(trip))                          # 英文介面不用中文介面的字

    def test_warm_stops(self):
        for bad in ("斷線", "壞檔"):
            self.assertFalse([x for x in self.run_js(f'fail = "{bad}";')["log"] if "換上" in x], bad)   # 不換，看到才載
        self.assertEqual(self.run_js("save = true;")["log"], [])                              # 開省流量
        self.assertEqual(self.run_js("seed = false;")["log"], [])                             # 不用這套字型的語言


if __name__ == "__main__":
    unittest.main()
