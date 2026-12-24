"""相簿分享：選資料夾、做連結、相機資訊和地點、密碼、拿掉定位、打包下載、收回。只用 Python 內建模組。"""
import base64
import http.client
import io
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time
import unittest
import urllib.parse
import zipfile

from seal_util import seal_mod
from test_smoke import TOKEN, Server

# 8×6 的小 JPEG（ffmpeg 做的），測試時在前面塞自己寫的 EXIF
JPG = base64.b64decode("/9j/4AAQSkZJRgABAgAAAQABAAD//gAQTGF2YzYwLjMxLjEwMgD/2wBDAAgQEBMQExYWFhYWFhoYGhsbGxoaGhobGxsdHR0iIiIdHR0bGx0dICAiIiUmJSMjIiMmJigoKDAwLi44ODpFRVP/"
                       "xABMAAEBAAAAAAAAAAAAAAAAAAAABgEBAQAAAAAAAAAAAAAAAAAABQYQAQAAAAAAAAAAAAAAAAAAAAARAQAAAAAAAAAAAAAAAAAAAAD/wAARCAAGAAgDASIAAhEAAxEA/9oADAMBAAIRAxEAPwCdAVQB/9k=")


def img_wh(b):
    """圖片的寬高：JPEG 看 SOF0，WebP 看 VP8／VP8L／VP8X 檔頭"""
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        t = b[12:16]
        if t == b"VP8 ":
            w, h = struct.unpack("<HH", b[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if t == b"VP8L":
            v = int.from_bytes(b[21:25], "little")
            return (v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1
        if t == b"VP8X":
            return int.from_bytes(b[24:27], "little") + 1, int.from_bytes(b[27:30], "little") + 1
        raise AssertionError(f"認不得的 WebP：{t!r}")
    i = b.index(b"\xff\xc0")
    h, w = struct.unpack(">HH", b[i + 5:i + 9])
    return w, h


def tiff(ifd0, exif, gps):
    """小端序 TIFF：IFD0（帶 Exif、GPS 的指標）、Exif、GPS 三組"""
    out = bytearray(b"II*\x00\x08\x00\x00\x00")

    def put(entries, at):
        """回傳 (IFD 那一段, 放在後面的值)"""
        n = len(entries)
        head = bytearray(struct.pack("<H", n))
        data = bytearray()
        vat = at + 2 + n * 12 + 4
        for tag, typ, val in sorted(entries, key=lambda e: e[0]):
            if typ == 2:
                raw = val.encode() + b"\x00"
                cnt = len(raw)
            elif typ == 3:
                raw, cnt = struct.pack("<H", val), 1
            elif typ == 4:
                raw, cnt = struct.pack("<I", val), 1
            elif typ == 5:
                vs = val if isinstance(val, list) else [val]
                raw, cnt = b"".join(struct.pack("<II", *v) for v in vs), len(vs)
            elif typ == 1:
                raw, cnt = bytes(val), len(val)
            if len(raw) <= 4:
                head += struct.pack("<HHI", tag, typ, cnt) + raw.ljust(4, b"\x00")
            else:
                head += struct.pack("<HHII", tag, typ, cnt, vat + len(data))
                data += raw + (b"\x00" if len(raw) % 2 else b"")
        head += b"\x00\x00\x00\x00"
        return head, data

    # 先算各段的位置：IFD0 → Exif → GPS
    p0 = 8
    h0, d0 = put(ifd0 + [(0x8769, 4, 0), (0x8825, 4, 0)], p0)
    pe = p0 + len(h0) + len(d0)
    he, de = put(exif, pe)
    pg = pe + len(he) + len(de)
    h0, d0 = put(ifd0 + [(0x8769, 4, pe), (0x8825, 4, pg)], p0)
    hg, dg = put(gps, pg)
    out += h0 + d0 + he + de + hg + dg
    return bytes(out)


def photo(ori=1, gps=True, dt="2026:11:03 14:22:10"):
    t = tiff([(0x010F, 2, "Apple"), (0x0110, 2, "iPhone 15 Pro"), (0x0112, 3, ori), (0x0131, 2, "18.1")],
             [(0x829A, 5, (1, 120)), (0x829D, 5, (178, 100)), (0x8827, 3, 50), (0x9003, 2, dt), (0x9011, 2, "+08:00"),
              (0x920A, 5, (6765, 1000)), (0xA405, 3, 24), (0xA434, 2, "iPhone 15 Pro back triple camera 6.765mm f/1.78")],
             [(1, 2, "N"), (2, 5, [(25, 1), (2, 1), (2400, 100)]), (3, 2, "E"), (4, 5, [(121, 1), (33, 1), (4200, 100)]),
              (5, 1, [0]), (6, 5, (35, 1))] if gps else [])
    app1 = b"Exif\x00\x00" + t
    return JPG[:2] + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + JPG[2:]


ROOT_DIR = tempfile.mkdtemp()
os.makedirs(os.path.join(ROOT_DIR, "旅行", "台北"))
os.makedirs(os.path.join(ROOT_DIR, "空的"))
for i in range(3):
    with open(os.path.join(ROOT_DIR, "旅行", "台北", f"IMG_{i}.jpg"), "wb") as f:
        f.write(photo(ori=6 if i == 1 else 1, dt=f"2026:11:0{3 + i} 1{i}:00:00"))
with open(os.path.join(ROOT_DIR, "旅行", "台北", "說明.txt"), "w") as f:
    f.write("不是照片")


class Album(Server):
    ENV = {"SENTINEL_ALB_DIR": ROOT_DIR, "SENTINEL_ALB_GEO": "http://127.0.0.1:9/none", "SENTINEL_ALB_WX": "http://127.0.0.1:9/none", "SENTINEL_ALB_WX2": "http://127.0.0.1:9/none", "SENTINEL_ALB_FF": "none",
           "SENTINEL_ALB_TILE": "http://127.0.0.1:9/{z}/{x}/{y}.png"}

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(ROOT_DIR, ignore_errors=True)

    def req(self, method, path, body=None, hdr=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request(method, path, body=json.dumps(body).encode() if isinstance(body, dict) else body, headers=hdr or {})
        r = c.getresponse()
        out = r.status, r.read(), dict(r.getheaders())
        c.close()
        return out

    def call(self, body):
        s, b, _ = self.req("POST", "/api/album", body, {"X-Token": TOKEN, "Content-Type": "application/json"})
        return s, json.loads(b)

    def test_1_flow(self):
        self.assertEqual(self.req("POST", "/api/album", {"action": "list"})[0], 401)        # 要登入
        s, d = self.call({"action": "folders", "dir": ""})
        self.assertEqual(s, 200, d)
        self.assertEqual({x["name"]: x["sub"] for x in d["subs"]}, {"旅行": True, "空的": False})
        s, d = self.call({"action": "folders", "dir": "旅行/台北"})
        self.assertEqual(d["n"], 3)
        self.assertEqual(self.call({"action": "folders", "dir": "../.."})[0], 400)      # 不能跑出雲端硬碟
        self.assertEqual(self.call({"action": "add", "private": False, "dir": "空的"})[0], 400)
        s, d = self.call({"action": "add", "private": False, "dir": "旅行/台北", "name": "台北一日遊", "secs": 86400})
        self.assertEqual(s, 200, d)
        a = next(x for x in d["list"] if x["id"] == d["id"])
        self.assertEqual((a["name"], a["n"], a["pw"]), ("台北一日遊", 3, False))
        code = a["code"]
        self.assertRegex(code, r"^[A-Za-z0-9]{10}$")
        with open(os.path.join(self.tmp.name, "data", "albums.json"), "rb") as f:
            self.assertNotIn(code.encode(), f.read())                                  # 清單加密存

        s, b, h = self.req("GET", f"/a/{code}")
        self.assertEqual(s, 200)
        self.assertIn("Content-Security-Policy", h)
        self.assertIn('og:title" content="台北一日遊"', b.decode())                    # 傳到聊天室：預覽有相簿名稱、相簿自己的圖示
        self.assertRegex(b.decode(), r'og:image" content="http://127\.0\.0\.1:\d+/a/icon-512\.png')
        self.assertNotIn("lswin", b.decode())
        s, b, h = self.req("GET", f"/a/{code}?lsw=1")                                   # 剛換完語言：開場第一格就只留底色（不先閃出開場圖示）
        self.assertEqual(s, 200)
        self.assertIn('<html lang="zh-Hant" class="lswin">', b.decode())
        for u, ct in (("/a/icon.svg", "image/svg+xml"), ("/a/icon-180.png", "image/png"), ("/a/icon-512.png", "image/png")):
            s2, b2, h2 = self.req("GET", u)
            self.assertEqual((s2, h2.get("Content-Type", "").split(";")[0]), (200, ct))
        s2, css, _ = self.req("GET", "/a/album.css")                                    # 中文字型切成小塊：樣式裡寫哪些字在哪一塊，一塊一個網址
        fonts = re.findall(r"url\((/a/seed-[^)]+)\)", css.decode())
        self.assertGreater(len(fonts), 100)
        s2, b2, h2 = self.req("GET", fonts[0])
        self.assertEqual((s2, h2.get("Content-Type"), b2[:4], h2.get("Cache-Control")), (200, "font/woff2", b"wOF2", "max-age=2592000"))
        self.assertEqual(self.req("GET", "/a/seed-rg-9999.woff2")[0], 404)
        s, b, _ = self.req("GET", f"/a/{code}/m")
        m = json.loads(b)
        self.assertEqual(m["name"], "台北一日遊")
        self.assertFalse(m["protected"])
        self.assertEqual([p["n"] for p in m["photos"]], ["IMG_0.jpg", "IMG_1.jpg", "IMG_2.jpg"])   # 照拍攝時間排
        p0, p1 = m["photos"][0], m["photos"][1]
        self.assertEqual((p0["w"], p0["h"]), (8, 6))
        self.assertEqual((p1["w"], p1["h"]), (6, 8))                                   # 轉 90 度的照片寬高對調
        x = p0["x"]
        self.assertEqual((x["mk"], x["md"], x["iso"], x["f"], x["et"], x["f35"], x["dt"], x["oz"]),
                         ("Apple", "iPhone 15 Pro", 50, 1.78, [1, 120], 24, "2026:11:03 10:00:00", "+08:00"))
        self.assertIn("triple camera", x["ln"])
        self.assertAlmostEqual(p0["g"][0], 25 + 2 / 60 + 24 / 3600, places=4)
        self.assertAlmostEqual(p0["g"][1], 121 + 33 / 60 + 42 / 3600, places=4)
        self.assertEqual(p0["g"][2], 35)
        if p0.get("p"):                                                                # 地名查不到時用最近的機場城市，帶國家給城市分類
            self.assertTrue(p0["p"]["c"])
            self.assertEqual(p0["p"]["cc"], "TW")
        self.assertEqual(self.req("GET", "/a/AAAAAAAAAA/m")[0], 404)

        # 沒有 ffmpeg：瀏覽器看得了的原圖直接給；看的照片一律加密送出，直接抓網址拿到的是亂碼
        s, b, h = self.req("GET", f"/a/{code}")
        self.assertEqual(s, 200)
        self.assertIn("default-src 'none'", h.get("Content-Security-Policy", ""))
        self.assertNotIn("https:", h.get("Content-Security-Policy", ""))
        s, b, h = self.req("GET", f"/a/{code}/i/{p0['i']}/s")
        self.assertEqual(s, 200)
        self.assertNotEqual(b[:2], b"\xff\xd8")
        self.assertEqual((h["Content-Type"], h["X-Alb-T"]), ("application/octet-stream", "image/jpeg"))
        self.assertTrue(h["X-Alb-E"].startswith("0-"))
        self.assertEqual(h.get("X-Alb-Mem"), "1")
        self.assertEqual(self.req("GET", f"/a/{code}/k", hdr={"Sec-Fetch-Dest": "document", "Sec-Fetch-Site": "none"})[0], 403)
        k = json.loads(self.req("GET", f"/a/{code}/k", hdr={"Sec-Fetch-Site": "same-origin"})[1])
        self.assertEqual(k["id"], h["X-Alb-E"])
        g = seal_mod(self.conf)
        self.assertTrue(g["_seal_lib"]())
        aad = f"/a/{code}/i/{p0['i']}/s".encode()
        plain = g["_gcm"](True, base64.b64decode(k["k"]), b[:12], b[12:], aad)
        self.assertEqual(plain[:2], b"\xff\xd8")
        # 一般瀏覽器或下載工具傳 ?pl=1 不能繞過加密
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request("GET", f"/a/{code}/m?pl=1", headers={"User-Agent": "Mozilla/5.0 Chrome/130.0"})
        r = c.getresponse()
        r.read()
        ck_chr = "; ".join(x.split(";")[0] for x in r.msg.get_all("Set-Cookie"))
        c.close()
        self.assertNotIn("vsap_", ck_chr)
        s, b, h = self.req("GET", f"/a/{code}/i/{p0['i']}/s", hdr={"Cookie": ck_chr, "User-Agent": "Mozilla/5.0 Chrome/130.0"})
        self.assertEqual(h["Content-Type"], "application/octet-stream")
        # 只有 LINE 等內建瀏覽器才允許 ?pl=1 降級為一般圖片；且把 cookie 搬去一般瀏覽器依然加密
        line_ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile/15E148 Line/14.12.0"
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request("GET", f"/a/{code}/m?pl=1", headers={"User-Agent": line_ua})
        r = c.getresponse()
        r.read()
        ck = "; ".join(x.split(";")[0] for x in r.msg.get_all("Set-Cookie"))
        c.close()
        self.assertIn("vsap_", ck)
        s, b, h = self.req("GET", f"/a/{code}/i/{p0['i']}/s", hdr={"Cookie": ck, "User-Agent": line_ua})
        self.assertEqual((b[:2], h["Content-Type"]), (b"\xff\xd8", "image/jpeg"))
        s, b, h = self.req("GET", f"/a/{code}/i/{p0['i']}/s", hdr={"Cookie": ck, "User-Agent": "Mozilla/5.0 Chrome/130.0"})
        self.assertEqual(h["Content-Type"], "application/octet-stream")
        k2 = json.loads(self.req("GET", f"/a/{code}/k", hdr={"Cookie": ck, "Sec-Fetch-Site": "same-origin"})[1])
        self.assertNotEqual(k2["k"], k["k"])                                             # 每支手機的鑰匙不一樣
        s, b, h = self.req("GET", f"/a/{code}/i/{p0['i']}/o")
        self.assertIn("attachment", h["Content-Disposition"])
        with open(os.path.join(ROOT_DIR, "旅行", "台北", "IMG_0.jpg"), "rb") as f:
            self.assertEqual(b, f.read())                                              # 顯示地點：原圖原封不動

        # 藏起地點：清單沒有座標，轉檔工具不可用時不能退回原圖。
        self.assertEqual(self.call({"action": "edit", "id": a["id"], "loc": False})[0], 200)
        m = json.loads(self.req("GET", f"/a/{code}/m")[1])
        self.assertNotIn("g", m["photos"][0])
        s, b, _ = self.req("GET", f"/a/{code}/i/{p0['i']}/o")
        self.assertEqual(s, 404)
        s, b, _ = self.req("GET", f"/a/{code}/zip")
        z = zipfile.ZipFile(io.BytesIO(b))
        self.assertEqual(z.namelist(), [])

        # 不能下載
        self.call({"action": "edit", "id": a["id"], "dl": False})
        self.assertEqual(self.req("GET", f"/a/{code}/i/{p0['i']}/o")[0], 403)
        self.assertEqual(self.req("GET", f"/a/{code}/zip")[0], 403)

        # 密碼：輸對才拿得到通行證（只給這本的路徑），錯太多次先鎖住
        self.call({"action": "edit", "id": a["id"], "pw": "abcd1234"})
        self.assertEqual(self.req("GET", f"/a/{code}/k")[0], 401)
        self.assertEqual(self.req("GET", f"/a/{code}/m")[0], 401)
        self.assertNotIn("台北一日遊", self.req("GET", f"/a/{code}")[1].decode())         # 有密碼的預覽不露出名稱
        self.assertEqual(self.req("GET", f"/a/{code}/i/{p0['i']}/s")[0], 401)
        s, b, h = self.req("POST", f"/a/{code}/open", {"pw": "abcd1234"}, {"X-Forwarded-For": "1.2.3.4"})
        self.assertEqual(s, 200)
        ck = h["Set-Cookie"]
        self.assertIn(f"Path=/a/{code}", ck)
        self.assertIn("HttpOnly", ck)
        cookie = ck.split(";")[0]
        status, manifest, headers = self.req("GET", f"/a/{code}/m", hdr={"Cookie": cookie})
        self.assertEqual((status, headers["Cache-Control"]), (200, "no-store"))
        self.assertTrue(json.loads(manifest)["protected"])
        self.assertEqual(self.req("GET", f"/a/{code}/i/{p0['i']}/s", hdr={"Cookie": cookie})[0], 403)
        self.assertEqual(self.req("GET", f"/a/{code}/m", hdr={"Cookie": cookie[:-3] + "xyz"})[0], 401)
        codes = [self.req("POST", f"/a/{code}/open", {"pw": "nope"})[0] for _ in range(6)]
        self.assertEqual(codes[:5], [401] * 5)
        self.assertEqual(codes[5], 429)
        self.call({"action": "edit", "id": a["id"], "pw": "zzzz9999"})                   # 換密碼：之前的通行證失效
        self.assertEqual(self.req("GET", f"/a/{code}/m", hdr={"Cookie": cookie})[0], 401)

        # 收回：連結立刻打不開
        s, d = self.call({"action": "del", "id": a["id"]})
        self.assertEqual(s, 200)
        self.assertEqual(self.req("GET", f"/a/{code}/m")[0], 404)
        self.assertEqual(self.call({"action": "list"})[1]["list"], [])

    def test_password_no_decrypted_cache(self):
        status, d = self.call({"action": "add", "private": False, "dir": "旅行/台北", "pw": "example123"})
        self.assertEqual(status, 200)
        self.addCleanup(self.call, {"action": "del", "id": d["id"]})
        base = "/a/" + next(x["code"] for x in d["list"] if x["id"] == d["id"])
        status, _, h = self.req("POST", base + "/open", {"pw": "example123"})
        self.assertEqual(status, 200)
        auth = {"Cookie": h["Set-Cookie"].split(";")[0]}
        pid = json.loads(self.req("GET", base + "/m", hdr=auth)[1])["photos"][0]["i"]
        status, _, headers = self.req("GET", f"{base}/i/{pid}/s", hdr=auth)
        self.assertEqual((status, headers["Cache-Control"]), (200, "no-store"))
        self.assertIn("X-Alb-E", headers)
        self.assertNotIn("X-Alb-Mem", headers)

    def test_2_perms(self):
        """限定手機數、踢掉、挑照片、不給下載、主人預覽、地圖圖塊連不到"""
        s, d = self.call({"action": "add", "private": False, "dir": "旅行/台北", "dev": 1, "dl": 0})
        a = next(x for x in d["list"] if x["id"] == d["id"])
        code, aid = a["code"], a["id"]
        self.assertEqual((a["dev"], a["dl"]), (1, 0))
        s, _, h = self.req("GET", f"/a/{code}/m", hdr={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0)"})
        self.assertEqual(s, 200)
        ck = h["Set-Cookie"].split(";")[0]
        self.assertTrue(ck.startswith(f"vsad_{aid}="))
        self.assertIn("HttpOnly", h["Set-Cookie"])
        s, b, _ = self.req("GET", f"/a/{code}/m")                                       # 第二支：名額滿了
        self.assertEqual((s, json.loads(b).get("full")), (403, True))
        s, b, _ = self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck})
        m = json.loads(b)
        pid = m["photos"][0]["i"]
        self.assertEqual(self.req("GET", f"/a/{code}/i/{pid}/s")[0], 403)               # 沒登記的手機拿不到照片
        self.assertEqual(self.req("GET", f"/a/{code}/i/{pid}/o", hdr={"Cookie": ck})[0], 403)   # 不給下載就沒有原圖
        self.assertEqual(self.req("GET", f"/a/{code}/zip", hdr={"Cookie": ck})[0], 403)

        s, d = self.call({"action": "devs", "id": aid})
        self.assertEqual([x["n"] for x in d["devs"]], ["iPhone"])
        self.call({"action": "edit", "id": aid, "hide": [pid]})                          # 挑照片：藏起第一張
        s, b, _ = self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck})
        self.assertNotIn(pid, [p["i"] for p in json.loads(b)["photos"]])
        s, d = self.call({"action": "photos", "id": aid})
        self.assertEqual([p["hid"] for p in d["photos"]], [True, False, False])
        own = d["own"]
        self.assertEqual(self.req("GET", f"/a/{code}/i/{pid}/o?own={own}")[0], 403)      # 主人預覽也只看不能拿原圖
        self.assertEqual(self.req("GET", f"/a/{code}/i/{pid}/s?own=x.y")[0], 403)

        self.call({"action": "edit", "id": aid, "kick": self.call({"action": "devs", "id": aid})[1]["devs"][0]["h"]})
        s, b, _ = self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck})                   # 踢掉：這支再也打不開
        self.assertEqual((s, json.loads(b).get("ban")), (403, True))
        s, _, h = self.req("GET", f"/a/{code}/m")                                       # 名額空出來給別支
        self.assertEqual(s, 200)
        ck2 = h["Set-Cookie"].split(";")[0]
        self.assertEqual(self.req("GET", f"/a/{code}/t/3/6/3", hdr={"Cookie": ck2})[0], 404)                 # 地圖圖塊連不到
        self.assertFalse(json.loads(self.req("POST", f"/a/{code}/snap", hdr={"Cookie": ck2})[1])["lock"])   # 沒開「截圖就鎖住」：不鎖
        self.call({"action": "edit", "id": aid, "snap": True})
        self.assertTrue(json.loads(self.req("POST", f"/a/{code}/snap", hdr={"Cookie": ck2})[1])["lock"])
        s, b, _ = self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck2})
        self.assertEqual((s, json.loads(b).get("lock")), (403, True))
        self.assertEqual(self.req("GET", f"/a/{code}/i/{pid}/s", hdr={"Cookie": ck2})[0], 403)     # 照片也拿不到
        d = self.call({"action": "devs", "id": aid})[1]["devs"]
        self.assertTrue(d[0].get("lk"))
        self.call({"action": "edit", "id": aid, "unlock": d[0]["h"]})                    # 主人解除
        self.assertEqual(self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck2})[0], 200)
        self.call({"action": "del", "id": aid})


    def test_3_talk(self):
        """朋友按愛心、留言、刪自己的；主人看得到、刪得掉；關掉就不能留"""
        s, d = self.call({"action": "add", "private": False, "dir": "旅行/台北"})
        a = next(x for x in d["list"] if x["id"] == d["id"])
        code, aid = a["code"], a["id"]
        s, b, h = self.req("GET", f"/a/{code}/m")
        ck = h["Set-Cookie"].split(";")[0]
        pid = json.loads(b)["photos"][0]["i"]
        post = lambda body, c=ck: self.req("POST", f"/a/{code}/talk", body, {"Cookie": c, "Content-Type": "application/json"} if c else {})
        self.assertEqual(post({"i": pid, "like": True}, "")[0], 403)                   # 沒打開過相簿的不能按
        s, b, _ = post({"i": pid, "like": True})
        self.assertEqual((s, json.loads(b)["lk"], json.loads(b)["me"]), (200, 1, True))
        self.assertEqual(post({"i": pid, "s": "好看", "n": ""})[0], 400)                 # 要寫名字
        for bad in ("看這裡 https://evil.com", "去 evil . com", "javascript:alert(1)", "www.x.tw"):
            self.assertEqual(post({"i": pid, "s": bad, "n": "小明"})[0], 400)            # 留言不能放連結
        self.assertEqual(post({"i": pid, "s": "好看", "n": "bit.ly/x"})[0], 400)
        self.assertEqual(post({"i": pid, "s": "好看<script>", "n": "小明"})[0], 400)      # 只能放文字和表情：程式碼不收
        s, b, _ = post({"i": pid, "s": "好看\u202e耶", "n": "小明"})
        c = json.loads(b)["cm"][0]
        self.assertEqual((c["n"], c["s"], c["me"]), ("小明", "好看耶", True))           # 改方向的隱形字元拿掉
        self.assertEqual(post({"i": pid, "s": "再一則", "n": "小明"})[0], 429)            # 太快
        time.sleep(3.1)
        s, b, _ = post({"i": pid, "s": "同意", "n": "小明", "re": c["id"]})          # 回覆那一則
        self.assertEqual(json.loads(b)["cm"][-1].get("r"), c["id"])
        time.sleep(3.1)
        s, b, _ = post({"i": pid, "s": "再回", "n": "小明", "re": json.loads(b)["cm"][-1]["id"]})   # 回覆回覆：掛在同一串
        self.assertEqual(json.loads(b)["cm"][-1].get("r"), c["id"])
        s, b, _ = post({"i": pid, "rx": "😂"})                                         # 其他表情：一支手機一個
        self.assertEqual((s, json.loads(b)["rx"], json.loads(b)["mr"]), (200, {"😂": 1}, "😂"))
        s, b, _ = post({"i": pid, "rx": "👍"})                                         # 換一個
        self.assertEqual((json.loads(b)["rx"], json.loads(b)["mr"]), ({"👍": 1}, "👍"))
        s, b, _ = post({"i": pid, "rx": "💩"})                                         # 不認得的：當成拿掉
        self.assertEqual((json.loads(b)["rx"], json.loads(b)["mr"]), ({}, ""))
        post({"i": pid, "rx": "🥹"})
        s, b, _ = self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck})
        p = json.loads(b)["photos"][0]
        self.assertEqual((p["lk"], p["me"], len(p["cm"])), (1, True, 3))
        self.assertEqual((p["rx"], p["mr"], p["lk"]), ({"🥹": 1}, "🥹", 1))
        s, b, _ = self.req("GET", f"/a/{code}/m")                                       # 別支手機：看得到，但不是自己的
        p = json.loads(b)["photos"][0]
        self.assertEqual((p["me"], p["cm"][0]["me"]), (False, False))
        s, t = self.call({"action": "talk", "id": aid})
        self.assertEqual(([x["s"] for x in t["c"]], t["likes"][0]["n"]), (["再回", "同意", "好看耶"], 1))
        self.assertEqual(next(x for x in self.call({"action": "devs", "id": aid})[1]["devs"] if x.get("nm"))["nm"], "小明")
        s, t = self.call({"action": "talkdel", "id": aid, "i": pid, "cid": c["id"]})
        self.assertEqual([x["s"] for x in t["c"]], ["再回", "同意"])                  # 回覆留著
        self.assertEqual(json.loads(self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck})[1])["photos"][0]["lkn"], ["小明"])   # 誰按了愛心
        self.assertEqual(post({"i": "_gb", "like": True})[0], 400)                    # 留言簿只能留言
        time.sleep(3.1)
        s, b, _ = post({"i": "_gb", "s": "謝謝分享", "n": "小明"})
        self.assertEqual((s, json.loads(b)["cm"][0]["s"]), (200, "謝謝分享"))
        m = json.loads(self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck})[1])
        self.assertEqual((m["gb"][0]["s"], m["gb"][0]["me"]), ("謝謝分享", True))
        self.assertNotIn("d", m["gb"][0])                                              # 不給手機的代號
        self.assertEqual(json.loads(self.req("GET", f"/a/{code}/m")[1])["gb"][0]["me"], False)
        s, t = self.call({"action": "talk", "id": aid})
        self.assertTrue(any(x.get("gb") and x["s"] == "謝謝分享" for x in t["c"]))
        s, d = self.call({"action": "edit", "id": aid, "intro": "看 www.x.tw"})        # 介紹不能放連結
        self.assertFalse(d.get("ok", s == 200))
        s, d = self.call({"action": "edit", "id": aid, "intro": " 第一行\n\n\n\n第二行\u202e "})
        self.assertEqual(next(x for x in d["list"] if x["id"] == aid)["intro"], "第一行\n\n第二行")
        self.assertEqual(json.loads(self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck})[1])["intro"], "第一行\n\n第二行")
        for _ in range(61):                                                            # 看過的手機記滿了：剛打開的這支不能被擠掉
            h = self.req("GET", f"/a/{code}/m")[2]
        self.assertEqual(post({"i": "_gb", "s": "最後一支", "n": "阿華"}, h["Set-Cookie"].split(";")[0])[0], 200)
        self.assertIn("阿華", [x.get("nm") for x in self.call({"action": "devs", "id": aid})[1]["devs"]])
        self.call({"action": "edit", "id": aid, "talk": False})
        self.assertEqual(post({"i": pid, "like": False})[0], 403)
        with open(os.path.join(self.tmp.name, "data", "album-talk.json"), "rb") as f:
            self.assertEqual(f.read(4), b"VSE1")
        self.call({"action": "del", "id": aid})


    def test_4_upload(self):
        """朋友上傳：沒開不能放、要確認的先藏起來、主人確認／刪掉、朋友刪自己的；勾選下載只打包選到的"""
        s, d = self.call({"action": "add", "private": False, "dir": "旅行/台北"})
        a = next(x for x in d["list"] if x["id"] == d["id"])
        code, aid = a["code"], a["id"]
        self.assertEqual(a["up"], 0)
        s, b, h = self.req("GET", f"/a/{code}/m")
        ck = h["Set-Cookie"].split(";")[0]
        pids = [p["i"] for p in json.loads(b)["photos"]]
        up = lambda name, body, c=ck, who="小美": self.req("POST", f"/a/{code}/up?n={urllib.parse.quote(name)}&w={urllib.parse.quote(who)}", body, {"Cookie": c} if c else {})
        self.assertEqual(up("a.jpg", photo())[0], 403)                                 # 沒開放
        self.call({"action": "edit", "id": aid, "up": 1})
        self.assertEqual(up("a.jpg", photo(), "")[0], 403)                             # 沒打開過相簿
        self.assertEqual(up("a.jpg", photo(), who="")[0], 400)                         # 要寫名字
        self.assertEqual(up("a.txt", b"hello")[0], 415)                                # 不是照片
        self.assertEqual(up("a.mts", b"\x47" + b"\0" * 187)[0], 415)                   # 相機的 AVCHD 影片：只看雲端硬碟裡本來就有的，朋友不能放
        self.assertEqual(up("a.jpg", b"<html>not a photo</html>")[0], 415)             # 副檔名騙人
        bomb = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 20000, 20000) + b"\x08\x02\x00\x00\x00" + b"\x00" * 64
        self.assertEqual(up("b.png", bomb)[0], 415)                                    # 炸彈圖（4 億像素）
        self.assertFalse(os.path.exists(os.path.join(ROOT_DIR, "旅行", "台北", "朋友放的", "小美", "b.png")))
        self.assertEqual(up("IMG_0.jpg", photo(dt="2026:11:09 10:00:00"))[0], 200)      # 放進「朋友放的／小美」
        self.assertEqual(up("IMG_0.jpg", photo(dt="2026:11:09 10:00:00"))[0], 200)      # 同名：不蓋掉
        mine = os.path.join(ROOT_DIR, "旅行", "台北", "朋友放的", "小美")
        names = sorted(os.listdir(mine))
        self.assertEqual(names, ["IMG_0 (2).jpg", "IMG_0.jpg"])
        self.assertIn("IMG_0.jpg", os.listdir(os.path.join(ROOT_DIR, "旅行", "台北")))    # 主人原本的還在
        s, b, h3 = self.req("GET", f"/a/{code}/m")                                     # 別支手機也叫小美：分開一個資料夾
        ck3 = h3["Set-Cookie"].split(";")[0]
        self.assertEqual(up("z.jpg", photo(), ck3)[0], 200)
        self.assertTrue(os.path.isfile(os.path.join(ROOT_DIR, "旅行", "台北", "朋友放的", "小美 2", "z.jpg")))
        s, b, _ = self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck})
        m = json.loads(b)
        self.assertEqual((m["up"], len(m["photos"])), (1, 3))                         # 等主人確認：還看不到
        s, d = self.call({"action": "photos", "id": aid})
        self.assertEqual(sum(1 for p in d["photos"] if p["pend"]), 3)
        keep = next(p["i"] for p in d["photos"] if p["pend"] and p["u"] == "小美")
        self.call({"action": "edit", "id": aid, "noup": [p["i"] for p in d["photos"] if p["pend"] and p["i"] != keep]})
        self.assertFalse(os.path.exists(os.path.join(ROOT_DIR, "旅行", "台北", "朋友放的", "小美 2")))   # 空了的資料夾拿掉
        s, d = self.call({"action": "photos", "id": aid})
        new = next(p for p in d["photos"] if p["pend"])
        self.assertEqual(new["ub"], "小美")
        self.assertEqual(next(x for x in self.call({"action": "edit", "id": aid})[1]["list"] if x["id"] == aid)["npend"], 1)
        self.assertEqual(self.req("GET", f"/a/{code}/i/{new['i']}/s", hdr={"Cookie": ck})[0], 404)
        self.call({"action": "edit", "id": aid, "okup": [new["i"]]})                    # 主人確認
        s, b, _ = self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck})
        p = next(x for x in json.loads(b)["photos"] if x["i"] == new["i"])
        self.assertEqual((p["ub"], p.get("um"), p["u"]), ("小美", 1, "小美"))
        self.assertNotIn("u", next(x for x in json.loads(b)["photos"] if x["i"] == pids[0]))
        self.assertNotIn("g", p)                                                        # 朋友放的照片不給別人看到定位
        self.assertIn("g", next(x for x in json.loads(b)["photos"] if x["i"] == pids[0]))
        s, b, h2 = self.req("GET", f"/a/{code}/m")                                     # 別支手機：看得到誰放的，但不能刪
        ck2 = h2["Set-Cookie"].split(";")[0]
        self.assertNotIn("um", next(x for x in json.loads(b)["photos"] if x["i"] == new["i"]))
        dl = lambda pid, c: self.req("POST", f"/a/{code}/up", {"del": pid}, {"Cookie": c, "Content-Type": "application/json"})
        self.assertEqual(dl(new["i"], ck2)[0], 403)
        self.assertEqual(dl(pids[0], ck)[0], 403)                                       # 主人原本的不能刪
        self.call({"action": "edit", "id": aid, "up": 2})                               # 直接放上去
        s, b, _ = up("b.jpg", photo())
        b2 = json.loads(b)
        self.assertFalse(b2["pend"])
        s, b, _ = self.req("GET", f"/a/{code}/m", hdr={"Cookie": ck})
        self.assertIn(b2["i"], [x["i"] for x in json.loads(b)["photos"]])
        self.assertEqual(dl(new["i"], ck)[0], 200)                                      # 刪自己的
        self.assertEqual(os.listdir(mine), ["b.jpg"])
        self.call({"action": "edit", "id": aid, "up": 1})
        s, b, _ = up("c.jpg", photo())
        self.call({"action": "edit", "id": aid, "noup": [json.loads(b)["i"], pids[1]]})  # 主人不要：刪檔（原本的不會被刪）
        self.assertNotIn("c.jpg", os.listdir(mine))
        self.assertIn("IMG_1.jpg", os.listdir(os.path.join(ROOT_DIR, "旅行", "台北")))
        s, b, _ = self.req("GET", f"/a/{code}/zip?ids={pids[0]},{pids[2]}", hdr={"Cookie": ck})   # 勾選下載
        self.assertEqual(sorted(zipfile.ZipFile(io.BytesIO(b)).namelist()), ["IMG_0.jpg", "IMG_2.jpg"])
        self.assertEqual(self.req("GET", f"/a/{code}/zip?ids=zz", hdr={"Cookie": ck})[0], 400)
        shutil.rmtree(os.path.join(ROOT_DIR, "旅行", "台北", "朋友放的"))
        self.call({"action": "del", "id": aid})

    def test_5_audit_regressions(self):
        """稽核回歸測試：dl=0 禁下載 RAW、隱藏配對 RAW 禁直連、省略 secs 預設 7 天、pre-1980 ZIP、HEAD 405、超大 POST 拒收與簡轉繁修正"""
        import ast
        import hashlib
        # 1. 簡轉繁不把「設計」「規則」轉成簡體
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(repo_root, "album.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        G = {"re": __import__("re")}
        for n in tree.body:
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ("_ALB_S2T_PAIRS", "ALB_S2T") for t in n.targets):
                exec(compile(ast.Module([n], []), "album.py", "exec"), G)  # noqa: S102
        self.assertEqual("設計規則".translate(G["ALB_S2T"]), "設計規則")
        self.assertEqual("设计规则".translate(G["ALB_S2T"]), "設計規則")

        # 2. 建立含配對 RAW、pre-1980 mtime 與大小寫撞名檔案的資料夾
        reg_dir = os.path.join(ROOT_DIR, "回歸測試")
        os.makedirs(reg_dir, exist_ok=True)
        p_jpg = os.path.join(reg_dir, "SAME.jpg")
        p_raw = os.path.join(reg_dir, "SAME.rw2")
        p_dup = os.path.join(reg_dir, "SAME.JPG")
        with open(p_jpg, "wb") as f:
            f.write(photo(gps=(25.033, 121.565)))
        with open(p_raw, "wb") as f:
            f.write(b"IIU\x00" + struct.pack("<IH", 8, 0) + b"\x00" * 32)
        with open(p_dup, "wb") as f:
            f.write(photo())
        os.utime(p_jpg, (0, 0))                                # 1970-01-01（pre-1980）

        # 省略 secs 應預設 7 天（exp > 0）；明確 secs=0 則永不過期（exp == 0）
        s, d = self.call({"action": "add", "private": False, "dir": "回歸測試", "dl": 0, "loc": False})
        self.assertEqual(s, 200)
        aid = d["id"]
        a = next(x for x in d["list"] if x["id"] == aid)
        code = a["code"]
        self.assertGreater(a["exp"], time.time() + 6 * 86400)

        # HEAD /a/{code} 應回 405
        self.assertEqual(self.req("HEAD", f"/a/{code}")[0], 405)

        # 超大 POST (>128 KiB) 應回 400
        big_c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        big_c.request("POST", "/api/album", body=b"{" + b" " * 140000 + b"}",
                      headers={"X-Token": TOKEN, "Content-Type": "application/json"})
        self.assertEqual(big_c.getresponse().status, 400)
        big_c.close()

        # dl=0 禁止下載 /o（即使有配對 RAW 且 loc=False）
        s, b, h = self.req("GET", f"/a/{code}/m")
        self.assertEqual(s, 200)
        ck = h["Set-Cookie"].split(";")[0]
        m = json.loads(b)
        self.assertEqual(len(m["photos"]), 2)                  # SAME.rw2 收在 SAME.jpg 底下，不單獨列出
        pid0 = m["photos"][0]["i"]
        self.assertEqual(self.req("GET", f"/a/{code}/i/{pid0}/o", hdr={"Cookie": ck})[0], 403)
        # 隱藏的配對 RAW 即使猜出 pid 也不得透過 /i/{raw_pid}/o 或 /s 讀取
        raw_pid = hashlib.sha256(b"SAME.rw2").hexdigest()[:12]
        self.assertEqual(self.req("GET", f"/a/{code}/i/{raw_pid}/s", hdr={"Cookie": ck})[0], 404)
        self.assertEqual(self.req("GET", f"/a/{code}/i/{raw_pid}/o", hdr={"Cookie": ck})[0], 404)

        # 開啟下載（dl=2, loc=True）測試 pre-1980 mtime 與大小寫同名去重 ZIP
        self.call({"action": "edit", "id": aid, "dl": 2, "loc": True, "secs": 0})
        a2 = next(x for x in self.call({"action": "list"})[1]["list"] if x["id"] == aid)
        self.assertEqual(a2["exp"], 0)
        s, b, _ = self.req("GET", f"/a/{code}/zip", hdr={"Cookie": ck})
        self.assertEqual(s, 200)
        with zipfile.ZipFile(io.BytesIO(b)) as zf:
            names = [n.lower() for n in zf.namelist()]
            self.assertEqual(len(names), len(set(names)))      # 檔名不可大小寫重複覆蓋
            self.assertEqual(len(names), 2)
        self.call({"action": "del", "id": aid})
        shutil.rmtree(reg_dir, ignore_errors=True)

    def test_7_nested_folder(self):
        """上層資料夾本身沒照片、子資料夾有：也能選，子資料夾的照片一起放進相簿（朋友放的不算）"""
        s, d = self.call({"action": "folders", "dir": ""})
        self.assertEqual({x["name"]: x["n"] for x in d["subs"]}, {"旅行": 3, "空的": 0})
        self.assertEqual(self.call({"action": "folders", "dir": "旅行"})[1]["n"], 3)
        s, d = self.call({"action": "add", "private": False, "dir": "旅行"})
        self.assertEqual(s, 200, d)
        a = next(x for x in d["list"] if x["id"] == d["id"])
        self.assertEqual(a["n"], 3)
        m = json.loads(self.req("GET", f"/a/{a['code']}/m")[1])
        self.assertEqual(sorted(p["n"] for p in m["photos"]), ["台北/IMG_0.jpg", "台北/IMG_1.jpg", "台北/IMG_2.jpg"])
        self.call({"action": "del", "id": a["id"]})

    def test_6_private_sharing_and_access(self):
        add = {"action": "add", "dir": "旅行/台北"}
        status, data = self.call({**add, "pw": "1234"})          # 私人分享的密碼一律主機產生，自己打的不用
        self.assertEqual(status, 200)
        aid = data["id"]
        a = next(a for a in data["list"] if a["id"] == aid)
        pw = a["pwt"]
        self.assertEqual(len(pw), 16)
        self.assertNotEqual(pw, "1234")
        self.assertTrue(a["private"])
        self.assertEqual((a["loc"], a["dl"]), (False, 0))
        self.assertAlmostEqual(a["exp"] - a["t0"], 86400)
        base = f"/a/{a['code']}"
        self.assertEqual(self.req("GET", base + "/access")[0], 401)
        status, _, headers = self.req("POST", base + "/open", {"pw": pw})
        self.assertEqual(status, 200)
        ck = headers["Set-Cookie"].split(";", 1)[0]
        hdr = {"Cookie": ck, "User-Agent": "Line/14.12.0"}
        status, body, headers = self.req("GET", base + "/m?pl=1", hdr=hdr)
        self.assertEqual((status, json.loads(body)), (403, {"browser": True}))
        self.assertNotIn("Set-Cookie", headers)
        self.assertEqual(self.req("GET", base + "/k", hdr=hdr)[0], 403)
        status, body, headers = self.req("GET", base + "/m", hdr=hdr)
        self.assertEqual(status, 200)
        manifest = json.loads(body)
        rev = manifest["access"]
        self.assertTrue(manifest["protected"])
        pid = manifest["photos"][0]["i"]
        self.assertNotIn("q", manifest["photos"][0])
        hdr["Cookie"] += "; " + headers["Set-Cookie"].split(";", 1)[0]
        tag = headers["ETag"]                                    # 照片清單沒變：只回「沒變」，不再傳整份（朋友手機省電）
        status, body, _ = self.req("GET", base + "/m", hdr={**hdr, "If-None-Match": tag})
        self.assertEqual((status, body), (304, b""))
        status, body, headers = self.req("GET", base + "/access", hdr=hdr)
        self.assertEqual((status, json.loads(body), headers["Cache-Control"]), (200, {"access": rev}, "no-store"))
        self.assertEqual(self.call({"action": "edit", "id": aid, "pw": ""})[0], 400)
        self.assertEqual(self.call({"action": "edit", "id": aid, "private": None})[0], 400)
        self.call({"action": "edit", "id": aid, "hide": [pid]})
        self.assertNotEqual(json.loads(self.req("GET", base + "/access", hdr=hdr)[1])["access"], rev)
        dev = self.call({"action": "devs", "id": aid})[1]["devs"][0]["h"]
        self.call({"action": "edit", "id": aid, "kick": dev})
        self.assertEqual(self.req("GET", base + "/access", hdr=hdr)[0], 403)
        self.call({"action": "del", "id": aid})
        self.assertEqual(self.req("GET", base + "/access", hdr=hdr)[0], 404)


