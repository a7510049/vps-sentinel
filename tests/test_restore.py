"""還原的測試：把備份放回去（放到測試用的資料夾，指令只列出來不真的執行）、原本的檔案先留一份、新主機用的還原連結。只用 Python 內建模組。"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import urllib.parse

import test_backup
from test_backup import start
from test_smoke import ROOT

NAME = "還原測試"


class RestoreTest(unittest.TestCase):
    call = test_backup.BackupTest.call

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.src = os.path.join(cls.tmp, "app")
        os.makedirs(cls.src)
        with open(os.path.join(cls.src, "settings.json"), "w") as f:
            f.write("備份時的內容")
        cls.h = start(cls.tmp, "R", f"BACKUP_PATHS={cls.src}\n", display=NAME)

    @classmethod
    def tearDownClass(cls):
        p, _, _, log = cls.h
        p.terminate()
        p.wait(10)
        log.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def restore(self, src, key, root):
        env = {**os.environ, "SENTINEL_RESTORE_ROOT": root, "SENTINEL_RESTORE_DRY": "1"}
        return subprocess.run([sys.executable, os.path.join(ROOT, "sentinel.py"), "--restore", src, "--yes"],
                              input=key + "\n", capture_output=True, text=True, env=env, timeout=120)

    def test_restore(self):
        port = self.h[1]
        t0 = time.time()
        self.call(port, "/api/backup", {"action": "run"})
        while time.time() < t0 + 90:
            st = self.call(port, "/api/backup")[1]
            if not st["running"] and st["last"] and st["last"]["t"] > t0:
                break
            time.sleep(0.5)
        self.assertTrue(st["last"]["ok"], st["last"])
        self.assertNotIn("key", st)
        key = self.call(port, "/api/backup", {"action": "show_key"})[1]["key"]
        f = glob.glob(os.path.join(self.h[2], "data", "backups", NAME, "*.vsbk"))[-1]
        with open(f, "rb") as fh:
            data = fh.read()

        # 備份裡有還原用的資料
        plain = test_backup.BackupTest.decrypt(self, data, key)[0]
        with tarfile.open(fileobj=__import__("io").BytesIO(plain), mode="r:gz") as t:
            self.assertIn("vsbk-manifest.json", t.getnames())

        # 還原到一個「已經有舊檔案」的地方：舊的先留一份，再放回備份的內容
        root = os.path.join(self.tmp, "root")
        target = os.path.join(root, self.src.lstrip("/"), "settings.json")
        os.makedirs(os.path.dirname(target))
        with open(target, "w") as fh:
            fh.write("還原前的內容")
        out = self.restore(f, key, root)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        with open(target) as fh:
            self.assertEqual(fh.read(), "備份時的內容")
        self.assertIn(f"「{NAME}」", out.stdout)
        self.assertIn("install.sh", out.stdout)                           # 新主機：先把哨兵裝起來
        self.assertIn("systemctl restart vps-sentinel-lite", out.stdout)
        self.assertIn("還原完成 ✅", out.stdout)
        kept = glob.glob(os.path.join(root, "root", "還原前的檔案-*.tar.gz"))
        self.assertEqual(len(kept), 1)
        with tarfile.open(kept[0]) as t:
            self.assertEqual(t.extractfile(os.path.join(self.src.lstrip("/"), "settings.json")).read().decode(), "還原前的內容")
        self.assertTrue(os.path.exists(os.path.join(root, self.h[2].lstrip("/"), "test.conf")))   # 哨兵的設定也放回去了

        # 密碼不對：什麼都不動
        out = self.restore(f, key + "x", os.path.join(self.tmp, "root-bad"))
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("沒有解開", out.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "root-bad")))

        # 新主機用的還原連結：不用登入就能下載加密的備份檔；簽章不對、過期都不行
        code, d, _ = self.call(port, "/api/backup", {"action": "link", "host": NAME})
        self.assertEqual(code, 200, d)
        code, got, _ = self.call(port, "/api/backup-dl?" + d["q"], token=None, raw=True)
        self.assertEqual((code, got), (200, data))
        q = urllib.parse.parse_qs(d["q"])
        bad = urllib.parse.urlencode({"h": NAME, "e": q["e"][0], "s": "0" * 40})
        self.assertEqual(self.call(port, "/api/backup-dl?" + bad, token=None, raw=True)[0], 403)
        old = urllib.parse.urlencode({"h": NAME, "e": "1000", "s": q["s"][0]})
        self.assertEqual(self.call(port, "/api/backup-dl?" + old, token=None, raw=True)[0], 403)
        self.assertEqual(self.call(port, "/api/backup", {"action": "link", "host": "../etc"})[0], 404)
        self.assertEqual(self.call(port, "/api/backup", {"action": "link", "host": NAME}, token="wrong")[0], 401)

        # 用連結還原（新主機的做法）
        out = self.restore(f"http://127.0.0.1:{port}/api/backup-dl?{d['q']}", key, os.path.join(self.tmp, "root2"))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "root2", self.src.lstrip("/"), "settings.json")))


if __name__ == "__main__":
    unittest.main()


class WebRestoreTest(unittest.TestCase):
    """安裝時選「從備份還原」：拿著一次性代碼在網頁上傳備份檔、輸入密碼，背景還原，網頁讀進度"""
    call = test_backup.BackupTest.call

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.src = os.path.join(cls.tmp, "app")
        os.makedirs(cls.src)
        with open(os.path.join(cls.src, "settings.json"), "w") as f:
            f.write("備份時的內容")
        # 先在一台「舊主機」做出備份檔
        cls.old = start(cls.tmp, "OLD", f"BACKUP_PATHS={cls.src}\n", display=NAME)
        cls.state = os.path.join(cls.tmp, "rsw", "state.json")
        os.makedirs(os.path.dirname(cls.state))
        with open(cls.state, "w") as f:                           # 跟 install.sh --restore 寫的一樣
            json.dump({"hash": hashlib.sha256(b"ABCD2345").hexdigest(), "exp": time.time() + 3600, "stage": "wait"}, f)
        cls.root = os.path.join(cls.tmp, "root")
        cls.new = start(cls.tmp, "NEW", "", {"SENTINEL_RESTORE_STATE": cls.state, "SENTINEL_RESTORE_ROOT": cls.root,
                                             "SENTINEL_RESTORE_DRY": "1"}, display="新主機")

    @classmethod
    def tearDownClass(cls):
        for p, _, _, log in (cls.old, cls.new):
            p.terminate()
            p.wait(10)
            log.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_web_restore(self):
        port = self.old[1]
        t0 = time.time()
        self.call(port, "/api/backup", {"action": "run"})
        while time.time() < t0 + 90:
            st = self.call(port, "/api/backup")[1]
            if not st["running"] and st["last"] and st["last"]["t"] > t0:
                break
            time.sleep(0.5)
        key = self.call(port, "/api/backup", {"action": "show_key"})[1]["key"]
        with open(glob.glob(os.path.join(self.old[2], "data", "backups", NAME, "*.vsbk"))[-1], "rb") as f:
            data = f.read()

        n = self.new[1]
        # 沒有代碼：只知道「有在等待還原」，其他都不行
        self.assertEqual(self.call(n, "/api/restore", token=None)[1], {"active": True})
        self.assertEqual(self.call(n, "/api/restore", token=None, headers={"X-Restore-Code": "WRONG-123"})[0], 401)
        self.assertEqual(self.call(n, "/api/restore-upload", data, token=None)[0], 401)
        code = {"X-Restore-Code": "abcd-2345"}                   # 有沒有「-」、大小寫都可以
        c, d, _ = self.call(n, "/api/restore", token=None, headers=code)
        self.assertEqual((c, d["stage"], d["file"]), (200, "wait", False))

        # 上傳不是備份檔的東西：拒絕
        c, d, _ = self.call(n, "/api/restore-upload", b"hello" * 20, token=None, headers=code)
        self.assertEqual(c, 400, d)
        # 上傳備份檔、密碼不對：不會開始
        c, d, _ = self.call(n, "/api/restore-upload", data, token=None, headers=code)
        self.assertEqual(c, 200, d)
        c, d, _ = self.call(n, "/api/restore-run", {"pw": key + "x"}, token=None, headers=code)
        self.assertEqual(c, 400)
        self.assertIn("解開密碼不對", json.loads(d)["message"])
        # 密碼對：背景還原，網頁讀得到進度和結果
        c, d, _ = self.call(n, "/api/restore-run", {"pw": key}, token=None, headers=code)
        self.assertEqual(c, 200, d)
        deadline = time.time() + 60
        while time.time() < deadline:
            d = self.call(n, "/api/restore", token=None, headers=code)[1]
            if d["stage"] == "done":
                break
            time.sleep(0.5)
        pg = d["progress"]
        self.assertTrue(pg["done"] and pg["ok"], pg)
        self.assertEqual(pg["name"], NAME)
        self.assertIn({"label": "哨兵", "ok": True}, pg["result"])
        with open(os.path.join(self.root, self.src.lstrip("/"), "settings.json")) as f:
            self.assertEqual(f.read(), "備份時的內容")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "rsw", "pw")))      # 密碼檔用完就刪掉
        # 還原完就不能再上傳
        self.assertEqual(self.call(n, "/api/restore-upload", data, token=None, headers=code)[0], 400)


class RestoreFailureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_passkey import load_sentinel
        cls.s = load_sentinel()

    def setUp(self):
        import io
        from pathlib import Path
        from unittest.mock import Mock
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rs = self.s.Restore(str(self.root), True, True)
        self.rs.sh = Mock(return_value=True)
        self.rs.say = Mock()
        self.archive = self.root / "input.tar.gz"
        self.target = self.root / "etc/vps-sentinel-lite.conf"
        self.target.parent.mkdir()
        self.target.write_text("old")
        with tarfile.open(self.archive, "w:gz") as tar:
            for name, data in [("etc/vps-sentinel-lite.conf", b"CLOUD_GB=1\n"),
                               ("opt/vps-cloud/data/file", b"new")]:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))

    def test_backup_failure_aborts_before_stop(self):
        from unittest.mock import patch
        with patch.object(tarfile.TarFile, "add", side_effect=OSError("read failed")):
            with self.assertRaisesRegex(OSError, "read failed"):
                self.s.rs_run(self.rs, self.archive)
        self.rs.sh.assert_not_called()
        self.assertEqual(self.target.read_text(), "old")

    def test_failed_extraction_rolls_back_before_restart(self):
        from unittest.mock import patch
        def interrupted(tar, root, members, **kwargs):
            for member in members:
                tar.extract(member, root, **kwargs)
            raise OSError("write failed")

        def command(cmd, **kwargs):
            if cmd[:2] == ["systemctl", "start"]:
                self.assertEqual(self.target.read_text(), "old")
                self.assertFalse((self.root / "opt").exists())
            return True

        self.rs.sh.side_effect = command
        with patch.object(tarfile.TarFile, "extractall", interrupted):
            with self.assertRaisesRegex(OSError, "write failed"):
                self.s.rs_run(self.rs, self.archive)
        self.rs.sh.assert_any_call(["systemctl", "start", "vps-sentinel-lite"])

    def test_cloud_failure_reported(self):
        self.rs.sh.side_effect = lambda cmd, **kw: cmd[0] != "mountpoint"
        self.s.rs_run(self.rs, self.archive)
        self.assertIn(("雲端硬碟", False), self.rs.result)

    def test_mount_permissions(self):
        container = {"name": "app", "image": "app", "mounts": [
            {"type": "volume", "name": "a", "dest": "/a", "rw": True},
            {"type": "bind", "source": "/b", "dest": "/b", "rw": False},
            {"type": "volume", "name": "c", "dest": "/c"}]}
        cmd = self.s.rs_docker_run(container)
        self.assertIn("a:/a", cmd)
        self.assertIn("/b:/b:ro", cmd)
        self.assertIn("c:/c:ro", cmd)
