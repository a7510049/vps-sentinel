"""有人亂試相簿網址：同一個來源 10 分鐘試了 5 個不存在的就擋 30 分鐘、記一筆；主人、區網不算；過期的相簿寫哪天到期"""
import json
import time
import unittest
from unittest import mock

from test_passkey import load_sentinel

S = load_sentinel()


class H:
    def __init__(self, path, ip="45.33.1.9"):
        self.path, self.ip, self.headers, self.out = path, ip, {"Host": "example.test"}, None

    def client_ip(self):
        return self.ip

    def https(self):
        return False

    def send(self, code, body="", ctype=None, **kw):
        self.out = (code, body if isinstance(body, str) else body.decode("utf-8", "replace"), ctype)


def get(path, ip="45.33.1.9"):
    h = H(path, ip)
    S.alb_http(h, "GET")
    return h.out


class Probe(unittest.TestCase):
    def setUp(self):
        S.ALB_MISS.clear(); S.ALB_BAN.clear()
        self.sleep = mock.patch.object(S.time, "sleep", lambda s: None); self.sleep.start()
        self.ev = mock.patch.object(S.COL, "add_event"); self.add = self.ev.start()
        self.d0 = S.ALB["d"]
        S.ALB["d"] = {"x1": {"id": "x1", "code": "Exp0000000", "name": "舊的", "dir": "a", "exp": time.time() - 86400},
                      "x2": {"id": "x2", "code": "Live000000", "name": "還在", "dir": "b", "exp": 0, "pw": {"s": "00", "h": "00"}}}

    def tearDown(self):
        self.sleep.stop(); self.ev.stop(); S.ALB["d"] = self.d0
        S.ALB_MISS.clear(); S.ALB_BAN.clear()

    def test_ban_after_five(self):
        for i in range(4):
            self.assertEqual(get(f"/a/Nope00000{i}/m")[0], 404)
        self.assertEqual(get("/a/Nope000000/m")[0], 404)        # 同一個再試不算新的
        self.assertFalse(self.add.called)
        self.assertEqual(get("/a/Nope000009/m")[0], 404)
        self.add.assert_called_once()
        kind, text = self.add.call_args[0]
        self.assertEqual(kind, "warn"); self.assertTrue(text.startswith("相簿亂試："))
        code, body, _ = get("/a/Live000000/m")                   # 擋住期間真的相簿也打不開
        self.assertEqual(code, 429); self.assertEqual(json.loads(body)["block"], 30)
        self.assertEqual(get("/a/Live000000")[0], 200)           # 網頁照樣給（才看得到說明）
        self.assertEqual(get("/a/Live000000/m", ip="45.33.2.7")[0], 401)   # 別人不受影響

    def test_bad_format_page_and_counts(self):
        code, body, ctype = get("/a/abc")
        self.assertEqual(code, 404); self.assertIn("text/html", ctype); self.assertIn("album.js", body)
        self.assertEqual(get("/a/x.php")[0], 404)
        for p in ("/a/b", "/a/c/d", "/a/../etc"):
            get(p)
        self.assertEqual(get("/a/Live000000/m")[0], 429)

    def test_owner_and_lan_not_counted(self):
        for ip in ("127.0.0.1", "192.168.1.5"):
            for i in range(8):
                get(f"/a/Nope00000{i}/m", ip=ip)
        self.assertFalse(self.add.called)
        self.assertEqual(S.ALB_BAN, {})

    def test_expired_says_date_not_counted(self):
        for _ in range(6):
            code, body, _ = get("/a/Exp0000000/m")
            self.assertEqual(code, 404)
            self.assertGreater(json.loads(body).get("exp", 0), 0)
        self.assertNotIn("exp", json.loads(get("/a/Gone000000/m")[1]))   # 收回的、從來沒有的不分開說
        self.assertFalse(self.add.called)

    def test_ban_ends(self):
        S.ALB_BAN["45.33.1.9"] = time.time() - 1
        self.assertEqual(get("/a/Live000000/m")[0], 401)


if __name__ == "__main__":
    unittest.main()
