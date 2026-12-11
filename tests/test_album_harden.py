"""相簿門口加強：IPv6 換位址不能重新猜、整本被亂猜就先停、算密碼同時最多兩個、紀錄洗不掉、怪字 cookie 不出錯、同一個假網址一直打也封、自己編的裝置代碼不能留言、主人通行證只給小圖、上傳資料夾被換成捷徑寫不出去"""
import hashlib
import json
import os
import tempfile
import time
import unittest
from unittest import mock

from test_passkey import load_sentinel

S = load_sentinel()
ID = "zz_hard"
PW = "1234"


def pwrec(pw):
    salt = "ab" * 16
    return {"s": salt, "h": hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200000).hex()}


class H:
    def __init__(self, path, method="GET", cookie="", body=b"", ip="45.33.1.9"):
        self.path, self.ip, self.body, self.out, self.extra = path, ip, body, None, []
        self.headers = {"Host": "example.test", "Cookie": cookie, "User-Agent": "Mozilla/5.0 (iPhone)", "Content-Length": str(len(body))}

    def client_ip(self):
        return self.ip

    def https(self):
        return False

    def read_body(self, n):
        return self.body

    def jbody(self, raw):
        return json.loads(raw or b"{}")

    def send(self, code, body="", ctype=None, extra=(), **kw):
        self.out, self.extra = (code, json.loads(body) if isinstance(body, str) and body.startswith("{") else body), list(extra)


def call(path, method="GET", cookie="", body=None, ip="45.33.1.9"):
    h = H(f"/a/Hard000000{path}", method, cookie, json.dumps(body or {}).encode(), ip)
    S.alb_http(h, method)
    return h.out[0], h.out[1], h.extra


class Base(unittest.TestCase):
    def setUp(self):
        self.d0 = S.ALB["d"]
        S.ALB["d"] = {ID: {"id": ID, "code": "Hard000000", "name": "台北", "dir": "a", "exp": 0, "k": "0" * 32, "dev": 0,
                           "pw": pwrec(PW), "devs": {}, "ban": [], "talk": True}}
        for d in (S.ALB_FAILS, S.ALB_PWALL, S.ALB_MISS, S.ALB_BAN, S.ALB_HITS):
            d.clear()
        self.p = [mock.patch.object(S, "alb_save", lambda d: S.ALB.__setitem__("d", d)),
                  mock.patch.object(S.COL, "add_event"), mock.patch.object(S.time, "sleep", lambda s: None)]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()
        S.ALB["d"] = self.d0
        for d in (S.ALB_FAILS, S.ALB_PWALL, S.ALB_MISS, S.ALB_BAN, S.ALB_HITS):
            d.clear()


