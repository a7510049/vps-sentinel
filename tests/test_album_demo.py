"""相簿範例預覽：只有主人拿得到連結（十分鐘、只能開一次）；開了以後清單換成假資料、能開的全開；按讚留言只記在這次預覽、上傳刪除都不做；不佔裝置名額、不算次數；朋友的連結永遠拿到真的"""
import json
import time
import unittest
from unittest import mock

from test_passkey import load_sentinel

S = load_sentinel()
ID, CODE = "zz_demo", "Demo000000"


class H:
    def __init__(self, path, method="GET", cookie="", body=b"", ctype="application/json"):
        self.path, self.body, self.out, self.extra = path, body, None, []
        self.headers = {"Host": "example.test", "Cookie": cookie, "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)",
                        "Content-Length": str(len(body)), "Content-Type": ctype}

    def client_ip(self):
        return "45.33.1.9"

    def https(self):
        return False

    def read_body(self, n):
        return self.body

    def jbody(self, raw):
        return json.loads(raw or b"{}")

    def send(self, code, body="", ctype=None, extra=(), **kw):
        self.out, self.extra = (code, json.loads(body) if isinstance(body, str) and body.startswith("{") else body), list(extra)


def call(path, method="GET", cookie="", body=None, ctype="application/json", page=None):
    h = H(f"/a/{CODE}{path}", method, cookie, json.dumps(body or {}).encode(), ctype)
    if page is not None:
        h.headers["X-Preview-Page"] = page
    S.alb_http(h, method)
    cks = {v.split("=")[0]: v.split(";")[0] for k, v in h.extra if k == "Set-Cookie"}
    return h.out[0], h.out[1], cks, dict(h.extra)


def fake_manifest(a, th):
    ph = [{"i": f"{k:012x}", "w": 4, "h": 3, "x": {"mk": "真的"}, "g": [1, 2, None, None]} for k in range(10)]
    ph.append({"i": "f" * 12, "w": 4, "h": 3, "x": {}, "o": 1, "u": "正式名字", "ub": "正式名字", "um": 1})
    return {"ok": True, "name": a["name"], "dl": a.get("dl", 0), "loc": a.get("loc"), "talk": a.get("talk"), "up": a.get("up", 0), "photos": ph, "intro": a.get("intro", "")}


