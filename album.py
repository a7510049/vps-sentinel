"""哨站：相簿分享（`alb_` 開頭）。
雲端硬碟裡選一個資料夾，做成一頁照片牆的連結給朋友看：小圖、大圖由主機做好（加密存著），
朋友打開 /a/十碼 就能看、左右滑、看相機資訊和地點、下載原圖。
sentinel.py 用 include("album.py") 載入到自己裡面，兩邊共用同一組變數（不是獨立模組）"""
import calendar
import resource
import struct
import unicodedata
import zipfile

ALB_FILE = os.path.join(DATA_DIR, "albums.json")                  # 相簿清單（加密，SEAL_FILES）
ALB_CACHE = os.path.join(DATA_DIR, "album-cache")                 # 小圖、大圖、照片資訊（每個檔案都加密；不備份，重做得出來）
ALB_PLACES = os.path.join(DATA_DIR, "album-places.json")          # 座標 → 地名（加密，SEAL_FILES）
ALB_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif", ".avif"}
ALB_EXT2 = {".hif"} | PIC_RAW                                       # 只在雲端硬碟裡看得到的：相機的 HEIF、原始檔（朋友不能上傳）
ALB_HEIF = {".heic", ".heif", ".hif", ".avif"}
ALB_RV = 1                                                        # 原檔直接播（只拿掉定位、不重新轉）的做法版本
ALB_VV = 4                                                        # 舊的轉檔失敗記號失效，讓新做法再試一次
ALB_XL = 3840                                                     # 大螢幕看大圖的清晰版：長邊幾點（有人在大螢幕打開才做）
ALB_MV = 22                                                       # 照片資訊的格式版本（舊的重讀一次：多點對焦和辨識來源、色彩空間、HDR、原始檔、XMP／PNG 定位、Canon CR3、修圖縮小的等效焦距、ExifTool 補的製造商資料、空拍機飛行速度、松下 RW2 像素數和拍攝方式、機內動態範圍和特殊拍法、安卓動態照片、更多廠牌的相片風格、怪的相機資料不寫、只有修改時間的圖、截圖程式、檔名裡的日期）
ALB_SHOW = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}    # 做不出小圖時，瀏覽器直接看得了原圖的
ALB_VTS = {".mts", ".m2ts"}                                       # 相機的 AVCHD 影片：瀏覽器播不了外殼和杜比聲音，一律轉檔；朋友不能上傳
ALB_VID = {".mp4", ".mov", ".m4v", ".webm", ".3gp", ".mkv"} | ALB_VTS   # 影片（主機轉成 720p／1080p 的 H.264 給朋友看）
ALB_AUD = {".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wav"}   # 資料夾裡放一首歌：幻燈片的背景音樂
ALB_VMAX = 20 * 60                                                # 影片最長幾秒（太長的不放）
ALB_LIVE = 3.6                                                    # 跟照片同名、這麼短的影片算原況照片會動的那段
ALB_VCH = 1 << 20                                                 # 影片分段加密，每段 1 MB（拖進度條只解要的那幾段）
ALB_TALK = os.path.join(DATA_DIR, "album-talk.json")              # 朋友的愛心、留言（加密，SEAL_FILES；跟著備份）
ALB_TALK_MAX = (300, 20, 200, 3000)                               # 一則留言幾個字、名字幾個字、一張最多幾則、一本最多幾則
ALB_RX = ("😂", "😮", "👍", "🥹")                                # 愛心以外能按的表情
ALB_GB = "_gb"                                                    # 留言簿（整本的留言）存在 album-talk.json 這個代號底下
ALB_NAME = 20                                                     # 相簿名稱最多幾個字（手機封面最多兩行；使用者 2026-12-10 定）
ALB_INTRO = 80                                                    # 相簿介紹最多幾個字（手機上約四行，封面不會被撐長）
ALB_TIMES = (86400, 7 * 86400, 30 * 86400, 0)                     # 能選的期限（0 = 不會過期）
ALB_MAX = 2000                                                    # 一本最多幾張
ALB_PW_TRY = (5, 15 * 60)                                         # 同一個來源 15 分鐘錯 5 次先鎖住
ALB_PROBE = (5, 10 * 60, 30 * 60)                                 # 同一個來源 10 分鐘試了 5 個不存在的相簿網址：30 分鐘打不開任何相簿
ALB_PROBE_HITS = 30                                               # 同一個來源 10 分鐘打了 30 次不存在的網址（同一個也算）：一樣封鎖
ALB_PW_ALL = (30, 15 * 60)                                        # 一本相簿 15 分鐘被輸錯 30 次（不管從哪裡）：15 分鐘不收密碼、記一筆
ALB_COOKIE_H = 12                                                 # 輸對密碼後這個瀏覽器能看幾小時
ALB_PRIVATE_PW = 12
ALB_DEVS = (0, 1, 3)                                              # 幾支手機能看（0 = 不限）
ALB_DEVKEEP = 60                                                  # 看過的手機最多記幾支
ALB_REQ = (20, 3600, 86400)                                       # 名額滿了請求放行：每本最多記 20 個請求；同一台一小時送一次；被拒絕的一天後才能再送
ALB_DLS = (0, 1, 2)                                               # 下載：不給、只給壓縮圖、給原圖
ALB_UPDIR = "朋友放的"                                             # 朋友上傳的放這個資料夾下面，一支手機一個資料夾
ALB_UPS = (0, 1, 2)                                               # 朋友上傳：不開放、要主人確認、直接放上去
ALB_UP_MAX = 500 << 20                                            # 朋友一次上傳一個影片最大多少
ALB_UP_PIC = 50 << 20                                             # 照片、動圖最大多少
ALB_UQ = (1, 5, 20)                                               # 朋友總共最多放幾 GB（主人選；一個人最多四分之一）
ALB_UP_HOST = 2 << 30                                             # 主機本身至少留這麼多（轉影片、小圖放在主機上）
ALB_UP_PAR = 3                                                    # 一本相簿同時最多幾個人在放
ALB_UP_PX = 100_000_000                                           # 照片最多幾個像素（太大的「炸彈圖」解開會吃光記憶體）
ALB_UP_DAY = 300                                                  # 一支手機一天最多放幾個
ALB_UP_SPARE = 1 << 30                                            # 雲端硬碟至少留這麼多
ALB_UP_EV = 120                                                   # 同一個人連續上傳，停下來這麼久才記一筆（傳 Telegram）
ALB_ZIP_MAX = 500                                                 # 勾選下載一次最多幾個
ALB_OWN_S = 900                                                   # 主人挑照片時看小圖的通行證（15 分鐘）
ALB_LOCK = threading.RLock()
ALB_IDX_LOCK = threading.Lock()
ALB_CACHE_LOCK = threading.Lock()
ALB_GC_LOCK = threading.Lock()
ALB_SCAN_LOCKS = {}
ALB_FAILS = {}                                                    # (相簿, 來源) → [輸錯的時間…]
ALB_MISS = {}                                                     # 來源 → {試過的不存在網址: 時間}
ALB_BAN = {}                                                      # 來源 → 暫停到什麼時候
ALB_HITS = {}                                                     # 來源 → [打不存在網址的時間…]
ALB_PWALL = {}                                                    # 相簿 → {"t": [輸錯的時間…], "until": 暫停到什麼時候}
ALB_PW_SEM = threading.BoundedSemaphore(2)                        # 算密碼很吃處理器：同時最多兩個在算，其他的請稍後再試
ALB_CPU = os.cpu_count() or 1
ALB = {"d": None, "q": [], "sm": [], "again": set(), "ff": None, "geo_t": 0, "talk": None, "tpost": {}, "rx_t": {}, "di_t": {},
       "upev": {}, "upfl": {}, "idx": {}, "qcache": {}, "assets": {}, "seed": None, "ap": None, "req": 0, "procs": set(), "gc_t": 0, "vwant": set()}


def alb_jobs(cpu, ram):
    """一次做幾張照片：1～2 核的小 VPS 只做一張；核心多就火力全開，只留一核給監控和其他服務（每張留 1 GB 記憶體，最多 16 張）"""
    if cpu <= 2:
        return 1
    return max(1, min(cpu - 1, ram >> 30, 16))


def _alb_ram():
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            return next((int(x.split()[1]) << 10 for x in f if x.startswith("MemTotal:")), 0)
    except (OSError, ValueError, IndexError):
        return 0


ALB_JOBS = int(os.environ.get("SENTINEL_ALB_JOBS") or 0) or alb_jobs(ALB_CPU, _alb_ram() or 1 << 30)   # 測試可指定
ALB_GEN = threading.BoundedSemaphore(ALB_JOBS)                    # 同時最多做幾張（背景和朋友正在看的共用）
ALB_ZIP_GATE = threading.BoundedSemaphore(2)                      # 同時最多兩個打包下載，避免把主機頻寬和硬碟塞爆
_w = (os.environ.get("SENTINEL_ALB_WAIT") or "").split(",")                 # 測試用：「最多幾個在等,等幾秒」
ALB_WAIT_N = int(_w[0]) if _w[0] else ALB_JOBS * 2 + 2                           # 朋友要看還沒做好的照片：同時最多幾個在等主機做（多的先回「等一下」）
ALB_WAIT_S = float(_w[1]) if len(_w) > 1 else 10                  # 最多等幾秒輪到；等不到也先回「等一下」，不佔著連線（以前幾百張一起排，網頁整個打不開）


class AlbBusy(Exception):
    """主機正在忙著做別張：先回「等一下」"""


def alb_gen_do(fn, quick):
    """輪到了才做；quick＝朋友在看的網頁，不能一直排隊"""
    with ALB_LOCK:
        if quick and ALB["req"] >= ALB_WAIT_N:
            raise AlbBusy
        ALB["req"] += 1
    try:
        if not ALB_GEN.acquire(timeout=ALB_WAIT_S if quick else None):
            raise AlbBusy
        try:
            return fn()
        finally:
            ALB_GEN.release()
    finally:
        with ALB_LOCK:
            ALB["req"] = max(0, ALB["req"] - 1)
ALB_KEY_RE = re.compile(r"[A-Za-z0-9]{10}")


def alb_src(ip):
    """限流用的來源：IPv6 一整段 /48 當成同一個人（一般人、免費通道拿到的都是一段 /48，換位址不能重新計算）"""
    s = str(ip or "")
    if ":" in s:
        try:
            return str(ipaddress.ip_network(s, strict=False).supernet(new_prefix=48))
        except ValueError:
            return s[:64]
    return s


def alb_srcs(ip):
    """限流分兩層：(來源, 門檻倍數)。一個位址／一段 /64 照原本的次數；同一段 /48（行動網路很多人共用）要多 4 倍才算"""
    s = str(ip or "")
    big = alb_src(s)
    return [(s, 1)] + ([(big, 4)] if big != s else [])


def alb_safe(ip):
    """主人、區網不算亂試；client_ip 給的 IPv6 是一段網路（…/64），要拆開來看"""
    s = str(ip or "")
    if "/" not in s:
        return guard_safe(s)
    try:
        n = ipaddress.ip_network(s, strict=False)
    except ValueError:
        return False
    a = n.network_address
    if a.is_loopback or a.is_private or a.is_link_local:
        return True
    now = time.time()
    for k, t in list(GUARD["ok"].items()):
        try:
            if now - t < 7 * 86400 and ipaddress.ip_address(k) in n:
                return True
        except ValueError:
            pass
    return False


def alb_eq(x, y):
    """固定時間比較；先轉成位元組，cookie 或網址裡夾了中文、怪字也不會出錯"""
    return hmac.compare_digest(str(x).encode("utf-8", "replace"), str(y).encode("utf-8", "replace"))


def alb_exp_ok(exp):
    return bool(re.fullmatch(r"[0-9]{1,12}", exp or "")) and time.time() < int(exp)


def _alb_cap_dict(d, cap=5000, drop=1000):
    """限流或短期快取字典超過上限時，強制清掉最舊的一批，避免記憶體無上限膨脹"""
    if len(d) > cap:
        for k in list(d)[:drop]:
            d.pop(k, None)


def _alb_scan_lock(aid):
    with ALB_IDX_LOCK:
        lk = ALB_SCAN_LOCKS.get(aid)
        if lk is None:
            lk = ALB_SCAN_LOCKS[aid] = threading.Lock()
        return lk


def alb_kill(aid):
    """收回相簿時立刻中止正在為這本轉檔的 ffmpeg 行程，並移出待辦佇列"""
    with ALB_LOCK:
        ALB["again"].discard(aid)
        for k in ("q", "sm"):
            ALB[k][1:] = [x for x in ALB[k][1:] if x != aid]
        victims = [pr for a0, pr in ALB["procs"] if a0 == aid]
    for pr in victims:
        try:
            pr.kill()
        except OSError:
            pass


def alb_run_proc(cmd, aid=None, stdin=None, input_bytes=None, timeout=120, preexec_fn=None, popen_kw=None, stall=None):
    """執行 ffmpeg 子行程並登記到 ALB['procs']，相簿被刪時可立刻中止
    stall＝秒數：ffmpeg 要加 -progress pipe:1，這麼久都沒往前才停（慢慢轉的照樣轉完；timeout 只是最後的上限）"""
    if stall:
        return alb_run_watch(cmd, aid, stdin, timeout, stall, popen_kw)
    kw = dict(popen_kw or {})
    if preexec_fn is not None:
        kw["preexec_fn"] = preexec_fn
    pr = subprocess.Popen(cmd, stdin=stdin if stdin is not None else subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
    tag = (aid, pr) if aid else None
    if tag:
        with ALB_LOCK:
            ALB["procs"].add(tag)
        if aid not in alb_all():
            try:
                pr.kill()
            except OSError:
                pass
    try:
        out, err = pr.communicate(input=None if stdin is not None else input_bytes, timeout=timeout)
        return pr.returncode, out, err
    except subprocess.TimeoutExpired:
        try:
            pr.kill()
            pr.communicate(timeout=5)
        except (OSError, subprocess.SubprocessError):
            pass
        return -1, b"", b"timeout"
    finally:
        if tag:
            with ALB_LOCK:
                ALB["procs"].discard(tag)


def alb_run_watch(cmd, aid, stdin, timeout, stall, popen_kw):
    """轉影片用：看 ffmpeg 的進度（-progress 每半秒一行），卡住 stall 秒才停；以前固定只等影片長度的 6 倍，小主機轉 4K HDR 剛好超過，
    轉到快好被砍掉、換一種再從頭轉（最多 4 次），一支影片要好幾十分鐘"""
    pr = subprocess.Popen(cmd, stdin=stdin if stdin is not None else subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, **dict(popen_kw or {}))
    tag = (aid, pr) if aid else None
    if tag:
        with ALB_LOCK:
            ALB["procs"].add(tag)
        if aid not in alb_all():
            try:
                pr.kill()
            except OSError:
                pass
    last, err = [time.monotonic()], []

    def rd_out():
        prev = None
        for ln in pr.stdout:
            if ln.startswith((b"out_time_us=", b"frame=")) and ln != prev:   # 轉出來的時間、張數有變才算往前
                prev, last[0] = ln, time.monotonic()

    def rd_err():
        err.append(pr.stderr.read())
    ths = [threading.Thread(target=rd_out, daemon=True), threading.Thread(target=rd_err, daemon=True)]
    for t in ths:
        t.start()
    t0, why = time.monotonic(), ""
    try:
        while pr.poll() is None:
            try:
                pr.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
            now = time.monotonic()
            if pr.poll() is None and (now - last[0] > stall or now - t0 > timeout):
                why = "timeout"
                try:
                    pr.kill()
                except OSError:
                    pass
                pr.wait()
        for t in ths:
            t.join(timeout=5)
        return (-1 if why else pr.returncode), b"", (why.encode() or b"".join(err))
    finally:
        if tag:
            with ALB_LOCK:
                ALB["procs"].discard(tag)


# ── 相簿清單 ──
def alb_all():
    with ALB_LOCK:
        if ALB["d"] is None:
            try:
                d = sec_load(ALB_FILE)
            except (OSError, ValueError):
                d = {}
            ALB["d"] = d if isinstance(d, dict) else {}
        now = time.time()
        return {k: v for k, v in list(ALB["d"].items()) if isinstance(v, dict) and (not v.get("exp") or v["exp"] > now)}


def alb_save(d):
    with ALB_LOCK:
        ALB["d"] = d
        os.makedirs(DATA_DIR, exist_ok=True)
        sec_dump(ALB_FILE, d)


def alb_talk_all():
    """{相簿: {照片: {"l": [手機…], "c": [{id, d: 手機, n: 名字, s: 留言, t}]}}}"""
    with ALB_LOCK:
        if ALB["talk"] is None:
            try:
                d = sec_load(ALB_TALK)
            except (OSError, ValueError):
                d = {}
            ALB["talk"] = d if isinstance(d, dict) else {}
        return ALB["talk"]


def alb_talk_save():
    with ALB_LOCK:
        os.makedirs(DATA_DIR, exist_ok=True)
        sec_dump(ALB_TALK, ALB["talk"] or {})


def alb_talk_of(a, th=""):
    """這本每張照片的愛心數、自己按了沒、留言"""
    out = {}
    with ALB_LOCK:
        devs = dict(a.get("devs") or {})
        items = [(pid, list(t.get("l") or []), dict(t.get("r") or {}), list(t.get("c") or []))
                 for pid, t in (alb_talk_all().get(a["id"]) or {}).items()]
    for pid, likes, reacts, cmts in items:
        nms = []                                        # 誰按了愛心：留過名字的手機才寫得出名字
        for h in reversed(likes):
            nm = (devs.get(h) or {}).get("nm")
            if nm and nm not in nms and alb_talk_ok({"n": nm}):
                nms.append(nm)
        rx = {}
        for e in reacts.values():
            rx[e] = rx.get(e, 0) + 1
        out[pid] = {"lk": len(likes), "me": th in likes, "rx": rx, "mr": reacts.get(th, ""), "lkn": nms[:6],
                    "cm": [{"id": c["id"], "n": c["n"], "s": c["s"], "t": int(c["t"]), "me": c["d"] == th, **({"r": c["r"]} if c.get("r") else {})} for c in cmts if alb_talk_ok(c)]}
    return out


def alb_clean_txt(s, n):
    """朋友寫的字只留文字、數字、標點、符號、表情：看不見的控制字元、改方向的字元、私人造字拿掉；
    表情組合要的連接字元（👨‍👩‍👧）和國旗用的標記字元留著"""
    out = []
    for ch in str(s or "")[:n * 4]:
        cat = unicodedata.category(ch)
        if cat[0] == "Z" or ch in "\t\n\r\v\f":
            out.append(" ")
        elif cat[0] in "LMNPS" or ch == "\u200d" or "\U000E0020" <= ch <= "\U000E007F":
            out.append(ch)
    return re.sub(r"\s+", " ", "".join(out)).strip()[:n]


ALB_LINK = re.compile(r"(?:\b(?:javascript|data|vbscript|file|mailto|intent|blob):|[a-z][a-z0-9+.-]*:/|www\.|[a-z0-9-]+(?:\.[a-z0-9-]+)*\s*[.。．]\s*(?:com|net|org|info|biz|io|co|me|tw|cn|hk|jp|kr|us|uk|ru|ly|gl|gg|cc|tv|xyz|top|app|dev|link|site|online|club|shop|vip|tk|ml|ga|cf|to|im|ai)\b|[a-z0-9]+\.[a-z]{2,}/)", re.I)


ALB_DOTW = re.compile(r"[a-z0-9]\s*(?:dot|點|点)\s*(?:com|net|org|info|io|co|me|tw|cn|hk|jp|cc|ly|gl|app|xyz|top|shop|vip|link|site)\b")
ALB_BARE = re.compile(r"[a-z0-9-]{2,}\.[a-z][a-z0-9-]+\b")             # 中間沒空白的「英文.英文」：少見的網域結尾（.store、.page）也算
ALB_IP = re.compile(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])")


def alb_norm(s):
    """比對用：全形、圈圈字、怪的句點換成一般的英文字母和句點（存起來的還是原本的字）"""
    return re.sub(r"[。｡․‧∙・·•]", ".", unicodedata.normalize("NFKC", s or "")).lower()


def alb_has_link(s):
    """留言、名字只能是文字、表情符號：看起來像網址的一律不收（全形字、圈圈字、dot com、字母中間加空白、IP 也算）"""
    n = alb_norm(s)
    return bool(ALB_LINK.search(n) or ALB_DOTW.search(n) or ALB_BARE.search(n) or ALB_IP.search(n) or ALB_LINK.search(re.sub(r"\s+", "", n)))


def alb_has_code(s):
    """像網頁標籤的（< 後面接英文字母、斜線、驚嘆號）不收；<3、(>_<) 這種顏文字可以"""
    return bool(re.search(r"<\s*[a-z/!?]", alb_norm(s)))


def alb_talk_ok(c):
    """舊的留言也檢查一次：有網址、程式碼的不顯示（資料不刪）"""
    return not any(alb_has_link(str(c.get(k) or "")) or alb_has_code(str(c.get(k) or "")) for k in ("n", "s"))


def alb_talk_post(a, th, d):
    """朋友按愛心、留言、刪自己的留言；回傳 (狀態碼, 內容)"""
    pid = str(d.get("i") or "")
    idx = alb_index(a, scan=False)
    if pid == ALB_GB:                                    # 留言簿：給整本留一句話（只能留言，不能按愛心、表情）
        if d.get("rx") is not None or d.get("like") is not None:
            return 400, {"ok": False, "message": "留言簿只能留言"}
    elif pid not in (idx.get("order") or []) or pid in alb_hid(a):
        return 404, {"ok": False, "message": "找不到這張"}
    now = time.time()
    with ALB_LOCK:
        talk = alb_talk_all()
        t = talk.setdefault(a["id"], {}).setdefault(pid, {"l": [], "c": []})
        if d.get("rx") is not None or d.get("like") is not None or d.get("del"):
            rk = (a["id"], th)
            hits = [x for x in ALB["rx_t"].get(rk, []) if now - x < 10]
            if len(hits) >= 30:
                return 429, {"ok": False, "message": "按愛心太頻繁，請稍後再試"}
            hits.append(now)
            ALB["rx_t"][rk] = hits
            if len(ALB["rx_t"]) > 5000:
                ALB["rx_t"] = {k: v for k, v in ALB["rx_t"].items() if v and now - v[-1] < 10}
        if d.get("rx") is not None:                      # 其他表情：一支手機一個，再按一次同一個就拿掉
            rs = t.setdefault("r", {})
            e = str(d["rx"])
            if e in ALB_RX and rs.get(th) != e:
                rs[th] = e
                while len(rs) > 500:
                    rs.pop(next(iter(rs)))
            else:
                rs.pop(th, None)
        elif d.get("like") is not None:
            ls = t.setdefault("l", [])
            if d["like"] and th not in ls:
                ls.append(th)
                del ls[:-500]
            elif not d["like"] and th in ls:
                ls.remove(th)
        elif d.get("del"):
            t["c"] = [c for c in t.get("c") or [] if not (c["id"] == d["del"] and c["d"] == th)]
        else:
            txt, name = alb_clean_txt(d.get("s"), ALB_TALK_MAX[0]), alb_clean_txt(d.get("n"), ALB_TALK_MAX[1])
            if not txt:
                return 400, {"ok": False, "message": "請先輸入留言內容"}
            if not name:
                return 400, {"ok": False, "message": "請先輸入你的名字"}
            if alb_has_link(txt) or alb_has_link(name):
                return 400, {"ok": False, "message": "留言不能包含連結"}
            if alb_has_code(txt) or alb_has_code(name):
                return 400, {"ok": False, "message": "留言只能包含文字和表情符號"}
            if now - ALB["tpost"].get((a["id"], th), 0) < 3:
                return 429, {"ok": False, "message": "留言太頻繁，請稍後再試"}
            ALB["tpost"][(a["id"], th)] = now
            if len(ALB["tpost"]) > 5000:
                ALB["tpost"] = {k: v for k, v in ALB["tpost"].items() if now - v < 60}
            cs = t.setdefault("c", [])
            c = {"id": secrets.token_hex(4), "d": th, "n": name, "s": txt, "t": now}
            pa = next((x for x in cs if x["id"] == str(d.get("re") or "")), None)   # 回覆某一則：只有一層，回覆別人的回覆就掛在同一串
            if pa:
                c["r"] = pa.get("r") or pa["id"]
            cs.append(c)
            del cs[:-ALB_TALK_MAX[2]]
            if sum(len(x.get("c") or []) for x in talk[a["id"]].values()) > ALB_TALK_MAX[3]:
                alls = sorted(((c["t"], q) for q, x in talk[a["id"]].items() for c in x.get("c") or []))
                for _, q in alls[:max(0, len(alls) - ALB_TALK_MAX[3])]:   # 整本太多：最早的先拿掉
                    talk[a["id"]][q]["c"].pop(0)
            all_ = alb_all()                               # 名字記在看過的手機上（主人看得到是誰）
            dv = (all_.get(a["id"]) or {}).get("devs", {}).get(th)
            if dv is not None and dv.get("nm") != name:
                dv["nm"] = name
                alb_save(all_)
        alb_talk_save()
    return 200, {"ok": True, **alb_talk_of(a, th).get(pid, {"lk": 0, "me": False, "rx": {}, "mr": "", "cm": []})}


def alb_root():
    """雲端硬碟的根目錄（沒有雲端硬碟就 None）"""
    test = os.environ.get("SENTINEL_ALB_DIR")
    if test:
        return os.path.realpath(test)
    if not (CLOUD_URL and os.path.ismount(CLOUD_DIR)):
        return None
    return os.path.realpath(CLOUD_DIR)


def alb_path(rel):
    """雲端硬碟裡的資料夾（不能跑到外面，也不能是捷徑）"""
    root = alb_root()
    if not root:
        return None
    rel = str(rel or "").strip("/")
    if "\x00" in rel or any(p in ("..", ".") for p in rel.split("/") if p):
        return None
    p = os.path.realpath(os.path.join(root, rel))
    return p if (p == root or p.startswith(root + os.sep)) and os.path.isdir(p) else None


def alb_count():
    try:
        return len(alb_all())
    except Exception:  # noqa: BLE001
        return 0


def alb_pending():
    """給 /api/status：所有相簿裡等著確認的朋友上傳數"""
    try:
        return sum(len(a.get("pend") or ()) for a in alb_all().values())
    except Exception:  # noqa: BLE001
        return 0


def alb_dl(a):
    """下載：0 不給、1 只給壓縮圖、2 給原圖（舊版存的是 True／False）"""
    v = a.get("dl", 2)
    mode = 2 if v is True else 0 if v is False or v not in ALB_DLS else v
    return min(mode, 1) if a.get("private") else mode


def alb_ua_name(ua):
    """看過的手機叫什麼：機型＋瀏覽器（看不出來就寫電腦、手機）"""
    ua = ua or ""
    dev = "iPhone" if "iPhone" in ua else "iPad" if "iPad" in ua else ""
    if not dev and "Android" in ua:
        m = re.search(r"Android [\d.]+;(?: [a-z]{2}[-_][A-Za-z]{2};)? ([^;)]+?)(?: Build/[^;)]*)?\)", ua)
        dev = m[1].strip() if m and m[1].strip() not in ("K", "wv") else "Android 手機"
    if not dev:
        dev = "Mac" if "Macintosh" in ua else "Windows 電腦" if "Windows" in ua else "Linux 電腦" if "Linux" in ua else "裝置"
    for k, n in (("Line/", "LINE"), ("Instagram", "Instagram"), ("FBAN", "Facebook"), ("FB_IAB", "Facebook"), ("MicroMessenger", "微信"),
                 ("Barcelona", "Threads"), ("musical_ly", "抖音／TikTok"), ("BytedanceWebview", "抖音／TikTok"), ("Telegram", "Telegram"), (" GSA/", "Google App"),
                 ("EdgA/", "Edge"), ("EdgiOS/", "Edge"), ("Edg/", "Edge"), ("OPR/", "Opera"), ("OPT/", "Opera"), ("OPX/", "Opera"), ("Vivaldi/", "Vivaldi"),
                 ("YaBrowser/", "Yandex"), ("DuckDuckGo/", "DuckDuckGo"), ("Ddg/", "DuckDuckGo"),
                 ("SamsungBrowser", "三星瀏覽器"), ("HuaweiBrowser", "華為瀏覽器"), ("MiuiBrowser", "小米瀏覽器"), ("HeyTapBrowser", "OPPO 瀏覽器"),
                 ("VivoBrowser", "vivo 瀏覽器"), ("UCBrowser", "UC 瀏覽器"), ("QQBrowser", "QQ 瀏覽器"), ("Firefox/", "Firefox"), ("FxiOS", "Firefox"),
                 ("CriOS", "Chrome"), ("Chrome/", "Chrome"), ("Safari/", "Safari")):
        if k in ua:
            return f"{dev}・{n}"[:60]
    return dev[:60]


def alb_dev_tok(h, a):
    d = a.get("_demo")
    if d:                                              # 範例預覽：照片鑰匙用這次預覽自己的代碼，不動這個瀏覽器原本的
        return d["tok"]
    for part in (h.headers.get("Cookie") or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == f"vsad_{a['id']}" and re.fullmatch(r"[0-9a-f]{32}", v):
            return v
    return ""


def alb_dev_hash(tok):
    return hashlib.sha256(tok.encode()).hexdigest()[:24]


ALB_E = os.environ.get("SENTINEL_ALB_E", "1") != "0"     # 照片加密傳送（測試可關掉）
ALB_KEY_ROT = 86400                                       # 照片解密鑰匙每天自動輪換一次（換密碼也會立刻失效）
ALB_WEBVIEW_UA = re.compile(r"Line/|FBAN|FBAV|Instagram|MicroMessenger|Threads|Twitter|Snapchat|KAKAOTALK|BytedanceWebview|TikTok|;\s*wv\)", re.I)
ALB_CSP = ("; default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'"
           "; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self'"
           "; connect-src 'self'; worker-src 'self'; form-action 'self'; object-src 'none'; base-uri 'none'")


def alb_webview(h):
    """是不是不支援背景解密的 App 內建瀏覽器（像 LINE、FB、IG、微信）"""
    return bool(ALB_WEBVIEW_UA.search(h.headers.get("User-Agent") or ""))


def alb_key_ep():
    return int(time.time() // ALB_KEY_ROT)


def alb_kid(th, ep):
    return f"{th[:8] or '0'}-{ep}"


def alb_ekey(a, th, ep=None):
    """這支手機看這本相簿的照片鑰匙（AES-256-GCM）：每天輪換、換密碼立即作廢"""
    ep = alb_key_ep() if ep is None else ep
    pw = (a.get("pw") or {}).get("h", "")[:16]
    return hmac.new((a["k"] + "|e").encode(), f"{a['id']}|{th}|{ep}|{pw}".encode(), hashlib.sha256).digest()


def alb_pl_val(a, th):
    return hmac.new((a["k"] + "|pl").encode(), (a["id"] + "|" + th).encode(), hashlib.sha256).hexdigest()[:32]


def alb_th(h, a):
    tok = alb_dev_tok(h, a)
    return alb_dev_hash(tok) if tok else ""


def alb_plain_cookie(a):
    return ("vsap_demo_" if a.get("_demo") else "vsap_") + a["id"]


def alb_plain_ok(h, a, th):
    """只有真的不能在背景解開的 App 內建瀏覽器（例如 LINE）才允許明文傳圖，一般瀏覽器一律強制加密"""
    if a.get("private") or not alb_webview(h):
        return False
    for part in (h.headers.get("Cookie") or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == alb_plain_cookie(a):
            return alb_eq(v, alb_pl_val(a, th))
    return False


def alb_media_ok(h, a):
    """影片、原況照片、背景音樂：擋掉跨站讀取；不開放下載的相簿也擋掉直接開分頁下載"""
    sfs = h.headers.get("Sec-Fetch-Site") or ""
    if sfs in ("cross-site", "same-site"):
        return False
    if alb_dl(a) == 0:
        sfd = h.headers.get("Sec-Fetch-Dest") or ""
        sfm = h.headers.get("Sec-Fetch-Mode") or ""
        if sfd in ("document", "iframe", "object", "embed") or sfm == "navigate":
            return False
    return True


def _alb_sec_headers(h, csp="frame-ancestors 'none'"):
    """直接走 send_response 的圖片／串流／ZIP 共用安全標頭"""
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("X-Frame-Options", "DENY")
    h.send_header("Referrer-Policy", "no-referrer")
    if csp:
        h.send_header("Content-Security-Policy", csp)
    if isinstance(getattr(h, "connection", None), ssl.SSLSocket):
        h.send_header("Strict-Transport-Security", "max-age=63072000; includeSubDomains")


def alb_img_out(h, a, b, ct, own=False):
    """看的照片一律加密送出（album-sw.js 在看的人的瀏覽器裡解開）；直接抓網址、用下載工具拿到的是亂碼"""
    extra = []
    if a.get("private") and not own and not (ALB_E and _seal_lib()):
        return h.send(503, '{"error":"照片加密暫時無法使用"}') or True
    if ALB_E and not own and _seal_lib():
        th = alb_th(h, a)
        if not alb_plain_ok(h, a, th):
            ep = alb_key_ep()
            iv = secrets.token_bytes(12)
            aad = urllib.parse.urlsplit(h.path).path.encode()
            b = iv + _gcm(False, alb_ekey(a, th, ep), iv, b, aad)
            extra = [("X-Alb-E", alb_kid(th, ep)), ("X-Alb-T", ct)]
            if not a.get("pw") and not a.get("private") and not a.get("_demo"):
                extra.append(("X-Alb-Mem", "1"))
            ct = "application/octet-stream"
    h.send_response(200)
    h.send_header("Content-Type", ct)
    h.send_header("Content-Length", str(len(b)))
    h.send_header("Cache-Control", "no-store")
    h.send_header("Vary", "Cookie")
    _alb_sec_headers(h)
    for k, v in extra:
        h.send_header(k, v)
    h.end_headers()
    try:
        h.wfile.write(b)
    except (BrokenPipeError, ConnectionResetError, OSError):
        h.close_connection = True
    return True


def alb_dev_check(h, a, register):
    """這支手機能不能看；register＝打開相簿那一下（要記下來、可能佔一個名額）。回傳 (能不能看, 原因, 要給的新 cookie)"""
    if a.get("_demo"):                              # 主人開的範例預覽：不佔名額、不算次數
        return True, "", ""
    tok, new = alb_dev_tok(h, a), ""
    lim = a.get("dev") or 0
    strict = bool(a.get("private") or lim or a.get("ban") or a.get("lock"))
    if not tok:
        if not register:
            return not strict, "full", ""
        tok = new = secrets.token_hex(16)
    th = alb_dev_hash(tok)
    if th in (a.get("ban") or []):
        return False, "ban", ""
    if th in (a.get("lock") or {}):                    # 按了截圖鍵被鎖住：等主人解除
        return False, "lock", ""
    if not register:
        return (not strict) or th in (a.get("devs") or {}), "full", ""
    now = time.time()
    with ALB_LOCK:
        all_ = alb_all()
        b = all_.get(a["id"])
        if not b:
            return False, "gone", ""
        devs = b.setdefault("devs", {})
        d = devs.get(th)
        dirty = False
        if not d:
            if lim and len(devs) >= lim:
                return False, "full", new
            d = devs[th] = {"n": alb_ua_name(h.headers.get("User-Agent")), "t0": now, "t": 0, "c": 0}
            dirty = True
            if len(devs) > ALB_DEVKEEP:
                for k in sorted((x for x in devs if x != th), key=lambda x: devs[x].get("t", 0))[:len(devs) - ALB_DEVKEEP]:   # 剛打開的這支不能被擠掉
                    devs.pop(k, None)
                    (b.get("lock") or {}).pop(k, None)
        if now - d.get("t", 0) > 1800:                 # 半小時內同一支再打開不重算
            d["c"] = d.get("c", 0) + 1
            b["views"] = b.get("views", 0) + 1
            dirty = True
        if dirty or now - d.get("t", 0) >= 60:         # 一分鐘內同一支重刷不重複寫硬碟
            d["t"] = b["last"] = now
            try:
                alb_save(all_)
            except OSError:
                pass
        else:
            d["t"] = b["last"] = now
    return True, "", new


def alb_own_val(a, exp):
    exp = int(exp)
    return f"{exp}.{hmac.new((a['k'] + '|own').encode(), (a['id'] + '|' + str(exp)).encode(), hashlib.sha256).hexdigest()[:32]}"


def alb_own_ok(h, a):
    """主人挑照片時看小圖（帶短時間的通行證，不用密碼、不佔手機名額）"""
    v = (urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).get("own") or [""])[0]
    exp = v.split(".")[0]
    return alb_exp_ok(exp) and alb_eq(v, alb_own_val(a, exp))


ALB_FONT = {"f": None}


def alb_font(text):
    """浮水印用的字型（主機上要有；中文要有中文字型）；沒有就回空字串"""
    if ALB_FONT["f"] is None:
        f = {"cjk": "", "any": ""}
        env = os.environ.get("SENTINEL_ALB_FONT")
        if env is not None:
            f = {"cjk": env, "any": env}
        else:
            try:
                r = subprocess.run(["fc-list", ":lang=zh-tw", "file"], capture_output=True, text=True, timeout=10)
                fs = sorted(x.split(":")[0].strip() for x in r.stdout.splitlines() if x.strip())
                f["cjk"] = next((x for x in fs if re.search(r"(?i)(sans|hei|gothic)", x)), fs[0] if fs else "")
                r = subprocess.run(["fc-match", "-f", "%{file}", "sans:bold"], capture_output=True, text=True, timeout=10)
                f["any"] = f["cjk"] or r.stdout.strip()
            except (OSError, subprocess.SubprocessError):
                pass
        ALB_FONT["f"] = f
    f = ALB_FONT["f"]
    font = f["any"] if text.isascii() else f["cjk"]
    return font if font and os.path.exists(font) and "'" not in font and ":" not in font else ""


def alb_wm_bake(a):
    """浮水印能不能直接印在照片上（要主機上的 ffmpeg 和字型；在雲端硬碟容器裡做的看不到主機的字型）"""
    wm = a.get("wm") or ""
    ff = alb_ff()
    return bool(wm and ff and not ff[1] and alb_font(wm))


def alb_photos_in(p):
    out = []
    try:
        with os.scandir(p) as it:
            for e in it:
                if e.name.startswith(".") or os.path.splitext(e.name)[1].lower() not in ALB_EXT | ALB_EXT2 | ALB_VID:
                    continue
                try:
                    if e.is_file(follow_symlinks=False):
                        st = e.stat(follow_symlinks=False)
                        out.append((e.name, st.st_size, int(st.st_mtime)))
                except OSError:
                    pass
    except OSError:
        pass
    return out


def alb_photos_deep(p, cap=ALB_MAX, depth=6):
    """資料夾和底下各層子資料夾的照片、影片（檔名帶著子資料夾路徑）；跳過隱藏的、朋友放的、捷徑"""
    out, todo = [], [("", p, 0)]
    while todo and len(out) < cap:
        rel, d, lv = todo.pop(0)
        out += [(rel + n, sz, mt) for n, sz, mt in alb_photos_in(d)]
        if lv >= depth:
            continue
        try:
            with os.scandir(d) as it:
                subs = sorted((e.name for e in it if not e.name.startswith(".") and e.name != ALB_UPDIR
                               and e.is_dir(follow_symlinks=False)), key=str.lower)
        except OSError:
            continue
        todo += [(f"{rel}{n}/", os.path.join(d, n), lv + 1) for n in subs]
    return out[:cap]


def alb_up_files(p):
    """朋友放的：相簿資料夾裡「朋友放的／某人／」的照片、影片（檔名帶著這兩層）"""
    out, root = [], os.path.join(p, ALB_UPDIR)
    try:
        with os.scandir(root) as it:
            subs = [e for e in it if not e.name.startswith(".") and e.is_dir(follow_symlinks=False)]
    except OSError:
        return out
    for e in subs:
        out += [(f"{ALB_UPDIR}/{e.name}/{n}", sz, mt) for n, sz, mt in alb_photos_in(e.path)]
    return out


def alb_uq(a):
    v = a.get("uq", 1)
    return v if v in ALB_UQ else 1


def alb_up_used(a, th=""):
    """朋友總共放了多少、這支手機放了多少（位元組）"""
    sub = (a.get("ufd") or {}).get(th) if th else None
    tot = mine = 0
    for m in (alb_index(a, scan=False).get("ph") or {}).values():
        w = alb_up_who(m.get("n", ""))
        if w:
            tot += m.get("sz", 0)
            if sub and w == sub:
                mine += m.get("sz", 0)
    return tot, mine


def alb_up_who(n):
    """朋友放的檔案是誰的資料夾（不是朋友放的回空字串）"""
    k = n.split("/")
    return k[1] if len(k) == 3 and k[0] == ALB_UPDIR else ""


def alb_up_folder(a, th, who):
    """這支手機的資料夾名稱：第一次放照片時照名字取，名字一樣的別支手機加編號"""
    ufd = a.setdefault("ufd", {})
    if th in ufd:
        return ufd[th]
    base = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|\u200b-\u200f\u202a-\u202e\u2066-\u2069]', "", who).strip().lstrip(".")[:20] or "朋友"
    p = alb_path(a["dir"]) or ""
    for k, v in list(ufd.items()):                     # 資料夾已經被整理掉的：名字讓出來（那支手機下次放再重取）
        if not os.path.isdir(os.path.join(p, ALB_UPDIR, v)):
            ufd.pop(k)
    used, n, k = set(ufd.values()), base, 2
    while n in used:
        n, k = f"{base} {k}", k + 1
    ufd[th] = n
    return n


def alb_folders(rel):
    """資料夾裡的子資料夾（各有幾張照片），給網頁選"""
    p = alb_path(rel)
    if not p:
        return None
    root = alb_root()
    subs = []
    try:
        with os.scandir(p) as it:
            for e in it:
                if e.name.startswith(".") or not e.is_dir(follow_symlinks=False):
                    continue
                n = len(alb_photos_deep(e.path))
                try:
                    with os.scandir(e.path) as it2:
                        more = any(x.is_dir(follow_symlinks=False) and not x.name.startswith(".") for x in it2)
                except OSError:
                    more = False
                subs.append({"name": e.name, "n": n, "sub": more})
    except OSError:
        pass
    subs.sort(key=lambda x: x["name"].lower())
    rel = os.path.relpath(p, root).replace(os.sep, "/")
    return {"dir": "" if rel == "." else rel, "n": len(alb_photos_deep(p)), "subs": subs[:500]}


def alb_new_code():
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(10))


ALB_PV = {"dl": 0, "loc": False, "shy": True, "snap": True}      # 私人分享打開時改成最強的設定；關掉時改回打開前的（ALB_PV0 是新建就私人的相簿的「原本」）
ALB_PV0 = {"dl": 2, "loc": True, "shy": True, "snap": False}


def alb_gen_pw():
    """私人分享的密碼：主機產生 16 位，一定有大寫、小寫、數字、符號；去掉 0 O 1 l I 這些容易看錯的，符號只用手機好打、貼到 LINE 不會壞的"""
    up, lo, dg, sy = "ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnpqrstuvwxyz", "23456789", "!@#$%&*?-_+="
    r = secrets.SystemRandom()
    c = [r.choice(up), r.choice(lo), r.choice(dg), r.choice(sy)] + [r.choice(up + lo + dg + sy) for _ in range(12)]
    r.shuffle(c)
    return "".join(c)


def alb_pw_hash(pw):
    salt = os.urandom(16)
    return {"s": salt.hex(), "h": hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200000).hex()}


def alb_pw_ok(a, pw):
    p = a.get("pw")
    if not p:
        return True
    try:
        h = hashlib.pbkdf2_hmac("sha256", str(pw or "").encode(), bytes.fromhex(p["s"]), 200000).hex()
    except (ValueError, KeyError, TypeError):
        return False
    return hmac.compare_digest(h, p["h"])


def alb_hid(a):
    """朋友看不到的：主人挑掉的、朋友上傳還沒確認的"""
    return set(a.get("hide") or []) | set(a.get("pend") or [])


def alb_up(a):
    v = a.get("up", 0)
    return v if v in ALB_UPS else 0


def alb_sniff(head, ext):
    """上傳的檔案真的是照片、影片嗎（看檔頭，不看副檔名）"""
    if head[:2] == b"\xff\xd8":
        return ext in (".jpg", ".jpeg")
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return ext == ".png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return ext == ".gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ext == ".webp"
    if head[4:8] == b"ftyp":
        return ext in (".heic", ".heif", ".avif", ".mp4", ".mov", ".m4v", ".3gp")
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return ext in (".webm", ".mkv")
    return False


def alb_up_name(p, name, ext="", dfd=None):
    """朋友上傳的檔名：拿掉怪字、保留驗證過的副檔名、不蓋掉原本的檔案"""
    stem0, ext0 = os.path.splitext(os.path.basename(str(name or "")))
    ext = (ext or ext0).lower()
    stem = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|\u200b-\u200f\u202a-\u202e\u2066-\u2069]', "", stem0).strip().lstrip(".")[:110]
    stem = stem or time.strftime("上傳-%Y%m%d-%H%M%S")
    for k in range(1, 1000):
        n = f"{stem}{'' if k == 1 else f' ({k})'}{ext}"
        try:
            if dfd is None:
                os.lstat(os.path.join(p, n))
            else:
                os.stat(n, dir_fd=dfd, follow_symlinks=False)
        except FileNotFoundError:
            return n
        except OSError:
            pass
    return f"{stem}-{secrets.token_hex(3)}{ext}"


def alb_up_note(a, th, who, pend):
    """朋友上傳：停下來一陣子才記一筆（一次放好幾張只通知一次）"""
    key = (a["id"], th)
    with ALB_LOCK:
        e = ALB["upev"].setdefault(key, {"n": 0})
        e["n"] += 1
        e.update(who=who, pend=pend, name=a["name"])
        if e.get("tm"):
            e["tm"].cancel()
        e["tm"] = threading.Timer(ALB_UP_EV, alb_up_flush, (key,))
        e["tm"].daemon = True
        e["tm"].start()


def alb_snap_lock(a, th):
    """鎖住按了截圖鍵的手機，記一筆（會傳 Telegram）；已經鎖住或未登記的裝置不重記、不擠掉既有名單"""
    with ALB_LOCK:
        all_ = alb_all()
        b = all_.get(a["id"])
        devs = (b or {}).get("devs") or {}
        if not b or th not in devs or th in (b.get("ban") or []) or th in (b.get("lock") or {}):
            return False
        lk = b.setdefault("lock", {})
        lk[th] = time.time()
        while len(lk) > 200:
            lk.pop(min(lk, key=lk.get))
        nm = devs.get(th) or {}
        who = nm.get("nm") or nm.get("n") or "一支手機"
        try:
            alb_save(all_)
        except OSError:
            return False
    COL.add_event("warn", f"相簿截圖：{who} 在「{b['name']}」按了截圖，已鎖住")
    return True


def alb_dev_clean(d):
    """朋友那頁送來的型號、系統、瀏覽器、螢幕：只收短字，拿掉控制字元和角括號"""
    if not isinstance(d, dict):
        return {}
    cl = lambda v, n: re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069<>]", "", str(v or ""))[:n].strip()
    i = {k: cl(d.get(k), n) for k, n in (("m", 48), ("os", 24), ("br", 24), ("sc", 16))}
    return {k: v for k, v in i.items() if v}


def alb_req_state(a, th):
    """這台請求放行到哪了：wait 等主人、no 被拒絕（一天內不能再送）、"" 還沒送或可以再送"""
    r = (a.get("req") or {}).get(th) or {}
    if r.get("st") == "no" and time.time() - r.get("t", 0) < ALB_REQ[2]:
        return "no"
    return "wait" if r.get("st") == "wait" else ""


def alb_req_post(h, a, th, d):
    """名額滿了的裝置請求放行：記一筆、傳 Telegram；同一台一小時一次、被拒絕的一天後才能再送、每本最多 20 個"""
    now = time.time()
    with ALB_LOCK:
        all_ = alb_all()
        b = all_.get(a["id"])
        if not b:
            return 404, {"ok": False}
        if th in (b.get("devs") or {}):
            return 200, {"ok": True, "in": True}               # 已經放行了
        if th in (b.get("ban") or []) or th in (b.get("lock") or {}):
            return 403, {"ok": False, "message": "這台裝置不能請求"}
        rq = b.setdefault("req", {})
        r = rq.get(th) or {}
        if r.get("st") == "no" and now - r.get("t", 0) < ALB_REQ[2]:
            return 429, {"ok": False, "st": "no", "message": "等待管理員核准"}
        if r.get("st") == "wait" and now - r.get("t", 0) < ALB_REQ[1]:
            return 200, {"ok": True, "st": "wait"}             # 一小時內送過：不重送通知
        if th not in rq and len([x for x in rq.values() if x.get("st") == "wait"]) >= ALB_REQ[0]:
            return 429, {"ok": False, "message": "申請次數過多，請稍後再試"}
        nm = alb_ua_name(h.headers.get("User-Agent"))
        rq[th] = {"n": nm, "i": alb_dev_clean(d.get("i") if isinstance(d, dict) else None), "t": now, "st": "wait"}
        while len(rq) > ALB_REQ[0] * 2:                         # 舊的拒絕紀錄先清
            rq.pop(min(rq, key=lambda k: (rq[k].get("st") == "wait", rq[k].get("t", 0))))
        try:
            alb_save(all_)
        except OSError:
            return 503, {"ok": False, "message": "暫時存不了，請稍後再試"}
        name = b["name"]
    m = (rq[th]["i"].get("m") or nm)[:40]
    COL.add_event("info", f"相簿請求：{m} 想看「{name}」，名額已滿，到相簿分享放行")
    return 200, {"ok": True, "st": "wait"}


def alb_dev_info(a, th, d):
    """朋友那頁送來這台的型號、系統、瀏覽器、螢幕（主人「看過的設備」看得到）；只收短字，拿掉控制字元"""
    if not isinstance(d, dict):
        return False
    i = alb_dev_clean(d)
    now = time.time()
    with ALB_LOCK:
        all_ = alb_all()
        dv = ((all_.get(a["id"]) or {}).get("devs") or {}).get(th)
        if not dv:
            return False
        if dv.get("i") != i:
            dk = (a["id"], th)
            if now - ALB["di_t"].get(dk, 0) < 5:
                return True
            ALB["di_t"][dk] = now
            if len(ALB["di_t"]) > 5000:
                ALB["di_t"] = {k: v for k, v in ALB["di_t"].items() if now - v < 60}
            dv["i"] = i
            try:
                alb_save(all_)
            except OSError:
                return False
    return True


def alb_up_flush(key):
    with ALB_LOCK:
        e = ALB["upev"].pop(key, None)
    if e and e["n"]:
        COL.add_event("info", f"相簿上傳：{e['who']} 在「{e['name']}」放了 {e['n']} 個" + ("，等你確認" if e["pend"] else ""))


def alb_up_dirfd(p, sub):
    """打開「朋友放的/名字」資料夾（沒有就建），回傳資料夾 fd；中間任何一層是捷徑就回 None"""
    fds = []
    try:
        fds.append(os.open(p, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW))
        for name in (ALB_UPDIR, sub):
            if not name or "/" in name or name in (".", ".."):
                raise OSError("資料夾名稱不對")
            try:
                os.mkdir(name, 0o755, dir_fd=fds[-1])
                if os.geteuid() == 0:
                    os.chown(name, 1000, 1000, dir_fd=fds[-1], follow_symlinks=False)
            except FileExistsError:
                pass
            fds.append(os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fds[-1]))
        return fds.pop()
    except OSError:
        return None
    finally:
        for fd in fds:
            os.close(fd)


def alb_up_rmtmp(dfd, tmpn):
    try:
        os.remove(tmpn, dir_fd=dfd)
    except OSError:
        pass


def alb_upload(h, a, code):
    """朋友上傳一個檔案（POST /a/十碼/up?n=檔名&w=名字，內容就是檔案本身）"""
    h.close_connection = True                          # 上傳完（或沒收下）就斷線，沒讀的資料不會留在連線上
    mode = alb_up(a)
    ok, _, _ = alb_dev_check(h, a, False)
    tok = alb_dev_tok(h, a)
    if not mode:
        return 403, {"ok": False, "message": "上傳鎖定"}
    if not (alb_cookie_ok(h, a) and ok and tok and alb_dev_hash(tok) in (a.get("devs") or {})):   # 自己編的裝置代碼不算（不能換代碼繞過每人上限）
        return 403, {"ok": False, "message": "連線已過期，請重新開啟相簿再試一次"}
    th = alb_dev_hash(tok)
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query)
    who = alb_clean_txt((q.get("w") or [""])[0], ALB_TALK_MAX[1])
    if not who:
        return 400, {"ok": False, "message": "請先輸入你的名字"}
    if alb_has_link(who) or alb_has_code(who):
        return 400, {"ok": False, "message": "名字只能使用文字和表情符號"}
    try:
        n = int(h.headers.get("Content-Length") or -1)
    except ValueError:
        n = -1
    if n <= 0:
        return 411, {"ok": False, "message": "沒有檔案"}
    p = alb_path(a["dir"])
    if not p:
        return 404, {"ok": False, "message": "主機上找不到這本相簿的資料夾"}
    name = os.path.basename((q.get("n") or [""])[0])
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALB_EXT | ALB_VID or ext in ALB_VTS:
        return 415, {"ok": False, "message": "只能上傳照片和影片"}
    lim = ALB_UP_MAX if ext in ALB_VID else ALB_UP_PIC
    if n > lim:
        return 413, {"ok": False, "message": f"檔案太大（{'影片' if ext in ALB_VID else '照片'}最多 {lim >> 20} MB）"}
    with ALB_LOCK:                                     # 同時在放的：一本最多 ALB_UP_PAR 個、一支手機一次一個，空間先算進去
        fl = ALB["upfl"].setdefault(a["id"], {})
        if th in fl:
            return 429, {"ok": False, "message": "上一個檔案還在上傳中"}
        if len(fl) >= ALB_UP_PAR:
            return 429, {"ok": False, "message": "目前有多人正在上傳，請稍後再試"}
        busy = sum(fl.values())
        fl[th] = n
    try:
        return alb_upload_go(h, a, mode, th, who, n, p, name, ext, busy)
    finally:
        with ALB_LOCK:
            fl.pop(th, None)


def alb_upload_go(h, a, mode, th, who, n, p, name, ext, busy):
    tot, mine = alb_up_used(a, th)
    tot += busy
    cap = alb_uq(a) << 30
    if tot + n > cap:
        return 409, {"ok": False, "message": "相簿已滿，無法再上傳"}
    if mine + n > cap // 4:
        return 409, {"ok": False, "message": "你已達到上傳上限"}
    now = time.time()
    with ALB_LOCK:
        upd = (alb_all().get(a["id"]) or {}).get("upd") or {}
        today = sum(1 for u in upd.values() if u.get("by") == th and now - u.get("t", 0) < 86400)
    if today >= ALB_UP_DAY:
        return 429, {"ok": False, "message": "已達今日上傳上限，請明天再試"}
    if len(alb_index(a, scan=False).get("ph") or {}) >= ALB_MAX:
        return 409, {"ok": False, "message": "相簿已滿，無法再上傳"}
    for d, keep in ((p, ALB_UP_SPARE), (DATA_DIR, ALB_UP_HOST)):    # 雲端硬碟、主機本身都要留空間
        try:
            st = os.statvfs(d)
            if st.f_bavail * st.f_frsize - n < keep:
                return 507, {"ok": False, "message": "相簿已滿，無法再上傳"}
        except OSError:
            pass
    with ALB_LOCK:
        all_ = alb_all()
        b = all_.get(a["id"])
        if not b:
            return 404, {"ok": False, "message": "這本相簿已經看不到了"}
        sub = alb_up_folder(b, th, who)
        alb_save(all_)
    dfd = alb_up_dirfd(p, sub)                         # 一層一層開資料夾、不跟著捷徑走：資料夾被偷換成捷徑也寫不到別的地方
    if dfd is None:
        return 500, {"ok": False, "message": "上傳失敗，請再試一次"}
    tmpn = f".vsup-{secrets.token_hex(6)}.part"
    try:
        fd = os.open(tmpn, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
        try:
            if os.geteuid() == 0:
                os.fchown(fd, 1000, 1000)              # 雲端硬碟程式用 1000 在跑，要是它的才改得動
        except OSError:
            pass
        left, head = n, b""
        with os.fdopen(fd, "wb") as f:
            while left:
                b = h.rfile.read(min(left, 1 << 20))
                if not b:
                    raise OSError("斷線了")
                if len(head) < 32:
                    head += b[:32 - len(head)]
                    if len(head) >= 12 and not alb_sniff(head, ext):
                        raise ValueError("不是照片或影片")
                f.write(b)
                left -= len(b)
        if not alb_sniff(head, ext):
            raise ValueError("不是照片或影片")
        with ALB_LOCK:
            final = alb_up_name("", name, ext, dfd)
            os.rename(tmpn, final, src_dir_fd=dfd, dst_dir_fd=dfd)
        final = f"{ALB_UPDIR}/{sub}/{final}"
    except ValueError as e:
        h.close_connection = True
        alb_up_rmtmp(dfd, tmpn)
        return 415, {"ok": False, "message": str(e)}
    except OSError:
        h.close_connection = True
        alb_up_rmtmp(dfd, tmpn)
        return 500, {"ok": False, "message": "上傳失敗，請再試一次"}
    except BaseException:
        alb_up_rmtmp(dfd, tmpn)
        raise
    finally:
        try:
            os.close(dfd)
        except OSError:
            pass
    pid = alb_pid(final)
    m = alb_meta(os.path.join(p, final))
    m.update(n=final, sz=n, mt=int(os.path.getmtime(os.path.join(p, final))))
    bad = ""
    if not m.get("vid") and m.get("w", 0) * m.get("h", 0) > ALB_UP_PX:
        bad = "照片太大（最多 1 億像素）"                   # 炸彈圖：檔案小、解開很大
    elif alb_ff():                                     # 真的打開一次：做不出小圖就不是照片、影片
        if os.path.splitext(final)[1].lower() in (".gif", ".png", ".webp"):
            m["anim"] = alb_anim(os.path.join(p, final))
        with ALB_GEN:
            if not alb_make(a, pid, m):
                bad = "打不開這個檔案"
    if bad:
        try:
            os.remove(os.path.join(p, final))
        except OSError:
            pass
        return 415, {"ok": False, "message": bad}
    with ALB_LOCK:
        all_ = alb_all()
        b = all_.get(a["id"])
        if b:
            b.setdefault("upd", {})[pid] = {"by": th, "n": who, "t": now, "f": final}
            if mode == 1:
                b["pend"] = (b.get("pend") or [])[-(ALB_MAX - 1):] + [pid]
            alb_save(all_)
            a = b
    try:
        alb_index(a)
    except Exception:  # noqa: BLE001
        pass
    alb_kick(a["id"])
    alb_up_note(a, th, who, mode == 1)
    return 200, {"ok": True, "i": pid, "pend": mode == 1}


def alb_up_del(h, a):
    """朋友刪掉自己放的那張"""
    ok, _, _ = alb_dev_check(h, a, False)
    tok = alb_dev_tok(h, a)
    if not (alb_cookie_ok(h, a) and ok and tok):
        return 403, {"ok": False, "message": "連線已過期，請重新開啟相簿再試一次"}
    raw = h.read_body(1024)
    if raw is None:
        return 400, {"ok": False, "message": "請求格式不對"}
    pid = str(h.jbody(raw).get("del") or "")
    th = alb_dev_hash(tok)
    with ALB_LOCK:
        all_ = alb_all()
        b = all_.get(a["id"])
        u = ((b or {}).get("upd") or {}).get(pid)
        if not (b and u and u.get("by") == th):
            return 403, {"ok": False, "message": "只能刪自己放的"}
        if not alb_up_drop(b, [pid]):
            return 404, {"ok": False, "message": "已經不在了"}
        b["upd"].pop(pid, None)
        b["pend"] = [x for x in b.get("pend") or [] if x != pid]
        alb_save(all_)
    try:
        alb_index(b)
    except Exception:  # noqa: BLE001
        pass
    return 200, {"ok": True}


def alb_up_drop(a, pids):
    """刪掉朋友上傳的檔案（主人不要、或朋友刪自己的）"""
    p = alb_path(a["dir"])
    idx = alb_index(a, scan=False).get("ph") or {}
    gone = []
    for pid in pids:
        m = idx.get(pid)
        u = (a.get("upd") or {}).get(pid)
        if not (m and u and p) or m.get("n") != u.get("f"):    # 只刪朋友上傳的那個檔案
            continue
        for fn in [m["n"]] + ([m["lv"]["n"]] if m.get("lv") else []):
            try:
                os.remove(os.path.join(p, fn))
            except OSError:
                pass
        if alb_up_who(m["n"]):                         # 那個人的資料夾空了就拿掉
            try:
                os.rmdir(os.path.join(p, os.path.dirname(m["n"])))
            except OSError:
                pass
        gone.append(pid)
    return gone


def alb_clean_name(s, dflt=""):
    s = re.sub(r"[\x00-\x1f<>]", "", str(s or "")).strip()[:ALB_NAME]
    return s or str(dflt or "")[:ALB_NAME]


def alb_add(d):
    p = alb_path(d.get("dir"))
    if not p:
        return False, "找不到這個資料夾", {}
    n = len(alb_photos_deep(p))
    if not n:
        return False, "這個資料夾裡沒有照片", {}
    if "private" in d and not isinstance(d["private"], bool):
        return False, "私人分享設定格式不對", {}
    private = d.get("private", True)
    raw_s = d.get("secs")
    secs = (int(raw_s) if raw_s is not None and raw_s != "" and not isinstance(raw_s, bool)
            and str(raw_s).isdigit() and int(raw_s) in ALB_TIMES else ALB_TIMES[0 if private else 1])
    pw = alb_gen_pw() if private else str(d.get("pw") or "")   # 私人分享一律主機產生密碼
    if pw and not 4 <= len(pw) <= 64:
        return False, "密碼要 4～64 個字", {}
    now = time.time()
    root = alb_root()
    dev_v, up_v, uq_v = d.get("dev"), d.get("up"), d.get("uq")
    a = {"id": secrets.token_hex(6), "code": alb_new_code(), "name": alb_clean_name(d.get("name"), os.path.basename(p) or "相簿"),
         "dir": os.path.relpath(p, root).replace(os.sep, "/"), "pw": alb_pw_hash(pw) if pw else None, "exp": now + secs if secs else 0,
         "t0": now, "private": private, "loc": d.get("loc", not private) is True,
         "dl": alb_dl({"dl": d.get("dl", 0 if private else 2), "private": private}), "views": 0, "last": 0,
         "k": secrets.token_hex(16), "dev": dev_v if not isinstance(dev_v, bool) and dev_v in ALB_DEVS else 0, "devs": {}, "ban": [], "hide": [],
         "wm": alb_clean_wm(d.get("wm")), "talk": d.get("talk", True) is not False, "shy": d.get("shy", True) is not False, "snap": d.get("snap") is True, "lock": {},
         "up": up_v if not isinstance(up_v, bool) and up_v in ALB_UPS else 0, "upd": {}, "pend": [], "uq": uq_v if not isinstance(uq_v, bool) and uq_v in ALB_UQ else 1}
    if private:
        a["pwt"], a["pv0"] = pw, dict(ALB_PV0)                 # 密碼原文跟網址一樣加密存著，主人隨時能複製；關掉私人分享時設定回到一般分享的樣子
    if private and a["wm"] and not alb_wm_bake(a):
        return False, "主機目前無法把這個浮水印印在照片上", {}
    if a["dir"] == ".":
        a["dir"] = ""
    with ALB_LOCK:
        all_ = alb_all()
        if len(all_) >= 100:
            return False, "相簿太多了，先收回幾本", {}
        all_[a["id"]] = a
        alb_save(all_)
    try:
        alb_index(a)                                   # 先把照片清單做好（只讀檔頭，很快），網頁馬上看得到幾張、封面
    except Exception as e:  # noqa: BLE001
        log(f"相簿照片清單做不出來（{str(e)[:120]}）")
    alb_kick(a["id"])
    log(f"分享相簿「{a['name']}」（{n} 張）")
    return True, "好了", {"id": a["id"]}


def alb_clean_wm(s):
    return re.sub(r"[\x00-\x1f\x7f]", "", str(s or "")).strip()[:24]


def alb_edit(d):
    regen = False
    pw, pw_h = "", None
    if "private" in d and not isinstance(d["private"], bool):
        return False, "私人分享設定格式不對"
    gen = alb_gen_pw() if d.get("private") is True or d.get("pwnew") is True else ""
    gen_h = alb_pw_hash(gen) if gen else None              # 可能用得到的新密碼先在鎖外算好
    if "pw" in d:
        pw = str(d.get("pw") or "")
        if pw and not 4 <= len(pw) <= 64:
            return False, "密碼要 4～64 個字"
        pw_h = alb_pw_hash(pw) if pw else None             # 密碼雜湊在鎖外算，避免卡住其他相簿請求
    with ALB_LOCK:
        all_ = alb_all()
        a = all_.get(str(d.get("id") or ""))
        if not a:
            return False, "這本已經收回了"
        private = d.get("private", bool(a.get("private")))
        wm = alb_clean_wm(d["wm"]) if "wm" in d else a.get("wm", "")
        on, off = private and not a.get("private"), not private and a.get("private")
        if private and "pw" in d:
            return False, "私人分享的密碼由主機產生，要換就按「換一組」"
        if private and wm and ("private" in d or "wm" in d) and not alb_wm_bake({"wm": wm}):
            return False, "主機目前無法把這個浮水印印在照片上"
        if "name" in d:
            a["name"] = alb_clean_name(d.get("name"), a["name"])
        if "intro" in d:                                   # 相簿介紹：可以換行，最多空一行
            t = re.sub(r"[\x00-\x09\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", " ", str(d.get("intro") or ""))
            t = re.sub(r"\n{3,}", "\n\n", "\n".join(re.sub(r"[ \t]+", " ", x).strip() for x in t.replace("\r", "").split("\n"))).strip()[:ALB_INTRO]
            if alb_has_link(t):
                return False, "介紹不能放連結"
            a["intro"] = t
        if on:                                            # 打開：記下原本的設定，改成最強，主機產生新密碼
            a["pv0"] = {**{k: a.get(k, ALB_PV0[k]) for k in ALB_PV}, "pw": a.get("pw"), "pwt": a.get("pwt")}
            a.update(ALB_PV)
            a["pw"], a["pwt"], a["k"] = gen_h, gen, secrets.token_hex(16)
        elif off:                                         # 關掉：被私人分享改掉的改回去（打開期間自己改過的照留），密碼回到原本的
            pv = a.pop("pv0", None) or {}
            for k, f in ALB_PV.items():
                if k in pv and a.get(k) == f:
                    a[k] = pv[k]
            if "pw" in pv:
                a["pw"], a["k"] = pv["pw"], secrets.token_hex(16)
                a["pwt"] = pv.get("pwt")
                if not a["pwt"]:
                    a.pop("pwt", None)
        elif private and d.get("pwnew") is True:          # 換一組：舊的立刻失效
            a["pw"], a["pwt"], a["k"] = gen_h, gen, secrets.token_hex(16)
        if "private" in d:
            a["private"] = private
            a["dl"] = alb_dl(a)
        if "loc" in d:
            a["loc"] = bool(d["loc"])
        if "talk" in d:
            a["talk"] = bool(d["talk"])
        if "shy" in d:
            a["shy"] = bool(d["shy"])
        if "snap" in d:
            a["snap"] = bool(d["snap"])
        if "unlock" in d:                                 # 解除截圖鎖住的手機
            (a.get("lock") or {}).pop(str(d["unlock"]), None)
        if "dl" in d:
            a["dl"] = alb_dl({"dl": d["dl"], "private": private})
        if not isinstance(d.get("uq"), bool) and d.get("uq") in ALB_UQ:
            a["uq"] = d["uq"]
        if "up" in d and not isinstance(d["up"], bool) and d["up"] in ALB_UPS:
            a["up"] = d["up"]
            if a["up"] == 2:                           # 改成直接放上去：等著確認的也一起放上去
                a["pend"] = []
        if isinstance(d.get("okup"), list):            # 主人確認朋友上傳的：放上去
            ok = set(map(str, d["okup"]))
            a["pend"] = [x for x in a.get("pend") or [] if x not in ok]
        if isinstance(d.get("noup"), list):            # 主人不要：刪掉檔案
            gone = set(alb_up_drop(a, [str(x) for x in d["noup"]][:ALB_MAX]))
            a["pend"] = [x for x in a.get("pend") or [] if x not in gone]
            for x in gone:
                (a.get("upd") or {}).pop(x, None)
            regen = regen or bool(gone)
        if "dev" in d and not isinstance(d["dev"], bool) and d["dev"] in ALB_DEVS:
            a["dev"] = d["dev"]
            devs = a.get("devs") or {}
            if a["dev"] and len(devs) > a["dev"]:          # 名額變少：留最近看的那幾支
                keep = set(sorted(devs, key=lambda x: -devs[x].get("t", 0))[:a["dev"]])
                for k in list(devs):
                    if k not in keep:
                        (a.get("lock") or {}).pop(k, None)
                a["devs"] = {k: devs[k] for k in devs if k in keep}
        if "kick" in d:                                   # 踢掉一支手機：之後這支打不開
            th = str(d["kick"])
            if th in (a.get("devs") or {}):
                dv = a["devs"].pop(th)
                (a.get("lock") or {}).pop(th, None)
                a["ban"] = (a.get("ban") or [])[-199:] + [th]
                bx = a.setdefault("banx", {})             # 踢掉的記名字，主人才認得出要恢復哪一台
                bx[th] = {"n": dv.get("n", ""), "nm": dv.get("nm", ""), "i": dv.get("i") or {}, "t": time.time()}
                for k in [k for k in bx if k not in a["ban"]] + sorted(bx, key=lambda k: bx[k].get("t", 0))[:max(0, len(bx) - 60)]:
                    bx.pop(k, None)
        if "unban" in d:                                  # 恢復踢掉的：再打開時重新佔一個名額
            th = str(d["unban"])
            a["ban"] = [x for x in a.get("ban") or [] if x != th]
            (a.get("banx") or {}).pop(th, None)
        if "allow" in d:                                  # 放行請求的裝置：名額滿了也放（主人自己決定）
            th = str(d["allow"])
            r = (a.get("req") or {}).pop(th, None)
            if r and th not in (a.get("ban") or []):
                a.setdefault("devs", {})[th] = {"n": r.get("n", ""), "i": r.get("i") or {}, "t0": time.time(), "t": 0, "c": 0, "ok": 1}
        if "deny" in d:                                   # 不放行：一天內這台不能再請求
            r = (a.get("req") or {}).get(str(d["deny"]))
            if r:
                r["st"], r["t"] = "no", time.time()
        if "hide" in d and isinstance(d["hide"], list):
            idx = alb_index(a, scan=False)
            a["hide"] = [x for x in d["hide"] if isinstance(x, str) and x in (idx.get("ph") or {})][:ALB_MAX]
        if "wm" in d:
            regen = regen or wm != (a.get("wm") or "")
            a["wm"] = wm
        if "pw" in d:
            a["pw"] = pw_h
            a.pop("pwt", None)                             # 自己打的密碼不留原文
            a["k"] = secrets.token_hex(16)                 # 換密碼：之前輸對的瀏覽器要重輸
        if "secs" in d and not isinstance(d["secs"], bool) and str(d["secs"]).isdigit() and int(d["secs"]) in ALB_TIMES:
            s = int(d["secs"])
            a["exp"] = time.time() + s if s else 0
            a["es"] = time.time()                          # 這次的期限從什麼時候算（朋友那頁畫剩下多少）
        if d.keys() & {"private", "loc", "dl", "dev", "pw", "pwnew", "secs", "hide", "noup", "wm"}:
            a["access_rev"] = secrets.token_hex(8)
        alb_save(all_)
    if isinstance(d.get("noup"), list):
        try:
            alb_index(a)
        except Exception:  # noqa: BLE001
            pass
    if a["loc"] or regen:
        alb_kick(a["id"])
    return True, "改好了"


def alb_del(aid):
    with ALB_LOCK:
        all_ = alb_all()
        a = all_.pop(str(aid or ""), None)
        if not a:
            return False, "這本已經收回了"
        for k in [k for k in ALB["upev"] if k[0] == a["id"]]:
            ev = ALB["upev"].pop(k, None)
            if ev and ev.get("tm"):
                ev["tm"].cancel()
        alb_save(all_)
    alb_kill(a["id"])
    with ALB_IDX_LOCK:
        ALB["idx"].pop(a["id"], None)
        ALB_SCAN_LOCKS.pop(a["id"], None)
    with ALB_CACHE_LOCK:
        ALB_QAK.pop(a["id"], None)
    try:
        os.remove(os.path.join(ALB_CACHE, f"idx-{a['id']}.json"))
    except OSError:
        pass
    with ALB_LOCK:
        if alb_talk_all().pop(a["id"], None) is not None:
            alb_talk_save()
    threading.Thread(target=alb_gc, daemon=True).start()
    log(f"收回相簿「{a['name']}」")
    return True, "收回了，連結已經打不開"


def alb_base():
    dom = C.get("DOMAIN")
    if dom:
        port = C.get("HTTPS_PORT") or "443"
        return f"https://{dom}" + ("" if port == "443" else f":{port}")
    return ""


def alb_list():
    out = []
    with ALB_LOCK:
        work = set(ALB["q"])                           # 背景正在做（或排著要做）的相簿
    for a in sorted(alb_all().values(), key=lambda x: -x.get("t0", 0)):
        idx = alb_index(a, scan=False)
        ph = idx.get("order") or []
        hid = alb_hid(a)
        pd, pt = alb_ready_n(a, idx)
        prog = {}
        if a["id"] in work:                            # 清單上顯示做到哪（照片做完才轉影片）
            if pd < pt:
                prog["pp"] = [pd, pt]
            else:
                vd, vt = alb_vready_n(a, idx)
                if vd < vt:
                    prog["vp"] = [vd, vt]
        out.append({**prog, "id": a["id"], "code": a["code"], "name": a["name"], "dir": a["dir"], "exp": a["exp"], "t0": a["t0"],
                    "pw": bool(a.get("pw")), "pwt": a.get("pwt", "") if a.get("private") else "", "private": bool(a.get("private")), "loc": a["loc"], "dl": alb_dl(a), "views": a.get("views", 0), "last": a.get("last", 0),
                    "n": len([x for x in ph if x not in hid]), "all": len(ph), "cv": alb_cover(a, idx), "ready": 1 if not pt else round(pd / pt, 2),
                    "dev": a.get("dev") or 0, "ndev": len(a.get("devs") or {}), "wm": a.get("wm") or "", "wmok": not a.get("wm") or alb_wm_bake(a),
                    "talk": a.get("talk", True), "shy": a.get("shy", True), "snap": bool(a.get("snap")), "nlock": len(a.get("lock") or {}), "nreq": len([x for x in (a.get("req") or {}).values() if x.get("st") == "wait"]), "mu": (idx.get("mu") or {}).get("n", ""), "up": alb_up(a), "intro": a.get("intro", ""),
                    "npend": len([x for x in a.get("pend") or [] if x in (idx.get("ph") or {})]),
                    "uq": alb_uq(a), "uused": alb_up_used(a)[0],
                    "nup": len([m for m in (idx.get("ph") or {}).values() if alb_up_who(m.get("n", "")) and not m.get("of")]),
                    "nv": len([x for x in ph if x not in hid and (idx.get("ph") or {}).get(x, {}).get("vid")]),
                    "nlk": sum(len(t.get("l") or []) for t in (alb_talk_all().get(a["id"]) or {}).values()),
                    "ncm": sum(len(t.get("c") or []) for t in (alb_talk_all().get(a["id"]) or {}).values())})
    return {"ok": True, "list": out, "base": alb_base(), "cloud": bool(alb_root()), "times": ALB_TIMES, "private_supported": True}


def alb_img_ct(b):
    """依檔頭分辨 WebP 或 JPEG（舊快取 JPEG 與新快取 WebP 皆相容）"""
    return "image/webp" if b and b[:4] == b"RIFF" and b[8:12] == b"WEBP" else "image/jpeg"


def alb_cover(a, idx):
    """主人清單的封面：直接帶小圖（有密碼的相簿用連結會被擋；別台主機也不用另外連）"""
    hid = alb_hid(a)
    order = [x for x in idx.get("order") or [] if x not in hid]
    for pid in order[:6]:
        m = (idx.get("ph") or {}).get(pid)
        if not m or m.get("bad"):
            continue
        fn = alb_cfile(alb_ckey(a, pid, m), "s")
        try:
            raw = sec_read(fn)
            return f"data:{alb_img_ct(raw)};base64," + base64.b64encode(raw).decode()
        except (OSError, ValueError):
            continue
    return ""


def alb_find(code):
    if not ALB_KEY_RE.fullmatch(str(code or "")):
        return None
    for a in alb_all().values():
        if hmac.compare_digest(a["code"], code):
            return a
    return None


# ── 照片資訊（EXIF、大小、方向）：只讀檔頭，不用解開整張 ──
EXIF_T = {0x010F: "mk", 0x0110: "md", 0x0112: "ori", 0x0131: "sw", 0x0132: "dt0", 0x829A: "et", 0x829D: "f", 0x8822: "ep",
          0x8827: "iso", 0x9003: "dt", 0x9011: "oz", 0x9010: "oz0", 0x9204: "ev", 0x9207: "mm", 0x9209: "fla", 0x920A: "fl",
          0xA405: "f35", 0xA402: "em", 0xA403: "wb", 0xA432: "lsp", 0xA433: "lmk", 0xA434: "ln", 0xA406: "sc", 0xA002: "pw", 0xA003: "ph",
          0x9214: "sa", 0x9206: "sd", 0xA20E: "fpx", 0xA20F: "fpy", 0xA210: "fpu", 0x9286: "uc", 0x8832: "rei", 0x8833: "isos"}
GPS_T = {1: "latr", 2: "lat", 3: "lonr", 4: "lon", 5: "altr", 6: "alt", 7: "gts", 0x10: "dirr", 0x11: "dir", 0x1D: "gds"}
TIFF_SZ = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}


def alb_tiff(b, gps=False):
    """讀 TIFF 格式的 EXIF；回傳 (資料, 定位資料在 b 裡的位置〔要拿掉時整段清成 0〕)；gps：第一層就是定位資料（Canon CR3 的 CMT4）"""
    if len(b) < 8 or b[:2] not in (b"II", b"MM"):
        return {}, []
    e = "<" if b[:2] == b"II" else ">"
    out, spans, vis, left = {}, [], set(), [2048]

    def ifd(off, names, gps=False, depth=0):
        if depth > 3 or left[0] <= 0 or (off, gps) in vis or not 8 <= off < len(b) - 2:
            return
        vis.add((off, gps))
        n = struct.unpack_from(e + "H", b, off)[0]
        if n > 512 or off + 2 + n * 12 > len(b):
            return
        if gps:
            spans.append((off, 2 + n * 12))
        did_exif = did_gps = False
        for i in range(n):
            if left[0] <= 0:
                return
            left[0] -= 1
            p = off + 2 + i * 12
            tag, typ, cnt = struct.unpack_from(e + "HHI", b, p)
            sz = TIFF_SZ.get(typ, 0) * cnt
            if not sz or cnt > 4096:
                continue
            vo = p + 8 if sz <= 4 else struct.unpack_from(e + "I", b, p + 8)[0]
            if vo + sz > len(b):
                continue
            if gps and sz > 4:
                spans.append((vo, sz))
            if tag == 0x8769 and not gps:
                if not did_exif and vo + 4 <= len(b):
                    did_exif = True
                    ifd(struct.unpack_from(e + "I", b, vo)[0], EXIF_T, False, depth + 1)
                continue
            if tag == 0x8825 and not gps:
                if not did_gps and vo + 4 <= len(b):
                    did_gps = True
                    ifd(struct.unpack_from(e + "I", b, vo)[0], GPS_T, True, depth + 1)
                continue
            k = names.get(tag)
            if not k:
                continue
            raw = b[vo:vo + sz]
            if typ == 2:
                v = raw.split(b"\x00")[0].decode("utf-8", "replace").strip()
            elif typ in (5, 10):
                f = e + ("I" if typ == 5 else "i") * 2
                v = [struct.unpack_from(f, raw, j * 8) for j in range(cnt)]
                v = [(x, y) for x, y in v]
            elif typ in (3, 8):
                v = list(struct.unpack_from(e + ("H" if typ == 3 else "h") * cnt, raw))
            elif typ in (4, 9):
                v = list(struct.unpack_from(e + ("I" if typ == 4 else "i") * cnt, raw))
            elif typ in (1, 7):
                v = list(raw)
            else:
                continue
            if isinstance(v, list) and len(v) == 1:
                v = v[0]
            out[("g:" if gps else "") + k] = v

    ifd(struct.unpack_from(e + "I", b, 4)[0], GPS_T if gps else EXIF_T, gps)
    return out, spans


def _rat(v):
    if isinstance(v, list):
        v = v[0] if v else None
    if isinstance(v, tuple):
        return v[0] / v[1] if v[1] else None
    return float(v) if isinstance(v, (int, float)) else None


def alb_gps_oz(dt, gds, gts):
    """當地時間減掉定位的世界標準時間＝時區（取到 15 分鐘；差太多的不算）"""
    try:
        if not (isinstance(gds, str) and isinstance(gts, list) and len(gts) == 3):
            return ""
        sec = sum((a / b if b else 0) * m for (a, b), m in zip(gts, (3600, 60, 1)))
        utc = datetime.strptime(gds[:10], "%Y:%m:%d") + timedelta(seconds=sec)
        loc = datetime.strptime(dt[:19], "%Y:%m:%d %H:%M:%S")
        d = (loc - utc).total_seconds() / 60
        q = round(d / 15) * 15
        if abs(d - q) > 5 or abs(q) > 14 * 60:
            return ""
        return f"{'+' if q >= 0 else '-'}{abs(q) // 60:02d}:{abs(q) % 60:02d}"
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        return ""


ALB_CROP = [                                      # 型號 → 換算倍率（相機沒寫感光元件大小時用）
    (r"PANASONIC.*DC-S\d|LEICA.*(SL|Q|M1\d|M\d{2})|SONY.*(ILCE-[179]|ILCE-1\b|ZV-E1\b)|CANON.*EOS R([13568]|P)?\b|CANON.*5D|CANON.*6D|NIKON.*Z ?[5-9]\b|NIKON.*Z ?F\b|NIKON.*D[78]\d0\b|SIGMA.*FP", 1.0),
    (r"FUJIFILM.*GFX|HASSELBLAD", 0.79),
    (r"FUJIFILM.*X|SONY.*(ILCE-[56]\d|NEX|ZV-E10)|NIKON.*Z ?(30|50|FC)|NIKON.*D[357]\d{3}|PENTAX.*K-?\d|RICOH.*GR|LEICA.*(CL|TL)", 1.53),
    (r"CANON.*(EOS R(7|10|50|100)|EOS M|\d{2,4}D)", 1.6),
    (r"PANASONIC.*(DC-G|DMC-G|DC-GH|DC-GX|DC-G9)|OLYMPUS|OM DIGITAL|OM SYSTEM|DJI.*(FC|L\d)", 2.0),
    (r"SONY.*DSC-RX(100|10\b)|CANON.*G\d X|PANASONIC.*(DC-ZS200|DMC-LX10|DC-TZ2\d\d)", 2.7),
]


def alb_crop(t, x):
    """換算成全片幅的倍率：先用 EXIF 的感光元件解析度算，沒有再查型號；算不出來回 None"""
    try:
        u = {2: 25.4, 3: 10.0, 4: 1.0, 5: .001}.get(t.get("fpu") if isinstance(t.get("fpu"), int) else 2)
        rx, ry = _rat(t.get("fpx")), _rat(t.get("fpy"))
        pw, ph = int(t.get("pw") or 0), int(t.get("ph") or 0)
        edited = re.search(r"PHOTOSHOP|LIGHTROOM|CAPTURE ONE|GIMP|AFFINITY|DARKTABLE|RAWTHERAPEE|LUMINAR|DXO|PIXELMATOR|SNAPSEED|DIGITAL PHOTO PROFESSIONAL|NX STUDIO",
                           str(t.get("sw") or "").upper())   # 修圖軟體縮小、裁切過：感光元件解析度還是原尺寸的，拿縮小後的寬高算會大好幾倍，改查型號
        if u and rx and ry and pw > 200 and ph > 200 and not edited:
            d = math.hypot(pw / rx * u, ph / ry * u)
            cf = 43.27 / d if d else 0
            if .5 <= cf <= 12:
                return round(cf, 2)
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    nm = f"{x.get('mk', '')} {x.get('md', '')}".upper()
    for rx, cf in ALB_CROP:
        if re.search(rx, nm):
            return cf
    return None


def alb_afp(t, ms, ori, irot, w, h):
    """對焦的位置：[x, y, 框的大小]（照片轉正後的比例 0～1）；相機沒記就回 None"""
    fp = ms.pop("fp", None)
    pt = None
    if fp:                                             # 製造商資料：(x, y, 參考寬, 參考高)；比例的參考是 1，0 代表照片本身的大小
        fx, fy, rw, rh = fp[:4]
        rw, rh = rw or int(t.get("pw") or 0) or w, rh or int(t.get("ph") or 0) or h
        if rw and rh:
            pt = [fx / rw, fy / rh, fp[4] if len(fp) > 4 else .1]
    sa = t.get("sa")
    if not pt and isinstance(sa, list) and len(sa) in (2, 3, 4):   # EXIF 的 SubjectArea（手機、部分相機）
        rw, rh = int(t.get("pw") or 0) or w, int(t.get("ph") or 0) or h
        if rw and rh:
            bw = sa[2] / rw if len(sa) == 4 else sa[2] / min(rw, rh) if len(sa) == 3 else .1
            bh = sa[3] / rh if len(sa) == 4 else bw
            if bw <= .45 and bh <= .45:               # 一大塊在中間的不是對焦點
                pt = [sa[0] / rw, sa[1] / rh, max(.04, min(.3, max(bw, bh) if len(sa) == 4 else bw))]
    if not pt or not (.005 < pt[0] < .995 and .005 < pt[1] < .995):
        return None
    x, y = pt[0], pt[1]
    r = {1: 8, 2: 3, 3: 6}.get(irot) or ori
    if r == 6:
        x, y = 1 - y, x
    elif r == 8:
        x, y = y, 1 - x
    elif r == 3:
        x, y = 1 - x, 1 - y
    return [round(x, 4), round(y, 4), round(pt[2], 3)]


def alb_focus(t, ms, ori, irot, w, h):
    """區分相機對焦點、選取框及 EXIF 主體區域，所有座標都跟照片一起轉正。"""
    points, kind = ms.pop("fps", []), ms.pop("afkind", None)
    if not ms.get("fp"):
        kind = "subject"
    point = alb_afp(t, ms, ori, irot, w, h)
    if not point:
        return {}
    result = {"afp": point}
    if kind:
        result["afkind"] = kind
    if points:
        clean = [alb_afp({}, {"fp": fp}, ori, irot, w, h) for fp in points]
        clean = [p for p in clean if p]
        if len(clean) > 1:
            result["afps"] = clean
    return result


def alb_faces(t, ms, ori, irot, w, h):
    """相機偵測到的臉：[[x, y, 寬, 高], …]（照片轉正後的比例 0～1，x、y 是中心）；沒記就回 None"""
    fc, ref = ms.pop("fc", None), ms.pop("fcr", None)
    if not fc or not ref:
        return None
    pw, ph = int(t.get("pw") or 0) or w, int(t.get("ph") or 0) or h
    if not pw or not ph:
        return None
    rw = ref[0] or pw
    rh = rw * ph / pw if ref[1] == -1 else ref[1] or ph   # -1：高照照片的比例（松下 3:2 是 320×213）
    r = {1: 8, 2: 3, 3: 6}.get(irot) or ori
    out = []
    for f in fc[:5]:
        x, y, fw, fh = f[0] / rw, f[1] / rh, f[2] / rw, f[3] / rh
        if not (0 < x < 1 and 0 < y < 1 and .01 < fw < .9 and .01 < fh < .9):
            continue
        if r == 6:
            x, y, fw, fh = 1 - y, x, fh, fw
        elif r == 8:
            x, y, fw, fh = y, 1 - x, fh, fw
        elif r == 3:
            x, y = 1 - x, 1 - y
        out.append([round(x, 4), round(y, 4), round(fw, 4), round(fh, 4)])
    return out or None


def alb_dt_ok(d):
    """拍攝時間像不像真的（年 1800 起、月日時分秒在範圍內）"""
    m = re.match(r"(\d{4}):(\d\d):(\d\d) (\d\d):(\d\d)(?::(\d\d))?", d) if isinstance(d, str) else None
    if not m:
        return False
    y, mo, dd, h, mi = (int(v) for v in m.groups()[:5])
    try:
        date(y, mo, dd)
    except ValueError:
        return False
    return y >= 1800 and h < 24 and mi < 60 and int(m.group(6) or 0) < 60


# 照片資訊的最後一關（使用者要求：超大、超出範圍的值不能讓別的地方出問題）：只有固定幾種值的欄位只收那幾種；
# 數字超出可能的範圍就不寫（不硬改成上限，改了反而是錯的值）；字有長度上限、拿掉控制字元；清單有筆數上限；太深的不留
ALB_ENUM = {"ep": range(9), "mm": (*range(7), 255), "sc": range(4), "em": range(3), "wb": (0, 1), "fla": range(0x80), "f35e": (1,)}
ALB_RNG = {"f": (.5, 256), "fl": (.1, 5000), "ev": (-15, 15), "iso": (1, 10 ** 7), "f35": (1, 20000), "fps": (.1, 1000),
           "vb": (.01, 10000), "fd": (.02, 1000)}
ALB_DR_RNG = {"ra": (-1000, 10000), "sp": (0, 200), "gp": (-90.5, 90.5)}


def _fin(v, lo=-1e15, hi=1e15):
    """有限的數字、在範圍裡（True／False 不算數字）"""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and lo <= v <= hi


def _alb_gval(v, depth=0):
    """不認得的欄位：數字要有限、字 120 個以內、清單 16 筆以內、最多三層；回傳 None 表示不要"""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v if _fin(v, -1e9, 1e9) else None
    if isinstance(v, str):
        v = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", v).strip()[:120]
        return v or None
    if depth >= 2:
        return None
    if isinstance(v, (list, tuple)):
        out = [w for w in (_alb_gval(w, depth + 1) for w in list(v)[:16]) if w is not None]
        return out or None
    if isinstance(v, dict):
        out = {str(k)[:16]: w for k, w in ((k, _alb_gval(w, depth + 1)) for k, w in list(v.items())[:40]) if w is not None}
        return out or None
    return None


def alb_guard(m):
    """照片資訊存起來之前檢查一次（相機資料、製造商資料、ExifTool、影片都走這裡）"""
    if not isinstance(m, dict):
        return m
    w, h = m.get("w"), m.get("h")
    if not (_fin(w, 1, 10 ** 6) and _fin(h, 1, 10 ** 6)):
        m["w"], m["h"] = 4, 3
    if m.get("ori") not in range(1, 9):
        m["ori"] = 1
    for k, lo, hi in (("dur", 0, 30 * 86400), ("hd", 0, 64), ("sz", 0, 1e15)):
        if k in m and not _fin(m[k], lo, hi):
            m.pop(k)
    g = m.get("g")
    if g is not None:
        g = list(g) + [None] * (4 - len(g)) if isinstance(g, (list, tuple)) and len(g) >= 2 else None
        if g and _fin(g[0], -90, 90) and _fin(g[1], -180, 180):
            g = g[:4]
            g[2] = g[2] if _fin(g[2], -1000, 100000) else None              # 海拔：海底到平流層氣球
            g[3] = round(g[3] % 360, 2) if _fin(g[3]) else None           # 拍攝方向轉成 0～360
            m["g"] = g
        else:
            m["g"] = None
    x, out = m.get("x") if isinstance(m.get("x"), dict) else {}, {}
    for k, v in x.items():
        if k in ALB_ENUM:
            if isinstance(v, int) and not isinstance(v, bool) and v in ALB_ENUM[k]:
                out[k] = v
        elif k in ALB_RNG:
            if _fin(v, *ALB_RNG[k]):
                out[k] = v
        elif k == "et":                                # 快門：最快 1/100000 秒、最長一天
            if isinstance(v, (list, tuple)) and len(v) == 2 and all(_fin(n, 1, 10 ** 9) for n in v) and 1e-5 <= v[0] / v[1] <= 86400:
                out[k] = [v[0], v[1]]
        elif k == "zr":
            if isinstance(v, (list, tuple)) and len(v) == 2 and _fin(v[0], .1, 5000) and _fin(v[1], v[0], 5000):
                out[k] = list(v)
        elif k == "rs":
            if isinstance(v, (list, tuple)) and len(v) == 2 and all(_fin(n, 1, 10 ** 6) for n in v):
                out[k] = list(v)
        elif k == "afp":
            if isinstance(v, (list, tuple)) and len(v) == 3 and all(_fin(n, 0, 1) for n in v):
                out[k] = list(v)
        elif k == "afkind":
            if v in ("selected", "area", "subject"):
                out[k] = v
        elif k == "afps":
            pts = [list(f) for f in (v if isinstance(v, (list, tuple)) else [])[:4096]
                   if isinstance(f, (list, tuple)) and len(f) == 3 and all(_fin(n, 0, 1) for n in f)]
            if len(pts) > 1:
                out[k] = pts
        elif k == "fcs":
            fc = [list(f) for f in (v if isinstance(v, (list, tuple)) else [])[:5] if isinstance(f, (list, tuple)) and len(f) == 4 and all(_fin(n, 0, 1) for n in f)]
            if fc:
                out[k] = fc
        elif k == "dr":
            dr = {a: b for a, b in (v.items() if isinstance(v, dict) else ()) if a in ALB_DR_RNG and _fin(b, *ALB_DR_RNG[a])}
            if dr:
                out[k] = dr
        elif k in ("mk", "md", "sw", "lmk", "ln"):
            v = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", v).strip()[:80] if isinstance(v, str) else ""
            if v:
                out[k] = v
        elif k == "ms":
            ms = {}
            for a, b in (v.items() if isinstance(v, dict) else ()):
                if a == "k":
                    if _fin(b, 1800, 15000):
                        ms[a] = b
                elif a == "ws":                        # 白平衡微調：圖只畫到 ±9 格
                    if isinstance(b, (list, tuple)) and len(b) == 3 and _fin(b[0], -9, 9) and _fin(b[1], -9, 9) and b[2] in ("ab", "rb"):
                        ms[a] = list(b)
                elif a == "bk":
                    if _fin(b, 0, 100):
                        ms[a] = b
                else:
                    b = _alb_gval(b, 1)
                    if b is not None:
                        ms[a] = b
            if ms:
                out[k] = ms
        else:
            v = _alb_gval(v)
            if v is not None:
                out[k] = v
    m["x"] = out
    return m


def alb_exif_tidy(t):
    """EXIF 的原始值換成網頁要的"""
    x = {}
    for k in ("mk", "md", "sw", "lmk", "ln"):
        v = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", t[k]).strip() if isinstance(t.get(k), str) else ""   # 看不見的控制字元（畫面上變小方框）拿掉
        if v:
            x[k] = v[:80]
    uc = t.get("uc")                                   # iPhone 的螢幕截圖：使用者註解寫「Screenshot」
    if isinstance(uc, list) and b"screenshot" in bytes(v & 255 for v in uc[:64] if isinstance(v, int)).lower():
        x["ss"] = 1
    if ALB_SSW.search(x.get("sw", "")):               # 截圖程式寫在「用什麼做的」（Snipping Tool、ShareX 這類）
        x["ss"] = 1
    dt = next((d for d in (t.get("dt"), t.get("dt0")) if alb_dt_ok(d)), None)   # 相機時鐘沒設的「0000:00:00」這類不算
    if dt:
        x["dt"] = dt[:19]
        if not alb_dt_ok(t.get("dt")):
            x["dtm"] = 1                               # 只有「修改時間」、沒有拍攝時間：修圖、做圖程式存出來的網路圖片多半這樣，不算相機拍的證據
        oz = t.get("oz") or t.get("oz0")
        if isinstance(oz, str) and re.fullmatch(r"[+-](0\d|1[0-4]):[0-5]\d", oz):
            x["oz"] = oz
        elif alb_gps_oz(x["dt"], t.get("g:gds"), t.get("g:gts")):   # 沒寫時區：拿定位附帶的世界標準時間算
            x["oz"] = alb_gps_oz(x["dt"], t.get("g:gds"), t.get("g:gts"))
    et = t.get("et")
    if isinstance(et, tuple) and et[0] and et[1] and 0 < et[0] / et[1] <= 86400:   # 最長一天（星軌、長曝）
        x["et"] = [et[0], et[1]]
    for k, lo, hi in (("f", .5, 256), ("fl", .1, 5000), ("ev", -15, 15)):   # 不可能的光圈、焦距、曝光補償不寫
        v = _rat(t.get(k))
        if v is not None and lo <= v <= hi:
            x[k] = round(v, 2)
    for k in ("iso", "f35", "fla", "wb", "mm", "ep", "em", "sc", "isos", "rei"):
        v = t.get(k)
        if isinstance(v, list):
            v = v[0] if v else None
        if isinstance(v, int):
            x[k] = v
    if x.get("iso") in (None, 0, 65535):               # 65535 是「超過上限」的代號：真的數字寫在 ISOSpeed／建議曝光指數
        v = next((v for v in (x.get("isos"), x.get("rei")) if v and v != 65535), None)
        x.pop("iso", None)
        if v:
            x["iso"] = v
    x.pop("isos", None), x.pop("rei", None)
    if not 0 < x.get("iso", 1) <= 10000000:
        x.pop("iso")
    if not 0 < x.get("f35", 1) <= 20000:
        x.pop("f35")
    if x.get("wb") not in (None, 0, 1):                # 白平衡只有自動、手動兩種
        x.pop("wb")
    lsp = t.get("lsp")                                 # LensSpecification：變焦鏡頭的最短、最長焦距（手機寫的是幾顆鏡頭合起來，不算）
    if isinstance(lsp, list) and len(lsp) == 4 and not alb_is_phone(x):
        a, b_ = _rat(lsp[0]), _rat(lsp[1])
        if a and b_ and 0 < a < b_ < 2000 and b_ / a >= 1.15:
            x["zr"] = [round(a, 1), round(b_, 1)]
    if not x.get("f35") and x.get("fl"):              # 沒寫等效焦距：照感光元件大小換算（手機的 6 mm 不會被當成超廣角）
        cf = alb_crop(t, x)
        if cf:
            x["f35"], x["f35e"] = round(x["fl"] * cf), 1
    g = None

    def deg(v, ref):
        if not isinstance(v, list) or len(v) != 3:
            return None
        a = [(_rat(p) or 0) for p in v]
        d = a[0] + a[1] / 60 + a[2] / 3600
        return -d if ref in ("S", "W") else d
    lat, lon = deg(t.get("g:lat"), t.get("g:latr")), deg(t.get("g:lon"), t.get("g:lonr"))
    if lat is not None and lon is not None and (lat or lon) and abs(lat) <= 90 and abs(lon) <= 180:
        g = [round(lat, 6), round(lon, 6)]
        alt = _rat(t.get("g:alt"))
        if alt is not None:
            g.append(round(-alt if t.get("g:altr") in (1, [1]) else alt, 1))
        else:
            g.append(None)
        dr = _rat(t.get("g:dir"))
        g.append(round(dr) % 360 if dr is not None else None)
    ori = t.get("ori")
    return x, g, ori if isinstance(ori, int) and 1 <= ori <= 8 else 1


ALB_XMP_GPS = re.compile(rb'(?:exif:GPS\w+=(?:"[^"]*"|\'[^\']*\')|<exif:GPS\w+[^>]*>[^<]*</exif:GPS\w+>)')


def alb_jpeg(f):
    """JPEG：大小、EXIF（TIFF 在檔案裡的位置）、XMP 裡的定位片段（限制掃描上限防畸形檔耗盡 CPU）"""
    f.seek(2)
    w = h = 0
    exif = None
    xgs = []
    steps = 0
    while steps < 2048 and f.tell() < (8 << 20):
        steps += 1
        b = f.read(1)
        if not b or b[0] != 0xFF:
            break
        pad = 0
        while b == b"\xFF" and pad < 4096:
            b = f.read(1)
            pad += 1
        if not b or b == b"\xFF":
            break
        mk = b[0]
        if mk in (0xD8, 0x01) or 0xD0 <= mk <= 0xD7:
            continue
        if mk in (0xD9, 0xDA):
            break
        lnb = f.read(2)
        if len(lnb) < 2:
            break
        ln = struct.unpack(">H", lnb)[0]
        if ln < 2:
            break
        pos = f.tell()
        if mk == 0xE1:
            seg = f.read(ln - 2)
            if exif is None and seg[:6] == b"Exif\x00\x00":
                exif = (pos + 6, seg[6:])
            elif seg.startswith(b"http://ns.adobe.com/xap/1.0/\x00"):
                for m in ALB_XMP_GPS.finditer(seg, 29):
                    xgs.append([pos + m.start(), m.end() - m.start(), 1])
        elif mk in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            seg = f.read(5)
            if len(seg) == 5:
                h, w = struct.unpack(">HH", seg[1:5])
            break
        f.seek(pos + ln - 2)
    return w, h, exif, xgs


def alb_boxes(f, start, end):
    """ISO BMFF（HEIC）的一層盒子"""
    p = start
    while p + 8 <= end:
        f.seek(p)
        hd = f.read(16)
        if len(hd) < 8:
            return
        sz, typ = struct.unpack(">I4s", hd[:8])
        hl = 8
        if sz == 1:
            if len(hd) < 16:
                return
            sz, hl = struct.unpack(">Q", hd[8:16])[0], 16
        elif sz == 0:
            sz = end - p
        if sz < hl or p + sz > end:
            return
        yield typ.decode("latin-1"), p + hl, p + sz
        p += sz


def alb_heic(f, size):
    """HEIC／AVIF：共用 pic_heif_meta 讀主圖的大小、轉向、EXIF 與 XMP 定位片段"""
    meta = next(((s, e) for t, s, e in alb_boxes(f, 0, min(size, 1 << 26)) if t == "meta"), None)
    if not meta or meta[1] - meta[0] > 8 << 20:
        return 0, 0, None, 0, None, []
    f.seek(meta[0])
    H = pic_heif_meta(f.read(meta[1] - meta[0]))
    if not H:
        return 0, 0, None, 0, None, []
    w = h = rot = 0
    prim = H["pitm"]
    ispe = pic_heif_prop(H, prim, "ispe") or pic_heif_prop(H, pic_heif_target(H, prim), "ispe")
    if ispe and len(ispe) >= 12:
        w, h = struct.unpack(">II", ispe[4:12])
    irot = pic_heif_prop(H, prim, "irot") or pic_heif_prop(H, pic_heif_target(H, prim), "irot")
    if irot:
        rot = irot[0] & 3
    exif, xgs = None, []
    exif_id = next((iid for iid, it in H["it"].items() if it["t"] == "Exif" and it["ext"] and it["cm"] == 0), None)
    if exif_id is not None:
        off, ln = H["it"][exif_id]["ext"][0]
        if 0 <= off < size:
            f.seek(off)
            b = f.read(min(ln, 1 << 20))
            if len(b) > 4:
                skip = struct.unpack(">I", b[:4])[0] + 4
                if b[skip:skip + 6] == b"Exif\x00\x00":
                    skip += 6
                exif = (off + skip, b[skip:])
    for iid, it in H["it"].items():                    # 內嵌 XMP（mime）裡的定位也記下位置，藏起地點時一併清掉
        if it["t"] == "mime" and len(it["ext"]) == 1 and it["cm"] == 0:
            off, ln = it["ext"][0]
            if 0 <= off < size and 0 < ln <= (1 << 20):
                f.seek(off)
                xb = f.read(ln)
                if b"exif:GPS" in xb:
                    for m in ALB_XMP_GPS.finditer(xb):
                        xgs.append([off + m.start(), m.end() - m.start(), 1])
    return w, h, exif, rot, H, xgs


def alb_vmeta(path):
    """影片的資訊：交給 ffmpeg 讀檔頭（長度、大小、轉向、拍攝時間、地點、哪支手機）"""
    info = alb_ff_info(path)
    m = re.search(r"Duration: (\d+):(\d\d):(\d\d(?:\.\d+)?)", info)
    v = re.search(r"Stream #[^\n]*Video: [^\n]*?, (\d{2,5})x(\d{2,5})[ ,\[]", info)
    if not (m and v):
        return {"w": 4, "h": 3, "x": {}, "g": None, "ori": 1, "gs": [], "vid": 1, "dur": 0, "bad": 1, "mv": ALB_MV}
    dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    w, h = int(v[1]), int(v[2])
    vline = re.search(r"Stream #[^\n]*Video: [^\n]*", info)[0]
    sar = re.search(r"\[SAR (\d+):(\d+) DAR", vline)   # 像素不是正方形（AVCHD 1440×1080 要拉成 16:9）
    sar = (int(sar[1]), int(sar[2])) if sar and int(sar[2]) and sar[1] != sar[2] else None
    if sar and .5 <= sar[0] / sar[1] <= 2:
        w = round(w * sar[0] / sar[1] / 2) * 2
    else:
        sar = None
    r = re.search(r"(?:rotate\s*:\s*|rotation of )(-?\d+)", info)
    if r and abs(int(r[1])) % 180 == 90:
        w, h = h, w
    x = {}
    d = re.search(r"com\.apple\.quicktime\.creationdate\s*:\s*(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.\d+)?([+-]\d\d):?(\d\d)?", info)
    if d and d[1] > "1971" and alb_dt_ok(f"{d[1]}:{d[2]}:{d[3]} {d[4]}:{d[5]}:{d[6]}"):
        x["dt"] = f"{d[1]}:{d[2]}:{d[3]} {d[4]}:{d[5]}:{d[6]}"
        x["oz"] = f"{d[7]}:{d[8] or '00'}"
    else:
        d = re.search(r"creation_time\s*:\s*(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)", info)
        if d and d[1] > "1971":                        # 這個是世界標準時間：換成主機的時區
            try:
                t = datetime(*map(int, d.groups()), tzinfo=timezone.utc).astimezone()
                x["dt"] = t.strftime("%Y:%m:%d %H:%M:%S")
            except (ValueError, OverflowError, OSError):
                pass
    for k, pat in (("mk", r"com\.apple\.quicktime\.make\s*:\s*([^\n]+)"), ("md", r"com\.apple\.quicktime\.model\s*:\s*([^\n]+)"),
                   ("sw", r"com\.apple\.quicktime\.software\s*:\s*([^\n]+)")):
        mm = re.search(pat, info)
        if mm:
            x[k] = mm[1].strip()[:60]
    g = None
    loc = re.search(r"(?:com\.apple\.quicktime\.location\.ISO6709|location)\s*:\s*([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)?", info)
    if loc:
        try:
            lat, lon = float(loc[1]), float(loc[2])
            if -90 <= lat <= 90 and -180 <= lon <= 180 and (lat or lon):
                g = [round(lat, 6), round(lon, 6), round(float(loc[3]), 1) if loc[3] else None, None]
        except ValueError:
            pass
    vl = re.search(r"Stream #[^\n]*Video: ([^\n]*)", info)
    if vl:                                             # 編碼、位元深度、色度取樣、格率、位元率（專業一點的人會看）
        vl = vl[1]
        cn = {"hevc": "HEVC", "h264": "H.264", "prores": "ProRes", "av1": "AV1", "vp9": "VP9", "mpeg4": "MPEG-4", "mjpeg": "Motion JPEG"}.get(vl.split(" ")[0].strip(","))
        if cn:
            pr = re.match(r"\S+ \(([^)]+)\)", vl)
            if cn == "ProRes" and pr and pr[1] not in ("apcn", "apch", "apcs", "apco", "ap4h"):
                cn += " " + pr[1].split(")")[0]
            pf = re.search(r"\byuv(4\d\d)p(\d\d)?", vl)
            x["vc"] = cn + (f" {pf[2]} bit" if pf and pf[2] else "") + (f" {pf[1][0]}:{pf[1][1]}:{pf[1][2]}" if pf and pf[1] != "420" else "")
        fps = re.search(r", ([\d.]+) fps", vl)
        if fps:
            try:
                fv = float(fps[1])
                if 0 < fv <= 1000:
                    x["fps"] = round(fv, 3)
            except ValueError:
                pass
        br = re.search(r", (\d+) kb/s", vl) or re.search(r"bitrate: (\d+) kb/s", info)
        if br and int(br[1]) >= 100:
            x["vb"] = round(int(br[1]) / 1000, 1)
    sx = os.path.splitext(path)[0] + "M01.XML"           # Sony 的影片旁邊一個 XML：拍的時候用哪一種 Log
    try:
        with alb_safe_open(sx) as f:
            b = f.read((1 << 16) + 1)
        if len(b) < (1 << 16):
            gm = re.search(r'CaptureGammaEquation"?\s+value="([^"]+)"', b.decode("utf-8", errors="replace"))
            if gm and gm[1].lower().startswith("s-log"):
                x["gm"] = "S-Log" + gm[1][5:6]
    except OSError:
        pass
    if not x.get("dt") and os.path.splitext(path)[1].lower() in ALB_VTS:   # AVCHD：拍攝時間寫在影像資料裡，一般讀法讀不到，交給 ExifTool
        et = alb_et_avchd(path)
        for k in ("dt", "oz", "mk", "md"):
            if et.get(k):
                x[k] = et[k]
        if not g and et.get("g"):
            g = et["g"]
    out = {"w": w, "h": h, "x": x, "g": g, "ori": 1, "gs": [], "vid": 1, "dur": round(dur, 2), "mv": ALB_MV}
    if re.search(r"\b(top|bottom) first\b|\btop coded first", vline):   # 交錯掃描（AVCHD 1080i 這類）：轉檔、封面先去掉鋸齒
        out["il"] = 1
    if sar:
        out["sar"] = 1
    if v and re.search(r"arib-std-b67|smpte2084", v[0]):   # HDR 影片（iPhone 的 HLG／杜比視界、相機的 HLG）
        out["hdr"] = "hlg" if "arib" in v[0] else "pq"
    return out


def alb_et_avchd(path):
    """AVCHD 的拍攝時間、廠牌、型號、定位（寫在 H.264 的附加資料裡）：用 ExifTool 讀開頭 16 MB；沒裝回 {}"""
    if not pic_et_bin():
        return {}
    try:
        with alb_safe_open(path) as f:
            data = f.read(16 << 20)
    except OSError:
        return {}
    r = pic_et_run(["-j", "-fast", "-q", "-q", "-H264:DateTimeOriginal", "-H264:Make", "-H264:Model", "-H264:GPSLatitude#", "-H264:GPSLongitude#", "-"], data)
    try:
        j = json.loads(r.stdout.decode("utf-8", "replace"))[0] if r and r.stdout else {}
    except (ValueError, IndexError):
        return {}
    out = {}
    d = re.match(r"(\d{4}):(\d\d):(\d\d) (\d\d):(\d\d):(\d\d)(?:([+-]\d\d):?(\d\d))?", str(j.get("DateTimeOriginal") or ""))
    if d and "1971" < d[1] < "2100" and alb_dt_ok(d[0][:19]):
        out["dt"] = f"{d[1]}:{d[2]}:{d[3]} {d[4]}:{d[5]}:{d[6]}"
        if d[7]:
            out["oz"] = f"{d[7]}:{d[8] or '00'}"
    for k, t in (("mk", "Make"), ("md", "Model")):
        if isinstance(j.get(t), str) and j[t].strip():
            out[k] = j[t].strip()[:60]
    try:
        lat, lon = float(j["GPSLatitude"]), float(j["GPSLongitude"])
        if -90 <= lat <= 90 and -180 <= lon <= 180 and (lat or lon):
            out["g"] = [round(lat, 6), round(lon, 6), None, None]
    except (KeyError, TypeError, ValueError):
        pass
    return out


ALB_MP_MAX = 64 << 20                                             # 動態照片的短片最大多大（只有幾秒，太大的不理）


def alb_motion(path):
    """安卓的動態照片（Samsung、Google Pixel）：照片後面接著一段 MP4；回 (從第幾個位元組開始, 多長) 或 None
    Google 新版（Container 的 MotionPhoto 項目，長度從檔尾算回來）、Google 舊版（MicroVideoOffset）、
    Samsung 舊款（檔尾的 SEF 目錄裡 MotionPhoto_Data）、HEIC 的 mpvd 盒子；找到的位置開頭一定要是 MP4 的 ftyp 才算"""
    try:
        with alb_safe_open(path) as f:
            size = os.fstat(f.fileno()).st_size
            head = f.read(256 << 10)

            def ok(off, ln):
                if not (0 < off < size and 16 <= ln <= ALB_MP_MAX and off + ln <= size):
                    return None
                f.seek(off)
                b = f.read(12)
                return (off, ln) if len(b) == 12 and b[4:8] == b"ftyp" and 8 <= struct.unpack(">I", b[:4])[0] <= 256 else None
            if head[4:8] == b"ftyp":                   # HEIC／AVIF：最上層的 mpvd 盒子
                pos = 0
                for _ in range(64):
                    f.seek(pos)
                    bh = f.read(16)
                    if len(bh) < 8:
                        break
                    bs, bt, hl = struct.unpack(">I", bh[:4])[0], bh[4:8], 8
                    if bs == 1 and len(bh) == 16:
                        bs, hl = struct.unpack(">Q", bh[8:16])[0], 16
                    elif bs == 0:
                        bs = size - pos
                    if bs < hl:
                        break
                    if bt == b"mpvd":
                        return ok(pos + hl, bs - hl)
                    pos += bs
                return None
            xmp = head.decode("latin-1")
            if re.search(r"MotionPhoto(?:=\"|>)\s*1|MicroVideo(?:=\"|>)\s*1", xmp):
                items = [((re.search(r"Semantic(?:=\"|>)\s*(\w+)", it) or [None, ""])[1], int((re.search(r"Length(?:=\"|>)\s*(\d+)", it) or [None, "0"])[1]))
                         for it in re.findall(r"<Container:Item\b(.*?)(?:/>|</Container:Item>)", xmp, re.S)]
                k = next((i for i, it in enumerate(items) if it[0] == "MotionPhoto"), None)
                if k is not None:                      # 影片是 MotionPhoto 那一項，後面的項目接在它後面
                    tail = sum(n for _, n in items[k:])
                    r = ok(size - tail, items[k][1])
                    if r:
                        return r
                mo = re.search(r"MicroVideoOffset(?:=\"|>)\s*(\d+)", xmp)
                if mo:
                    r = ok(size - int(mo[1]), int(mo[1]))
                    if r:
                        return r
            f.seek(max(0, size - (64 << 10)))          # Samsung：檔尾 SEF 目錄（…SEFH 目錄、長度、SEFT）
            t = f.read()
            if t[-4:] != b"SEFT" or len(t) < 8:
                return None
            ln = struct.unpack("<I", t[-8:-4])[0]
            if not 12 <= ln <= len(t) - 8 or t[-8 - ln:-4 - ln] != b"SEFH":
                return None
            d, dpos = t[-8 - ln:-8], size - 8 - ln
            for e in range(12, 12 + 12 * min(struct.unpack("<I", d[8:12])[0], 64), 12):
                if e + 12 > len(d):
                    break
                noff, bsz = struct.unpack("<II", d[e + 4:e + 12])
                if not 8 <= bsz <= noff <= dpos:
                    continue
                f.seek(dpos - noff)
                bh = f.read(8 + 32)
                nl = struct.unpack("<I", bh[4:8])[0] if len(bh) >= 8 else 0
                if bh[8:8 + nl] == b"MotionPhoto_Data":
                    return ok(dpos - noff + 8 + nl, bsz - 8 - nl)
    except (OSError, struct.error, ValueError):
        return None
    return None


def alb_vfix(m):
    """影片畫面要先處理的：交錯掃描先去掉鋸齒（一格一格，不加倍格數，省處理器）、像素不是正方形先拉成正方形"""
    return ("bwdif=mode=send_frame," if m.get("il") else "") + ("scale='trunc(iw*sar/2)*2':ih,setsar=1," if m.get("sar") else "")


def alb_meta(path):
    return alb_guard(alb_meta_raw(path))


def alb_meta_raw(path):
    """一張照片的資訊：{w, h, x: 相機資訊, g: [緯度, 經度, 高度, 方向], ori, tx: EXIF 在檔案裡的位置, gs: 定位資料的位置}"""
    ext = os.path.splitext(path)[1].lower()
    if ext in ALB_VID:
        return alb_vmeta(path)
    w = h = 0
    exif = None
    xgs = []
    heif = None
    rot = 0
    try:
        with alb_safe_open(path) as f:
            size = os.fstat(f.fileno()).st_size
            head = f.read(32)
            if head[:2] == b"\xff\xd8":
                w, h, exif, xgs = alb_jpeg(f)
            elif head[:8] == b"\x89PNG\r\n\x1a\n":
                w, h = struct.unpack(">II", head[16:24])
                p = 8
                f.seek(p)
                while p < min(size, 4 << 20):
                    ch = f.read(8)
                    if len(ch) < 8:
                        break
                    ln, ct = struct.unpack(">I4s", ch)
                    if ct == b"eXIf" and ln <= 1 << 20:
                        d = f.read(ln)
                        skip = 6 if d[:6] == b"Exif\x00\x00" else 0
                        exif = (p + 8 + skip, d[skip:])
                        break
                    if ct == b"IEND":
                        break
                    p += 12 + ln
                    f.seek(p)
            elif head[:6] in (b"GIF87a", b"GIF89a"):
                w, h = struct.unpack("<HH", head[6:10])
            elif head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                p, steps = 12, 0
                f.seek(p)
                while p + 8 <= size and steps < 256:
                    steps += 1
                    ch = f.read(8)
                    if len(ch) < 8:
                        break
                    typ, ln = ch[:4], struct.unpack("<I", ch[4:8])[0]
                    if p + 8 + ln > size:
                        break
                    if typ == b"VP8X" and ln >= 10:
                        d = f.read(10)
                        w, h = int.from_bytes(d[4:7], "little") + 1, int.from_bytes(d[7:10], "little") + 1
                    elif typ == b"VP8 " and not w and ln >= 10:
                        d = f.read(10)
                        w, h = struct.unpack("<HH", d[6:10])
                        w, h = w & 0x3FFF, h & 0x3FFF
                    elif typ == b"VP8L" and not w and ln >= 5:
                        d = f.read(5)
                        v = int.from_bytes(d[1:5], "little")
                        w, h = (v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1
                    elif typ == b"EXIF" and exif is None and ln <= (1 << 20):
                        d = f.read(ln)
                        skip = 6 if d[:6] == b"Exif\x00\x00" else 0
                        exif = (p + 8 + skip, d[skip:])
                        if w and h:
                            break
                    p += 8 + ln + (ln & 1)
                    f.seek(p)
            elif head[4:8] == b"ftyp" and ext not in PIC_RAW:
                w, h, exif, rot, heif, xgs = alb_heic(f, size)
    except (OSError, struct.error, IndexError, ValueError, OverflowError):
        pass
    raw = None
    if ext in PIC_RAW:                                 # 相機原始檔：大小、EXIF 照相機放在裡面的預覽，再補上原始檔本身的
        raw = alb_raw_meta(path)
        if raw:
            w, h, exif = raw["w"], raw["h"], raw["exif"]
    t, spans = alb_tiff(exif[1]) if exif else ({}, [])
    if raw and raw.get("t"):
        t = {**t, **{k: v for k, v in raw["t"].items() if v not in (None, "", 0)}}
        spans = []                                     # 原始檔的定位不在預覽裡：不給下載原圖時本來就不給原始檔
    x, g, ori = alb_exif_tidy(t)
    if not (x.get("mk") or x.get("md") or x.get("ss") or (x.get("dt") and not x.get("dtm"))):   # 拍攝資料被拿掉（LINE、WhatsApp 傳來的）：檔名有日期就照檔名放回那天
        fdt, only = alb_fn_dt(path)
        if fdt:
            x.pop("dtm", None)
            x["dt"] = fdt
            x["dtn"] = 1                               # 日期是看檔名的
            if only:
                x["dtd"] = 1                           # 只有日期、不知道幾點（網頁不寫時段）
    try:
        more = pic_exif_more(exif[1]) if exif else {}
    except (struct.error, IndexError, ValueError, OverflowError):
        more = {}
    hd = pic_apple_stops(more.get("a33"), more.get("a48"))
    cs, hdr = alb_color_probe(path, ext, more, hd, heif=heif)
    try:
        ms = pic_maker(exif[1], {**more, "model": t.get("md")}) if exif else {}
    except (struct.error, IndexError, ValueError, OverflowError):
        ms = {}
    if raw and raw.get("ms") and not (ms and set(ms) - {"sl"}):
        ms = raw["ms"]
    x.update(alb_focus(t, ms, ori, rot if ext in ALB_HEIF else 0, w, h))
    fcs = alb_faces(t, ms, ori, rot if ext in ALB_HEIF else 0, w, h)
    if fcs:
        x["fcs"] = fcs
    fd = ms.pop("fd", None) or _rat(t.get("sd"))        # 對焦距離（公尺）：製造商資料優先，再看 EXIF 的 SubjectDistance
    if isinstance(fd, (int, float)) and .02 <= fd < 1000:
        x["fd"] = round(fd, 2)
    mrs = ms.pop("rs", None)                           # 製造商資料寫的照片大小（松下 RW2）
    if list(ms) == ["sl"]:
        ms = {}
    if not all(k in ms for k in ("is", "af", "sub", "det", "sh", "dr", "pm", "st")):
        et = pic_et_maker(path, x.get("mk"), raw=ext in PIC_RAW, model=x.get("md") or "")
        if "st" in ms:                                 # 風格自己讀到的優先（名字跟著自己的）
            et.pop("sl", None)
            et.pop("st", None)
        for k, v in et.items():
            ms.setdefault(k, v)
    if raw and raw.get("rs"):
        x["rs"] = list(raw["rs"])                      # 原始檔感光元件的寬高（照片資訊的像素數）
    elif ext in PIC_RAW and mrs:
        x["rs"] = list(mrs)                            # 松下 RW2：不是一般的 TIFF 讀不到，用製造商資料寫的（高解析模式 12000×8000）
    if re.match(r"(dji|hasselblad)\b", str(x.get("mk") or ""), re.I):   # 空拍機：離起飛點、鏡頭角度、飛行速度（XMP，在檔案開頭）
        try:
            with alb_safe_open(path) as f:
                dr = pic_drone(f.read(1 << 20))
        except OSError:
            dr = {}
        if dr:
            x["dr"] = dr
    if ms:
        if ms.get("ln") and not x.get("ln"):
            x["ln"] = ms["ln"]
        ms.pop("ln", None)
        x["ms"] = ms
    if ext in ALB_HEIF:
        if rot in (1, 3):
            w, h = h, w
        ori = 1                                        # HEIC 的轉向寫在 irot，解開時就轉好了
    elif ori >= 5:
        w, h = h, w
    if not (w and h):
        w, h = int(t.get("pw") or 0) or 4, int(t.get("ph") or 0) or 3
    gs = [[exif[0] + a, n] for a, n in spans] if exif and not raw else []
    if xgs and not raw:
        gs.extend(xgs)
    out = {"w": w, "h": h, "x": x, "g": g, "ori": ori, "mv": ALB_MV, "gs": gs}
    if cs:
        out["cs"] = cs
    if hdr:
        out["hdr"] = hdr
    if hd:
        out["hd"] = round(hd, 4)
    if ext in PIC_RAW:
        out["rw"] = 1
        if not raw:
            out["bad"] = 1
    if ext in (".jpg", ".jpeg", ".heic", ".heif", ".avif"):   # 安卓的動態照片：短片藏在同一個檔案裡
        mp = alb_motion(path)
        if mp:
            out["mp"] = list(mp)
    return out


CR3_UUID = bytes.fromhex("85c0b687820f11e08111f4ce462b6a48")


def alb_cr3_cmt(f, size, pos=False):
    """Canon CR3：相機資料不在預覽 JPEG 裡，在 moov 裡 Canon 的 uuid 盒子，分成 CMT1（相機）、CMT2（拍攝參數）、
    CMT3（製造商資料）、CMT4（定位）四段，每段都是一份 TIFF；pos：連同在檔案裡的位置一起給 (位置, 內容)"""
    out = {}
    moov = next(((s, e) for t, s, e in alb_boxes(f, 0, size) if t == "moov"), None)
    if not moov or moov[1] - moov[0] > 64 << 20:
        return out
    for t, s, e in alb_boxes(f, *moov):
        if t != "uuid" or e - s < 16:
            continue
        f.seek(s)
        if f.read(16) != CR3_UUID:
            continue
        for t2, s2, e2 in alb_boxes(f, s + 16, e):
            if t2 in ("CMT1", "CMT2", "CMT3", "CMT4") and e2 - s2 <= 1 << 20:
                f.seek(s2)
                out[t2] = (s2, f.read(e2 - s2)) if pos else f.read(e2 - s2)
        break
    return out


def alb_raw_meta(path):
    """相機原始檔：裡面那張預覽 JPEG 的大小、EXIF，加上原始檔本身 TIFF 裡的相機資料"""
    rj = pic_raw_jpeg(path)
    hv = None if rj or not path.lower().endswith(".cr3") else pic_cr3_hevc(path)   # CR3 開 HDR PQ 拍的：預覽只有 HEVC
    if not rj and not hv:
        return None
    try:
        with open(path, "rb") as f:
            pv = b""
            if rj:
                f.seek(rj[0])
                pv = f.read(min(rj[1], 1 << 20))
            f.seek(0)
            head = f.read(4 << 20)
            cmt = alb_cr3_cmt(f, os.fstat(f.fileno()).st_size) if head[4:12] == b"ftypcrx " else {}
    except (OSError, struct.error, ValueError, OverflowError):
        return None
    w = h = 0
    exif = None
    for mk, s, e in pic_jpeg_segs(pv):
        if mk == 0xE1 and pv[s:s + 6] == b"Exif\x00\x00" and exif is None:
            exif = (rj[0] + s + 6, pv[s + 6:e])
        elif mk in (0xC0, 0xC1, 0xC2) and e - s >= 5:
            h, w = struct.unpack(">HH", pv[s + 1:s + 5])
    if hv:
        w, h = hv["w"], hv["h"]
    tiff = head[:2] in (b"II", b"MM")
    t = alb_tiff(head)[0] if tiff else {}
    if not (w and h):
        return None
    if cmt:
        for k in ("CMT1", "CMT2", "CMT4"):
            try:
                t.update({a: v for a, v in alb_tiff(cmt.get(k, b""), k == "CMT4")[0].items() if v not in (None, "")})
            except (struct.error, IndexError, ValueError, OverflowError):
                pass
    out = {"w": w, "h": h, "exif": exif, "t": t}
    pw, ph = t.get("pw"), t.get("ph")
    if hv and isinstance(pw, int) and isinstance(ph, int) and 64 <= pw <= 65535 and 64 <= ph <= 65535:
        out["rs"] = (pw, ph)                           # HEVC 預覽只有 1620 寬：照片資訊寫感光元件的大小
    c3 = cmt.get("CMT3", b"")
    if c3[:2] in (b"II", b"MM") and len(c3) >= 8:      # CR3 的製造商資料：第一層就是 Canon 的 IFD
        try:
            ms = pic_maker(c3, {"mkn": (struct.unpack_from(("<" if c3[:2] == b"II" else ">") + "I", c3, 4)[0], len(c3)), "make": t.get("mk") or "Canon", "model": t.get("md")})
        except (struct.error, IndexError, ValueError, OverflowError):
            ms = {}
        if ms:
            out["ms"] = ms
    if tiff:
        rs = pic_raw_size(head) or pic_oly_size(head)   # 感光元件的大小（照片資訊寫這個，不寫預覽的；OM 的 ORF 寫在製造商資料）
        if rs:
            out["rs"] = rs
        try:                                           # 製造商資料：Nikon 的 NEF 預覽裡沒有，原始檔本身才有
            ms = pic_maker(head, {**pic_exif_more(head), "model": t.get("md")})
        except (struct.error, IndexError, ValueError, OverflowError):
            ms = {}
        if ms:
            out["ms"] = ms
    return out


def alb_color_probe(path, ext, more, hd, heif=None):
    """建清單時看一下：色彩空間名稱（sRGB 不寫）、HDR 最多亮幾級"""
    cs = hdr = None
    try:
        if ext in (".jpg", ".jpeg"):
            with open(path, "rb") as f:
                b = f.read(512 << 10)
            cs = pic_cs(pic_jpeg_icc(b), more)[1]
            hdr = pic_jpeg_hdr(path, hd)
        elif ext in PIC_RAW:
            cs = pic_cs(None, more)[1]
            hv = pic_cr3_hevc(path) if ext == ".cr3" else None   # CR3 開 HDR PQ 拍的：跟相機的 HEIF 一樣算 HDR
            nclx = hv and hv.get("nclx")
            if nclx and nclx[1] in (16, 18):
                cs = alb_heif_cs(None, nclx)[1]
                hdr = "hlg" if nclx[1] == 18 else "pq"
        elif ext in ALB_HEIF:
            H = heif if heif is not None else pic_heif(path)
            if H and H["pitm"] is not None:
                icc, nclx = pic_heif_colr(H, H["pitm"])
                cs = alb_heif_cs(icc, nclx)[1]
                if nclx and nclx[1] in (16, 18):       # 相機拍的 HLG／PQ：整張本身就是 HDR
                    hdr = "hlg" if nclx[1] == 18 else "pq"
                elif hd and pic_heif_aux(H, pic_heif_target(H, H["pitm"]), PIC_APPLE_GM):
                    hdr = round(hd, 2)
        elif ext == ".png":
            cs = pic_cs(pic_png_icc(path), more)[1]
        elif ext == ".webp":
            cs = pic_cs(pic_webp_icc(path), more)[1]
    except (OSError, struct.error, ValueError, IndexError):
        pass
    return cs or None, hdr


def alb_heif_cs(icc, nclx):
    """HEIF 的色彩：(ICC, 名稱)"""
    if icc:
        return pic_cs(icc, {})
    if nclx:
        name = {12: "p3", 11: "p3", 9: "2020"}.get(nclx[0])
        if name:
            return pic_icc_make(name), PIC_CSN[name]
    return None, ""


# ── 每本相簿的照片清單（照拍攝時間排，資訊記著，檔案沒變就不重讀） ──
def alb_pid(name):
    return hashlib.sha256(name.encode()).hexdigest()[:12]


def alb_renamed(o):
    """讀過的照片存著舊的叫法（OM 的藝術濾鏡「即時底片」改叫「拍立得底片」）：直接換字，不用整本重讀"""
    ms = (o.get("x") or {}).get("ms") or {}
    if not str(ms.get("st") or "").startswith("即時底片"):
        return dict(o)
    return {**o, "x": {**o["x"], "ms": {**ms, "st": ms["st"].replace("即時底片", "拍立得底片", 1)}}}


def alb_index(a, scan=True):
    aid = a["id"]
    fn = os.path.join(ALB_CACHE, f"idx-{aid}.json")
    with ALB_IDX_LOCK:
        idx = ALB["idx"].get(aid)
    if idx is None:
        try:
            idx = sec_load(fn)
        except (OSError, ValueError):
            idx = {}
        if not isinstance(idx, dict):
            idx = {}
        with ALB_IDX_LOCK:
            ALB["idx"].setdefault(aid, idx)
            idx = ALB["idx"][aid]
    if not scan:
        return idx
    with _alb_scan_lock(aid):
        with ALB_IDX_LOCK:
            idx = ALB["idx"].get(aid) or idx
        p = alb_path(a["dir"])
        files = sorted((alb_photos_deep(p) + alb_up_files(p)) if p else [], key=lambda x: x[0].lower())
        old = idx.get("ph") or {}
        ph, changed, need = {}, False, []
        for name, size, mt in files[:ALB_MAX]:
            pid = alb_pid(name)
            o = old.get(pid)
            if o and o.get("sz") == size and o.get("mt") == mt and o.get("n") == name and o.get("mv") == ALB_MV:
                ph[pid] = alb_renamed(o)
                changed = changed or ph[pid] != o
                continue
            need.append((pid, name, size, mt))
            ph[pid] = None                             # 先佔位置，順序照檔名
        if need:                                       # 幾個一起讀（影片要叫 ffmpeg，一個一個等很久；小 VPS 也開 4 個，大多在等它啟動）
            with ThreadPoolExecutor(max_workers=min(len(need), 4 if ALB_CPU <= 2 else min(16, ALB_CPU))) as ex:
                for (pid, name, size, mt), m in zip(need, ex.map(lambda x: alb_meta(os.path.join(p, x[1])), need)):
                    m.update(n=name, sz=size, mt=mt)
                    ph[pid] = m
            changed = True
        if set(old) != set(ph):
            changed = True
        # 原況照片：跟照片同名的短影片掛在照片上（不另外列）
        stems = {os.path.splitext(m["n"])[0].lower(): pid for pid, m in ph.items() if not m.get("vid")}
        for pid, m in ph.items():
            if m.get("vid"):
                of = stems.get(os.path.splitext(m["n"])[0].lower()) if 0 < m.get("dur", 0) <= ALB_LIVE else None
                if m.get("of") != of:
                    m["of"] = of
                    changed = True
        # 相機原始檔：有同名的 JPEG／HEIF 就收在那張底下（不另外列），那張標「RAW」
        pics = {}
        for pid, m in ph.items():
            if not m.get("vid") and not m.get("rw"):
                pics.setdefault(os.path.splitext(m["n"])[0].lower(), pid)
        for pid, m in ph.items():
            if m.get("rw"):
                twin = pics.get(os.path.splitext(m["n"])[0].lower())
                if m.get("twin") != twin:
                    m["twin"] = twin
                    changed = True
        raws = {m["twin"]: os.path.splitext(m["n"])[1][1:].upper() for m in ph.values() if m.get("twin")}
        for pid, m in ph.items():
            if not m.get("rw") and m.get("rwx") != raws.get(pid):
                m["rwx"] = raws.get(pid)
                changed = True
        for pid, m in ph.items():
            if os.path.splitext(m["n"])[1].lower() in (".gif", ".png", ".webp") and "anim" not in m:
                m["anim"] = alb_anim(os.path.join(p, m["n"]))
                changed = True
        by_of = {v["of"]: {"n": v["n"], "sz": v["sz"], "mt": v["mt"]} for v in ph.values() if v.get("of")}
        for pid, m in ph.items():
            if m.get("anim") == 1:                              # 會動的 GIF：自己就是會動的那段（轉成影片放）
                lv = {"n": m["n"], "sz": m["sz"], "mt": m["mt"]}
                if m.get("lv") != lv:
                    m["lv"] = lv
                    changed = True
            elif not m.get("vid"):
                lv = by_of.get(pid) or ({"n": m["n"], "sz": m["sz"], "mt": m["mt"], "mp": m["mp"]} if m.get("mp") else None)   # 安卓動態照片：會動的那段在自己裡面
                if m.get("lv") != lv:
                    m["lv"] = lv
                    changed = True
        mu = alb_music_in(p) if p else None
        if mu != idx.get("mu"):
            changed = True
        if changed or "order" not in idx:
            def key(i):
                m = ph[i]
                return (m["x"].get("dt") or time.strftime("%Y:%m:%d %H:%M:%S", time.localtime(m["mt"])), m["n"].lower())
            show = [i for i in ph if not ph[i].get("of") and not ph[i].get("twin") and not (ph[i].get("vid") and not 0 < ph[i].get("dur", 0) <= ALB_VMAX)]
            with ALB_IDX_LOCK:
                cur_ph = (ALB["idx"].get(aid) or {}).get("ph") or {}
                for pid, m in ph.items():                      # 保留掃描期間背景標上的壞圖記號
                    cm = cur_ph.get(pid)
                    if cm and cm.get("sz") == m.get("sz") and cm.get("mt") == m.get("mt"):
                        if cm.get("bad") and not m.get("bad") and cm.get("mv") == m.get("mv"):   # 照片資訊重讀過（新版讀得懂了）就不沿用舊的壞圖記號
                            m["bad"] = cm["bad"]
                        if cm.get("vbad", 0) > m.get("vbad", 0):
                            m["vbad"] = cm["vbad"]
                        if cm.get("rbad", 0) > m.get("rbad", 0):
                            m["rbad"] = cm["rbad"]
                idx = {"ph": ph, "order": sorted(show, key=key), "mu": mu}
                os.makedirs(ALB_CACHE, mode=0o700, exist_ok=True)
                sec_dump(fn, idx)
                ALB["idx"][aid] = idx
        return idx


def alb_anim(path):
    """會動的圖嗎：GIF（好幾格）、APNG（會動的 PNG）回 1（轉成影片放），會動的 WebP 回 2（直接給瀏覽器放）"""
    try:
        with alb_safe_open(path) as f:
            b = f.read(32 << 20)
    except OSError:
        return 0
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return 1 if b.count(b"\x21\xf9\x04") > 1 else 0
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        p = 8
        while p + 12 <= len(b):
            ln = struct.unpack_from(">I", b, p)[0]
            ct = b[p + 4:p + 8]
            if ct == b"acTL":
                return 1
            if ct in (b"IDAT", b"IEND") or p + 12 + ln > len(b):
                return 0
            p += 12 + ln
        return 0
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP" and b[12:16] == b"VP8X" and len(b) > 20:
        return 2 if b[20] & 0x02 else 0
    return 0


def alb_webp_still(path):
    """會動的 WebP 的第一格，包成一張普通的 WebP（ffmpeg 讀不了會動的 WebP）"""
    try:
        with alb_safe_open(path) as f:
            b = f.read(64 << 20)
    except OSError:
        return None
    if b[:4] != b"RIFF" or b[8:12] != b"WEBP":
        return None
    try:
        p = 12
        while p + 8 <= len(b):
            t, n = b[p:p + 4], struct.unpack("<I", b[p + 4:p + 8])[0]
            if t == b"ANMF" and p + 8 + n <= len(b) and n >= 16:
                d = b[p + 8:p + 8 + n]
                fw, fh = int.from_bytes(d[6:9], "little") + 1, int.from_bytes(d[9:12], "little") + 1
                sub, q, out, alpha = d[16:], 0, b"", False
                while q + 8 <= len(sub):
                    st, sn = sub[q:q + 4], struct.unpack("<I", sub[q + 4:q + 8])[0]
                    if st == b"ALPH":
                        alpha = True
                    if st in (b"ALPH", b"VP8 ", b"VP8L"):
                        out += sub[q:q + 8 + sn + (sn & 1)]
                    q += 8 + sn + (sn & 1)
                if alpha:
                    out = b"VP8X" + struct.pack("<I", 10) + bytes([0x10, 0, 0, 0]) + (fw - 1).to_bytes(3, "little") + (fh - 1).to_bytes(3, "little") + out
                return b"RIFF" + struct.pack("<I", 4 + len(out)) + b"WEBP" + out if out else None
            p += 8 + n + (n & 1)
    except (struct.error, ValueError):
        return None
    return None


def alb_webp_clean(root, name):
    """會動的 WebP 給朋友看：拿掉 EXIF、XMP（可能有定位）"""
    with alb_open_under(root, name) as f:
        b = f.read((64 << 20) + 1)
    if len(b) > 64 << 20 or b[:4] != b"RIFF" or b[8:12] != b"WEBP" or int.from_bytes(b[4:8], "little") != len(b) - 8:
        return None
    out, p = [], 12
    while p + 8 <= len(b):
        t, n = b[p:p + 4], struct.unpack("<I", b[p + 4:p + 8])[0]
        end = p + 8 + n + (n & 1)
        if end > len(b):
            return None
        c = b[p:end]
        if t == b"ANMF":
            frame, frame_end = p + 24, p + 8 + n
            if frame >= frame_end:
                return None
            while frame + 8 <= frame_end:
                ftype, size = struct.unpack_from("<4sI", b, frame)
                if ftype not in (b"ALPH", b"VP8 ", b"VP8L"):
                    return None
                frame += 8 + size + (size & 1)
            if frame != frame_end:
                return None
        if t == b"VP8X" and len(c) > 8:
            c = c[:8] + bytes([c[8] & ~0x0C]) + c[9:]  # 拿掉「有 EXIF、XMP」的旗子
        if t in (b"VP8X", b"ICCP", b"ANIM", b"ANMF", b"ALPH", b"VP8 ", b"VP8L"):
            out.append(c)
        p = end
    if p != len(b) or not out:
        return None
    body = b"".join(out)
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WEBP" + body


def alb_music_in(p):
    """資料夾裡第一首歌（照檔名排）：幻燈片的背景音樂"""
    try:
        with os.scandir(p) as it:
            songs = sorted((e.name, e.stat(follow_symlinks=False).st_size) for e in it
                           if not e.name.startswith(".") and os.path.splitext(e.name)[1].lower() in ALB_AUD and e.is_file(follow_symlinks=False))
    except OSError:
        return None
    return {"n": songs[0][0], "sz": songs[0][1]} if songs else None


def alb_ckey(a, pid, m, root=None, wm=None):
    root = (alb_root() or "") if root is None else root
    wm = ((a.get("wm") or "") if alb_wm_bake(a) else "") if wm is None else wm
    lv = m.get("lv")
    lv_tag = f"|{lv['sz']}:{lv['mt']}" if isinstance(lv, dict) else ""
    video_tag = "|clean-mp4" if m.get("vid") or lv else ""
    return hashlib.sha256(f"{root}/{a['dir']}/{m['n']}|{m['sz']}|{m['mt']}{lv_tag}{video_tag}|2048|{wm}{('|t' if m.get('hdr') else '') if m.get('vid') else '|c3'}".encode()).hexdigest()[:24]


def alb_cfile(ck, kind):
    return os.path.join(ALB_CACHE, f"{ck}-{kind}.jpg")


def alb_cv(m):
    # SDR 照片改用 WebP，HDR JPEG 和影片封面沿用既有快取。
    return "c4" if m.get("vid") else "c5" if m.get("hdr") else "c6"



def alb_cv_ok(ck, m):
    """這張的小圖大圖是不是照現在的做法做的（做好時留一個記號檔）"""
    return os.path.exists(alb_cfile(ck, alb_cv(m)))


def alb_v(ck, m):
    """網頁拿圖用的版本：重做過就換一個，瀏覽器和朋友那頁的離線快取才會抓新的"""
    return ck[:8] + (alb_cv(m) if alb_cv_ok(ck, m) else "")


def alb_q_b64(ck):
    """模糊預覽圖的 base64：記在記憶體裡，不用每次開相簿都從硬碟一張張解密"""
    with ALB_CACHE_LOCK:
        q = ALB["qcache"].get(ck)
    if q is not None:
        return q
    try:
        q = base64.b64encode(sec_read(alb_cfile(ck, "q"))).decode()
    except (OSError, ValueError):
        return ""
    with ALB_CACHE_LOCK:
        _alb_cap_dict(ALB["qcache"], 4000, 1000)
        ALB["qcache"][ck] = q
    return q


def alb_ready_n(a, idx=None):
    idx = idx or alb_index(a, scan=False)
    ph = idx.get("ph") or {}
    order = idx.get("order") or []
    if not ph or not order:
        return 0, 0
    root = alb_root() or ""
    wm = (a.get("wm") or "") if alb_wm_bake(a) else ""
    done = sum(1 for pid in order if ph[pid].get("bad") or os.path.exists(alb_cfile(alb_ckey(a, pid, ph[pid], root, wm), "s")))
    return done, len(order)


def alb_vready_n(a, idx=None):
    """影片、原況照片會動的那段：好了幾個／總共幾個（算法跟 alb_manifest 的 vprep 一樣）"""
    idx = idx or alb_index(a, scan=False)
    ph, hid, raw = idx.get("ph") or {}, alb_hid(a), alb_raw_ok(a)
    root = alb_root() or ""
    wm = (a.get("wm") or "") if alb_wm_bake(a) else ""
    done = tot = 0
    for pid in idx.get("order") or []:
        m = ph.get(pid) or {}
        if pid in hid or not (m.get("vid") or m.get("lv")):
            continue
        ck, bad = alb_ckey(a, pid, m, root, wm), m.get("vbad", 0) >= ALB_VV
        if m.get("vid"):
            tot += 1
            done += bool(bad or (raw and alb_vinfo(ck, "r")) or alb_vinfo(ck, "v"))
        elif (lr := raw and alb_vinfo(ck, "n")) or not bad:
            tot += 1
            done += bool(lr or alb_vinfo(ck, "m"))
    return done, tot


# ── 小圖、大圖：交給 ffmpeg（主機上的，沒有就借雲端硬碟容器裡的） ──
def alb_ff():
    if ALB["ff"] is False and not os.environ.get("SENTINEL_ALB_FF") and time.time() - ALB.get("ff_t", 0) > 600:
        ALB["ff"] = None                               # 之前找不到：十分鐘後再找一次（後來才裝、雲端硬碟後來才開）
    if ALB["ff"] is not None:
        return ALB["ff"] or None
    was = ALB.get("ff_t", 0)
    ALB["ff_t"] = time.time()
    try:
        return alb_ff_find()
    finally:
        if was and ALB["ff"]:                          # 之前沒有、現在有了：叫每本相簿把「做不出小圖」的重做
            threading.Thread(target=lambda: [alb_kick(i) for i in list(alb_all())], daemon=True).start()


def alb_ff_find():
    env = os.environ.get("SENTINEL_ALB_FF")
    if env:
        ALB["ff"] = (False if env == "none" else (env.split(), None))
        return ALB["ff"] or None
    ff = shutil.which("ffmpeg")
    if ff:
        ALB["ff"] = ([ff], None)
    elif shutil.which("docker"):
        ALB["ff"] = False
        for c in (["nice", "-n", "17", "ffmpeg"], ["ffmpeg"]):   # 容器裡也調低優先順序（外面的 nice 管不到容器裡的程式）；容器裡沒有 nice 就照舊
            try:
                if subprocess.run(["docker", "exec", "vps-cloud", *c, "-version"], capture_output=True, timeout=20).returncode == 0:
                    ALB["ff"] = (["docker", "exec", "-i", "vps-cloud", *c], "/folder")
                    break
            except (OSError, subprocess.SubprocessError):
                break
    else:
        ALB["ff"] = False
    return ALB["ff"] or None


ALB_ROT = {2: "hflip,", 3: "hflip,vflip,", 4: "vflip,", 5: "transpose=0,", 6: "transpose=1,", 7: "transpose=3,", 8: "transpose=2,"}


ALB_FF_UID = 1000                                                 # ffmpeg 用雲端硬碟那個一般帳號跑
ALB_STALL = float(os.environ.get("SENTINEL_ALB_STALL") or 180)   # 轉影片多久沒進度就當卡住（測試可以調短）
# 停掉容器裡還在跑、寫到這個暫存資料夾（$0）的程式：一個一個看 /proc 裡的指令（自己這個 sh 除外），不用另外裝 pkill
ALB_STOP_SH = 'for d in /proc/[0-9]*; do p=${d#/proc/}; [ "$p" = "$$" ] && continue; tr "\\000" " " < "$d/cmdline" 2>/dev/null | grep -qF -- "$0" && kill -9 "$p"; done; true'
ALB_FF_MEM = 3 << 30                                              # ffmpeg 最多用這麼多記憶體


def alb_ff_popen_kw(mount=None):
    """降權給一般帳號執行本機 ffmpeg（改用 Python 內建 user/group，避開多執行緒 preexec_fn 死鎖風險）"""
    if not mount and os.geteuid() == 0:
        return {"user": ALB_FF_UID, "group": ALB_FF_UID, "extra_groups": []}
    return {}


def alb_ff_wrap(cmd, mount=None):
    """本機 ffmpeg 套用記憶體上限（prlimit）與低優先權（nice）"""
    pre = ["nice", "-n", "17"]
    if not mount and shutil.which("prlimit"):
        pre = ["prlimit", f"--as={ALB_FF_MEM}", *pre]
    return [*pre, *cmd]


def alb_ff_give(path):
    """給一般帳號用的暫存檔（浮水印的字）：改成它的"""
    ff = alb_ff()
    if os.geteuid() == 0 and ff and not ff[1]:
        try:
            os.lchown(path, ALB_FF_UID, ALB_FF_UID)
        except OSError:
            pass


def alb_run_ff(args, data=None, src=None, timeout=120, raw=0, aid=None):
    ff = alb_ff()
    if not ff:
        return None
    cmd, mount = ff
    fin = None
    th = ["-threads", "1", "-filter_threads", "1"] if ALB_CPU <= 2 else []
    try:
        if src:
            if mount:                                   # 容器裡看到的雲端硬碟在 /folder
                root = alb_root()
                if not root or not src.startswith(root):
                    return None
                args = [a if a != "{src}" else mount + src[len(root):] for a in args]
            else:
                fin = alb_safe_open(src)                # 哨兵安全打開，ffmpeg 只拿到這個檔案
                args = [a if a != "{src}" else "fd:" for a in args]
        rc, out, _ = alb_run_proc(alb_ff_wrap([*cmd, "-v", "error", "-nostdin", "-y", *th, *args], mount),
                                  aid=aid, stdin=fin, input_bytes=None if fin else data, timeout=timeout,
                                  popen_kw=alb_ff_popen_kw(mount))
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        if fin:
            fin.close()
    if raw:                                             # 要的是原始像素：長度對才算（-1：有多少算多少）
        return out if rc == 0 and (len(out) == raw or raw < 0 and out) else None
    return out if rc == 0 and (out[:2] == b"\xff\xd8" or (out[:4] == b"RIFF" and out[8:12] == b"WEBP")) else None


def alb_vpick(src, dur, aid=None):
    """影片封面：前面一段平均抽 8 格（96×96 灰階），挑最清楚、不太暗不過曝的那一格；回傳秒數"""
    d0 = min(1.0, dur / 3)
    if dur < 1.5:
        return d0
    t0, w, k, n = min(.3, dur / 10), min(8.0, dur * .6), 8, 96
    px = alb_run_ff(["-ss", f"{t0:.2f}", "-t", f"{w:.2f}", "-i", "{src}", "-an", "-vf", f"fps={k / w:.4f},scale={n}:{n}:flags=area,format=gray",
                     "-frames:v", str(k), "-f", "rawvideo", "-pix_fmt", "gray", "-"], src=src, timeout=120, raw=-1, aid=aid)
    if not px or len(px) < n * n:
        return d0
    best, bt = -1.0, d0
    for j in range(min(k, len(px) // (n * n))):
        f = px[j * n * n:(j + 1) * n * n]
        mean = sum(f) / len(f)
        if not 25 <= mean <= 225:                      # 全黑（片頭）、一片白的不要
            continue
        v = 0.0
        for y in range(1, n - 1, 2):
            r, u, dn = f[y * n:(y + 1) * n], f[(y - 1) * n:y * n], f[(y + 1) * n:(y + 2) * n]
            v += sum((4 * c - a - b - e - g) ** 2 for c, a, b, e, g in zip(r[1:-1], r[:-2], r[2:], u[1:-1], dn[1:-1]))
        if v > best:
            best, bt = v, t0 + (j + .5) * w / k
    return round(bt, 2)


def alb_ff_src(src):
    ff = alb_ff()
    if not ff:
        return None, None
    cmd, mount = ff
    if mount:
        root = alb_root()
        if not root or not src.startswith(root):
            return None, None
        return cmd, mount + src[len(root):]
    return cmd, src


def alb_ff_info(src):
    """ffmpeg -i 印出來的檔案資訊（沒有輸出檔，所以它會說失敗，照樣讀得到）"""
    cmd, s2 = alb_ff_src(src)
    if not cmd:
        return ""
    ff = alb_ff()
    mount = ff[1] if ff else None
    try:
        with (open(os.devnull, "rb") if mount else alb_safe_open(src)) as fin:
            r = subprocess.run(alb_ff_wrap([*cmd, "-hide_banner", "-nostdin", "-i", s2 if mount else "fd:"], mount), stdin=fin,
                               capture_output=True, timeout=60, **alb_ff_popen_kw(mount))
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stderr.decode("utf-8", "replace")


def alb_safe_open(path):
    """安全打開降權暫存檔：不跟隨符號連結、只開一般檔案（避免被攻破的轉檔程式用捷徑偷讀主機檔案）"""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("not a regular file")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def alb_open_under(root, rel):
    """從雲端根目錄逐層不跟隨符號連結開啟一般檔案（防止 UID 1000 替換中間目錄為符號連結）"""
    parts = [p for p in str(rel or "").replace("\\", "/").split("/") if p]
    if not root or not parts or any(p in (".", "..") for p in parts):
        raise OSError("bad path")
    fl_dir = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fl_reg = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    dfd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        for seg in parts[:-1]:
            nfd = os.open(seg, fl_dir, dir_fd=dfd)
            os.close(dfd)
            dfd = nfd
        fd = os.open(parts[-1], fl_reg, dir_fd=dfd)
    finally:
        os.close(dfd)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("not a regular file")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def alb_safe_read(path, limit):
    with alb_safe_open(path) as f:
        b = f.read(limit + 1)
    return b if len(b) <= limit else b""


def alb_make(a, pid, m, edge=2048, force=False):
    """做大圖（長邊 2048）、小圖（高 480）、模糊預覽（寬 24）；不留任何 EXIF，但照原樣留著色彩描述檔、HDR 增益圖
    edge=ALB_XL 時只做大螢幕用的清晰版 x（有人在大螢幕打開才做）；force：已經有了也重做（換新做法時，舊的先照常給人看）"""
    p = alb_path(a["dir"])
    if not p:
        return False
    ck = alb_ckey(a, pid, m)
    xl = edge != 2048
    if os.path.exists(alb_cfile(ck, "x" if xl else "s")) and not force:
        return True
    src = os.path.join(p, m["n"])
    ext = os.path.splitext(m["n"])[1].lower()
    aid = a.get("id")
    rot_ok = ext in (".jpg", ".jpeg", ".png", ".webp") or ext in PIC_RAW
    rot = ALB_ROT.get(m.get("ori", 1), "") if rot_ok else ""
    pre = ["-ss", f"{alb_vpick(src, m.get('dur', 0), aid=aid) if not xl else min(1.0, m.get('dur', 0) / 3):.2f}"] if m.get("vid") else []   # 影片：前幾秒裡最清楚的一格當封面
    use_webp = alb_ff_enc("libwebp")
    hdr_big = bool(m.get("hdr") and not m.get("vid"))
    webp_big = use_webp and not m.get("hdr") and not m.get("vid")
    # HDR 大圖用 4:2:0 JPEG，沒有 WebP 編碼器時一般照片用 4:4:4 JPEG。
    fmt, quality = ("yuvj420p", "2") if hdr_big else ("yuvj444p", "3")
    jout_b = ["-map_metadata", "-1", "-frames:v", "1", "-c:v", "mjpeg", "-pix_fmt", fmt, "-q:v", quality]
    jout_s = ["-map_metadata", "-1", "-frames:v", "1", "-c:v", "mjpeg", "-pix_fmt", "yuvj420p", "-q:v", "4"]
    jout_q = ["-map_metadata", "-1", "-frames:v", "1", "-c:v", "mjpeg", "-pix_fmt", "yuvj420p", "-q:v", "6"]
    wc = "2" if ALB_CPU <= 1 else "3"
    webp_args = ["-map_metadata", "-1", "-frames:v", "1", "-c:v", "libwebp", "-compression_level", wc, "-q:v"]
    wout_s = [*webp_args, "84"]
    wout_q = ["-map_metadata", "-1", "-frames:v", "1", "-c:v", "libwebp", "-compression_level", "1", "-q:v", "68"]
    big_args = [*webp_args, "95" if xl else "90"] if webp_big else jout_b
    out_b = ["-f", "webp" if webp_big else "image2pipe", *big_args]
    out_s = ["-f", "webp", *wout_s] if use_webp else ["-f", "image2pipe", *jout_s]
    out_q = ["-f", "webp", *wout_q] if use_webp else ["-f", "image2pipe", *jout_q]
    tiny_scale = "scale=24:'max(2,2*round(12*ih/iw))':flags=area"  # 超寬照片也至少要有兩列
    scale = f"scale='if(gt(iw,ih),min({edge},iw),-2)':'if(gt(iw,ih),-2,min({edge},ih))':flags=lanczos"
    vf, tf = rot + (alb_vfix(m) if m.get("vid") else "") + scale, None
    hv = H = rawb = None
    if ext in ALB_HEIF and not m.get("vid"):           # HEIC：自己拆拼圖交給 ffmpeg 解（ffmpeg 6 打不開 HEIC）
        H = pic_heif(src)
        hv = pic_heif_hevc(src, H, H["pitm"]) if H and H["pitm"] is not None else None
        if hv and hv["vf"]:
            vf = hv["vf"] + "," + scale
    elif ext in PIC_RAW:                               # 相機原始檔：用相機放在裡面的全尺寸預覽
        rj = pic_raw_jpeg(src)
        if rj:
            try:
                with alb_safe_open(src) as f:
                    f.seek(rj[0])
                    rawb = f.read(rj[1])
            except OSError:
                return False
        else:                                          # CR3 開 HDR PQ 拍的：只有 HEVC 預覽，跟相機的 HEIF 一樣交給 ffmpeg、壓成一般亮度
            hv = pic_cr3_hevc(src) if ext == ".cr3" else None
            if not hv:
                return False
            vf = hv["vf"] + "," + vf
    hdr_tm = ""
    if hv:
        icc, nclx = pic_heif_colr(H, H["pitm"]) if H else (None, hv.get("nclx"))
        if nclx and nclx[1] in (16, 18) and alb_ff_has("zscale"):   # 相機的 HLG／PQ：先壓成一般亮度的底圖（Display P3，自然高光滾降）
            hdr_tm = (f"zscale=t=linear:npl=203:tin={'arib-std-b67' if nclx[1] == 18 else 'smpte2084'}:pin=2020:min=2020_ncl,format=gbrpf32le,"
                      "zscale=p=smpte432,tonemap=hable:desat=1.5,zscale=t=iec61966-2-1:m=bt709:r=full,")
            icc = pic_icc_make("p3")
        else:
            icc = alb_heif_cs(icc, nclx)[0]
        vf = hdr_tm + vf
    elif rawb:
        icc = pic_cs(pic_jpeg_icc(rawb), {"csp": 0xFFFF, "iop": "R03"} if m.get("cs") == "Adobe RGB" else {})[0]
    else:
        icc = alb_src_icc(src, ext, m)
    lin_vf = vf
    if ALB_CPU >= 4 and not hdr_tm and not hv and not m.get("vid") and alb_ff_has("zscale"):   # 4 核以上主機才啟用線性光縮放，避免 1～2 核 VPS 過載（全尺寸換成浮點數，2400 萬像素要快 300 MB）
        # 在浮點 RGB 中按光量縮小，避免細亮線與亮暗交界變暗。
        # Adobe RGB 用接近 2.2 的曲線，縮放前後使用同一條曲線，保留原本的 ICC。
        trc = "bt470m" if not hdr_big and m.get("cs") == "Adobe RGB" else "iec61966-2-1"
        # 明確指定編碼器的矩陣與範圍，避免 FFmpeg 9 用 BT.709 矩陣轉出偏色的紅色。
        target = "limited,format=yuv420p" if webp_big else "full,format=yuv444p"
        lin_scale = (f"zscale=t=linear:tin={trc}:pin=bt709:min=bt470bg:rin=full:p=bt709:m=bt709:r=full,format=gbrpf32le,{scale},"
                     f"zscale=t={trc}:p=bt709:m=bt470bg:r={target}")
        lin_vf = vf.replace(scale, lin_scale, 1)
    big = small = tiny = qa_px = None
    ff = alb_ff()
    th = ["-threads", "1", "-filter_threads", "1"] if ALB_CPU <= 2 else []
    is_img = lambda b: b.startswith(b"\xff\xd8") or (b[:4] == b"RIFF" and b[8:12] == b"WEBP")
    try:
        if alb_wm_bake(a):                                 # 浮水印：右下角半透明白字（放進 try 內避免例外漏刪暫存檔）
            tf = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")  # noqa: SIM115
            tf.write(a["wm"])
            tf.close()
            alb_ff_give(tf.name)
            wm_f = (f",drawtext=fontfile='{alb_font(a['wm'])}':textfile='{tf.name}':expansion=none:fontcolor=white@0.6:fontsize='min(w,h)*0.042'"
                    ":x='w-tw-min(w,h)*0.035':y='h-th-min(w,h)*0.035':shadowcolor=black@0.35:shadowx=2:shadowy=2")
            vf += wm_f
            lin_vf += wm_f
        still = alb_webp_still(src) if m.get("anim") == 2 else None
        in_args = (["-f", "webp_pipe", "-i", "pipe:0"] if still else
                   ["-f", "hevc", "-i", "pipe:0"] if hv else
                   ["-noautorotate", "-f", "mjpeg", "-i", "pipe:0"] if rawb else
                   (["-noautorotate"] if rot_ok else []) + pre + ["-i", "{src}"])
        in_data = still if still else hv["bs"] if hv else rawb if rawb else None
        in_src = None if in_data is not None else src
        tmo = 240 if hv else 180
        if not xl and ff and not ff[1]:                # 本機 ffmpeg：讀一次原圖同時產出大圖、小圖、模糊圖、畫質評分（省掉 3 次重複啟動與解碼）
            tdir = tempfile.mkdtemp(prefix="vsalb-")
            alb_ff_give(tdir)
            try:
                need_qa = not m.get("vid")
                fl = os.path.join(tdir, "l.webp" if webp_big else "l.jpg")
                fs = os.path.join(tdir, "s.webp" if use_webp else "s.jpg")
                fq = os.path.join(tdir, "q.webp" if use_webp else "q.jpg")
                fa = os.path.join(tdir, "a.raw")
                for use_vf in ([lin_vf, vf] if lin_vf != vf else [vf]):
                    if aid and aid not in alb_all():
                        break
                    fc = (f"[0:v]{use_vf},split={4 if need_qa else 3}[b0][s0][q0]{'[a0]' if need_qa else ''};"
                          f"[s0]scale=-2:'min(480,ih)':flags=lanczos[s];[q0]{tiny_scale}[q]"
                          + (f";[a0]scale={ALB_QA_N}:{ALB_QA_N}:flags=area,format=gray[a]" if need_qa else ""))
                    margs = [*th, *(a_ if a_ != "{src}" else "fd:" for a_ in in_args), "-filter_complex", fc,
                             "-map", "[b0]", *big_args, fl,
                             "-map", "[s]", *(wout_s if use_webp else jout_s), fs,
                             "-map", "[q]", *(wout_q if use_webp else jout_q), fq,
                             *(["-map", "[a]", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", fa] if need_qa else [])]
                    cmd_m = alb_ff_wrap([*ff[0], "-v", "error", "-nostdin", "-y", *margs])
                    if in_src:
                        with alb_safe_open(in_src) as fin:
                            rc, _, _ = alb_run_proc(cmd_m, aid=aid, stdin=fin, timeout=tmo, popen_kw=alb_ff_popen_kw())
                    else:
                        rc, _, _ = alb_run_proc(cmd_m, aid=aid, input_bytes=in_data, timeout=tmo, popen_kw=alb_ff_popen_kw())
                    if rc == 0 and os.path.lexists(fl) and os.path.lexists(fs):
                        b0 = alb_safe_read(fl, 32 << 20)
                        s0 = alb_safe_read(fs, 32 << 20)
                        if is_img(b0) and is_img(s0):
                            big, small = b0, s0
                            if os.path.lexists(fq):
                                q0 = alb_safe_read(fq, 1 << 20)
                                if is_img(q0):
                                    tiny = q0
                            if need_qa and os.path.lexists(fa):
                                a0 = alb_safe_read(fa, ALB_QA_N * ALB_QA_N)
                                if len(a0) == ALB_QA_N * ALB_QA_N:
                                    qa_px = a0
                            break
            except (OSError, subprocess.SubprocessError):
                big = small = tiny = qa_px = None
            finally:
                shutil.rmtree(tdir, ignore_errors=True)
        if not big and (not aid or aid in alb_all()):
            if xl and lin_vf != vf:
                big = alb_run_ff([*in_args, "-vf", lin_vf, *out_b, "-"], src=in_src, data=in_data, timeout=tmo, aid=aid)
            if not big and (not aid or aid in alb_all()):
                big = alb_run_ff([*in_args, "-vf", vf, *out_b, "-"], src=in_src, data=in_data, timeout=tmo, aid=aid)
    finally:
        if tf:
            try:
                os.remove(tf.name)
            except OSError:
                pass
    if not big:
        return False
    srgb = icc or pic_icc_make("srgb")                 # 一般照片也標 sRGB：沒標的話 Firefox、Windows 接廣色域螢幕會把顏色放到最豔（模糊預覽不標，它寫在清單裡，省流量）
    if xl:
        big = pic_icc_put(big, srgb)
        if m.get("hdr"):
            try:
                big = alb_hdr_put(big, src, ext, m, H, hv, rot, hdr_tm) or big
            except (OSError, ValueError, struct.error, IndexError, ZeroDivisionError, OverflowError):
                pass
            if not alb_has_gain(big):
                return False  # 保留一般大圖，不要把沒有增益圖的版本快取成清晰版。
        os.makedirs(ALB_CACHE, mode=0o700, exist_ok=True)
        sec_write(alb_cfile(ck, "x"), big)
        return True
    if not small:
        small = alb_run_ff(["-f", "webp_pipe" if webp_big else "mjpeg", "-i", "pipe:0", "-vf", "scale=-2:'min(480,ih)':flags=lanczos", *out_s, "-"], data=big)
    if not tiny:
        sraw = small or big
        sfmt = "webp_pipe" if sraw[:4] == b"RIFF" and sraw[8:12] == b"WEBP" else "mjpeg"
        tiny = alb_run_ff(["-f", sfmt, "-i", "pipe:0", "-vf", tiny_scale, *out_q, "-"], data=sraw)
    if not small:
        return False
    big, small = pic_icc_put(big, srgb), pic_icc_put(small, srgb)   # 色彩描述檔照原樣放回去（JPEG 與 WebP 皆支援，瀏覽器才知道該怎麼顯示）
    if icc and tiny:
        tiny = pic_icc_put(tiny, icc)
    sdr = big
    if hdr_big:                                       # HDR：增益圖跟著大圖一起放（HDR 螢幕上亮部照樣亮）
        try:
            big = alb_hdr_put(big, src, ext, m, H, hv, rot, hdr_tm) or big
        except (OSError, ValueError, struct.error, IndexError, ZeroDivisionError, OverflowError):
            big = sdr
        if force and not alb_has_gain(big):
            return False  # 更新失敗時保留上一版，避免把既有 HDR 覆寫成 SDR。
    os.makedirs(ALB_CACHE, mode=0o700, exist_ok=True)
    for kind, b in (("l", big), ("q", tiny or b""), ("s", small)):   # 小圖最後寫：有小圖就代表三個都好了
        if b:
            sec_write(alb_cfile(ck, kind), b)
    if hdr_big and not force and not alb_has_gain(big):
        alb_cv_delay(ck)  # 新照片先顯示可用的 SDR，等下次補做 HDR。
    else:
        alb_cv_mark(ck, m, force)
    alb_qa_make(a, pid, m, sdr, px=qa_px)
    return True


ALB_CV_RETRY = {}


def alb_cv_delay(ck):
    """更新失敗時保留舊圖。重試間隔逐步拉長，避免壞檔每次開相簿都觸發重做。"""
    with ALB_LOCK:
        count = ALB_CV_RETRY.get(ck, (0, 0))[0]
        wait = (60, 300, 3600, 86400)[min(count, 3)]
        ALB_CV_RETRY[ck] = (count + 1, time.monotonic() + wait)
        _alb_cap_dict(ALB_CV_RETRY, 20000, 4000)


def alb_cv_due(ck):
    retry = ALB_CV_RETRY.get(ck)
    return not retry or time.monotonic() >= retry[1]


def alb_cv_mark(ck, m, redo=False):
    """記下這張是照現在的做法做的；重做的把大螢幕清晰版 x 拿掉（有人打開再照新做法做）"""
    try:
        if redo:
            try:
                os.remove(alb_cfile(ck, "x"))
            except FileNotFoundError:
                pass
        sec_write(alb_cfile(ck, alb_cv(m)), b"1")
        with ALB_LOCK:
            ALB_CV_RETRY.pop(ck, None)
    except OSError:
        alb_cv_delay(ck)


ALB_FFHAS = {}


def alb_ff_has(name):
    """這個 ffmpeg 有沒有某個濾鏡（zscale 要 libzimg）"""
    if name not in ALB_FFHAS:
        ff = alb_ff()
        ok = False
        if ff:
            try:
                r = subprocess.run([*ff[0], "-hide_banner", "-filters"], capture_output=True, timeout=30)
                ok = re.search(rb"\s" + name.encode() + rb"\s", r.stdout) is not None
            except (OSError, subprocess.SubprocessError):
                ok = False
        ALB_FFHAS[name] = ok
    return ALB_FFHAS[name]


def alb_ff_enc(name):
    """這個 ffmpeg 有沒有某個編碼器（例如 libwebp）"""
    key = "enc:" + name
    if key not in ALB_FFHAS:
        ff = alb_ff()
        ok = False
        if ff:
            try:
                r = subprocess.run([*ff[0], "-hide_banner", "-encoders"], capture_output=True, timeout=30)
                ok = re.search(rb"\s" + name.encode() + rb"\s", r.stdout) is not None
            except (OSError, subprocess.SubprocessError):
                ok = False
        ALB_FFHAS[key] = ok
    return ALB_FFHAS[key]


def alb_src_icc(src, ext, m):
    """JPEG、PNG、WebP 原檔的色彩描述檔（sRGB 回 None）"""
    try:
        if ext in (".jpg", ".jpeg"):
            with open(src, "rb") as f:
                b = f.read(512 << 10)
            return pic_cs(pic_jpeg_icc(b), {"csp": 0xFFFF, "iop": "R03"} if m.get("cs") == "Adobe RGB" else {})[0]
        if ext == ".png":
            return pic_cs(pic_png_icc(src), {})[0]
        if ext == ".webp":
            return pic_cs(pic_webp_icc(src), {})[0]
    except OSError:
        pass
    return None


def alb_jpeg_wh(b):
    for mk, s, e in pic_jpeg_segs(b):
        if mk in (0xC0, 0xC1, 0xC2) and e - s >= 5:
            h, w = struct.unpack(">HH", b[s + 1:s + 5])
            return w, h
    return 0, 0


def alb_hdr_put(big, src, ext, m, H, hv, rot, hdr_tm):
    """做 HDR 增益圖（大圖一半的大小），接在大圖後面變成 Ultra HDR JPEG"""
    bw, bh = alb_jpeg_wh(big)
    if not (bw and bh):
        return None
    gw, gh = max(2, bw // 2 // 2 * 2), max(2, bh // 2 // 2 * 2)
    gray = ["-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    lut, g = None, None
    if hdr_tm:                                         # 相機 HLG／PQ：自己算 HDR 比底圖亮幾倍
        return alb_hdr_from_hlg(big, hv, gw, gh, hdr_tm)
    if H and hv:
        aux = pic_heif_aux(H, pic_heif_target(H, H["pitm"]), PIC_APPLE_GM)
        st = m.get("hd")
        if not aux or not st:
            return None
        gv = pic_heif_hevc(src, H, aux)
        if not gv:
            return None
        px = alb_run_ff(["-f", "hevc", "-i", "pipe:0", "-vf", (gv["vf"] + "," if gv["vf"] else "") + f"scale={gw}:{gh}:flags=bicubic,format=gray", *gray],
                        data=gv["bs"], timeout=120, raw=gw * gh)
        lut, g = pic_apple_lut(st), {"mn": 0.0, "mx": st, "ga": 1.0, "os": 0.0, "oh": 0.0, "cn": 0.0, "cx": st}
    else:
        got = pic_jpeg_gm(src, m.get("hd"))
        if not got:
            return None
        gmj, g, apple = got
        px = alb_run_ff(["-noautorotate", "-f", "mjpeg", "-i", "pipe:0", "-vf", f"{rot}scale={gw}:{gh}:flags=bicubic,format=gray", *gray],
                        data=gmj, timeout=120, raw=gw * gh)
        if apple:
            lut = pic_apple_lut(g["mx"])
    if not px:
        return None
    if lut:
        px = px.translate(lut)
    gm = alb_run_ff(["-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{gw}x{gh}", "-i", "pipe:0", "-frames:v", "1", "-f", "image2pipe", "-c:v", "mjpeg",
                     "-pix_fmt", "yuvj420p", "-q:v", "3", "-"], data=px)
    return pic_uhdr(big, gm, g) if gm else None


def alb_hdr_from_hlg(big, hv, gw, gh, hdr_tm):
    """HLG／PQ 的相機照片：一次解開 HEVC 同時算 HDR（線性、203 尼特＝1）和底圖（線性）的亮度，比值就是增益圖"""
    base = (hv["vf"] + "," if hv["vf"] else "")
    tin = "arib-std-b67" if "arib" in hdr_tm else "smpte2084"
    mix = "colorchannelmixer=.2289746:.6917385:.0792869:0:.2289746:.6917385:.0792869:0:.2289746:.6917385:.0792869,format=grayf32le"
    fc = (f"[0:v]{base}scale={gw}:{gh}:flags=bicubic,split=2[h0][s0];"
          f"[h0]zscale=t=linear:npl=203:tin={tin}:pin=2020:min=2020_ncl,format=gbrpf32le,zscale=p=smpte432,{mix}[hl];"
          f"[s0]{hdr_tm}zscale=t=linear,format=gbrpf32le,{mix}[sl];[hl][sl]vstack=inputs=2[o]")
    n = gw * gh
    both = alb_run_ff(["-f", "hevc", "-i", "pipe:0", "-filter_complex", fc, "-map", "[o]", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "grayf32le", "-"],
                      data=hv["bs"], timeout=240, raw=n * 8)
    if not both:
        return None
    hdr, sdr = both[:n * 4], both[n * 4:]
    hv_, sv = struct.unpack(f"<{n}f", hdr), struct.unpack(f"<{n}f", sdr)
    off = 1 / 64
    lg = [math.log2((max(h, 0) + off) / (max(s, 0) + off)) for h, s in zip(hv_, sv)]
    so = sorted(lg)
    mx = max(0.1, min(6.0, so[int(n * 0.999)]))
    mn = max(-1.0, min(0.0, so[int(n * 0.001)]))
    px = bytes(max(0, min(255, int((v - mn) / (mx - mn) * 255 + 0.5))) for v in lg)
    gm = alb_run_ff(["-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{gw}x{gh}", "-i", "pipe:0", "-frames:v", "1", "-f", "image2pipe", "-c:v", "mjpeg",
                     "-pix_fmt", "yuvj420p", "-q:v", "3", "-"], data=px)
    g = {"mn": mn, "mx": mx, "ga": 1.0, "os": off, "oh": off, "cn": 0.0, "cx": mx}
    return pic_uhdr(big, gm, g) if gm else None


# ── 智慧挑照片：清不清楚、曝光好不好（給每張打分數），長得像不像（給每張一個指紋） ──
ALB_QA_N = 384                                    # 縮成 384×384 的灰階來算
ALB_QAK = {}                                      # 相簿 → 上次補算分數的時間
ALB_QA = {}                                       # 快取鍵 → {"s": 分數, "h": 指紋}（讀過的記在記憶體，不用每次解密）
ALB_QAV = 2                                       # 分數的算法版本：2 起看對焦點（有對焦點的舊分數重算）


def alb_qa_calc(big, afp=None, px=None):
    """回傳 {"s": 0～100 分, "h": 16 碼指紋, "f": 對焦處清楚的程度 0～100（相機有記對焦點才有）}；算不出來回 None"""
    n = ALB_QA_N
    if px is None or len(px) != n * n:
        bfmt = "webp_pipe" if big[:4] == b"RIFF" and big[8:12] == b"WEBP" else "mjpeg"
        px = alb_run_ff(["-f", bfmt, "-i", "pipe:0", "-vf", f"scale={n}:{n}:flags=area,format=gray", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], data=big, raw=n * n)
    if not px:
        return None
    rows = [px[y * n:(y + 1) * n] for y in range(n)]
    g, cs = 6, n // 6                             # 清不清楚：切成 6×6 格，每格算邊緣的變化量，拿最清楚的三格（背景模糊的人像也算清楚）
    sm, sq, ct = [0.0] * (g * g), [0.0] * (g * g), [0] * (g * g)
    for y in range(1, n - 1):
        r, u, d, gy = rows[y], rows[y - 1], rows[y + 1], min(g - 1, y // cs) * g
        lap = [4 * c - a - b - e - f for c, a, b, e, f in zip(r[1:-1], r[:-2], r[2:], u[1:-1], d[1:-1])]
        for k in range(g):
            seg = lap[max(0, k * cs - 1):(k + 1) * cs - 1]
            sm[gy + k] += sum(seg)
            sq[gy + k] += sum(v * v for v in seg)
            ct[gy + k] += len(seg)
    var = sorted((sq[k] / ct[k] - (sm[k] / ct[k]) ** 2 for k in range(g * g) if ct[k]), reverse=True)
    v = sum(var[:3]) / 3 if len(var) >= 3 else 0
    fv = None
    if afp:                                       # 對焦點那一塊（至少 1/16 寬）：對到的地方糊了就是跑焦，背景再清楚也不算
        rr = max(12, int(n * max(afp[2], .06) / 2))
        cx, cy = int(afp[0] * n), int(afp[1] * n)
        a1, a2, cnt = 0.0, 0.0, 0
        for y in range(max(1, cy - rr), min(n - 1, cy + rr)):
            r, u, d = rows[y], rows[y - 1], rows[y + 1]
            for xx in range(max(1, cx - rr), min(n - 1, cx + rr)):
                lv = 4 * r[xx] - r[xx - 1] - r[xx + 1] - u[xx] - d[xx]
                a1 += lv
                a2 += lv * lv
                cnt += 1
        if cnt > 100:
            fv = a2 / cnt - (a1 / cnt) ** 2
    hist = [px.count(i) for i in range(256)]
    tot = n * n
    mean = sum(i * c for i, c in enumerate(hist)) / tot
    std = (sum(c * (i - mean) ** 2 for i, c in enumerate(hist)) / tot) ** .5
    clip = (sum(hist[:6]) + sum(hist[251:])) / tot   # 全黑、過曝的比例
    sh = min(1, max(0, (math.log10(max(v, 1)) - 2) / 1.6))   # 2048 大圖輕微手震約 1000、拍糊約 100～400、清楚的 3000 以上
    fs = None if fv is None else min(1, max(0, (math.log10(max(fv, 1)) - 2) / 1.6))
    miss = fs is not None and fs < .45 and sh - fs > .3   # 別的地方清楚、對焦的地方糊：跑焦（整張都糊是手震，不算）
    if fs is not None:
        sh = .7 * fs + .3 * sh
    ex = (1 - min(1, abs(mean - 120) / 105) ** 2) * (1 - min(1, max(0, clip - .02) * 4))
    co = min(1, std / 60)
    bits = 0                                      # 指紋：縮成 9×8 格，每格跟右邊那格比亮暗
    for y in range(8):
        ys = range(y * n // 8, (y + 1) * n // 8, 4)
        cells = []
        for x in range(9):
            xs = range(x * n // 9, (x + 1) * n // 9, 4)
            cells.append(sum(rows[yy][xx] for yy in ys for xx in xs))
        for x in range(8):
            bits = bits << 1 | (cells[x] > cells[x + 1])
    out = {"s": round(100 * (.5 * sh + .3 * ex + .2 * co)), "h": f"{bits:016x}", "v": ALB_QAV}
    if fs is not None:
        out["f"] = round(100 * fs)
    if miss:
        out["fm"] = 1
    return out


def alb_qa_get(ck):
    with ALB_CACHE_LOCK:
        q = ALB_QA.get(ck)
    if q is not None:
        return q
    try:
        q = json.loads(sec_read(os.path.join(ALB_CACHE, f"{ck}-a.json")))
    except (OSError, ValueError):
        return None
    with ALB_CACHE_LOCK:
        _alb_cap_dict(ALB_QA, 20000, 4000)
        ALB_QA[ck] = q
    return q


def alb_qa_point(m):
    """只對相機記錄的單一對焦點估算局部清晰度，舊索引沒有來源資訊。"""
    x = m.get("x") or {}
    if m.get("mv") != ALB_MV or x.get("afkind") or x.get("afps") or (x.get("ms") or {}).get("af") in ("MF", "手動對焦"):
        return None
    return x.get("afp")


def alb_qa_make(a, pid, m, big=None, px=None):
    """算這張的分數、指紋（影片不算）；big 沒給就拿做好的大圖"""
    if m.get("vid") or m.get("bad"):
        return
    ck = alb_ckey(a, pid, m)
    fn = os.path.join(ALB_CACHE, f"{ck}-a.json")
    afp = alb_qa_point(m)
    if os.path.exists(fn) and (not afp or (alb_qa_get(ck) or {}).get("v") == ALB_QAV):
        return
    if big is None and px is None:
        try:
            big = sec_read(alb_cfile(ck, "l"))
        except (OSError, ValueError):
            return
    q = alb_qa_calc(big, afp, px=px)
    if q:
        sec_write(fn, json.dumps(q).encode())
        ALB_QA[ck] = q


def alb_has_gain(b):
    """檢查實際輸出的 JPEG，原檔標示 HDR 不代表轉檔成功。"""
    if not b or pic_jpeg_iso(b) is None:
        return False
    for start, length in pic_mpf_imgs(b):
        data = pic_jpeg_iso(b[start:start + min(length, 65536)])
        if data and pic_iso_meta(data):
            return True
    return False


def alb_get(a, pid, kind, meta=None, quick=False):
    """回傳 (bytes 或 None, 檔名)；照片還沒做好就現在做（quick：主機在忙就丟 AlbBusy，不排隊）"""
    m = meta if meta is not None else (alb_index(a, scan=False).get("ph") or {}).get(pid)
    if not m:
        return None, ""
    ck = alb_ckey(a, pid, m)
    if kind == "x" and (m.get("bad") or m.get("vid") or max(m["w"], m["h"]) < ALB_XL * .7):
        kind = "l"                                     # 原本就不大：給一般的大圖
    fn = alb_cfile(ck, kind)
    if kind == "x" and not os.path.exists(fn):
        # 清晰版失敗不能用同一網址回傳一般大圖，否則瀏覽器會把低解析度結果留在清晰版快取。
        if quick and not os.path.exists(alb_cfile(ck, "s")) and not os.path.exists(alb_cfile(ck, "l")):
            raise AlbBusy
        if not alb_gen_do(lambda: os.path.exists(fn) or alb_make(a, pid, m, ALB_XL), quick):
            return None, m["n"]
    elif not os.path.exists(fn) and not m.get("bad"):
        if not alb_gen_do(lambda: os.path.exists(fn) or alb_make(a, pid, m), quick):
            alb_mark_bad(a, pid)
    try:
        return sec_read(fn), m["n"]
    except (OSError, ValueError):
        return None, m["n"]


# ── 影片：轉成 720p 的 H.264（每支手機都放得了、省流量、不帶定位），分段加密存著 ──
def alb_vfile(ck, kind):
    return os.path.join(ALB_CACHE, f"{ck}-{kind}.json")


def alb_vpart(ck, kind, i):
    return os.path.join(ALB_CACHE, f"{ck}-{kind}-{i}.bin")


def alb_vinfo(ck, kind):
    try:
        d = json.loads(sec_read(alb_vfile(ck, kind)))
        return d if isinstance(d, dict) and d.get("sz") else None
    except (OSError, ValueError):
        return None


def alb_vread(ck, kind, start, end):
    """回傳 start～end（含）這一段，一次一個分段解開"""
    ch = ALB_VCH
    for i in range(start // ch, end // ch + 1):
        b = sec_read(alb_vpart(ck, kind, i))
        lo = max(start - i * ch, 0)
        hi = min(end - i * ch + 1, len(b))
        if lo < hi:
            yield b[lo:hi]


def alb_vmake(a, pid, m, kind, solo=False):
    """kind v＝影片本身、m＝原況照片會動的那段（沒有聲音）；solo＝好幾條一起轉，這條只用一個執行緒"""
    p = alb_path(a["dir"])
    if not p:
        return False
    ck = alb_ckey(a, pid, m)
    if alb_vinfo(ck, kind):
        return True
    name = m["n"] if kind == "v" else (m.get("lv") or {}).get("n")
    if not name:
        return False
    cmd, src = alb_ff_src(os.path.join(p, name))
    if not cmd:
        return False
    tries = [(1, 1, 0), (0, 1, 0), (0, 0, 1)] if m.get("hdr") and kind == "v" and alb_ff_has("zscale") else [(0, 1, 0), (0, 0, 1)]
    if kind == "v" and alb_ff_has("loudnorm"):         # 音量拉平（跟串流平台一樣 −16 LUFS）：先試，不行照原本的音量
        tries = [(h, 2 if s else 0, ln) for h, s, ln in tries[:1]] + tries
    for hdr, snd, lean in tries:                       # 轉不出來時退一步再試：不壓 HDR、不要聲音、少用幾條執行緒
        if a.get("id") and a["id"] not in alb_all():
            return False
        ok, err = alb_vrun(a, ck, p, name, kind, cmd, src, hdr, snd if kind == "v" else 0, lean or solo or ALB_CPU <= 2, m.get("dur", 4),
                           pre=alb_vfix(m) if kind == "v" else "", sub=(m.get("lv") or {}).get("mp") if kind == "m" else None)
        if ok:
            return True
    if a.get("id") and a["id"] not in alb_all():
        return False
    log(f"相簿影片轉不出來（{name}：{err[-160:] or '不明原因'}）")
    return False


def alb_rcodec(info):
    """這支影片大部分手機能不能直接播：h264（8 位元 4:2:0）、hevc、hevc10（10 位元，HDR）；其他（ProRes、4:2:2、4:4:4…）回 None"""
    v = re.search(r"Stream #[^\n]*Video: (h264|hevc) [^\n]*?, (yuv420p10le|yuvj420p|yuv420p)[(,\s]", info)
    if not v:
        return None
    if v[1] == "h264":
        return None if v[2] == "yuv420p10le" else "h264"
    return "hevc10" if v[2] == "yuv420p10le" else "hevc"


def alb_raw_ok(a):
    """影片能不能直接給原檔：要開放下載原圖（正在播的影片懂技術的人抓得到），也沒有要印在畫面上的浮水印"""
    return alb_dl(a) == 2 and a.get("loc", True) and not a.get("wm")


def alb_rmake(a, pid, m, kind):
    """r＝影片、n＝原況照片會動的那段：原檔直接給手機播（只拿掉定位、不重新轉，幾秒就好）
    回 True 好了、False 做不了（編碼手機播不了、壞檔）、None 這本不適用（沒開放下載原圖、或浮水印要印在畫面上，只能重新轉）"""
    if not alb_raw_ok(a):
        return None
    p = alb_path(a["dir"])
    if not p:
        return False
    ck = alb_ckey(a, pid, m)
    if alb_vinfo(ck, kind):
        return True
    name = m["n"] if kind == "r" else (m.get("lv") or {}).get("n")
    if not name or (kind == "n" and (m.get("lv") or {}).get("mp")):   # 動態照片的短片在照片裡面：轉檔那條處理
        return False
    cmd, src = alb_ff_src(os.path.join(p, name))
    c = alb_rcodec(alb_ff_info(os.path.join(p, name))) if cmd and os.path.splitext(name)[1].lower() not in ALB_VTS else None   # AVCHD 一律轉檔
    if not c:
        return False
    for snd in (1, 2) if kind == "r" else (0,):        # 聲音先照原樣，裝不進 MP4 再轉成 AAC（聲音轉很快）
        if a.get("id") and a["id"] not in alb_all():
            return False
        ok, _ = alb_vrun(a, ck, p, name, kind, cmd, src, 0, snd, False, m.get("dur", 4), copy=c)
        if ok:
            return True
    return False


def alb_vrun(a, ck, p, name, kind, cmd, src, hdr, snd, lean, dur, copy=None, pre="", sub=None):
    """真的叫 ffmpeg 轉一次；回 (成功, 錯誤訊息)
    copy＝編碼（h264／hevc／hevc10）：不重新轉，只拿掉定位這些資料、整理成邊下載邊播的 MP4（snd 1＝聲音照原樣、2＝聲音轉 AAC）
    sub＝[開始, 長度]：安卓動態照片，短片在照片檔案裡面（容器裡用 subfile 讀那一段；本機先切出來給 ffmpeg）"""
    edge = 1280 if ALB_CPU <= 1 else 1440 if kind == "m" else 1920   # 1 核主機維持 720p 避免超載，多核主機 1080p；原況照片那段 1440（只有幾秒，看的是照片，快一半）
    vf, tf = f"scale='if(gt(iw,ih),min({edge},iw),-2)':'if(gt(iw,ih),-2,min({edge},ih))',pad=ceil(iw/2)*2:ceil(ih/2)*2", None
    if hdr:                                            # HDR 影片：先縮小再自然滾降高光壓成 BT.709 SDR（避免泛灰與過豔）
        vf = (f"scale='if(gt(iw,ih),min({edge},iw),-2)':'if(gt(iw,ih),-2,min({edge},ih))',zscale=t=linear:npl=203,format=gbrpf32le,"
              "zscale=p=bt709,tonemap=hable:desat=1.5,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,pad=ceil(iw/2)*2:ceil(ih/2)*2")
    vf = pre + vf                                      # 交錯掃描、像素不是正方形的先處理（alb_vfix）
    ff = alb_ff()
    mount = ff[1] if ff else None
    tdir = cdir = None
    os.makedirs(ALB_CACHE, mode=0o700, exist_ok=True)
    ok, err = False, ""
    try:
        if alb_wm_bake(a) and not copy:
            tf = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")  # noqa: SIM115
            tf.write(a["wm"])
            tf.close()
            alb_ff_give(tf.name)
            vf += (f",drawtext=fontfile='{alb_font(a['wm'])}':textfile='{tf.name}':expansion=none:fontcolor=white@0.6:fontsize='min(w,h)*0.042'"
                   ":x='w-tw-min(w,h)*0.035':y='h-th-min(w,h)*0.035':shadowcolor=black@0.35:shadowx=2:shadowy=2")
        if mount:
            r0 = subprocess.run(["docker", "exec", "-u", "1000", "vps-cloud", "mktemp", "-d", "/tmp/vsalb-XXXXXX"], capture_output=True, text=True, timeout=15)  # noqa: S607
            cdir = r0.stdout.strip() if r0.returncode == 0 else ""
            if not cdir.startswith("/tmp/vsalb-"):
                return False, "無法建立暫存目錄"
            tmp = cdir + "/o.mp4"
        else:                                              # 一般帳號寫得進去的暫存資料夾（只有它和 root 看得到）
            tdir = tempfile.mkdtemp(prefix="vsalb-")
            alb_ff_give(tdir)
            tmp, src = os.path.join(tdir, "o.mp4"), "fd:"
        clean_meta = ["-map_metadata", "-1", "-map_metadata:s:v", "-1", "-map_metadata:s:a", "-1", "-map_chapters", "-1"]
        args = ["-i", src, "-map", "0:v:0", *(["-map", "0:a:0?"] if snd else ["-an"]), "-c:v", "copy", *(["-tag:v", "hvc1"] if copy.startswith("hevc") else []),
                *(["-c:a", "copy"] if snd == 1 else ["-c:a", "aac", "-b:a", "192k"] if snd == 2 else []),
                *clean_meta,
                "-movflags", "+faststart", "-f", "mp4", tmp] if copy else [*(["-threads", "1", "-filter_threads", "1"] if lean else []), "-i", src, "-map", "0:v:0", *(["-map", "0:a:0?"] if snd else ["-an"]),
                *clean_meta, "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",   # 以前多核主機用 fast：實測慢 3 成，檔案反而大 2 成多，畫質只好一點點（SSIM 差不到 0.002）
                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-threads", "1" if lean else str(min(16, max(2, ALB_CPU // 2))),   # 核心多就多用幾條
                *(["-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000"] if snd == 2 else []),
                *(["-c:a", "aac", "-b:a", "128k", "-ac", "2"] if snd else []), "-movflags", "+faststart", "-f", "mp4", tmp]
        if mount and sub:
            args[args.index(src)] = f"subfile,,start,{int(sub[0])},end,{int(sub[0]) + int(sub[1])},,:{src}"
        with (open(os.devnull, "rb") if mount else alb_motion_clip(os.path.join(p, name), sub) if sub else alb_safe_open(os.path.join(p, name))) as fin:
            rc, _, serr = alb_run_proc(alb_ff_wrap([*cmd, "-v", "error", "-nostdin", "-y", "-progress", "pipe:1", "-nostats", *args], mount),
                                       aid=a.get("id"), stdin=fin, timeout=max(3600, dur * 60), stall=ALB_STALL,   # 慢慢轉沒關係，卡住才停
                                       popen_kw=alb_ff_popen_kw(mount))
        err = serr.decode("utf-8", "replace").strip().replace("\n", " ")
        if rc == 0 and (not a.get("id") or a["id"] in alb_all()):
            if mount:                                  # 容器裡做的：倒出來再刪掉
                pr = subprocess.Popen(["docker", "exec", "-u", "1000", "vps-cloud", "cat", tmp], stdout=subprocess.PIPE)  # noqa: S607
                try:
                    ok = alb_vstore(ck, kind, pr.stdout, {"c": copy} if copy else None)
                    pr.wait(timeout=60)
                    ok = ok and pr.returncode == 0
                finally:
                    if pr.stdout:
                        pr.stdout.close()
                    if pr.poll() is None:
                        pr.kill()
                        pr.wait()
            else:
                with alb_safe_open(tmp) as f:
                    ok = alb_vstore(ck, kind, f, {"c": copy} if copy else None)
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        err = str(e)
    finally:
        for x in [tf.name] if tf else []:
            try:
                os.remove(x)
            except OSError:
                pass
        try:
            if mount and cdir:
                if not ok:                             # 外面的 docker exec 被停掉（卡住、相簿被刪）時，容器裡的 ffmpeg 不會跟著停，還在吃處理器
                    subprocess.run(["docker", "exec", "vps-cloud", "sh", "-c", ALB_STOP_SH, cdir + "/"], capture_output=True, timeout=30)  # noqa: S607
                subprocess.run(["docker", "exec", "-u", "1000", "vps-cloud", "rm", "-rf", cdir], capture_output=True, timeout=30)  # noqa: S607
            elif tdir:
                shutil.rmtree(tdir, ignore_errors=True)
        except (OSError, subprocess.SubprocessError):
            pass
    return ok, err


def alb_motion_clip(path, sub):
    """動態照片的短片切出來放進一個看不到名字的暫存檔（ffmpeg 要能往回找，不能用管線）"""
    off, ln = int(sub[0]), int(sub[1])
    if not 0 < ln <= ALB_MP_MAX:
        raise ValueError("短片大小不對")
    t = tempfile.TemporaryFile()  # noqa: SIM115
    try:
        with alb_safe_open(path) as f:
            f.seek(off)
            left = ln
            while left > 0:
                b = f.read(min(left, 1 << 20))
                if not b:
                    break
                t.write(b)
                left -= len(b)
        t.seek(0)
        return t
    except OSError:
        t.close()
        raise


def alb_vstore(ck, kind, f, extra=None):
    """一段一段加密寫進去，最後寫清單（有清單就代表整支好了）；extra：原檔直接播的記編碼"""
    n = sz = 0
    while True:
        b = f.read(ALB_VCH)
        while b and len(b) < ALB_VCH:                  # 管線一次給不滿
            more = f.read(ALB_VCH - len(b))
            if not more:
                break
            b += more
        if not b:
            break
        sec_write(alb_vpart(ck, kind, n), b)
        n += 1
        sz += len(b)
    if not sz:
        return False
    sec_dump(alb_vfile(ck, kind), {"n": n, "sz": sz, **(extra or {})})
    return True


def alb_mark_bad(a, pid, key="bad", val=1):
    aid = a["id"]
    if aid not in alb_all():
        return
    fn = os.path.join(ALB_CACHE, f"idx-{aid}.json")
    with ALB_IDX_LOCK:
        if aid not in alb_all():
            return
        idx = ALB["idx"].get(aid)
        if idx is None:
            try:
                idx = sec_load(fn)
            except (OSError, ValueError):
                idx = {}
            if not isinstance(idx, dict):
                idx = {}
            ALB["idx"][aid] = idx
        if pid in (idx.get("ph") or {}):
            if key == "bad" and val == 1:                 # 記下當時有沒有 ffmpeg：沒有的（"ff"）等有了再重做，有還做不出來的（2）才是真的壞
                val = 2 if alb_ff() else "ff"
            idx["ph"][pid][key] = val
            sec_dump(fn, idx)


def alb_unbad(a, idx):
    """有 ffmpeg 了：當初因為沒有 ffmpeg 而做不出小圖的照片，拿掉記號重做（舊版記的 1 也重做一次；相機原始檔裡沒預覽的不算）"""
    ph = idx.get("ph") or {}
    redo = [pid for pid, m in ph.items() if m.get("bad") in ("ff", 1) and not m.get("rw")]
    if not redo or not alb_ff():
        return
    with ALB_IDX_LOCK:
        for pid in redo:
            ph[pid].pop("bad", None)
        try:
            sec_dump(os.path.join(ALB_CACHE, f"idx-{a['id']}.json"), idx)
        except OSError:
            pass
    log(f"相簿「{a.get('name', '')}」有 {len(redo)} 張之前做不出小圖，現在有 ffmpeg 了，重做")
    return True


def alb_kick(aid, small=True):
    """背景把這本的照片都先做好（還有查地名）。小圖自己排一條（alb_small_worker），每一本先做完；慢的（地名、天氣、影片）排另一條（alb_worker）
    以前一本全部做完才輪到下一本：第一本在查幾百個地名、轉影片時，第二本連小圖都沒有。small=False：小圖都有了，只補慢的"""
    with ALB_LOCK:
        if small and aid not in ALB["sm"][1:]:         # 最前面那本正在做：再排一次，做完看有沒有新放的
            ALB["sm"].append(aid)
            if len(ALB["sm"]) == 1:
                threading.Thread(target=alb_small_worker, daemon=True).start()
        if aid in ALB["q"]:
            if ALB["q"] and ALB["q"][0] == aid:        # 正在跑這本時又來新的事（上傳、改浮水印）：跑完再補跑一次
                ALB["again"].add(aid)
            return
        ALB["q"].append(aid)
        if len(ALB["q"]) > 1:
            return
    threading.Thread(target=alb_worker, daemon=True).start()


def alb_small_worker():
    while True:
        with ALB_LOCK:
            aid = ALB["sm"][0]
        try:
            a = alb_all().get(aid)
            if a:
                alb_small(a)
        except Exception as e:  # noqa: BLE001  相簿出錯不影響監控
            log(f"相簿小圖做不出來（{str(e)[:120]}）")
        with ALB_LOCK:
            ALB["sm"].pop(0)
            if not ALB["sm"]:                          # 跟拿掉同一把鎖：之後再排進來的會另開一個
                return


def alb_small_wait(aid):
    """吃處理器的工作（影片、補分數、重做舊圖）先讓：等每一本的小圖都做完再接著做"""
    while ALB["sm"] and aid in alb_all():
        time.sleep(0.1)


def alb_small(a):
    """把這本還沒做的小圖、大圖都做完"""
    aid = a["id"]
    idx = alb_index(a)
    alb_unbad(a, idx)
    ph = idx.get("ph") or {}
    order = list(idx.get("order", []))
    cov = next((pid for pid in order if ph[pid]["w"] > ph[pid]["h"] * 1.15 and not ph[pid].get("bad") and not alb_other(ph[pid])), None)
    if cov and cov != order[0]:
        order.remove(cov)
        order.insert(0, cov)
    todo = iter([pid for pid in order if not ph[pid].get("bad") and not os.path.exists(alb_cfile(alb_ckey(a, pid, ph[pid]), "s"))])
    nxt = threading.Lock()

    def one():                                         # 幾條一起做（核心多的機器火力全開），照順序一張一張拿
        while aid in alb_all():
            with nxt:
                pid = next(todo, None)
            if pid is None:
                return
            m = ph[pid]
            for _ in range(40):                        # 朋友正在等的先做
                if not ALB["req"]:
                    break
                time.sleep(0.05)
            with ALB_GEN:
                ok = os.path.exists(alb_cfile(alb_ckey(a, pid, m), "s")) or alb_make(a, pid, m)
            if not ok and aid in alb_all():
                alb_mark_bad(a, pid)
            if ALB_CPU <= 2:
                time.sleep(0.08)
    ths = [threading.Thread(target=one, daemon=True) for _ in range(ALB_JOBS - 1)]
    for t in ths:
        t.start()
    one()
    for t in ths:
        t.join()


def alb_worker():
    while True:
        with ALB_LOCK:
            if not ALB["q"]:
                return
            aid = ALB["q"][0]
            ALB["again"].discard(aid)
        try:
            alb_small_wait(aid)
            a = alb_all().get(aid)
            if a:
                idx = alb_index(a)
                if alb_unbad(a, idx):                  # 有要重做的：小圖再排一次
                    alb_kick(aid)
                nxt = threading.Lock()
                for pid in idx.get("order", []):        # 以前做好的小圖：補算分數、指紋
                    if aid not in alb_all():
                        break
                    alb_small_wait(aid)
                    m = idx["ph"][pid]
                    if os.path.exists(alb_cfile(alb_ckey(a, pid, m), "s")):
                        alb_qa_make(a, pid, m)
                if a.get("loc") and not a.get("private") and aid in alb_all():   # 私人分享不問地名、天氣伺服器；問地名只是在等別人回，不用讓小圖
                    hid = alb_hid(a)
                    for pid in idx.get("order", []):
                        if aid not in alb_all():
                            break
                        m = idx["ph"][pid]
                        if pid in hid or alb_up_who(m["n"]):
                            continue
                        g = m.get("g")
                        if g:
                            alb_place(g[0], g[1], wait=True)
                    for day, g in alb_wx_days(a, idx).items():
                        if aid not in alb_all():
                            break
                        alb_wx(g[0], g[1], day, wait=True)
                raw = alb_raw_ok(a)

                def vone(pid, solo=False):             # 照片都好了再弄影片：手機能直接播的給原檔（不重新轉），播不了的才轉
                    alb_small_wait(aid)
                    m = idx["ph"][pid]
                    kind = "v" if m.get("vid") else "m"
                    rk, ck = "r" if kind == "v" else "n", alb_ckey(a, pid, m)
                    if m.get("rbad", 0) < ALB_RV and not alb_vinfo(ck, rk) and alb_rmake(a, pid, m, rk) is False and aid in alb_all():
                        alb_mark_bad(a, pid, "rbad", ALB_RV)
                    with ALB_LOCK:
                        want = (aid, pid, kind) in ALB["vwant"]
                    if (want or not (raw and alb_vinfo(ck, rk))) and m.get("vbad", 0) < ALB_VV and not alb_vinfo(ck, kind) and not alb_vmake(a, pid, m, kind, solo):
                        if aid in alb_all():
                            alb_mark_bad(a, pid, "vbad", ALB_VV)
                    with ALB_LOCK:
                        ALB["vwant"].discard((aid, pid, kind))
                order = idx.get("order", [])
                lives = iter([pid for pid in order if idx["ph"][pid].get("lv") and not idx["ph"][pid].get("vid")])

                def lone():                            # 原況照片會動的那段只有幾秒：先做，核心多就幾條一起轉（每條一個執行緒，比一條用很多執行緒快）
                    while aid in alb_all():
                        with nxt:
                            pid = next(lives, None)
                        if pid is None:
                            return
                        vone(pid, ALB_JOBS > 1)
                ths = [threading.Thread(target=lone, daemon=True) for _ in range(ALB_JOBS - 1)]
                for t in ths:
                    t.start()
                lone()
                for t in ths:
                    t.join()
                for pid in order:                      # 影片一支一支來（一支就會用好幾個核心）
                    if aid not in alb_all():
                        break
                    if idx["ph"][pid].get("vid"):
                        vone(pid)
                alb_cv_redo(a, aid, idx)
        except Exception as e:  # noqa: BLE001  相簿出錯不影響監控
            log(f"相簿的地名、影片沒做完（{str(e)[:120]}）")
        with ALB_LOCK:
            ALB["q"].pop(0)
            if aid in ALB["again"]:
                ALB["again"].discard(aid)
                ALB["q"].append(aid)
            last = not ALB["q"]
        if last:                                       # 清單空了就結束（之後再排進來的會另開一個）
            alb_gc()                                   # 換了浮水印、大小，舊的小圖清掉
            return


def alb_cv_redo(a, aid, idx):
    """以前做法做的小圖大圖在背景一張一張重做（舊的照常給人看，做好才換）；朋友在等就先讓；有別本相簿在排隊時每做 20 張換人，下次輪到再接著做
    （不能一張都不做就讓：幾本相簿同時排隊會互相讓來讓去，永遠沒進度）"""
    n = 0
    for pid in idx.get("order", []):
        if aid not in alb_all():
            return
        m = idx["ph"][pid]
        ck = alb_ckey(a, pid, m)
        if m.get("bad") or not alb_cv_due(ck) or alb_cv_ok(ck, m) or not os.path.exists(alb_cfile(ck, "s")):
            continue
        with ALB_LOCK:
            if n >= 20 and len(ALB["q"]) > 1:
                ALB["again"].add(aid)
                break
        alb_small_wait(aid)
        for _ in range(40):
            if not ALB["req"]:
                break
            time.sleep(0.05)
        try:
            with ALB_GEN:
                ok = alb_make(a, pid, m, force=True)
        except OSError:
            ok = False
        n += 1
        if not ok:
            alb_cv_delay(ck)
        time.sleep(0.3 if ALB_CPU <= 2 else 0.05)


def alb_gc():
    """清掉已經沒有相簿用到的小圖、超清晰大圖、過期相簿的索引和留言；朋友放到一半斷線留下的暫存檔（一天以上）；超出上限的地圖圖塊"""
    if not ALB_GC_LOCK.acquire(blocking=False):
        return
    try:
        ALB["gc_t"] = time.time()
        live = alb_all()
        keep, live_ids = set(), set(live)
        root = alb_root() or ""
        for aid, a in live.items():
            p = alb_path(a["dir"])
            with ALB_LOCK:
                ufd_vals = list((a.get("ufd") or {}).values())
            for d in [os.path.join(p, ALB_UPDIR, x) for x in ufd_vals] if p else []:
                try:
                    for e in os.scandir(d):
                        if e.name.startswith(".vsup-") and e.name.endswith(".part") and time.time() - e.stat(follow_symlinks=False).st_mtime > 86400:
                            try:
                                os.remove(e.path)
                            except OSError:
                                pass
                except OSError:
                    pass
            idx = alb_index(a, scan=False)
            wm = (a.get("wm") or "") if alb_wm_bake(a) else ""
            for pid, m in (idx.get("ph") or {}).items():
                keep.add(alb_ckey(a, pid, m, root, wm))
        with ALB_IDX_LOCK:
            for k in [k for k in ALB["idx"] if k not in live_ids]:
                ALB["idx"].pop(k, None)
                ALB_SCAN_LOCKS.pop(k, None)
        with ALB_LOCK:
            talk = alb_talk_all()
            dead_t = [k for k in talk if k not in live_ids]
            if dead_t:
                for k in dead_t:
                    talk.pop(k, None)
                try:
                    alb_talk_save()
                except OSError:
                    pass
        now = time.time()
        try:
            for fn in os.listdir(ALB_CACHE):
                fp = os.path.join(ALB_CACHE, fn)
                m = re.fullmatch(r"\.?([0-9a-f]{24})-(?:[slqx]\.jpg|[lx]\.avif|j420\.jpg|c\d+\.jpg|a\.json|[vmrn](?:-\d+\.bin|\.json|\.mp4))", fn)
                if m and (m[1] not in keep or fn.endswith((".avif", "-j420.jpg"))):
                    try:
                        if now - os.stat(fp).st_mtime >= 600:   # 十分鐘內新產出的快取先不刪，避免與正在建索引的請求互搶
                            os.remove(fp)
                    except OSError:
                        pass
                    continue
                mi = re.fullmatch(r"idx-([0-9a-f]+)\.json", fn)
                if mi and mi[1] not in live_ids:
                    try:
                        os.remove(fp)
                    except OSError:
                        pass
                    continue
                if fn.endswith(".tmp"):
                    try:
                        if now - os.stat(fp).st_mtime > 3600:
                            os.remove(fp)
                    except OSError:
                        pass
        except OSError:
            pass
        try:
            tiles, tot, now = [], 0, time.time()
            for root_d, _, fns in os.walk(ALB_TILE_DIR):
                for fn in fns:
                    fp = os.path.join(root_d, fn)
                    try:
                        st = os.stat(fp)
                    except OSError:
                        continue
                    if now - st.st_mtime > ALB_TILE_DAYS * 86400:
                        try:
                            os.remove(fp)
                        except OSError:
                            pass
                    else:
                        tot += st.st_size
                        tiles.append((st.st_mtime, st.st_size, fp))
            if tot > (128 << 20):
                for _, sz, fp in sorted(tiles):
                    try:
                        os.remove(fp)
                    except OSError:
                        pass
                    tot -= sz
                    if tot <= (96 << 20):
                        break
            for root_d, dirs, fns in os.walk(ALB_TILE_DIR, topdown=False):
                if root_d != ALB_TILE_DIR and not dirs and not fns:
                    try:
                        os.rmdir(root_d)
                    except OSError:
                        pass
        except OSError:
            pass
    finally:
        ALB_GC_LOCK.release()


# ── 地名：OpenStreetMap 的 Nominatim（一秒最多問一次，問過的記著）；問不到用最近的機場城市 ──
ALB_PL = {"d": None, "lock": threading.Lock()}


def alb_places():
    if ALB_PL["d"] is None:
        with ALB_PL["lock"]:
            if ALB_PL["d"] is None:
                try:
                    d = sec_load(ALB_PLACES)
                except (OSError, ValueError):
                    d = {}
                ALB_PL["d"] = d if isinstance(d, dict) else {}
    return ALB_PL["d"]


def alb_ap_rows():
    rows = ALB["ap"]
    if rows is None:
        rows = []
        try:
            with open(os.path.join(HERE, "data", "airports.tsv"), encoding="utf-8") as f:
                for line in f:
                    x = line.rstrip("\n").split("\t")
                    if len(x) < 8 or not x[7]:
                        continue
                    try:
                        rows.append((float(x[4]), float(x[5]), x[7], x[3][:2].upper()))
                    except ValueError:
                        continue
        except OSError:
            pass
        ALB["ap"] = rows
    return rows


def alb_aerodromes():
    """內建的機場範圍（data/aerodromes.tsv，tools/aerodromes.py 產生）：[(最小緯度, 最小經度, 最大緯度, 最大經度, 代碼, 國家, 中文名, 範圍), …]"""
    rows = ALB.get("aero")
    if rows is None:
        rows = []
        try:
            with open(os.path.join(HERE, "data", "aerodromes.tsv"), encoding="utf-8") as f:
                for line in f:
                    x = line.rstrip("\n").split("\t")
                    if line.startswith("#") or len(x) < 4:
                        continue
                    try:
                        rs = [[tuple(map(float, p.split(","))) for p in r.split()] for r in x[3].split("|")]
                    except ValueError:
                        continue
                    pts = [p for r in rs for p in r]
                    if pts:
                        rows.append((min(p[1] for p in pts), min(p[0] for p in pts), max(p[1] for p in pts), max(p[0] for p in pts), x[0], x[1], x[2], rs))
        except OSError:
            pass
        ALB["aero"] = rows
    return rows


def alb_poi_tw():
    """亞洲景點的台灣叫法（data/poi_tw.tsv，tools/poi_tw.py 產生）：{維基數據編號: 台灣叫法}；只照編號換，同名的別的地方不會被換錯"""
    m = ALB.get("poi_tw")
    if m is None:
        m = {}
        try:
            with open(os.path.join(HERE, "data", "poi_tw.tsv"), encoding="utf-8") as f:
                for line in f:
                    x = line.rstrip("\n").split("\t")
                    if not line.startswith("#") and len(x) >= 3 and re.fullmatch(r"Q\d+", x[0]) and x[2]:
                        m[x[0]] = x[2]
        except OSError:
            pass
        ALB["poi_tw"] = m
    return m


def alb_airport_row(lat, lon):
    """照片在哪個機場範圍裡：回傳 alb_aerodromes() 的那一列，不在機場裡回 None"""
    for row in alb_aerodromes():
        la0, lo0, la1, lo1, rs = row[0], row[1], row[2], row[3], row[7]
        if not (la0 <= lat <= la1 and lo0 <= lon <= lo1):
            continue
        inside = False
        for r in rs:                                # 射線法：往右數穿過幾條邊，奇數就在裡面
            for (x1, y1), (x2, y2) in zip(r, r[1:]):
                if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
                    inside = not inside
        if inside:
            return row
    return None


def alb_ap_city_map():
    """機場代碼 → 中文城市名（data/airports.tsv 第 8 欄）"""
    city = ALB.setdefault("ap_city", {})
    if not city:
        try:
            with open(os.path.join(HERE, "data", "airports.tsv"), encoding="utf-8") as f:
                for line in f:
                    x = line.rstrip("\n").split("\t")
                    if len(x) >= 8 and x[7]:
                        city[x[0]] = x[7]
        except OSError:
            pass
    return city


ALB_KANA = re.compile(r"[\u3040-\u30ff]")


def alb_airport_at(lat, lon):
    """照片在哪個機場範圍裡：回傳（機場中文名, 國家），不在機場裡回 None；只查內建資料，完全不連網（使用者要求座標不送到別的網站）"""
    row = alb_airport_row(lat, lon)
    if not row:
        return None
    code, cc, nm = row[4], row[5], row[6]
    if nm and not ALB_KANA.search(nm):                                  # 日文片假名的名字（「ウルムチ天山国際空港」）不用，改寫城市＋機場
        return alb_zh(nm, cc).replace("空港", "機場")[:40], cc     # 日文名「成田国際空港」→「成田國際機場」
    c = alb_zh(alb_ap_city_map().get(code, ""), cc)
    return (c + "機場", cc) if c else None


def alb_airport_city(lat, lon):
    """照片在機場裡：那座機場服務的城市（素萬那普在北欖府邦普里縣，城市卡片要寫「曼谷」，2026-12-04 使用者回報）"""
    row = alb_airport_row(lat, lon)
    if not row:
        return ""
    c = alb_ap_city_map().get(row[4], "")
    c = ALB_CITY_FIX.get(c) or alb_zh(c, row[5])
    return c if c and "基地" not in c else ""


def alb_near_city(lat, lon, km=111):
    """最近的機場城市（km 公里內）"""
    rows = alb_ap_rows()
    best, c = None, math.cos(math.radians(lat))
    for alat, alon, city, cc in rows:
        d = (alat - lat) ** 2 + ((alon - lon) * c) ** 2
        if best is None or d < best[0]:
            best = (d, city, cc)
    return {"n": best[1], "a": "", "c": best[1], "cc": best[2]} if best and best[0] < (km / 111.195) ** 2 else None


def alb_map_cities(pts):
    """從內建全球繁中城市表取出相簿拍攝範圍周邊的主要城市，供地圖疊加繁體中文地名"""
    if not pts:
        return []
    lats, lons = [p[0] for p in pts], [p[1] for p in pts]
    la0, la1 = min(lats) - 6.0, max(lats) + 6.0
    lo0, lo1 = min(lons) - 8.0, max(lons) + 8.0
    out, seen = [], set()
    rank = alb_city_rank()
    rows = [r for r in alb_ap_rows() if la0 <= r[0] <= la1 and lo0 <= r[1] <= lo1]
    for alat, alon, city, cc in sorted(rows, key=lambda r: (ALB_CITY_FIX.get(r[2], r[2]) not in ALB_BIG, -rank.get(r[2], 0))):   # 大城市先放（以前照機場代碼排，地圖上都是湄索、坤敬這種小地方）
        nm = ALB_CITY_FIX.get(city) or alb_zh(city, cc)
        if cc == "TH" and len(nm) > 2 and nm.endswith("府"):
            nm = nm[:-1]                                              # 「春蓬府」→「春蓬」
        if not nm or nm in seen or not ALB_HAS_ZH.search(nm) or "基地" in nm:   # 「北海空軍基地」不是城市
            continue
        seen.add(nm)
        out.append([round(alat, 3), round(alon, 3), nm])
        if len(out) >= 120:
            break
    return out


ALB_CITY_FIX = {"德崇": "金邊", "金海空軍基地": "釜山", "加德滿": "加德滿都", "普吉府": "普吉", "台灣桃園": "桃園"}   # 機場表（維基數據）寫錯的城市名
ALB_BIG = set("台北 高雄 台中 東京 大阪 名古屋 福岡 札幌 那霸 首爾 釜山 北京 上海 廣州 深圳 成都 重慶 西安 杭州 南京 武漢 昆明 廈門 香港 澳門 "
              "曼谷 清邁 普吉 河內 胡志明 峴港 金邊 暹粒吳哥 永珍 仰光 曼德勒 吉隆坡 新加坡 雅加達 丹帕沙 泗水 馬尼拉 汶萊 "
              "新德里 孟買 邦加羅爾 清奈 加爾各答 加德滿都 可倫坡 達卡 烏蘭巴托 伊斯蘭瑪巴德 喀拉蚩 拉合爾 "
              "杜拜 阿布達比 杜哈 伊斯坦堡 安曼 利雅德 吉達 德黑蘭 巴林 科威特 馬斯喀特 塔什干 阿拉木圖".split())   # 首都、大城市：地圖上一定先放


def alb_city_rank():
    """首都、大城市（ALB_BIG）以外的城市排先後：那個城市的機場加起來多大（內建機場範圍的外框面積，平方公里；沒有範圍的國際機場算 2、其他 0.3）"""
    rank = ALB.get("city_rank")
    if rank is None:
        area = {r[4]: (r[2] - r[0]) * (r[3] - r[1]) * 111.2 ** 2 * math.cos(math.radians(r[0])) for r in alb_aerodromes()}
        rank = {}
        try:
            with open(os.path.join(HERE, "data", "airports.tsv"), encoding="utf-8") as f:
                for line in f:
                    x = line.rstrip("\n").split("\t")
                    if len(x) >= 8 and x[7]:
                        rank[x[7]] = rank.get(x[7], 0) + area.get(x[0], 2 if "International" in x[1] else .3)
        except OSError:
            pass
        ALB["city_rank"] = rank
    return rank


ALB_PLV = 14                                  # 地名格式版本：8 起每個點都查站在哪個景點裡、300 公尺內的景點，亞洲地址由大到小；9 機場寫整個機場、越南不用喃字的坊社、台灣不用里村當標題；10 內建機場範圍（data/aerodromes.tsv）；11 維基數據沒回應時一小時後再問（舊的被擋過的景點重查）；12 台灣叫法表（data/poi_tw.tsv）；13 寺廟範圍、大公園不再排最後，旁邊的橋不蓋過公園；14 商場大樓照商場算、關係外框不再量成 0 公尺、叫法表加西貢動植物園和耀華力路、超過 50 公尺寫「附近」、東南亞地址不寫路名
_ALB_S2T_PAIRS = (
    '区區县縣广廣东東门門龙龍汉漢湾灣庆慶阳陽宁寧苏蘇无無锡錫连連乌烏鲁魯齐齊尔爾滨濱长長兰蘭银銀贵貴厦廈闽閩头頭余餘鸡雞济濟郑鄭开開岛島烟煙潍濰临臨扬揚镇鎮绍紹兴興温溫华華义義丽麗黄黃冈岡荆荊张張凤鳳贺賀钦欽琼瓊亚亞萨薩内內辽遼绥綏郸鄲庄莊沧滄云雲丰豐历歷乡鄉号號园園场場馆館楼樓桥橋庙廟宫宮观觀车車机機厅廳厂廠铺鋪业業体體学學医醫处處关關际際国國环環贸貿万萬达達荟薈汇匯滩灘闸閘宝寶静靜闵閔杨楊贤賢浔潯吴吳盘盤栖棲邺鄴罗羅岗崗盐鹽坝壩从從萝蘿顺順禅禪鹤鶴庐廬岭嶺坛壇纪紀层層阁閣湿濕风風点點级級线線铁鐵轨軌运運动動栋棟单單邮郵电電视視农農渔漁码碼仓倉储儲疗療养養卫衛艺藝术術剧劇戏戲书書图圖档檔饭飯宾賓证證险險网網络絡讯訊软軟产產经經试試验驗们們个個这這进進过過还還时時间間乐樂浑渾邓鄧谭譚陆陸陈陳刘劉孙孫赵趙许許韩韓冯馮郓鄆枣棗滦灤岚嵐兖兗泸瀘绵綿凉涼毕畢铜銅钟鐘随隨荡蕩娄婁怀懷浏瀏帅帥钢鋼铝鋁'
    '旧舊圣聖奥奧莱萊麦麥卢盧库庫顿頓爱愛飞飛马馬维維诺諾伦倫矶磯约約峡峽泽澤纽紐'
    '发發润潤游遊胜勝迹跡购購货貨会會总總侨僑灯燈屿嶼务務费費儿兒态態览覽遗遺营營驿驛红紅绿綠蓝藍锦錦绣繡标標准準实實创創数數据據输輸筑築构構结結统統综綜设設计計规規则則矿礦队隊组組变變税稅写寫丝絲绸綢纸紙织織绳繩纬緯划劃专專台臺'
)
ALB_S2T = str.maketrans(dict(zip(_ALB_S2T_PAIRS[0::2], _ALB_S2T_PAIRS[1::2])))
ALB_HAS_ZH = re.compile(r"[\u4e00-\u9fff]")


ALB_ZH_SAFE = ("TW", "HK", "MO")              # 這三地的地名本來就是繁體：只轉只有簡體才會用到的字（不然「台北」變「臺北」、「里長」變「裏長」）
_ALB_S2T = None
_ALB_JP2T = None                              # 日本新字體 → 台灣用字（data/s2t.tsv 第三欄是 j 的那幾行）
ALB_JP_KEEP = "台岳庄余予芸弁欠缺"              # 日本地名裡這幾個字台灣也這樣寫（「穂高岳」「庄内」），不轉
ALB_JP_FIX = {"冲": "沖", "广": "廣", "叶": "葉", "丰": "豐", "云": "雲", "胜": "勝"}   # 簡體「冲」在中文多半是「衝」，日本地名裡是「沖」（沖繩）；
                                                # 「广」「叶」這幾個繁體也有、表上不算純簡體，日本地名裡都是簡體（「广岛县」以前變成「广島縣」）


def alb_s2t():
    """data/s2t.tsv（OpenCC 的簡轉繁字表，見檔頭）：(單字表, 純簡體單字表, 詞組表, 最長詞組)；讀不到就用上面手寫的小表"""
    global _ALB_S2T, _ALB_JP2T
    if _ALB_S2T is None:
        ch, safe, ph, jp = {}, {}, {}, {}
        try:
            with open(os.path.join(HERE, "data", "s2t.tsv"), encoding="utf-8") as f:
                for ln in f:
                    if ln.startswith("#"):
                        continue
                    t = ln.rstrip("\n").split("\t")
                    if len(t) < 2 or not t[0]:
                        continue
                    if len(t) > 2 and t[2] == "j":
                        jp[t[0]] = t[1]
                    elif len(t[0]) == 1:
                        ch[t[0]] = t[1]
                        if len(t) > 2 and t[2] == "s":
                            safe[t[0]] = t[1]
                    else:
                        ph[t[0]] = t[1]
        except OSError:
            ch, safe, ph, jp = {}, {}, {}, {}
        if not ch:
            m = dict(zip(_ALB_S2T_PAIRS[0::2], _ALB_S2T_PAIRS[1::2]))
            ch, safe = m, {k: v for k, v in m.items() if k != "台"}
        _ALB_JP2T = str.maketrans({**safe, **jp, **{c: c for c in ALB_JP_KEEP}, **ALB_JP_FIX})   # 日本：純簡體字＋日本新字體合成一張
        _ALB_S2T = (str.maketrans(ch), str.maketrans(safe), ph, max(map(len, ph), default=1))
    return _ALB_S2T


_ALB_OLD = str.maketrans("淸敎眞硏靑晩卽槪", "清教真研青晚即概")   # 韓國漢字的舊字形（「淸雲孝子洞」），台灣寫「清」「教」「真」


def alb_zh(s, cc):
    """地名轉成繁體（台灣用字）：台港澳只轉純簡體字；日本轉純簡體字（地圖資料常給「横滨市」）和日本新字體（「心斎橋」→「心齋橋」）；
    其他照詞組（「沈阳」→「瀋陽」、「后面」→「後面」）再照單字；韓國漢字的舊字形各地都換"""
    if not s or not ALB_HAS_ZH.search(s):
        return s
    s = s.translate(_ALB_OLD)
    ch, safe, ph, mx = alb_s2t()
    if cc == "JP":
        return s.translate(_ALB_JP2T).replace("臺", "台")
    if cc in ALB_ZH_SAFE:
        return s.translate(safe).replace("臺", "台")
    out, i, n = [], 0, len(s)
    while i < n:
        for k in range(min(mx, n - i), 1, -1):
            v = ph.get(s[i:i + k])
            if v is not None:
                out.append(v)
                i += k
                break
        else:
            out.append(s[i].translate(ch))
            i += 1
    return "".join(out).replace("臺", "台")          # 台灣習慣寫「台」（台北、台東區、海雲台；2026-12-03 使用者要求）


def alb_place_zh(res):
    if not res:
        return res
    cc = res.get("cc", "")
    n, a, c = alb_zh(res.get("n", ""), cc), alb_zh(res.get("a", ""), cc), alb_zh(res.get("c", ""), cc)
    n = ALB_POI_ALIAS.get(n, n)                     # 台灣比較知道的叫法：景點伺服器沒回應、改用地名伺服器的名字時也換（2026-12-04 稽核：大三巴又寫回正式名稱）
    if c and n == c + "市" and cc in ALB_ASIA_X:      # 標題跟城市分組同一個寫法（「胡志明市」→「胡志明」，2026-12-03 使用者回報兩種寫法混著出現）
        n = c
    if n and a != n and a.endswith(n) and a[:-len(n)].rstrip("・"):   # 地址最後一段就是標題：拿掉（「差甲瓦區」下面不再寫「曼谷・差甲瓦區」）
        a = a[:-len(n)].rstrip("・")
    if n == res.get("n") and a == res.get("a") and c == res.get("c"):
        return res
    return {**res, "n": n, "a": a, "c": c}


ALB_CITY_KEYS = ("city", "town", "municipality", "county", "state_district", "region", "district", "city_district", "province", "state")


def alb_city_name(*js):
    """從地址挑城市。中國的地址常把「區」放在城市欄、地級市放在別欄或沒有：先找結尾是「市」的那一層"""
    ads = [x.get("address") or {} for x in js if x]
    for ad in ads:
        for k in ALB_CITY_KEYS:
            v = str(ad.get(k) or "")
            if v[-1:] == "市":
                for suf in ("特別自治市", "特别自治市", "特別市", "特别市", "廣域市", "广域市"):   # 韓國「首爾特別市」「釜山廣域市」
                    if v.endswith(suf) and len(v) > len(suf):
                        return v[:-len(suf)]
                return v[:-1] if len(v) >= 3 else v
    for need in (True, False):                      # 有中文的優先（普吉的城市欄是泰文、鎮那欄是「巴东」）
        for ad in ads:
            for k in ("city", "town", "municipality", "village", "county", "state"):
                v = str(ad.get(k) or "")
                if v and (ALB_CJK.search(v) or not need):
                    return v
    return ""


ALB_OWNF = {"CN-HK": "HK", "CN-MO": "MO", "US-PR": "PR", "US-GU": "GU", "US-VI": "VI", "US-AS": "AS", "US-MP": "MP",
            "NL-AW": "AW", "NL-CW": "CW", "NL-SX": "SX", "FR-NC": "NC", "FR-PF": "PF", "FR-RE": "RE", "FR-GP": "GP", "FR-MQ": "MQ",
            "FR-GF": "GF", "FR-YT": "YT", "FR-PM": "PM", "FR-WF": "WF", "FR-BL": "BL", "FR-MF": "MF"}
ALB_OWNN = (("香港", "HK"), ("Hong Kong", "HK"), ("澳門", "MO"), ("澳门", "MO"), ("Macau", "MO"), ("Macao", "MO"))


def alb_region(cc, ad):
    """有自己旗子的地方（香港、澳門、波多黎各…）：地圖資料常把它們算在別國底下，改用它們自己的代碼"""
    for k, v in (ad or {}).items():
        if str(k).startswith("ISO3166-2") and str(v).upper() in ALB_OWNF:
            return ALB_OWNF[str(v).upper()]
    if cc == "CN":
        txt = " ".join(str((ad or {}).get(k) or "") for k in ("state", "region", "province", "city"))
        for w, c in ALB_OWNN:
            if w in txt:
                return c
    return cc


def alb_cc_fix(pl):
    """舊的地名記錄：國家寫中國但地址在香港、澳門的，改成它們自己的"""
    cc = pl.get("cc", "")
    if cc == "CN":
        txt = " ".join(str(pl.get(k) or "") for k in ("n", "a", "c"))
        for w, c in ALB_OWNN:
            if w in txt:
                return c
    return cc


ALB_POI_TYPES = {                             # Nominatim 回來的最近那一個東西，是這幾種才拿它的名字當地點（飯店、小店、告示牌、雕像不算）
    "aeroway": {"aerodrome", "terminal"},
    "railway": {"station", "halt"},
    "shop": {"mall", "department_store"},
    "tourism": {"attraction", "museum", "gallery", "viewpoint", "theme_park", "zoo", "aquarium"},
    "historic": {"monument", "castle", "memorial", "temple", "shrine", "palace", "ruins", "archaeological_site", "fort", "city_gate", "lighthouse", "tower", "heritage", "manor", "bridge"},
    "leisure": {"park", "garden", "nature_reserve", "stadium", "water_park", "marina"},
    "natural": {"beach", "peak", "volcano", "bay", "cape", "glacier", "hot_spring", "waterfall", "lake", "island", "islet", "cliff", "cave_entrance", "valley"},
    "amenity": {"place_of_worship", "ferry_terminal", "university", "theatre", "arts_centre", "concert_hall", "exhibition_centre", "planetarium", "marketplace"},
    "man_made": {"lighthouse", "pier", "tower", "bridge", "observatory"},
    "place": {"square", "island", "islet"},
}
ALB_TRAIL = re.compile(r"步道|歩道|古道|登山道|郊遊徑|家樂徑|教育徑|遠足徑|麥理浩徑|衞奕信徑|衛奕信徑|港島徑|鳳凰徑|[Tt]rail")   # 登山步道（地圖資料裡是一條路）
ALB_TRAIL_HW = ("path", "footway", "track", "steps", "bridleway")
ALB_ASIA = ("TW", "HK", "MO", "CN", "JP", "KR")  # 地址由大到小、不加分隔（「京都府京都市東山区清水一丁目」）
ALB_ASIA_X = ("TH", "VN", "SG", "MY", "ID", "PH", "KH", "LA", "MM", "BN", "TL", "IN", "NP", "LK", "MV", "BD", "BT", "MN")   # 亞洲其他地方：也由大到小，但用「・」隔開（音譯的地名連在一起不好讀）
ALB_ZH_ONLY = ALB_ASIA + ALB_ASIA_X           # 這些地方每一層只用有中文的（泰文、越南文、高棉文、英文不混進來）
ALB_ADDR_KEYS = ("state", "province", "county", "city", "region", "town", "municipality", "borough", "city_district", "suburb", "quarter", "neighbourhood", "road")
ALB_ADDR_KEYS_X = ("state", "region", "province", "county", "city", "town", "municipality", "borough", "city_district", "suburb", "quarter")   # 「馬尼拉大都會」在「馬尼拉」前面；
                                                # 路名不寫：越南、泰國的路就算有中文名台灣人也不認得（2026-12-04 使用者要求）
ALB_ADDR_SKIP = {"TW": ("neighbourhood",), "JP": ("road", "region"),   # 台灣地址不寫「里」；日本地址不寫路名、不寫「北海道地方」這種大區
                 "VN": ("suburb", "quarter", "neighbourhood", "village")}   # 越南的坊、社：地圖上的「中文名」是越南喃字（「梂翁領」），台灣人看不懂
ALB_JP_PREF = ("北海道 青森縣 岩手縣 宮城縣 秋田縣 山形縣 福島縣 茨城縣 栃木縣 群馬縣 埼玉縣 千葉縣 東京都 神奈川縣 新潟縣 富山縣 石川縣 福井縣 山梨縣 長野縣 岐阜縣 靜岡縣 愛知縣 "
               "三重縣 滋賀縣 京都府 大阪府 兵庫縣 奈良縣 和歌山縣 鳥取縣 島根縣 岡山縣 廣島縣 山口縣 德島縣 香川縣 愛媛縣 高知縣 福岡縣 佐賀縣 長崎縣 熊本縣 大分縣 宮崎縣 鹿兒島縣 沖繩縣").split()
ALB_CJK = re.compile(r"[぀-ヿ一-鿿]")
ALB_KANA = re.compile(r"[぀-ヿ]")                # 日文假名：台灣人看不懂「東京タワー」，先找中文名（2026-12-04 地名稽核）
ALB_POI_ALIAS = {"扯旗山": "太平山", "聖保祿學院天主之母教堂遺址": "大三巴", "聖保祿教堂遺址": "大三巴"}   # 台灣比較知道的叫法（2026-12-04 使用者選的）


def alb_adv(v, cc):
    """地址的一欄：好幾個寫法的（「第七区;第七區」「韩国 / 南韓」）只留一個，轉成繁體"""
    for s in re.split(r";|\s*/\s*", str(v or "")):                 # 「兵库县/兵庫縣」
        s = alb_zh(s.strip(), cc)
        if s:
            return s
    return ""


def alb_addr_asia(ad, cc, city=""):
    """city：另外查到的城市（alb_city_name）；大陸常把「區」放在城市欄、沒有地級市（福州那筆只有「福建省・鼓樓區」），就補在省後面"""
    out, skip, top = [], ALB_ADDR_SKIP.get(cc, ()), 0
    for k in (ALB_ADDR_KEYS if cc in ALB_ASIA else ALB_ADDR_KEYS_X):
        v = "" if k in skip else alb_adv(ad.get(k), cc)
        if v and ALB_CJK.search(v) and not any(v in x for x in out):   # 韓文路名不混進來；「陸家嘴」已經在「陸家嘴街道」裡就不重複
            if out and v.startswith(out[-1]) and k not in ("state", "province"):   # 「港町」後面接「港町一丁目」：只留長的
                out[-1] = v
                continue
            out.append(v)
            top += k in ("state", "province")
    m = re.fullmatch(r"JP-(\d\d)", str(ad.get("ISO3166-2-lvl4") or ""))
    if cc == "JP" and not top and m and 1 <= int(m.group(1)) <= 47:   # 東京 23 區的地址資料沒有「東京都」那一層
        out.insert(0, ALB_JP_PREF[int(m.group(1)) - 1])
    if cc == "CN" and city and ALB_CJK.search(city) and city[-1:] not in "区區县縣旗" and city not in "".join(out):
        out.insert(top, city if city.endswith(("市", "自治州", "地區", "盟")) else city + "市")   # 城市名去掉了「市」（「福州」）：補回來
    return ("" if cc in ALB_ASIA else "・").join(out)


def alb_place_fmt(j, poi="", cn=""):
    """poi：另外查到的景點名稱（alb_poi_near），有就用它當標題；cn：另外查到的城市（alb_city_name），大陸地址缺地級市時補上"""
    ad = j.get("address") or {}
    cc0 = str(ad.get("country_code") or "").upper()[:2]
    cc = alb_region(cc0, ad)

    def g(*ks):                                     # 有中文的那一層優先；亞洲只用有中文的
        vs = [v for v in (alb_adv(ad.get(k), cc) for k in ks) if v]
        return next((v for v in vs if ALB_CJK.search(v)), "" if cc in ALB_ZH_ONLY else (vs[0] if vs else ""))
    skip = ALB_ADDR_SKIP.get(cc, ()) if cc == "VN" else ()
    city = g(*(k for k in ("city", "town", "village", "county") if k not in skip))
    area = g(*(k for k in ("suburb", "city_district", "quarter", "neighbourhood") if k not in skip))
    if cc == "TW" and area[-1:] in "里村":            # 台灣的「里」「村」太小、沒人認得：標題用鄉鎮市區（桃園機場外面的「埔心里」→「大園區」）
        area = next((v for v in (g("city_district"), g("town")) if v and v[-1:] not in "里村" and v != city), "")
    state, country = g("state"), g("country")
    cat, typ = str(j.get("category") or ""), str(j.get("type") or "")
    ok_spot = cat in ALB_POI_TYPES and (typ in ALB_POI_TYPES[cat] if typ else cat not in ("shop", "amenity", "place"))
    spot = poi or (alb_adv(j.get("name"), cc) if ok_spot else "")
    if spot and not poi and cc in ALB_ZH_ONLY and not ALB_CJK.search(spot):   # 吳哥窟裡高棉文的「សាលនៃអេកូ」不當標題
        spot = ""
    if not spot:                                    # 走在登山步道上：步道的名字（地圖資料把步道當成路）
        nm, road = alb_adv(j.get("name"), cc), alb_adv(ad.get("road"), cc)
        spot = nm if cat == "highway" and typ in ALB_TRAIL_HW and ALB_TRAIL.search(nm) else road if ALB_TRAIL.search(road) else ""
    top = spot or area or city or state or country
    if cn and top == city and cc in ALB_ASIA_X:      # 東南亞標題只到城市時：跟城市分組同一個寫法（「胡志明市」→「胡志明」）
        top = cn
    if cc != cc0:                                   # 香港、澳門不寫國家那一層
        top = top if top != country else (state or top)
    if cc in ALB_ZH_ONLY:
        a = alb_addr_asia(ad, cc, cn)
        if not a or a == top:
            a = country if cc == cc0 and country != top else ""
    else:
        seen = []
        for s in (area if spot else "", city, state if state != city else "", country):
            if s and s != top and s not in seen and not (cc != cc0 and s == country):
                seen.append(s)
        a = "・".join(seen[:3])
    return {"n": top[:40], "a": a[:60], "c": (city or state or country)[:30], "cc": cc, "v": ALB_PLV}


def alb_geo_ask(lat, lon, zoom):
    gap = 1.1 - (time.time() - ALB["geo_t"])        # Nominatim 一秒最多一次
    if gap > 0:
        time.sleep(gap)
    ALB["geo_t"] = time.time()
    url = os.environ.get("SENTINEL_ALB_GEO") or "https://nominatim.openstreetmap.org/reverse"
    q = urllib.parse.urlencode({"format": "jsonv2", "lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "zoom": zoom, "accept-language": "zh-TW,zh", "extratags": 1})
    try:
        req = urllib.request.Request(url + "?" + q, headers={"User-Agent": "vps-sentinel (+https://github.com/a7510049/vps-sentinel)"})
        with urllib.request.urlopen(req, timeout=10) as r:
            j = json.loads(r.read(1 << 20))
        return j if isinstance(j, dict) and j.get("address") else None
    except Exception:  # noqa: BLE001
        return None


def alb_wd_trim(v):
    """維基數據名稱後面區分同名用的括號拿掉（「聖斐理伯宗徒堂 (胡志明市)」→「聖斐理伯宗徒堂」）；整個名字就是括號的不動"""
    t = re.sub(r"\s*[（(][^（）()]*[）)]\s*$", "", v)
    return t if t.strip() else v


def alb_wikidata_zh(qid, cc=""):
    """透過免費 Wikidata API 依 zh-tw → zh-hant → zh-hk → zh 優先順序取繁體中文地名。
    沒有中文名回 ""；維基數據沒回應（太多人問會回「太頻繁」）回 None，讓地名一小時後再問，不要把「沒中文名」記成答案
    （胡志明的戰爭遺跡博物館：一次放很多照片時被擋，整天只剩「胡志明」）。問到的記在地名檔，同一個景點不重問"""
    if not qid or not re.fullmatch(r"Q\d{1,12}", str(qid)):
        return ""
    if os.environ.get("SENTINEL_ALB_GEO"):          # 測試環境有自訂 geo 時不連外網
        return ""
    d = alb_places()
    if isinstance(d.get("q" + qid), str):            # 記的是原文，每個地區照自己的寫法轉
        return alb_zh(alb_wd_trim(d["q" + qid]), cc)[:40]
    if time.time() - ALB_WXF.get("wd", 0) < 60:     # 剛被擋過：一分鐘內不再問
        return None
    q = urllib.parse.urlencode({"action": "wbgetentities", "ids": qid, "props": "labels", "languages": "zh-tw|zh-hant|zh-hk|zh|zh-cn", "format": "json"})
    try:
        req = urllib.request.Request("https://www.wikidata.org/w/api.php?" + q, headers={"User-Agent": "vps-sentinel (+https://github.com/a7510049/vps-sentinel)"})
        with urllib.request.urlopen(req, timeout=6) as r:  # noqa: S310
            j = json.loads(r.read(256 << 10))
    except Exception:  # noqa: BLE001
        ALB_WXF["wd"] = time.time()
        return None
    lbs = ((j.get("entities") or {}).get(qid) or {}).get("labels") or {} if isinstance(j, dict) else {}
    v = next((str((lbs.get(lang) or {}).get("value") or "").strip() for lang in ("zh-tw", "zh-hant", "zh-hk", "zh", "zh-cn")
              if ALB_HAS_ZH.search(str((lbs.get(lang) or {}).get("value") or ""))), "")
    d["q" + qid] = v[:60]
    return alb_zh(alb_wd_trim(v), cc)[:40]


def alb_bdc_zh(lat, lon, cc=""):
    """非中文國家於 OSM 缺中文時，透過免金鑰 BigDataCloud 取繁體中文城市／行政區名"""
    if os.environ.get("SENTINEL_ALB_GEO"):          # 測試環境有自訂 geo 時不連外網
        return "", ""
    q = urllib.parse.urlencode({"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}", "localityLanguage": "zh-Hant"})
    try:
        req = urllib.request.Request("https://api.bigdatacloud.net/data/reverse-geocode-client?" + q, headers={"User-Agent": "vps-sentinel (+https://github.com/a7510049/vps-sentinel)"})
        with urllib.request.urlopen(req, timeout=6) as r:  # noqa: S310
            j = json.loads(r.read(256 << 10))
        loc = str(j.get("locality") or "").strip()
        city = str(j.get("city") or j.get("principalSubdivision") or "").strip()
        n = alb_zh(loc, cc)[:40] if ALB_HAS_ZH.search(loc) else ""
        c = alb_zh(city, cc)[:30] if ALB_HAS_ZH.search(city) else ""
        return n, c
    except Exception:  # noqa: BLE001
        return "", ""


ALB_OVP = os.environ.get("SENTINEL_ALB_OVP") or "https://overpass-api.de/api/interpreter"
ALB_OVP_MORE = () if os.environ.get("SENTINEL_ALB_OVP") else (   # 第一台沒回應就換下一台（2026-12-04 使用者同意用其他網站查：只有 overpass-api.de 一台時，一半的照片查不到景點）
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter")
_ALB_LM = (                                   # 景點種類 → (站在裡面的等級, 在附近時距離乘幾倍, 要不要有維基數據)；等級 1 地標、2 公園之類、3 國家公園之類很大的範圍
    ("leisure", r"park|garden", 2, 2.0, 0),   # 公園放最前面：「戰神廣場」這種公園也標了景點，不能跟鐵塔比大小
    ("leisure", r"nature_reserve", 3, 3.0, 0),
    ("landuse", r"religious", 1, 1.5, 1),     # 有維基數據的寺廟、神社範圍：常一起標「文化遺產」「保護區」（金閣寺、嚴島神社），不能被當成國家公園那種一大片
    ("boundary", r"national_park|protected_area", 3, 0, 0),
    ("tourism", r"attraction|museum|gallery|viewpoint|theme_park|zoo|aquarium", 1, 1.0, 0),
    ("historic", r"monument|castle|temple|shrine|palace|ruins|archaeological_site|fort|city_gate|lighthouse|tower|manor|bridge|church|building", 1, 1.0, 0),
    ("historic", r"memorial", 1, 0, 0),       # 紀念碑、牌子很多：站在它的範圍裡面才算
    ("amenity", r"place_of_worship", 1, 1.5, 0),
    ("historic", r"heritage", 3, 0, 0),       # 世界遺產這種一大片（「古都京都の文化財」）；同時是寺廟的照寺廟算
    ("man_made", r"lighthouse|tower|bridge|observatory|pier", 1, 1.5, 0),
    ("leisure", r"stadium|water_park|marina", 1, 1.5, 0),
    ("natural", r"peak|volcano|waterfall|beach|bay|cape|glacier|hot_spring|cave_entrance|cliff|island|islet|valley", 2, 1.0, 0),
    ("natural", r"water", 2, 2.0, 0),
    ("railway", r"station|halt", 1, 2.0, 0),
    ("aeroway", r"aerodrome|terminal", 1, 2.0, 0),
    ("amenity", r"ferry_terminal", 1, 2.0, 0),
    ("tourism", r"yes", 1, 1.5, 1),           # 「伏見稲荷大社」這種只標 tourism=yes、但有維基數據的
    ("historic", r"yes", 1, 1.5, 1),
    ("shop", r"mall|department_store", 2, 2.5, 0),   # 商場放大樓前面：有維基數據的商場大樓也照商場算（雙子星塔下面的陽光廣場，旁邊 2 公尺就是塔）
    ("building", r".+", 1, 2.0, 1),           # 有維基數據的大樓（台北101）
    ("amenity", r"university|theatre|arts_centre|concert_hall|exhibition_centre|planetarium|marketplace", 2, 2.0, 0),
    ("landuse", r"commercial|retail", 2, 2.0, 1),   # 有維基數據的商圈、夜市（西門町、士林夜市）
    ("place", r"quarter|neighbourhood", 2, 2.5, 1),   # 有維基數據的街區（旺角）
    ("place", r"square", 2, 2.0, 0),
)


def alb_poi_kind(tg):
    if tg.get("highway") in ALB_TRAIL_HW:
        return (2, 1.5) if ALB_TRAIL.search(str(tg.get("name") or "")) else None
    bad = str(tg.get("tourism") or "") in ("hotel", "hostel", "guest_house", "motel", "apartment", "information", "artwork")
    for k, rx, rank, w, wd in _ALB_LM:
        v = str(tg.get(k) or "")
        if v and re.fullmatch(rx, v) and (not wd or (tg.get("wikidata") and not bad)):
            return rank, w
    return None


def alb_poi_name(tg, cc):
    ks = ("name:zh-TW", "name:zh-Hant", "name:zh-HK", "name") if cc == "JP" else ("name:zh-TW", "name:zh-Hant", "name:zh-HK", "name:zh", "name:zh-Hans", "name")
    nm = next((str(tg[k]).strip() for k in ks if str(tg.get(k) or "").strip()), "")
    return alb_adv(nm, cc)[:40]


def alb_in_ring(geom, lat, lon):
    """點在不在一圈範圍（[{lat, lon}, …]，頭尾同一點）裡面：射線法"""
    inside = False
    for p, q in zip(geom, geom[1:]):
        try:
            y1, x1, y2, x2 = float(p["lat"]), float(p["lon"]), float(q["lat"]), float(q["lon"])
        except (KeyError, TypeError, ValueError):
            return False
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def alb_line_dist(geom, lat, lon):
    """點到一條線（[{lat, lon}, …]）最近的距離（公尺）"""
    c = math.cos(math.radians(lat))
    try:
        ps = [((float(g["lon"]) - lon) * c * 111195, (float(g["lat"]) - lat) * 111195) for g in geom]
    except (KeyError, TypeError, ValueError):
        return None
    best = None
    for (x1, y1), (x2, y2) in zip(ps, ps[1:] or ps):
        dx, dy = x2 - x1, y2 - y1
        k = max(0.0, min(1.0, -(x1 * dx + y1 * dy) / (dx * dx + dy * dy))) if dx or dy else 0.0
        d = math.hypot(x1 + k * dx, y1 + k * dy)
        best = d if best is None or d < best else best
    return best


def alb_mall_en(tg):
    """亞洲沒有中文名的商場：英文名（國際上查得到，2026-12-04 使用者同意）。只留英文字母那幾個字，越南文、泰文的地名拿掉
    （「Vincom Megamall Thảo Điền」→「Vincom Megamall」）；剩不到 3 個字母不用"""
    if str(tg.get("shop") or "") not in ("mall", "department_store"):
        return ""
    for k in ("name:en", "name"):
        ws = [w for w in str(tg.get(k) or "").split() if re.fullmatch(r"[A-Za-z0-9&'.+\-]+", w)]
        while ws and not re.search(r"[A-Za-z0-9]", ws[-1]):
            ws.pop()
        nm = " ".join(ws)
        if len(re.findall(r"[A-Za-z]", nm)) >= 3:
            return nm[:40]
    return ""


ALB_NEAR_M = 50                                 # 景點超過幾公尺（又沒站在裡面）就寫「某某附近」


def alb_poi_pick(els, lat, lon, cc="", wd=True):
    """從 Overpass 的結果挑地點。els 用 {"type": "sep"} 分成兩段：前段是站在它範圍裡面的、後段是 300 公尺內的。
    站在機場裡最優先；再來是站在地標裡面（同時在「清水寺」和寺裡的「本堂」裡面時挑大的）；再來是附近的景點（車站、公園要更近才贏過景點）；最後才是國家公園這種大範圍"""
    c = math.cos(math.radians(lat))
    cut = next((i for i, el in enumerate(els or ()) if el.get("type") == "sep"), -1)
    inside, near, dense, en_ok = [], [], 0, set()
    for i, el in enumerate(els or ()):
        tg = el.get("tags") or {}
        kd = alb_poi_kind(tg)
        nm = alb_poi_name(tg, cc) if kd else ""
        en = alb_mall_en(tg) if kd and cc in ALB_ZH_ONLY and not ALB_CJK.search(nm) else ""
        if en:                                      # 沒中文名的商場：站在裡面才寫英文名（胡志明 Vincom Megamall 裡的照片以前寫成 150 公尺外的「安富站」）
            nm = en
        elif not nm or (cc in ALB_ZH_ONLY and not ALB_CJK.search(nm) and not tg.get("wikidata")):   # 亞洲沒有中文名的小東西（「Koi Fish Pond」、泰文的小廟）不用
            continue
        rank, w = kd
        b = el.get("bounds") or {}
        try:
            box = (float(b["minlat"]), float(b["minlon"]), float(b["maxlat"]), float(b["maxlon"]))
        except (KeyError, TypeError, ValueError):
            box = None
        geo = el.get("geometry") or []
        if i >= cut and len(geo) >= 4 and geo[0] == geo[-1] and alb_in_ring(geo, lat, lon):
            i = -1                                  # 站在這個範圍裡面，伺服器卻沒算進「在裡面」（北京故宮：量到外牆幾百公尺，輸給旁邊的小景點）
        if i < cut:
            size = math.hypot(box[2] - box[0], (box[3] - box[1]) * c) * 111195 if box else 0
            if tg.get("aeroway") == "aerodrome":        # 在機場裡：整個機場的名字，不寫航廈、登機廊廳（機場範圍好幾公里也一樣）
                rank, size = 0, 1e9
            big = 10000 if tg.get("leisure") == "park" else 3000   # 公園可以很大（奈良公園 5 公里），超過 3 公里不能跟國家公園一起排最後
            inside.append((rank if rank == 0 or size <= big else 3, size, nm, tg.get("wikidata")))
            if en:
                en_ok.add(nm)
            continue
        if not w or en:                             # 英文名的商場只在站在裡面時用，附近的不算
            continue
        if el.get("geometry"):                      # 步道、沒站在裡面的景點範圍：量到線（範圍的邊）上最近的點
            d = alb_line_dist(el["geometry"], lat, lon)
            if d is None:
                continue
        else:
            try:
                pla, plo = (float(el["lat"]), float(el["lon"])) if "lat" in el else ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            except (KeyError, TypeError, ValueError):
                continue
            d = math.hypot(pla - lat, (plo - lon) * c) * 111195
            if el.get("type") != "node":            # 沒有線的範圍（關係）：小的（300 公尺內）量到外框；大的照中心算，寧可不算也不要算錯
                inbox = box and box[0] <= lat <= box[2] and box[1] <= lon <= box[3]   # 在外框裡、伺服器卻沒算「站在裡面」：斜斜長長的公園，外框蓋到街上
                if box and not inbox and math.hypot(box[2] - box[0], (box[3] - box[1]) * c) * 111195 <= 300:   # （九月二十三日公園外面的麵包店以前量成 0 公尺；
                                                    # 1 公里長的薩彭巷市場外框蓋過耀華力路，以前量到外框只有幾公尺）
                    d = math.hypot(max(box[0] - lat, 0, lat - box[2]), max(box[1] - lon, 0, lon - box[3]) * c) * 111195
            elif tg.get("historic") and not tg.get("tourism"):
                w *= 3                              # 只是一個點的古蹟多半是石碑、「原址」牌子：要很近才算（明洞的「이재명의사의거터」）
        if not tg.get("wikidata") and tg.get("highway") not in ALB_TRAIL_HW:
            w *= 1.5                                # 沒有維基數據的多半是小地方（巷子裡的小教會、小廟）：要近一點才算
        if d <= 300:
            dense += 1
        if d * w <= 300:                            # 一般的橋、碼頭不算「特地去看的」：再近也不蓋過正站在裡面的公園（魚尾獅公園旁的海濱橋）
            strong = rank == 1 and not (tg.get("man_made") in ("bridge", "pier") and not tg.get("tourism") and not tg.get("historic"))
            if geo:
                try:
                    la_, lo_ = [float(g["lat"]) for g in geo], [float(g["lon"]) for g in geo]
                    box = (min(la_), min(lo_), max(la_), max(lo_))
                except (KeyError, TypeError, ValueError):
                    pass
            ext = math.hypot(box[2] - box[0], (box[3] - box[1]) * c) * 111195 if box else 0
            near.append((d * w, nm, tg.get("wikidata"), d, strong, ext, 0 if tg.get("place") else d))   # 街區（旺角）的點只是中心，離它遠不代表不在裡面
    lim = 150 if dense >= 8 else 300                # 大城市（300 公尺內景點很多）只看 150 公尺內；鄉下、觀光區看到 300 公尺
    near = sorted((x for x in near if x[0] <= lim), key=lambda x: x[0])
    if near:                                        # 差不到 10 公尺的分不出來（手機定位本來就會差）：有維基數據的、比較大的優先
        tie = [x for x in near if x[0] - near[0][0] < 10]   # （道頓堀 3 公尺、戎橋筋商店街 3 公尺：寫比較長的道頓堀）
        top = max(tie, key=lambda x: (bool(x[2]), x[5]))
        near.remove(top)
        near.insert(0, top)

    def rk(rank, big):
        return [x[2:] for x in sorted((x for x in inside if x[0] == rank), key=lambda x: -x[1] if big else x[1])]
    mid = rk(2, False)
    close = [x for x in near if (x[4] or not mid) and x[3] < 50 and x[0] < 100]   # 站在商圈、公園裡面：旁邊的地標要 50 公尺內才蓋過它（西門町裡 61 公尺外的天后宮不算）；
                                                    # 庭園、水池、街區、步道這種同等級的不算（奈良公園裡 24 公尺外的甍庭園）；沒站在公園裡就照距離（太平山頂 16 公尺的山頂，不輸 22 公尺的電台）
    def nb(x):                                      # (名稱, 維基數據, 實際距離)：站在範圍裡面算 0
        return x[1], x[2], x[6]
    seq = ([x + (0,) for x in rk(0, True) + rk(1, True)] + [nb(x) for x in close] + [x + (0,) for x in mid]
           + [nb(x) for x in near if x not in close] + [x + (0,) for x in rk(3, False)])

    def out(n, d):                                  # 沒站在裡面、又超過 50 公尺：寫「某某附近」，不要看起來像去過（2026-12-04 使用者同意）
        return n + "附近" if d > ALB_NEAR_M and not n.endswith("附近") else n
    asked, kana, tw = 0, "", alb_poi_tw()
    for nm, qid, d in seq:                          # 照順序挑第一個有中文名的；沒中文的問維基數據（最多三次），亞洲問不到就換下一個
        if qid in tw:                               # 台灣叫法表裡有（照維基數據編號）：直接用（「皇宮」→「金邊王宮」）
            return out(tw[qid], d)
        if ALB_CJK.search(nm) and not ALB_KANA.search(nm):
            return out(ALB_POI_ALIAS.get(nm, nm), d)
        if qid and asked < 3 and wd:               # wd=False：內建資料，名字已經查好，不連網
            asked += 1
            z = alb_wikidata_zh(qid, cc)
            if z is None:                           # 維基數據沒回應：這個景點可能就是答案，先別挑後面的（一小時後再問）
                return None
            if z and not ALB_KANA.search(z):
                return out(ALB_POI_ALIAS.get(z, z), d)
        if ALB_KANA.search(nm):                     # 日文假名（「東京タワー」）：中文名問不到才用，先看下一個
            kana = kana or out(nm, d)
            continue
        if cc not in ALB_ZH_ONLY or nm in en_ok:   # 沒中文名的商場：維基數據也沒中文才用英文名
            return out(nm, d)
    return kana


def alb_poi_q(lat, lon):
    """Overpass 查詢：先「站在哪些範圍裡面」（is_in 再取回原本的路線、關係，才有範圍大小），用 make sep 隔開，再「300 公尺內有名字的景點」"""
    p = f"{lat:.5f},{lon:.5f}"
    kinds = ('tourism~"^(attraction|museum|gallery|viewpoint|theme_park|zoo|aquarium|yes)$"', "historic",
             'natural~"^(peak|volcano|waterfall|beach|bay|cape|glacier|hot_spring|cave_entrance|cliff|island|islet|valley|water)$"',
             'leisure~"^(park|garden|nature_reserve|stadium|water_park|marina)$"',
             'amenity~"^(place_of_worship|ferry_terminal|university|theatre|arts_centre|concert_hall|exhibition_centre|planetarium|marketplace)$"',
             'railway~"^(station|halt)$"', 'aeroway~"^(aerodrome|terminal)$"', 'shop~"^(mall|department_store)$"',
             'man_made~"^(lighthouse|tower|bridge|observatory|pier)$"', "place=square", "building][wikidata",
             'landuse~"^(commercial|retail)$"][wikidata')
    ins = kinds + ('boundary~"^(national_park|protected_area)$"',)
    kinds += ('place~"^(quarter|neighbourhood)$"][wikidata',)
    return (f"[out:json][timeout:15];is_in({p})->.a;(way(pivot.a);rel(pivot.a);)->.i;"
            f"({''.join(f'nwr.i[{f}][name];' for f in ins)});out tags bb 40;make sep;out;"
            f"nwr(around:300,{p})[name]->.n;({''.join(f'nwr.n[{f}];' for f in kinds)})->.r;node.r;out 200;way.r;out tags geom 200;rel.r;out tags bb 100;"
            f'way.n[highway~"^({"|".join(ALB_TRAIL_HW)})$"][name~"{ALB_TRAIL.pattern}"];out tags geom 20;')


ALB_LM_CELL = 0.05                              # 內建景點的格子（度，約 5 公里）


def alb_lm_index():
    """內建亞洲有名景點（data/landmarks.tsv，tools/landmarks.py 產生）：只記每行在檔案裡的位置，用到才讀那幾行（整份 10 MB，不全部放進記憶體）"""
    ix = ALB.get("lm")
    if ix is None:
        ix = {"cells": {}, "big": [], "fn": ALB.get("lm_fn") or os.path.join(HERE, "data", "landmarks.tsv")}   # lm_fn：測試用
        try:
            with open(ix["fn"], "rb") as f:
                pos = 0
                for line in f:
                    off, pos = pos, pos + len(line)
                    if line.startswith(b"#"):
                        continue
                    try:
                        s_, w_, n_, e_ = (float(v) for v in line.split(b"\t", 1)[0].split(b","))
                    except ValueError:
                        continue
                    a0, a1 = int(math.floor(s_ / ALB_LM_CELL)), int(math.floor(n_ / ALB_LM_CELL))
                    o0, o1 = int(math.floor(w_ / ALB_LM_CELL)), int(math.floor(e_ / ALB_LM_CELL))
                    if (a1 - a0 + 1) * (o1 - o0 + 1) > 64:     # 很大的範圍（國家公園、大島）另外放，每次都看
                        ix["big"].append(off)
                        continue
                    for i in range(a0, a1 + 1):
                        for j in range(o0, o1 + 1):
                            ix["cells"].setdefault((i, j), []).append(off)
        except OSError:
            pass
        ALB["lm"] = ix
    return ix


def alb_lm_els(lat, lon):
    """照片附近的內建景點，排成跟 Overpass 一樣的樣子（站在裡面的、{"type": "sep"}、300 公尺內的），給 alb_poi_pick 挑"""
    ix = alb_lm_index()
    pad = 0.004                                     # 300 公尺多一點
    offs = set(ix["big"])
    for i in range(int(math.floor((lat - pad) / ALB_LM_CELL)), int(math.floor((lat + pad) / ALB_LM_CELL)) + 1):
        for j in range(int(math.floor((lon - pad) / ALB_LM_CELL)), int(math.floor((lon + pad) / ALB_LM_CELL)) + 1):
            offs.update(ix["cells"].get((i, j), ()))
    inside, near = [], []
    if not offs:
        return []
    try:
        with open(ix["fn"], "rb") as f:
            for off in sorted(offs):
                f.seek(off)
                x = f.readline().decode("utf-8", "replace").rstrip("\n").split("\t")
                if len(x) < 6:
                    continue
                try:
                    s_, w_, n_, e_ = (float(v) for v in x[0].split(","))
                except ValueError:
                    continue
                if not (s_ - pad <= lat <= n_ + pad and w_ - pad / max(math.cos(math.radians(lat)), 0.2) <= lon <= e_ + pad / max(math.cos(math.radians(lat)), 0.2)):
                    continue
                tg = dict(kv.split("=", 1) for kv in x[4].split(";") if "=" in kv)
                tg.update({"name": alb_wd_trim(x[3]), "wikidata": x[1]})   # 區分同名的括號拿掉（「印度門 (德里)」）
                kind, _, geo = x[5].partition(" ")
                try:
                    rs = [[{"lat": float(p.split(",")[1]), "lon": float(p.split(",")[0])} for p in r.split()] for r in geo.split(" | ")]
                except (ValueError, IndexError):
                    continue
                bb = {"minlat": s_, "minlon": w_, "maxlat": n_, "maxlon": e_}
                if kind == "p":
                    near.append({"type": "node", "lat": rs[0][0]["lat"], "lon": rs[0][0]["lon"], "tags": tg})
                elif kind == "a" and any(alb_in_ring(r, lat, lon) for r in rs):
                    inside.append({"type": "way", "bounds": bb, "tags": tg})
                else:                               # 沒站在裡面的範圍、線：量到最近那一圈的邊
                    near.append({"type": "way", "bounds": bb, "tags": tg, "geometry": min(rs, key=lambda r: alb_line_dist(r, lat, lon) or 1e9)})
    except OSError:
        return []
    return inside + [{"type": "sep"}] + near


def alb_lm_pick(lat, lon, cc=""):
    """景點伺服器全部沒回應時：用內建資料挑（名字已經是中文，不再問維基數據）"""
    els = alb_lm_els(lat, lon)
    return alb_poi_pick(els, lat, lon, cc, wd=False) if els else ""


def alb_poi_near(lat, lon, cc=""):
    """站的地方是哪個景點：OpenStreetMap 的 Overpass 查「在哪個範圍裡面」和「300 公尺內」。查不到回 ""，伺服器失敗回 None（一小時後再問）"""
    if os.environ.get("SENTINEL_ALB_GEO") and not os.environ.get("SENTINEL_ALB_OVP"):   # 測試環境有自訂 geo 時不連外網
        return ""
    data = urllib.parse.urlencode({"data": alb_poi_q(lat, lon)}).encode()
    urls = list(dict.fromkeys((ALB_OVP,) + ALB_OVP_MORE))
    now = time.time()
    urls = [u for u in urls if now - ALB_WXF.get("ovp" + u, 0) >= 600] or urls[:1]   # 剛失敗的那台休息十分鐘，不要每張照片都等它
    for n, u in enumerate(urls):
        try:
            req = urllib.request.Request(u, data=data, headers={"User-Agent": "vps-sentinel (+https://github.com/a7510049/vps-sentinel)"})
            with urllib.request.urlopen(req, timeout=60 if n == 0 else 40) as r:  # noqa: S310   伺服器忙時要排隊，25 秒常等不到（戰爭遺跡博物館實測 29 秒才回）
                j = json.loads(r.read(4 << 20))
            if not isinstance(j, dict) or "error" in str(j.get("remark") or "").lower():   # 跑太久被伺服器中斷：結果不完整
                raise ValueError("remark")
        except Exception:  # noqa: BLE001
            ALB_WXF["ovp" + u] = time.time()
            continue
        return alb_poi_pick(j.get("elements") or [], lat, lon, cc)
    return None


def alb_place_out(ent, lat, lon):
    """讀出來的地名：在機場裡的照片，城市寫機場服務的城市（舊記錄讀出來也換，不用重查）"""
    r = alb_place_zh(ent)
    if r and r.get("ap"):
        c = alb_airport_city(lat, lon)
        if c and c != r.get("c"):
            r = {**r, "c": c}
        if ALB_KANA.search(r.get("n", "")):             # 以前存下來的日文機場名
            ap = alb_airport_at(lat, lon)
            if ap:
                r = {**r, "n": ap[0]}
    return r


def alb_place_off(lat, lon):
    """私人分享不連外面（2026-12-10 使用者要求）：只用內建的機場範圍、亞洲景點、機場城市；都沒有回 None（網頁就不寫地名）"""
    ap = alb_airport_at(lat, lon)
    nc = alb_near_city(lat, lon, 30)
    far = nc or alb_near_city(lat, lon, 300)            # 只用來知道是哪一國（挑景點要），城市還是只寫 30 公里內的
    cc = ap[1] if ap else far["cc"] if far else ""
    if ap:
        return {"n": ap[0], "a": "", "c": (nc or {}).get("c") or ap[0], "cc": cc, "ap": 1}
    lm = alb_lm_pick(lat, lon, cc) if cc else ""
    if lm:
        return {"n": lm, "a": "", "c": nc["c"] if nc else lm, "cc": cc}
    return nc


def alb_place(lat, lon, wait=False, off=False):
    k = f"{lat:.3f},{lon:.3f}"
    d = alb_places()
    ent = d.get(k)
    if off:                                             # 不連外面：主機已經知道的照用，不知道的只查內建資料（不記下來）
        r = ent if ent is not None else alb_place_off(lat, lon)
        return alb_place_out(r, lat, lon) if r else None
    now = time.time()
    if ent is not None and (not wait or (ent.get("v", 0) >= ALB_PLV and not ent.get("tmp")) or (ent.get("tmp") and now - ent.get("tmp_t", 0) < 3600)):
        return alb_place_out(ent, lat, lon)
    if not wait or now - ALB_WXF.get("p" + k, 0) < 3600:
        return alb_place_out(ent, lat, lon) if ent is not None else None
    with ALB_PL["lock"]:
        ent = d.get(k)
        if ent is not None and ((ent.get("v", 0) >= ALB_PLV and not ent.get("tmp")) or (ent.get("tmp") and time.time() - ent.get("tmp_t", 0) < 3600)):
            return alb_place_out(ent, lat, lon)
        res, poi_fail = None, False
        ap = alb_airport_at(lat, lon)                   # 在機場裡：內建的機場範圍就知道，不用問景點伺服器
        j = alb_geo_ask(lat, lon, 18)
        if j:
            res = alb_place_fmt(j)
            ck = f"c3{lat:.2f},{lon:.2f}"                 # 城市那一級（一公里一格共用一次）
            cn = d.get(ck)
            cj = None
            if cn is None:
                cn = alb_adv(alb_city_name(j), res["cc"])[:30]
                if cn[-1:] in "区區县縣旗" or not cn:      # 這一筆地址看不出是哪個市：照「城市那一級」再問一次
                    cj = alb_geo_ask(lat, lon, 10)
                    cn = alb_adv(alb_city_name(cj, j), res["cc"])[:30] if cj else cn
                if cn[-1:] in "区區县縣旗":                # 還是區：用最近的機場城市
                    nc = alb_near_city(lat, lon)
                    cn = nc["c"] if nc and nc["cc"] == res["cc"] else cn
                if cn and not ALB_HAS_ZH.search(cn):      # 非中文國家沒中文城市名：補查 Wikidata／BigDataCloud 繁中
                    qid = ((cj or j).get("extratags") or {}).get("wikidata") or ((j.get("extratags") or {}).get("wikidata"))
                    wcn = alb_wikidata_zh(qid, res["cc"])
                    if wcn:
                        cn = wcn[:30]
                    else:
                        _, bc = alb_bdc_zh(lat, lon, res["cc"])
                        if bc:
                            cn = bc
                if cn:
                    d[ck] = cn
            if cn:
                res["c"] = cn
            pn = ap[0] if ap else alb_poi_near(lat, lon, res["cc"])        # 每個點都問：站在哪個景點裡面、300 公尺內有什麼景點（Nominatim 只給最近的一個小東西）
            poi_fail = pn is None
            if poi_fail:                                # 景點伺服器全部沒回應：先用內建的亞洲有名景點（還是當作沒查到，一小時後再問伺服器）
                pn = alb_lm_pick(lat, lon, res["cc"]) or None
            res = {**alb_place_fmt(j, pn or "", cn or ""), "c": res["c"], **({"ap": 1} if ap else {})}   # 地址補上查到的城市；ap：在機場裡（網頁寫「飛到」）
            tq = (j.get("extratags") or {}).get("wikidata")
            if not pn and tq in alb_poi_tw():            # 景點伺服器沒回應（或附近沒景點）、地址伺服器找到的就是台灣叫法表裡的景點
                res["n"] = alb_poi_tw()[tq]
            if not pn and res["n"] and not ALB_HAS_ZH.search(res["n"]):   # 地點名稱本身沒中文：補查 Wikidata 景點／城鎮繁中名
                wn = alb_wikidata_zh((j.get("extratags") or {}).get("wikidata"), res["cc"])
                if not wn:
                    wn, _ = alb_bdc_zh(lat, lon, res["cc"])
                if wn:
                    res["n"] = wn
        if not res:
            res = alb_near_city(lat, lon, 30)          # 地名伺服器沒回應：30 公里內的機場城市才用，太遠不亂寫
            if ap:                                      # 在機場裡：標題寫機場（地址等下次再問）
                res = {**(res or {"c": ap[0]}), "n": ap[0], "a": "", "cc": ap[1], "ap": 1}
            if not res:
                with ALB_CACHE_LOCK:
                    _alb_cap_dict(ALB_WXF, 5000, 1000)
                    ALB_WXF["p" + k] = time.time()
                return None
            res["tmp"] = 1                              # 一小時後背景再問一次
            res["tmp_t"] = int(time.time())
        if res.get("tmp") and ent is not None:
            ent["tmp_t"] = int(time.time())
            return alb_place_out(ent, lat, lon)
        if poi_fail:                                    # 景點伺服器沒回應：先用這次的，一小時後背景再問（不把區名永遠記成答案）
            res["tmp"] = 1
            res["tmp_t"] = int(time.time())
        d[k] = res
        if len(d) > 20000:
            for x in list(d)[:5000]:
                d.pop(x, None)
        try:
            sec_dump(ALB_PLACES, d)
        except OSError:
            pass
        return alb_place_out(res, lat, lon)


# ── 那天的天氣：Open-Meteo 的歷史天氣（照拍照的地點、日期，問過的記在地名那個檔裡） ──
ALB_WX_URL = os.environ.get("SENTINEL_ALB_WX") or "https://archive-api.open-meteo.com/v1/archive"
ALB_WXF = {}                                                      # 剛問過、還沒有資料的（一小時內不再問）
ALB_WX_URL2 = os.environ.get("SENTINEL_ALB_WX2") or "https://api.open-meteo.com/v1/forecast"   # 最近幾天歷史資料還沒有：用預報那邊的


def alb_wx_days(a, idx):
    """每天第一張有定位的照片 → {日期: (緯度, 經度)}（朋友放的不算，藏起來的也不算）"""
    out, hid, today = {}, alb_hid(a), date.today()
    for pid in idx.get("order", []):
        if pid in hid:
            continue
        m = idx["ph"].get(pid) or {}
        dt, g = (m.get("x") or {}).get("dt", ""), m.get("g")
        if not g or alb_up_who(m.get("n", "")) or not re.match(r"\d{4}:\d\d:\d\d", dt):
            continue
        day = dt[:10].replace(":", "")
        try:
            dd = date(int(day[:4]), int(day[4:6]), int(day[6:8]))
        except ValueError:
            continue
        if dd.year < 1940 or dd > today:
            continue
        out.setdefault(day, g)
    return out


def alb_wx(lat, lon, day, wait=False):
    """[天氣代碼, 最高溫, 最低溫]；問不到回 None"""
    k = f"w{lat:.1f},{lon:.1f},{day}"
    d = alb_places()
    ent = d.get(k)
    if ent is not None:
        return ent or None
    try:
        dd = date(int(day[:4]), int(day[4:6]), int(day[6:8]))
    except ValueError:
        return None
    today = date.today()
    if not wait or dd > today or dd.year < 1940 or time.time() - ALB_WXF.get(k, 0) < 3600:
        return None
    ds = dd.isoformat()
    res, net_err = None, True
    for url in (ALB_WX_URL, ALB_WX_URL2):
        q = urllib.parse.urlencode({"latitude": f"{lat:.2f}", "longitude": f"{lon:.2f}", "start_date": ds, "end_date": ds,
                                    "daily": "weather_code,temperature_2m_max,temperature_2m_min", "timezone": "auto"})
        try:
            req = urllib.request.Request(url + "?" + q, headers={"User-Agent": "vps-sentinel (+https://github.com/a7510049/vps-sentinel)"})
            with urllib.request.urlopen(req, timeout=10) as r:
                j = (json.loads(r.read(1 << 18)) or {}).get("daily") or {}
            net_err = False
            v = [(j.get(x) or [None])[0] for x in ("weather_code", "temperature_2m_max", "temperature_2m_min")]
            if None not in v:
                res = [int(v[0]), round(float(v[1])), round(float(v[2]))]
                break
        except Exception:  # noqa: BLE001
            continue
    if res is None and (net_err or (today - dd).days < 10):
        with ALB_CACHE_LOCK:
            _alb_cap_dict(ALB_WXF, 5000, 1000)
            ALB_WXF[k] = time.time()                   # 暫時斷網或最近幾天的還沒有：一小時後再問
        return None
    with ALB_PL["lock"]:
        d[k] = res or []
        try:
            sec_dump(ALB_PLACES, d)
        except OSError:
            pass
    return res


# ── 朋友那邊：網頁、照片清單、圖、下載 ──
ALB_TILE_DIR = os.path.join(DATA_DIR, "album-tiles")             # 地圖圖塊（不備份，重抓得到）
ALB_TILE_URL = os.environ.get("SENTINEL_ALB_TILE") or "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
ALB_TILE_DARK_URL = os.environ.get("SENTINEL_ALB_TILE_DARK") or (
    os.environ.get("SENTINEL_ALB_TILE") or "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"
)
ALB_TILE_REF_URL = "" if os.environ.get("SENTINEL_ALB_TILE") else "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}"
ALB_TILE_DARK_REF_URL = "" if (os.environ.get("SENTINEL_ALB_TILE_DARK") or os.environ.get("SENTINEL_ALB_TILE")) else "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}"
ALB_TILE_DAYS = 30
ALB_TILE_GATE = threading.BoundedSemaphore(6)


def alb_tile_ok(a, z, x, y):
    """確認請求的地圖圖塊落在相簿實際拍攝地點附近（z<=4 總覽圖塊放行），避免遭濫用抓全球圖塊撐爆硬碟"""
    if z <= 4:
        return True
    idx = alb_index(a, scan=False)
    hid = alb_hid(a)
    n = 1 << z
    rad = 10 if z < 14 else 4
    for pid in idx.get("order", []):
        if pid in hid:
            continue
        m = idx["ph"].get(pid) or {}
        if alb_up_who(m.get("n", "")):
            continue
        g = m.get("g")
        if not g:
            continue
        lat, lon = max(-85.0, min(85.0, float(g[0]))), float(g[1])
        tx = int((lon + 180.0) / 360.0 * n) % n
        rl = math.radians(lat)
        ty = int((1.0 - math.log(math.tan(rl) + 1.0 / math.cos(rl)) / math.pi) / 2.0 * n)
        dx = min((x - tx) % n, (tx - x) % n)
        if dx <= rad and abs(y - ty) <= rad:
            return True
    return False


def alb_tile(z, x, y, dark=False, ref=False):
    """Esri 質感灰階／深色地圖圖塊與透明地名標註層（免金鑰，存起來重複用）"""
    if not (0 <= z <= 19 and x < 2 ** z and y < 2 ** z):
        return None
    tpl = (ALB_TILE_DARK_REF_URL if dark else ALB_TILE_REF_URL) if ref else (ALB_TILE_DARK_URL if dark else ALB_TILE_URL)
    if not tpl:
        return None
    sub = ("edr" if dark else "elr") if ref else ("ed" if dark else "el")
    fn = os.path.join(ALB_TILE_DIR, sub, str(z), str(x), f"{y}.img")
    try:
        st = os.stat(fn)
        if time.time() - st.st_mtime < ALB_TILE_DAYS * 86400:
            with open(fn, "rb") as f:
                return f.read()
    except OSError:
        st = None
    url = tpl.format(z=z, x=x, y=y)
    try:
        b = None
        for attempt in range(2):
            try:
                with ALB_TILE_GATE:
                    req = urllib.request.Request(url, headers={"User-Agent": "vps-sentinel (+https://github.com/a7510049/vps-sentinel)"})
                    with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310
                        b = r.read(2 << 20)
                if b and (b.startswith(b"\x89PNG") or b.startswith(b"\xff\xd8\xff")):
                    break
                b = None
            except OSError:
                if attempt:
                    raise
                time.sleep(0.25)
        if not b:
            raise ValueError("not image")
        can_save = True
        try:
            sv = os.statvfs(DATA_DIR)
            if sv.f_bavail * sv.f_frsize < ALB_UP_HOST:
                can_save = False
        except OSError:
            pass
        if can_save:
            tdir = os.path.dirname(fn)
            os.makedirs(tdir, mode=0o700, exist_ok=True)
            tmp = f"{fn}.{secrets.token_hex(4)}.tmp"
            try:
                with open(tmp, "wb") as f:
                    f.write(b)
                os.replace(tmp, fn)
            except OSError:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
            if time.time() - ALB["gc_t"] > 3600:
                threading.Thread(target=alb_gc, daemon=True).start()
        return b
    except (OSError, ValueError):
        if st:                                         # 連不上就先用舊的
            try:
                with open(fn, "rb") as f:
                    return f.read()
            except OSError:
                pass
        return None


# 相簿自己的標誌（一疊照片；朋友那頁的分頁圖示、加到主畫面、傳 LINE 的預覽圖，不用哨兵的）
ALB_ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><defs><linearGradient id="a1" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff8fa3"/><stop offset="1" stop-color="#e8456b"/></linearGradient><linearGradient id="a2" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffc48a"/><stop offset="1" stop-color="#ff8a5c"/></linearGradient><linearGradient id="a3" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#b9a6ff"/><stop offset="1" stop-color="#7c6cf0"/></linearGradient></defs><rect width="100" height="100" rx="22.5" fill="#fff"/><g transform="translate(50 52) scale(.86) translate(-50 -52)"><rect x="18" y="24" width="46" height="56" rx="9" fill="url(#a3)" transform="rotate(-14 41 52)"/><rect x="36" y="20" width="46" height="56" rx="9" fill="url(#a2)" transform="rotate(12 59 48)"/><rect x="26" y="26" width="48" height="58" rx="9" fill="url(#a1)"/><circle cx="61" cy="40" r="6" fill="#fff"/><path d="M30 74 L44 56 L53 66 L59 59 L70 74 Z" fill="#fff"/></g></svg>'
ALB_ICON_180 = base64.b64decode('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')
ALB_ICON_512 = base64.b64decode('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')
ALB_ICON_V = hashlib.sha256(ALB_ICON_512).hexdigest()[:8]
ALB_ICONS = {"/a/icon.svg": (ALB_ICON, "image/svg+xml"), "/a/icon-180.png": (ALB_ICON_180, "image/png"), "/a/icon-512.png": (ALB_ICON_512, "image/png")}


def alb_asset(rel):
    """快取靜態網頁檔（依修改時間更新），接上共用圖示或動態效果樣式。"""
    prefixes = {
        "web/album.js": ["web/icons.js"],
        "web/album.css": ["design-system/motion.tokens.css", "design-system/motion.presets.css"],
    }
    parts = [*prefixes.get(rel, ()), rel]
    fps = [os.path.join(HERE, x) for x in parts]
    seed = alb_seed()[0] if rel == "web/album.css" else b""     # 中文字型每一塊的樣式
    try:
        mt = (seed, *(os.stat(fp).st_mtime_ns for fp in fps))
    except OSError:
        return b"", ""
    cur = ALB["assets"].get(rel)
    if cur and cur[0] == mt:
        return cur[1], cur[2]
    try:
        bs = [seed] if seed else []
        for fp in fps:
            with open(fp, "rb") as f:
                bs.append(f.read())
        b = b"\n".join(bs)
    except OSError:
        return b"", ""
    v = hashlib.sha256(b).hexdigest()[:10]
    ALB["assets"][rel] = (mt, b, v)
    return b, v


def alb_page(h=None, code=""):
    """朋友那頁；h 是這次的連線：傳到聊天室的預覽圖要完整網址"""
    hb, _ = alb_asset("web/album.html")
    _, cv = alb_asset("web/album.css")
    _, jv = alb_asset("web/album.js")
    if not hb or not cv or not jv:
        return "<meta charset=utf-8><p>找不到相簿的網頁檔案，請重新執行 bash install.sh</p>"
    page = hb.decode("utf-8")
    og = ""
    host = (h.headers.get("Host") or "") if h else ""
    if re.fullmatch(r"[A-Za-z0-9.\-]{1,253}(:\d{1,5})?|\[[0-9A-Fa-f:]{2,39}\](:\d{1,5})?", host):
        og = f'<meta property="og:image" content="{"https" if h.https() else "http"}://{host}/a/icon-512.png?v={ALB_ICON_V}">\n'
    a = alb_find(code) if code else None             # 預覽標題：沒密碼、沒過期才寫相簿名稱（有密碼的不洩漏）
    if a and not a.get("pw") and not (a.get("exp") and a["exp"] < time.time()):
        nm = html.escape(a["name"])
        page = page.replace("<title>相簿</title>", f"<title>{nm}</title>").replace('<meta property="og:title" content="相簿">', f'<meta property="og:title" content="{nm}">')
    if h and urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).get("lsw") == ["1"]:   # 剛換完語言（album.js 的 langSet）：開場第一格就只留底色，不先閃出開場圖示
        page = page.replace('<html lang="zh-Hant">', '<html lang="zh-Hant" class="lswin">', 1)
    return page.replace("<!--@og-->", og.rstrip("\n")).replace("/*@cssv*/", cv).replace("/*@jsv*/", jv)


# 截圖的檔名：安卓、小米／華為、Windows、Mac、iPhone 存出來的（大小寫不分）
ALB_SSW = re.compile(r"screenshot|screen ?shot|snipping|snagit|sharex|greenshot|lightshot|flameshot|截圖|截图|截屏|擷取|スクリーンショット", re.I)   # 截圖程式（EXIF 的 Software）
ALB_SSN = re.compile(r"^(screenshot|screen ?shot|screen capture|scr_|螢幕擷取畫面|螢幕快照|螢幕截圖|屏幕截图|屏幕快照|截圖|截图|截屏|スクリーンショット)", re.I)


# 檔名裡的日期（拍攝資料被聊天軟體拿掉時用）：手機相機（IMG_20250601_101010、PXL_20250601_101010123、三星 20250601_101010）、WhatsApp（IMG-20250601-WA0001，只有日期）
ALB_FNT = re.compile(r"^(?:IMG|PXL|MVIMG|PANO|BURST\d*)?[_-]?(20\d\d)(\d\d)(\d\d)[_-](\d\d)(\d\d)(\d\d)(?!\d{4})", re.I)
ALB_FND = re.compile(r"^IMG-(20\d\d)(\d\d)(\d\d)-WA\d+", re.I)


def alb_fn_dt(name):
    """檔名裡的拍攝日期：(「2025:06:01 10:10:10」, 只有日期嗎)；認不出、日期不合理（不存在、未來）回 (None, False)"""
    b = os.path.basename(str(name or ""))
    m, only = ALB_FNT.match(b), False
    if not m:
        m, only = ALB_FND.match(b), True
    if not m:
        return None, False
    v = [int(g) for g in m.groups()] + ([12, 0, 0] if only else [])
    try:
        t = datetime(*v)
    except ValueError:
        return None, False
    if t > datetime.now() + timedelta(days=2):
        return None, False
    return t.strftime("%Y:%m:%d %H:%M:%S"), only


def alb_other(m):
    """不是相機拍的：截圖，或沒有相機型號也沒有拍攝時間（網路圖片、聊天軟體存下來的）
    只有修改時間（dtm：修圖、做圖程式存出來的）不算拍攝時間，以前會被當成那天拍的照片"""
    if m.get("vid"):
        return False
    x = m.get("x") or {}
    return bool(x.get("ss") or ALB_SSN.match(os.path.basename(m["n"])) or not (x.get("mk") or x.get("md") or (x.get("dt") and not x.get("dtm"))))


def alb_gone(m, raw, ff):
    """打不開的檔案（做不出小圖、瀏覽器也看不了原圖）：朋友那頁不放、整包下載也不放，主人在雲端硬碟裡照樣看得到
    ff＝主機有 ffmpeg：沒有的話每張都做不出小圖，不算壞掉（照舊列出來）"""
    ext = os.path.splitext(m["n"])[1].lower()             # JPG、PNG、GIF ffmpeg 打不開，瀏覽器也打不開；WebP、AVIF 看 ffmpeg 版本，讓瀏覽器試原圖
    return bool(ff and m.get("bad")) and not (raw and not alb_up_who(m["n"]) and ext in ALB_SHOW and ext in (".webp", ".avif"))


def alb_manifest(a, th=""):
    idx = alb_index(a)
    talk = alb_talk_of(a, th) if a.get("talk", True) else {}
    ph = idx.get("ph") or {}
    out, places, hid, upd = [], {}, alb_hid(a), a.get("upd") or {}
    vdone = vtot = 0                                   # 影片、原況照片會動的那段：轉好幾個／總共幾個（照片好了還在轉，進度條要算進去）
    raw = alb_raw_ok(a)
    ff = bool(alb_ff())
    old_pl = cv_miss = False
    root = alb_root() or ""
    wm_bake = alb_wm_bake(a)
    wm = (a.get("wm") or "") if wm_bake else ""
    for pid in idx.get("order", []):
        if pid in hid or alb_gone(ph[pid], raw, ff):
            continue
        m = ph[pid]
        ck = alb_ckey(a, pid, m, root, wm)
        it = {"i": pid, "w": m["w"], "h": m["h"], "n": m["n"], "sz": m["sz"], "x": m["x"], "v": alb_v(ck, m)}
        if not m.get("bad") and it["v"] == ck[:8] and alb_cv_due(ck):
            cv_miss = True
        if a.get("private"):
            it["ready"] = os.path.isfile(alb_cfile(ck, "s"))
        else:
            it["q"] = alb_q_b64(ck)
        if m.get("bad"):
            it["raw"] = raw and not alb_up_who(m["n"]) and os.path.splitext(m["n"])[1].lower() in ALB_SHOW
        if m.get("cs"):                                # 色彩空間（sRGB 不寫）、HDR、有沒有相機原始檔
            it["cs"] = m["cs"]
        if m.get("hdr"):
            it["hdr"] = m["hdr"]
        if m.get("rwx") or m.get("rw"):
            it["rw"] = m.get("rwx") or os.path.splitext(m["n"])[1][1:].upper()
        if m.get("vid"):                               # 影片：長度、轉好了沒
            it["vd"] = m["dur"]
            rr = raw and alb_vinfo(ck, "r")            # 原檔（不重新轉）好了：rr＝編碼，手機自己看能不能播；vr 是重新轉的那份
            if rr:
                it["rr"] = rr.get("c", "h264")
            it["vr"] = 0 if m.get("vbad", 0) >= ALB_VV else 1 if alb_vinfo(ck, "v") else -1
            vtot += 1
            vdone += bool(rr) or it["vr"] != -1
        elif m.get("lv"):
            lr = raw and alb_vinfo(ck, "n")
            if lr:
                it["lr"] = lr.get("c", "h264")
            if lr or m.get("vbad", 0) < ALB_VV:
                vtot += 1
                lok = m.get("vbad", 0) < ALB_VV and alb_vinfo(ck, "m")
                vdone += bool(lr or lok)
                if lok:
                    it["lv"] = 1                       # 原況照片：會動的那段好了
                if (lok or lr) and m.get("anim"):
                    it["gf"] = 1                       # 會動的 GIF、PNG：看大圖時自己一直動
        if m.get("anim") == 2 and not m.get("bad") and not a.get("private") and not a.get("wm"):
            it["gf"] = 2                               # 會動的 WebP：瀏覽器自己放（/i/編號/a）
        qa = None if m.get("vid") else alb_qa_get(ck)
        if qa:                                         # 智慧挑照片：分數、長得像不像的指紋
            it["qs"], it["dh"] = qa["s"], qa["h"]
            if "f" in qa and alb_qa_point(m):
                it["fs"] = qa["f"]
                if qa.get("fm"):
                    it["fm"] = 1
        if pid in talk:
            it.update(talk[pid])
        u = upd.get(pid)
        if alb_up_who(m["n"]):                         # 朋友放的：哪個人的分頁
            it["u"] = alb_up_who(m["n"])
        if u and u.get("f") == m["n"]:                 # 朋友上傳的：誰放的、是不是這支手機放的（可以自己刪）
            it["ub"] = u["n"]
            if th and u.get("by") == th:
                it["um"] = 1
        if alb_other(m):                               # 截圖、網路圖片：收在最後的「其他圖片」，不算進每天、統計、回憶
            it["o"] = 1
        if not it["x"].get("dt") or it.get("o"):
            it["x"] = {**it["x"], "dt": it["x"].get("dt") or time.strftime("%Y:%m:%d %H:%M:%S", time.localtime(m["mt"])), "dtf": 1}
        if a["loc"] and m.get("g") and not alb_up_who(m["n"]):   # 朋友放的照片不給別人看到他的定位
            it["g"] = m["g"]
            pl = alb_place(m["g"][0], m["g"][1], off=bool(a.get("private")))
            if pl:
                it["p"] = {"n": pl["n"], "a": pl.get("a", ""), "c": pl.get("c") or pl["n"], "cc": alb_cc_fix(pl), **({"ap": 1} if pl.get("ap") else {})}
                if (pl.get("v", 0) < ALB_PLV and not pl.get("tmp")) or (pl.get("tmp") and time.time() - pl.get("tmp_t", 0) >= 3600):
                    old_pl = True
                c = pl.get("c") or pl["n"]
                places[c] = places.get(c, 0) + 1
        out.append(it)
    out = alb_clock(out)
    out.sort(key=lambda it: it.get("o", 0))           # 其他圖片排在最後（其他照原本的順序）
    wx, wx_miss = {}, False
    if a["loc"]:
        for day, g in alb_wx_days(a, idx).items():
            w = alb_wx(g[0], g[1], day)
            if w:
                wx[day] = w
            elif (k := f"w{g[0]:.1f},{g[1]:.1f},{day}") not in alb_places() and day <= time.strftime("%Y%m%d") and time.time() - ALB_WXF.get(k, 0) >= 3600:
                wx_miss = True
    with ALB_CACHE_LOCK:
        qa_t = ALB_QAK.get(a["id"], 0)
    qa_miss = any("qs" not in x and "vd" not in x and "raw" not in x for x in out) and time.time() - qa_t > 3600 and alb_ff()
    if qa_miss:                                        # 以前做好的照片還沒打分數（一小時最多補一次，算不出來的不一直重來）
        with ALB_CACHE_LOCK:
            _alb_cap_dict(ALB_QAK, 2000, 500)
            ALB_QAK[a["id"]] = time.time()
    done_n, tot_n = alb_ready_n(a, idx)
    rdy = 1 if not tot_n else round(done_n / tot_n, 2)
    pl_miss = any("g" in x and "p" not in x and time.time() - ALB_WXF.get(f"p{x['g'][0]:.3f},{x['g'][1]:.3f}", 0) >= 3600 for x in out)
    if rdy < 1 or vdone < vtot or qa_miss or cv_miss or (a["loc"] and not a.get("private") and (old_pl or wx_miss or pl_miss)):
        alb_kick(a["id"], rdy < 1)
    wmo = a.get("wm") if a.get("wm") and not wm_bake else ""
    res = {"ok": True, "name": a["name"], "photos": out, "dl": alb_dl(a), "loc": a["loc"], "exp": a["exp"], "es": a.get("es") or a.get("t0", 0), "wmo": wmo, "wx": wx, "intro": a.get("intro", ""), "gb": talk.get(ALB_GB, {}).get("cm", []) if a.get("talk", True) else [],
           "private": bool(a.get("private")), "protected": bool(a.get("pw") or a.get("private")), "access": a.get("access_rev", ""),
           "talk": a.get("talk", True), "shy": a.get("shy", True), "snap": bool(a.get("snap")), "mu": bool(idx.get("mu")), "up": alb_up(a),
           "places": [k for k, _ in sorted(places.items(), key=lambda x: -x[1])][:6], "mc": alb_map_cities([x["g"] for x in out if x.get("g")]) if a["loc"] else [], "ready": rdy}
    if tot_n and done_n < tot_n:
        res["prep"] = [done_n, tot_n]
    if vdone < vtot:
        res["vprep"] = [vdone, vtot]
    if done_n < tot_n or vdone < vtot:
        # 保留已完成階段的分母，影片先完成時封面進度才不會倒退。
        res["prepTotal"] = [done_n + vdone, tot_n + vtot]
    return res


ALB_PHONE = ("apple", "google", "samsung", "xiaomi", "redmi", "poco", "huawei", "honor", "oneplus", "oppo", "vivo", "realme", "motorola", "nothing",
             "asus", "nokia", "hmd", "lenovo", "meizu", "lg", "sharp", "fairphone", "zte", "nubia", "tecno", "infinix", "htc", "fcnt", "kyocera", "tcl", "alcatel", "cmf")   # 只做手機的牌子（跟 album.js 的 PHONES 一樣）
ALB_XPERIA = re.compile(r"(xperia|xq-|so-|sog|sov|a\d{3}so|[efghj]\d{4}\b)", re.I)   # Sony 相機和 Xperia 都寫 SONY：用型號分


def alb_is_phone(x):
    """這張是不是手機拍的（牌子；Sony 看型號）"""
    mk = (x.get("mk") or "").lower()
    return mk.split(" ")[0].startswith(ALB_PHONE) or (mk.startswith("sony") and bool(ALB_XPERIA.match(x.get("md") or "")))


def alb_oz_s(oz):
    m = re.fullmatch(r"([+-])(\d\d):(\d\d)", oz or "")
    return (1 if m.group(1) == "+" else -1) * (int(m.group(2)) * 3600 + int(m.group(3)) * 60) if m else None


def alb_clock(out):
    """相機時間校正：手機的時間會自己對網路，相機常常慢幾分鐘、出國忘了換時區。
    1. 相機和手機拍到很像的畫面（亮暗指紋差 8 格內、有寫時區 3 小時內／沒寫時區 14 小時內）至少兩組、差的時間一致（一分鐘內）→ 整台相機照手機調整
    2. 相機有寫時區、跟同一段時間手機的時區不一樣 → 換成手機那邊的當地時間（拍的那一刻本來就對）
    回傳照新時間排好的清單；有調整的照片 x 多一個 dtc：[調了幾秒, 原本的時間, 原本的時區]"""
    rows = []
    for it in out:
        if it.get("u"):                                # 朋友放的照片不參與主人相機對時基準，避免被朋友手機時間帶偏
            continue
        x = it["x"]
        if x.get("dtf") or not x.get("dt"):
            continue
        try:
            t = calendar.timegm(time.strptime(x["dt"][:19], "%Y:%m:%d %H:%M:%S"))
        except ValueError:
            continue
        oz = alb_oz_s(x.get("oz"))
        rows.append((it, t, oz, oz is not None and alb_is_phone(x)))
    refs = [(t - oz, t, oz, it) for it, t, oz, r in rows if r]
    if not refs:
        return out
    by_u, by_l = sorted(refs, key=lambda r: r[0]), sorted(refs, key=lambda r: r[1])
    ku, kl = [r[0] for r in by_u], [r[1] for r in by_l]
    cams, moved = {}, False
    for row in rows:
        x = row[0]["x"]
        if not row[3] and x.get("mk") and x.get("md") and not alb_is_phone(x):
            cams.setdefault((x["mk"], x["md"]), []).append(row)
    for lst in cams.values():
        pairs = []
        for it, t, oz, _ in lst:
            if not it.get("dh"):
                continue
            c, (ks, rs), win = (t - oz, (ku, by_u), 10800) if oz is not None else (t, (kl, by_l), 50400)
            h = int(it["dh"], 16)
            for j in range(bisect.bisect_left(ks, c - win), bisect.bisect_right(ks, c + win)):
                r = rs[j][3]
                if r.get("dh") and bin(h ^ int(r["dh"], 16)).count("1") <= 8:
                    pairs.append((ks[j] - c, it["i"], r["i"]))
        sh = 0
        if len(pairs) >= 2:
            srt = sorted(pairs)                        # 排好再找每一組前後一分鐘內有幾組（以前每組都跟全部比一次，同一個位置拍很多張時清單要等好幾秒）
            ds = [q[0] for q in srt]
            lo, hi = max(((bisect.bisect_left(ds, p[0] - 60), bisect.bisect_right(ds, p[0] + 60)) for p in pairs), key=lambda r: r[1] - r[0])
            best = srt[lo:hi]
            if len(best) >= 2 and len({q[1] for q in best}) >= 2 and len({q[2] for q in best}) >= 2 and len(best) >= .6 * len(pairs):
                sh = int(round((best[(len(best) - 1) // 2][0] + best[len(best) // 2][0]) / 2))   # 中位數
                sh = sh if abs(sh) >= 60 else 0
        for it, t, oz, _ in lst:
            t2, oz2 = t + sh, oz
            if oz is not None:                         # 時區：照同一段時間（12 小時內）最近的那張手機照片
                u = t2 - oz
                j = bisect.bisect_left(ku, u)
                near = min((by_u[k] for k in (j - 1, j) if 0 <= k < len(by_u)), key=lambda r: abs(r[0] - u), default=None)
                if near and abs(near[0] - u) <= 43200 and near[2] != oz:
                    t2, oz2 = u + near[2], near[2]
            elif sh:
                j = bisect.bisect_left(kl, t2)
                near = min((by_l[k] for k in (j - 1, j) if 0 <= k < len(by_l)), key=lambda r: abs(r[1] - t2), default=None)
                oz2 = near[2] if near and abs(near[1] - t2) <= 43200 else None
            if t2 == t and oz2 == oz:
                continue
            x = it["x"]
            nx = {**x, "dt": time.strftime("%Y:%m:%d %H:%M:%S", time.gmtime(t2)), "dtc": [sh, x["dt"], x.get("oz", "")]}
            if oz2 is not None:
                nx["oz"] = f"{'+' if oz2 >= 0 else '-'}{abs(oz2) // 3600:02d}:{abs(oz2) % 3600 // 60:02d}"
            it["x"] = nx
            moved = True
    if moved:
        out.sort(key=lambda it: (it.get("o", 0), it["x"].get("dt") or "", it["n"].lower()))
    return out


def alb_cookie_name(a):
    return "vsa_" + a["id"]


def alb_cookie_val(a, exp):
    exp = int(exp)
    return f"{exp}.{hmac.new(a["k"].encode(), (a["id"] + "|" + str(exp)).encode(), hashlib.sha256).hexdigest()[:40]}"


def alb_cookie_ok(h, a):
    if a.get("_demo"):                              # 範例預覽：主人開的，不用密碼（不另外發密碼通行證）
        return True
    if not a.get("pw"):
        return not a.get("private")
    for part in (h.headers.get("Cookie") or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == alb_cookie_name(a):
            exp = v.split(".")[0]
            if alb_exp_ok(exp) and alb_eq(v, alb_cookie_val(a, exp)):
                return True
    return False


def alb_file_read(root, rel, start, end):
    with alb_open_under(root, rel) as f:
        f.seek(start)
        left = end - start + 1
        while left > 0:
            b = f.read(min(left, 1 << 20))
            if not b:
                return
            left -= len(b)
            yield b


def alb_send_part(h, total, read, ctype, extra=()):
    """影片、音樂：照瀏覽器要的那一段給（iPhone 一定要能這樣要，不然放不出來）"""
    rg = re.fullmatch(r"bytes=(\d*)-(\d*)", (h.headers.get("Range") or "").strip())
    s0, e0, part = 0, total - 1, False
    if rg and (rg[1] or rg[2]):
        if rg[1]:
            s0, e0 = int(rg[1]), min(int(rg[2]) if rg[2] else total - 1, total - 1)
        else:
            s0 = max(0, total - int(rg[2]))
        part = True
        if s0 > e0 or s0 >= total:
            h.send_response(416)
            h.send_header("Content-Range", f"bytes */{total}")
            h.send_header("Content-Length", "0")
            _alb_sec_headers(h)
            h.end_headers()
            return True
    want = e0 - s0 + 1
    h.send_response(206 if part else 200)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(want))
    h.send_header("Accept-Ranges", "bytes")
    if part:
        h.send_header("Content-Range", f"bytes {s0}-{e0}/{total}")
    h.send_header("Cache-Control", "no-store")
    _alb_sec_headers(h)
    for k, v in extra:
        h.send_header(k, v)
    h.end_headers()
    sent = 0
    try:
        for b in read(s0, e0):
            h.wfile.write(b)
            sent += len(b)
        if sent < want:
            h.close_connection = True
    except (BrokenPipeError, ConnectionResetError, OSError, ValueError):
        h.close_connection = True
    return True


ALB_LANGS = {f"/a/i18n/{l}.json": f"web/i18n/album-{l}.json" for l in ("en", "zh-Hans", "ja", "ko", "th", "vi")}   # 相簿的語言檔：加語言要同時加 SRC_FILES、install.sh、album.js 的 LANGS
# 簡體中文：地名、相簿名稱、留言、朋友名字這些使用者的字，在朋友的瀏覽器裡轉成簡體（data/s2t.tsv 倒過來用，2026-12-17 使用者要求）
# 下面補的是表裡一個簡體對到好幾個繁體、只留了別的字的（「髮」「週」「裡」「著」…）；FIX 是逐字轉完要改回來的詞（「着名」→「著名」）
ALB_T2S_MORE = ("弔吊氾泛伕夫吋寸汙污汎泛佈布沖冲併并卹恤妳你彿佛昇升係系侷局剋克姪侄枴拐洩泄牠它盃杯祇只衹只迺乃迴回陞升隻只偺咱唸念"
                "啣衔彫雕捲卷桿杆梱捆毬球淒凄硃朱絃弦紮扎脣唇脩修釦扣傢家傚效勛勋喫吃揹背甦苏痠酸睏困菴庵註注証证週周閑闲隄堤剷铲"
                "勦剿塚冢彙汇徬彷搾榨搆构溼湿煖暖瑯琅痲麻痺痹綑捆裡里裊袅箇个臺台蓆席蒐搜製制誌志貍狸跼局輓挽閤合颱台嘩哗慼戚慾欲"
                "撚捻樑梁歎叹瞇眯穀谷緻致蔔卜複复踫碰銲焊颳刮髮发嬝袅彊强曆历暸了燄焰禦御簑蓑踴踊錶表霑沾鬨哄嚐尝濛蒙燬毁盪荡瞭了"
                "糢模縴纤薑姜谿溪賸剩闆板嚮向檯台癒愈繙翻罈坛蹟迹鎚锤鎗枪鞦秋餽馈鬆松鼕冬嚥咽癡痴矇蒙穫获簽签簷檐繫系鬍胡孃娘癥症"
                "糰团譟噪饑饥齣出籐藤臟脏鑒鉴鬚须纔才艷艳韆千讚赞乾干著着麵面鍾钟劃划麼么餘余線线蘋苹閒闲諮咨賬账願愿開开戰战買买廬庐")
ALB_T2S_FIX = [("着名", "著名"), ("显着", "显著"), ("着作", "著作"), ("土着", "土著"), ("名着", "名著"), ("巨着", "巨著"), ("原着", "原著"),
               ("编着", "编著"), ("着称", "著称"), ("昭着", "昭著"), ("卓着", "卓著"), ("论着", "论著"), ("专着", "专著"), ("干隆", "乾隆"),
               ("干坤", "乾坤"), ("了望", "瞭望")]
# 台灣、大陸叫法不一樣的外國地名（2026-12-17 使用者要求簡體用大陸叫法）：只套在地名上（留言的「雪梨」可能是水果）；左邊台灣叫法，右邊大陸叫法
# 網頁一次比對、長的優先（「喬治亞州」不會變「格鲁吉亚州」、本來就寫「哈薩克斯坦」的不會變「…斯坦斯坦」）；台灣一個名字指兩個地方的不收（「聖地牙哥」是智利也是美國，「獅子山」香港也有）
ALB_T2S_PLACE = (
    # 國家、地區
    "紐西蘭|新西兰 澳洲|澳大利亚 義大利|意大利 寮國|老挝 汶萊|文莱 沙烏地阿拉伯|沙特阿拉伯 阿拉伯聯合大公國|阿联酋 卡達|卡塔尔 葉門|也门 "
    "喬治亞州|佐治亚州 喬治亞|格鲁吉亚 亞塞拜然|阿塞拜疆 哈薩克|哈萨克斯坦 烏茲別克|乌兹别克斯坦 吉爾吉斯|吉尔吉斯斯坦 塔吉克|塔吉克斯坦 土庫曼|土库曼斯坦 "
    "哈薩克斯坦|哈萨克斯坦 烏茲別克斯坦|乌兹别克斯坦 吉爾吉斯斯坦|吉尔吉斯斯坦 塔吉克斯坦|塔吉克斯坦 土庫曼斯坦|土库曼斯坦 厄瓜多爾|厄瓜多尔 "
    "馬爾地夫|马尔代夫 模里西斯|毛里求斯 塞席爾|塞舌尔 肯亞|肯尼亚 坦尚尼亞|坦桑尼亚 尚比亞|赞比亚 辛巴威|津巴布韦 波札那|博茨瓦纳 "
    "奈及利亞|尼日利亚 迦納|加纳 衣索比亞|埃塞俄比亚 索馬利亞|索马里 突尼西亞|突尼斯 茅利塔尼亞|毛里塔尼亚 甘比亞|冈比亚 "
    "賴比瑞亞|利比里亚 象牙海岸|科特迪瓦 加彭|加蓬 盧安達|卢旺达 蒲隆地|布隆迪 葛摩|科摩罗 吉布地|吉布提 厄利垂亞|厄立特里亚 "
    "蓋亞那|圭亚那 瓜地馬拉|危地马拉 宏都拉斯|洪都拉斯 哥斯大黎加|哥斯达黎加 貝里斯|伯利兹 多明尼加|多米尼加 千里達及托巴哥|特立尼达和多巴哥 "
    "巴貝多|巴巴多斯 厄瓜多|厄瓜多尔 克羅埃西亞|克罗地亚 波士尼亞|波斯尼亚 斯洛維尼亞|斯洛文尼亚 蒙特內哥羅|黑山 賽普勒斯|塞浦路斯 "
    "馬爾他|马耳他 列支敦斯登|列支敦士登 聖馬利諾|圣马力诺 "
    # 城市、島、景點
    "雪梨|悉尼 坎培拉|堪培拉 柏斯|珀斯 荷巴特|霍巴特 阿得雷德|阿德莱德 布里斯本|布里斯班 威靈頓|惠灵顿 峇里|巴厘 麻六甲|马六甲 "
    "芭達雅|芭堤雅 蘇美島|苏梅岛 喀比|甲米 永珍|万象 龍坡邦|琅勃拉邦 宿霧|宿务 杜拜|迪拜 阿布達比|阿布扎比 伊斯坦堡|伊斯坦布尔 "
    "佛羅倫斯|佛罗伦萨 拿坡里|那不勒斯 巴塞隆納|巴塞罗那 雷克雅維克|雷克雅未克 東京鐵塔|东京塔"
)
_ALB_T2S = None


def alb_t2s_json():
    """給簡體中文朋友的繁轉簡字表：{"t": 繁體字, "s": 對應的簡體字（一樣長）, "fix": [[逐字轉完的詞, 正確的詞]…], "pl": [[台灣叫法, 大陸叫法]…]（只給地名用）}"""
    global _ALB_T2S
    if _ALB_T2S is None:
        ch, _, _, _ = alb_s2t()                       # 單字表是 str.maketrans 做的：鍵是字碼
        m = {}
        for s, t in ch.items():
            s = chr(s) if isinstance(s, int) else s
            if not isinstance(t, str) or len(s) != 1 or len(t) != 1 or s == t:
                continue
            try:
                s.encode("gb2312")                     # 大陸常用字優先（「線」給「线」不給「缐」）
                ok = True
            except UnicodeEncodeError:
                ok = False
            if t not in m or (ok and not m[t][1]):
                m[t] = (s, ok)
        m = {t: s for t, (s, _) in m.items()}
        m.update(zip(ALB_T2S_MORE[0::2], ALB_T2S_MORE[1::2]))
        ks = "".join(sorted(m))
        pl = sorted((x.split("|") for x in ALB_T2S_PLACE.split()), key=lambda x: -len(x[0]))   # 長的先換（「阿拉伯聯合大公國」比「阿拉伯」先）
        _ALB_T2S = json.dumps({"t": ks, "s": "".join(m[k] for k in ks), "fix": [list(x) for x in ALB_T2S_FIX], "pl": pl}, ensure_ascii=False).encode()
    return _ALB_T2S
ALB_SEED = ("web/seed.txt", "web/seed-rg.bin", "web/seed-bd.bin", "web/album.js")   # 相簿用的 LINE Seed TW（SIL OFL，常用字），切成小塊主機自己給（tools/seed_split.py 產生）


def alb_seed():
    """中文字型：回傳（每一塊的樣式、{網址: 那一塊}）。樣式裡寫了哪些字在哪一塊，瀏覽器只抓畫面上用得到的（以前兩個檔共 2.1 MB，第一次打開都在等它）"""
    fps = [os.path.join(HERE, x) for x in ALB_SEED]
    try:
        mt = tuple(os.stat(fp).st_mtime_ns for fp in fps)
        if ALB["seed"] and ALB["seed"][0] == mt:
            return ALB["seed"][1:]
        bs = []
        for fp in fps:
            with open(fp, "rb") as f:
                bs.append(f.read())
    except OSError:
        return b"", {}                                  # 檔案不見：用手機自己的字型，網頁照開
    v = hashlib.sha256(b"".join(bs[:3])).hexdigest()[:10]
    js = re.sub(r"(?m)(^|\s)//\s.*$|/\*(?s:.*?)\*/", "", bs[3].decode("utf-8", "replace"))
    ui = "".join(sorted(set(re.findall(r"[\u4e00-\u9fff]", js))))      # 介面用到的字：網頁開場後閒下來先載好（album.js 的 seedWarm）
    css, files, at = [f':root{{--seed-ui:"{ui}"}}'], {}, [0, 0]
    for i, rng in enumerate(bs[0].decode("ascii", "replace").split()):
        for k, (w, wt) in enumerate((("rg", "100 549"), ("bd", "550 900"))):
            n = int.from_bytes(bs[k + 1][at[k] + 8:at[k] + 12], "big")     # 每一塊開頭自己寫了長度
            files[f"/a/seed-{w}-{i}.woff2"] = bs[k + 1][at[k]:at[k] + n]
            at[k] += n
            css.append(f'@font-face{{font-family:"LINE Seed TW";font-weight:{wt};font-display:swap;src:url(/a/seed-{w}-{i}.woff2?v={v}) format("woff2");unicode-range:{rng}}}')
    ALB["seed"] = (mt, "\n".join(css).encode(), files)
    return ALB["seed"][1:]


def _alb_zip_dt(mt):
    """ZIP 只接受 1980～2107 年的時間，超出範圍會丟 ValueError 中斷整包下載"""
    try:
        t = time.localtime(mt)[:6]
    except (OSError, OverflowError, ValueError):
        return (1980, 1, 1, 0, 0, 0)
    return max((1980, 1, 1, 0, 0, 0), min((2107, 12, 31, 23, 59, 59), t))


def _alb_zip_name(used, name):
    """壓縮包內不重複的檔名（大小寫不敏感，避免 Windows／macOS 解壓覆蓋）"""
    key = name.casefold()
    if key not in used:
        used.add(key)
        return name
    stem, ext = os.path.splitext(name)
    k = 2
    while f"{stem} ({k}){ext}".casefold() in used:
        k += 1
    out = f"{stem} ({k}){ext}"
    used.add(out.casefold())
    return out


def alb_ban_left(h):
    """這個來源還要被暫停幾分鐘（0：沒被暫停）"""
    now, until = time.time(), 0
    with ALB_LOCK:
        for ip, _ in alb_srcs(h.client_ip()):
            u = ALB_BAN.get(ip, 0)
            if u and u <= now:
                ALB_BAN.pop(ip, None)
            elif u:
                until = max(until, u)
    return int((until - now) // 60) + 1 if until else 0


def alb_probe(h, key, hit=True):
    """有人試了不存在的相簿網址：同一個來源 10 分鐘試了 5 個不同的（或同一個入口打了 30 次）就暫停 30 分鐘、記一筆（會傳 Telegram）；主人、區網不算。
    hit：這次要不要算「打了幾次」（收回的相簿朋友頁還開著會一直問，只算打開、輸密碼這兩個入口）"""
    raw, now = h.client_ip(), time.time()
    if alb_safe(raw):
        return
    n_lim, win, ban = ALB_PROBE
    out = None
    with ALB_LOCK:
        for ip, mul in alb_srcs(raw):
            if ALB_BAN.get(ip, 0) > now:
                return
            seen = {k: t for k, t in (ALB_MISS.get(ip) or {}).items() if now - t < win}
            seen[str(key)[:80]] = now
            if len(seen) > 50 * mul:
                seen = dict(sorted(seen.items(), key=lambda x: x[1])[-50 * mul:])
            ALB_MISS[ip] = seen
            _alb_cap_dict(ALB_MISS, 5000, 1000)
            hits = [t for t in ALB_HITS.get(ip, []) if now - t < win][-ALB_PROBE_HITS * mul:]
            if hit:
                hits.append(now)
            ALB_HITS[ip] = hits
            _alb_cap_dict(ALB_HITS, 5000, 1000)
            if out is None and (len(seen) >= n_lim * mul or len(hits) >= ALB_PROBE_HITS * mul):
                out = (ip, len(seen), len(hits), mul)
        if not out:
            return
        ip = out[0]
        ALB_MISS.pop(ip, None)
        ALB_HITS.pop(ip, None)
        ALB_BAN[ip] = now + ban
        _alb_cap_dict(ALB_BAN, 5000, 1000)
    ip, ns, nh, mul = out
    many = f"{ns} 個不存在的相簿網址" if ns >= n_lim * mul else f"不存在的相簿網址 {nh} 次"
    COL.add_event("warn", f"相簿亂試：{ip} 10 分鐘內試了{many}，已封鎖 {ban // 60} 分鐘")


def alb_pw_wrong(a, safe, now):
    """記一次輸錯；整本 15 分鐘錯 30 次（不管從哪裡來）就先不收密碼、記一筆（會傳 Telegram）"""
    if safe:
        return
    n, win = ALB_PW_ALL
    with ALB_LOCK:
        for k in [k for k, v in ALB_PWALL.items() if v.get("until", 0) <= now and not [t for t in v.get("t", []) if now - t < win]]:
            ALB_PWALL.pop(k, None)                       # 過期的、刪掉的相簿不留著
        al = ALB_PWALL.setdefault(a["id"], {"t": [], "until": 0})
        al["t"] = [t for t in al["t"] if now - t < win][-n:] + [now]
        if len(al["t"]) < n or al.get("until", 0) > now:
            return
        al["until"], al["t"] = now + win, []
    COL.add_event("warn", f"相簿亂試：「{a.get('name') or '相簿'}」{win // 60} 分鐘內密碼錯了 {n} 次，先暫停輸入 {win // 60} 分鐘")


def alb_gone_exp(code):
    """過期但還沒清掉的相簿：回傳到期時間（收回的、從來沒有的都是 0）"""
    if not ALB_KEY_RE.fullmatch(str(code or "")):
        return 0
    alb_all()
    with ALB_LOCK:
        for a in list((ALB["d"] or {}).values()):
            if isinstance(a, dict) and a.get("exp") and hmac.compare_digest(str(a.get("code") or ""), code):
                return int(a["exp"]) if a["exp"] <= time.time() else 0
    return 0


# ───── 範例預覽：主人從後台開，看到的是假資料、所有功能全開；按愛心、留言只留在記憶體，不存檔 ─────
ALB_DEMO = {}                                                     # {這次預覽的代碼: {"a": 相簿, "t": 到期, "talk": {照片: {...}}, "gb": [...]}}
ALB_DEMO_USED = {}                                                # 用過的預覽連結（一個連結只能開一次）
ALB_DEMO_OPEN = 600                                               # 預覽連結幾秒內要打開
ALB_DEMO_H, ALB_DEMO_CMMAX = 2, 200                                                    # 打開後能看幾小時、一次預覽最多留幾則
ALB_DEMO_NM = ("小明", "阿美", "大雄", "小芸", "阿傑", "Mia")
ALB_DEMO_CM = ("好美！", "這張好有感覺", "下次也要一起去", "光線太漂亮了", "這是哪裡？", "哈哈哈", "想再去一次", "背景超讚")
ALB_DEMO_CAM = (   # 牌子、型號、鏡頭、變焦範圍、片幅換算、相片風格（假的，只是讓畫面有東西）
    ("SONY", "ILCE-7M4", "FE 24-70mm F2.8 GM II", (24, 70), 1, {"sl": "創意風格", "st": "標準", "is": "開", "af": "連續對焦", "sub": "人（眼）"}),
    ("Canon", "Canon EOS R6 Mark II", "RF24-105mm F4 L IS USM", (24, 105), 1, None),
    ("FUJIFILM", "X-T5", "XF16-55mmF2.8 R LM WR", (16, 55), 1.5, None),
    ("NIKON CORPORATION", "NIKON Z 8", "NIKKOR Z 24-120mm f/4 S", (24, 120), 1, {"sl": "優化校準", "st": "標準", "is": "開", "af": "連續對焦", "sub": "自動辨識"}),
    ("Apple", "iPhone 16 Pro", "iPhone 16 Pro back triple camera 6.765mm f/1.78", None, 3.5, None),
    ("Google", "Pixel 9 Pro", "Pixel 9 Pro back camera 6.9mm f/1.68", None, 3.6, None),
)
ALB_DEMO_TRIP = (   # 公開景點：名字、區、城市、國家、緯度、經度、時區、是不是機場
    ("桃園國際機場", "大園區", "桃園", "TW", 25.0777, 121.2328, "+08:00", 1),
    ("淺草寺", "台東區", "東京", "JP", 35.7148, 139.7967, "+09:00", 0),
    ("東京鐵塔", "港區", "東京", "JP", 35.6586, 139.7454, "+09:00", 0),
    ("河口湖", "", "富士河口湖", "JP", 35.5170, 138.7520, "+09:00", 0),
    ("清水寺", "東山區", "京都", "JP", 34.9949, 135.7850, "+09:00", 0),
    ("伏見稻荷大社", "伏見區", "京都", "JP", 34.9671, 135.7727, "+09:00", 0),
    ("大阪城", "中央區", "大阪", "JP", 34.6873, 135.5262, "+09:00", 0),
    ("台北101", "信義區", "台北", "TW", 25.0340, 121.5645, "+08:00", 0),
)


def alb_demo_r(seed, k):
    """固定的亂數（0～1）：同一本、同一張每次都一樣"""
    return int(hashlib.sha256(f"{seed}|{k}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def alb_demo_val(a, exp):
    exp = int(exp)
    return f"{exp}.{hmac.new((a['k'] + '|demo').encode(), (a['id'] + '|' + str(exp)).encode(), hashlib.sha256).hexdigest()[:32]}"


def alb_demo_link(a):
    """主人後台拿的預覽連結：十分鐘內打開、只能開一次"""
    return f"/a/{a['code']}/demo?t={alb_demo_val(a, time.time() + ALB_DEMO_OPEN)}"


def alb_demo_session(h, a):
    """這個瀏覽器是不是在看範例預覽；是就回這次預覽的資料（換密碼、改私人分享會換相簿鑰匙，打開的預覽跟著失效）"""
    ck, name = h.headers.get("Cookie") or "", f"vsdm_{a['id']}"
    if name + "=" not in ck:
        return None
    for part in ck.split(";"):
        k, _, v = part.strip().partition("=")
        if k == name and re.fullmatch(r"[0-9a-f]{32}", v):
            with ALB_LOCK:
                d = ALB_DEMO.get(v)
            if d and d["a"] == a["id"] and d["t"] > time.time() and alb_eq(d["kh"], alb_demo_kh(a)):
                return d
    return None


def alb_demo_kh(a):
    return hashlib.sha256((a["k"] + "|demo").encode()).hexdigest()


def alb_demo_open(h, a, code):
    """打開預覽連結：驗過就給這個瀏覽器能看的通行證和預覽代碼，轉回相簿；不佔裝置名額、不算瀏覽次數"""
    v = (urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).get("t") or [""])[0]
    exp, now = v.split(".")[0], time.time()
    ok = alb_exp_ok(exp) and int(exp) - now <= ALB_DEMO_OPEN + 5 and alb_eq(v, alb_demo_val(a, exp))
    with ALB_LOCK:
        for k in [k for k, t in ALB_DEMO_USED.items() if t < now]:
            ALB_DEMO_USED.pop(k, None)
        for k in [k for k, d in ALB_DEMO.items() if d["t"] < now]:
            ALB_DEMO.pop(k, None)
        if ok and v in ALB_DEMO_USED:
            ok = False
        if ok:
            ALB_DEMO_USED[v] = int(exp)
            sid = secrets.token_hex(16)
            ALB_DEMO[sid] = {"a": a["id"], "t": now + ALB_DEMO_H * 3600, "kh": alb_demo_kh(a), "tok": secrets.token_hex(16), "talk": {}}
            _alb_cap_dict(ALB_DEMO, 200, 50)
    if not ok:
        return h.send(403, "範例預覽的連結已經失效，請回相簿設定重新打開", "text/plain; charset=utf-8", cache=False) or True
    sec, age = ("; Secure" if h.https() else ""), ALB_DEMO_H * 3600
    ck = ("Set-Cookie", f"vsdm_{a['id']}={sid}; Path=/a/{code}/preview; Max-Age={age}; HttpOnly; SameSite=Strict" + sec)   # 只發預覽代碼：密碼、裝置代碼都不發（預覽結束就什麼都沒留）
    return h.send(302, "", cache=False, extra=[("Location", f"/a/{code}/preview"), ck]) or True


def alb_demo_tile_ok(z, x, y):
    """範例預覽的地圖圖塊：只給假行程附近（跟 alb_tile_ok 一樣的範圍）"""
    if z <= 4:
        return True
    n, rad = 1 << z, 10 if z < 14 else 4
    for st in ALB_DEMO_TRIP:
        tx = int((st[5] + 180) / 360 * n)
        ty = int((1 - math.log(math.tan(math.radians(st[4])) + 1 / math.cos(math.radians(st[4]))) / math.pi) / 2 * n)
        if abs(tx - x) <= rad and abs(ty - y) <= rad:
            return True
    return False


def alb_demo_talk_of(a, d, pid):
    """一張照片的愛心、表情、留言：固定的假資料，加上這次預覽自己按的"""
    seed, mine = a["id"] + pid, d["talk"].get(pid) or {}
    r = lambda k: alb_demo_r(seed, k)
    base = 0 if r("lk0") < .25 else int(r("lk") * 24) + 1
    lk = base + (1 if mine.get("l") else 0)
    nms = [ALB_DEMO_NM[int(r(f"n{i}") * len(ALB_DEMO_NM))] for i in range(min(base, 6))]
    rx = {e: int(r("rx" + e) * 6) for e in ALB_RX if r("rx?" + e) < .4}
    rx = {e: n for e, n in rx.items() if n}
    if mine.get("r"):
        rx[mine["r"]] = rx.get(mine["r"], 0) + 1
    t0 = 1775000000
    cm = [{"id": f"d{pid[:4]}{i}", "n": ALB_DEMO_NM[int(r(f"cn{i}") * len(ALB_DEMO_NM))], "s": ALB_DEMO_CM[int(r(f"cs{i}") * len(ALB_DEMO_CM))],
           "t": t0 + int(r(f"ct{i}") * 86400 * 20), "me": False} for i in range(int(r("cm") * 4) if r("cm0") < .5 else 0)]
    if len(cm) > 1 and r("re") < .5:
        cm[1]["r"] = cm[0]["id"]
    cm += [{**c, "me": True} for c in mine.get("c") or []]
    return {"lk": lk, "me": bool(mine.get("l")), "rx": rx, "mr": mine.get("r") or "", "lkn": list(dict.fromkeys(nms))[:6], "cm": cm}


def alb_demo_talk(a, d, q):
    """範例預覽裡按愛心、表情、留言、刪留言：照常檢查，只記在這次預覽裡"""
    pid = str(q.get("i") or "")
    gb = pid == ALB_GB
    if not gb and pid not in (alb_index(a, scan=False).get("order") or []):
        return 404, {"ok": False, "message": "找不到這張"}
    with ALB_LOCK:
        t = d["talk"].setdefault(pid, {"l": False, "r": "", "c": []})
        if q.get("rx") is not None and not gb:
            e = str(q["rx"])
            t["r"] = e if e in ALB_RX and t["r"] != e else ""
        elif q.get("like") is not None and not gb:
            t["l"] = bool(q["like"])
        elif q.get("del"):
            t["c"] = [c for c in t["c"] if c["id"] != q["del"]]
        else:
            txt, name = alb_clean_txt(q.get("s"), ALB_TALK_MAX[0]), alb_clean_txt(q.get("n"), ALB_TALK_MAX[1])
            if not txt:
                return 400, {"ok": False, "message": "請先輸入留言內容"}
            if not name:
                return 400, {"ok": False, "message": "請先輸入你的名字"}
            if alb_has_link(txt) or alb_has_link(name):
                return 400, {"ok": False, "message": "留言不能包含連結"}
            if alb_has_code(txt) or alb_has_code(name):
                return 400, {"ok": False, "message": "留言只能包含文字和表情符號"}
            if sum(len(x.get("c") or []) for x in d["talk"].values()) >= ALB_DEMO_CMMAX:
                return 429, {"ok": False, "message": "範例預覽的留言夠多了"}
            c = {"id": secrets.token_hex(4), "n": name, "s": txt, "t": int(time.time())}
            re_ = str(q.get("re") or "")
            if re_ and not gb and any(x["id"] == re_ for x in alb_demo_talk_of(a, d, pid)["cm"]):   # 回覆只接受有的留言（跟真的一樣）
                c["r"] = re_
            t["c"] = (t["c"] + [c])[-20:]
    if gb:
        return 200, {"ok": True, "cm": alb_demo_gb(a, d)}
    return 200, {"ok": True, **alb_demo_talk_of(a, d, pid)}


def alb_demo_gb(a, d):
    """留言簿：幾則假的，加上這次預覽自己留的"""
    out = [{"id": f"dg{i}", "n": ALB_DEMO_NM[i % len(ALB_DEMO_NM)], "s": ALB_DEMO_CM[(i * 3) % len(ALB_DEMO_CM)], "t": 1775000000 + i * 7200, "me": False} for i in range(3)]
    return out + [{**c, "me": True} for c in ((d["talk"].get(ALB_GB) or {}).get("c") or [])]


def alb_demo_manifest(a, th, d):
    """範例預覽的清單：照片照舊，相機資料、地點、天氣、愛心留言、朋友分頁全部換成假的，能開的設定全開"""
    res = alb_manifest({**a, "loc": False}, th)        # 真的定位、地名、天氣都不用（也不叫背景去查）
    ph = [it for it in res["photos"] if not it.get("o")]
    n, seed = max(1, len(ph)), a["id"]
    days, wx, places = min(6, n), {}, {}
    start = date(2026, 4, 3)
    for k, it in enumerate(ph):
        r = lambda q: alb_demo_r(seed + it["i"], q)
        day = k * days // n
        stop = ALB_DEMO_TRIP[0] if k == 0 else ALB_DEMO_TRIP[-1] if k == n - 1 and n > 2 else ALB_DEMO_TRIP[1 + int(day * (len(ALB_DEMO_TRIP) - 2) / days + r("st") * 1.5) % (len(ALB_DEMO_TRIP) - 2)]
        nm, area, city, cc, lat, lon, oz, ap = stop
        dd = start + timedelta(days=day)
        sec = 8 * 3600 + int((k - day * n / days) / max(1, n / days) * 12 * 3600) + int(r("s") * 600)
        dt = f"{dd:%Y:%m:%d} {sec // 3600 % 24:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}"
        x = dict(it["x"])
        if "vd" in it:                                 # 影片：只換時間、時區
            x.update(dt=dt, oz=oz)
        else:
            mk, md, ln, zr, crop, ms = ALB_DEMO_CAM[int(r("cam") * len(ALB_DEMO_CAM))]
            fl = round(zr[0] + (zr[1] - zr[0]) * r("fl")) if zr else round(6.8 * (1 + r("fl") * 2), 1)
            x = {"mk": mk, "md": md, "ln": ln, "dt": dt, "oz": oz, "et": [1, (30, 60, 125, 250, 500, 1000, 2000)[int(r("et") * 7)]],
                 "f": (1.8, 2.8, 4, 5.6, 8, 11)[int(r("f") * 6)] if zr else 1.8, "fl": fl, "ev": round(int(r("ev") * 7) / 3 - 1, 1),
                 "iso": (100, 200, 400, 800, 1600, 3200)[int(r("iso") * 6)], "f35": round(fl * crop), "fla": 16, "wb": 0, "mm": 5, "ep": 3, "em": 0, "sc": 0}
            if zr:
                x["zr"] = list(zr)
            if ms:
                x["ms"] = dict(ms)
            if r("af") < .6:
                x["afp"] = [round(.3 + r("ax") * .4, 4), round(.3 + r("ay") * .4, 4), .06]
            if r("fc") < .3:
                x["fcs"] = [[round(.25 + r("fx") * .4, 4), round(.2 + r("fy") * .3, 4), .12, .16]]
            for kk in ("cs", "dtc"):
                x.pop(kk, None)
        it["x"] = x
        it["g"] = [round(lat + (r("la") - .5) * .01, 6), round(lon + (r("lo") - .5) * .01, 6), None, None]
        it["p"] = {"n": nm, "a": area, "c": city, "cc": cc, **({"ap": 1} if ap else {})}
        places[city] = places.get(city, 0) + 1
        wx.setdefault(f"{dd:%Y%m%d}", [(0, 1, 2, 3, 61, 80, 71)[int(r("wx") * 7)], 14 + int(r("hi") * 12), 6 + int(r("lo") * 7)])
        it.update(alb_demo_talk_of(a, d, it["i"]))
        for kk in ("u", "ub", "um"):
            it.pop(kk, None)
        if k % 5 == 3:                                 # 每五張一張算朋友放的：朋友分頁、誰放的
            who = ALB_DEMO_NM[(k // 5) % len(ALB_DEMO_NM)]
            it["u"], it["ub"] = who, who
            if k == 3:
                it["um"] = 1                           # 這支手機放的：可以試刪除
    for it in res["photos"]:
        if it.get("o"):                                # 其他圖片：愛心留言也換成假的
            it.update(alb_demo_talk_of(a, d, it["i"]))
            for kk in ("u", "ub", "um"):
                it.pop(kk, None)
    res.update(demo=True, talk=True, loc=True, dl=1 if a.get("private") else 2, up=max(ALB_UPS), wx=wx, gb=alb_demo_gb(a, d),
               places=[c for c, _ in sorted(places.items(), key=lambda x: -x[1])][:6], mc=alb_map_cities([it["g"] for it in ph]), intro=res.get("intro") or "範例預覽：資料都是假的，按了也不會存")
    res.pop("wmo", None)
    return res


def alb_http(h, method):
    """/a/十碼 開頭的網址；回傳 True 表示處理好了"""
    path = urllib.parse.urlsplit(h.path).path
    if path.startswith("/a/seed-") and method == "GET":         # 中文字型的一塊
        b = alb_seed()[1].get(path)
        return (h.send(200, b, "font/woff2", cache=30 * 86400) if b else h.send(404, '{"error":"找不到"}')) or True
    if path == "/a/album.css" and method == "GET":
        b, _ = alb_asset("web/album.css")
        return (h.send(200, b, "text/css; charset=utf-8", cache=30 * 86400, etag=True) if b else h.send(404, '{"error":"找不到"}')) or True
    if path == "/a/album.js" and method == "GET":
        b, _ = alb_asset("web/album.js")
        return (h.send(200, b, "text/javascript; charset=utf-8", cache=30 * 86400, etag=True) if b else h.send(404, '{"error":"找不到"}')) or True
    if path == "/a/sw.js" and method == "GET":         # 在看的人的瀏覽器裡解開加密的照片
        b, _ = alb_asset("web/album-sw.js")
        return (h.send(200, b, "text/javascript; charset=utf-8", etag=True) if b else h.send(404, '{"error":"找不到"}')) or True
    if path in ALB_LANGS and method == "GET":          # 相簿的其他語言（web/i18n/album-<語言>.json，原文是繁體中文）
        b, _ = alb_asset(ALB_LANGS[path])
        return (h.send(200, b, "application/json; charset=utf-8", etag=True) if b else h.send(404, '{"error":"找不到"}')) or True
    if path == "/a/i18n/zh-Hans-t2s.json" and method == "GET":   # 簡體中文：使用者寫的字（地名、留言）在瀏覽器裡轉簡體
        return h.send(200, alb_t2s_json(), "application/json; charset=utf-8", etag=True) or True
    if path in ALB_ICONS and method == "GET":
        b, ct = ALB_ICONS[path]
        return h.send(200, b, ct, cache=True) or True
    m = re.fullmatch(r"/a/([A-Za-z0-9]{10})(/.*)?", path)
    if not m:                                           # 網址不對（少打、多打、亂打）：記一筆，網頁照樣給，朋友看到「連結不正確」
        alb_probe(h, path)
        if method == "GET" and "." not in path.rsplit("/", 1)[-1]:
            return h.send(404, alb_page(h), "text/html; charset=utf-8", csp=ALB_CSP) or True
        return h.send(404, '{"error":"找不到"}') or True
    code, rest = m[1], m[2] or ""
    preview = rest == "/preview" or rest.startswith("/preview/")
    if preview:
        rest = rest[len("/preview"):]
    left = alb_ban_left(h) if rest else 0                # 被暫停：網頁照樣給，裡面的資料、密碼都不給
    if left:
        return h.send(429, json.dumps({"ok": False, "block": left, "message": f"嘗試太多亂輸的網址，請 {left} 分鐘後再試"}, ensure_ascii=False), cache=False) or True
    if rest == "" and method == "GET":
        return h.send(200, alb_page(h, code), "text/html; charset=utf-8", csp=ALB_CSP, etag=True) or True
    if method == "POST":
        sfs = (h.headers.get("Sec-Fetch-Site") or "").lower()
        orig = (h.headers.get("Origin") or "").strip()
        host = (h.headers.get("Host") or "").strip()
        if sfs in ("cross-site", "same-site") or (orig and host and urllib.parse.urlsplit(orig).netloc.lower() != host.lower()):
            return h.send(403, '{"ok":false,"message":"只能從相簿頁面送出"}') or True   # 別的網站假冒朋友送東西（通行證已經是 SameSite=Strict，這裡再擋一層）
    with ALB_LOCK:
        a = dict(alb_find(code) or {})
    if not a:
        exp = alb_gone_exp(code)
        if not exp:
            alb_probe(h, code, rest in ("", "/open"))
        time.sleep(1)
        return h.send(404, json.dumps({"ok": False, "gone": True, **({"exp": exp} if exp else {})}), cache=False) or True
    if not preview and rest == "/demo" and method == "GET":            # 主人從後台開的範例預覽
        return alb_demo_open(h, a, code)
    if preview:
        dm = alb_demo_session(h, a)
        if not dm:
            sec = "; Secure" if h.https() else ""
            clear = ("Set-Cookie", f"vsdm_{a['id']}=; Path=/a/{code}/preview; Max-Age=0; HttpOnly; SameSite=Strict" + sec)
            return h.send(403, '{"ok":false,"demo":true}', cache=False, extra=[clear]) or True
        if rest == "/open":
            return h.send(404, '{"error":"找不到"}') or True
        # 預覽權限由 cookie 驗證；每次載入另有獨立互動資料，不與同瀏覽器的其他分頁共用。
        page = h.headers.get("X-Preview-Page")
        if page is not None and rest in ("/m", "/talk", "/reset"):
            if not re.fullmatch(r"[0-9a-f]{32}", page):
                return h.send(400, '{"ok":false}', cache=False) or True
            with ALB_LOCK:
                pages = dm.setdefault("pages", {})
                if rest == "/reset" and method == "POST":
                    pages.pop(page, None)
                elif rest == "/m" and method == "GET":
                    pages.setdefault(page, {})
                    _alb_cap_dict(pages, 16, 1)  # 瀏覽器被強制關閉時可能收不到清理請求
                talk = pages.get(page)
            if rest == "/reset" and method == "POST":
                return h.send(200, '{"ok":true}', cache=False) or True
            if talk is None:
                return h.send(409, '{"ok":false,"message":"請重新載入範例預覽"}', cache=False) or True
            dm = {**dm, "talk": talk}
        a["_demo"] = dm   # 只在這次請求的相簿副本保留預覽身分，過期不能退回正式寫入
        a = {**a, "dl": 1 if a.get("private") else 2, "talk": True, "up": max(ALB_UPS)}
    if rest == "/open" and method == "POST":
        raw_ip, now = h.client_ip(), time.time()
        safe, srcs = alb_safe(raw_ip), alb_srcs(raw_ip)
        keys = [((a["id"], ip), mul) for ip, mul in srcs]
        tok = alb_dev_tok(h, a)
        known = bool(tok) and alb_dev_hash(tok) in (a.get("devs") or {})   # 這台以前打開過（代碼是隨機的，外人猜不到）
        if known:                                         # 每支手機也算次數：代碼被複製到很多台，加起來也只有 5 次
            keys.append(((a["id"], "dev", alb_dev_hash(tok)), 1))

        def too_many():
            al = ALB_PWALL.get(a["id"]) or {}
            if not (safe or known) and al.get("until", 0) > now:   # 這本被亂猜太多次：新來的先不收密碼
                return int(al["until"] - now) // 60 + 1
            for key, mul in keys:
                tries = [t for t in ALB_FAILS.get(key, []) if now - t < ALB_PW_TRY[1]]
                ALB_FAILS[key] = tries
                if len(tries) >= ALB_PW_TRY[0] * mul:
                    return int(ALB_PW_TRY[1] - (now - tries[0])) // 60 + 1
            return 0

        with ALB_LOCK:
            left = too_many()
        if left:
            return h.send(429, json.dumps({"ok": False, "message": f"嘗試太多次，請 {left} 分鐘後再試"}, ensure_ascii=False)) or True
        raw = h.read_body(1024)                          # 先收完內容再排隊算密碼：慢慢送的連線佔不到算密碼的位子
        if raw is None:
            return h.send(400, '{"ok":false,"message":"請求格式不對"}') or True
        pw = h.jbody(raw).get("pw")
        if not ALB_PW_SEM.acquire(blocking=False):
            return h.send(429, json.dumps({"ok": False, "message": "有點忙，請幾秒後再試"}, ensure_ascii=False)) or True
        try:
            with ALB_LOCK:
                left = too_many()                        # 排隊時別人可能已經錯滿了：再看一次
                if not left:
                    for key, _ in keys:                  # 先記一次再驗證：同一瞬間一起送也繞不過上限
                        ALB_FAILS[key].append(now)
                    if len(ALB_FAILS) > 5000:            # 只清過期的；還在時間內的不能被洗掉（亂猜的人灌滿也刪不到自己的紀錄）
                        for k in [k for k, v in ALB_FAILS.items() if not v or now - v[-1] >= max(ALB_PW_TRY[1], 3600)]:
                            ALB_FAILS.pop(k, None)
                        _alb_cap_dict(ALB_FAILS, 50000, 5000)
            ok = not left and alb_pw_ok(a, pw)
        finally:
            ALB_PW_SEM.release()
        if left:
            return h.send(429, json.dumps({"ok": False, "message": f"嘗試太多次，請 {left} 分鐘後再試"}, ensure_ascii=False)) or True
        if not ok:
            alb_pw_wrong(a, safe, now)
            time.sleep(1)
            return h.send(401, json.dumps({"ok": False, "message": "密碼錯誤"}, ensure_ascii=False)) or True
        with ALB_LOCK:
            ALB_FAILS.pop(keys[0][0], None)               # 只清自己這段；同一段 /48 別人錯的不因此歸零，只拿掉剛才這一次
            for key, _ in keys[1:]:
                if now in ALB_FAILS.get(key, []):
                    ALB_FAILS[key].remove(now)
        exp = now + ALB_COOKIE_H * 3600
        if a.get("exp"):
            exp = min(exp, a["exp"])
        ck = (f"{alb_cookie_name(a)}={alb_cookie_val(a, exp)}; Path=/a/{code}; Max-Age={int(exp - now)}; HttpOnly; SameSite=Strict"
              + ("; Secure" if h.https() else ""))
        return h.send(200, '{"ok":true}', cache=False, extra=[("Set-Cookie", ck)]) or True
    if rest == "/talk" and method == "POST" and (dm := a.get("_demo")):   # 範例預覽：只記在這次預覽裡
        raw = h.read_body(4096)
        if raw is None:
            return h.send(400, '{"ok":false,"message":"請求格式不對"}') or True
        code2, out = alb_demo_talk(a, dm, h.jbody(raw))
        return h.send(code2, json.dumps(out, ensure_ascii=False), cache=False) or True
    if rest in ("/up", "/di", "/snap", "/req") and method == "POST" and a.get("_demo"):   # 範例預覽：上傳、截圖鎖、設備資料都不存
        rm = rest == "/up" and (h.headers.get("Content-Type") or "").startswith("application/json")   # 朋友刪掉自己放的
        return h.send(403 if rest == "/up" else 200, json.dumps({"ok": rest != "/up", "lock": False, "message": "範例預覽不會真的刪除" if rm else "範例預覽不會真的上傳"}, ensure_ascii=False), cache=False) or True
    if rest == "/talk" and method == "POST":          # 朋友按愛心、留言
        if not a.get("talk", True):
            return h.send(403, '{"ok":false}') or True
        ok, why, _ = alb_dev_check(h, a, False)
        tok = alb_dev_tok(h, a)
        if not (alb_cookie_ok(h, a) and ok and tok and alb_dev_hash(tok) in (a.get("devs") or {})):   # 自己編的裝置代碼不算（不能換代碼重複按、洗留言）
            return h.send(403, json.dumps({"ok": False, "message": "連線已過期，請重新開啟相簿再試一次"}, ensure_ascii=False)) or True
        raw = h.read_body(4096)
        if raw is None:
            return h.send(400, '{"ok":false,"message":"請求格式不對"}') or True
        code2, out = alb_talk_post(a, alb_dev_hash(tok), h.jbody(raw))
        return h.send(code2, json.dumps(out, ensure_ascii=False), cache=False) or True
    if rest == "/req" and method == "POST":            # 名額滿了：請主人放行這台
        tok = alb_dev_tok(h, a)
        if not (tok and alb_cookie_ok(h, a)):
            return h.send(403, json.dumps({"ok": False, "message": "連線已過期，請重新開啟相簿再試一次"}, ensure_ascii=False), cache=False) or True
        ip, now = h.client_ip(), time.time()
        with ALB_LOCK:                                   # 同一個來源一小時最多請求 5 次（換很多裝置代碼洗通知也擋得住）
            key = ("req", ip)
            hits = [t for t in ALB_FAILS.get(key, []) if now - t < 3600]
            if len(hits) >= 5:
                ALB_FAILS[key] = hits
                return h.send(429, json.dumps({"ok": False, "message": "申請次數過多，請稍後再試"}, ensure_ascii=False), cache=False) or True
            ALB_FAILS[key] = hits + [now]
            _alb_cap_dict(ALB_FAILS, 5000, 1000)
        raw = h.read_body(1024)
        if raw is None:
            return h.send(400, '{"ok":false}', cache=False) or True
        code2, out = alb_req_post(h, a, alb_dev_hash(tok), h.jbody(raw))
        return h.send(code2, json.dumps(out, ensure_ascii=False), cache=False) or True
    if rest == "/di" and method == "POST":             # 這台是什麼設備（型號、系統、瀏覽器、螢幕）
        tok = alb_dev_tok(h, a)
        ok, _, _ = alb_dev_check(h, a, False)
        if not (tok and alb_cookie_ok(h, a) and ok):
            return h.send(403, '{"ok":false}', cache=False) or True
        raw = h.read_body(1024)
        if raw is None:
            return h.send(400, '{"ok":false}', cache=False) or True
        ok = alb_dev_info(a, alb_dev_hash(tok), h.jbody(raw))
        return h.send(200 if ok else 400, json.dumps({"ok": ok}), cache=False) or True
    if rest == "/snap" and method == "POST":           # 朋友按了截圖鍵：主人開了「截圖就鎖住」就鎖住這支手機
        tok = alb_dev_tok(h, a)
        if not (a.get("snap") and tok and alb_cookie_ok(h, a)):
            return h.send(200, '{"ok":true,"lock":false}', cache=False) or True
        locked = alb_snap_lock(a, alb_dev_hash(tok))
        return h.send(200 if locked else 403, json.dumps({"ok": locked, "lock": locked}), cache=False) or True
    if rest == "/up" and method == "POST":             # 朋友上傳照片、影片；或刪掉自己放的
        if (h.headers.get("Content-Type") or "").startswith("application/json"):
            code2, out = alb_up_del(h, a)
        else:
            code2, out = alb_upload(h, a, code)
        return h.send(code2, json.dumps(out, ensure_ascii=False), cache=False) or True
    if method != "GET":
        return h.send(404, '{"error":"找不到"}') or True
    own = bool(re.fullmatch(r"/i/[0-9a-f]{12}/[sl]", rest)) and alb_own_ok(h, a)   # 主人挑照片：只給小圖、大圖
    if not own and not alb_cookie_ok(h, a):
        return h.send(401, json.dumps({"ok": False, "pw": True, **({"pv": True} if a.get("private") else {})}), cache=False) or True   # pv：門口寫「私人相簿」
    if not own:
        if a.get("private") and rest in ("/m", "/access", "/k") and not (ALB_E and _seal_lib()):
            return h.send(503, '{"error":"照片加密暫時無法使用"}') or True
        if a.get("private") and a.get("wm") and not alb_wm_bake(a):
            return h.send(503, '{"error":"暫時無法加上浮水印"}') or True
        if a.get("private") and rest == "/m" and urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).get("pl") == ["1"]:
            return h.send(403, '{"browser":true}') or True
        ok, why, new = alb_dev_check(h, a, rest == "/m")
        sec = "; Secure" if h.https() else ""
        if not ok:
            out, extra = {"ok": False, why: True}, []
            if why == "full" and rest == "/m":                 # 名額滿了：給這台代碼（才能請求放行），告訴它請求到哪了
                tok = new or alb_dev_tok(h, a)
                if tok:
                    out["req"] = alb_req_state(a, alb_dev_hash(tok))
                if new:
                    extra = [("Set-Cookie", f"vsad_{a['id']}={new}; Path=/a/{code}; Max-Age={400 * 86400}; HttpOnly; SameSite=Strict" + sec)]
            return h.send(403, json.dumps(out), cache=False, extra=extra) or True
        if rest == "/m":
            extra = [("Set-Cookie", f"vsad_{a['id']}={new}; Path=/a/{code}; Max-Age={400 * 86400}; HttpOnly; SameSite=Strict" + sec)] if new else []
            th = alb_dev_hash(new or alb_dev_tok(h, a))
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query)
            plain = alb_plain_cookie(a)
            cookie_path = f"/a/{code}" + ("/preview" if preview else "")
            if not a.get("private") and (qs.get("pl") or [""])[0] == "1" and alb_webview(h):
                extra.append(("Set-Cookie", f"{plain}={alb_pl_val(a, th)}; Path={cookie_path}; Max-Age={400 * 86400}; HttpOnly; SameSite=Strict" + sec))
            elif f"{plain}=" in (h.headers.get("Cookie") or ""):
                extra.append(("Set-Cookie", f"{plain}=; Path={cookie_path}; Max-Age=0; HttpOnly; SameSite=Strict" + sec))
            dm = a.get("_demo")
            body = json.dumps(alb_demo_manifest(a, th, dm) if dm else alb_manifest(a, th), ensure_ascii=False, separators=(",", ":"))
            tag = f'"{page_tag(body.encode())}"'           # 朋友那頁定時問：沒變只回「沒變」，不再傳整份（省朋友手機的電和流量）
            same = tag in [t.strip() for t in (h.headers.get("If-None-Match") or "").split(",")]
            return h.send(304 if same else 200, "" if same else body, extra=[*extra, ("ETag", tag)]) or True
        if rest == "/access":                        # 只驗通行證、設備與期限，已開啟的相簿定期查，不需要重建清單
            return h.send(200, json.dumps({"access": a.get("access_rev", "")})) or True
    if rest == "/k" and not own:                       # 這支手機解開照片的鑰匙（album-sw.js 來拿）
        sfs = (h.headers.get("Sec-Fetch-Site") or "").lower()
        sfd = (h.headers.get("Sec-Fetch-Dest") or "").lower()
        sfm = (h.headers.get("Sec-Fetch-Mode") or "").lower()
        if (sfs and sfs != "same-origin") or sfd == "document" or sfm == "navigate":
            return h.send(403, '{"error":"不能直接存取"}', cache=False) or True
        th, ep = alb_th(h, a), alb_key_ep()
        return h.send(200, json.dumps({"k": base64.b64encode(alb_ekey(a, th, ep)).decode(), "id": alb_kid(th, ep)}), cache=False) or True
    if rest == "/music":                               # 幻燈片的背景音樂（資料夾裡的那首歌）
        if not own and not alb_media_ok(h, a):
            return h.send(403, '{"error":"只能在相簿頁面播放"}', cache=False) or True
        mu = alb_index(a, scan=False).get("mu")
        p = alb_path(a["dir"])
        if not (mu and p):
            return h.send(404, '{"error":"找不到"}') or True
        try:
            with alb_open_under(p, mu["n"]) as mf:
                st = os.fstat(mf.fileno())
        except OSError:
            return h.send(404, '{"error":"找不到"}') or True
        ext = os.path.splitext(mu["n"])[1].lower()
        ct = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".ogg": "audio/ogg", ".opus": "audio/ogg",
              ".flac": "audio/flac", ".wav": "audio/wav"}.get(ext, "application/octet-stream")
        return alb_send_part(h, st.st_size, lambda s0, e0: alb_file_read(p, mu["n"], s0, e0), ct)
    m = re.fullmatch(r"/t/(?:(d)/)?(?:(r)/)?(\d{1,2})/(\d{1,6})/(\d{1,6})", rest)
    if m:                                              # 地圖底圖與透明地名層：主機幫忙拿 Esri 灰階／深色圖塊（免金鑰，朋友不用連外面）
        dark, ref = bool(m[1]), bool(m[2])
        z, x, y = int(m[3]), int(m[4]), int(m[5])
        dm = a.get("_demo")
        if a.get("private") or not (alb_demo_tile_ok(z, x, y) if dm else a["loc"] and alb_tile_ok(a, z, x, y)):   # 私人分享不拿外面的地圖；範例預覽只給假行程附近
            return h.send(404, '{"error":"找不到"}') or True
        b = alb_tile(z, x, y, dark=dark, ref=ref)
        if not b:
            if ref:
                b = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
            else:
                return h.send(404, '{"error":"找不到"}') or True
        h.send_response(200)
        h.send_header("Content-Type", "image/jpeg" if b.startswith(b"\xff\xd8\xff") else "image/png")
        h.send_header("Content-Length", str(len(b)))
        h.send_header("Cache-Control", "no-store")
        _alb_sec_headers(h)
        h.end_headers()
        try:
            h.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError, OSError):
            h.close_connection = True
        return True
    m = re.fullmatch(r"/i/([0-9a-f]{12})/([slqovmaxdyrn])", rest)
    if m:
        pid, kind = m[1], m[2]
        idx = alb_index(a, scan=False)
        meta = (idx.get("ph") or {}).get(pid)
        order_set = set(idx.get("order") or [])
        if not meta or (pid not in order_set and not own) or (pid in alb_hid(a) and not own):
            return h.send(404, '{"error":"找不到"}') or True
        if kind == "a":                                # 會動的 WebP：原本的動畫（拿掉 EXIF、XMP；有浮水印時不給無浮水印原檔）
            p = alb_path(a["dir"])
            if (meta.get("anim") != 2 or a.get("private") or a.get("wm") or not p
                    or meta.get("sz", 0) > 64 << 20):
                return h.send(404, '{"error":"找不到"}') or True
            try:
                b = alb_webp_clean(p, meta["n"])
            except OSError:
                return h.send(404, '{"error":"找不到"}') or True
            return alb_img_out(h, a, b, "image/webp", own) if b else h.send(404, '{"error":"找不到"}') or True
        dlm = alb_dl(a)
        if kind == "o" and not dlm:                    # 不給下載的相簿一律擋掉 /o（防止命中下方壓縮圖／RAW 分支）
            return h.send(403, '{"error":"不能下載"}') or True
        vk = (kind if kind in ("v", "r") else "") if meta.get("vid") else (kind if kind in ("m", "n") else "") if meta.get("lv") else ""
        if vk in ("r", "n") and not alb_raw_ok(a):     # 沒開放下載原圖：不給原檔
            return h.send(404, '{"error":"找不到"}') or True
        if kind == "o" and meta.get("vid") and (dlm == 1 or not a["loc"] or alb_up_who(meta["n"])):   # 影片給拿掉定位的那份：只給壓縮圖的給轉過的，可以下載原檔的給原檔
            vk = "v"
        if vk or kind in ("v", "m", "r", "n"):
            if kind != "o" and not own and not alb_media_ok(h, a):
                return h.send(403, '{"error":"只能在相簿頁面播放"}', cache=False) or True
            ck = alb_ckey(a, pid, meta)
            info = alb_vinfo(ck, vk) if vk else None
            if not info:
                wait = (vk in ("v", "m") and meta.get("vbad", 0) < ALB_VV) or (vk in ("r", "n") and meta.get("rbad", 0) < ALB_RV)
                if wait and vk in ("v", "m"):             # 這台手機播不了原檔（或要下載轉過的）：現在才轉
                    with ALB_LOCK:
                        ALB["vwant"].add((a["id"], pid, vk))
                    alb_kick(a["id"])
                return h.send(202 if wait else 404, json.dumps({"ok": False, "wait": True}), cache=False) or True
            extra = [("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(os.path.splitext(os.path.basename(meta["n"]))[0] + ".mp4"))] if kind == "o" else []
            return alb_send_part(h, info["sz"], lambda s0, e0: alb_vread(ck, vk, s0, e0), "video/mp4", extra)
        strip_loc = not a["loc"] or bool(alb_up_who(meta["n"]))
        if kind == "o" and (dlm == 1 or strip_loc):    # 只能送重新編碼的圖片，不以未清理的原檔做備援
            b, _ = alb_get(a, pid, "l", meta=meta)
            if not b:
                return h.send(404, '{"error":"找不到"}') or True
            ct = alb_img_ct(b)
            fn = os.path.splitext(os.path.basename(meta["n"]))[0] + (".webp" if ct == "image/webp" else ".jpg")
            return h.send(200, b, ct, extra=[("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(fn))]) or True
        if kind == "o" or meta.get("bad"):            # 原圖（下載；或做不出小圖時直接看）
            if not own and kind != "o" and (not alb_raw_ok(a) or strip_loc):
                return h.send(403, '{"error":"不能下載"}') or True
            p = alb_path(a["dir"])
            if not p:
                return h.send(404, '{"error":"找不到"}') or True
            try:
                f = alb_open_under(p, meta["n"])
                st = os.fstat(f.fileno())
            except OSError:
                return h.send(404, '{"error":"找不到"}') or True
            with f:
                ext = os.path.splitext(meta["n"])[1].lower()
                if kind != "o" and not own and (st.st_size > 64 << 20 or ext not in ALB_SHOW):
                    return h.send(404, '{"error":"找不到"}') or True
                ct = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif",
                      ".heic": "image/heic", ".heif": "image/heif", ".avif": "image/avif", ".mp4": "video/mp4", ".m4v": "video/mp4",
                      ".mov": "video/quicktime", ".webm": "video/webm"}.get(ext, "application/octet-stream")
                priv = [] if own or meta.get("vid") else pic_priv_spans(f)   # 給朋友的原檔：相機序號、擁有者姓名蓋掉（長度不變；影片不掃）
                if kind != "o" and not own:
                    try:
                        b = f.read((64 << 20) + 1)
                    except OSError:
                        return h.send(404, '{"error":"找不到"}') or True
                    if len(b) > 64 << 20:
                        return h.send(404, '{"error":"找不到"}') or True
                    return alb_img_out(h, a, pic_priv_patch(b, 0, priv), ct)
                h.send_response(200)
                h.send_header("Content-Type", ct)
                h.send_header("Content-Length", str(st.st_size))
                h.send_header("Cache-Control", "no-store")
                _alb_sec_headers(h, csp="sandbox")
                if kind == "o":
                    h.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(os.path.basename(meta["n"])))
                h.end_headers()
                try:
                    pic_priv_copy(f, h.wfile, priv)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    h.close_connection = True
            return True
        sdr = kind in ("d", "y")                       # d／y：大圖 l／清晰版 x 不帶增益圖（安卓沒開 HDR 時用）
        size = {"d": "l", "y": "x"}.get(kind, kind)
        if size == "x" and a.get("private") and not own:
            size = "l"
        try:
            b, _ = alb_get(a, pid, size, meta=meta, quick=True)
        except AlbBusy:                                # 主機還在做別張：叫瀏覽器等一下再來（網頁會留著柔光，做好自己補上）
            return h.send(503, '{"error":"還在做"}', extra=[("Retry-After", "5")]) or True
        if not b:
            return h.send(404, '{"error":"找不到"}') or True
        gain = None
        if kind in ("l", "x") and meta.get("hdr") and not meta.get("vid"):
            gain = alb_has_gain(b)
        # 僅全螢幕要求含增益圖的版本。避免把只有 SDR 底圖的快取當成 HDR 成功回傳。
        if kind in ("l", "x") and not gain and urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).get("gain") == ["1"]:
            return h.send(422, '{"error":"沒有 HDR 增益圖"}') or True
        out_b = pic_sdr(b) if sdr else b
        return alb_img_out(h, a, out_b, alb_img_ct(out_b), own=own)
    if rest == "/zip":                                 # 全部打包（不壓縮，邊讀邊送；只給壓縮圖的打包大圖）
        dlm = alb_dl(a)
        if not dlm:
            return h.send(403, '{"error":"不能下載"}') or True
        idx = alb_index(a, scan=False)
        p = alb_path(a["dir"])
        if not p:
            return h.send(404, '{"error":"找不到"}') or True
        pick = None                                    # 勾選下載：只打包這幾個
        ids = (urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).get("ids") or [""])[0]
        if ids:
            pick = {x for x in ids.split(",") if re.fullmatch(r"[0-9a-f]{12}", x)}
            if not pick or len(pick) > ALB_ZIP_MAX:
                return h.send(400, '{"error":"選太多了"}') or True
        if not ALB_ZIP_GATE.acquire(blocking=False):
            return h.send(429, '{"error":"太多人正在打包下載，等一下再試"}') or True
        try:
            h.close_connection = True
            h.send_response(200)
            h.send_header("Content-Type", "application/zip")
            h.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(a["name"] + ".zip"))
            tk = (urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).get("t") or [""])[0]
            if re.fullmatch(r"[a-z0-9]{8}", tk):       # 網頁的「準備中」看到這個記號就知道開始下載了
                h.send_header("Set-Cookie", f"vsadl={tk}; Path=/a/; Max-Age=120; SameSite=Lax" + ("; Secure" if h.https() else ""))
            h.send_header("Cache-Control", "no-store")
            _alb_sec_headers(h)
            h.send_header("Connection", "close")
            h.end_headers()
            try:
                with zipfile.ZipFile(h.wfile, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
                    hid, used = alb_hid(a), set()
                    raw_ok, ff_ok = alb_raw_ok(a), bool(alb_ff())
                    for pid in idx.get("order", []):
                        meta = idx["ph"][pid]
                        if pid in hid or (pick is not None and pid not in pick) or (dlm < 2 and meta.get("bad")) or alb_gone(meta, raw_ok, ff_ok):
                            continue
                        strip_loc = not a["loc"] or bool(alb_up_who(meta["n"]))
                        dt6 = _alb_zip_dt(meta.get("mt", 0))
                        if meta.get("vid") and (dlm == 1 or strip_loc):   # 影片：沒有定位的那份（可以下載原檔的給原檔，只給壓縮的給轉過的）
                            ck = alb_ckey(a, pid, meta)
                            vk = "v"
                            info = alb_vinfo(ck, vk)
                            if not info and meta.get("vbad", 0) < ALB_VV:
                                with ALB_LOCK:
                                    ALB["vwant"].add((a["id"], pid, "v"))
                                alb_kick(a["id"])
                            if info:
                                try:
                                    zname = _alb_zip_name(used, os.path.splitext(meta["n"])[0] + ".mp4")
                                    with z.open(zipfile.ZipInfo(zname, dt6), "w", force_zip64=True) as w:
                                        for b in alb_vread(ck, vk, 0, info["sz"] - 1):
                                            w.write(b)
                                except (OSError, ValueError):
                                    continue
                            continue
                        if dlm == 1 or strip_loc:
                            if meta.get("bad"):
                                continue
                            b, _ = alb_get(a, pid, "l", meta=meta)
                            if b:
                                ext_l = ".webp" if alb_img_ct(b) == "image/webp" else ".jpg"
                                zname = _alb_zip_name(used, os.path.splitext(meta["n"])[0] + ext_l)
                                z.writestr(zipfile.ZipInfo(zname, dt6), b)
                            continue
                        try:
                            with alb_open_under(p, meta["n"]) as f:
                                priv = [] if meta.get("vid") else pic_priv_spans(f)   # 相機序號、擁有者姓名蓋掉
                                zi = zipfile.ZipInfo(_alb_zip_name(used, meta["n"]), dt6)
                                with z.open(zi, "w", force_zip64=True) as w:
                                    pic_priv_copy(f, w, priv)
                        except (FileNotFoundError, PermissionError, OSError):
                            continue
            except (BrokenPipeError, ConnectionResetError, OSError, ValueError):
                pass
        finally:
            ALB_ZIP_GATE.release()
        return True
    return h.send(404, '{"error":"找不到"}') or True


def alb_api(d):
    """主人那邊（/api/album）：看清單、選資料夾、新增、修改、收回"""
    act = d.get("action")
    if act == "folders":
        r = alb_folders(d.get("dir"))
        if r is None:
            return 400, {"ok": False, "message": "這台沒有雲端硬碟" if not alb_root() else "找不到這個資料夾"}
        return 200, {"ok": True, **r}
    if act == "precheck":                    # 建立前先確認是你：確認完確認視窗馬上關，不用跟著等建立（照片多要好幾秒）
        return 200, {"ok": True}
    if act == "add":
        ok, msg, extra = alb_add(d)
        return (200 if ok else 400), {**alb_list(), **extra, "ok": ok, "message": msg}
    if act == "edit":
        ok, msg = alb_edit(d)
        return (200 if ok else 400), {**alb_list(), "ok": ok, "message": msg}
    if act == "del":
        ok, msg = alb_del(d.get("id"))
        return (200 if ok else 400), {**alb_list(), "ok": ok, "message": msg}
    if act in ("talk", "talkdel"):                     # 主人看朋友的留言、刪掉
        a = alb_all().get(str(d.get("id") or ""))
        if not a:
            return 400, {"ok": False, "message": "這本已經收回了"}
        with ALB_LOCK:
            t = alb_talk_all().get(a["id"]) or {}
            if act == "talkdel":
                x = t.get(str(d.get("i") or ""))
                if x:
                    x["c"] = [c for c in x.get("c") or [] if c["id"] != d.get("cid")]
                    alb_talk_save()
            snap = [(q, list(x.get("c") or []), len(x.get("l") or [])) for q, x in t.items()]
        idx = alb_index(a, scan=False)
        ph = idx.get("ph") or {}
        root, wm = alb_root() or "", (a.get("wm") or "") if alb_wm_bake(a) else ""
        out = sorted(({"i": q, "v": alb_v(alb_ckey(a, q, ph[q], root, wm), ph[q]) if q in ph else "", "id": c["id"], "n": c["n"], "s": c["s"], "t": int(c["t"]), **({"gb": True} if q == ALB_GB else {})}
                      for q, cs, _ in snap if q in ph or q == ALB_GB for c in cs), key=lambda c: -c["t"])
        likes = sorted(((nl, q) for q, _, nl in snap if q in ph and nl), reverse=True)[:12]
        return 200, {"ok": True, "c": out, "likes": [{"i": q, "v": alb_v(alb_ckey(a, q, ph[q], root, wm), ph[q]), "n": n} for n, q in likes],
                     "own": alb_own_val(a, time.time() + ALB_OWN_S), "base": alb_base(), "code": a["code"]}
    if act == "demo":                                  # 範例預覽的連結（十分鐘內、只能開一次）
        a = alb_all().get(str(d.get("id") or ""))
        if not a:
            return 400, {"ok": False, "message": "這本已經收回了"}
        return 200, {"ok": True, "url": alb_demo_link(a)}
    if act in ("photos", "devs"):
        a = alb_all().get(str(d.get("id") or ""))
        if not a:
            return 400, {"ok": False, "message": "這本已經收回了"}
        if act == "devs":                              # 看過的手機
            with ALB_LOCK:
                devs = {k: dict(v) for k, v in (a.get("devs") or {}).items()}
                lk = dict(a.get("lock") or {})
                reqs = [{"h": k, **v} for k, v in (a.get("req") or {}).items() if v.get("st") == "wait"]
                bx = a.get("banx") or {}
                bans = [{"h": k, **(bx.get(k) or {})} for k in reversed(a.get("ban") or [])]
            return 200, {"ok": True, "dev": a.get("dev") or 0, "devs": [{"h": k, **v, **({"lk": lk[k]} if k in lk else {})} for k, v in sorted(devs.items(), key=lambda x: (x[0] not in lk, -x[1].get("t", 0)))],
                         "reqs": sorted(reqs, key=lambda x: -x.get("t", 0)), "bans": bans[:60]}
        idx = alb_index(a)                             # 挑照片：小圖用短時間的通行證看
        hid, out, pend, upd = set(a.get("hide") or []), [], set(a.get("pend") or []), a.get("upd") or {}
        root, wm = alb_root() or "", (a.get("wm") or "") if alb_wm_bake(a) else ""
        for pid in idx.get("order", []):
            m = idx["ph"][pid]
            ck = alb_ckey(a, pid, m, root, wm)
            out.append({"i": pid, "w": m["w"], "h": m["h"], "v": alb_v(ck, m), "q": alb_q_b64(ck), "hid": pid in hid, "vd": m.get("dur") if m.get("vid") else 0,
                        "pend": pid in pend, "u": alb_up_who(m["n"]), "ub": (upd.get(pid) or {}).get("n", "") if (upd.get(pid) or {}).get("f") == m["n"] else ""})
        return 200, {"ok": True, "photos": out, "own": alb_own_val(a, time.time() + ALB_OWN_S), "base": alb_base(), "code": a["code"]}
    return 200, alb_list()
