#!/usr/bin/env python3
"""平行跑全部單元測試（結果跟 python3 -m unittest discover -s tests 一樣，只是快很多）。

做法：每個 tests/test_*.py 各開一個程式去跑，同時最多跑 WORKERS 個，最後合起來報告。
  python3 tools/run_tests.py            全部
  python3 tools/run_tests.py album pin  只跑檔名裡有這些字的
  WORKERS=3 python3 tools/run_tests.py  同時跑的數量（預設 6，或處理器核心數 + 2，取小的）

最後一行會寫「Ran N tests in X.XXXs」和「OK」或「FAILED」，有失敗的測試檔會印出完整輸出。
只用 Python 內建模組。"""
import concurrent.futures as cf
import glob
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_one(path):
    name = os.path.basename(path)
    t0 = time.time()
    p = subprocess.run([sys.executable, "-W", "ignore", "-m", "unittest", "discover", "-s", "tests", "-p", name],
                       cwd=ROOT, capture_output=True, text=True)
    out = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"^Ran (\d+) tests? in", out, re.M)
    return name, p.returncode, int(m.group(1)) if m else 0, time.time() - t0, out


def main(argv):
    files = sorted(glob.glob(os.path.join(ROOT, "tests", "test_*.py")))
    if argv:
        files = [f for f in files if any(a in os.path.basename(f) for a in argv)]
    if not files:
        print("沒有符合的測試檔")
        return 1
    workers = int(os.environ.get("WORKERS") or min(6, (os.cpu_count() or 2) + 2))
    t0 = time.time()
    res = []
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        for r in ex.map(run_one, sorted(files, key=lambda f: -os.path.getsize(f))):   # 大的檔案先跑，整體比較快收尾
            res.append(r)
            print(f"{'ok  ' if r[1] == 0 else 'FAIL'} {r[0]:<30} {r[2]:>3} 項 {r[3]:6.1f} 秒", flush=True)
    bad = [r for r in res if r[1] != 0]
    for name, _, _, _, out in bad:
        print(f"\n===== {name} =====\n{out}")
    total = sum(r[2] for r in res)
    print(f"\n{len(res)} 個測試檔、同時跑 {workers} 個")
    print(f"Ran {total} tests in {time.time() - t0:.3f}s\n")
    print("OK" if not bad else f"FAILED（{len(bad)} 個測試檔：{', '.join(r[0] for r in bad)}）")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