class Demo(unittest.TestCase):
    def setUp(self):
        self.d0, self.t0 = S.ALB["d"], S.ALB.get("talk")
        S.ALB["d"] = {ID: {"id": ID, "code": CODE, "name": "台北", "dir": "a", "exp": 0, "k": "1" * 32, "dev": 1, "loc": False,
                           "dl": 0, "talk": False, "up": 0, "devs": {}, "ban": []}}
        S.ALB_FAILS.clear(); S.ALB_DEMO.clear(); S.ALB_DEMO_USED.clear()
        self.p = [mock.patch.object(S, "alb_save", lambda d: S.ALB.__setitem__("d", d)), mock.patch.object(S.COL, "add_event"),
                  mock.patch.object(S, "alb_manifest", fake_manifest), mock.patch.object(S, "alb_talk_save"), mock.patch.object(S, "alb_map_cities", lambda g: []),
                  mock.patch.object(S, "alb_index", lambda a, scan=True: {"order": [f"{k:012x}" for k in range(10)]})]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()
        S.ALB["d"] = self.d0
        S.ALB_FAILS.clear(); S.ALB_DEMO.clear(); S.ALB_DEMO_USED.clear()

    def a(self):
        return S.ALB["d"][ID]

    def open_demo(self):
        code, out = S.alb_api({"action": "demo", "id": ID})
        self.assertEqual(code, 200)
        url = out["url"]
        self.assertTrue(url.startswith(f"/a/{CODE}/demo?t="))
        code, _, cks, ex = call(url[len(f"/a/{CODE}"):])
        self.assertEqual((code, ex.get("Location")), (302, f"/a/{CODE}/preview"))
        self.assertIn(f"Path=/a/{CODE}/preview;", ex["Set-Cookie"])
        self.assertEqual(set(cks), {"vsdm_" + ID})                         # 只發預覽代碼：不發密碼通行證、不發裝置代碼
        return url, "; ".join(cks.values())

    def test_link_once_and_only_owner(self):
        url, ck = self.open_demo()
        self.assertEqual(call(url[len(f"/a/{CODE}"):])[0], 403)          # 同一個連結第二次：失效
        self.assertEqual(call("/demo?t=123.abc")[0], 403)                  # 亂打的
        self.assertEqual(call("/demo")[0], 403)
        exp = int(time.time()) - 5                                          # 過期的（簽章對也不行）
        self.assertEqual(call(f"/demo?t={S.alb_demo_val(self.a(), exp)}")[0], 403)
        far = int(time.time()) + 86400                                      # 簽得對但時間拉太長
        self.assertEqual(call(f"/demo?t={S.alb_demo_val(self.a(), far)}")[0], 403)

    def test_demo_manifest_all_on_and_friend_gets_real(self):
        _, ck = self.open_demo()
        code, m, _, _ = call("/preview/m", cookie=ck)
        self.assertEqual(code, 200)
        self.assertTrue(m["demo"] and m["talk"] and m["loc"])
        self.assertEqual((m["dl"], m["up"]), (2, max(S.ALB_UPS)))
        ph = [p for p in m["photos"] if not p.get("o")]
        self.assertTrue(all(p["x"].get("md") and p["x"]["mk"] != "真的" and p.get("p") for p in ph))
        self.assertTrue(m["wx"] and m["gb"] and m["places"])
        self.assertTrue(any(p.get("u") for p in ph))
        self.assertEqual(self.a()["devs"], {})                              # 不記進看過的裝置
        self.assertFalse(self.a().get("views"))
        code, f, cks, _ = call("/m")                                         # 朋友（沒有預覽代碼）：真的、名額照算
        self.assertEqual(code, 200)
        self.assertNotIn("demo", f)
        self.assertEqual(f["photos"][0]["x"]["mk"], "真的")
        self.assertEqual(f["dl"], 0)
        fake = "vsdm_" + ID + "=" + "0" * 32                                 # 自己編的預覽代碼：不算，也不會拿到假資料
        code, out, _, _ = call("/preview/m", cookie=fake + "; " + cks.get("vsad_" + ID, ""))
        self.assertEqual((code, out.get("photos")), (403, None))

    def test_same_browser_keeps_real_and_preview_separate(self):
        _, preview = self.open_demo()
        code, real, cookies, _ = call("/m", cookie=preview)  # 舊版的預覽 cookie 也可能跟著正式入口送來
        self.assertEqual(code, 200)
        self.assertNotIn("demo", real)
        self.assertEqual(real["photos"][0]["x"]["mk"], "真的")
        both = preview + "; " + cookies["vsad_" + ID]
        self.assertTrue(call("/preview/m", cookie=both)[1]["demo"])
        self.assertNotIn("demo", call("/m", cookie=both)[1])
        self.assertEqual(call("/talk", "POST", both, {"like": True})[0], 403)
        S.ALB_DEMO.clear()
        self.assertEqual(call("/preview/m", cookie=both)[0], 403)
        self.assertEqual(call("/preview/m", cookie=cookies["vsad_" + ID])[0], 403)
        self.assertEqual(call("/preview/access", cookie=both)[0], 403)
        self.assertEqual(call("/preview/k", cookie=both)[0], 403)
        self.assertEqual(call("/preview/talk", "POST", both, {"like": True})[0], 403)
        self.assertEqual(call("/m", cookie=both)[0], 200)
        self.assertEqual(len(self.a()["devs"]), 1)

    def test_preview_does_not_unlock_normal_album(self):
        self.a()["pw"] = "secret"
        _, ck = self.open_demo()
        self.assertTrue(call("/preview/m", cookie=ck)[1]["demo"])
        self.assertEqual(call("/m", cookie=ck)[0], 401)
        self.assertEqual(call("/k", cookie=ck)[0], 401)
        self.assertEqual(call("/preview/m")[0], 403)
        self.assertEqual(self.a()["devs"], {})

    def test_talk_not_saved_and_upload_refused(self):
        _, ck = self.open_demo()
        talk0 = json.dumps(S.ALB.get("talk"), sort_keys=True, default=str)
        m = call("/preview/m", cookie=ck)[1]
        p = m["photos"][1]
        code, out, _, _ = call("/preview/talk", "POST", ck, {"i": p["i"], "like": True})
        self.assertEqual(code, 200); self.assertTrue(out["me"]); self.assertEqual(out["lk"], (p.get("lk") or 0) + (0 if p.get("me") else 1))
        code, out, _, _ = call("/preview/talk", "POST", ck, {"i": p["i"], "n": "我", "s": "好看"})
        self.assertEqual(code, 200)
        self.assertTrue(any(c.get("s") == "好看" for c in out["cm"]))
        code, out, _, _ = call("/preview/talk", "POST", ck, {"i": p["i"], "n": "我", "s": "看 https://x.example"})
        self.assertNotEqual(code, 200)                                     # 規則跟真的一樣
        self.assertEqual(json.dumps(S.ALB.get("talk"), sort_keys=True, default=str), talk0)   # 真的留言沒動
        S.alb_talk_save.assert_not_called()
        self.assertTrue(any(c.get("s") == "好看" for c in [c for q in call("/preview/m", cookie=ck)[1]["photos"] if q["i"] == p["i"] for c in q.get("cm") or []]))
        code, out, _, _ = call("/preview/up", "POST", ck, {}, ctype="multipart/form-data; boundary=x")
        self.assertEqual(code, 403); self.assertIn("上傳", out["message"])
        code, out, _, _ = call("/preview/up", "POST", ck, {"i": p["i"]})
        self.assertEqual(code, 403); self.assertIn("刪除", out["message"])
        self.assertEqual(call("/preview/snap", "POST", ck, {})[1]["lock"], False)   # 截圖鎖不會鎖到主人
        self.assertEqual(self.a()["devs"], {})

    def test_preview_interactions_are_per_page(self):
        _, ck = self.open_demo()
        first, second = "1" * 32, "2" * 32
        def manifest(page):
            return call("/preview/m", cookie=ck, page=page)[1]
        def post(page, **q):
            return call("/preview/talk", "POST", ck, q, page=page)[0]
        base = manifest(first)
        self.assertFalse({"u", "ub", "um"} & base["photos"][-1].keys())
        pid = base["photos"][0]["i"]
        self.assertEqual(post(first, i=pid, like=True), 200)
        self.assertEqual(post(first, i=pid, rx=next(iter(S.ALB_RX))), 200)
        for target in (pid, S.ALB_GB):
            self.assertEqual(post(first, i=target, n="舊名字", s="測試留言"), 200)
        current = manifest(first)
        self.assertTrue(current["photos"][0]["me"] and current["photos"][0]["mr"])
        self.assertEqual(current["gb"][-1]["n"], "舊名字")
        self.assertEqual(current["photos"][0]["cm"][-1]["n"], "舊名字")
        fresh = manifest(second)
        self.assertEqual(fresh["gb"], base["gb"])
        self.assertEqual(fresh["photos"][0], base["photos"][0])
        self.assertEqual(post(second, i=S.ALB_GB, n="另一頁", s="保留"), 200)
        self.assertEqual(call("/preview/reset", "POST", ck, page=first)[0], 200)
        self.assertEqual(post(first, i=pid, like=True), 409)
        self.assertEqual(manifest(second)["gb"][-1]["n"], "另一頁")
        self.assertEqual(manifest(first)["gb"], base["gb"])
        S.alb_talk_save.assert_not_called()

    def test_ended_preview_never_takes_a_slot(self):
        for pw in ("", "secret"):
            with self.subTest(pw=pw):
                self.a().update(pw=pw, devs={}, views=0); S.ALB_DEMO.clear(); S.ALB_DEMO_USED.clear()
                _, ck = self.open_demo()
                self.assertEqual(call("/preview/m", cookie=ck)[0], 200)              # 有密碼也不用另外輸入
                S.ALB_DEMO.clear()                                           # 主機重開：預覽沒了，瀏覽器還帶著代碼
                code, out, cks, _ = call("/preview/m", cookie=ck)
                self.assertEqual((code, out["demo"]), (403, True))            # 有密碼的也先說預覽結束
                self.assertEqual(cks.get("vsdm_" + ID), "vsdm_" + ID + "=")   # 清掉預覽代碼
                self.assertEqual((self.a()["devs"], self.a().get("views", 0)), ({}, 0))
                code, _, fck, _ = call("/m")                                 # 朋友照常進得去（名額 1 台沒被佔）
                if not pw:
                    self.assertEqual(code, 200)

    def test_key_change_ends_preview(self):
        _, ck = self.open_demo()
        self.assertTrue(call("/preview/m", cookie=ck)[1].get("demo"))
        self.a()["k"] = "2" * 32                                            # 換密碼、改私人分享會換鑰匙
        self.assertEqual(call("/preview/m", cookie=ck)[0], 403)

    def test_reply_must_exist_and_cap(self):
        _, ck = self.open_demo()
        p = call("/preview/m", cookie=ck)[1]["photos"][2]
        out = call("/preview/talk", "POST", ck, {"i": p["i"], "n": "我", "s": "嗨", "re": "<img src=x>"})[1]
        self.assertNotIn("r", [c for c in out["cm"] if c.get("me")][-1])
        mine = [c for c in out["cm"] if c.get("me")][-1]["id"]
        out = call("/preview/talk", "POST", ck, {"i": p["i"], "n": "我", "s": "回你", "re": mine})[1]
        self.assertEqual([c for c in out["cm"] if c.get("me")][-1]["r"], mine)
        with mock.patch.object(S, "ALB_DEMO_CMMAX", 2):
            self.assertEqual(call("/preview/talk", "POST", ck, {"i": p["i"], "n": "我", "s": "第三則"})[0], 429)

    def test_downloads_keep_album_location_setting(self):
        _, ck = self.open_demo()
        seen, real = [], S.alb_dev_check
        with mock.patch.object(S, "alb_dev_check", lambda h, a, r: seen.append((a.get("loc"), a.get("dl"))) or real(h, a, r)):
            self.assertTrue(call("/preview/m", cookie=ck)[1]["loc"])                # 畫面照樣有定位
        self.assertEqual(seen, [(False, 2)])
        seen = [s for s, _ in seen]
        self.assertFalse(seen[0])                                           # 相簿關了地點：預覽裡下載的原檔照樣去掉定位

    def test_session_expires(self):
        _, ck = self.open_demo()
        for d in S.ALB_DEMO.values():
            d["t"] = time.time() - 1
        code, out, _, _ = call("/preview/m", cookie=ck)
        self.assertEqual((code, out.get("demo")), (403, True))             # 到時間：告訴主人預覽結束了
        self.assertEqual(self.a()["devs"], {})


if __name__ == "__main__":
    unittest.main()
