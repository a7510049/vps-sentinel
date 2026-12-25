"""網頁程式檢查：最外層的函式不能取一樣的名字（後面的會蓋掉前面的，畫面會卡在「讀取中…」）。"""
import collections
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class WebJs(unittest.TestCase):
    def test_album_interrupt_wall_animations(self):
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("沒有 node")
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        js = src[src.index("function stopWallAnimations("):src.index("function wallFlip(")]
        subprocess.run([node, "-e", js + """
            const assert = require("node:assert/strict");
            let reads = 0, cancelled = [];
            function animation(selector, animationName){
                const target = {matches: s => s.split(",").includes(selector)};
                return {effect:{target}, animationName, cancel(){cancelled.push(selector)}};
            }
            const wall = {getAnimations(options){
                assert.equal(options.subtree, true);
                reads++;
                return [animation(".ph"), animation(".ph img", "fpar"),
                        animation(".scn[data-k] small"), animation(".ph .covs"),
                        animation(".unrelated"), {effect:null}];
            }};
            stopWallAnimations(wall, true);
            assert.deepEqual(cancelled, [".ph", ".scn[data-k] small", ".ph .covs"]);
            cancelled = [];
            stopWallAnimations(wall, false);
            assert.deepEqual(cancelled, [".ph", ".ph img", ".ph .covs"]);
            assert.equal(reads, 2);
        """], check=True)

    def test_album_wall_row_lookup_and_sharp_range(self):
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("沒有 node")
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        js = src[src.index("function wallRowIndex("):src.index("function rowPhotoAt(")]
        subprocess.run([node, "-e", js + """
            const assert = require("node:assert/strict");
            const SCR = {rows:[]}, scrollY = 50000, innerHeight = 100;
            let reads = 0, offset = 0;
            assert.equal(rowAt(0), null);
            SCR.rows = Array.from({length:4096}, (_, i) => ({
                firstElementChild:{dataset:{i:String(i*2)}}, children:[i*2, i*2+1],
                getBoundingClientRect(){
                    reads++;
                    const top = i*100 - scrollY + offset;
                    return {top, bottom:top+90, height:90};
                }
            }));
            assert.deepEqual(rowAt(50000), [50000, 1000]);
            assert.ok(reads <= 14);
            assert.equal(rowAt(-1)[1], 0);
            assert.equal(rowAt(999999)[1], 8190);
            offset = 50;
            assert.deepEqual(rowAt(50000), [49950, 998]);
            const timers = new Set(), seen = [];
            function setTimeout(fn){ timers.add(fn); return fn; }
            function clearTimeout(fn){ timers.delete(fn); }
            function sharp(tile, height){ assert.equal(height, 90); seen.push(tile); }
            scheduleWallSharp(100);
            scheduleWallSharp(120);
            assert.equal(timers.size, 1);
            reads = 0;
            timers.forEach(fn => fn());
            assert.deepEqual(seen, [998,999,1000,1001]);
            assert.ok(reads <= 16);
        """], check=True)

    def test_no_duplicate_top_level_names(self):
        src = ""
        for name in ("icons.js", "app.js", "nav.js", "pin.js", "fly.js"):       # fly.js 用到才載入，但跟 app.js 共用同一組名字
            with open(os.path.join(ROOT, "web", name), encoding="utf-8") as f:
                src += f.read() + "\n"
        names = re.findall(r"^(?:async\s+)?function\s+(\w+)\s*\(", src, re.M)
        names += re.findall(r"^(?:const|let|var)\s+(\w+)\s*=", src, re.M)
        dup = [n for n, c in collections.Counter(names).items() if c > 1]
        self.assertEqual(dup, [], f"重複的名字：{dup}")

    def test_album_hero_waits_for_ready(self):
        """相簿封面：主機還在做小圖時只挑做好的（有 q）；一張都還沒好就挑主機最先做的那張，不隨機挑到還沒做的（封面會黑很久）。"""
        import json
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("沒有 node")
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        fn = lambda n: re.search(r"^function " + n + r"\(.*?^}\n", src, re.M | re.S).group(0)
        wide = lambda i, q: {"i": str(i), "w": 4, "h": 3, "q": "x" if q else ""}
        cases = {
            "some": ([wide(k, k in (7, 9)) for k in range(40)], [0, 0]),   # 40 張只好了 7、9：封面和輪播都只能是這兩張
            "none": ([{"i": "0", "w": 3, "h": 4, "q": ""}] + [wide(k, False) for k in range(1, 40)], [0, 0]),
        }
        js = "const isVid=p=>!!p.vd;" + fn("shuf") + fn("heroCover") + fn("heroPicks") + "let PH,D;const out={};"
        for k, (ph, pr) in cases.items():
            js += f"PH={json.dumps(ph)};D={{prep:{json.dumps(pr)}}};out[{json.dumps(k)}]=[];" \
                  f"for(let n=0;n<50;n++){{const c=heroCover();out[{json.dumps(k)}].push([c.i,heroPicks(c).map(p=>p.i)]);}}"
        js += "console.log(JSON.stringify(out));"
        r = json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout)
        for c, picks in r["some"]:
            self.assertIn(c, ("7", "9"))
            self.assertTrue(set(picks) <= {"7", "9"}, picks)
        self.assertEqual({c for c, _ in r["none"]}, {"1"})       # 第一張橫的（主機排第一個做的）

    def test_album_vnorm_keeps_likes(self):
        """選影片／原況照片要放哪份（vnorm）不能動到愛心數 p.lk（以前同名，照片上的愛心數變成「m0」）。"""
        import json
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("沒有 node")
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        fn = re.search(r"^function vnorm\(.*?^}\n", src, re.M | re.S).group(0)
        js = "const RC={h264:true,hevc:false,hevc10:false};" + fn + \
             "const a={lk:3,lr:'h264',lv:0},b={lk:0,lr:'hevc',lv:0},c={lk:2,rr:'h264',vr:-1};[a,b,c].forEach(vnorm);" \
             "console.log(JSON.stringify([a,b,c].map(p=>[p.lk,p.nk,p.lv,p.vk])));"
        r = json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(r, [[3, "n", 1, "v"], [0, "m", 0, "v"], [2, "m", None, "r"]])

    def test_album_focus_and_faces(self):
        """兩張臉交疊時，對焦點仍有獨立的圖示和開關，跑焦警示不套用到臉。"""
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("沒有 node")
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        from test_album_daysum import i18n
        js = i18n(src) + re.search(r"^const ownGet = .*?$", src, re.M).group(0)
        js += re.search(r"^const gAf = .*?^};", src, re.M | re.S).group(0)
        js += re.search(r"^function focusStats\(.*?^}", src, re.M | re.S).group(0)
        js += """
        const assert = require("assert").strict, isVid = p => p.video;
        let AFMODE = "afon";
        const afp = [.41,.36,.055], fcs = [[.45,.40,.25,.27],[.40,.38,.12,.11]];
        const rows = (x,video=false) => {
          const st = [];
          focusStats({w:4000,h:3000,fm:true,x,video},st);
          return st;
        };
        const [af, faces] = rows({afp,fcs});
        assert.deepEqual(af, rows({afp})[0]);
        assert.deepEqual(faces, rows({fcs})[0]);
        assert(af[0].includes("gl gaf") && !af[0].includes("gl gfc"));
        assert.equal(faces[1], "2 張臉");
        assert(faces[0].includes("gl gfc") && !faces[0].includes('class="gl gaf"'));
        assert.equal(rows({afp,afkind:"subject"})[0][2], "主體區域");
        assert.equal(rows({afp,afps:[afp,afp]})[0][1], "2 點");
        assert(af[3].includes("on miss") && !faces[3].includes("miss"));
        AFMODE = "faceson";
        assert.deepEqual(rows({afp,fcs}).map(r=>r[3].includes('aria-pressed="true"')), [false,true]);
        assert.deepEqual(rows({afp,fcs},true), []);
        assert.deepEqual(rows({fcs:[]}), []);
        """
        subprocess.run([node, "-e", js], check=True)

    def test_album_near_skips_not_ready(self):
        """看大圖的「在這附近拍的」：主機還在做小圖（沒有 q）的不列，不然是破圖、點了只跳「這張還在最佳化」；做完了照常列。"""
        import json
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("沒有 node")
        with open(os.path.join(ROOT, "web", "album.js"), encoding="utf-8") as f:
            src = f.read()
        fn = lambda n: re.search(r"^function " + n + r"\(.*?^}\n", src, re.M | re.S).group(0)
        from test_album_daysum import i18n
        js = i18n(src) + "const I=()=>'',esc=s=>s,src=(p,k)=>'/i/'+p.i+'/'+k;" + re.search(r"^const phOk = .*$", src, re.M).group(0) + fn("gdist") + fn("nearHTML") + \
             "const g=[25.08,121.23],PH=[{i:'a',g,q:'x'},{i:'b',g,q:'x'},{i:'c',g:[25.0801,121.23],q:''}];let D={prep:[1,3]};" \
             "const ids=()=>[...nearHTML(PH[0]).matchAll(/\\/i\\/(\\w)\\//g)].map(m=>m[1]);const out=[ids()];D={};out.push(ids());" \
             "console.log(JSON.stringify(out));"
        r = json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(r, [["b"], ["b", "c"]])

    def test_log_groups_by_day(self):
        """紀錄一天一組，日期放在自己那組裡：黏在上面時會被隔天的頂走。以前全部放同一層，兩個日期疊在一起、舊的從後面露出兩邊。"""
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("沒有 node")
        with open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8") as f:
            src = f.read()
        day = src[src.index("const dayOf = "):src.index("/* 連不上：最後連上的時間")]
        js = day + src[src.index("function timeline("):src.index("/* 每一則前面的表情符號")]
        subprocess.run([node, "-e", js + """
            const assert = require("node:assert/strict");
            const evMany = () => false, evBubble = e => `<div class="ev" data-key="${e.k}">${e.t}</div>`;
            const now = Date.now() / 1000, d = 86400, ev = [now - 3 * d, now - 3 * d + 60, now - d, now].map((t, i) => ({t, k:"a" + i}));
            const h = timeline(ev, true), groups = h.split('<section class="tlday"').slice(1);
            assert.equal(groups.length, 3);
            assert.deepEqual(groups.map(g => (g.match(/class="ev"/g) || []).length), [2, 1, 1]);
            for (const g of groups) { assert.equal((g.match(/class="svc day"/g) || []).length, 1); assert.ok(g.trim().replace(/<\\/div>$/, "").trim().endsWith("</section>")); }
            assert.deepEqual(groups.map(g => /<span>(.*?)<\\/span>/.exec(g)[1]).slice(1), ["昨天", "今天"]);
            // 代號用日期、不用「今天」：過了午夜只換字，那一組不會整組重畫
            const keys = groups.map(g => /data-key="(.*?)"/.exec(g)[1]);
            assert.equal(new Set(keys).size, 3);
            assert.ok(keys.every(k => !/今天|昨天/.test(k)), keys.join());
            assert.ok(groups.every(g => /^[^>]*data-keyed/.test(g)));
            assert.match(timeline([], true), /目前沒有事件/);
        """], check=True)

    def test_traffic_reset_days_agree(self):
        """本月流量同一張卡有兩處寫「幾天後重置」，要一樣（以前下面那行沒算今天，永遠少一天）。"""
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("沒有 node")
        with open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8") as f:
            src = f.read()
        js = src[src.index("function tBar("):src.index("/* 本月流量：點了開流量設定 */")] + src[src.index("function tDays("):src.index("/* 磁碟讀寫、負載與連線")]
        subprocess.run([node, "-e", js + """
            const assert = require("node:assert/strict"), I = () => "", wave = () => "", tier = () => "", size = String, esc = String;
            const days = h => [...h.replace(/<[^>]*>/g, " ").matchAll(/(\\d+)\\s*天/g)].map(m => +m[1]);
            const cyc = (used, left) => ({reset_day: 1, days_left: left, cycle_days: 31, count: "both", daily: Array.from({length: used}, (_, i) => ({d: `12/${i + 1}`, rx: 1, tx: 1}))});
            for (const limit of [0, 1000]) for (const [used, left] of [[25, 7], [31, 1], [2, 30]]) {   // 12/25 → 1/1 還有 7 天；最後一天寫 1 天，不是 0 天
              const t = {...cyc(used, left), limit, pct: 10};
              assert.deepEqual([days(tBar(t)), days(tDays(t))], [[left], [left]]);
            }
        """], check=True)

    def test_balance_keeps_nowrap(self):
        """平均換行只能寫 text-wrap-style：寫 text-wrap 會連「不換行」一起重設，整頁雷達清單的「262 公尺」就斷成「262 公／尺」。"""
        for n in ("style.css", "fly.css"):
            with open(os.path.join(ROOT, "web", n), encoding="utf-8") as f:
                bad = re.findall(r"text-wrap\s*:[^;}]+", re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S))
            self.assertEqual(bad, [], f"{n} 改寫成 text-wrap-style")

    def test_paths_in_text_exist(self):
        """文字裡寫的「設定 → …」「工具 → …」要是現在真的有的地方（設定改成分類後，好幾處還寫舊的位置）。"""
        with open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8") as f:
            app = f.read()
        cats = re.findall(r'\w+:\["([^"]+)"', re.search(r"const SETP = \{(.*?)\};", app).group(1))
        self.assertGreaterEqual(len(cats), 4)
        tools = re.findall(r'\bit\("[a-z]+", "[^"]+", "([^"]+)"', app)
        self.assertIn("每日備份", tools)
        bad = []
        for n in ("web/app.js", "web/fly.js", "web/pin.js", "sentinel.py", "pair.py", "download.py", "guard.py", "backup.py", "notes.py", "album.py", "adblock.py", "fly.py", "cloud.sh", "install.sh", "README.md"):
            with open(os.path.join(ROOT, n), encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    for root, sub in re.findall(r"(設定|工具) → ([^ 」』）)」，。：\"'<]+)", line):
                        if sub not in (cats if root == "設定" else tools):
                            bad.append(f"{n}:{i} {root} → {sub}")
        self.assertEqual(bad, [])

    def test_ios_tap_delegation(self):
        """iPhone 點到不是按鈕的東西（標題列、IP）：document 上的 click 委派收不到，body 下每個區塊要掛一個空的點擊監聽。"""
        for name in ("app.js", "album.js"):
            with open(os.path.join(ROOT, "web", name), encoding="utf-8") as f:
                src = f.read()
            self.assertTrue("_tapOk" in src, f"{name} 少了給 iPhone 的點擊監聽")

    def test_swipe_back_no_layer_per_touch(self):
        """往右滑退回：手指按下時不能先畫上一層（以前每點一下多一層沒拿掉，iPhone 手勢沒反應、安卓一直重畫）。"""
        with open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8") as f:
            src = f.read()
        i = src.index("let NAVSWIPE = 0;")
        j = src.index('addEventListener("touchstart"', i)
        k = src.index("}, {passive:true});", j)
        self.assertFalse("createElement" in src[j:k], "touchstart 裡不能建立底下那一層")
        self.assertTrue(":not(.gone,.under)" in src[j:k], "拖的要是現在這一層，不是底下那層")

    def test_platform_ui(self):
        """只有一套介面（2026-12-03 使用者要求電腦手機一樣）：不准再照裝置分平台寫樣式或程式（螢幕寬度只決定幾欄，滑鼠才有的用 (hover:hover)／(pointer:fine)）；
        確認視窗不能撞到主機卡的 .alert。"""
        js = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
        css = open(os.path.join(ROOT, "web", "style.css"), encoding="utf-8").read()
        for f in sorted(os.listdir(os.path.join(ROOT, "web"))):
            if not f.endswith((".css", ".js", ".html")): continue
            src = re.sub(r"/\*.*?\*/", "", open(os.path.join(ROOT, "web", f), encoding="utf-8").read(), flags=re.S)
            for bad in ("data-plat", "dataset.plat", "vs-plat", "platOf", "PLAT ==", "PLAT !="):
                self.assertNotIn(bad, src, f"{f} 又照裝置分平台了（{bad}）：電腦手機要同一套，差別只能是幾欄")
        self.assertNotIn('data-pref="plat"', js, "設定裡不再有切換介面的選項")
        self.assertNotIn(".dialog.alert", css, "確認視窗用 .dlga（.alert 是主機頁的告警）")
        # 換分頁：只在離開第一個分頁時多記一筆（返回先回「主機」），不能每換一次就多一筆
        nav = open(os.path.join(ROOT, "web", "nav.js"), encoding="utf-8").read()
        i = nav.index("function tabGo(")
        body = nav[i:nav.index("\n}", i)]
        pushes = [line for line in body.splitlines() if "hPush" in line]
        self.assertTrue(pushes)
        for line in pushes:
            self.assertIn("!st.tb", line)


if __name__ == "__main__":
    unittest.main()


class IconSystem(unittest.TestCase):
    """共用圖示系統（web/icons.js）：程式裡用到的名字都要有、線條圖示不填色、同一個圖案不能有兩個名字。"""
    def setUp(self):
        rd = lambda n: open(os.path.join(ROOT, "web", n), encoding="utf-8").read()
        self.ic, self.app, self.alb = rd("icons.js"), rd("app.js"), rd("album.js")
        self.icons = dict(re.findall(r'^\s*"([a-z0-9-]+)": \'(.*?)\',(?:\s*//.*)?$', self.ic, re.M))

    def test_kit_names(self):
        kit = "home servers history settings search plus cloud-drive remote-download backup-archive encrypted-notes ad-block photo-album refresh-sync alert analytics network storage memory cpu user share notification chevron-right arrow-back link upload play pause stop edit delete close check pin folder host-add shield-check dot-online dot-offline".split()
        self.assertEqual([k for k in kit if k not in self.icons], [])

    def test_style(self):
        for k, v in self.icons.items():
            self.assertNotIn("fill=", v, f"{k} 不能填色（設計規範：線條圖示）")
            self.assertNotIn("stroke-width", v, f"{k} 線條粗細一律 2px，不要自己改")
        dup = [k for k, n in collections.Counter(self.icons.values()).items() if n > 1]
        self.assertEqual(dup, [], "同一個圖案出現兩個名字")

    def test_names_used_exist(self):
        pm = self.app[self.app.index("const PMAP = {"):self.app.index("const P = Object")]
        miss = [v for v in re.findall(r':"([a-z0-9-]+)"', pm) if v not in self.icons]
        miss += [v for v in re.findall(r'ICONS\["([a-z0-9-]+)"\]', self.app + self.alb) if v not in self.icons]
        miss += [v for v in re.findall(r'ICONS\.([a-z0-9]+)', self.app + self.alb) if v not in self.icons]
        self.assertEqual(miss, [], "用到了圖示系統裡沒有的名字")

    def test_icon_baseline(self):
        """圖示系統已驗收：每個圖示的線條要跟 tools/icon-baseline.json 一樣（改、刪、加都要使用者同意後重建快照）"""
        import importlib.util
        spec = importlib.util.spec_from_file_location("icon_guard", os.path.join(ROOT, "tools", "icon_guard.py"))
        g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
        n, diff = g.verify()
        self.assertGreater(n, 90)
        self.assertEqual(diff, {}, "圖示跟快照不一樣（python3 tools/icon_guard.py verify 看是哪幾個）")
