"""更新哨兵時網頁要知道跑到哪一步（下載、安裝、重新啟動），新版打不開換回舊版也要看得出來。只用 Python 內建模組。"""
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_passkey import load_sentinel

S = load_sentinel()


class SelfStageTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp()
        os.close(fd)
        S.SELF_LOG = self.path

    def tearDown(self):
        os.unlink(self.path)

    def log(self, *lines):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return S.self_last()

    def test_stages(self):
        self.assertEqual(self.log("=== 開始更新哨兵 x ==="), (None, "dl"))
        self.assertEqual(self.log("=== 開始更新哨兵 x ===", "__STEP__ inst")[1], "inst")
        self.assertEqual(self.log("=== 開始更新哨兵 x ===", "__STEP__ inst", "[1/4] 安裝主程式", "[3/4] 防火牆")[1], "inst")
        self.assertEqual(self.log("=== 開始更新哨兵 x ===", "__STEP__ inst", "[1/4] 安裝主程式", "[4/4] 啟動哨兵")[1], "boot")

    def test_result_and_rollback(self):
        last, stage = self.log("=== 開始更新哨兵 x ===", "[4/4] 啟動哨兵", "  ✓ 已啟動，開機也會自動啟動", "__RESULT__ ok 100")
        self.assertEqual(stage, "")
        self.assertEqual(last, {"ok": True, "time": 100.0, "rolled": False})
        last, _ = self.log("=== 開始更新哨兵 x ===", "[4/4] 啟動哨兵", "  ✗ 新版啟動失敗，已換回原本的版本", "__RESULT__ fail 200")
        self.assertEqual(last, {"ok": False, "time": 200.0, "rolled": True})

    def test_new_run_after_old_result(self):
        last, stage = self.log("=== 開始更新哨兵 a ===", "  ✗ 新版啟動失敗，已換回原本的版本", "__RESULT__ fail 1", "=== 開始更新哨兵 b ===")
        self.assertTrue(last["rolled"])
        self.assertEqual(stage, "dl")


class UpdateSourceTest(unittest.TestCase):
    def test_checkout_requires_protected_ancestry_and_contents(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp) / "parent"
            d = parent / "checkout"
            metadata = d / ".git"
            metadata.mkdir(parents=True)
            script = d / "install.sh"
            script.touch(mode=0o700)
            cfg = metadata / "config"
            cfg.touch(mode=0o600)
            lstat = os.lstat
            owners = {}

            def permissions(path):
                st = list(lstat(path))
                st[4] = owners.get(path, 0)  # 用一般帳號執行測試也能模擬 root 擁有的目錄
                if path in ("/", str(Path(tmp).parent)):
                    st[0] = stat.S_IFDIR | 0o755
                return os.stat_result(st)

            with patch.object(S.os, "lstat", side_effect=permissions):
                self.assertTrue(S.trusted_checkout(str(d)))
                for path in (d, parent, metadata, cfg, script):
                    with self.subTest(path=path.name):
                        owners[str(path)] = 1000
                        self.assertFalse(S.trusted_checkout(str(d)))
                        owners.clear()
                        original = path.stat().st_mode
                        path.chmod(original | 0o020)
                        self.assertFalse(S.trusted_checkout(str(d)))
                        path.chmod(original)
                link = parent / "linked"
                link.symlink_to(d, target_is_directory=True)
                self.assertFalse(S.trusted_checkout(str(link)))
                (metadata / "commondir").touch()
                self.assertFalse(S.trusted_checkout(str(d)))
                (metadata / "commondir").unlink()
                cfg.unlink()
                cfg.symlink_to(script)
                self.assertFalse(S.trusted_checkout(str(d)))

    def test_script_only_change_is_update(self):
        """GitHub 上只改了 cloud.sh、install.sh（程式本體沒變）也要算有新版：不然主機上的 cloud.sh 一直是舊的"""
        import subprocess
        g = lambda d, *a: subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)
        with tempfile.TemporaryDirectory() as t:
            up, d = Path(t) / "up", Path(t) / "d"
            up.mkdir()
            g(up, "init", "-q", "-b", "main")
            for n in ("sentinel.py", "cloud.sh", "install.sh"):
                (up / n).write_text(n)
            g(up, "add", ".")
            g(up, "commit", "-qm", "1")
            subprocess.run(["git", "clone", "-q", str(up), str(d)], check=True)
            with patch.object(S, "src_dir", return_value=str(d)), patch.object(S, "build_of", return_value=S.BUILD), \
                    patch.object(S.shutil, "which", return_value="/usr/bin/x"), patch.object(S, "self_running", return_value=False):
                self.assertFalse(S.self_check(force=True)["has"])                     # 都一樣：沒有新版
                (up / "cloud.sh").write_text("cloud.sh 2")
                g(up, "commit", "-qam", "只改 cloud.sh")
                r = S.self_check(force=True)
                self.assertTrue(r["has"])
                self.assertEqual(r["changes"], ["只改 cloud.sh"])
                g(d, "reset", "-q", "--hard", "@{u}")                                  # 更新完（跟網頁更新一樣 reset 到最新）
                self.assertFalse(S.self_check(force=True)["has"])

    def test_unsafe_configured_checkout_cannot_trigger_privileged_operations(self):
        with patch.dict(S.C, {"SRC_DIR": "/untrusted/checkout"}), \
                patch.object(S, "trusted_checkout", return_value=False), \
                patch.object(S, "CLOUD_URL", "http://127.0.0.1:8099"), \
                patch.object(S, "self_running", return_value=False), \
                patch.object(S, "git") as git, patch.object(S, "run") as run:
            self.assertFalse(S.self_check(force=True)["supported"])
            self.assertEqual(S.self_update(), (False, S.UPDATE_SOURCE_ERR))
            self.assertEqual(S.cloud_update(), (False, S.UPDATE_SOURCE_ERR))
            git.assert_not_called()
            run.assert_not_called()

    def test_web_restore_rejects_unsafe_checkout_before_starting(self):
        with patch.dict(S.os.environ, {"SENTINEL_RESTORE_DRY": "0"}), \
                patch.object(S, "rsw_state", return_value={"stage": "wait"}), \
                patch.object(S.os.path, "isfile", return_value=True), \
                patch.object(S, "vsbk_decrypt"), patch.object(S, "src_dir", return_value=""), \
                patch.object(S, "rsw_save") as save, patch.object(S.subprocess, "Popen") as start:
            self.assertEqual(S._rsw_start("fixture"), (False, S.UPDATE_SOURCE_ERR))
            save.assert_not_called()
            start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
