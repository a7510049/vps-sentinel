"""動態效果檢查的「例外」功能（只用 Python 內建模組）。
例外只能由擁有者核准、寫在 design-system/motion.policy.json；每條要寫明檔案、規則名稱、原因，太寬的不收。"""
import hashlib
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("guard", ROOT / "tools" / "check_motion.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

GOOD = {"id": "E-test", "path": "web/fly.js", "rules": ["motion-api"], "reason": "測試用", "approved_by": "擁有者", "approved_on": "2026-11-28"}


class Exceptions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "design-system", self.root / "design-system")
        lock = json.loads((self.root / "design-system" / "motion.lock.json").read_text())
        for rel in lock:
            t = self.root / rel
            if not t.exists():
                t.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / rel, t)
        (self.root / "web").mkdir()

    def policy(self, exceptions):
        """改 policy 的例外，並把鎖定檔裡 policy 的雜湊跟著改（測試用的暫存資料夾，不影響專案）"""
        pf = self.root / "design-system" / "motion.policy.json"
        d = json.loads(pf.read_text())
        d["exceptions"] = exceptions
        pf.write_text(json.dumps(d))
        lf = self.root / "design-system" / "motion.lock.json"
        lock = json.loads(lf.read_text())
        lock["design-system/motion.policy.json"] = hashlib.sha256(pf.read_bytes()).hexdigest()
        lf.write_text(json.dumps(lock))
        return lock

    def run_scan(self, files, exceptions, use=True):
        lock = self.policy(exceptions)
        for name, body in files.items():
            (self.root / name).write_text(body)
        return guard.scan(self.root, lock, use)

    def test_exception_suppresses_only_named_file_and_rule(self):
        files = {"web/fly.js": "el.animate([], 1);\nel.style.transition = 'x';", "web/app.js": "el.animate([], 1);"}
        found = self.run_scan(files, [GOOD])
        self.assertFalse(any(f.startswith("web/fly.js") and "motion-api" in f for f in found), found)   # 例外：fly.js 的 motion-api
        self.assertTrue(any(f.startswith("web/fly.js") and "inline-style-motion" in f for f in found), found)   # 同一個檔案別的規則照樣查
        self.assertTrue(any(f.startswith("web/app.js") for f in found), found)   # 別的檔案照樣查

    def test_no_exceptions_flag_lists_everything(self):
        found = self.run_scan({"web/fly.js": "el.animate([], 1);"}, [GOOD], use=False)
        self.assertTrue(any("motion-api" in f for f in found))

    def test_incomplete_exception_is_rejected_and_does_not_suppress(self):
        bad = dict(GOOD)
        del bad["reason"]
        found = self.run_scan({"web/fly.js": "el.animate([], 1);"}, [bad])
        self.assertTrue(any("incomplete" in f for f in found), found)
        self.assertTrue(any("motion-api" in f for f in found), found)

    def test_too_broad_exceptions_are_rejected(self):
        for path, rules in [("*", ["motion-api"]), ("**/*.js", ["motion-api"]), ("web/*.js", ["motion-api"]), ("web", ["motion-api"]),
                            ("web/fly.js", ["*"]), ("web/fly.js", []), ("web/fly.js", ["not-a-rule"])]:
            with self.subTest(path=path, rules=rules):
                found = self.run_scan({"web/fly.js": "el.animate([], 1);"}, [{**GOOD, "path": path, "rules": rules}])
                self.assertTrue(any("too broad" in f or "incomplete" in f for f in found), found)
                self.assertTrue(any("motion-api" in f for f in found), found)

    def test_changing_policy_without_lock_update_fails(self):
        self.policy([])
        pf = self.root / "design-system" / "motion.policy.json"
        d = json.loads(pf.read_text())
        d["exceptions"] = [GOOD]
        pf.write_text(json.dumps(d))   # 偷偷加例外、沒有更新鎖定檔
        lock = json.loads((self.root / "design-system" / "motion.lock.json").read_text())
        self.assertTrue(any("motion.policy.json" in f and "protected" in f for f in guard.scan(self.root, lock)))

    def test_project_policy_has_only_valid_exceptions(self):
        lock = json.loads((ROOT / "design-system" / "motion.lock.json").read_text())
        found = guard.scan(ROOT, lock)
        self.assertFalse([f for f in found if "exception" in f or "protected" in f], found)


if __name__ == "__main__":
    unittest.main()
