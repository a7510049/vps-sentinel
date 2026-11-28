#!/usr/bin/env python3
"""存檔後的快速檢查（給 Claude Code 的 PostToolUse 用，只用內建模組）。
從標準輸入讀被改的檔案路徑：.py 查語法、.js 用 node --check、web/ 底下的檔案再跑 style_check。
全部通過什麼都不印；有問題印到標準錯誤並以 2 結束，Claude 會看到。"""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    try:
        path = json.load(sys.stdin).get("tool_input", {}).get("file_path", "")
    except Exception:
        return 0
    if not path or not os.path.isfile(path):
        return 0
    rel = os.path.relpath(path, ROOT)
    if rel.startswith(".."):
        return 0
    bad = []
    if rel.endswith(".py"):
        try:
            compile(open(path, encoding="utf-8").read(), rel, "exec")
        except SyntaxError as e:
            bad.append(f"{rel} 第 {e.lineno} 行寫法有誤：{e.msg}")
    elif rel.endswith(".js"):
        try:
            r = subprocess.run(["node", "--check", path], capture_output=True, text=True, timeout=30)
            if r.returncode:
                bad.append(f"{rel} 寫法有誤：\n{r.stderr.strip()[:600]}")
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
    if not bad and rel.startswith("web/"):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "style_check.py")],
                           capture_output=True, text=True, cwd=ROOT, timeout=60)
        if r.returncode:
            bad.append("樣式檢查沒過：\n" + (r.stdout + r.stderr).strip()[-800:])
    if bad:
        sys.stderr.write("\n".join(bad) + "\n")
        return 2
    return 0

sys.exit(main())
