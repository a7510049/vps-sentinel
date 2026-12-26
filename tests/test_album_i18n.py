"""相簿的多國語言（web/album.js 的 TX()、web/i18n/album-<語言>.json）：
album.js 裡每一句中文都要在語言檔裡有翻譯（不然換成英文時會冒出中文），主機傳給朋友看的訊息也是；
語言檔要讀得進來、{n} 這種要對得上、新檔案要在版本指紋和安裝清單裡。只用 Python 內建模組。"""
import json
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CJK = re.compile(r"[\u3040-\u30fa\u4e00-\u9fff\uac00-\ud7af]")

# 不用翻的中文字串（每一條寫原因）
ALLOW = {
    "繁體中文": "語言清單裡各語言用自己的文字寫",
    "简体中文": "語言清單裡各語言用自己的文字寫",
    "日本語": "語言清單裡各語言用自己的文字寫",
    "한국어": "語言清單裡各語言用自己的文字寫",
    "日一二三四五六": "只在繁體中文的日期用（其他語言用 Intl）",
    "清晨早上中午下午傍晚晚上深夜": "搜尋用的內部字表",
    "市": "比對地名用（地名先維持中文）",
    '.sqg[data-sg="顏色"]': "搜尋分組的內部代號",
    '.sqg[data-sg="種類"],.sqg[data-sg="器材"]': "搜尋分組的內部代號",
    "年": "只在繁體中文的日期用",
    "上午": "只在繁體中文的時間用",
    "剛剛": "只在繁體中文的「幾分鐘前」用",
    " 秒": "把「秒」換成 s 的比對字",
    # 主人「看過的設備」才看得到的瀏覽器名稱（朋友看不到）
    "微信": "", "抖音／TikTok": "", "三星瀏覽器": "", "華為瀏覽器": "", "小米瀏覽器": "",
    "OPPO 瀏覽器": "", "vivo 瀏覽器": "", "UC 瀏覽器": "", "QQ 瀏覽器": "",
}
# 樣板字串裡直接寫的中文：只准是繁體中文專用的日期寫法（其他語言走 Intl）
ALLOW_TPL = {"年", "月", "日", "日－", "月－", "日 週", "至", "星期", " 週", "第", "天 第 ", " 天",
             " 分鐘前", " 小時前", " 天前", "已於 ", " 月 ", " 日到期"}


def tokens(src):
    """找出 JS 的字串、樣板字串文字段（不含註解、正規表示式）：[(種類, 文字)]"""
    i, n, out, stack, last, word = 0, len(src), [], [], "", ""
    while i < n:
        c = src[i]
        if c in " \t\r\n":
            i += 1
            continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if src.startswith("/*", i):
            i = src.find("*/", i + 2) + 2
            continue
        if c in "\"'":
            j = i + 1
            while src[j] != c:
                j += 2 if src[j] == "\\" else 1
            out.append(("str", src[i + 1:j]))
            i, last, word = j + 1, '"', ""
            continue
        if c == "`" or (c == "}" and stack and stack[-1] == 0):
            if c == "}":
                stack.pop()
            j, buf = i + 1, []
            while True:
                ch = src[j]
                if ch == "\\":
                    buf.append(src[j:j + 2])
                    j += 2
                    continue
                if ch == "`":
                    out.append(("tpl", "".join(buf)))
                    i, last = j + 1, '"'
                    break
                if src.startswith("${", j):
                    out.append(("tpl", "".join(buf)))
                    stack.append(0)
                    i, last = j + 2, "("
                    break
                buf.append(ch)
                j += 1
            word = ""
            continue
        if c == "{" and stack:
            stack[-1] += 1
        if c == "}" and stack:
            stack[-1] -= 1
        if c == "/" and (last in "(,=:[!&|?{};+-*%<>~^" or word in ("return", "typeof", "case")):
            j, cls = i + 1, False
            while True:
                ch = src[j]
                if ch == "\\":
                    j += 2
                    continue
                if ch == "[":
                    cls = True
                elif ch == "]":
                    cls = False
                elif ch == "/" and not cls:
                    break
                j += 1
            j += 1
            while j < n and src[j].isalpha():
                j += 1
            i, last, word = j, '"', ""
            continue
        m = re.match(r"[A-Za-z_$][\w$]*", src[i:i + 40])
        if m:
            word, last = m.group(), "a"
            i += len(word)
            continue
        if c.isdigit():
            i += len(re.match(r"[\d.eExXa-fA-F_]+", src[i:i + 40]).group())
            last, word = "a", ""
            continue
        last, word = c, ""
        i += 1
    return out


