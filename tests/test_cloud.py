"""雲端硬碟轉接的測試：沒登入要先去哨兵、一次性登入票發通行證、通行證會過期、外面偽造的「主人」標頭會被丟掉。只用 Python 內建模組。"""
import hashlib
import hmac
import http.client
import http.server
import json
import os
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


if __name__ == "__main__":
    unittest.main()
