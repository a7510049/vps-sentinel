"""名額滿了請求放行：名額滿的裝置拿得到代碼、可以請求（一小時一次、被拒絕一天內不能再送、同一來源一小時 5 次），主人放行就進得去、拒絕就看到沒放行；踢掉的記名字、可以恢復"""
import json
import time
import unittest
from unittest import mock

from test_passkey import load_sentinel

S = load_sentinel()
ID = "zz_req"


class H:
    def __init__(self, path, method="GET", cookie="", body=b"", ip="45.33.1.9", ua="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)"):
        self.path, self.ip, self.body, self.out, self.extra = path, ip, body, None, []
        self.headers = {"Host": "example.test", "Cookie": cookie, "User-Agent": ua, "Content-Length": str(len(body))}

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
    h = H(f"/a/Req0000000{path}", method, cookie, json.dumps(body or {}).encode(), ip)
    S.alb_http(h, method)
    ck = next((v.split(";")[0] for k, v in h.extra if k == "Set-Cookie" and v.startswith("vsad_")), "")
    return h.out[0], h.out[1], ck


class Req(unittest.TestCase):
    def setUp(self):
        self.d0 = S.ALB["d"]
        S.ALB["d"] = {ID: {"id": ID, "code": "Req0000000", "name": "台北", "dir": "a", "exp": 0, "k": "0" * 32, "dev": 1, "loc": False,
                           "devs": {"old": {"n": "Mac・Safari", "t0": 1, "t": 1, "c": 1}}, "ban": []}}
        S.ALB_FAILS.clear()
        self.p = [mock.patch.object(S, "alb_save", lambda d: S.ALB.__setitem__("d", d)), mock.patch.object(S.COL, "add_event")]
        for x in self.p:
            x.start()
        self.add = self.p[1].new if hasattr(self.p[1], "new") else None

    def tearDown(self):
        for x in self.p:
            x.stop()
        S.ALB["d"] = self.d0
        S.ALB_FAILS.clear()

    def a(self):
        return S.ALB["d"][ID]

    def test_full_then_request_allow(self):
        code, out, ck = call("/m")
        self.assertEqual(code, 403); self.assertTrue(out["full"]); self.assertEqual(out["req"], ""); self.assertTrue(ck)
        code, out, _ = call("/req", "POST", ck, {"i": {"m": "iPhone<b>", "os": "iOS 18"}})
        self.assertEqual((code, out["st"]), (200, "wait"))
        S.COL.add_event.assert_called_once()
        kind, text = S.COL.add_event.call_args[0]
        self.assertTrue(text.startswith("相簿請求：") and "台北" in text and "<" not in text)
        call("/req", "POST", ck, {})                               # 一小時內再按：不重送通知
        self.assertEqual(S.COL.add_event.call_count, 1)
        self.assertEqual(call("/m", cookie=ck)[1]["req"], "wait")
        _, lst = S.alb_api({"action": "devs", "id": ID})
        self.assertEqual(len(lst["reqs"]), 1); self.assertEqual(lst["reqs"][0]["i"]["m"], "iPhoneb")
        th = lst["reqs"][0]["h"]
        ok, _ = S.alb_edit({"id": ID, "allow": th})
        self.assertTrue(ok)
        self.assertNotIn(th, self.a().get("req", {}))
        self.assertEqual(self.a()["devs"][th]["ok"], 1)
        with mock.patch.object(S, "alb_manifest", lambda a, th: {"ok": True}):
            self.assertEqual(call("/m", cookie=ck)[0], 200)          # 放行了：進得去（超過名額也可以）

    def test_deny(self):
        _, _, ck = call("/m")
        call("/req", "POST", ck, {})
        th = S.alb_api({"action": "devs", "id": ID})[1]["reqs"][0]["h"]
        S.alb_edit({"id": ID, "deny": th})
        self.assertEqual(call("/m", cookie=ck)[1]["req"], "no")
        code, out, _ = call("/req", "POST", ck, {})
        self.assertEqual((code, out["st"]), (429, "no"))
        self.assertEqual(S.alb_api({"action": "devs", "id": ID})[1]["reqs"], [])

    def test_need_cookie_and_rate(self):
        self.assertEqual(call("/req", "POST", "", {})[0], 403)      # 沒有裝置代碼不能請求
        cks = [call("/m")[2] for _ in range(7)]
        codes = [call("/req", "POST", c, {})[0] for c in cks]
        self.assertEqual(codes[:5], [200] * 5); self.assertEqual(codes[5:], [429, 429])   # 同一來源一小時 5 次
        self.assertEqual(S.COL.add_event.call_count, 5)

    def test_password_album_needs_password(self):
        self.a()["pw"] = {"s": "00", "h": "00"}
        _, _, ck = call("/m")
        self.assertEqual(call("/req", "POST", ck or "vsad_zz_req=" + "a" * 32, {})[0], 403)

    def test_kick_keeps_name_and_unban(self):
        S.alb_edit({"id": ID, "kick": "old"})
        bans = S.alb_api({"action": "devs", "id": ID})[1]["bans"]
        self.assertEqual((bans[0]["h"], bans[0]["n"]), ("old", "Mac・Safari"))
        S.alb_edit({"id": ID, "unban": "old"})
        lst = S.alb_api({"action": "devs", "id": ID})[1]
        self.assertEqual(lst["bans"], []); self.assertNotIn("old", self.a()["ban"])

    def test_banned_cannot_request(self):
        S.alb_edit({"id": ID, "kick": "old"})
        self.a()["dev"] = 0
        tok = "b" * 32
        self.a()["ban"].append(S.alb_dev_hash(tok))
        self.assertEqual(call("/req", "POST", f"vsad_{ID}={tok}", {})[0], 403)


if __name__ == "__main__":
    unittest.main()
