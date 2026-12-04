"""沒有版本號了：網頁寫「跟 GitHub 同步到哪一次」（2026-12-04 使用者要求：沒有版本概念，以同步 GitHub 為主）"""
import os
import tempfile
import unittest

from test_passkey import load_sentinel

S = load_sentinel()


class Rev(unittest.TestCase):
    def test_from_file(self):
        """安裝時 install.sh 寫的 .rev：短代碼、提交時間"""
        d = tempfile.mkdtemp()
        with open(os.path.join(d, ".rev"), "w") as f:
            f.write("abc1234 1764800000\n")
        self.assertEqual(S.rev_read(d), {"h": "abc1234", "t": 1764800000})

    def test_none(self):
        """沒有 .rev、也不是 git 目錄：什麼都不寫"""
        self.assertEqual(S.rev_read(tempfile.mkdtemp()), {})

    def test_no_version(self):
        self.assertFalse(hasattr(S, "VERSION"), "版本號拿掉了")
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for fn in ("sentinel.py", "install.sh", "web/app.js"):
            with open(os.path.join(root, fn), encoding="utf-8") as f:
                src = f.read()
            self.assertNotIn("VERSION =", src, fn)
            self.assertNotIn("me.version", src, fn)

    def test_install_writes_rev(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "install.sh"), encoding="utf-8") as f:
            self.assertIn('"$DIR/.rev"', f.read())


if __name__ == "__main__":
    unittest.main()