def langs():
    d = os.path.join(ROOT, "web", "i18n")
    return {f[6:-5]: os.path.join(d, f) for f in sorted(os.listdir(d)) if f.startswith("album-") and f.endswith(".json")}


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class AlbumI18n(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = read("web", "album.js")
        cls.tok = tokens(cls.src)

    def test_files_listed(self):
        """語言檔要在版本指紋、安裝清單、主機送檔的表裡（不然更新判斷錯、主機上缺檔）"""
        sen, ins, alb = read("sentinel.py"), read("install.sh"), read("album.py")
        self.assertIn("web/i18n/album-*.json", ins)
        for l in langs():
            self.assertIn(f'"web/i18n/album-{l}.json"', sen, l)
            self.assertIn(f'"{l}"', re.search(r"ALB_LANGS = .*", alb).group(0), l)
            self.assertIn(f'["{l}"', self.src, f"LANGS 少了 {l}")
        self.assertRegex(self.src, r'globe:ICONS\["globe"\]', "換語言的地球圖示要在相簿的圖示表 P 裡（不然畫出空白）")

    def test_json_shape(self):
        """值是字串，或照數量分的 {one, other}；{n} 這種原文有的，翻譯也要有"""
        for l, p in langs().items():
            for k, v in load(p).items():
                vs = list(v.values()) if isinstance(v, dict) else [v]
                if isinstance(v, dict):
                    self.assertIn("other", v, f"{l}：{k}")
                want = set(re.findall(r"\{(?:\w+|#)\}", k))
                for s in vs:
                    self.assertIsInstance(s, str, f"{l}：{k}")
                    if s:                                       # 空字串是故意不寫（例如英文不用量詞「張」）
                        self.assertEqual(set(re.findall(r"\{(?:\w+|#)\}", s)), want, f"{l}：{k} → {s}")

    def test_every_string_translated(self):
        """album.js 裡每一句中文都要在每個語言檔裡（新增畫面文字時記得加翻譯）"""
        keys = sorted({t for k, t in self.tok if k == "str" and CJK.search(t) and t not in ALLOW})
        self.assertGreater(len(keys), 300)
        for l, p in langs().items():
            tr = load(p)
            miss = [k for k in keys if k not in tr]
            self.assertEqual(miss, [], f"{l} 少了這些翻譯")

    def test_allow_not_shown(self):
        """不用翻的字不能拿去 TX() 顯示：以前「相簿」當字型樣字放進 ALLOW，朋友分頁那排的「相簿」也跟著沒翻（2026-12-19 使用者回報）"""
        bad = [k for k in ALLOW if re.search(r"\bTX\(\s*" + re.escape(json.dumps(k, ensure_ascii=False)), self.src)]
        self.assertEqual(bad, [], "這些字在畫面上會顯示，要從 ALLOW 拿掉、加進每個語言檔")

    def test_same_keys(self):
        """每個語言檔的句子都一樣多（新增翻譯時每種語言都要加）"""
        ls = langs()
        base = set(load(ls["en"]))
        for l, p in ls.items():
            got = set(load(p))
            self.assertEqual((sorted(base - got), sorted(got - base)), ([], []), f"{l} 跟英文對不上（少的、多的）")

    def test_simplified_has_no_traditional(self):
        """簡體語言檔裡不能留繁體字（照 data/s2t.tsv：只當繁體用、簡體另有寫法的字）"""
        simp, trad = set(), set()
        with open(os.path.join(ROOT, "data", "s2t.tsv"), encoding="utf-8") as f:
            for ln in f:
                c = ln.rstrip("\n").split("\t")
                if ln.startswith("#") or len(c) < 2 or len(c[0]) != 1 or len(c[1]) != 1 or c[0] == c[1] or c[2:3] == ["j"]:
                    continue
                simp.add(c[0])
                trad.add(c[1])
        only = (trad - simp) | set("沖紮緻繫捲")             # 一個簡體對到好幾個繁體、表裡只留了別的字的（冲→衝、扎→紮、致→緻、系→繫、卷→捲）
        bad = {}
        for k, v in load(langs()["zh-Hans"]).items():
            for s in (v.values() if isinstance(v, dict) else [v]):
                hit = sorted({ch for ch in s if ch in only})
                if hit:
                    bad[k] = "".join(hit)
        self.assertEqual(bad, {})

    def test_no_other_language(self):
        """每個語言的畫面不出現別的語言的字（2026-12-17 使用者要求）：韓文、泰文、越南文不能有漢字、假名；日文不能有韓文、泰文；
        日文、韓文、泰文裡的英文字只能是單位、相機代號、品牌名（越南文本來就用拉丁字母，靠人工看）"""
        script = {"ja": r"[\uac00-\ud7af\u0e00-\u0e7f]", "ko": r"[\u3040-\u30ff\u4e00-\u9fff\u0e00-\u0e7f]",
                  "th": r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]", "vi": r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af\u0e00-\u0e7f]"}
        ok = {"km", "m", "cm", "mm", "MB", "UTC", "HDR", "LV", "AE", "AF", "AF-S", "AF-C", "AF-F", "MF", "ND", "GND", "NR", "K",
              "R", "G", "B", "C", "Y", "Ye", "D", "D-", "D-Lighting", "iD", "i.", "L.", "Ex", "F1", "F1a", "F1c", "F3", "FOV",
              "PROVIA", "Velvia", "ASTIA", "ETERNA", "ACROS", "Mavic", "Safari", "Chrome"}
        for l, rx in script.items():
            bad = {}
            for k, v in load(langs()[l]).items():
                for t in (v.values() if isinstance(v, dict) else [v]):
                    t = re.sub(r"\{(?:\w+|#)\}", "", t)
                    hit = re.findall(rx, t) + ([] if l == "vi" else [w for w in re.findall(r"[A-Za-z][A-Za-z0-9.\-]*", t) if w not in ok])
                    if hit:
                        bad[k] = "".join(hit)
            self.assertEqual(bad, {}, l)

    def test_no_chinese_style_wording(self):
        """2026-12-17 查過的中式外語不能再出現：「足跡」直翻、「標準版」直翻、泰文「上限」寫成到期（ครบกำหนด）、越南文「…等 N 國」寫成斷掉的 và khác、
        「收回」直翻成取消、「有點忙」直翻、「說點什麼」直翻"""
        trap = {"en": ["Footprint", "standard version", "A bit busy", "beyond a standard screen"],
                "ja": ["足跡", "標準版", "取り消され", "画面の範囲", "何か書く"],
                "ko": ["발자취", "표준 버전", "취소되었", "조금 바쁩니다", "화면 범위"],
                "th": ["ครบกำหนด", "ถูกยกเลิก", "พูดอะไรสักหน่อย", "เกินขอบเขตของหน้าจอ"],
                "vi": ["và khác", "bản tiêu chuẩn", "Nói gì đó", "vượt quá màn hình", "nằm trong màn hình", "thu nhỏ nhỏ hơn", "thu nhỏ lớn hơn"]}
        for l, words in trap.items():
            d = load(langs()[l])
            bad = {k: w for k, v in d.items() for t in (v.values() if isinstance(v, dict) else [v]) for w in words if w.lower() in t.lower()}
            self.assertEqual(bad, {}, l)
        self.assertEqual(load(langs()["th"])["{n} 放的"], "เพิ่มโดย {n}")   # 泰文照「由誰新增」的字序，不照中文「誰放的」

    def test_meaning(self):
        """2026-12-25 逐句對過的錯，不能再出現：愛心「等 {n} 人」的 n 是總人數（以前其他語言寫成「另外 {n} 人」）、「等 {n} 地」在其他語言算的是國家、
        「連線已過期」不是連結過期、韓文「走了」不能寫成「步」、泰文白平衡的陰影不是室內、越南文的外觀不是操作介面"""
        d = {l: load(p) for l, p in langs().items()}
        self.assertEqual({l: t[" 等 {n} 人"] for l, t in d.items()}, {
            "en": " & others ({n})", "zh-Hans": " 等 {n} 人", "ja": " など {n} 人", "ko": " 등 {n}명", "th": " รวม {n} คน", "vi": ", tổng {n} người"})
        self.assertIn("countries", d["en"][" 等 {n} 地"])
        self.assertNotIn("链接", d["zh-Hans"]["連線已過期，請重新開啟相簿再試一次"])
        self.assertNotIn("걸음", d["ko"]["走了 {n} 公里"])
        self.assertNotIn("ในร่ม", d["th"]["白平衡刻度｜陰影"] + d["th"]["接近陰影"])
        self.assertNotIn("Giao diện", d["vi"]["創意外觀"])

    def test_simplified_wording(self):
        """簡體用大陸的說法：文件夹、管理员、发送、橙色、竖、渐变、B 门（不是字轉過去就好）"""
        trap = ["数据夹", "庞克", "B 快门", "管理者", "放行", "送出", "橘", "渐层", "清掉", "影棚人像 加强"]
        bad = {k: w for k, v in load(langs()["zh-Hans"]).items() for w in trap if w in v}
        self.assertEqual(bad, {})

    def test_camera_names(self):
        """相機設定照各家說明書的叫法（OM／Olympus、Ricoh、Sigma、Canon、Sony、Nikon 的線上說明書；來源寫在 docs/功能/相簿分享.md）"""
        d = {l: load(p) for l, p in langs().items()}
        for l, t in d.items():
            self.assertNotEqual(t["影像控制"], t["優化校準"], f"{l}：Ricoh 的影像控制不是 Nikon 的優化校準")
            self.assertNotIn(t["拍立得底片"].split(" ")[0], ("Live", "实时胶片", "ライブフィルム", "라이브", "ไลฟ์ฟิล์ม"), f"{l}：Instant Film 是拍立得底片，不是即時")
        want = {"en": {"豔麗": "Radiant", "紮實": "Solid", "粗顆粒": "Grainy", "柔光": "Light Tone", "線條": "Key Line", "粉藍": "Powder Blue"},
                "ja": {"拍立得底片": "ネオノスタルジー", "柔焦": "ファンタジックフォーカス", "淡雅色彩": "デイドリーム", "針孔": "トイフォト", "線條": "リーニュクレール",
                       "細緻": "ディテール重視", "負片": "ネガフィルム調", "高反差黑白": "ハイコントラスト白黒", "粉藍": "パウダーブルー"},
                "ko": {"拍立得底片": "인스턴트 필름", "動態範圍優化": "D레인지 최적화", "點測光": "스팟 측광", "柔光": "라이트 톤"},
                "th": {"拍立得底片": "ฟิล์มอินสแตนท์", "細緻": "เน้นรายละเอียด", "線條": "คีย์ไลน์"},
                "vi": {"細緻": "Chi tiết nhỏ", "評價測光": "Toàn khung"},
                "zh-Hans": {"拍立得底片": "一次成像照片", "忠實": "可靠设置", "細緻": "精致细节", "像素偏移高解析": "像素转换多重拍摄"}}
        for l, w in want.items():
            self.assertEqual({k: d[l][k] for k in w}, w, l)

    def test_info_cells(self):
        """照片資訊的小格子：值不重複寫下面的標籤（「測光」那格寫「Điểm」，不寫「Đo sáng điểm」），
        對焦點那格是按鈕、寫動作（以前寫成「已標出的位置」），中文以外可以寫兩行、不截成「Aperture…」（2026-12-25）"""
        d = {l: load(p) for l, p in langs().items()}
        for l in ("en", "th", "vi"):                                       # 日、韓、簡中的「評価測光」是相機選單上的一個詞，不拆
            for k in ("平均測光", "中央重點測光", "點測光", "多點測光", "評價測光", "局部測光"):
                self.assertNotIn(d[l]["測光"].lower(), d[l][k].lower(), f"{l}：{k}")
        self.assertEqual({l: t["標出位置"] for l, t in d.items()},
                         {"en": "Show on photo", "zh-Hans": "标出位置", "ja": "位置を表示", "ko": "위치 표시", "th": "แสดงตำแหน่ง", "vi": "Hiện vị trí"})
        for l, t in d.items():                                              # 選照片時下面那一列：字跟旁邊的按鈕擠在一排，太長會疊在一起（390 寬量過）
            self.assertLessEqual(len(t["點照片來選"]), 13, l)
            self.assertLessEqual(len(t["全選"]), 12, l)
            self.assertLessEqual(len(t["取消全選"]), 9, l)
        self.assertRegex(read("web", "album.css"), r":root:not\(:lang\(zh\)\) \.iset b\{[^}]*white-space:normal")

    def test_countries_once(self):
        """統計頁：其他語言的城市就是國家，「地區 2」「國家 2」同一個數字不寫兩次，只留國家那格（2026-12-25）"""
        fn = re.search(r"^function stats\(\)\{.*?\n\}\n", self.src, re.M | re.S).group(0)
        cells = re.search(r"const it = (\[.*?\])\.filter", fn, re.S).group(1)
        js = ('const PS = [1, 2, 3], v = 0, D = {loc:1}, days = new Set([1]), cc = new Set([1, 2]), ct = new Set([1, 2]), pl = new Set([1, 2, 3]), out = {};'
              f'for (const LANG of ["zh-Hant", "zh-Hans", "en", "th"]) {{ const many = true, fo = {re.search(r"fo = ([^;]*);", fn).group(1)};'
              f' out[LANG] = {cells}.filter(x => x[0] > 0).map(x => x[1]); }} console.log(JSON.stringify(out));')
        if not shutil.which("node"):
            self.skipTest("沒有 node")
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        zh, fo = ["照片", "天數", "地區", "城市"], ["照片", "天數", "城市"]
        self.assertEqual(json.loads(r.stdout), {"zh-Hant": zh, "zh-Hans": zh, "en": fo, "th": fo})

    def test_line_breaks(self):
        """換行（2026-12-18 使用者要求）：韓文只在詞和詞之間換行（不從「표시할」中間斷開）；色域圖說明那排只在空格換行（「P3」不被拆成兩行）"""
        css = read("web", "album.css")
        self.assertTrue(re.search(r":root:lang\(ko\)\{[^}]*word-break:keep-all", css), "韓文要 word-break:keep-all")
        self.assertTrue(re.search(r"\n\.gk\{[^}]*overflow-wrap:normal", css), "色域圖說明那排要 overflow-wrap:normal")

    def test_no_inline_chinese_in_templates(self):
        """樣板字串裡不能直接寫中文（要用 TX("…")），繁體中文專用的日期寫法例外"""
        bad = sorted({t for k, t in self.tok if k == "tpl" and CJK.search(t) and t not in ALLOW_TPL})
        self.assertEqual(bad, [])

    def test_server_messages(self):
        """主機傳給朋友看的訊息（message、error）也要有翻譯；f 字串裡填的數字用 {#}"""
        alb = read("album.py")
        msgs = set(re.findall(r'"(?:message|error)": ?"([^"]*[\u4e00-\u9fff][^"]*)"', alb))
        for m in re.findall(r'"(?:message|error)": ?f"([^"]*[\u4e00-\u9fff][^"]*)"', alb):
            msgs.add(re.sub(r"\{[^}]*\}", "{#}", m))
        msgs.discard("檔案太大（{#}最多 {#} MB）")
        msgs |= {"檔案太大（照片最多 {#} MB）", "檔案太大（影片最多 {#} MB）"}
        self.assertGreater(len(msgs), 30)
        for l, p in langs().items():
            tr = load(p)
            self.assertEqual(sorted(m for m in msgs if m not in tr), [], l)


