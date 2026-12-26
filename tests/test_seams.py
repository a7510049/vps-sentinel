"""接縫和對齊線（2026-12-25 使用者：「很多這種接縫處很難看…還有不正常的對齊線」）
電腦版左右兩欄的標題列、直線、第一張卡要接得起來；視窗裡一張卡片只有一條內邊線。
畫面上真的量的在 tools/layout_audit.js（每一頁、每個視窗）和 tools/ui_e2e.js（D01 兩欄的標題列、U07 瀏覽器列）；這裡擋的是會讓它們又分開的寫法。"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rd(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


CSS = re.sub(r"/\*.*?\*/", "", rd("web/style.css"), flags=re.S)
JS = rd("web/app.js")


def rules(sel):
    """選擇器（可以是逗號分開的其中一個）剛好等於 sel 的每一條規則，照先後合成一份：{屬性: 值}"""
    got = {}
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", CSS):
        if sel in [x.strip() for x in re.split(r",(?![^()]*\))", m.group(1))]:
            for d in m.group(2).split(";"):
                k, _, v = d.partition(":")
                if v:
                    got[k.strip()] = v.strip()
    return got


def fn(name):
    """app.js 裡這個函式的內容（到下一個頂層的 } 為止）"""
    m = re.search(r"^(?:async )?function " + re.escape(name) + r"\(.*?^\}", JS, re.S | re.M)
    return m.group(0) if m else ""


class Frame(unittest.TestCase):
    """電腦版的骨架：側欄、左欄、右欄"""

    def test_same_header(self):
        """「哨站」跟其他頁用同一種標題列（以前底色、字級都自己一套，跟右邊的「主機」接不起來）"""
        self.assertRegex(fn("homeScreen"), r'desk \? topbar\(\{lead:"", title:"哨站", cls:"pagebar"\}\)')
        own = [s for s in re.findall(r"([^{}]+)\{", CSS) if ".side" in s and (".hhd" in s or ".hbr" in s)]
        self.assertEqual(own, [], "電腦版不另外寫一套「哨站」的標題列")

    def test_solid_header_on_wide(self):
        """電腦版的標題列一律實色（內容不會從底下經過）：一邊玻璃、一邊實色，深色時兩邊顏色不一樣"""
        glass = [s.strip() for s in re.findall(r"([^{}]+)\{[^{}]*backdrop-filter", CSS) if ".tbar" in s]
        self.assertTrue(glass, "手機的毛玻璃標題列不見了")
        self.assertEqual([s for s in glass if re.search(r"\.pcol|\.dcol|\.dash\.d", s)], [])

    def test_lines_go_through(self):
        """側欄、左欄右邊的直線從最上面畫到最下面：左邊的一欄疊在右邊那欄上面，標題列才不會蓋掉它"""
        z = [rules(s).get("z-index") for s in (".sbar", ".app2 .pcol", ".app2 .dcol")]
        self.assertNotIn(None, z, f"三個都要自己一層（右欄沒寫的話，標題列的 2 會跑到外面跟左欄比）：{z}")
        self.assertTrue(int(z[0]) > int(z[1]) > int(z[2]), z)

    def test_page_colour(self):
        """左欄的頁面底色跟右欄、手機一樣（以前「紀錄」左欄整塊白，白色泡泡看不出來）"""
        self.assertEqual(rules(".app2 .pcol").get("background"), "var(--bg)")
        self.assertNotEqual(rules(".pcol>.scr").get("background"), "var(--s1)")

    def test_one_head_right(self):
        """右欄只有一排標題：電腦版不再另外放一排「全部主機」，全部收起、新增主機在標題列右邊（功能都還在）"""
        pane = fn("hostsPane")
        for need in ("data-expall", "data-addhost"):
            self.assertIn(need, pane + fn("expAllBtn"), f"標題列少了 {need}")
        self.assertRegex(fn("hostCards"), r"DESK\.matches \? \"\"")

    def test_head_icons_on_card_edge(self):
        """標題列的 ←、＋、篩選：看得到的筆畫跟下面卡片的左右邊（16）同一條線，點的範圍還是 44（以前在 21，差 5px）"""
        ic, bar = rules(":root .tbar .iconbtn"), rules(":root .tbar")
        w, svg = float(ic["width"][:-2]), float(rules(".iconbtn svg")["width"][:-2])
        self.assertGreaterEqual(min(w, float(ic["height"][:-2])), 44)
        for side in ("left", "right"):
            box = float(bar[f"padding-{side}"][:-2]) + (w - svg) / 2
            for ink in (2.5, 3.3):   # 篩選、返回和加號的筆畫在 20 大小的圖示裡各往內縮多少
                self.assertLessEqual(abs(box + ink - 16), 1, f"{side}：{box + ink}")

    def test_one_line_under_head(self):
        """標題、篩選、置頂狀況是同一塊白底，只有最下面一條線（以前三條平行線）"""
        self.assertRegex(CSS, r"\.tbar\.pagebar:has\(\+\.fchipbar\)\{box-shadow:none\}")
        self.assertRegex(CSS, r"\.fchipbar:has\(\+\.pinb\)\{box-shadow:none\}")
        line = {rules(s).get("box-shadow") for s in (":root .tbar.pagebar", ".fchipbar", ".pinb")}
        self.assertEqual(line, {"0 var(--hair) 0 var(--line)"}, "三種底線要用同一種畫法，粗細、顏色才一樣")

    def test_side_by_side_charts_same_height(self):
        """並排的兩張圖一樣高：樣式寫的高度要跟 app.js 處理器那張一樣（以前網路那張矮 40，底線對不上；畫面 ui_e2e 的 D02 量）"""
        h = re.search(r'name:"記憶體"\}\], \{max:100, .*?h: ph \? \d+ : (\d+)\}', JS).group(1)
        self.assertTrue(f'[data-key="cp"]+[data-key="np"] :is(.chart,.wait){{height:{h}px!important}}' in CSS, h)


class Rows(unittest.TestCase):
    def test_issue_chips_on_card_edge(self):
        """主機多時才有的狀況膠囊：左邊跟下面的主機卡同一條線、離第一張卡 12（以前手機多凸出 4、電腦往內縮 12，手機還快貼到卡片）"""
        self.assertEqual(rules(".lfcs").get("padding"), "0 16px 12px")
        self.assertEqual(rules(".mwrap>.lfcs").get("padding"), "0", "右欄外面已經留了 16，跟卡片的 12 也由那一欄留")
        self.assertEqual(rules(".mwrap").get("gap"), "12px")


def sides(sel):
    """左右內距（px）"""
    v = rules(sel).get("padding", "").split()
    v = v * 4 if len(v) == 1 else v * 2 if len(v) == 2 else v + [v[1]] if len(v) == 3 else v
    return (v[3], v[1])


class Dialogs(unittest.TestCase):
    """視窗裡只有兩條直線：卡片的邊、卡片裡 16 的內容（以前 4、8、10、14 都有，差一點點沒對齊）"""
    def test_inner_line(self):
        for sel in (".tcard", ".pkrow", ".dlrow", ".dlopt", ".dlbar", ".dlyth", ".almhero2", ".almnew", ".almsec", ".abtop>div", ".codebox"):
            self.assertEqual(sides(sel), ("16px", "16px"), sel)
        self.assertEqual(rules(".secd .lbl").get("margin").split()[1], "16px", "段落標題跟卡片裡的字同一條線")
        for sel in (".ntrow", ".bkcp", ".bkkeybox", ".bkcmdbox", ".almurl", ".abd .abst .codebox"):
            self.assertEqual(sides(sel), ("12px", "12px"), sel + "（卡片裡的小框）")

        self.assertEqual(rules(".tog").get("margin"), "12px 0", "開關的右邊貼齊那條線（以前往內縮 2）")

    def test_separators_stop_at_content(self):
        """分隔線從字開始、停在內容的右邊，不衝到卡片的邊；開頭有圖示才往右讓"""
        for sel in (".group:not(.pane)>*+*::before", ".pkrow+.pkrow::before", ".dlrow+.dlrow::before", ".abtop>div+div::before"):
            self.assertEqual(rules(sel).get("right"), "16px", sel)
        self.assertEqual(rules(".pkrow+.pkrow::before").get("left"), "var(--dx)")
        self.assertEqual([rules(x).get("--dx") for x in (".pkrow", ".pkrow:has(>svg:first-child)", ".pkrow:has(>.dvi:first-child)", ".almtk .pkrow")], ["16px", "48px", "68px", "72px"])

    def test_close_on_title_line(self):
        """× 跟標題同一條中線、筆畫跟內容的右上角對齊（以前工具視窗的 × 比標題高 14）"""
        x = rules(".dialog .dx")
        self.assertEqual(x.get("top"), "calc(var(--dpy) + var(--dxc,6px) - var(--dxs)/2)")
        self.assertEqual(x.get("right"), "calc(var(--dpx) + 6px - var(--dxs)/2)")
        self.assertEqual(rules(".dialog.tdlg").get("--dxc"), "22px")
        self.assertEqual(rules(".thead").get("min-height"), "44px", "標題那排的一半就是 22")

    def test_phone_card_not_padded_twice(self):
        """手機的「影音網站登入資料」：卡片自己不留白，由裡面那一列留（以前手機兩層都留，往內縮了 28）"""
        self.assertIn(".tcard.dlyt{padding:0;", CSS)
        self.assertGreater(CSS.index(".tcard.dlyt{padding:0;"), CSS.index(".tdlg .tcard{padding:12px 16px"), "要寫在手機那條後面才蓋得過")

    def test_field_and_button_same_height(self):
        """輸入框旁邊的按鈕跟它一樣高（以前 44 配 36、42 配 36，一高一低）"""
        self.assertEqual(rules(":is(.dlnew,.almin,.abadd,.bknew)>.field").get("height"), "44px")
        self.assertEqual(rules(":is(.dlnew,.almin,.abadd,.bknew)>.field~.ubtn").get("--h"), "44px")

    def test_album_settings_one_layer(self):
        """單本相簿的設定：一區一張卡片，中間細線分開，不再一張灰卡裡疊好幾張白卡"""
        self.assertNotIn("background", rules(".almrw"))
        self.assertIn("var(--hair)", CSS[CSS.index(".almrw+.almrw::before"):][:160])


class Guard(unittest.TestCase):
    """視窗也要每次量：tools/layout_audit.js 以前只量頁面，視窗歪了沒有人發現"""
    def test_dialogs_measured(self):
        import json
        r = next((x for x in json.loads(rd("tools/layout_audit.json"))["routes"] if x["name"] == "dialogs"), None)
        self.assertTrue(r, "量測清單少了視窗")
        self.assertLessEqual({"遠端下載", "相簿分享", "一本相簿", "一本相簿的互動", "新增主機", "Telegram", "登入的裝置", "安全檢查", "編輯主機", "流量", "每日備份", "要顯示的內容"}, {n for n, _ in r["dialogs"]})
        self.assertNotIn("only", r, "每一種寬度都要量")
        js = rd("tools/layout_audit.js")
        self.assertRegex(js, r"for \(const \[dn, st\] of route\.dialogs \|\| \[\]\)")
        self.assertRegex(js, r"p\.evaluate\(iron, \{tol, near: IRON\.near_px, vnear: IRON\.v_near_px, root: DLG\}\)")


class Flights(unittest.TestCase):
    """機場起降（樣式在 web/fly.css）"""
    FLY = re.sub(r"/\*.*?\*/", "", rd("web/fly.css"), flags=re.S)
    PHONE = FLY[FLY.index("@media (max-width:1279px){\n  .board{display:flex"):]   # 手機、平板：每班兩行

    def test_row_lines_straight(self):
        """手機每一班中間那條線是直的：以前畫在圓角的陰影上，兩頭往上彎，像沒畫完的卡片；線在兩班正中間"""
        row = re.search(r"\n  \.fr\{([^}]*)\}", self.PHONE).group(1)
        self.assertNotIn("box-shadow", row)
        self.assertIn("linear-gradient(var(--div) 0 0) 50% 0/calc(100% - 16px) 1px no-repeat", row)
        self.assertIn("padding:16px 8px 16px", row)
        self.assertIn(".frows{display:flex;flex-direction:column;gap:0}", self.PHONE)
        self.assertIn(".fr:is(:first-child,.gh,.sel+.fr):not(.sel){background:none}", self.PHONE)

    def test_lines_up(self):
        """「接下來」「14 點 13 班」跟卡片邊同一條線；「剛到 5 班」「再看 12 班」跟每一列的標誌、狀態同一條線；塔台面板裡每一塊同一條線（實際畫面由 tools/ui_e2e.js 的 B02 量）"""
        self.assertNotIn("padding", re.search(r"\.fhrh\{([^}]*)\}", self.FLY).group(1))
        self.assertIn("padding:9px 10px", re.search(r"\n\.fr\{([^}]*)\}", self.FLY).group(1))
        self.assertIn("margin:4px 10px 6px", re.search(r"\.fdone\{([^}]*)\}", self.FLY).group(1), "「剛到 5 班」跟下面的標誌同一條線（列的左右內距是 10）")
        self.assertIn(".fdone{margin:4px 8px 6px}", self.PHONE)
        self.assertIn(".radar>:not(.rbox){padding:0 16px}", self.FLY)
        self.assertNotIn("box-shadow", re.search(r"\.rleg i\{([^}]*)\}", self.FLY).group(1), "圓點外面多一圈會凸出去")


class Album(unittest.TestCase):
    """相簿朋友頁（樣式在 web/album.css）"""
    ALB = re.sub(r"/\*.*?\*/", "", rd("web/album.css"), flags=re.S)

    def test_guest_book_one_line(self):
        """留言簿：標題、留言、輸入框同一條左邊（以前手機是 18、25、16 三條）"""
        self.assertIn("margin:0 0 12px", re.search(r"\.mh\{([^}]*)\}", self.ALB).group(1))
        self.assertRegex(self.ALB, r"@media \(max-width:599px\)\{\.gbl\{grid-template-columns:minmax\(0,1fr\)\}\}")

    def test_scene_titles(self):
        """每個時段的小標題（圓點、右邊的張數）跟照片同一條邊（以前兩邊各縮 2）"""
        self.assertIn("margin:18px 0 10px", re.search(r"\.scn\{([^}]*)\}", self.ALB).group(1))

    def test_city_cards(self):
        """旅程地圖的城市卡片：國旗、地名、日期跟照片同一條左邊（以前內縮 4）"""
        self.assertRegex(self.ALB, r"\.ctt\{[^}]*padding:0[;}]")


class Scrolled(unittest.TestCase):
    def test_open_host_row(self):
        """展開的主機卡往下捲，名字列停在上面：外圈圓角外面也要補滿底色，底下的卡片才會齊齊切成一條直線（以前左右各剩一個尖角）"""
        row, fill = rules(":root .clist .hbx.open>.crow.hrw"), rules(":root .clist .hbx.open>.crow.hrw::after")
        self.assertEqual((row.get("top"), row.get("box-shadow"), row.get("overflow")), ("8px", "0 0 0 8px var(--bg)", "visible"))
        self.assertEqual((fill.get("inset"), fill.get("pointer-events"), fill.get("--c")), ("-8px 0", "none", "linear-gradient(var(--bg) 0 0)"))
        self.assertEqual(fill.get("background", "").count("/3px 11px"), 4, "四個角都要補")


class BrowserBar(unittest.TestCase):
    """手機瀏覽器最上面那條的顏色：以前固定用卡片的顏色，主機頁、機場起降的頂端是灰底，交界看得到一條（雷達是深藍地圖上面一條白的）"""

    def test_follows_page(self):
        body = fn("barTint")
        self.assertRegex(body, r'querySelector\("#frad"\) \|\| document\.querySelector\("#fly"\) \|\| document\.querySelector\("#app \.scr:not\(\.gone,\.under\)>\.tbar"\)')
        self.assertIn("if (k === BARK) return;", body, "同一頁不用每 5 秒重算")
        self.assertIn("barTint()", fn("render"))
        self.assertIn("barTint()", fn("applyPrefs"))
        fly = rd("web/fly.js")
        for name in ("flyOpen", "flyShut", "fradOpen", "fradShut", "shareGone"):
            m = re.search(r"^function " + name + r"\(.*?^\}", fly, re.S | re.M)
            self.assertIn("barTint()", m.group(0), name)

    def test_first_moment(self):
        """網頁剛打開、程式還沒跑：深色、淺色各先寫死跟底色一樣的顏色（以前一律深灰，淺色模式會先閃一條深的）"""
        import test_colors as c
        html = rd("web/index.html")
        first = {"dark": re.search(r'<meta name="theme-color" content="(#\w{6})">', html).group(1),
                 "light": re.search(r"if \(!dark\) document\.querySelector\('meta\[name=\"theme-color\"\]'\)\.content = \"(#\w{6})\"", html).group(1)}
        for mode, got in first.items():
            env = {**c.ROOT, **c.TONES["soft"], **c.ACCENTS["blue"], **c.MODES[mode]}
            want = [round(255 * (12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055)) for v in c.color_of("bg", env, env)]
            have = [int(got[i:i + 2], 16) for i in (1, 3, 5)]
            self.assertLessEqual(max(abs(a - b) for a, b in zip(want, have)), 1, f"{mode} {got} {want}")


class SharedNames(unittest.TestCase):
    def test_header_class_only_for_header(self):
        """標題列的 .tbar 只給標題列用：流量條以前也叫 .tbar，被撐成 56 高、月底的斜線飄在上面、今天那條線貫穿整張卡"""
        used = re.findall(r"<(\w+) class=\"tbar", JS)
        self.assertTrue(used)
        self.assertEqual(set(used), {"header"}, used)


if __name__ == "__main__":
    unittest.main()