@unittest.skipUnless(shutil.which("ffmpeg"), "沒有 ffmpeg")
class AlbumThumbs(Server):
    ENV = {"SENTINEL_ALB_E": "0", "SENTINEL_ALB_DIR": ROOT_DIR + "-t", "SENTINEL_ALB_GEO": "http://127.0.0.1:9/none", "SENTINEL_ALB_WX": "http://127.0.0.1:9/none", "SENTINEL_ALB_WX2": "http://127.0.0.1:9/none"}

    @classmethod
    def setUpClass(cls):
        os.makedirs(os.path.join(ROOT_DIR + "-t", "相簿"), exist_ok=True)
        import subprocess
        p = os.path.join(ROOT_DIR + "-t", "相簿", "big.jpg")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=3000x2000", "-frames:v", "1", "-y", p], check=True)
        with open(p, "rb") as f:
            b = f.read()
        with open(p, "wb") as f:                       # 轉 90 度
            t = tiff([(0x0112, 3, 6)], [], [])
            app1 = b"Exif\x00\x00" + t
            f.write(b[:2] + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + b[2:])
        d = os.path.join(ROOT_DIR + "-t", "影片")
        os.makedirs(d, exist_ok=True)
        ff = ["ffmpeg", "-v", "error", "-y"]
        subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=25:d=4", "-f", "lavfi", "-i", "sine=d=4", "-c:v", "libx264", "-pix_fmt", "yuv444p", "-c:a", "aac", "-shortest",   # 4:4:4：手機播不了原檔，要轉
                        "-metadata", "location=+25.0330+121.5654/", "-metadata", "creation_time=2026-11-03T06:00:00Z", os.path.join(d, "VID_1.mov")], check=True)
        subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc2=s=640x480", "-frames:v", "1", os.path.join(d, "IMG_2.jpg")], check=True)
        subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc2=s=640x480:r=25:d=2", "-c:v", "libx264", "-pix_fmt", "yuv444p", os.path.join(d, "IMG_2.mov")], check=True)
        subprocess.run([*ff, "-f", "lavfi", "-i", "sine=d=2", os.path.join(d, "歌.mp3")], check=True)
        d = os.path.join(ROOT_DIR + "-t", "原檔")
        os.makedirs(d, exist_ok=True)
        h264 = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
        subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=3", "-f", "lavfi", "-i", "sine=d=3", *h264, "-c:a", "aac", "-shortest",
                        "-metadata", "location=+25.0330+121.5654/", "-metadata", "creation_time=2026-11-03T06:00:00Z", os.path.join(d, "VID_A.mov")], check=True)
        subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc2=s=640x480", "-frames:v", "1", os.path.join(d, "IMG_3.jpg")], check=True)
        subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc2=s=640x480:r=25:d=2", *h264, "-metadata", "location=+25.0330+121.5654/", os.path.join(d, "IMG_3.mov")], check=True)
        d = os.path.join(ROOT_DIR + "-t", "動圖")
        os.makedirs(d, exist_ok=True)
        src = ["-f", "lavfi", "-i", "testsrc2=s=160x120:r=10:d=1"]
        subprocess.run([*ff, *src, "-loop", "0", os.path.join(d, "a.gif")], check=True)
        subprocess.run([*ff, *src, "-plays", "0", "-f", "apng", os.path.join(d, "b.png")], check=True)
        subprocess.run([*ff, *src, "-loop", "0", "-c:v", "libwebp", "-f", "webp", os.path.join(d, "c.webp")], check=True)
        subprocess.run([*ff, *src, "-frames:v", "1", os.path.join(d, "d.gif")], check=True)
        d = os.path.join(ROOT_DIR + "-t", "智慧")
        os.makedirs(d, exist_ok=True)
        subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc2=s=1600x1200", "-frames:v", "1", os.path.join(d, "a.jpg")], check=True)
        subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc2=s=1600x1200", "-frames:v", "1", "-vf", "gblur=sigma=8", os.path.join(d, "b.jpg")], check=True)
        subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc2=s=1600x1200", "-frames:v", "1", "-vf", "eq=brightness=-0.45", os.path.join(d, "c.jpg")], check=True)
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(ROOT_DIR + "-t", ignore_errors=True)

    def test_smart(self):
        """主機替每張打分數：清楚、曝光正常的比拍糊、太暗的高；長得像的指紋只差幾格"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request("POST", "/api/album", body=json.dumps({"action": "add", "private": False, "dir": "智慧"}), headers={"X-Token": TOKEN})
        code = next(x for x in json.loads(c.getresponse().read())["list"] if x["dir"] == "智慧")["code"]
        deadline, ps = time.time() + 40, {}
        while time.time() < deadline:
            c.request("GET", f"/a/{code}/m")
            ps = {p["n"]: p for p in json.loads(c.getresponse().read())["photos"]}
            if len(ps) == 3 and all("qs" in p for p in ps.values()):
                break
            time.sleep(0.5)
        else:
            self.fail(f"分數沒有算出來：{ps}")
        a, b, k = ps["a.jpg"], ps["b.jpg"], ps["c.jpg"]
        self.assertGreater(a["qs"], b["qs"] + 10)                                     # 拍糊的分數低
        self.assertGreater(a["qs"], k["qs"] + 10)                                     # 太暗的分數低
        ham = bin(int(a["dh"], 16) ^ int(b["dh"], 16)).count("1")
        self.assertLessEqual(ham, 10)                                                  # 同一個畫面：指紋幾乎一樣
        self.assertTrue(any(f.endswith("-a.json") for f in os.listdir(os.path.join(self.tmp.name, "data", "album-cache"))))

    def test_thumbs(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request("POST", "/api/album", body=json.dumps({"action": "add", "private": False, "dir": "相簿"}), headers={"X-Token": TOKEN})
        d = json.loads(c.getresponse().read())
        code = d["list"][0]["code"]
        c.request("GET", f"/a/{code}/m")
        m = json.loads(c.getresponse().read())
        p = m["photos"][0]
        self.assertEqual((p["w"], p["h"]), (2000, 3000))
        sizes = {}
        for k in "sl":
            c.request("GET", f"/a/{code}/i/{p['i']}/{k}")
            r = c.getresponse()
            b = r.read()
            self.assertEqual(r.status, 200)
            sizes[k] = img_wh(b)                                                       # 主機有 WebP 編碼器時小圖、大圖是 WebP，沒有時是 JPEG
            self.assertNotIn(b"Exif", b[:200])                                         # 小圖不帶任何 EXIF
        self.assertEqual(sizes["s"][1], 480)
        self.assertLess(sizes["s"][0], sizes["s"][1])                                  # 轉正了（直的）
        self.assertEqual(max(sizes["l"]), 2048)
        deadline = time.time() + 20
        while time.time() < deadline:
            c.request("GET", f"/a/{code}/m")
            if json.loads(c.getresponse().read())["photos"][0]["q"]:
                break
            time.sleep(0.3)
        else:
            self.fail("模糊預覽沒有做出來")
        for f in os.listdir(os.path.join(self.tmp.name, "data", "album-cache")):
            if f.endswith(".jpg"):
                with open(os.path.join(self.tmp.name, "data", "album-cache", f), "rb") as fh:
                    self.assertEqual(fh.read(4), b"VSE1")                              # 存在主機上的小圖是加密的

        c.request("POST", "/api/album", body=json.dumps({"action": "edit", "id": d["id"], "loc": False}), headers={"X-Token": TOKEN})
        r = c.getresponse()
        self.assertEqual(r.status, 200)
        r.read()
        c.request("GET", f"/a/{code}/i/{p['i']}/o")
        r = c.getresponse()
        download = r.read()
        self.assertEqual(r.status, 200)
        self.assertEqual(max(img_wh(download)), 2048)
        self.assertNotIn(b"Exif\x00\x00", download)
        c.request("GET", f"/a/{code}/zip")
        with zipfile.ZipFile(io.BytesIO(c.getresponse().read())) as archive:
            self.assertEqual(archive.read(archive.namelist()[0]), download)


    def test_anim(self):
        """會動的 GIF、PNG 轉成會動的那段；會動的 WebP 直接給；放上來打不開的刪掉"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request("POST", "/api/album", body=json.dumps({"action": "add", "private": False, "dir": "動圖", "up": 2}), headers={"X-Token": TOKEN})
        d = json.loads(c.getresponse().read())
        a = next(x for x in d["list"] if x["dir"] == "動圖")
        self.assertEqual((a["up"], a["uq"]), (2, 1))
        code = a["code"]
        deadline, m = time.time() + 60, {}
        while time.time() < deadline:
            c.request("GET", f"/a/{code}/m")
            r = c.getresponse()
            ck = (r.getheader("Set-Cookie") or "").split(";")[0] or locals().get("ck", "")
            m = {p["n"]: p for p in json.loads(r.read())["photos"]}
            if m.get("a.gif", {}).get("gf") and m.get("b.png", {}).get("gf"):
                break
            time.sleep(0.5)
        else:
            self.fail(f"動圖沒有轉好：{m}")
        self.assertEqual((m["a.gif"]["gf"], m["b.png"]["gf"], m["c.webp"]["gf"]), (1, 1, 2))
        self.assertNotIn("gf", m["d.gif"])                                              # 只有一格的不算
        c.request("GET", f"/a/{code}/i/{m['c.webp']['i']}/a")
        r = c.getresponse()
        b = r.read()
        self.assertEqual((r.status, b[:4], b[8:12], b"ANIM" in b), (200, b"RIFF", b"WEBP", True))
        c.request("GET", f"/a/{code}/i/{m['c.webp']['i']}/s")                           # 會動的 WebP 也做得出小圖
        s_anim = c.getresponse().read()
        self.assertTrue(s_anim[:2] == b"\xff\xd8" or (s_anim[:4] == b"RIFF" and s_anim[8:12] == b"WEBP"))
        c.request("GET", f"/a/{code}/i/{m['a.gif']['i']}/a")
        self.assertEqual(c.getresponse().status, 404)
        fake = b"\xff\xd8\xff\xe0" + os.urandom(4000)                                  # 檔頭像 JPEG，其實打不開
        c.request("POST", f"/a/{code}/up?n=x.jpg&w=%E5%B0%8F%E7%BE%8E", body=fake, headers={"Cookie": ck})
        r = c.getresponse()
        self.assertEqual(r.status, 415)
        r.read()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        self.assertFalse(os.path.exists(os.path.join(ROOT_DIR + "-t", "動圖", "朋友放的", "小美", "x.jpg")))
        with open(os.path.join(ROOT_DIR + "-t", "動圖", "a.gif"), "rb") as f:
            c.request("POST", f"/a/{code}/up?n=g.gif&w=%E5%B0%8F%E7%BE%8E", body=f.read(), headers={"Cookie": ck})
        r = c.getresponse()
        self.assertEqual(r.status, 200, r.read())
        self.assertTrue(os.path.isfile(os.path.join(ROOT_DIR + "-t", "動圖", "朋友放的", "小美", "g.gif")))
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        with open(os.path.join(ROOT_DIR + "-t", "動圖", "c.webp"), "rb") as f:               # 會動的 WebP 也收
            c.request("POST", f"/a/{code}/up?n=w.webp&w=%E5%B0%8F%E7%BE%8E", body=f.read(), headers={"Cookie": ck})
        r = c.getresponse()
        self.assertEqual(r.status, 200, r.read())
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request("POST", f"/a/{code}/up?n=g2.gif&w=x", body=b"GIF89a" + b"0" * 100, headers={"Cookie": ck, "Sec-Fetch-Site": "cross-site"})
        r = c.getresponse()
        self.assertEqual(r.status, 403)                                                # 別的網站送來的不收

    def test_video(self):
        """影片轉成 720p、原況照片掛在照片上、背景音樂、iPhone 要的分段"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request("POST", "/api/album", body=json.dumps({"action": "add", "private": False, "dir": "影片", "dl": 1}), headers={"X-Token": TOKEN})
        d = json.loads(c.getresponse().read())
        a = next(x for x in d["list"] if x["dir"] == "影片")
        self.assertEqual((a["n"], a["nv"], a["mu"]), (2, 1, "歌.mp3"))                 # 原況那段不另外列
        code = a["code"]
        deadline, m, vps = time.time() + 90, {}, []
        while time.time() < deadline:
            c.request("GET", f"/a/{code}/m")
            m = json.loads(c.getresponse().read())
            vps.append(m.get("vprep"))
            if m.get("prep") or m.get("vprep"):
                photos, videos = m.get("prep", [2, 2]), m.get("vprep", [2, 2])
                self.assertEqual(m["prepTotal"], [photos[0] + videos[0], 4])
            else:
                self.assertNotIn("prepTotal", m)
            if all(p.get("vr", 1) == 1 for p in m["photos"]) and any(p.get("lv") for p in m["photos"]):
                break
            time.sleep(0.5)
        else:
            self.fail(f"影片沒有轉好：{m}")
        self.assertEqual(vps[0], [0, 2])                                               # 剛建立：影片、原況那段都還沒轉（進度條要算進去）
        self.assertNotIn("vprep", m)                                                   # 都轉好了就不再有
        v = next(p for p in m["photos"] if p.get("vd"))
        self.assertEqual((v["w"], v["h"], v["x"]["dt"], v["g"][:2]), (1920, 1080, time.strftime("%Y:%m:%d %H:%M:%S", time.localtime(1793685600)), [25.033, 121.5654]))
        self.assertAlmostEqual(v["vd"], 4, delta=0.2)
        self.assertTrue(m["mu"])
        c.request("GET", f"/a/{code}/i/{v['i']}/v", headers={"Range": "bytes=0-99"})
        r = c.getresponse()
        b = r.read()
        self.assertEqual((r.status, len(b), b[4:8]), (206, 100, b"ftyp"))
        total = int(r.getheader("Content-Range").split("/")[1])
        c.request("GET", f"/a/{code}/i/{v['i']}/v", headers={"Range": f"bytes={total - 10}-"})
        r = c.getresponse()
        self.assertEqual((r.status, len(r.read())), (206, 10))
        c.request("GET", f"/a/{code}/i/{v['i']}/v")
        r = c.getresponse()
        b = r.read()
        self.assertEqual(len(b), total)
        self.assertNotIn(b"121.5654", b)                                               # 轉過的影片沒有定位
        c.request("GET", f"/a/{code}/i/{v['i']}/o")                                    # 只給壓縮的：下載的也是轉過的
        r = c.getresponse()
        self.assertEqual((r.status, len(r.read())), (200, total))
        self.assertIn(".mp4", r.getheader("Content-Disposition"))
        lv = next(p for p in m["photos"] if p.get("lv"))
        c.request("GET", f"/a/{code}/i/{lv['i']}/m")
        r = c.getresponse()
        self.assertEqual((r.status, r.read()[4:8]), (200, b"ftyp"))
        c.request("GET", f"/a/{code}/music", headers={"Range": "bytes=0-"})
        r = c.getresponse()
        self.assertEqual((r.status, r.getheader("Content-Type")), (206, "audio/mpeg"))
        r.read()
        for f in os.listdir(os.path.join(self.tmp.name, "data", "album-cache")):
            if f.endswith(".bin"):
                with open(os.path.join(self.tmp.name, "data", "album-cache", f), "rb") as fh:
                    self.assertEqual(fh.read(4), b"VSE1")                              # 影片也是加密存的
        # 不開放下載時：擋掉直接開分頁下載影片／音樂，但相簿內播放器照常能播
        c.request("POST", "/api/album", body=json.dumps({"action": "edit", "id": a["id"], "dl": 0}), headers={"X-Token": TOKEN})
        self.assertEqual(c.getresponse().status, 200)
        c.request("GET", f"/a/{code}/i/{v['i']}/v", headers={"Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "same-origin"})
        r = c.getresponse()
        r.read()
        self.assertEqual(r.status, 403)
        c.request("GET", f"/a/{code}/music", headers={"Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "same-origin"})
        r = c.getresponse()
        r.read()
        self.assertEqual(r.status, 403)
        c.request("GET", f"/a/{code}/i/{v['i']}/v", headers={"Sec-Fetch-Dest": "video", "Sec-Fetch-Site": "same-origin", "Range": "bytes=0-15"})
        r = c.getresponse()
        r.read()
        self.assertEqual(r.status, 206)
        c.request("GET", f"/a/{code}/music", headers={"Sec-Fetch-Dest": "audio", "Sec-Fetch-Site": "same-origin", "Range": "bytes=0-15"})
        r = c.getresponse()
        r.read()
        self.assertEqual(r.status, 206)

    def test_video_direct(self):
        """手機能直接播的影片（H.264、HEVC）不重新轉：只拿掉定位、整理成邊下載邊播的 MP4；播不了的手機點開時才轉"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request("POST", "/api/album", body=json.dumps({"action": "add", "private": False, "dir": "原檔"}), headers={"X-Token": TOKEN})
        code = next(x for x in json.loads(c.getresponse().read())["list"] if x["dir"] == "原檔")["code"]
        deadline, m = time.time() + 90, {}
        while time.time() < deadline:
            c.request("GET", f"/a/{code}/m")
            m = json.loads(c.getresponse().read())
            if "prep" not in m and "vprep" not in m:
                break
            time.sleep(0.5)
        else:
            self.fail(f"沒有處理完：{m}")
        v = next(p for p in m["photos"] if p.get("vd"))
        lv = next(p for p in m["photos"] if not p.get("vd"))
        self.assertEqual((v.get("rr"), v["vr"]), ("h264", -1))                       # 原檔好了、沒有另外轉
        self.assertEqual((lv.get("lr"), lv.get("lv")), ("h264", None))
        media = {"Sec-Fetch-Dest": "video", "Sec-Fetch-Site": "same-origin"}
        c.request("GET", f"/a/{code}/i/{v['i']}/r", headers=media)
        r = c.getresponse()
        b = r.read()
        self.assertEqual((r.status, b[4:8]), (200, b"ftyp"))
        self.assertNotIn(b"121.5654", b)                                               # 定位拿掉了
        self.assertLess(b.find(b"moov"), b.find(b"mdat"))                              # 邊下載邊播
        c.request("GET", f"/a/{code}/i/{lv['i']}/n", headers=media)
        r = c.getresponse()
        b = r.read()
        self.assertEqual((r.status, b[4:8]), (200, b"ftyp"))
        self.assertNotIn(b"121.5654", b)
        c.request("GET", f"/a/{code}/i/{v['i']}/v", headers=media)                    # 播不了原檔的手機：點開才轉
        r = c.getresponse()
        r.read()
        self.assertEqual(r.status, 202)
        deadline = time.time() + 90
        while time.time() < deadline:
            c.request("GET", f"/a/{code}/m")
            v2 = next(p for p in json.loads(c.getresponse().read())["photos"] if p["i"] == v["i"])
            if v2["vr"] == 1:
                break
            time.sleep(0.5)
        else:
            self.fail("點開後沒有轉")

    def test_video_no_raw(self):
        """不給下載原圖的相簿：影片不給原檔（懂技術的人抓得到正在播的影片），照舊主機轉成 1080p"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request("POST", "/api/album", body=json.dumps({"action": "add", "private": False, "dir": "原檔", "dl": 1}), headers={"X-Token": TOKEN})
        d = json.loads(c.getresponse().read())
        a = next(x for x in d["list"] if x["dir"] == "原檔" and x["id"] == d["id"])
        deadline, m = time.time() + 90, {}
        while time.time() < deadline:
            c.request("GET", f"/a/{a['code']}/m")
            m = json.loads(c.getresponse().read())
            if "prep" not in m and "vprep" not in m:
                break
            time.sleep(0.5)
        else:
            self.fail(f"沒有處理完：{m}")
        v = next(p for p in m["photos"] if p.get("vd"))
        lv = next(p for p in m["photos"] if not p.get("vd"))
        self.assertEqual((v.get("rr"), v["vr"], lv.get("lr"), lv.get("lv")), (None, 1, None, 1))   # 轉好了、沒有原檔
        c.request("GET", f"/a/{a['code']}/i/{v['i']}/r", headers={"Sec-Fetch-Dest": "video", "Sec-Fetch-Site": "same-origin"})
        r = c.getresponse()
        r.read()
        self.assertEqual(r.status, 404)
        c.request("POST", "/api/album", body=json.dumps({"action": "del", "id": a["id"]}), headers={"X-Token": TOKEN})
        c.getresponse().read()


class AlbumRcodec(unittest.TestCase):
    """哪些影片手機能直接播（ffmpeg -i 印出來的那行）"""
    def test_rcodec(self):
        import ast
        import re as _re
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "album.py"), encoding="utf-8") as f:
            fn = next(n for n in ast.parse(f.read()).body if isinstance(n, ast.FunctionDef) and n.name == "alb_rcodec")
        g = {"re": _re}
        exec(compile(ast.Module([fn], []), "album.py", "exec"), g)      # noqa: S102
        rc = g["alb_rcodec"]
        line = "  Stream #0:0[0x1](und): Video: {}, 1920x1080, 9000 kb/s, 30 fps\n"
        self.assertEqual(rc(line.format("hevc (Main) (hvc1 / 0x31637668), yuv420p(tv, bt709)")), "hevc")
        self.assertEqual(rc(line.format("hevc (Main 10) (hvc1 / 0x31637668), yuv420p10le(tv, bt2020nc/bt2020/arib-std-b67)")), "hevc10")
        self.assertEqual(rc(line.format("h264 (High) (avc1 / 0x31637661), yuv420p(tv, bt709, progressive)")), "h264")
        self.assertEqual(rc(line.format("h264 (High) (avc1 / 0x31637661), yuvj420p(pc)")), "h264")
        self.assertIsNone(rc(line.format("h264 (High 4:4:4 Predictive) (avc1 / 0x31637661), yuv444p(progressive)")))
        self.assertIsNone(rc(line.format("h264 (High 10) (avc1 / 0x31637661), yuv420p10le(progressive)")))
        self.assertIsNone(rc(line.format("prores (HQ) (apch / 0x68637061), yuv422p10le(tv, bt709)")))
        self.assertIsNone(rc(""))


SLOW_FF = tempfile.mkdtemp(prefix="vs-slowff-")
os.chmod(SLOW_FF, 0o755)                                                               # 轉檔用一般帳號跑，要看得到
with open(os.path.join(SLOW_FF, "ff"), "w", encoding="utf-8") as _f:
    _f.write('#!/bin/sh\ncase "$*" in *" -i "*) sleep 0.5;; esac\nexec ffmpeg "$@"\n')     # 模擬小 VPS：每次叫 ffmpeg 都要等一下
os.chmod(os.path.join(SLOW_FF, "ff"), 0o755)


@unittest.skipUnless(shutil.which("ffmpeg"), "沒有 ffmpeg")
class AlbumAddFast(Server):
    """建立相簿：影片的資訊幾支一起讀，不要一支一支等（小 VPS 上叫一次 ffmpeg 就要等一下，十幾支影片要等很久）"""
    ENV = {"SENTINEL_ALB_E": "0", "SENTINEL_ALB_DIR": ROOT_DIR + "-v", "SENTINEL_ALB_FF": os.path.join(SLOW_FF, "ff"), "SENTINEL_ALB_GEO": "http://127.0.0.1:9/none",
           "SENTINEL_ALB_WX": "http://127.0.0.1:9/none", "SENTINEL_ALB_WX2": "http://127.0.0.1:9/none"}

    @classmethod
    def setUpClass(cls):
        import subprocess
        d = os.path.join(ROOT_DIR + "-v", "影片多")
        os.makedirs(d, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=10:d=1", "-c:v", "libx264", os.path.join(d, "VID_0.mov")], check=True)
        for i in range(1, 12):
            shutil.copy(os.path.join(d, "VID_0.mov"), os.path.join(d, f"VID_{i}.mov"))
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(ROOT_DIR + "-v", ignore_errors=True)
        shutil.rmtree(SLOW_FF, ignore_errors=True)

    def test_add_fast(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        t = time.time()
        c.request("POST", "/api/album", body=json.dumps({"action": "add", "private": False, "dir": "影片多"}), headers={"X-Token": TOKEN})
        d = json.loads(c.getresponse().read())
        took = time.time() - t
        self.assertTrue(d["ok"], d)
        self.assertLess(took, 3, f"12 支影片一支一支讀要 6 秒以上，這次 {took:.1f} 秒")
        code = next(x for x in d["list"] if x["dir"] == "影片多")["code"]
        c.request("GET", f"/a/{code}/m")
        ps = json.loads(c.getresponse().read())["photos"]
        self.assertEqual(len(ps), 12)
        self.assertTrue(all(p.get("vd") for p in ps), ps[:2])                          # 每支都讀到長度


LIVE_FF = tempfile.mkdtemp(prefix="vs-liveff-")
os.chmod(LIVE_FF, 0o777)                                                               # 轉檔用一般帳號跑：要寫得進紀錄
with open(os.path.join(LIVE_FF, "ff"), "w", encoding="utf-8") as _f:                  # 轉檔時記下開始、結束（看有沒有幾條一起轉）和用的設定
    _f.write('#!/bin/sh\ncase "$*" in *libx264*) echo "s $(date +%s.%N) $*" >> ' + LIVE_FF + '/log; sleep 1; ffmpeg "$@"; r=$?; echo "e $(date +%s.%N)" >> '
             + LIVE_FF + '/log; exit $r;; esac\nexec ffmpeg "$@"\n')
os.chmod(os.path.join(LIVE_FF, "ff"), 0o755)


@unittest.skipUnless(shutil.which("ffmpeg"), "沒有 ffmpeg")
class AlbumLiveFast(Server):
    """原況照片會動的那段：只有幾秒，核心多就幾條一起轉、用快的設定、最長邊 1440（以前一張一張、用慢的設定，幾百張要轉好幾個小時）"""
    ENV = {"SENTINEL_ALB_E": "0", "SENTINEL_ALB_DIR": ROOT_DIR + "-lv", "SENTINEL_ALB_FF": os.path.join(LIVE_FF, "ff"), "SENTINEL_ALB_JOBS": "3",
           "SENTINEL_ALB_GEO": "http://127.0.0.1:9/none", "SENTINEL_ALB_WX": "http://127.0.0.1:9/none", "SENTINEL_ALB_WX2": "http://127.0.0.1:9/none"}

    @classmethod
    def setUpClass(cls):
        import subprocess
        d = os.path.join(ROOT_DIR + "-lv", "原況多")
        os.makedirs(d, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1920x1440:r=10:d=1", "-c:v", "libx264", "-pix_fmt", "yuv444p",
                        os.path.join(d, "IMG_0.mov")], check=True)            # 4:4:4 手機播不了：一定要轉
        for i in range(6):
            with open(os.path.join(d, f"IMG_{i}.jpg"), "wb") as f:
                f.write(photo(dt=f"2026:11:03 1{i}:00:00"))
            if i:
                shutil.copy(os.path.join(d, "IMG_0.mov"), os.path.join(d, f"IMG_{i}.mov"))
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(ROOT_DIR + "-lv", ignore_errors=True)
        shutil.rmtree(LIVE_FF, ignore_errors=True)

    def test_live_parallel(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request("POST", "/api/album", body=json.dumps({"action": "add", "private": False, "dir": "原況多", "dl": 1}), headers={"X-Token": TOKEN})
        d = json.loads(c.getresponse().read())
        code = next(x for x in d["list"] if x["dir"] == "原況多")["code"]
        seen = []                                                                      # 主人的相簿清單上顯示做到哪
        for _ in range(240):
            c.request("GET", f"/a/{code}/m")
            m = json.loads(c.getresponse().read())
            c.request("POST", "/api/album", body=json.dumps({"action": "list"}), headers={"X-Token": TOKEN})
            al = next(x for x in json.loads(c.getresponse().read())["list"] if x["code"] == code)
            seen.append((al.get("pp"), al.get("vp"), m.get("vprep")))
            if not m.get("prep") and not m.get("vprep"):
                break
            time.sleep(0.25)
        self.assertEqual([p.get("lv") for p in m["photos"]], [1] * 6, m["photos"][:2])   # 6 張都轉好
        vps = [vp for _, vp, _ in seen if vp]
        self.assertTrue(vps and all(vp[1] == 6 and vp[0] < 6 for vp in vps), seen)    # 轉的時候：影片處理中 幾／6（跟朋友那頁的進度條同一個算法）
        self.assertTrue(all(mv is None or mv[1] == 6 for _, _, mv in seen), seen)
        c.request("POST", "/api/album", body=json.dumps({"action": "list"}), headers={"X-Token": TOKEN})
        al = next(x for x in json.loads(c.getresponse().read())["list"] if x["code"] == code)
        self.assertFalse(al.get("pp") or al.get("vp"), al)                             # 做完了就不顯示
        with open(os.path.join(LIVE_FF, "log"), encoding="utf-8") as f:
            ev = [ln.split(" ", 2) for ln in f.read().splitlines()]
        runs = [ln[2] for ln in ev if ln[0] == "s"]
        self.assertEqual(len(runs), 6)
        self.assertTrue(all("veryfast" in r and "1440" in r and "-threads 1 " in r for r in runs), runs[0])
        n = most = 0
        for e in sorted(ev, key=lambda x: float(x[1])):
            n += 1 if e[0] == "s" else -1
            most = max(most, n)
        self.assertGreaterEqual(most, 2, "原況照片還是一張一張轉")
        self.assertLessEqual(most, 3)                                                  # 不超過一次做幾張


class AlbumFfDocker(unittest.TestCase):
    """主機沒有 ffmpeg、借雲端硬碟容器裡的：外面加 nice 管不到容器裡的程式，要在容器裡調低優先順序；容器裡沒有 nice 就照舊"""
    def run_ff(self, has_nice):
        import ast
        import types
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "album.py"), encoding="utf-8") as f:
            fn = next(n for n in ast.parse(f.read()).body if isinstance(n, ast.FunctionDef) and n.name == "alb_ff_find")   # 找 ffmpeg 的那段（alb_ff 外面多了「十分鐘後再找」）
        def run(cmd, **_):
            ok = cmd[:3] == ["docker", "exec", "vps-cloud"] and cmd[-1] == "-version" and (has_nice or "nice" not in cmd)
            return types.SimpleNamespace(returncode=0 if ok else 1)
        g = {"ALB": {"ff": None}, "os": types.SimpleNamespace(environ={}),
             "shutil": types.SimpleNamespace(which=lambda x: "/usr/bin/docker" if x == "docker" else None),
             "subprocess": types.SimpleNamespace(run=run, SubprocessError=Exception)}
        exec(compile(ast.Module([fn], []), "album.py", "exec"), g)      # noqa: S102
        return g["alb_ff_find"]()

    def test_nice_inside(self):
        self.assertEqual(self.run_ff(True), (["docker", "exec", "-i", "vps-cloud", "nice", "-n", "17", "ffmpeg"], "/folder"))
        self.assertEqual(self.run_ff(False), (["docker", "exec", "-i", "vps-cloud", "ffmpeg"], "/folder"))


class AlbumWatch(unittest.TestCase):
    """轉影片：慢慢轉、一直有進度的不能砍（以前固定等影片長度 6 倍，小主機轉 4K HDR 轉到快好被砍掉重來）；卡住不動的才停"""
    def setUp(self):
        import ast
        import subprocess
        import threading
        import time as _t
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "album.py"), encoding="utf-8") as f:
            fn = next(n for n in ast.parse(f.read()).body if isinstance(n, ast.FunctionDef) and n.name == "alb_run_watch")
        g = {"subprocess": subprocess, "threading": threading, "time": _t, "ALB_LOCK": threading.Lock(), "ALB": {"procs": set()}, "alb_all": lambda: {"a1": {}}}
        exec(compile(ast.Module([fn], []), "album.py", "exec"), g)     # noqa: S102
        self.run_ = lambda code, **kw: g["alb_run_watch"]([sys.executable, "-c", code], "a1", None, kw.get("timeout", 60), kw.get("stall", 1.5), None)
        self.g = g

    def test_slow_but_moving(self):
        t0 = time.monotonic()
        rc, _, err = self.run_("import time,sys\nfor k in range(12):\n print(f'frame={k}',flush=True); time.sleep(.35)\nsys.stderr.write('x')")
        self.assertEqual((rc, err), (0, b"x"))
        self.assertGreater(time.monotonic() - t0, 3.5)            # 比 stall 久很多，一直有進度就照樣轉完
        self.assertEqual(self.g["ALB"]["procs"], set())

    def test_stuck(self):
        t0 = time.monotonic()
        rc, _, err = self.run_("import time\nwhile 1:\n print('frame=1',flush=True); time.sleep(.2)")   # 一直印同一個進度＝卡住
        self.assertEqual((rc, err), (-1, b"timeout"))
        self.assertLess(time.monotonic() - t0, 8)

    def test_fail_keeps_message(self):
        rc, _, err = self.run_("import sys\nsys.stderr.write('壞掉了'); sys.exit(1)")
        self.assertEqual((rc, err.decode()), (1, "壞掉了"))


class AlbumStopIn(unittest.TestCase):
    """借雲端硬碟容器的 ffmpeg：外面的 docker exec 停掉，容器裡的 ffmpeg 還在跑（實測過）；用暫存資料夾的名字找出來停掉，別的不能動"""
    def test_stop(self):
        import re as _re
        import subprocess
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "album.py"), encoding="utf-8") as f:
            sh = eval(_re.search(r"^ALB_STOP_SH = (.*)$", f.read(), _re.M).group(1))      # noqa: S307  只是讀字串
        tag = "vsalb-t" + str(os.getpid())                                             # 這個測試的指令裡不能出現完整路徑（不然連自己都停掉）
        go = lambda x: subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", f"/tmp/{tag}{x}/o.mp4"])
        a, b = go("A"), go("B")
        try:
            time.sleep(0.3)
            r = subprocess.run(["sh", "-c", sh, f"/tmp/{tag}A/"], capture_output=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            a.wait(timeout=5)
            self.assertIsNone(b.poll(), "不相干的被停掉了")
        finally:
            a.kill()
            b.kill()


class AlbumJobs(unittest.TestCase):
    """一次做幾張照片跟著機器走：小 VPS 省著用，個人電腦火力全開（每張留 1 GB 記憶體）"""
    def test_jobs(self):
        import ast
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "album.py"), encoding="utf-8") as f:
            fn = next(n for n in ast.parse(f.read()).body if isinstance(n, ast.FunctionDef) and n.name == "alb_jobs")
        g = {}
        exec(compile(ast.Module([fn], []), "album.py", "exec"), g)     # noqa: S102
        gb = 1 << 30
        for cpu, ram, want in [(1, 1 * gb, 1), (2, 8 * gb, 1), (4, 1 * gb, 1), (4, 2 * gb, 2), (4, 24 * gb, 3), (8, 3 * gb, 3), (16, 32 * gb, 15), (64, 256 * gb, 16)]:
            self.assertEqual(g["alb_jobs"](cpu, ram), want, (cpu, ram // gb))


@unittest.skipUnless(shutil.which("ffmpeg"), "沒有 ffmpeg")
class AlbumBusy(Server):
    """一次放幾百張、朋友馬上打開：還沒做好的小圖不能每張都佔著連線排隊（以前排到超過連線上限，整個網頁打不開）"""
    ENV = {"SENTINEL_ALB_E": "0", "SENTINEL_ALB_DIR": ROOT_DIR + "-b", "SENTINEL_ALB_WAIT": "1,0.3", "SENTINEL_ALB_JOBS": "3", "SENTINEL_ALB_GEO": "http://127.0.0.1:9/none",
           "SENTINEL_ALB_WX": "http://127.0.0.1:9/none", "SENTINEL_ALB_WX2": "http://127.0.0.1:9/none"}

    @classmethod
    def setUpClass(cls):
        import subprocess
        d = os.path.join(ROOT_DIR + "-b", "多")
        os.makedirs(d, exist_ok=True)
        for i in range(16):
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s=4000x3000:r=1:d=1,hue=h={i * 20}", "-frames:v", "1", "-y",
                            os.path.join(d, f"IMG_{i}.jpg")], check=True)
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(ROOT_DIR + "-b", ignore_errors=True)

    def test_busy_no_pileup(self):
        import threading
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request("POST", "/api/album", body=json.dumps({"action": "add", "private": False, "dir": "多"}), headers={"X-Token": TOKEN})
        code = next(x for x in json.loads(c.getresponse().read())["list"] if x["dir"] == "多")["code"]
        c.request("GET", f"/a/{code}/m")
        ids = [p["i"] for p in json.loads(c.getresponse().read())["photos"]]
        out = []

        def get(pid):
            t = time.time()
            k = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
            k.request("GET", f"/a/{code}/i/{pid}/s")
            r = k.getresponse()
            r.read()
            out.append((r.status, time.time() - t, r.getheader("Retry-After")))
            k.close()
        ths = [threading.Thread(target=get, args=(p,)) for p in ids]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
        busy = [x for x in out if x[0] == 503]
        self.assertTrue(busy, f"主機在忙也沒有先回「等一下」：{out}")
        self.assertTrue(all(x[2] for x in busy))                                       # 告訴瀏覽器幾秒後再試
        self.assertLess(max(x[1] for x in busy), 3)                                    # 不佔著連線排隊
        self.assertEqual({x[0] for x in out} - {200, 503}, set())
        deadline = time.time() + 90                                                    # 背景照樣一張一張做完
        while time.time() < deadline:
            c.request("GET", f"/a/{code}/m")
            if "prep" not in json.loads(c.getresponse().read()):
                break
            time.sleep(1)
        else:
            self.fail("背景沒有做完")
        for pid in ids:
            c.request("GET", f"/a/{code}/i/{pid}/s")
            r = c.getresponse()
            r.read()
            self.assertEqual(r.status, 200)


if __name__ == "__main__":
    unittest.main()