@unittest.skipUnless(shutil.which("node"), "沒有 node")
class AlbumTX(unittest.TestCase):
    """把 TX、TXC 拿出來用 node 跑：單複數、主機填好的數字、同一個字不同用途、相機設定一段一段翻"""

    def run_js(self, body, lang="en"):
        src = read("web", "album.js")
        tx = re.search(r"const TX = \(s, v\) => \{.*?\n\};\n", src, re.S).group(0)
        txc = re.search(r"const TXC = s => \{.*?\n\};\n", src, re.S).group(0)
        js = "\n".join([
            f"let TR = {'null' if lang == 'zh-Hant' else read('web', 'i18n', f'album-{lang}.json')};",
            f'let LANG = "{lang}"; const PLR = new Intl.PluralRules("{lang}"); const TXR = new Map();',
            tx, txc, f"console.log(JSON.stringify({body}));"])
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_tx(self):
        got = self.run_js('[TX("{n} 張", {n:1}), TX("{n} 張", {n:5}), TX("{n} 張", {n:"<b>2</b>", c:2}),'
                          ' TX("嘗試太多次，請 1 分鐘後再試"), TX("嘗試太多次，請 12 分鐘後再試"),'
                          ' TX("白平衡刻度｜陰影"), TX("張"), TX("沒有這句"), TX("檔案太大（影片最多 500 MB）")]')
        self.assertEqual(got, ["1 photo", "5 photos", "<b>2</b> photos",
                               "Too many tries. Try again in 1 minute", "Too many tries. Try again in 12 minutes",
                               "Shade", "", "沒有這句", "File too large (videos up to 500 MB)"])

    def test_auto_language(self):
        """第一次打開照手機語言選：台灣、香港、澳門給繁體，其他中文給簡體，還沒做的語言一律英文"""
        src = read("web", "album.js")
        fn = re.search(r"function langAuto\(\)\{.*?\n\}\n", src, re.S).group(0)
        js = "\n".join([re.search(r"^const LANGS = .*$", src, re.M).group(0), re.search(r"^const langOk = .*$", src, re.M).group(0), fn,
                        "const out = [];",
                        "for (const ls of [['zh-TW'], ['zh-HK'], ['zh-Hant-TW'], ['zh-CN'], ['zh-Hans-CN'], ['ja-JP'], ['en-US'], ['ko-KR', 'zh-TW'], ['th-TH'], []])"
                        " { Object.defineProperty(globalThis, 'navigator', {value: {languages: ls}, configurable: true}); out.push(langAuto()); }",
                        "console.log(JSON.stringify(out));"])
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), ["zh-Hant", "zh-Hant", "zh-Hant", "zh-Hans", "zh-Hans", "ja", "en", "ko", "th", "en"])

    def test_t2s_route(self):
        """簡體字表：主機有給（album.py 的路徑）、album.js 有抓；繁簡一樣長、每個繁體字都轉成別的字"""
        self.assertIn('"/a/i18n/zh-Hans-t2s.json"', read("album.py"))
        self.assertIn('"/a/i18n/zh-Hans-t2s.json"', read("web", "album.js"))
        from test_passkey import load_sentinel
        d = json.loads(load_sentinel().alb_t2s_json())
        self.assertEqual(len(d["t"]), len(d["s"]))
        self.assertGreater(len(d["t"]), 3000)
        self.assertFalse([c for c, s in zip(d["t"], d["s"]) if c == s])
        # 地名對照表：右邊（大陸叫法）要已經是簡體字
        self.assertGreater(len(d["pl"]), 50)
        self.assertEqual([b for a, b in d["pl"] if set(b) & set(d["t"])], [])

    def test_txc(self):
        got = self.run_js('[TXC("粒子 弱・小"), TXC("動態範圍優化 等級 3"), TXC("亮部陰影 亮部 +1、陰影 -2"),'
                          ' TXC("像素偏移高解析（4 張）"), TXC("自訂（以標準為基礎）"), TXC("ƒ2.8")]')
        self.assertEqual(got, ["Grain: Weak, Small", "D-Range Optimizer Level 3", "Highlight/Shadow Highlights +1, Shadows -2",
                               "Pixel Shift Multi Shooting (4 photos)", "Custom (based on Standard)", "ƒ2.8"])

    def test_txc_light(self):
        """照片資訊的「光線」：「亮度｜偏暗」只寫「偏暗」（「用在哪｜」是給翻譯分辨用的，以前繁體中文會整段寫出來）"""
        src = read("web", "album.js")
        fn = re.search(r"^const LVN = .*?\n^const lvName = .*?\n", src, re.M | re.S).group(0)
        body = f"(() => {{ {fn} return [15, 13, 11, 9, 7, 5, 2, -3].map(v => TXC(lvName(v))); }})()"
        zh = ["非常亮", "很亮", "明亮", "柔和", "偏暗", "暗", "很暗", "極暗"]
        self.assertEqual(self.run_js(body, "zh-Hant"), zh)
        for lang in ("en", "ja", "ko", "th", "vi", "zh-Hans"):
            with self.subTest(lang=lang):
                d = json.loads(read("web", "i18n", f"album-{lang}.json"))
                self.assertEqual(self.run_js(body, lang), [d["亮度｜" + x] for x in zh])
        self.assertEqual(self.run_js('TXC("LUT 夜景｜冷色")', "zh-Hant"), "LUT 夜景｜冷色")       # LUT、軟體名稱是照片裡寫的，不能切掉

    def test_txc_paren(self):
        """後面接括號的（相機抓到眼睛、即時 B 快門拍了幾張）：前面整段查、括號另外查，不能留下中文字"""
        want = {"en": ["People (eye)", "Birds (eye)", "Live Bulb (5 photos)"],
                "ja": ["人物（瞳）", "鳥（瞳）", "ライブバルブ（5 枚）"],
                "ko": ["인물(눈)", "새(눈)", "라이브 벌브 (5장)"],
                "th": ["คน (ตา)", "นก (ตา)", "ไลฟ์บัลบ์ (5 ภาพ)"],
                "vi": ["Người (mắt)", "Chim (mắt)", "Phơi sáng lâu trực tiếp (5 ảnh)"],
                "zh-Hans": ["人物（眼）", "鸟（眼）", "实时 B 门（5 张）"]}
        for lang, exp in want.items():
            with self.subTest(lang=lang):
                self.assertEqual(self.run_js('[TXC("人（眼）"), TXC("鳥（眼）"), TXC("即時 B 快門（5 張）")]', lang), exp)

    def test_other_language_places(self):
        """其他語言（英文）：地點只寫瀏覽器內建的國名，中文景點、地址、城市、地圖上的中文城市名都拿掉；不知道國家的當沒有地點；簡體、繁體不受影響"""
        src = read("web", "album.js")
        fns = [re.search(r"^let CCNM = null;\nconst ccName = cc => \{.*?\n\};\n", src, re.M | re.S).group(0),
               re.search(r"^function enData\(d\)\{.*?\n\}\n", src, re.M | re.S).group(0),
               re.search(r"^function hzData\(d\)\{.*?\n\}\n", src, re.M | re.S).group(0)]
        js = "\n".join(['let LANG = "en", HZM = null;', *fns,
                        'const d = hzData({name:"台灣旅行", places:["東京", "台北"], mc:[[1, 2, "大阪"]], photos:['
                        '{p:{n:"東京鐵塔", a:"港區", c:"東京", cc:"JP", ap:1}}, {p:{n:"臺北101", a:"信義區", c:"台北", cc:"TW"}},'
                        ' {p:{n:"伏見稻荷", a:"伏見區", c:"京都", cc:"JP"}}, {p:{n:"維港", a:"", c:"香港", cc:"HK"}}, {p:{n:"某地", a:"", c:"某地", cc:""}}, {}]});',
                        'const e = hzData({gb:[{n:"阿美", s:"好美"}]});',
                        'LANG = "zh-Hant"; const z = hzData({places:["東京"], photos:[{p:{n:"東京鐵塔", a:"港區", c:"東京", cc:"JP"}}]});',
                        "console.log(JSON.stringify([d, e, z]));"])
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        d, e, z = json.loads(r.stdout)
        self.assertEqual([x.get("p") for x in d["photos"]], [
            {"n": "Japan", "a": "", "c": "Japan", "cc": "JP", "ap": 1}, {"n": "Taiwan", "a": "", "c": "Taiwan", "cc": "TW"},
            {"n": "Japan", "a": "", "c": "Japan", "cc": "JP"}, {"n": "Hong Kong", "a": "", "c": "Hong Kong", "cc": "HK"}, None, None])
        self.assertEqual([d["places"], d["mc"], d["name"]], [["Japan", "Taiwan", "Hong Kong"], [], "台灣旅行"])   # 使用者自己取的名字照原文
        self.assertNotIn("places", e)
        self.assertEqual(z["photos"][0]["p"]["n"], "東京鐵塔")
        en = json.loads(read("web", "i18n", "album-en.json"))   # 英文的「城市」分組其實是國家
        self.assertEqual([en["城市"], en["全部城市"], en["{n} 個城市"]["other"]], ["Countries", "All countries", "{n} countries"])

    def test_simplified_user_text(self):
        """簡體中文：地名、相簿名稱、留言、朋友名字轉成簡體（主機給字表），相機設定、範例介紹不轉（要給 TX、TXC 查）"""
        from test_passkey import load_sentinel
        t2s = load_sentinel().alb_t2s_json().decode()
        src = read("web", "album.js")
        fns = [re.search(r"^function hzMake\(hz\)\{.*?\n\}\n", src, re.M | re.S).group(0), re.search(r"^const HZ = s => \{.*?\n\};\n", src, re.M | re.S).group(0),
               re.search(r"^const HZP = s => \{.*?\n\};\n", src, re.M | re.S).group(0), re.search(r"^const hzCm = .*$", src, re.M).group(0),
               re.search(r"^function hzData\(d\)\{.*?\n\}\n", src, re.M | re.S).group(0)]
        js = "\n".join([f"const hz = {t2s};", 'const LANG = "zh-Hans", enData = null;', *fns, "let HZM = hzMake(hz);",
                        'const d = hzData({name:"台灣旅行", intro:"這裡很美", places:["臺北"], mc:[[1, 2, "廣州"]], gb:[{n:"阿華", s:"著名的景點，看著好開心"}],'
                        ' photos:[{p:{n:"後樂園", c:"東京", a:"文京區"}, u:"小龍", ub:"小龍", cm:[{n:"阿美", s:"頭髮亂了"}], lkn:["阿傑"], x:{ms:{st:"經典負片"}}}]});',
                        'const e = hzData({demo:1, intro:"範例預覽"});',
                        'const f = hzData({gb:[{n:"阿明", s:"雪梨很好吃"}], places:["雪梨", "喬治亞州", "喬治亞", "哈薩克", "哈薩克斯坦", "峇里島", "獅子山"]});',
                        "console.log(JSON.stringify([d, e.intro, HZ('週末吃麵、乾隆、乾杯、瞭望台'), f]));"])
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        d, intro, s, f = json.loads(r.stdout)
        self.assertEqual([d["name"], d["intro"], d["places"], d["mc"][0][2], d["gb"][0]], ["台湾旅行", "这里很美", ["台北"], "广州", {"n": "阿华", "s": "著名的景点，看着好开心"}])
        p = d["photos"][0]
        self.assertEqual([p["p"], p["u"], p["ub"], p["cm"], p["lkn"]], [{"n": "后乐园", "c": "东京", "a": "文京区"}, "小龙", "小龙", [{"n": "阿美", "s": "头发乱了"}], ["阿杰"]])
        self.assertEqual(p["x"], {"ms": {"st": "經典負片"}})
        self.assertEqual(intro, "範例預覽")
        self.assertEqual(s, "周末吃面、乾隆、干杯、瞭望台")
        # 地名換成大陸叫法（長的優先、不重複加），留言不換（「雪梨」可能是水果），一個名字指兩個地方的不換
        self.assertEqual(f["places"], ["悉尼", "佐治亚州", "格鲁吉亚", "哈萨克斯坦", "哈萨克斯坦", "巴厘岛", "狮子山"])
        self.assertEqual(f["gb"][0]["s"], "雪梨很好吃")

    def test_search_simplified(self):
        """簡體打「夕阳」「红色」「横的」「喜欢」也找得到：同義詞認簡體，搜尋字轉成簡體跟（也轉成簡體的）索引比；繁體照舊"""
        from test_passkey import load_sentinel
        t2s = load_sentinel().alb_t2s_json().decode()
        src = read("web", "album.js")
        grab = lambda pat: re.search(pat, src, re.M | (re.S if "\\n" in pat or "\\};$" in pat else 0)).group(0)   # 一行的不跨行抓
        js = "\n".join([f"const hz = {t2s};", grab(r"^function hzMake\(hz\)\{.*?\n\}\n"), grab(r"^const HZ = s => \{.*?\n\};\n"),
                        grab(r"^const ownGet = .*$"), grab(r"^const COLS = .*$"), grab(r"^const SYN = \{.*?\};$"), grab(r"^let SYNH = .*$"),
                        grab(r"^const synGet = .*$"), grab(r"^const sqTerms = .*$"),
                        "let HZM = null; const a = ['夕陽 紅色 橫的 喜歡 陰天'].map(sqTerms)[0];",
                        "HZM = hzMake(hz); const b = ['夕阳 红色 横的 喜欢 阴天', '黃昏 東京'].map(sqTerms);",
                        "console.log(JSON.stringify([a, b]));"])
        r = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        a, b = json.loads(r.stdout)
        self.assertEqual(a, ["日落", "紅", "橫", "愛心", "陰"])
        self.assertEqual(b, [["日落", "红", "横", "爱心", "阴"], ["日落", "东京"]])
        self.assertIn('return p._st = HZ(t.join(" ")).toLowerCase();', src)   # 索引也轉成簡體（繁體時 HZ 不做事）

    def test_txc_simplified(self):
        """簡體一段一段翻時照樣用中文的標點（、（））"""
        got = self.run_js('[TXC("亮部陰影 亮部 +1、陰影 -2"), TXC("像素偏移高解析（4 張）"), TX("{n} 張", {n:3}), TX("白平衡刻度｜燈泡")]', "zh-Hans")
        self.assertEqual(got, ["亮部阴影 亮部 +1、阴影 -2", "像素转换多重拍摄（4 张）", "3 张", "白炽灯"])

    def test_search_style(self):
        """搜尋建議「器材」那組的照片風格（相機記下的「標準」「鮮豔」）要翻成那個語言，點了用翻好的字也找得到；
        相機名稱照原樣（2026-12-19 使用者回報英文、韓文、泰文、越南文的建議寫著中文「標準」）"""
        src = read("web", "album.js")
        grab = lambda pat: re.search(pat, src, re.M | re.S).group(0)
        fns = [grab(r"^const TX = \(s, v\) => \{.*?\n\};\n"), grab(r"^const TXC = s => \{.*?\n\};\n"), grab(r"^const COLS = .*?\n"),
               grab(r"^const sqTerms = .*?\n"), grab(r"^const sqHit = .*?\n"), grab(r"^function srchText\(p\)\{.*?\n\}\n"),
               grab(r"^function srchSugg\(\)\{.*?\n\}\n"), grab(r"^const SQL = .*?\n"), grab(r"^function sqChip\(.*?\n\}\n")]
        stub = ('const esc = s => String(s ?? ""), ownGet = (o, k) => Object.prototype.hasOwnProperty.call(o, k) ? o[k] : "", SEP = () => " · ";'
                'const HZ = s => s, synGet = () => "", pd = () => null, lightOf = () => "", sunAlt = () => null, isVid = () => false;'
                'const camName = x => x.md || "", lensName = () => "", TOD = () => "", dayNum = () => 0, dayWx = () => "", WD = "", fday = () => "", fmonth = () => "";'
                'const WHO = ""; const ALL = [["Z8", "標準"], ["Z8", "標準"], ["R5", "鮮豔"], ["R5", ""], ["R5", ""]]'
                '.map(([md, st], k) => ({n:`p${k}.jpg`, w:3, h:2, x:{md, dtf:1, ms:st ? {st} : {}}}));')
        run = ('const g = (srchSugg().find(([k]) => k === "器材") || [0, []])[1];'
               'const st = g.filter(([q]) => !/^(Z8|R5)$/.test(q));'
               'console.log(JSON.stringify([st, st.map(([q, n]) => sqChip(q, n, false, false)), st.map(([q]) => ALL.filter(p => sqHit(p, sqTerms(q))).length)]));')
        want = {"en": ["Standard", "Vivid"], "ja": ["標準", "ビビッド"], "ko": ["표준", "비비드"], "th": ["มาตรฐาน", "สีสด"], "vi": ["Tiêu chuẩn", "Rực rỡ"],
                "zh-Hans": ["标准", "鲜艳"], "zh-Hant": ["標準", "鮮豔"]}
        for lang, (a, b) in want.items():
            with self.subTest(lang=lang):
                tr = "null" if lang == "zh-Hant" else read("web", "i18n", f"album-{lang}.json")
                js = "\n".join([f"let TR = {tr};", f'let LANG = "{lang}"; const PLR = new Intl.PluralRules("{lang}"); const TXR = new Map();', stub, *fns, run])
                r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
                self.assertEqual(r.returncode, 0, r.stderr)
                st, chips, hits = json.loads(r.stdout)
                self.assertEqual(st, [[a, 2], [b, 1]])                                   # 翻好的字、幾張
                for q, h in zip((a, b), chips):
                    self.assertIn(f'data-sq="{q}"', h)                                  # 點了搜尋框放翻好的字
                    self.assertIn(f"<span>{q}</span>", h)
                self.assertEqual(hits, [2, 1])                                          # 用翻好的字找得到同樣幾張

    def test_search_weather(self):
        """搜尋建議的「天氣」那組每種語言都要有（2026-12-25：天氣翻成當地文字後，清單還用中文「晴」去數、數到 0 張，英、韓、泰、越整組不見）；點了用翻好的字也找得到；
        每一個建議寫的張數就是點下去看到的張數（日文「夜」也包含「夜景」，以前寫 30 張、點下去 45 張）"""
        src = read("web", "album.js")
        grab = lambda pat: re.search(pat, src, re.M | re.S).group(0)
        fns = [grab(r"^const TX = \(s, v\) => \{.*?\n\};\n"), grab(r"^const TXC = s => \{.*?\n\};\n"), grab(r"^const COLS = .*?\n"),
               grab(r"^const sqTerms = .*?\n"), grab(r"^const sqHit = .*?\n"), grab(r"^function srchText\(p\)\{.*?\n\}\n"), grab(r"^function srchSugg\(\)\{.*?\n\}\n"),
               grab(r"^function wxIco\(c\)\{.*?\}\n"), grab(r"^const WXN = .*?\n"), grab(r"^function dayWx\(d\)\{.*?\}\n")]
        stub = ('const ownGet = (o, k) => Object.prototype.hasOwnProperty.call(o, k) ? o[k] : "", D = {wx:{a:[0, 20, 10], b:[61, 20, 10], c:[73, 1, -5]}};'
                'const HZ = s => s, synGet = () => "", lightOf = () => "", sunAlt = p => p.x.dt === "b" ? {a:-10} : null, isVid = () => false;'
                'const pd = k => ({k, y:2026, mo:4, d:1, wd:0, h:k === "a" ? 20 : 12}), TOD = h => h === 20 ? "晚上" : "中午", camName = () => "", lensName = () => "", dayNum = () => 0, WD = "日", fday = () => "", fmonth = () => "";'
                'const WHO = "", ALL = ["a", "a", "b", "c"].map((dt, k) => ({n:`p${k}.jpg`, w:3, h:2, x:{dt, ms:{}}}));')
        run = ('const g = srchSugg(), hit = q => ALL.filter(p => sqHit(p, sqTerms(TX(q)))).length;'
               'console.log(JSON.stringify([(g.find(([k]) => k === "天氣") || [0, []])[1], g.flatMap(([, l]) => l.filter(([q, n]) => hit(q) !== n))]));')
        for lang in ["zh-Hant", *langs()]:
            with self.subTest(lang=lang):
                tr = "null" if lang == "zh-Hant" else read("web", "i18n", f"album-{lang}.json")
                js = "\n".join([f"let TR = {tr};", f'let LANG = "{lang}"; const PLR = new Intl.PluralRules("{lang}"); const TXR = new Map();', stub, *fns, run])
                r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(json.loads(r.stdout), [[["晴", 2], ["雨", 1], ["雪", 1]], []])


if __name__ == "__main__":
    unittest.main()
