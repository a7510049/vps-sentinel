#!/usr/bin/env python3
"""平行跑全部單元測試（結果跟 python3 -m unittest discover -s tests 一樣，只是快很多）。

做法：每個 tests/test_*.py 各開一個程式去跑，同時最多跑 WORKERS 個，最後合起來報告。
  python3 tools/run_tests.py            全部
  python3 tools/run_tests.py album pin  只跑檔名裡有這些字的
  WORKERS=3 python3 tools/run_tests.py  同時跑的數量（預設 6，或處理器核心數 + 2，取小的）

量速度的測試（SOLO）先跳過，等其他全部跑完再單獨跑：一起跑時旁邊的測試會搶處理器，
相簿的 ffmpeg 又故意調低優先順序，量出來的時間會差好幾倍（空閒 1.7 秒、4 核塞滿變 9 秒）。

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
SOLO = ["test_album.AlbumAddFast"]   # 量速度的測試類別：一起跑時跳過，最後單獨跑

# 子程式：跑一個測試檔（拿掉 SOLO）或單獨跑一個 SOLO 類別；輸出、結束碼跟 python3 -m unittest 一樣
RUNNER = r"""
import sys, unittest
mode, arg, solo = sys.argv[1], sys.argv[2], sys.argv[3:]
L = unittest.defaultTestLoader
if mode == "file":
    def keep(s):
        out = unittest.TestSuite()
        for t in s:
            if isinstance(t, unittest.TestSuite): out.addTest(keep(t))
            elif not any(t.id() == x or t.id().startswith(x + ".") for x in solo): out.addTest(t)
        return out
    suite = keep(L.discover("tests", pattern=arg))
else:
    sys.path.insert(0, "tests")
    suite = L.loadTestsFromName(arg)
sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())
"""


def run_one(path, solo=False):
    name = path if solo else os.path.basename(path)
    t0 = time.time()
    args = ["solo", name] if solo else ["file", name, *SOLO]
    p = subprocess.run([sys.executable, "-W", "ignore", "-c", RUNNER, *args],
                       cwd=ROOT, capture_output=True, text=True)
    out = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"^Ran (\d+) tests? in", out, re.M)
    return (f"{name}（單獨跑）" if solo else name), p.returncode, int(m.group(1)) if m else 0, time.time() - t0, out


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
    names = {os.path.basename(f)[:-3] for f in files}
    for s in SOLO:   # 其他都跑完了，處理器空出來再量速度
        if s.split(".")[0] in names:
            r = run_one(s, solo=True)
            res.append(r)
            print(f"{'ok  ' if r[1] == 0 else 'FAIL'} {r[0]:<30} {r[2]:>3} 項 {r[3]:6.1f} 秒", flush=True)
    bad = [r for r in res if r[1] != 0]
    for name, _, _, _, out in bad:
        print(f"\n===== {name} =====\n{out}")
    total = sum(r[2] for r in res)
    solo = len(res) - len(files)
    print(f"\n{len(files)} 個測試檔、同時跑 {workers} 個" + (f"，量速度的 {solo} 個最後單獨跑" if solo else ""))
    print(f"Ran {total} tests in {time.time() - t0:.3f}s\n")
    print("OK" if not bad else f"FAILED（{len(bad)} 個測試檔：{', '.join(r[0] for r in bad)}）")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
