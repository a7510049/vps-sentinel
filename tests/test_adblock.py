"""擋廣告 DNS（AdGuard Home）：打開時跑設定精靈、只開加密 DNS、讀統計、iPhone 描述檔、關掉。
用假的 AdGuard Home（SENTINEL_AB_API）和 SENTINEL_AB_FAKE（不真的下載、不動 systemd／防火牆／Caddy）。只用 Python 內建模組。"""
import base64
import json
import os
import plistlib
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from test_smoke import TOKEN, Server

GOT = {"configure": None, "tls": None, "auth": [], "dns": None, "login": 0,
       "filters": ["https://adguardteam.github.io/HostlistsRegistry/assets/filter_11.txt"], "removed": [], "rules": [], "prot": None, "names": []}


class FakeAGH(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def authed(self):
        c = GOT["configure"]
        want = "Basic " + base64.b64encode(f"{c['username']}:{c['password']}".encode()).decode() if c else None
        return want and self.headers.get("Authorization") == want

    def do_GET(self):
        if self.path == "/china.conf":
            b = "".join(f"server=/{d}/114.114.114.114\n" for d in ("example.cn", "bad..x", "foo-china.com", "top", "wang", "fpg.com.tw", "ford.com",
                                                                               "download.windowsupdate.com", "notford.com")).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            return self.wfile.write(b)
        if self.path == "/control/install/get_addresses":
            return self.reply(200, {"web_port": 3000, "dns_port": 53, "interfaces": {}})
        if not self.authed():
            return self.reply(401, {})
        if self.path == "/control/status":
            st = {"running": True, "version": "v0.107.99", "protection_enabled": True}
            if GOT["prot"] and not GOT["prot"].get("enabled"):
                st["protection_enabled"] = False
                st["protection_disabled_duration"] = GOT["prot"].get("duration") or 600000
            return self.reply(200, st)
        if self.path == "/control/filtering/status":
            return self.reply(200, {"filters": [{"id": i + 1, "name": f"清單（L{i + 1}）", "url": u} for i, u in enumerate(GOT["filters"])], "user_rules": GOT["rules"]})
        if self.path == "/control/proxied?x=1":
            return self.reply(200, {"cookie": self.headers.get("Cookie") or ""})
        if self.path == "/control/stats":
            return self.reply(200, {"num_dns_queries": 2000, "num_blocked_filtering": 500, "avg_processing_time": 0.012,
                                    "top_blocked_domains": [{"ads.example.com": 300}, {"track.example.net": 100}],
                                    "blocked_filtering": [1, 2, 3]})
        if self.path.startswith("/control/querylog?") and "search=" in self.path:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            GOT["search"] = q["search"][0].strip('"')
            return self.reply(200, {"data": [{"question": {"name": n}} for n in GOT["names"]]})
        if self.path.startswith("/control/querylog?"):
            return self.reply(200, {"data": [{"question": {"name": "ads.example.com"}, "time": "2026-11-21T08:00:05.123456789+08:00"},
                                             {"question": {"name": "ads.example.com"}, "time": "2026-11-21T07:59:00Z"},
                                             {"question": {"name": "pix.example.org"}, "time": "2026-11-21T07:58:00Z"}]})
        self.reply(404, {})

    def body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")

    def do_POST(self):
        d = self.body()
        if self.path == "/control/install/configure":
            GOT["configure"] = d
            return self.reply(200, {})
        if self.path == "/control/login":
            GOT["login"] += 1
            self.send_response(200)
            self.send_header("Set-Cookie", "agh_session=abc; Path=/; HttpOnly")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        if not self.authed():
            return self.reply(401, {})
        if self.path == "/control/dns_config":
            GOT["dns"] = d
            with open(d["upstream_dns_file"], encoding="utf-8") as f:
                GOT["upfile"] = f.read()
            return self.reply(200, {})
        if self.path == "/control/filtering/add_url":
            GOT["filters"].append(d["url"])
            return self.reply(200, {})
        if self.path == "/control/filtering/remove_url":
            GOT["removed"].append(d["url"])
            if d["url"] in GOT["filters"]:
                GOT["filters"].remove(d["url"])
            return self.reply(200, {})
        if self.path == "/control/protection":
            GOT["prot"] = d
            return self.reply(200, {})
        if self.path == "/control/filtering/set_rules":
            GOT["rules"] = d["rules"]
            return self.reply(200, {})
        if self.path == "/control/tls/configure":
            GOT["tls"] = d
            return self.reply(200, {})
        self.reply(200, {})

    def do_PUT(self):
        self.body()
        self.reply(200 if self.authed() else 401, {})


class NoRedir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Adblock(Server):
    @classmethod
    def setUpClass(cls):
        cls.fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeAGH)
        threading.Thread(target=cls.fake.serve_forever, daemon=True).start()
        cls.certs = tempfile.TemporaryDirectory()
        d = os.path.join(cls.certs.name, "acme", "dns.example.test")
        os.makedirs(d)
        for x in ("crt", "key"):
            with open(os.path.join(d, f"dns.example.test.{x}"), "w") as f:
                f.write("x")
        cls.abdir = tempfile.TemporaryDirectory()
        cls.EXTRA = "DOMAIN=dns.example.test\nHTTPS_PORT=9443\n"
        cls.ENV = {"SENTINEL_AB_FAKE": "1", "SENTINEL_AB_API": f"http://127.0.0.1:{cls.fake.server_port}",
                   "SENTINEL_AB_CERTS": cls.certs.name, "SENTINEL_AB_DIR": cls.abdir.name, "SENTINEL_AB_EVERY": "1",
                   "SENTINEL_AB_CNLIST": f"http://127.0.0.1:{cls.fake.server_port}/china.conf", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.fake.shutdown()
        cls.certs.cleanup()
        cls.abdir.cleanup()

    def call(self, path, body):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(body).encode(),
                                     headers={"X-Token": TOKEN, "Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_flow(self):
        c, d = self.call("/api/adblock", {})
        self.assertEqual(c, 200)
        self.assertFalse(d["on"])
        self.assertTrue(d["cert"])
        self.assertEqual(d["doh"], "https://dns.example.test:9443/dns-query")
        self.assertEqual(d["dot"], "dns.example.test")
        c, d = self.call("/api/adblock", {"action": "on"})
        self.assertEqual(c, 200, d)
        for _ in range(100):
            c, d = self.call("/api/adblock", {})
            if not d["job"]:
                break
            time.sleep(0.1)
        self.assertTrue(d["on"], d)
        self.assertEqual(d["err"], "")
        cf = GOT["configure"]
        self.assertEqual(cf["web"], {"ip": "127.0.0.1", "port": 3053})       # 管理網頁只給本機
        self.assertGreaterEqual(len(cf["password"]), 24)
        t = GOT["tls"]
        self.assertFalse(t["serve_plain_dns"])                                 # 不開一般 DNS（不會變成公開 DNS）
        self.assertEqual((t["port_dns_over_tls"], t["port_https"], t["server_name"]), (853, 0, "dns.example.test"))
        self.assertTrue(t["certificate_path"].endswith("dns.example.test.crt"))
        with open(os.path.join(self.tmp.name, "data", "adblock.json"), "rb") as f:
            self.assertNotIn(cf["password"].encode(), f.read())               # 密碼加密存
        for _ in range(50):
            c, d = self.call("/api/adblock", {})
            if d.get("stats"):
                break
            time.sleep(0.1)
        self.assertEqual(d["stats"]["pct"], 25)
        self.assertEqual(d["stats"]["top"][0], ["ads.example.com", 300])
        self.assertEqual(d["stats"]["recent"], [["ads.example.com", 1795219205], ["pix.example.org", 1795247880]])   # 最近擋的，同一個只留最新
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{self.port}/api/status", headers={"X-Token": TOKEN}), timeout=15) as r:
            st = json.loads(r.read())
        self.assertEqual(st["adblock"]["on"], True)

        # iPhone 描述檔：只給自己（或配對的主機）的網址，一次性
        c, x = self.call("/api/adblock-profile", {"url": "https://evil.example/dns-query"})
        self.assertEqual(c, 400)
        c, x = self.call("/api/adblock-profile", {"url": d["doh"], "name": "測試"})
        self.assertEqual(c, 200, x)
        u = f"http://127.0.0.1:{self.port}/dns.mobileconfig?k={x['k']}"
        with urllib.request.urlopen(u, timeout=15) as r:
            self.assertEqual(r.headers["Content-Type"], "application/x-apple-aspen-config")
            p = plistlib.loads(r.read())
        self.assertEqual(p["PayloadScope"], "System")
        self.assertEqual(p["PayloadContent"][0]["DNSSettings"], {"DNSProtocol": "TLS", "ServerName": "dns.example.test"})
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(u, timeout=15)

        # 大陸連進來拿當地的位址：查詢交給支援 ECS 的國際 DNS，帶上手機的網段；Cloudflare 放備援
        self.assertEqual(GOT["dns"]["edns_cs_enabled"], True)
        self.assertTrue(GOT["dns"]["cache_optimistic"])                       # 快取過期先給舊答案
        self.assertTrue(GOT["dns"]["dnssec_enabled"])
        # AdGuard Home 不認得的欄位會照樣回成功、什麼都沒做（以前 enable_dnssec 就是這樣）：只能送它認得的（1.0.3 的 /control/dns_info 列的）
        known = {"upstream_dns", "upstream_dns_file", "upstream_mode", "upstream_timeout", "bootstrap_dns", "fallback_dns", "edns_cs_enabled",
                 "edns_cs_use_custom", "dnssec_enabled", "ratelimit", "blocked_response_ttl", "cache_size", "cache_ttl_min", "cache_optimistic"}
        self.assertEqual(set(GOT["dns"]) - known, set())
        self.assertEqual(GOT["dns"]["cache_ttl_min"], 60)
        self.assertNotIn("https://cloudflare-dns.com/dns-query", GOT["dns"]["upstream_dns"])
        self.assertIn("https://cloudflare-dns.com/dns-query", GOT["dns"]["fallback_dns"])
        up = GOT["upfile"].splitlines()
        self.assertIn("https://dns.google/dns-query", up)
        cn = [u for u in up if "alidns" in u or "doh.pub" in u]
        self.assertEqual(len(cn), 1)                                          # 單行多上游：阿里＋騰訊寫同一行
        self.assertTrue(cn[0].startswith("[/") and "/qq.com/" in cn[0] and "doh.pub" in cn[0] and "360.cn" not in cn[0])
        self.assertTrue("/example.cn/" in cn[0] and "/foo-china.com/" in cn[0] and "bad..x" not in cn[0])
        for x in ("top", "wang", "fpg.com.tw", "ford.com", "download.windowsupdate.com"):   # 清單裡混進來的國際網站不能問大陸 DNS
            self.assertNotIn(f"/{x}/", cn[0])
        self.assertIn("/notford.com/", cn[0])                                 # 名字只是像的不要誤刪
        self.assertTrue(cn[0].startswith("[/") and "/cn/" in cn[0])           # 整個 .cn 照舊問大陸 DNS
        self.assertIn("https://adguardteam.github.io/HostlistsRegistry/assets/filter_21.txt", GOT["filters"])   # 中文廣告清單
        self.assertIn("https://adguardteam.github.io/HostlistsRegistry/assets/filter_27.txt", GOT["filters"])   # OISD 綜合清單
        self.assertIn("https://adguardteam.github.io/HostlistsRegistry/assets/filter_44.txt", GOT["filters"])   # 威脅情報
        self.assertIn("https://adguardteam.github.io/HostlistsRegistry/assets/filter_11.txt", GOT["removed"])   # 舊版重複清單自動移除

        # 這台裝置有沒有在用：網頁載一張一次性網址的圖，DNS 紀錄裡找得到就是有
        c, x = self.call("/api/adblock", {"action": "seen", "id": "abc123def456"})
        self.assertEqual((c, x["seen"], GOT["search"]), (200, False, "abc123def456.dns.example.test"))
        GOT["names"] = ["abc123def456.dns.example.test"]
        self.assertEqual(self.call("/api/adblock", {"action": "seen", "id": "abc123def456"})[1]["seen"], True)
        GOT["names"] = ["xabc123def456.dns.example.test"]                     # 名字要完全一樣
        self.assertEqual(self.call("/api/adblock", {"action": "seen", "id": "abc123def456"})[1]["seen"], False)
        for bad in ("", "短", "a b", "abc123def456&limit=9", None, 5):
            self.assertEqual(self.call("/api/adblock", {"action": "seen", "id": bad})[0], 400)

        # 暫停過濾 10 分鐘／立即恢復（DNS 照常解析）
        c, x = self.call("/api/adblock", {"action": "pause", "mins": 10})
        self.assertEqual(c, 200, x)
        self.assertGreater(x["paused"], 500)
        self.assertEqual(GOT["prot"], {"enabled": False, "duration": 600000})
        c, x = self.call("/api/adblock", {"action": "resume"})
        self.assertEqual(c, 200, x)
        self.assertEqual(x["paused"], 0)
        self.assertEqual(GOT["prot"], {"enabled": True})

        # 擋錯了一鍵放行、恢復擋
        c, x = self.call("/api/adblock", {"action": "allow", "domain": "ads.example.com"})
        self.assertEqual(c, 200, x)
        self.assertEqual(x["allow"], ["ads.example.com"])
        self.assertIn("@@||ads.example.com^$important", GOT["rules"])
        c, x = self.call("/api/adblock", {"action": "allow", "domain": "bad domain^x"})
        self.assertEqual(c, 400)
        c, x = self.call("/api/adblock", {"action": "unallow", "domain": "ads.example.com"})
        self.assertEqual((c, x["allow"], GOT["rules"]), (200, [], []))

        # 管理頁：沒通行證進不去；驗證過拿登入票換通行證，哨兵自己帶 AdGuard Home 的帳號轉過去
        base = f"http://127.0.0.1:{self.port}"
        no = urllib.request.build_opener(NoRedir)
        with self.assertRaises(urllib.error.HTTPError) as e:
            no.open(base + "/adguard/control/proxied?x=1", timeout=15)
        self.assertEqual(e.exception.code, 401)
        c, x = self.call("/api/adguard-open", {"pw": "wrong"})
        self.assertEqual(c, 401)
        c, x = self.call("/api/adguard-open", {"pw": TOKEN})
        self.assertEqual(c, 200, x)
        self.assertTrue(x["login"].endswith("/adguard-sso"))
        sso = urllib.request.Request(base + "/adguard-sso", data=f"t={x['ticket']}".encode(), method="POST")
        with self.assertRaises(urllib.error.HTTPError) as e:
            no.open(sso, timeout=15)
        self.assertEqual(e.exception.code, 303)
        ck = e.exception.headers["Set-Cookie"].split(";")[0]
        self.assertTrue(ck.startswith("vs_agh="))
        with self.assertRaises(urllib.error.HTTPError) as e:      # 同一張票不能用第二次
            no.open(urllib.request.Request(base + "/adguard-sso", data=f"t={x['ticket']}".encode(), method="POST"), timeout=15)
        self.assertIsNone(e.exception.headers["Set-Cookie"])
        with no.open(urllib.request.Request(base + "/adguard/control/proxied?x=1", headers={"Cookie": ck}), timeout=15) as r:
            self.assertEqual(json.loads(r.read())["cookie"], "agh_session=abc")
        self.assertGreaterEqual(GOT["login"], 1)

        # 別台請這台從外面試連 853：網域不對不幫忙；連不上要回原因
        c, x = self.call("/api/ab-probe", {"host": "bad host"})
        self.assertEqual(c, 400)
        c, x = self.call("/api/ab-probe", {"host": "localhost.localdomain"})
        self.assertEqual(c, 200, x)
        self.assertTrue(x["err"])

        c, d = self.call("/api/adblock", {"action": "off"})
        self.assertEqual(c, 200)
        self.assertFalse(d["on"])


class Pick(unittest.TestCase):
    """下載的壓縮檔：路徑前面有沒有「./」都要找得到程式；清單抓不到不覆蓋舊檔、缺檔時會觸發重建"""
    def test_pick(self):
        import io
        import tarfile
        from test_passkey import load_sentinel
        S = load_sentinel()
        for name in ("AdGuardHome/AdGuardHome", "./AdGuardHome/AdGuardHome"):
            b = io.BytesIO()
            with tarfile.open(fileobj=b, mode="w:gz") as t:
                for n, data in ((name.replace("AdGuardHome/AdGuardHome", "AdGuardHome/README.md"), b"r"), (name, b"bin")):
                    ti = tarfile.TarInfo(n)
                    ti.size = len(data)
                    t.addfile(ti, io.BytesIO(data))
            b.seek(0)
            with tarfile.open(fileobj=b) as t:
                m = S.ab_pick(t)
                self.assertEqual(t.extractfile(m).read(), b"bin")

    def test_dns_resilience(self):
        from test_passkey import load_sentinel
        S = load_sentinel()
        with tempfile.TemporaryDirectory() as d:
            up = os.path.join(d, "upstream.txt")
            old_dir, old_up, old_fetch = S.AB_DIR, S.AB_UPFILE, S.ab_cn_fetch
            try:
                S.AB_DIR, S.AB_UPFILE = d, up
                # 還原後缺少 upstream.txt：即使 dnsv 和 cn_t 都新鮮也要觸發重建
                self.assertTrue(S.ab_dns_due({"dnsv": S.AB_DNSV, "cn_t": time.time()}))
                with open(up, "w", encoding="utf-8") as f:
                    f.write("KEEP_EXISTING_LIST\n")
                self.assertFalse(S.ab_dns_due({"dnsv": S.AB_DNSV, "cn_t": time.time()}))
                # 每週更新抓不到清單時：保留舊檔不覆蓋，並排程 6 小時後重試
                S.ab_cn_fetch = lambda: None
                c2 = S.ab_dns({"dnsv": S.AB_DNSV, "cn_t": 0})
                self.assertIsNotNone(c2)
                with open(up, encoding="utf-8") as f:
                    self.assertEqual(f.read(), "KEEP_EXISTING_LIST\n")
                self.assertFalse(S.ab_dns_due(c2))
                old_version = S.AB_DNSV - 1
                pending = S.ab_dns({"dnsv": old_version, "cn_n": 1234})
                self.assertEqual(pending["dnsv"], old_version)
                self.assertEqual(pending["cn_n"], 1234)
                with open(up, encoding="utf-8") as f:
                    self.assertEqual(f.read(), "KEEP_EXISTING_LIST\n")
                self.assertAlmostEqual(pending["cn_retry_at"] - time.time(), 6 * 3600, delta=2)
                self.assertFalse(S.ab_dns_due(pending))
                self.assertTrue(S.ab_dns_due(dict(pending, cn_retry_at=time.time() - 1)))
                os.remove(up)
                self.assertTrue(S.ab_dns_due(pending))
            finally:
                S.AB_DIR, S.AB_UPFILE, S.ab_cn_fetch = old_dir, old_up, old_fetch


class Loop(unittest.TestCase):
    """每分鐘的背景檢查：關掉就是關掉、抓不到清單不要一直抓"""
    def setUp(self):
        from test_passkey import load_sentinel
        S = self.S = load_sentinel()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.up = os.path.join(self.tmp.name, "upstream.txt")
        self.sh, self.reqs = [], []
        self.codes = {}
        new = {"AB_DIR": self.tmp.name, "AB_UPFILE": self.up, "AB_FAKE": True, "AB_CONF": os.path.join(self.tmp.name, "adblock.json"),
               "ab_sh": lambda cmd, timeout=60: (self.sh.append(cmd), (0, ""))[1], "ab_caddy": lambda on: True, "ab_fw": lambda on: None,
               "ab_cert": lambda: None, "ab_plain_dns_open": lambda: False, "ab_req": self.req, "ab_cn_fetch": self.fetch, "PEERS": []}
        old = {k: getattr(S, k) for k in new}
        ab = dict(S.AB)
        for k, v in new.items():
            setattr(S, k, v)

        def back():
            for k, v in old.items():
                setattr(S, k, v)
            S.AB.clear()
            S.AB.update(ab)
        self.addCleanup(back)
        S.AB.update({"job": "", "err": "", "down": 0, "upd_t": time.time(), "c": None})
        self.fetched, self.on_fetch = 0, None

    def req(self, path, body=None, method=None, timeout=10, auth=True):
        self.reqs.append(path)
        if path == "/control/filtering/status":
            return 200, json.dumps({"filters": [], "user_rules": []})
        return self.codes.get(path, 200), "{}"

    def fetch(self):
        self.fetched += 1
        if self.on_fetch:
            self.on_fetch()
        return ["example.cn"]

    def test_off_stays_off(self):
        """背景正在下載清單時按關閉：不能又被存成打開"""
        S = self.S
        S.ab_save({"on": True, "pw": "x", "dnsv": 0, "listv": S.AB_LISTV})
        self.on_fetch = lambda: S.ab_act({"action": "off"})
        S.ab_check()
        self.assertFalse(S.ab_conf()["on"])
        S.AB["c"] = None                                            # 重新讀檔：檔案裡也是關的
        self.assertFalse(S.ab_conf()["on"])

    def test_unit_renew(self):
        """記憶體上限：舊主機的服務檔凌晨四點換一次、重開一次，其他時間和換過的都不動"""
        S = self.S
        old = S.AB_UNIT_PATH, S.BACKUP_TZ, S.time.time
        self.addCleanup(lambda: (setattr(S, "AB_UNIT_PATH", old[0]), setattr(S, "BACKUP_TZ", old[1]), setattr(S.time, "time", old[2])))
        S.BACKUP_TZ = 480                                           # 主機是世界標準時間、使用者在台灣
        S.AB_UNIT_PATH, S.AB_FAKE = os.path.join(self.tmp.name, "u.service"), False
        with open(S.AB_UNIT_PATH, "w", encoding="utf-8") as f:
            f.write("[Service]\nExecStart=old\n")
        S.ab_save({"on": True, "pw": "x"})
        at = lambda h: setattr(S.time, "time", lambda: 1767225600 + ((h - 8) % 24) * 3600)  # noqa: E731  台灣時間 h 點
        restart = ["systemctl", "restart", S.AB_UNIT]
        at(14)
        S.ab_unit_renew()
        self.assertEqual(self.sh, [])
        at(4)
        S.ab_save({"on": False, "pw": "x"})
        S.ab_unit_renew()                                           # 關著的不碰，下次打開會寫新的
        self.assertEqual(self.sh, [])
        S.ab_save({"on": True, "pw": "x"})
        S.ab_unit_renew()
        S.ab_unit_renew()
        self.assertEqual(self.sh.count(restart), 1)
        with open(S.AB_UNIT_PATH, encoding="utf-8") as f:
            self.assertIn("Environment=GOMEMLIMIT=500MiB\n", f.read())

    def test_off_not_started(self):
        """檢查到一半按關閉：不能把停掉的服務又叫起來"""
        S = self.S
        S.ab_save({"on": True, "pw": "x", "dnsv": S.AB_DNSV, "cn_t": time.time(), "listv": S.AB_LISTV})
        S.AB["down"], S.AB_FAKE = 1, False
        S.AB_BIN = __file__                                         # 程式在（不走重新安裝）

        def gone(path, *a, **k):
            S.ab_act({"action": "off"})
            return 0, ""
        S.ab_req = gone
        S.ab_check()
        self.assertFalse([c for c in self.sh if "start" in c or "restart" in c])

    def test_keeps_own_items(self):
        """補設成功：只改自己那幾項，其他設定留著"""
        S = self.S
        S.ab_save({"on": True, "pw": "x", "port": 5354, "dnsv": 0, "cn_retry_at": 1, "listv": 0})
        S.ab_check()
        c = S.ab_conf()
        self.assertEqual((c["on"], c["pw"], c["port"], c["dnsv"], c["listv"]), (True, "x", 5354, S.AB_DNSV, S.AB_LISTV))
        self.assertNotIn("cn_retry_at", c)

    def tries(self, path_or_none):
        """假裝過了 24 小時、每分鐘檢查一次，回傳第幾分鐘有試"""
        S, t0, out = self.S, time.time(), []
        real = time.time
        try:
            for m in range(24 * 60):
                time.time = lambda m=m: t0 + m * 60
                S.AB["upd_t"] = time.time()
                n = self.fetched if path_or_none is None else self.reqs.count(path_or_none)
                S.ab_check()
                if (self.fetched if path_or_none is None else self.reqs.count(path_or_none)) > n:
                    out.append(m)
        finally:
            time.time = real
        return out

    def test_dns_retry_slows_down(self):
        """上游設定失敗：越等越久才重抓，最多隔 6 小時（以前每分鐘抓一次幾 MB 的清單）"""
        S = self.S
        S.ab_save({"on": True, "pw": "x", "dnsv": 0, "listv": S.AB_LISTV})
        self.codes["/control/dns_config"] = 500
        t = self.tries(None)
        self.assertEqual(t[:4], [0, 10, 30, 70])
        self.assertLess(len(t), 11)
        self.assertLessEqual(max(b - a for a, b in zip(t, t[1:])), 360)
        self.codes.clear()                                          # 好了就設好，下次出錯從頭算
        S.AB["wait"]["dns"] = (S.AB["wait"]["dns"][0], 0)
        S.ab_check()
        self.assertEqual(S.ab_conf()["dnsv"], S.AB_DNSV)
        self.assertNotIn("dns", S.AB["wait"])

    def test_list_retry_slows_down(self):
        """擋廣告清單加不進去：一樣越等越久"""
        S = self.S
        S.ab_save({"on": True, "pw": "x", "dnsv": S.AB_DNSV, "cn_t": time.time() + 86400, "listv": 0})
        with open(self.up, "w", encoding="utf-8") as f:
            f.write("x")
        self.codes["/control/filtering/add_url"] = 400
        t = self.tries("/control/filtering/add_url")
        self.assertEqual(t[:4], [0, 10, 30, 70])
        self.assertLess(len(t), 11)

    def test_slow_upstream(self):
        """上游 DNS 最多等 3 秒（預設 10 秒，卡住時手機要等 20 秒）"""
        S, got = self.S, {}

        def req(path, body=None, method=None, timeout=10, auth=True):
            if path == "/control/dns_config":
                got.update(body)
            return 200, "{}"
        S.ab_req = req
        S.ab_dns({"dnsv": 0})
        self.assertEqual(got["upstream_timeout"], 3)
        self.assertGreaterEqual(S.AB_DNSV, 5)                       # 已經打開的主機也會補設


if __name__ == "__main__":
    unittest.main()
