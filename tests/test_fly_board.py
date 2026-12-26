"""機場看板（2026-12-11 使用者同意）：翻牌只留時間和航班號、狀態是彩色字、手機每班兩行、手機最上面一行是機場名稱。
2026-12-26 使用者要求整理：平板也用兩行、電腦最上面也是一行；打開先看「接下來」的班機；雷達和塔台資訊是一整塊。"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(name):
    with open(os.path.join(ROOT, "web", name), encoding="utf-8") as f:
        return f.read()


def phone_css(css):
    """手機、平板每班兩行（max-width:1279px）那一段的內容"""
    i = css.index("@media (max-width:1279px){\n  .board{display:flex")
    depth, j = 0, css.index("{", i)
    for k in range(j, len(css)):
        depth += {"{": 1, "}": -1}.get(css[k], 0)
        if depth == 0:
            return css[j + 1:k]
    raise AssertionError("手機那段沒有收尾")


class FlyBoard(unittest.TestCase):
    def test_only_time_and_flight_flap(self):
        js = read("fly.js")
        self.assertRegex(js, r'const FLYF = \["t", "fn"\],')
        self.assertRegex(js, r'const FLYW = \{t:5, fn:7\};')
        for k in ("pc", "st"):
            self.assertIn(f'"{k}"', re.search(r"FLYX = \[([^\]]*)\]", js).group(1), f"{k} 要是一般字")

    def test_status_colors(self):
        js, css = read("fly.js"), read("fly.css")
        self.assertIn('/延誤|盤旋/.test(p.st) ? "warn"', js)
        self.assertIn('r.classList.toggle("warn", v.cls === "warn")', js)
        line = next(x for x in js.splitlines() if "cls: p.emg" in x).split("//")[0]
        self.assertIn("late: gap >= 15 ? gap : 0, early: gap <= -10 ? -gap : 0", line)   # 晚到、早到不能被註解吃掉（時間變色、「晚 N 分」標籤靠它）
        for cls, var in (("hot", "--p"), ("warn", "--warn"), ("bad", "--bad")):
            self.assertIn(f".fr.{cls} .st{{color:var({var})}}", css)

    def test_changed_time_says_how_much(self):
        """官網只寫「改時間」：狀態直接寫晚（早）幾分，旁邊不再放一個一樣的標籤（2026-12-25 使用者同意）；其他狀態照舊"""
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("沒有 node")
        js = read("fly.js")
        pick = lambda a, b: js[js.index(a):js.index(b, js.index(a))]
        code = "\n".join([pick("const flyDone = ", "/* 手機：太長"), pick("const flyGap = ", "function flyRowV("), pick("function flyRowV(", "/* 捲動看板"), pick("function flyTags(", "/* 一列收起來")])
        subprocess.run([node, "-e", """
            const assert = require("node:assert/strict"), FLYD = {fids: true}, FLYDEP = {}, FLYNARROW = {matches: false}, FLYTINY = {matches: false};
            const flyPl = () => null, flyHM = t => String(t), flyAlShort = x => x, flyCc = () => "", flyGo = () => false, flyFT = t => t === "arr" || t === "dep";
            """ + code + """
            const now = Math.floor(Date.now() / 1000), sch = now + 3600, row = (o, tab = "arr") => { const p = {id: "x", fids: true, ph: "arr", sch, est: sch, st: "準時", ...o}, v = flyRowV(p, tab, ""); return [v.st, v.cls, flyTags(p, v)[0], !!v.late, !!v.early]; };
            assert.deepEqual(row({st: "改時間", est: sch + 48 * 60}), ["晚 48 分", "warn", "", true, false]);
            assert.deepEqual(row({st: "改時間", est: sch + 180 * 60}), ["晚 3 小時", "warn", "", true, false]);
            assert.deepEqual(row({st: "改時間", est: sch + 5 * 60}), ["晚 5 分", "", "", false, false]);         // 差一點點：字不變橘（跟時間的顏色一樣，15 分起才算晚）
            assert.deepEqual(row({st: "改時間", est: sch - 20 * 60}), ["早 20 分", "", "", false, true]);
            assert.deepEqual(row({st: "改時間"}), ["改時間", "", "", false, false]);                              // 沒給新時間：不知道差多少
            assert.deepEqual(row({st: "改時間", est: sch + 48 * 60, gate: "B6", gate0: "C3"}), ["晚 48 分", "warn", "改登機門", true, false]);   // 兩件不同的事都看得到
            assert.deepEqual(row({st: "進場中", est: sch + 48 * 60}), ["進場中", "", "晚 48 分", true, false]);     // 狀態說的是別的事：標籤照放
            assert.deepEqual(row({st: "延誤", est: sch + 48 * 60}), ["延誤", "warn", "", true, false]);
            assert.deepEqual(row({st: "已到", est: sch + 48 * 60}), ["已到", "", "", false, false]);
            assert.equal(flyStx({st: "改時間", fids: true, sch, est: sch + 48 * 60}), "晚 48 分");
            assert.equal(flyStx({st: "停在機坪"}), "停在機坪");
            assert.deepEqual(row({st: "改時間", est: sch + 95 * 60}), ["晚 1 小時 35 分", "warn", "", true, false]);
            FLYTINY.matches = true;   // 手機：太長會超出去，寫短的；點開是完整的
            assert.deepEqual([48, 60, 95, 100, 180, 755].map(m => row({st: "改時間", est: sch + m * 60})[0]), ["晚 48 分", "晚 1 小時", "晚 95 分", "晚 2 小時", "晚 3 小時", "晚 13 小時"]);
            assert.equal(flyStx({st: "改時間", fids: true, sch, est: sch + 95 * 60}), "晚 1 小時 35 分");
        """], check=True)
        for where in ('esc(flyStx(p))}</span>` : ""}</div>', '`・${esc(flyStx(p))}`', '.cls}">${esc(flyStx(p) || "")}</span>\n      <button class="icbtn" data-rx', 'p.ph === "dep" ? flyStx(p, true) || "" : ""'):
            self.assertIn(where, js, "看板寫「晚 48 分」，點開、搜尋、整頁雷達也要一樣")

    def node(self, parts, body, stubs=""):
        """把 fly.js 裡的幾段拿出來用 node 跑"""
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("沒有 node")
        js = read("fly.js")
        code = "\n".join(js[js.index(a):js.index(b, js.index(a))] for a, b in parts)
        r = subprocess.run([node, "-e", 'const assert = require("node:assert/strict");\n' + stubs + "\n" + code + "\n" + body], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])

    NEXT = [("const flyDone = ", "/* 手機：太長"), ("const FLYNX = ", "/* 時段長條圖"), ("const FLYDF = ", "/* 資料還沒到")]

    def test_next_list(self):
        """打開先看「接下來」的 12 班，不是只看這個小時（以前 15:40 打開松山只看得到 1 班，其實後面還有 25 班；整點一過還會停在上一個小時）"""
        self.node(self.NEXT, """
            const now = Math.floor(Date.now() / 1000), f = (m, st = "準時", id = m) => ({id, st, at: now + m * 60});
            const all = [...Array(30)].map((_, i) => f(5 + i * 20)), ids = r => r.list.map(p => p.id);
            assert.deepEqual(ids(flyNext(all, 12)), [...Array(12)].map((_, i) => 5 + i * 20));      // 固定 12 班，不管分在幾個小時
            assert.equal(flyNext(all, 12).left, 18);
            assert.equal(flyNext(all, 24).list.length, 24);
            assert.deepEqual([flyNext(all, 36).list.length, flyNext(all, 36).left], [30, 0]);
            assert.deepEqual(ids(flyNext([f(30), f(10), f(20)], 12)), [10, 20, 30]);                 // 照時間排
            const mix = [f(-200, "已到"), f(-40, "已到"), f(-30, "取消"), f(-3, "延誤"), f(8, "取消"), f(15), f(25, "轉降"), f(35)];
            assert.deepEqual(ids(flyNext(mix, 12)), [-3, 8, 15, 25, 35]);                            // 時間過了還沒到的留在最上面；取消的時間過了就不擋在上面
            assert.deepEqual([ids(flyNext(mix, 2)), flyNext(mix, 2).left], [[-3, 8, 15], 1]);        // 取消的看得到，但不算在幾班裡
            assert.deepEqual(ids(flyNext([f(5), f(9, "取消")], 1)), [5, 9]);                         // 後面只剩取消的：直接列完，不寫「再看 0 班」
            assert.deepEqual(flyJust(mix).map(p => p.id), [-40]);                                    // 剛到的：一個小時內
            assert.deepEqual(mix.filter(flyLeft).map(p => p.id), [-3, 15, 35]);                      // 「還有 N」：不算已到、取消、轉降
        """, stubs="const flyHM = () => '';")

    def test_cancelled_in_its_own_hour(self):
        """取消的班機放在它原本的小時，不會全部堆到現在這個小時"""
        self.node(self.NEXT, """
            const tz = "Asia/Taipei", now = Math.floor(Date.now() / 1000), h = t => flyHM(t * 1000, tz).slice(0, 2);
            const t0 = now - now % 3600 + 60, f = (t, st) => ({st, at: t}), all = [f(t0 - 7200, "取消"), f(t0 - 7200, "已到"), f(t0 - 7300, "延誤"), f(t0 + 3600, "準時")], hs = flyHours(all, tz);
            assert.deepEqual(all.map(p => p._hr.slice(-2)), [h(t0 - 7200), h(t0 - 7200), h(now), h(t0 + 3600)]);
            assert.deepEqual(hs.map(x => [x.n, x.past]), [[2, true], [1, false], [1, false]]);
        """, stubs="""const flyHM = (t, tz) => new Intl.DateTimeFormat("en-GB", {timeZone: tz, hour: "2-digit", minute: "2-digit", hour12: false}).format(t);""")

    def test_sections(self):
        """貨機分三段：要降落、在機坪、剛起飛（以前停在機坪的也算在「降落」裡）；機坪分剛降落、準備起飛；接下來的清單跨過半夜寫「明天」"""
        self.node([("const flyOut = ", "\n"), ("const flySec = ", "\n")], """
            FLYD.ap = {code: "TPE"};
            assert.deepEqual([{ph: "arr"}, {ph: "gnd"}, {ph: "gnd", dst: {code: "NRT"}}, {ph: "dep"}].map(p => flySec(p, "cargo")), ["要降落", "在機坪", "在機坪", "剛起飛"]);
            assert.deepEqual([{ph: "gnd", dst: {code: "TPE"}}, {ph: "gnd", dst: {code: "NRT"}}].map(p => flySec(p, "gnd")), ["剛降落", "準備起飛"]);
            assert.deepEqual([{_hr: "23"}, {_hr: "+00"}].map(p => flySec(p, "arr", true)), ["", "明天"]);
            assert.equal(flySec({_hr: "+00"}, "arr", false), "");                                     // 自己選了時段：上面那行已經寫「明天 0 點」
        """, stubs="const FLYD = {};")

    def test_open_on_next(self):
        """打開、換分頁、換機場、切走很久再回來：都從「接下來」看起；選了時段才只看那個小時，旁邊可以按「回到現在」"""
        js = read("fly.js")
        self.assertIn('if (byHr && !hrs.some(x => x.k === FLYHR)) FLYHR = "";', js)
        self.assertNotIn("hrs.find(x => !x.past) || hrs[hrs.length - 1]", js)      # 不再自己選這個小時（選了就不會跟著時間走）
        self.assertIn('data-fnow hidden>回到現在</button>', js)
        self.assertIn('if (t.closest("[data-fnow]"))', js)

    def test_detail_facts(self):
        """點開班機：一排一種（時間地點、飛機、現在飛到哪）；停在地上的不寫高度、離機場幾公里、應答碼；收過訊號又不見的才寫「收不到」（以前每一班還沒靠近的都寫）"""
        self.node([("const flyIsArr = ", "\n/* 點一架")], """
            const ap = {code: "TPE", tz: "Asia/Taipei"}, now = Date.now() / 1000, h = t => flyHM(t * 1000), L = (p, g) => flyFacts(p, ap, g).map(r => r.map(c => c.k).join()), one = (p, k, g) => flyFacts(p, ap, g).flat().find(c => c.k === k);
            const a = {ph: "arr", fids: true, sch: now - 3600, est: now + 60, st: "即將降落", gate: "A9", term: "第二航廈", bx: "轉盤 2", model: "A350-900", reg: "B-16222", alt: 2312, spd: 463, d: 43.7, vr: -3.9, sq: "7700", V: {late: 61}};
            assert.deepEqual(L(a), ["抵達,抵達登機門,行李轉盤", "機型,註冊號", "高度,速度,離機場"]);
            assert.deepEqual([one(a, "抵達").v, one(a, "抵達").was, one(a, "抵達").cl], [h(now + 60), h(now - 3600), "late"]);
            assert.deepEqual([one(a, "行李轉盤").v, one(a, "註冊號").sm, one(a, "高度").v, one(a, "高度").sm], ["2", "應答碼 7700", "2,312", "下降 3.9 公尺/秒"]);
            const g = {...a, ph: "dep", st: "登機", alt: 0, spd: 0, d: .8, bx: "櫃檯 16", gate0: "C3"};
            assert.deepEqual(L(g, true), ["起飛,報到櫃檯", "機型,註冊號"]);                          // 登機門寫在地圖上面
            assert.deepEqual(L(g, false), ["起飛,登機門,報到櫃檯", "機型,註冊號"]); assert.equal(one(g, "登機門").was, "C3"); assert.equal(one(g, "註冊號").sm, "");
            assert.deepEqual(L({...g, spd: 25}, false)[2], "速度");                                   // 滑行中
            const far = {...a, alt: undefined, spd: undefined, d: undefined};
            assert.deepEqual(L(far), ["抵達,抵達登機門,行李轉盤", "機型,註冊號"]);                     // 還沒收到過訊號：不寫
            assert.equal(one({...far, seen: now - 600}, "飛機訊號").v, h(now - 600) + " 之後收不到"); assert.equal(one({...far, seen: now - 600, st: "已到"}, "飛機訊號"), undefined);
            assert.deepEqual(L({...far, share: ["TR1"]})[1], "機型,註冊號,共用班號"); assert.deepEqual([L({...far, share: ["TR1", "NH2"]})[2], one({...far, share: ["TR1", "NH2"]}, "共用班號").v], ["共用班號", "TR1、NH2"]);
            const c = {ph: "arr", eta: 5, model: "777F", alt: 900, spd: 300, d: 12}; assert.deepEqual([L(c), one(c, "抵達").v], [["抵達", "機型", "高度,速度,離機場"], h(now + 300)]);   // 貨機沒有航班表：照雷達算的時間（跟看板一樣）
        """, stubs="""const flyHM = t => new Intl.DateTimeFormat("en-GB", {timeZone: "Asia/Taipei", hour: "2-digit", minute: "2-digit", hour12: false}).format(t), flyDay = t => new Intl.DateTimeFormat("en-CA", {timeZone: "Asia/Taipei"}).format(t);
            const flyRowV = p => p.V || {}, flyDone = p => /已到|已飛/.test(p.st || "");""")
        js, css = read("fly.js"), read("fly.css")
        self.assertIn('!arr && !air && p.gate && !flyDone(p)', js)              # 已經起飛的不放登機門地圖
        for x in ("warn", "bad", "hot"):                                       # 狀態膠囊的顏色跟看板一樣；一般的不上色
            self.assertIn(f".fst2.{x}{{", css)
        self.assertNotIn("linear-gradient", css[css.index("/* 點一架：詳細資料 */"):css.index("/* 登機門導引")])

    def test_radar_list_whole(self):
        """整頁雷達的清單：放不下的整項不寫（以前「352 公…」）；停在地上的不寫離機場幾公里；延誤橘色、取消紅色"""
        js, css = read("fly.js"), read("fly.css")
        self.assertIn(".frr .lab .frs{display:flex;flex-wrap:wrap;height:1.5em;line-height:1.5}", css)
        self.assertIn('${low(p) ? "" : `<small>${Math.round(d * 10) / 10} 公里</small>`}', js)
        self.assertNotIn('"從 "', js)
        self.assertIn(":is(.frch .fst,.frt).warn{color:var(--warn)}", css)

    def test_phone_two_lines(self):
        js, css = read("fly.js"), read("fly.css")
        self.assertIn('<span class="fl2">${FLYCOL.slice(2, -1).map(flyCol).join("")}</span>${flyCol("st")}', js)
        self.assertIn(".fl2{display:contents}", css)                      # 電腦：照樣是看板的欄
        ph = phone_css(css)
        self.assertIn(".fl2{grid-area:2/1/3/-1;display:flex", ph)          # 手機：第二行
        self.assertIn(".fr{display:grid;grid-template-columns:auto auto minmax(0,1fr) auto", ph)
        self.assertNotIn("grid-template-areas", ph)                          # 不再是三行
        self.assertIn("height:1.5em;overflow:hidden", re.search(r"\.fl2\{([^}]*)\}", ph).group(1))   # 放不下也不會擠成三行
        # 已到的列淡一點：.fl2 在電腦上不佔位置，要淡它裡面的格子
        self.assertIn(".fr.done>:not(.ftag,.fl2),.fr.done>.fl2>*{opacity:.5}", css)

    def test_phone_title_line(self):
        js, css = read("fly.js"), read("fly.css")
        self.assertIn('<div class="fwrap${SHARE ? " solo" : ""}">', js)
        self.assertIn('data-fshare aria-label="分享"', js)
        base = css[:css.index("@media (min-width:720px)")]                  # 不分寬度都是同一行（電腦以前是一張大卡片）
        self.assertIn(".fwrap:not(.solo)>.ftop{display:contents}", base)
        self.assertIn(".fwrap:not(.solo)>.fhead{grid-column:2;grid-row:1;flex-wrap:wrap;align-content:flex-start;height:44px;overflow:hidden}", base)   # 很小的手機：時鐘整個掉到看不到的下一行，不壓到機場名稱
        self.assertIn(".fwrap:not(.solo)>.fhead>.fnm{height:44px}", base)
        self.assertIn("background:none;box-shadow:none", re.search(r"\n\.fhead\{([^}]*)\}", base).group(1))
        self.assertNotIn('data-k="city"', js)                               # 城市名不寫（機場名稱就看得出來）

    def test_tower_beside_list(self):
        """平板、電腦：塔台面板在清單旁邊，跟著停在畫面上（以前平板的雷達自己一塊在最下面、旁邊空一大片）；手機在清單下面，多一顆「雷達」直接打開"""
        js, css = read("fly.js"), read("fly.css")
        i = css.index("@media (min-width:720px){")
        side = css[i:css.index("\n}", i)]
        self.assertIn(".fmain{display:grid;grid-template-columns:minmax(0,1fr) var(--cw)", side)
        self.assertRegex(side, r"\.radar\{[^}]*position:sticky")
        self.assertIn(".frbtn{display:none}", side)
        self.assertIn('<button class="frbtn" data-rfull>', js)
        self.assertIn('<div class="radar twr">', js)                         # 整塊都是塔台螢幕的深色，深淺模式一樣
        self.assertIn('getComputedStyle(f.querySelector(".fmain")).display === "grid"', js)

    def test_no_squeezed_close(self):
        """選一個就關的清單（地點、換機場）、班機細節沒有標題列：不放右上的 ×（以前壓在搜尋框、照片、松山機場卡片上）"""
        js, app, css = read("fly.js"), read("app.js"), read("fly.css")
        self.assertIn('if (!d.classList.contains("nox") && (FINEP.matches', app)
        for c in ("fplc", "fpick", "finfo"):
            self.assertIn(f'<div class="dialog {c} nox">', js)
        self.assertNotIn('class="dialog shd nox', js)                       # 分享視窗有標題，× 照樣在
        self.assertIn(".fplr{display:flex;align-items:center;gap:12px;min-height:48px;padding:6px 16px;border-radius:var(--r-pill);", css)   # 選中的是膠囊
        self.assertIn(".fplh{padding:10px 16px 4px;", css)                   # 分段標題、地名、搜尋框的字同一條線

    def test_logo_class_not_progress_fill(self):
        """方形色塊的航空公司標誌（可伊航空）以前叫 .fill，跟主畫面進度條 .fill 撞名，被縮成 0 寬看不到"""
        js, css = read("fly.js"), read("fly.css")
        self.assertIn('ft = {cls: "lgfill"', js)
        self.assertNotRegex(js, r'cls: "fill"')
        self.assertNotRegex(css, r"\.alg\.fill\b")
        self.assertRegex(read("style.css"), r"\n\.fill\{[^}]*scaleX")   # 進度條那條還在：所以標誌不能叫這個名字

    def test_no_shared_class_names(self):
        """看板用的名字不能跟主畫面「只寫一個名字」的樣式撞在一起。撞過三次：.fill（標誌看不到）、
        .pl（地名放不下沒有「…」，切掉半個字）、.chg（剛改時間的那列變高、把下面的列往下推）"""
        js = read("fly.js")
        rows = js[js.index("function flyRows("):js.index("/* 小標籤：最多一個")]
        names = set(re.findall(r'"(\w+)"', re.search(r"const FLYCOL = \[([^\]]*)\]", js).group(1)))
        names |= {c for m in re.findall(r'class="([\w ]+)"', js[js.index("const flyCol ="):js.index("function flyShell(")]) for c in m.split()}
        names |= set(re.findall(r'classList\.(?:toggle|add)\("(\w+)"', rows)) | {"on", "late", "early", "bad"}
        self.assertGreater(len(names), 25)
        css = re.sub(r"/\*.*?\*/", "", read("style.css"), flags=re.S)
        bare = {m for sel in re.findall(r"([^{}]+)\{", css) for x in sel.split(",") for m in re.findall(r"^\s*\.([\w-]+)(?::[\w-]+(?:\([^)]*\))?)*\s*$", x)}
        bare.discard("empty")   # 主畫面已經沒人用這條；看板的空列沒有字、內距自己有寫，不影響
        self.assertEqual(sorted(names & bare), [], "主畫面的樣式前面加上它自己的地方（例如 .prof .pl），或看板換個名字")

    def test_nothing_shown_in_half(self):
        """手機放不下時：標籤、機型要嘛完整、要嘛整個不放；登機門完整；點開的登機證每格都寫完整（實際畫面由 tools/ui_e2e.js 的 B01 量）"""
        js, css = read("fly.js"), read("fly.css")
        self.assertIn('<span class="ftag"><b></b></span>', js)              # 膠囊是裡面的 b，放不下會整顆換到看不到的下一行
        ph = phone_css(css)
        tag = re.search(r"\.fr \.ftag\{([^}]*)\}", ph).group(1)
        for x in ("flex-wrap:wrap", "overflow:hidden", "height:"):
            self.assertIn(x, tag)
        self.assertNotIn("text-overflow", tag)
        self.assertIn('.fr .ftag::before{content:"";height:100%}', ph)
        ln = re.search(r"\.fl2\{([^}]*)\}", ph).group(1)
        for x in ("flex-wrap:wrap", "overflow:hidden", "height:1.5em"):    # 只有一行高：不會變三行
            self.assertIn(x, ln)
        self.assertRegex(ph, r"\.fr \.reg,\.fr \.m\{[^}]*flex:none")
        val = re.search(r"\n\.bpk b\{([^}]*)\}", css).group(1)                  # 點開的細節：每一格都不切（欄寬跟著最長的字）
        self.assertIn("white-space:nowrap", val)
        self.assertNotIn("overflow", val)
        self.assertIn("grid-template-columns:repeat(var(--n),1fr)", re.search(r"\n\.bpk\{([^}]*)\}", css).group(1))

    def test_airport_cards_press_color_only(self):
        """換機場的卡片：不畫邊線；按下去、選中只換顏色，圓角和大小不變（以前按下去縮小、圓角變小，選中又變大，看起來在變形）"""
        css = read("fly.css")
        card = re.search(r"\n\.fapc\{[^}]*\}", css).group(0)
        self.assertIn("border:0", card)
        self.assertNotIn("transform", card)
        self.assertNotIn("border-radius var", card)
        for m in re.finditer(r"\.fapc(?:\.on|\.prs|:active|:is\([^)]*\)|:not\([^)]*\))+\{([^}]*)\}", css):   # 卡片本身（不含裡面的勾勾）
            self.assertNotRegex(m.group(1), r"border-radius|transform|border-color", m.group(0))
        self.assertIn(".fapc:is(.prs,:active):not(.on){background:var(--act)}", css)
        self.assertNotRegex(css, r"\.fhead\[data-fpick\]:active\{[^}]*transform")

    def test_airport_no_copy(self):
        """機場起降不能選取、複製文字（2026-12-11 使用者要求）；輸入框照樣能打字；分享視窗不鎖（複製不了要長按網址）"""
        css = read("fly.css")
        self.assertIn(":is(.flyv,.frad,.fplc,.fpick,.finfo){-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}", css)
        self.assertIn(":is(.flyv,.frad,.fplc,.fpick,.finfo) :is(input,textarea){-webkit-user-select:text;user-select:text", css)
        self.assertNotIn(".shd{-webkit-user-select:none", css)

    def test_resume_after_switching_away(self):
        """切到別的視窗再回來（2026-12-11 使用者回報雷達拉出長直線）：
        飛機直接放到現在的位置、尾跡重新畫；看的時段已經過去就換到現在；剛回來連不上先留舊的、2 秒後再問"""
        js = read("fly.js")
        self.assertIn("far = Math.hypot(p.x - x, p.y - y) > 8 || t - o.t0 > FLYEV * 2.5;", js)   # 隔太久也算跳過去
        self.assertIn("let m0 = null, r0 = null, far = false;", js)   # far 要在外面才看得到
        self.assertIn("if (far) o.h = [];", js)
        self.assertIn("o && t - o.t0 < FLYEV * 2.5 ? vAt(o, t) : [v.x, v.y]", js)   # 地勤車也一樣
        self.assertRegex(js, r"if \(FLYAWAY && Date\.now\(\) - FLYAWAY > 60000\) FLYBACK = true;")
        self.assertIn("if (byHr && FLYBACK && !d.loading && (hrs.find(x => x.k === FLYHR) || {}).past && hrs.some(x => !x.past)) FLYHR = \"\";", js)
        self.assertIn("if (mine && FLYD.ok && !FLYD.loading && !FLYMISS++) { clearTimeout(FLYT); FLYT = setTimeout(() => flyLoad(), 2000); return; }", js)
        self.assertIn("FLYMISS = 0;\n  } catch(e) {", js)   # 成功一次就歸零


if __name__ == "__main__":
    unittest.main()