class Guess(Base):
    def test_ipv6_two_layers(self):
        for i in range(5):                                       # 同一段 /64：照舊 5 次
            self.assertEqual(call("/open", "POST", body={"pw": "0000"}, ip="2a01:4f8:1:1::/64")[0], 401)
        self.assertEqual(call("/open", "POST", body={"pw": PW}, ip="2a01:4f8:1:1::/64")[0], 429)
        self.assertEqual(call("/open", "POST", body={"pw": PW}, ip="2a01:4f8:1:2::/64")[0], 200)   # 同一段 /48 的別人不受影響
        for i in range(15):                                      # 同一段 /48 換不同的 /64：加起來 20 次才擋
            self.assertEqual(call("/open", "POST", body={"pw": "0000"}, ip=f"2a01:4f8:1:{i + 10:x}::/64")[0], 401)
        self.assertEqual(call("/open", "POST", body={"pw": PW}, ip="2a01:4f8:1:99::/64")[0], 429)
        self.assertEqual(call("/open", "POST", body={"pw": PW}, ip="2a01:4f8:2:0::/64")[0], 200)   # 別段 /48 不受影響

    def test_body_read_before_queue(self):
        seen = []
        orig = H.read_body
        H.read_body = lambda self, n: (seen.append(S.ALB_PW_SEM._value), orig(self, n))[1]
        try:
            call("/open", "POST", body={"pw": PW})
        finally:
            H.read_body = orig
        self.assertEqual(seen, [2])                              # 收內容時還沒佔算密碼的位子（慢慢送的連線佔不住）

    def test_known_device_passes_pause(self):
        for i in range(30):
            call("/open", "POST", body={"pw": "0000"}, ip=f"45.33.{i}.9")
        tok = "cd" * 16
        S.ALB["d"][ID]["devs"][S.alb_dev_hash(tok)] = {"n": "x", "t0": 1, "t": 1, "c": 1}
        self.assertEqual(call("/open", "POST", cookie=f"vsad_{ID}={tok}", body={"pw": PW}, ip="45.34.0.1")[0], 200)
        self.assertEqual(call("/open", "POST", cookie=f"vsad_{ID}={'ef' * 16}", body={"pw": PW}, ip="45.34.0.2")[0], 429)

    def test_known_device_counted_everywhere(self):
        tok = "cd" * 16
        S.ALB["d"][ID]["devs"][S.alb_dev_hash(tok)] = {"n": "x", "t0": 1, "t": 1, "c": 1}
        for i in range(5):                                       # 同一個手機代碼從不同地方猜
            self.assertEqual(call("/open", "POST", cookie=f"vsad_{ID}={tok}", body={"pw": "0000"}, ip=f"46.0.{i}.1")[0], 401)
        self.assertEqual(call("/open", "POST", cookie=f"vsad_{ID}={tok}", body={"pw": PW}, ip="46.0.9.1")[0], 429)

    def test_album_wide_pause_and_event(self):
        for i in range(30):
            self.assertEqual(call("/open", "POST", body={"pw": "0000"}, ip=f"45.33.{i}.9")[0], 401)
        S.COL.add_event.assert_called_once()
        kind, text = S.COL.add_event.call_args[0]
        self.assertEqual(kind, "warn"); self.assertTrue(text.startswith("相簿亂試：") and "台北" in text)
        code, out, _ = call("/open", "POST", body={"pw": PW}, ip="45.34.0.1")
        self.assertEqual(code, 429); self.assertIn("分鐘後再試", out["message"])
        self.assertEqual(call("/open", "POST", body={"pw": PW}, ip="192.168.1.5")[0], 200)   # 主人在區網照樣進得去
        self.assertEqual(S.COL.add_event.call_count, 1)

    def test_busy_when_two_are_hashing(self):
        S.ALB_PW_SEM.acquire(); S.ALB_PW_SEM.acquire()
        try:
            code, out, _ = call("/open", "POST", body={"pw": PW})
        finally:
            S.ALB_PW_SEM.release(); S.ALB_PW_SEM.release()
        self.assertEqual(code, 429)
        self.assertFalse(any(S.ALB_FAILS.values()))             # 沒算到的不扣次數
        self.assertEqual(call("/open", "POST", body={"pw": PW})[0], 200)

    def test_flood_cannot_wipe_own_record(self):
        for i in range(5):
            call("/open", "POST", body={"pw": "0000"})
        now = time.time()
        for i in range(6000):
            S.ALB_FAILS[("other", f"10.{i}")] = [now]
        call("/open", "POST", body={"pw": "0000"}, ip="45.99.0.1")   # 觸發清理
        self.assertEqual(call("/open", "POST", body={"pw": PW})[0], 429)


class Cookie(Base):
    def test_weird_cookie_no_error(self):
        for v in ("9999999999é.x", "９９９９.x", "99999999999999999999.x"):
            code, out, _ = call("/m", cookie=f"{S.alb_cookie_name(S.ALB['d'][ID])}={v}")
            self.assertEqual(code, 401)

    def test_weird_own_no_error(self):
        code, _, _ = call("/i/0123456789ab/s?own=9999999999%C3%A9.x")
        self.assertEqual(code, 401)

    def test_own_only_small_and_large(self):
        a = S.ALB["d"][ID]
        own = S.alb_own_val(a, time.time() + 60)
        for k in "qvmd":
            self.assertEqual(call(f"/i/0123456789ab/{k}?own={own}")[0], 401, k)


