"""上游動畫技能：固定版本、逐檔雜湊，不准裝沒審查過的（只用 Python 內建模組）。"""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SK = ROOT / ".claude" / "skills"
LOCK = json.loads((SK / "UPSTREAM.lock.json").read_text(encoding="utf-8"))
OWN = {"api-contract-audit", "cross-platform-debug", "frontend-audit", "performance-audit",
       "regression-test", "release-check", "security-audit", "sentinel-motion"}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


class UpstreamSkills(unittest.TestCase):
    def test_files_match_pinned_version(self):
        for rel, want in LOCK["檔案"].items():
            p = ROOT / rel
            self.assertTrue(p.is_file(), f"{rel} 不見了")
            self.assertEqual(sha(p), want, f"{rel} 跟固定版本不一樣（改動要使用者同意並重新審查）")

    def test_no_extra_files_in_upstream_skills(self):
        have = {p.relative_to(ROOT).as_posix() for d in SK.iterdir() if d.is_dir() and d.name not in OWN
                for p in d.rglob("*") if p.is_file()}
        self.assertEqual(have, set(LOCK["檔案"]), "上游技能資料夾裡多了或少了檔案（沒審查過的不能放進來）")

    def test_only_approved_skills_installed(self):
        ok = set(LOCK["來源"]["emilkowalski/skills"]["已安裝"]) | OWN
        for d in SK.iterdir():
            if d.is_dir():
                self.assertIn(d.name, ok, f"{d.name} 沒有經過審查核准")
                self.assertNotIn(d.name, LOCK["不准安裝"], f"{d.name} 在不准安裝的名單上")

    def test_license_kept(self):
        self.assertEqual(sha(ROOT / LOCK["來源"]["emilkowalski/skills"]["授權檔"]),
                         LOCK["來源"]["emilkowalski/skills"]["授權檔sha256"])

    def test_no_executable_content(self):
        # 上游技能只能有說明文字：不放腳本、不放會自動執行的設定
        for rel in LOCK["檔案"]:
            self.assertTrue(rel.endswith(".md"), rel)
            head = (ROOT / rel).read_text(encoding="utf-8").split("\n---", 1)[0]
            for bad in ("allowed-tools", "hooks:", "context: fork", "agent:"):
                self.assertNotIn(bad, head, f"{rel} 檔頭有 {bad}")


if __name__ == "__main__":
    unittest.main()
