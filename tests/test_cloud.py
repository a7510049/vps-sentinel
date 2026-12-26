"""雲端硬碟轉接的測試：沒登入要先去哨兵、一次性登入票發通行證、通行證會過期、外面偽造的「主人」標頭會被丟掉。只用 Python 內建模組。"""
import hashlib
import hmac
import http.client
import http.server
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.parse

from test_smoke import TOKEN, Server, free_port


def sign(msg):
    return hmac.new(TOKEN.encode(), msg.encode(), hashlib.sha256).hexdigest()


class FakeCloud(http.server.BaseHTTPRequestHandler):
    """假的雲端硬碟：把收到的「主人」標頭原樣回報"""
    def do_GET(self):
        body = json.dumps({"user": self.headers.get("X-Sentinel-User"), "path": self.path}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class CloudTest(Server):
    @classmethod
    def setUpClass(cls):
        cls.cloud = http.server.ThreadingHTTPServer(("127.0.0.1", free_port()), FakeCloud)
        threading.Thread(target=cls.cloud.serve_forever, daemon=True).start()
        cls.EXTRA = f"CLOUD_URL=http://127.0.0.1/cloud/\nCLOUD_PORT={cls.cloud.server_address[1]}\n"
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.cloud.shutdown()

    def get(self, path, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c.request("GET", path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r, body

    def user(self, cookie=None, extra=None):
        h = {"Accept": "application/json", **(extra or {})}
        if cookie:
            h["Cookie"] = f"vs_cloud={cookie}"
        r, body = self.get("/cloud/api/x", h)
        self.assertEqual(r.status, 200)
        return json.loads(body)["user"]

    def test_need_login_first(self):
        r, _ = self.get("/cloud/", {"Accept": "text/html"})
        self.assertEqual(r.status, 302)
        self.assertEqual(r.getheader("Location"), "/?go=cloud")

    def test_forged_header_dropped(self):
        self.assertIsNone(self.user(extra={"X-Sentinel-User": "owner"}))

    def post_sso(self, ticket, cookie=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        h = {"Content-Type": "application/x-www-form-urlencoded"}
        if cookie:
            h["Cookie"] = f"vs_cloud={cookie}"
        c.request("POST", "/cloud-sso", body="t=" + urllib.parse.quote(ticket), headers=h)
        r = c.getresponse()
        r.read()
        c.close()
        return r

    def open_cloud(self, body, token=TOKEN):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c.request("POST", "/api/cloud-open", body=json.dumps(body), headers={"Content-Type": "application/json", "X-Token": token})
        r = c.getresponse()
        d = json.loads(r.read() or b"{}")
        c.close()
        return r.status, d

    def ticket(self):
        _, _, body = self.request("/api/status", token=TOKEN)
        cloud = json.loads(body)["cloud"]
        self.assertNotIn("ticket", cloud)                             # 登入票要先驗證才給，狀態裡沒有
        self.assertTrue(cloud["login"].endswith("/cloud-sso"))       # 網址裡沒有任何密碼或簽章
        code, d = self.open_cloud({"pw": TOKEN})
        self.assertEqual(code, 200, d)
        return d["ticket"]

    def test_open_needs_verify(self):
        """打開雲端硬碟每次都要驗證：沒給、密碼錯、PIN 碼答案錯都不給票；舊的直接發通行證的入口不見了"""
        self.assertEqual(self.open_cloud({})[0], 401)
        self.assertEqual(self.open_cloud({"pw": "猜猜看"})[0], 401)
        self.assertEqual(self.open_cloud({"pin": {"nonce": "x", "proof": "0" * 64}})[0], 401)
        self.assertEqual(self.open_cloud({"pw": TOKEN}, token="")[0], 401)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c.request("POST", "/api/cloud-login", body="{}", headers={"X-Token": TOKEN})
        r = c.getresponse(); r.read(); c.close()
        self.assertIsNone(r.getheader("Set-Cookie"))
        self.assertEqual(r.status, 404)
        r = self.post_sso(self.ticket())
        ck = r.getheader("Set-Cookie")
        self.assertNotIn("Max-Age", ck)                               # 關掉瀏覽器就失效

    def test_sso_and_cookie(self):
        t = self.ticket()
        r = self.post_sso(t)
        self.assertEqual(r.status, 303)
        self.assertEqual(r.getheader("Location"), "/cloud/")
        cookie = r.getheader("Set-Cookie").split(";")[0].split("=", 1)[1]
        self.assertEqual(self.user(cookie), "owner")
        # 同一張票不能再用：沒有通行證就回哨兵登入；已經有通行證就直接進去
        r = self.post_sso(t)
        self.assertIsNone(r.getheader("Set-Cookie"))
        self.assertEqual(r.getheader("Location"), "/?go=cloud")
        r = self.post_sso(t, cookie)
        self.assertIsNone(r.getheader("Set-Cookie"))
        self.assertEqual(r.getheader("Location"), "/cloud/")
        # 偽造、過期的票，還有舊版放在網址上的簽章連結：都不發通行證
        n, exp, _ = self.ticket().split(".")
        self.assertIsNone(self.post_sso(f"{n}.{exp}.bad").getheader("Set-Cookie"))
        old = int(time.time()) - 10
        self.assertIsNone(self.post_sso(f"{n}.{old}.{sign(f'cloud-sso:v3:{n}:{old}')}").getheader("Set-Cookie"))
        r, _ = self.get(f"/cloud-sso?e={exp}&s={sign(f'cloud-sso:{exp}')}")
        self.assertIsNone(r.getheader("Set-Cookie"))
        self.assertEqual(r.getheader("Location"), "/?go=cloud")

    def test_cookie_expires(self):
        old = int(time.time()) - 10
        self.assertIsNone(self.user(f"{old}.{sign(f'cloud-cookie:v2:{old}')}"))      # 過期的通行證
        exp = int(time.time()) + 600
        self.assertIsNone(self.user(f"{exp}.{sign(f'cloud-cookie:v2:{exp - 1}')}"))  # 改了到期時間
        self.assertIsNone(self.user(sign("cloud-cookie:v1")))                         # 舊版永久有效的通行證
        self.assertEqual(self.user(f"{exp}.{sign(f'cloud-cookie:v2:{exp}')}"), "owner")

    def test_logout_revokes(self):
        """登出一台裝置：之前發的雲端硬碟通行證全部作廢；還登入著的裝置從哨兵點進去照樣拿得到新的"""
        def post(path, body, token):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
            c.request("POST", path, body=json.dumps(body), headers={"Content-Type": "application/json", "X-Token": token})
            r = c.getresponse()
            d = json.loads(r.read() or b"{}")
            c.close()
            return d
        a = post("/api/login", {"pw": TOKEN, "keep": True, "dev": "手機"}, "")["token"]
        b = post("/api/login", {"pw": TOKEN, "keep": True, "dev": "電腦"}, "")["token"]
        r = self.post_sso(self.ticket())
        old = r.getheader("Set-Cookie").split(";")[0].split("=", 1)[1]
        self.assertEqual(self.user(old), "owner")
        sid = next(x["id"] for x in post("/api/sessions", {"action": "list"}, a)["list"] if x["dev"] == "電腦")
        post("/api/sessions", {"action": "del", "id": sid}, a)
        self.assertIsNone(self.user(old))                                              # 登出後舊通行證不能用
        exp = int(time.time()) + 600
        self.assertIsNone(self.user(f"{exp}.{sign(f'cloud-cookie:v2:{exp}')}"))      # 舊版沒有代數的也不行
        self.assertEqual(self.request("/api/status", token=b)[0], 401)
        new = self.post_sso(self.ticket()).getheader("Set-Cookie").split(";")[0].split("=", 1)[1]
        self.assertEqual(self.user(new), "owner")


class CloudUnmountedTest(Server):
    @classmethod
    def setUpClass(cls):
        cls.cloud = http.server.ThreadingHTTPServer(("127.0.0.1", free_port()), FakeCloud)
        threading.Thread(target=cls.cloud.serve_forever, daemon=True).start()
        cls.img_dir = tempfile.TemporaryDirectory()
        cls.img_path = os.path.join(cls.img_dir.name, "disk.img")
        with open(cls.img_path, "wb") as f:
            f.write(b"LUKS\xba\xbe")
        cls.mnt_dir = os.path.join(cls.img_dir.name, "mnt")
        os.makedirs(cls.mnt_dir, exist_ok=True)
        cls.EXTRA = (f"CLOUD_URL=http://127.0.0.1/cloud/\nCLOUD_PORT={cls.cloud.server_address[1]}\n"
                     f"CLOUD_DIR={cls.mnt_dir}\n")
        cls.ENV = {"SENTINEL_CLOUD_IMG": cls.img_path}
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.cloud.shutdown()
        cls.img_dir.cleanup()

    def get(self, path, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c.request("GET", path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r, body

    def test_unmounted_blocks_proxy_and_alerts(self):
        _, _, raw = self.request("/api/status", token=TOKEN)
        st = json.loads(raw)
        self.assertTrue(st["cloud"].get("unmounted"))
        self.assertIn("雲端硬碟沒有掛載", st.get("problems") or [])

        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c.request("POST", "/api/cloud-open", body=json.dumps({"pw": TOKEN}),
                  headers={"Content-Type": "application/json", "X-Token": TOKEN})
        r = c.getresponse()
        ticket = json.loads(r.read())["ticket"]
        c.close()

        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        c.request("POST", "/cloud-sso", body="t=" + urllib.parse.quote(ticket),
                  headers={"Content-Type": "application/x-www-form-urlencoded"})
        r = c.getresponse()
        r.read()
        cookie = r.getheader("Set-Cookie").split(";")[0].split("=", 1)[1]
        c.close()

        r, body = self.get("/cloud/", {"Accept": "text/html", "Cookie": f"vs_cloud={cookie}"})
        self.assertEqual(r.status, 503)
        self.assertIn("沒有掛載", body.decode("utf-8"))

        r, body = self.get("/cloud/api/x", {"Accept": "application/json", "Cookie": f"vs_cloud={cookie}"})
        self.assertEqual(r.status, 503)
        self.assertEqual(json.loads(body).get("error"), "雲端硬碟空間沒有掛載")

        r, _ = self.get("/cloud/health")
        self.assertEqual(r.status, 200)


class CloudHealTest(unittest.TestCase):
    """雲端硬碟掉了要自己恢復：連續兩次才動手、cloud.sh 在忙就不碰、修不好越等越久"""
    def setUp(self):
        from test_passkey import load_sentinel
        S = self.S = load_sentinel()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        img = os.path.join(self.tmp.name, "disk.img")
        with open(img, "wb") as f:
            f.write(b"x")
        self.lock = os.path.join(self.tmp.name, "lock")
        self.cmds, self.mounted, self.up, self.stale, self.fix, self.why = [], True, True, False, True, "拒絕連線（服務可能沒在跑）"
        new = {"CLOUD_URL": "https://x.example/cloud/", "CLOUD_IMG": img, "CLOUD_LOCK": self.lock, "upall_busy": lambda: False,
               "cloud_unmounted": lambda: not self.mounted, "cloud_stale": lambda: self.stale,
               "check_link": lambda u: (self.up, 1, "" if self.up else self.why), "run": self.run_cmd, "log": lambda *a: None}
        old = {k: getattr(S, k) for k in new}
        for k, v in new.items():
            setattr(S, k, v)
        self.addCleanup(lambda: [setattr(S, k, v) for k, v in old.items()])
        S.CLOUD_HEAL.update(bad=0, n=0, at=0)

    def run_cmd(self, cmd, timeout=10):
        self.cmds.append(" ".join(cmd))
        if self.fix and "start srv-cloud.mount" in self.cmds[-1]:
            self.mounted = True
        if self.fix and "docker restart" in self.cmds[-1]:
            self.up, self.stale = True, False
        return 0, ""

    def test_remount(self):
        """空間沒掛上：解鎖、掛上、雲端硬碟程式重開（不然它看到的是空資料夾）"""
        self.mounted = False
        self.S.cloud_heal()
        self.assertEqual(self.cmds, [])                             # 第一次先不動：可能只是正在更新的那一下
        self.S.cloud_heal()
        self.assertTrue(self.mounted)
        i = [next(n for n, c in enumerate(self.cmds) if x in c) for x in ("vps-cloud-unlock.service", "start srv-cloud.mount", "docker restart vps-cloud")]
        self.assertEqual(i, sorted(i))
        self.cmds.clear()
        self.S.cloud_heal()
        self.assertEqual((self.cmds, self.S.CLOUD_HEAL["bad"]), ([], 0))

    def test_no_restart_when_still_unmounted(self):
        """掛不上去：不能重開雲端硬碟程式（檔案會被寫到錯的地方）"""
        self.mounted, self.fix = False, False
        self.S.cloud_heal()
        self.S.cloud_heal()
        self.assertFalse([c for c in self.cmds if "docker" in c])

    def test_app_down_or_stale(self):
        for k, v in (("up", False), ("stale", True)):
            self.cmds.clear()
            setattr(self, k, v)
            self.S.CLOUD_HEAL.update(bad=0, n=0, at=0)
            self.S.cloud_heal()
            self.S.cloud_heal()
            self.assertIn("docker restart vps-cloud", self.cmds)
            self.assertFalse([c for c in self.cmds if "srv-cloud.mount" in c])

    def test_slow_is_not_dead(self):
        """只是回應慢（正在傳大檔案）：連續五次才重開，不然會打斷上傳"""
        self.up, self.why = False, "等太久沒有回應"
        for _ in range(4):
            self.S.cloud_heal()
        self.assertEqual(self.cmds, [])
        self.S.cloud_heal()
        self.assertIn("docker restart vps-cloud", self.cmds)

    def test_leave_alone_while_busy(self):
        """cloud.sh 正在調整容量（拿著鎖）、或正在更新：不能去掛（檔案系統會壞）"""
        import fcntl
        self.mounted = False
        with open(self.lock, "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            for _ in range(4):
                self.S.cloud_heal()
        self.assertEqual(self.cmds, [])
        self.S.upall_busy = lambda: True
        self.S.cloud_heal()
        self.assertEqual(self.cmds, [])
        self.S.upall_busy = lambda: False
        self.S.cloud_heal()
        self.assertTrue(self.mounted)

    def test_slows_down(self):
        """一直修不好：越等越久，最多一小時一次"""
        self.up, self.fix = False, False
        t0, real, tries = time.time(), time.time, []
        try:
            for m in range(8 * 60):
                time.time = lambda m=m: t0 + m * 60
                n = len(self.cmds)
                self.S.cloud_heal()
                if len(self.cmds) > n:
                    tries.append(m)
        finally:
            time.time = real
        self.assertEqual(tries[:4], [1, 3, 7, 15])
        self.assertEqual(max(b - a for a, b in zip(tries, tries[1:])), 60)

    def test_stale(self):
        """雲端硬碟程式看到的資料夾，是不是現在掛著的那顆"""
        S = self.S
        line = "812 700 {} / /folder rw,noatime - ext4 /dev/mapper/vps-cloud rw\n"
        st = os.stat("/")
        d = f"{os.major(st.st_dev)}:{os.minor(st.st_dev)}"
        self.assertFalse(S.cloud_other_disk(line.format(d), st.st_dev))
        self.assertTrue(S.cloud_other_disk(line.format("999:9"), st.st_dev))
        self.assertFalse(S.cloud_other_disk("812 700 8:1 / /home rw - ext4 /dev/sda1 rw\n", st.st_dev))   # 看不出來就不動


class CloudUnitsTest(unittest.TestCase):
    """開機順序：解鎖和掛載不能「互相等」，不然系統會隨便取消一個，雲端硬碟有時候就沒掛上"""
    SH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cloud.sh")

    def units(self, d):
        with open(self.SH, encoding="utf-8") as f:
            fn = re.search(r"(?ms)^write_units\(\) \{.*?^\}", f.read()).group(0)
        sh = (f'systemctl(){{ :; }}; MNT=/srv/cloud; IMG=/var/lib/vps-cloud/disk.img; KEY=/etc/vps-cloud.key; MAP=vps-cloud; '
              f'MOUNT_UNIT="{d}/srv-cloud.mount"; UNLOCK_UNIT="{d}/vps-cloud-unlock.service"\n{fn}\nwrite_units')
        subprocess.run(["bash", "-c", sh], check=True)

    def test_nofail(self):
        with tempfile.TemporaryDirectory() as d:
            self.units(d)
            with open(os.path.join(d, "srv-cloud.mount"), encoding="utf-8") as f:
                self.assertRegex(f.read(), r"(?m)^Options=.*\bnofail\b")

    @unittest.skipUnless(shutil.which("systemd-analyze"), "這台沒有 systemd-analyze")
    def test_no_cycle(self):
        with tempfile.TemporaryDirectory() as d:
            self.units(d)
            os.makedirs(os.path.join(d, "multi-user.target.wants"))
            for u in ("srv-cloud.mount", "vps-cloud-unlock.service"):
                os.symlink(f"../{u}", os.path.join(d, "multi-user.target.wants", u))
            r = subprocess.run(["systemd-analyze", "verify", "--man=no", f"{d}/srv-cloud.mount", f"{d}/vps-cloud-unlock.service"],
                               env={**os.environ, "SYSTEMD_UNIT_PATH": d + ":"}, capture_output=True, text=True, timeout=60)
            self.assertNotIn("ordering cycle", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
