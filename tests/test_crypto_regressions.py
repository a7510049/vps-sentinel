import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_passkey import load_sentinel
from test_smoke import ROOT


class CryptoRegressionTest(unittest.TestCase):
    def setUp(self):
        self.s = load_sentinel()

    def test_failed_encryption_preserves_files(self):
        s = self.s
        data = Path(s.DATA_DIR, "secret.json")
        s.sec_write(str(data), b"original")
        conf = Path(s.CONF_PATH)
        original = data.read_bytes(), conf.read_bytes()
        for function in ("_seal_lib", "seal_key"):
            with self.subTest(function=function), patch.object(s, function, return_value=None):
                with self.assertRaises(OSError):
                    s.sec_write(str(data), b"replacement")
                with self.assertRaises(OSError):
                    s.write_conf({"TOKEN": "replacement"})
                self.assertEqual((data.read_bytes(), conf.read_bytes()), original)

    def test_old_pin_migrates_and_browser_proof_works_once(self):
        s = self.s
        salt = "ab" * 16
        derived = s._pin_hash("4826", salt, 200000)
        s.pin_save({"hash": derived, "salt": salt, "n": 200000, "temp": True})
        challenge = s.pin_begin()
        record = s.sec_load(s.pin_path())
        self.assertNotIn("hash", record)
        self.assertTrue(record["temp"])
        self.assertTrue(s.pin_login("4826", "local")[0])
        js = Path(ROOT, "web/pin.js").read_text() + """
globalThis.window = {crypto: require("node:crypto").webcrypto};
globalThis.crypto = window.crypto;
pinProof("4826", async () => JSON.parse(process.argv[1])).then(p => console.log(JSON.stringify(p)));
"""
        proof = json.loads(subprocess.check_output(["node", "-e", js, json.dumps(challenge)]))
        self.assertTrue(s.pin_login(proof, "local")[0])
        self.assertFalse(s.pin_login(proof, "local")[0])

    def test_restore_limits_work_before_deriving_keys(self):
        s = self.s
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory, "backup.vsbk")
            archive.write_bytes(b"VSBK" + bytes([2, 17, 8, 16]) + bytes(64))
            with patch.object(s, "_vsbk_keys") as derive, self.assertRaises(ValueError):
                s.vsbk_decrypt(str(archive), None, "test")
            derive.assert_not_called()
            source = Path(directory, "source")
            output = Path(directory, "output")
            source.write_bytes(b"backup contents")
            for n in (15, 17):
                with patch.object(s, "VSBK_SCRYPT", (n, 8, 1)):
                    s.vsbk_encrypt(str(source), str(archive), "test")
                s.vsbk_decrypt(str(archive), str(output), "test")
                self.assertEqual(output.read_bytes(), source.read_bytes())