class Gate(Base):
    def test_private_gate_flag(self):
        code, out, _ = call("/m")
        self.assertEqual(code, 401); self.assertNotIn("pv", out)
        S.ALB["d"][ID]["private"] = True
        code, out, _ = call("/m")
        self.assertEqual(code, 401); self.assertTrue(out["pv"])   # 門口寫「私人相簿」


class Probe(Base):
    def test_same_fake_code_many_times(self):
        for _ in range(29):                                      # 一直對同一個假網址輸密碼
            S.alb_http(H("/a/Nope000000/open", "POST", body=b"{}", ip="45.40.0.1"), "POST")
        self.assertFalse(S.ALB_BAN)
        S.alb_http(H("/a/Nope000000/open", "POST", body=b"{}", ip="45.40.0.1"), "POST")
        self.assertTrue(S.ALB_BAN)
        S.COL.add_event.assert_called_once()

    def test_ipv6_probe_two_layers(self):
        for i in range(5):
            S.alb_http(H(f"/a/Nope00000{i}/m", ip="2a01:4f8:5:1::/64"), "GET")
        self.assertIn("2a01:4f8:5:1::/64", S.ALB_BAN)
        self.assertNotIn("2a01:4f8:5::/48", S.ALB_BAN)
        S.ALB_BAN.clear(); S.ALB_MISS.clear(); S.ALB_HITS.clear()
        for i in range(20):                                      # 每段 /64 只試 1 個，整段 /48 加起來 20 個才封整段
            S.alb_http(H(f"/a/Nope0000{i:02d}/m", ip=f"2a01:4f8:5:{i + 1:x}::/64"), "GET")
        self.assertIn("2a01:4f8:5::/48", S.ALB_BAN)

    def test_withdrawn_album_polling_not_banned(self):
        for _ in range(60):                                      # 收回的相簿朋友頁還開著，一直問也不算亂試
            S.alb_http(H("/a/Nope000000/m", ip="45.41.0.1"), "GET")
            S.alb_http(H("/a/Nope000000/access", ip="45.41.0.1"), "GET")
        self.assertFalse(S.ALB_BAN)


class Talk(Base):
    def test_made_up_device_token(self):
        a = S.ALB["d"][ID]
        exp = int(time.time()) + 3600
        ck = f"{S.alb_cookie_name(a)}={S.alb_cookie_val(a, exp)}; vsad_{ID}={'ab' * 16}"
        code, _, _ = call("/talk", "POST", cookie=ck, body={"i": "x", "lk": 1})
        self.assertEqual(code, 403)


class UpDir(unittest.TestCase):
    def test_symlinked_folder_refused(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as other:
            os.symlink(other, os.path.join(d, S.ALB_UPDIR))
            self.assertIsNone(S.alb_up_dirfd(d, "阿明"))
            self.assertEqual(os.listdir(other), [])

    def test_symlinked_sub_refused(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as other:
            os.mkdir(os.path.join(d, S.ALB_UPDIR))
            os.symlink(other, os.path.join(d, S.ALB_UPDIR, "阿明"))
            self.assertIsNone(S.alb_up_dirfd(d, "阿明"))

    def test_makes_folders(self):
        with tempfile.TemporaryDirectory() as d:
            fd = S.alb_up_dirfd(d, "阿明")
            self.assertIsNotNone(fd); os.close(fd)
            self.assertTrue(os.path.isdir(os.path.join(d, S.ALB_UPDIR, "阿明")))


class NoSameName(unittest.TestCase):
    def test_no_duplicate_functions(self):
        """include() 載入的檔共用同一組名字：同一個函式名稱定義兩次，後面的會蓋掉前面的（以前差點因此上傳出錯）"""
        import ast
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        seen, dup = {}, []
        for f in ("sentinel.py", "pair.py", "download.py", "guard.py", "backup.py", "notes.py", "photo.py", "album.py", "adblock.py", "fly.py"):
            with open(os.path.join(root, f), encoding="utf-8") as fh:
                for n in ast.parse(fh.read()).body:
                    if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                        if n.name in seen:
                            dup.append(f"{n.name}：{seen[n.name]}、{f}")
                        seen[n.name] = f
        self.assertEqual(dup, [])


if __name__ == "__main__":
    unittest.main()
