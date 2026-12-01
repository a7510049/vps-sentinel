"""PIN 碼登入的測試：設定、登入、輸錯時只暫停該來源。"""
import json
import os
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

from seal_util import read_text
from test_passkey import load_sentinel
from test_smoke import TOKEN, Server


class PinLimitTest(unittest.TestCase):
    def test_source_can_retry_after_lock_expires(self):
        sentinel = load_sentinel()
        now = 1000
        source = "192.0.2.1"
        stored_pin = {"verifier": sentinel.pin_verifier("ab"*32), "salt": "00", "n": 1}
        with patch.object(sentinel, "pin_load", return_value=stored_pin), \
                patch.object(sentinel, "_pin_hash", side_effect=lambda pin, salt, n: "ab"*32 if pin == "4826" else "cd"*32), \
                patch.object(sentinel.time, "monotonic", side_effect=lambda: now):
            for _ in range(sentinel.PIN_LOCK_AFTER):
                self.assertFalse(sentinel.pin_login("1111", source)[0])
            self.assertFalse(sentinel.pin_login("4826", source)[0])
            now += sentinel.PIN_LOCK_MIN * 60
            self.assertTrue(sentinel.pin_login("4826", source)[0])


class PinTest(Server):
    def call(self, path, body, token=None, source=None):
        headers = {"Content-Type": "application/json", **({"X-Token": token} if token else {})}
        if source:
            headers["X-Forwarded-For"] = source
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(body).encode(), method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def pin_file(self):
        return os.path.join(self.tmp.name, "data", "pin.json")

    def test_pin(self):
        # 沒登入不能設定；還沒設定時不能用 PIN 碼登入
        self.assertEqual(self.call("/api/pin", {"action": "set", "pin": "4826"})[0], 401)
        self.assertEqual(self.call("/api/pin-login", {"pin": "4826"})[0], 401)
        self.assertFalse(self.call("/api/passkey-login", {"action": "has"})[1]["pin"])

        # 太短、不是數字、太好猜的都不收
        for bad in ("123", "12ab", "48#6", "４８２６", "4826\n", "0000", "1234", "987654", "123456789"):
            with self.subTest(pin=bad):
                self.assertEqual(self.call("/api/pin", {"action": "set", "pin": bad}, TOKEN)[0], 400)

        code, d = self.call("/api/pin", {"action": "set", "pin": "4826"}, TOKEN)
        self.assertEqual(code, 200, d)
        self.assertTrue(d["on"])
        self.assertTrue(self.call("/api/passkey-login", {"action": "has"})[1]["pin"])
        self.assertNotIn("4826", [str(v) for v in json.loads(read_text(self.conf, self.pin_file())).values()])  # 存的是雜湊，不是 PIN 碼本身（雜湊的十六進位裡剛好有 4826 不算）

        code, d = self.call("/api/pin-login", {"pin": "4826", "dev": "iPhone・Safari"})
        self.assertEqual(code, 200)
        self.assertTrue(d["token"].startswith("vss_"))              # 拿到的是這台裝置自己的鑰匙，不是存取密碼
        self.assertNotEqual(d["token"], TOKEN)
        self.assertEqual(self.call("/api/sessions", {"action": "list"}, d["token"])[0], 200)

        # 連續輸錯 5 次：暫停，連對的也不能用
        for i in range(4):
            code, d = self.call("/api/pin-login", {"pin": "1111"})
            self.assertEqual(code, 401)
            self.assertIn(f"再錯 {4 - i} 次", d["message"])
        code, d = self.call("/api/pin-login", {"pin": "1111"})
        self.assertIn("分鐘後再試", d["message"])
        self.assertEqual(self.call("/api/pin-login", {"pin": "4826"})[0], 401)
        self.assertGreater(self.call("/api/pin", {"action": "status"}, TOKEN)[1]["locked"], 0)

        # 舊檔案的全站鎖定與累計次數不再影響其他來源
        p = json.loads(read_text(self.conf, self.pin_file()))
        p.update(fails=9, streak=4, lock_until=4_000_000_000)
        with open(self.pin_file(), "w", encoding="utf-8") as f:
            json.dump(p, f)
        other = "192.0.2.1"
        self.assertEqual(self.call("/api/pin-login", {"pin": "1111"}, source=other)[0], 401)
        self.assertEqual(self.call("/api/pin-login", {"pin": "4826"}, source=other)[0], 200)
        _, d = self.call("/api/pin", {"action": "status"}, TOKEN, source=other)
        self.assertTrue(d["on"])
        self.assertEqual(d["locked"], 0)

        # 其他來源登入不會解除這個來源的暫停，用密碼登入這個來源才會解除
        self.assertEqual(self.call("/api/pin-login", {"pin": "4826"})[0], 401)
        self.assertEqual(self.call("/api/login", {"pw": TOKEN})[0], 200)
        self.assertEqual(self.call("/api/pin-login", {"pin": "4826"})[0], 200)

        # 網頁送的是算好的答案，PIN 碼本身不在網路上傳；題目只能用一次
        import hashlib
        import hmac
        salt = "00112233445566778899aabbccddeeff"
        h = hashlib.pbkdf2_hmac("sha256", b"7391", bytes.fromhex(salt), 200000).hex()
        self.assertEqual(self.call("/api/pin", {"action": "set", "pin": {"salt": salt, "n": 200000, "hash": h}}, TOKEN)[0], 200)
        client = hmac.digest(bytes.fromhex(h), b"Client Key", "sha256")
        verifier = hashlib.sha256(client).digest()
        self.assertEqual(json.loads(read_text(self.conf, self.pin_file()))["verifier"], verifier.hex())
        b = self.call("/api/pin-login", {"action": "begin"})[1]
        self.assertEqual((b["salt"], b["n"]), (salt, 200000))
        signature = hmac.digest(verifier, b["nonce"].encode(), "sha256")
        proof = bytes(a ^ b for a, b in zip(client, signature)).hex()
        code, d = self.call("/api/pin-login", {"pin": {"nonce": b["nonce"], "proof": proof}})
        self.assertEqual(code, 200, d)
        self.assertEqual(self.call("/api/pin-login", {"pin": {"nonce": b["nonce"], "proof": proof}})[0], 401)   # 同一題再送一次不行
        b = self.call("/api/pin-login", {"action": "begin"})[1]
        self.assertEqual(self.call("/api/pin-login", {"pin": {"nonce": b["nonce"], "proof": "0" * 64}})[0], 401)
        self.assertEqual(self.call("/api/pin", {"action": "set", "pin": {"salt": "zz", "n": 5, "hash": h}}, TOKEN)[0], 400)

        # 重新設定、再關閉
        self.assertEqual(self.call("/api/pin", {"action": "set", "pin": "5091"}, TOKEN)[0], 200)
        code, d = self.call("/api/pin", {"action": "off"}, TOKEN)
        self.assertEqual(code, 200)
        self.assertFalse(d["on"])


if __name__ == "__main__":
    unittest.main()
