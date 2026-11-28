"""動態效果遷移期間的「只准減少」檢查（只用 Python 內建模組）。

Motion Guard 嚴格模式（tools/check_motion.py）在遷移完成前還過不了；在那之前用這個檔案守住：
  - 任何檔案、任何規則的筆數都不能比 tools/motion-baseline.json 多（新增特效會直接失敗）。
  - 筆數變少了，要把基準也調低（只能往下，`python3 tests/test_motion_baseline.py --lower`）。
  - Motion Guard 自己的受保護檔案被改過也算失敗。
  - 檢查器不掃 .py，這裡補掃後端字串裡內嵌的 css 動畫／過場。
基準只准往下調；往上調要使用者明確同意（等於新增特效）。
"""
import collections
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_FILE = ROOT / "tools" / "motion-baseline.json"
spec = importlib.util.spec_from_file_location("guard", ROOT / "tools" / "check_motion.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
LINE = re.compile(r"^(.+?):(\d+): (\S+): ")


def measure():
    """回傳 ({"檔案|規則": 筆數}, [受保護檔案的問題])"""
    lock = json.loads((ROOT / "design-system" / "motion.lock.json").read_text(encoding="utf-8"))
    counts, broken = collections.Counter(), []
    for line in guard.scan(ROOT, lock, False):   # 不算例外：核准的例外也不能偷偷變多
        m = LINE.match(line)
        if m:
            counts[f"{m[1]}|{m[3]}"] += 1
        else:
            broken.append(line)
    # 檢查器的盲點：後端 .py 字串裡寫的 css（登入頁、分享頁…）
    for p in sorted(ROOT.glob("*.py")):
        s = p.read_text(encoding="utf-8")
        for rule in ("css-motion", "keyframes"):
            n = len(re.findall(guard.RULES[rule], s))
            if n:
                counts[f"{p.name}|{rule}"] += n
    return dict(counts), broken


def load_base():
    return json.loads(BASE_FILE.read_text(encoding="utf-8"))["筆數"]


class MotionBaseline(unittest.TestCase):
    def test_protected_files_intact(self):
        _, broken = measure()
        self.assertEqual(broken, [], "Motion Guard 的受保護檔案被改動或不見了（要改先問使用者）")

    def test_never_more_than_baseline(self):
        now, _ = measure()
        base = load_base()
        more = {k: (base.get(k, 0), n) for k, n in now.items() if n > base.get(k, 0)}
        self.assertEqual(more, {}, "動態效果變多了（基準→現在）：不能新增特效；要新增請先問使用者")

    def test_baseline_not_stale(self):
        now, _ = measure()
        base = load_base()
        fewer = {k: (n, now.get(k, 0)) for k, n in base.items() if now.get(k, 0) < n}
        self.assertEqual(fewer, {}, "動態效果變少了（基準→現在）：請執行 python3 tests/test_motion_baseline.py --lower 把基準調低")


def lower():
    now, broken = measure()
    base = load_base()
    if broken:
        sys.exit("受保護檔案有問題，不能調基準：\n" + "\n".join(broken))
    up = {k: (base.get(k, 0), n) for k, n in now.items() if n > base.get(k, 0)}
    if up:
        sys.exit(f"有變多的項目，基準只准往下調：{up}")
    data = json.loads(BASE_FILE.read_text(encoding="utf-8"))
    data["筆數"] = dict(sorted(now.items()))
    data["合計"] = sum(now.values())
    BASE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("基準已調低，合計", data["合計"])


if __name__ == "__main__":
    if "--lower" in sys.argv:
        lower()
    else:
        unittest.main()
