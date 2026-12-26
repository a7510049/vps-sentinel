#!/usr/bin/env python3
"""
哨站：用手機或電腦隨時查看 VPS 狀態
- 單一檔案，只用 Python 內建模組（不用另外安裝任何套件）
- 網頁儀表板：電腦版、手機版各自設計，可加到手機主畫面當 App 用
- 即時狀態、30 分鐘歷史曲線、Docker 容器與系統服務、一鍵更新系統
- 可選：Telegram 通知、多台 VPS 一起看
設定檔：/etc/vps-sentinel-lite.conf（可用環境變數 SENTINEL_CONF 指定別的位置）
"""
import base64
import bisect
import csv
import fcntl
import glob
import gzip
import hashlib
import hmac
import http.client
import io
import ipaddress
import html
import json
import math
import os
import posixpath
import re
import secrets
import string
import shutil
import ssl
import shlex
import signal
import socket
import sqlite3
import stat
import subprocess
import tarfile
import tempfile
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
import urllib.parse
import urllib.error
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ───────────────────────── 哨兵備份檔（.vsbk）─────────────────────────
# 哨兵專用的備份格式：外面是自己的檔案格式，裡面用的是成熟、標準的加密方法（不自己發明加密）：
#   - 密碼 → 金鑰：scrypt（Python 內建；故意算得很慢又吃記憶體，就算密碼被拿去猜也猜很久）
#   - 加密內容：AES-256（系統的 openssl 來算，CTR 模式）
#   - 防竄改：HMAC-SHA256（先加密再簽，打開前先檢查，密碼不對或檔案被改過一個位元都會發現）
# 檔案內容：「VSBK」＋版本＋scrypt 參數(log2 N, r, p)＋鹽(16)＋隨機數(16)＋加密後的內容＋簽章(32)
# 每個檔案的鹽和隨機數都不一樣，所以每個檔案的加密金鑰也都不一樣。
# 版本 2：每個檔案有自己的密碼（＝用總密碼和這個檔案的鹽算出來的，HMAC-SHA256，反推不回總密碼），
#   Telegram 上只給這份的密碼，就算外流也只打得開這一份；總密碼（網頁上那組）每一份都打得開。
VSBK_MAGIC = b"VSBK"
VSBK_HEAD = 40
VSBK_SCRYPT = (17, 8, 1)                          # N=131072、r=8、p=1：大約要 128 MB 記憶體、不到一秒（4.21 以前是 2^15；參數寫在檔頭，舊檔照樣能開）


def _vsbk_keys(pw, salt, nonce, n, r, p):
    m = hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=1 << n, r=r, p=p, maxmem=256 << 20, dklen=64)
    enc = hmac.new(m[:32], b"vsbk-enc" + nonce, hashlib.sha256).hexdigest()
    mac = hmac.new(m[32:], b"vsbk-mac" + nonce, hashlib.sha256).digest()
    return enc, mac


def _vsbk_aes(enc, src, dst, decrypt=False):
    """AES-256-CTR。金鑰用環境變數交給 openssl（不放在指令列上，別的程式看不到）；
    openssl 會把這串（每個檔案都不同的）金鑰材料再轉成真正的金鑰和起始值"""
    if not shutil.which("openssl"):
        raise OSError("主機上沒有 openssl")
    r = subprocess.run(["openssl", "enc", "-aes-256-ctr", *(["-d"] if decrypt else []), "-pbkdf2", "-iter", "1",
                        "-md", "sha256", "-nosalt", "-pass", "env:VSBK_K", "-in", src, "-out", dst],
                       env=dict(os.environ, VSBK_K=enc), capture_output=True, timeout=3600)
    if r.returncode != 0:
        raise OSError("openssl 執行失敗：" + r.stderr.decode(errors="replace").strip()[:200])


def vsbk_file_pass(master, salt):
    """這個檔案自己的密碼：4 組 5 個字（大約 99 位元，跟自動產生的總密碼一樣強）"""
    abc = "abcdefghjkmnpqrstuvwxyz23456789"
    v = int.from_bytes(hmac.new(master.encode("utf-8"), b"vsbk-file" + salt, hashlib.sha256).digest(), "big")
    out = []
    for _ in range(20):
        v, i = divmod(v, len(abc))
        out.append(abc[i])
    return "-".join("".join(out[i:i + 5]) for i in range(0, 20, 5))


def vsbk_pass_of(path, master):
    """備份檔自己的密碼（舊版做的檔案沒有，回傳空字串）"""
    try:
        with open(path, "rb") as f:
            head = f.read(VSBK_HEAD)
    except OSError:
        return ""
    if len(head) < VSBK_HEAD or head[:4] != VSBK_MAGIC or head[4] != 2:
        return ""
    return vsbk_file_pass(master, head[8:24])


def vsbk_encrypt(src, dst, master):
    """用總密碼加密；實際上鎖的是這個檔案自己的密碼（見上面版本 2 的說明）"""
    salt, nonce = os.urandom(16), os.urandom(16)
    head = VSBK_MAGIC + bytes([2, *VSBK_SCRYPT]) + salt + nonce
    enc, mac = _vsbk_keys(vsbk_file_pass(master, salt), salt, nonce, *VSBK_SCRYPT)
    ct = dst + ".ct"
    try:
        _vsbk_aes(enc, src, ct)
        h = hmac.new(mac, head, hashlib.sha256)
        with open(ct, "rb") as fi, open(dst, "wb") as fo:
            fo.write(head)
            for chunk in iter(lambda: fi.read(1 << 20), b""):
                h.update(chunk)
                fo.write(chunk)
            fo.write(h.digest())
    finally:
        if os.path.exists(ct):
            os.remove(ct)


def vsbk_decrypt(src, dst, pw):
    """解開 .vsbk（總密碼或這份自己的密碼都可以）；密碼不對或檔案壞掉會丟出 ValueError（先檢查簽章，沒問題才解）。
    dst 是 None 的話只檢查密碼對不對"""
    size = os.path.getsize(src)
    with open(src, "rb") as f:
        head = f.read(VSBK_HEAD)
        if len(head) < VSBK_HEAD or head[:4] != VSBK_MAGIC or size < VSBK_HEAD + 32:
            raise ValueError("這不是哨兵的備份檔")
        if head[4] not in (1, 2):
            raise ValueError("這個備份檔是比較新版的哨兵做的，請先更新哨兵")
        n, r, p = head[5], head[6], head[7]
        if not (10 <= n <= 22 and 1 <= r <= 32 and 1 <= p <= 16 and (1 << n) * r * p <= (1 << 17) * 8):
            raise ValueError("備份檔壞了")
        tries = [pw]
        if head[4] == 2:                                 # 打的可能是總密碼，也可能是這份自己的密碼
            tries.append(vsbk_file_pass(pw, head[8:24]))
        keys = [_vsbk_keys(t, head[8:24], head[24:40], n, r, p) for t in tries]
        hs = [hmac.new(mac, head, hashlib.sha256) for _, mac in keys]
        ct = dst + ".ct" if dst else None
        try:
            with open(ct or os.devnull, "wb") as fo:
                left = size - VSBK_HEAD - 32
                while left > 0:
                    chunk = f.read(min(left, 1 << 20))
                    if not chunk:
                        raise ValueError("備份檔不完整")
                    for h in hs:
                        h.update(chunk)
                    fo.write(chunk)
                    left -= len(chunk)
            tag = f.read(32)
            ok = [k for (k, _), h in zip(keys, hs) if hmac.compare_digest(h.digest(), tag)]
            if not ok:
                raise ValueError("解開密碼不對，或是備份檔被改過、壞掉了")
            if dst:
                _vsbk_aes(ok[0], ct, dst, decrypt=True)
        finally:
            if ct and os.path.exists(ct):
                os.remove(ct)


VSBK_PART = re.compile(r"^(.*) 第(\d+)／(\d+)段\.vsbk$")


def vsbk_part_name(base, i, n):
    """「主機 2026-11-08 04.00.vsbk」切成好幾段時第 i 段的檔名：「主機 2026-11-08 04.00 第1／3段.vsbk」"""
    return f"{re.sub(r'[.]vsbk$', '', base)} 第{i}／{n}段.vsbk"


def vsbk_whole(src, td):
    """src 是分段的其中一段：找同一個資料夾裡的其他段，照順序接成一個完整的備份檔放在 td；不是分段的直接回傳 src"""
    m = VSBK_PART.match(os.path.basename(src))
    if not m:
        return src
    base, n = m.group(1), int(m.group(3))
    folder = os.path.dirname(os.path.abspath(src))
    parts = [os.path.join(folder, f"{base} 第{i}／{n}段.vsbk") for i in range(1, n + 1)]
    miss = [str(i) for i, p in enumerate(parts, 1) if not os.path.isfile(p)]
    if miss:
        raise ValueError(f"少了第 {'、'.join(miss)} 段（{n} 段要放在同一個資料夾）")
    dst = os.path.join(td, "whole.vsbk")
    with open(dst, "wb") as fo:
        for p in parts:
            with open(p, "rb") as fi:
                shutil.copyfileobj(fi, fo, 1 << 20)
    return dst


def vsbk_cli(args):
    """python3 sentinel.py --decrypt 備份檔.vsbk [解開後的檔名]：在任何有 Python 和 openssl 的主機上都能用"""
    if not args or not os.path.isfile(args[0]):
        sys.exit("用法：python3 sentinel.py --decrypt 備份檔.vsbk")
    os.umask(0o077)                                # 解開的檔案裡有密碼：只有自己讀得到
    src = args[0]
    m = VSBK_PART.match(os.path.basename(src))
    plain = os.path.join(os.path.dirname(src), m.group(1)) if m else re.sub(r"\.vsbk$", "", src)
    dst = args[1] if len(args) > 1 else plain + (".tar.gz" if not plain.endswith(".tar.gz") else "")
    if os.path.exists(dst):
        sys.exit(f"{dst} 已經存在，請先移走或換一個檔名")
    if sys.stdin.isatty():
        import getpass
        pw = getpass.getpass("解開密碼：")
    else:
        pw = sys.stdin.readline().rstrip("\r\n")
    td = tempfile.mkdtemp(prefix="vsbk-", dir=os.path.dirname(os.path.abspath(dst)))
    try:
        vsbk_decrypt(vsbk_whole(src, td), dst, pw)
    except (ValueError, OSError) as e:
        if os.path.exists(dst):
            os.remove(dst)
        sys.exit(f"沒有解開：{e}")
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print(f"已解開：{dst}\n放回原位：sudo tar -xzf {shlex.quote(dst)} -C /")
    sys.exit(0)


# ───────────────────────── 還原（sudo python3 sentinel.py --restore）─────────────────────────
# 一個指令把備份放回去，並讓服務回到原本的樣子：
#   1. 拿到備份檔（這台上的、或是哨兵網頁上產生的還原連結）→ 解開 → 列出內容、確認
#   2. 先把這台現在的檔案留一份（還原錯了可以放回去）
#   3. 新主機：先用系統內建的套件裝好 Docker、nginx，哨兵自己用 install.sh 裝好
#   4. 停掉相關服務 → 放回檔案 → n8n 容器照原本的設定建回來 → 哨兵、3x-ui、網站重新啟動
#   5. 一項一項檢查有沒有跑起來，提醒網址（網域）要不要改指向這台
# 3x-ui 不會自動安裝（要跑它官方的安裝程式），缺的話會先告訴使用者。
# 測試用：SENTINEL_RESTORE_ROOT＝放回到哪個資料夾（預設 /）；SENTINEL_RESTORE_DRY=1＝不真的執行指令，只列出來
RS_MANIFEST = "vsbk-manifest.json"
RS_HERE = os.path.dirname(os.path.abspath(__file__))
# install.sh、cloud.sh 在專案資料夾（git clone 的地方）；從網頁還原時哨兵會告訴我們在哪
RS_SRC = next((d for d in (os.environ.get("SENTINEL_SRC"), RS_HERE) if d and os.path.isfile(os.path.join(d, "install.sh"))), RS_HERE)
RS_UNIT = "/etc/systemd/system/vps-sentinel-lite.service"


def rs_conf_text(text):
    out = {}
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def rs_conf(path):
    try:
        with open(path, encoding="utf-8") as f:
            return rs_conf_text(f.read())
    except OSError:
        return {}


class Restore:
    def __init__(self, root, dry, yes, status=None):
        self.root, self.dry, self.yes, self.status = root, dry, yes, status
        self.cmds, self.result, self.log = [], [], []
        self.name, self.after = "", ""

    def say(self, text=""):
        """印出來；從網頁還原時也寫進進度檔，網頁每隔一下來讀"""
        print(text, flush=True)
        self.log += [ln for ln in str(text).split("\n") if ln.strip()]
        self.save()

    def save(self, done=False, error=""):
        if not self.status:
            return
        d = {"t": time.time(), "done": done, "error": error, "name": self.name, "log": self.log[-200:],
             "result": [{"label": a, "ok": b} for a, b in self.result], "after": self.after,
             "ok": done and not error and all(b for _, b in self.result)}
        tmp = self.status + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(tmp, self.status)
        except OSError:
            pass

    def p(self, path):
        """原本的絕對路徑 → 這次要放回去的位置"""
        return os.path.join(self.root, path.lstrip("/"))

    def sh(self, cmd, timeout=900, cwd=None, quiet=True, env=None):
        """執行指令；成功回傳 True。測試時只記下來"""
        self.cmds.append(" ".join(shlex.quote(c) for c in cmd))
        if self.dry:
            self.say("   （測試，不執行）" + self.cmds[-1])
            return True
        try:
            r = subprocess.run(cmd, cwd=cwd, timeout=timeout, stdin=subprocess.DEVNULL, env={**os.environ, **(env or {})},
                               stdout=subprocess.DEVNULL if quiet else None, stderr=subprocess.DEVNULL if quiet else None)
            return r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def has(self, prog):
        return self.dry or bool(shutil.which(prog))

    def ask(self, q):
        if self.yes:
            return True
        try:
            return input(q).strip().lower() in ("y", "yes", "是", "好")
        except EOFError:
            return False


def rs_pick_local():
    """沒指定檔案：列出這台上的備份讓使用者選"""
    conf = rs_conf(os.environ.get("SENTINEL_CONF", "/etc/vps-sentinel-lite.conf"))
    fs = []
    for r in (os.path.join(conf.get("CLOUD_DIR", "/srv/cloud"), "哨兵備份"),
              os.path.join(conf.get("DATA_DIR", "/var/lib/vps-sentinel-lite"), "backups")):
        fs += glob.glob(os.path.join(r, "*", "*.vsbk"))
    fs = sorted(fs, key=os.path.getmtime, reverse=True)[:20]
    if not fs:
        sys.exit("這台上找不到備份檔。請在指令後面加上備份檔的位置，或哨兵網頁上產生的還原連結")
    print("這台上的備份（最新的在最上面）：")
    for i, f in enumerate(fs, 1):
        print(f"  {i:>2}. {os.path.basename(os.path.dirname(f))}／{os.path.basename(f)}")
    try:
        n = int(input("要還原哪一份？輸入編號：").strip())
    except (ValueError, EOFError):
        sys.exit("沒有選，結束")
    if not 1 <= n <= len(fs):
        sys.exit("沒有這個編號")
    return fs[n - 1]


def rs_download(url, td):
    print("下載備份檔中…")
    dst = os.path.join(td, "download.vsbk")
    try:
        with urllib.request.urlopen(url, timeout=900) as r, open(dst, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
    except urllib.error.HTTPError as e:
        sys.exit("還原連結過期或不對，請在哨兵網頁上重新產生一個" if e.code in (403, 404) else f"下載失敗（錯誤 {e.code}）")
    except Exception as e:  # noqa: BLE001
        sys.exit(f"下載失敗：{e}")
    return dst


def rs_members(tar):
    """檢查備份裡的每個檔案：只接受一般檔案、資料夾、捷徑，而且不能跑到別的地方去
    （也不能放在備份裡另一個捷徑「底下」或與捷徑同路徑：不然會順著捷徑寫到別的地方，例如 etc/x → /root 再放 etc/x/檔案）"""
    out, links, seen = [], set(), set()
    for m in tar.getmembers():
        parts = m.name.split("/")
        if m.name.startswith("/") or ".." in parts or not (m.isfile() or m.isdir() or m.issym()):
            continue
        norm = os.path.normpath(m.name).split("/")
        if norm == ["."]:
            continue
        full = "/".join(norm)
        if any("/".join(norm[:i]) in links for i in range(1, len(norm) + 1)):
            continue
        if m.issym():
            if not m.linkname:
                continue
            if not m.linkname.startswith("/"):
                tgt = posixpath.normpath(posixpath.join(posixpath.dirname(full), m.linkname))
                if tgt == ".." or tgt.startswith("../"):
                    continue
            links.add(full)
        elif full in seen:
            continue
        seen.add(full)
        if m.name == RS_MANIFEST or (len(parts) == 1 and m.name.endswith(".txt")):
            continue                                    # 還原說明、還原資料：不用放到主機上
        out.append(m)
    return out


def rs_items(names, man, conf_path):
    """從備份內容判斷有哪些服務"""
    def any_in(prefix):
        return any(n == prefix or n.startswith(prefix + "/") for n in names)
    return {"sentinel": conf_path.lstrip("/") in names, "xui": any_in("etc/x-ui"), "nginx": any_in("etc/nginx"),
            "caddy": any_in("etc/caddy"), "acme": any_in("root/.acme.sh"), "cloud": any_in("opt/vps-cloud/data"),
            "n8n": bool(man.get("containers"))}


def rs_docker_run(c):
    """照備份時記下來的設定，把容器建回來"""
    cmd = ["docker", "run", "-d", "--name", c["name"]]
    if c.get("restart") and c["restart"] != "no":
        cmd += ["--restart", c["restart"]]
    for e in c.get("env") or []:
        cmd += ["-e", e]
    for p in c.get("ports") or []:
        cmd += ["-p", p]
    for m in c.get("mounts") or []:
        mode = "" if m.get("rw") is True else ":ro"
        cmd += ["-v", f"{m['name'] if m.get('type') == 'volume' else m['source']}:{m['dest']}{mode}"]
    if c.get("network") not in (None, "", "default", "bridge"):
        cmd += ["--network", c["network"]]
    return cmd + [c["image"]]


def restore_cli(args):
    """sudo python3 sentinel.py --restore [備份檔或還原連結] [--yes] [--password-file 檔案] [--status 進度檔]
    --password-file：密碼放在檔案裡（讀完就刪掉）；--status：把進度寫成 JSON（網頁還原用）"""
    opts, rest, it = {}, [], iter(args)
    for a in it:
        if a in ("--password-file", "--status"):
            opts[a] = next(it, "")
        elif a == "--yes":
            opts[a] = True
        else:
            rest.append(a)
    root = os.environ.get("SENTINEL_RESTORE_ROOT", "/")
    rs = Restore(root, os.environ.get("SENTINEL_RESTORE_DRY") == "1", bool(opts.get("--yes")), opts.get("--status") or None)
    td = tempfile.mkdtemp(prefix="vsrestore-")
    os.chmod(td, 0o700)
    try:
        if root == "/" and os.geteuid() != 0:
            sys.exit("請用 sudo 執行：sudo python3 sentinel.py --restore")
        src = rest[0] if rest else rs_pick_local()
        if re.match(r"https?://", src):
            src = rs_download(src, td)
        elif not os.path.isfile(src):
            sys.exit(f"找不到備份檔：{src}")
        else:
            try:
                src = vsbk_whole(src, td)              # Telegram 上分段的：其他段在同一個資料夾就自動接回來
            except (ValueError, OSError) as e:
                sys.exit(f"沒有解開：{e}")
        if opts.get("--password-file"):
            try:
                with open(opts["--password-file"], encoding="utf-8") as f:
                    pw = f.read().rstrip("\r\n")
            finally:
                try:
                    os.remove(opts["--password-file"])
                except OSError:
                    pass
        elif sys.stdin.isatty():
            import getpass
            pw = getpass.getpass("解開密碼（總密碼或這份自己的密碼都可以）：")
        else:
            pw = sys.stdin.readline().rstrip("\r\n")
        tgz = os.path.join(td, "backup.tar.gz")
        try:
            vsbk_decrypt(src, tgz, pw)
        except (ValueError, OSError) as e:
            sys.exit(f"沒有解開：{e}")
        rs_run(rs, tgz)
    except SystemExit as e:
        if e.code not in (0, None):
            rs.save(done=True, error=str(e.code))
        raise
    except Exception as e:  # noqa: BLE001
        rs.save(done=True, error=f"還原到一半出錯了：{e}")
        raise
    finally:
        shutil.rmtree(td, ignore_errors=True)
    rs.save(done=True)
    sys.exit(1 if any(not ok for _, ok in rs.result) else 0)


def rs_journal(rs, members, journal):
    """覆寫前在同一個檔案系統保留舊檔；依寫入順序記錄，以便逆序回復。"""
    for member in members:
        path = os.path.normpath(rs.p(member.name))
        parent = os.path.dirname(path)
        missing = []
        while not os.path.exists(parent):
            missing.append(parent)
            parent = os.path.dirname(parent)
        for directory in reversed(missing):
            os.mkdir(directory)
            journal.append((directory, None, None))
        saved = metadata = None
        if os.path.lexists(path):
            info = os.lstat(path)
            if stat.S_ISDIR(info.st_mode) and member.isdir():
                metadata = info
            elif stat.S_ISDIR(info.st_mode) or member.isdir():
                raise OSError(f"還原檔案類型不符：{path}")
            else:
                folder = tempfile.mkdtemp(prefix=".vsrestore-", dir=os.path.dirname(path))
                saved = os.path.join(folder, "original")
                try:
                    os.rename(path, saved)
                except OSError:
                    os.rmdir(folder)
                    raise
        journal.append((path, saved, metadata))
        yield member


def rs_undo(journal):
    errors = []
    for path, saved, metadata in reversed(journal):
        try:
            if metadata:
                if os.geteuid() == 0:
                    os.chown(path, metadata.st_uid, metadata.st_gid)
                os.chmod(path, metadata.st_mode)
                os.utime(path, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
            elif saved:
                os.replace(saved, path)
                os.rmdir(os.path.dirname(saved))
            elif os.path.islink(path) or os.path.isfile(path):
                os.unlink(path)
            elif os.path.isdir(path):
                os.rmdir(path)
        except OSError as exc:
            errors.append(str(exc))
    if errors:
        raise RuntimeError("回復舊檔失敗：" + "、".join(errors))


# 哨兵自己抓來的資料（機場起降的飛機資料庫、標誌、航班表、照片、相簿縮圖／地圖快取）：還原後會自己重抓，不用備份
BK_REGEN = ("aircraft-db", "fly-logos", "flags", "fids", "fly-photos.json", "fly-owners.json", "fly-aircraft.json", "peers-cache.json", "album-cache", "album-tiles")


def rs_run(rs, tgz):
    with tarfile.open(tgz, "r:gz") as tar:
        try:
            man = json.load(tar.extractfile(RS_MANIFEST))
        except (KeyError, ValueError, AttributeError):
            man = {}                                   # 1.34 以前做的備份沒有還原資料，從內容判斷
        conf_path = man.get("conf") or "/etc/vps-sentinel-lite.conf"
        try:                                           # 備份裡的哨兵設定（網域、連接埠：新主機安裝時要用）
            bconf = rs_conf_text(tar.extractfile(conf_path.lstrip("/")).read().decode("utf-8", "replace"))
        except (KeyError, AttributeError):
            bconf = {}
        members = rs_members(tar)
        items = rs_items({m.name for m in members}, man, conf_path)
        cur = rs_conf(rs.p(conf_path))
        here = cur.get("NAME") or ""
        rs.name = man.get("name") or bconf.get("NAME") or ""
        rs.say(f"\n這份備份：「{man.get('name') or bconf.get('NAME') or '（舊版備份）'}」{man.get('when') or ''}")
        rs.say("裡面有：" + "、".join(man.get("items") or [k for k, v in items.items() if v]))
        if here and man.get("name") and here != man["name"]:
            rs.say(f"⚠️ 這台現在叫「{here}」，但這份是「{man['name']}」的備份；還原後這台會變成「{man['name']}」的設定")
        xui_missing = items["xui"] and not os.path.exists(rs.p("/usr/local/x-ui/x-ui")) and not rs.dry
        if xui_missing:
            rs.say("⚠️ 這台還沒有裝 3x-ui。建議先用 3x-ui 官方的安裝指令裝好（裝的時候問的問題都按 Enter），再執行一次還原；"
                  "不先裝的話，3x-ui 的設定一樣會放回去，裝好之後就會用回原本的設定。")
        rs.say("還原會蓋掉這台上同樣位置的檔案（會先另外留一份）。")
        if any(m.get("rw") is None for c in man.get("containers") or [] if not c.get("compose")
               for m in c.get("mounts") or []):
            rs.say("⚠️ 舊備份缺少掛載權限。若需重建容器，這些掛載將設為唯讀；請核對原設定。")
        if not rs.ask("要開始還原嗎？輸入 y 繼續："):
            sys.exit("沒有還原")

        # 1. 先把現在的檔案留一份
        keep_dir = rs.p("/root")
        os.makedirs(keep_dir, exist_ok=True)
        n = 0
        with tempfile.NamedTemporaryFile(prefix="還原前的檔案-", suffix=".tar.gz", dir=keep_dir, delete=False) as f:
            keep = f.name
            try:
                with tarfile.open(fileobj=f, mode="w:gz") as old:
                    for m in members:
                        path = rs.p(m.name)
                        try:
                            os.lstat(path)
                        except FileNotFoundError:
                            continue
                        old.add(path, m.name, recursive=False)
                        n += 1
                f.flush()
                os.fsync(f.fileno())
            except Exception:
                os.unlink(keep)
                raise
        rs.say(f"\n① 這台原本的檔案（{n} 個）先留在 {keep}")

        # 2. 新主機：缺的程式先裝好（之後再把備份的設定蓋上去）
        rs.say("② 檢查需要的程式")
        apt = {"DEBIAN_FRONTEND": "noninteractive"}
        if items["n8n"] and not rs.has("docker"):
            rs.say("   安裝 Docker…")
            rs.sh(["apt-get", "update", "-qq"], env=apt)
            rs.sh(["apt-get", "install", "-y", "-qq", "docker.io"], env=apt)
            if any(c.get("compose") for c in man["containers"]):
                rs.sh(["apt-get", "install", "-y", "-qq", "docker-compose-v2"], env=apt)
        if items["nginx"] and not rs.has("nginx"):
            rs.say("   安裝 nginx…")
            rs.sh(["apt-get", "install", "-y", "-qq", "nginx"], env=apt)
        new_dom = bconf.get("DOMAIN") and (not rs.has("caddy") or cur.get("DOMAIN") != bconf["DOMAIN"])
        if items["sentinel"] and (not os.path.exists(rs.p(RS_UNIT)) or new_dom):
            rs.say(f"   {'設定網站的加密連線（' + bconf['DOMAIN'] + '）' if bconf.get('DOMAIN') else '安裝哨兵'}…")
            rs.sh(["bash", os.path.join(RS_SRC, "install.sh"), bconf.get("DOMAIN", "")], timeout=1200, quiet=False,
                  env={**apt, **({"HTTPS_PORT": bconf["HTTPS_PORT"]} if bconf.get("HTTPS_PORT") else {})})

        # 3. 停掉相關服務，免得放回檔案時正在寫
        rs.say("③ 暫停相關服務")
        services = [(s, label) for s, label, k in (("vps-sentinel-lite", "哨兵", "sentinel"), ("x-ui", "3x-ui", "xui"),
                                                    ("nginx", "nginx", "nginx"), ("caddy", "Caddy", "caddy")) if items[k]]
        containers = man.get("containers") or []
        required = {}
        for member in members:
            if member.isfile():
                parent = os.path.dirname(rs.p(member.name))
                while not os.path.isdir(parent):
                    parent = os.path.dirname(parent)
                device = os.stat(parent).st_dev
                total = required.get(device, 0) + member.size
                if total > shutil.disk_usage(parent).free:
                    raise OSError(f"還原空間不足：{parent}")
                required[device] = total
        with gzip.open(tgz, "rb") as stream:
            while stream.read(1 << 20):
                pass  # 停服前讀到結尾，確認壓縮資料完整
        running = set()
        if containers and not rs.dry:
            listing = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], check=True,
                                     capture_output=True, text=True, timeout=30)
            running = set(listing.stdout.splitlines())
        resume = []
        rollback = []
        kw = {"filter": "fully_trusted"} if hasattr(tarfile, "fully_trusted_filter") else {}
        try:
            for s, _ in services:
                if rs.sh(["systemctl", "is-active", "--quiet", s]):
                    resume.append(["systemctl", "start", s])
                    if not rs.sh(["systemctl", "stop", s]):
                        raise RuntimeError(f"無法暫停服務 {s}")
            for c in containers:
                name = c["name"]
                if rs.dry or name in running:
                    resume.append(["docker", "start", name])
                    if not rs.sh(["docker", "stop", name]):
                        raise RuntimeError(f"無法暫停容器 {name}")
                for m in c.get("mounts") or []:
                    if m.get("type") == "volume" and not rs.sh(["docker", "volume", "create", m["name"]]):
                        raise RuntimeError(f"無法建立資料卷 {m['name']}")

            rs.say("④ 放回檔案")
            # 放行安全檢查 S202：members 已經過 rs_members 逐一檢查（只收一般檔案、資料夾、捷徑，不能有絕對路徑、「..」或順著捷徑寫到別處）；
            # 要還原擁有者、權限和指向系統位置的捷徑，所以用 fully_trusted，不能用只收資料的 data 過濾
            tar.extractall(rs.root, members=rs_journal(rs, members, rollback), numeric_owner=True, **kw)  # noqa: S202
        except Exception as failure:
            rs_undo(rollback)
            failed = [cmd[-1] for cmd in resume if not rs.sh(cmd)]
            if failed:
                raise RuntimeError(f"{failure}；無法重新啟動：{'、'.join(failed)}") from failure
            raise
        for path, saved, metadata in rollback:
            if saved:
                try:
                    shutil.rmtree(os.path.dirname(saved))
                except OSError as exc:
                    rs.say(f"舊檔暫存未清除：{exc}")
        rs.say(f"   放回 {sum(1 for m in members if not m.isdir())} 個檔案")

    conf = rs_conf(rs.p(conf_path))
    if items["sentinel"] and not rs.dry:
        # 清掉還原前留下來的快取（例如舊鑰匙加密的相簿縮圖），讓服務重啟後重新產生
        ddir = rs.p(conf.get("DATA_DIR") or "/var/lib/vps-sentinel-lite")
        for name in BK_REGEN:
            p = os.path.join(ddir, name)
            try:
                if os.path.islink(p) or os.path.isfile(p):
                    os.unlink(p)
                elif os.path.isdir(p):
                    shutil.rmtree(p)
            except OSError:
                pass

    # 5. 讓服務回到原本的樣子
    rs.say("⑤ 啟動服務")
    rs.sh(["systemctl", "daemon-reload"])
    if items["acme"] and (rs.dry or os.path.exists(rs.p("/root/.acme.sh/acme.sh"))):
        rs.sh([rs.p("/root/.acme.sh/acme.sh"), "--install-cronjob"])    # 憑證自動更新的排程
    if items["cloud"] and conf.get("CLOUD_GB"):
        mount = rs.p("/srv/cloud")
        ok = True
        if rs.dry or not os.path.isdir(mount):
            rs.say("   重新建立雲端硬碟…")
            ok = rs.sh(["bash", os.path.join(RS_SRC, "cloud.sh"), conf["CLOUD_GB"]], timeout=1800, quiet=False)
        ok = ok and rs.sh(["mountpoint", "-q", mount])
        rs.result.append(("雲端硬碟", ok))
        rs.say("  ✅ 雲端硬碟" if ok else "  ❌ 雲端硬碟重建或掛載失敗")
    for c in man.get("containers") or []:
        if c.get("compose"):
            rs.sh(["docker", "compose", "up", "-d"], cwd=None if rs.dry else rs.p(c["compose"]))
        elif not rs.sh(["docker", "start", c["name"]]) or rs.dry:
            if c.get("network") not in (None, "", "default", "bridge", "host"):
                rs.sh(["docker", "network", "create", c["network"]])
            rs.sh(rs_docker_run(c))
    for s, _ in services:
        if s != "x-ui" or not xui_missing:
            rs.sh(["systemctl", "enable", s])
            rs.sh(["systemctl", "restart", s])

    # 6. 檢查
    rs.say("\n還原結果：")
    checks = [(label, ["systemctl", "is-active", "--quiet", s]) for s, label in services]
    checks += [(f"n8n（{c['name']}）", ["docker", "exec", c["name"], "true"]) for c in man.get("containers") or []]
    for label, cmd in checks:
        ok = rs.sh(cmd, timeout=30)
        rs.result.append((label, ok))
        tip = "：請先用 3x-ui 官方的安裝指令裝好，裝好就會用回備份的設定" if label == "3x-ui" and xui_missing else " 沒有跑起來"
        rs.say(f"  {'✅' if ok else '❌'} {label}{'' if ok else tip}")
    if not checks:
        rs.say("  （這份備份裡沒有需要啟動的服務）")
    dom = conf.get("DOMAIN")
    if dom and conf.get("BIND") == "127.0.0.1":            # 還原後哨兵改走網域的加密連線：網頁要換網址
        hp = conf.get("HTTPS_PORT") or "443"
        rs.after = f"https://{dom}" + ("" if hp == "443" else f":{hp}") + "/"
    if dom and not rs.dry:
        try:
            dip = socket.gethostbyname(dom)
            with urllib.request.urlopen("https://api.ipify.org", timeout=6) as r:
                mine = r.read().decode().strip()
            if dip != mine:
                rs.say(f"\n⚠️ 網址 {dom} 現在指向 {dip}，這台是 {mine}：請到網域商把它改指向這台，網站和憑證才會正常")
        except Exception:  # noqa: BLE001
            pass
    bad = sum(1 for _, ok in rs.result if not ok)
    rs.say("\n還原完成 ✅" if not bad else f"\n還原完成，但有 {bad} 項沒有跑起來 ❌")
    rs.say(f"如果想回到還原前的樣子：sudo tar -xzf {shlex.quote(keep)} -C /")
    return rs


if __name__ == "__main__" and sys.argv[1:2] == ["--decrypt"]:
    vsbk_cli(sys.argv[2:])
if __name__ == "__main__" and sys.argv[1:2] == ["--restore"]:
    restore_cli(sys.argv[2:])

# ───────────────────────── 設定 ─────────────────────────

CONF_PATH = os.environ.get("SENTINEL_CONF", "/etc/vps-sentinel-lite.conf")

# ───────────────────────── 存在主機上的資料加密 ─────────────────────────
# 設定檔裡的密碼、Telegram 機器人密碼、其他主機的連線鑰匙，還有 PIN 碼、登入、配對、YouTube 登入資料這些檔案，
# 一律加兩層鎖才寫進硬碟：裡面 AES-256-GCM、外面 ChaCha20-Poly1305，兩種算法完全不同、各用自己的鑰匙，
# 要兩種同時被破解才看得到（系統的 libcrypto，跟 Python 自己的 https 用的是同一份）。
# 鑰匙是另一個檔案（設定檔旁邊的 .key，只有 root 讀得到）：設定檔或資料夾被複製走，沒有鑰匙只是亂碼。
# 讀的時候明碼、加密的都認得（舊資料照樣能讀，啟動時自動換成加密的）；`--unseal` 全部換回明碼（退回舊版用）。
SEAL_KEY_PATH = os.environ.get("SENTINEL_SEAL_KEY") or os.path.splitext(CONF_PATH)[0] + ".key"
SEAL_CONF = ("TOKEN", "TG_BOT_TOKEN", "TG_CHAT_ID", "BACKUP_KEY", "PEERS", "OPENSKY_ID", "OPENSKY_SECRET", "YT_PROXY",
             "DL_PARSER", "DL_COBALT", "DL_COBALT_KEY", "LINKS")
SEAL_FILES = ("tls-pins.json", "pin.json", "sessions.json", "passkeys.json", "state.json", "pairing.json", "yt-cookies.txt",
              "downloads.json", "peers-cache.json", "fly-share.json", "notes.json", "adblock.json", "albums.json", "album-places.json", "album-talk.json")
SEAL_TXT = "vse1:"                                # 設定檔裡加密過的值
SEAL_BIN = b"VSE1"                                # 加密過的檔案開頭
SEAL = {"lib": None, "key": None, "ok": None}
SEAL_LOCK = __import__("threading").Lock()


def _seal_lib():
    """系統的 libcrypto（OpenSSL）；找不到或對不上標準測試值就回傳 None"""
    if SEAL["ok"] is not None:
        return SEAL["lib"]
    with SEAL_LOCK:
        if SEAL["ok"] is not None:
            return SEAL["lib"]
        try:
            import ctypes
            import ctypes.util
            lib = None
            for n in (ctypes.util.find_library("crypto"), "libcrypto.so.3", "libcrypto.so.1.1", "libcrypto.so"):
                if n:
                    try:
                        lib = ctypes.CDLL(n)
                        break
                    except OSError:
                        continue
            if lib is None:
                SEAL["ok"] = False
                return None
            vp, cp, ci = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
            pi = ctypes.POINTER(ci)
            for name, res, args in (("EVP_CIPHER_CTX_new", vp, []), ("EVP_CIPHER_CTX_free", None, [vp]),
                                    ("EVP_aes_256_gcm", vp, []), ("EVP_chacha20_poly1305", vp, []), ("EVP_CIPHER_CTX_ctrl", ci, [vp, ci, ci, vp]),
                                    ("EVP_EncryptInit_ex", ci, [vp, vp, vp, cp, cp]), ("EVP_DecryptInit_ex", ci, [vp, vp, vp, cp, cp]),
                                    ("EVP_EncryptUpdate", ci, [vp, cp, pi, cp, ci]), ("EVP_DecryptUpdate", ci, [vp, cp, pi, cp, ci]),
                                    ("EVP_EncryptFinal_ex", ci, [vp, cp, pi]), ("EVP_DecryptFinal_ex", ci, [vp, cp, pi])):
                fn = getattr(lib, name)
                fn.restype, fn.argtypes = res, args
            SEAL["lib"], SEAL["ct"] = lib, ctypes
            k = bytes(32)                              # NIST 的 GCM 標準測試值（Test Case 14）：算出來一樣才用
            if _gcm(False, k, bytes(12), bytes(16), b"") != bytes.fromhex("cea7403d4d606b6e074ec5d3baf39d18d0d1c8a799996bf0265b98b5d48ab919"):
                SEAL["lib"] = None
                SEAL["ok"] = False
                return None
            lady = (b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, "
                    b"sunscreen would be it.")                 # RFC 8439 的 ChaCha20-Poly1305 標準測試值（2.8.2）
            got = _gcm(False, bytes(range(0x80, 0xa0)), bytes.fromhex("070000004041424344454647"), lady,
                       bytes.fromhex("50515253c0c1c2c3c4c5c6c7"), cc=True)
            if got[-16:] != bytes.fromhex("1ae10b594f09e26a7e902ecbd0600691"):
                SEAL["lib"] = None
                SEAL["ok"] = False
                return None
            SEAL["ok"] = True
        except Exception as e:  # noqa: BLE001
            SEAL["lib"] = None
            SEAL["ok"] = False
            print("找不到可用的加密程式庫，資料照舊不加密：", e, file=sys.stderr, flush=True)
        return SEAL["lib"]


def _gcm(dec, key, iv, data, aad, cc=False):
    """AES-256-GCM（cc=True 是 ChaCha20-Poly1305）：加密回傳 密文＋16 位元組驗證碼；
    解密時 data 是 密文＋驗證碼，被改過或鑰匙不對丟出 ValueError"""
    lib, ct = SEAL["lib"], SEAL["ct"]
    if dec:
        if len(data) < 16:
            raise ValueError("加密的資料不完整")
        data, tag = data[:-16], data[-16:]
    ctx = lib.EVP_CIPHER_CTX_new()
    if not ctx:
        raise MemoryError("libcrypto")
    try:
        init, upd, fin = ((lib.EVP_DecryptInit_ex, lib.EVP_DecryptUpdate, lib.EVP_DecryptFinal_ex) if dec else
                          (lib.EVP_EncryptInit_ex, lib.EVP_EncryptUpdate, lib.EVP_EncryptFinal_ex))
        n = ct.c_int(0)
        out = ct.create_string_buffer(len(data) + 32)
        ok = init(ctx, lib.EVP_chacha20_poly1305() if cc else lib.EVP_aes_256_gcm(), None, None, None) == 1
        ok = ok and lib.EVP_CIPHER_CTX_ctrl(ctx, 0x9, len(iv), None) == 1           # 設定起始值長度
        ok = ok and init(ctx, None, None, key, iv) == 1
        if aad:
            ok = ok and upd(ctx, None, ct.byref(n), aad, len(aad)) == 1
        ok = ok and upd(ctx, out, ct.byref(n), data, len(data)) == 1
        if not ok:
            raise ValueError("加密失敗")
        got = out.raw[:n.value]
        if dec:
            tb = ct.create_string_buffer(tag, 16)
            if lib.EVP_CIPHER_CTX_ctrl(ctx, 0x11, 16, tb) != 1 or fin(ctx, out, ct.byref(n)) != 1:
                raise ValueError("金鑰不對，或資料被改過")
            return got
        if fin(ctx, out, ct.byref(n)) != 1:
            raise ValueError("加密失敗")
        tb = ct.create_string_buffer(16)
        if lib.EVP_CIPHER_CTX_ctrl(ctx, 0x10, 16, tb) != 1:
            raise ValueError("加密失敗")
        return got + tb.raw
    finally:
        lib.EVP_CIPHER_CTX_free(ctx)


def seal_key(make=False):
    """加密鑰匙（32 位元組亂數）；make=True 時沒有就產生一把"""
    if SEAL["key"] is not None:
        return SEAL["key"]
    try:
        with open(SEAL_KEY_PATH, "rb") as f:
            raw = base64.b64decode(f.read().strip(), validate=True)
        if len(raw) == 32:
            SEAL["key"] = raw
            return raw
        print("加密金鑰檔格式不對：", SEAL_KEY_PATH, file=sys.stderr, flush=True)
        return None
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as e:
        print("讀不到加密鑰匙：", e, file=sys.stderr, flush=True)
        return None
    if not make or not _seal_lib():
        return None
    raw = os.urandom(32)
    try:
        fd = os.open(SEAL_KEY_PATH, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    except FileExistsError:                           # 同時有另一個在產生：用它的
        return seal_key()
    except OSError as e:
        print("無法產生加密鑰匙：", e, file=sys.stderr, flush=True)
        return None
    with os.fdopen(fd, "wb") as f:
        f.write(base64.b64encode(raw) + b"\n")
        f.flush()
        os.fsync(f.fileno())
    SEAL["key"] = raw
    return raw


def _seal_k(key, label):
    return hmac.new(key, b"vps-sentinel seal|" + label, hashlib.sha256).digest()   # 每一種資料各自一把（換用途就解不開）


def seal_bytes(data, label):
    """加密（缺少程式庫或鑰匙就中止寫入）；label 綁在驗證碼裡，A 欄位的密文搬到 B 欄位會解不開"""
    key = seal_key(make=True) if _seal_lib() else None
    if not key:
        raise OSError("加密鑰匙或 libcrypto 無法使用，已中止寫入")
    iv, iv2, aad = os.urandom(12), os.urandom(12), SEAL_BIN + label
    inner = _gcm(False, _seal_k(key, b"aes|" + label), iv, data, aad)                     # 第一層 AES-256-GCM
    return SEAL_BIN + iv + iv2 + _gcm(False, _seal_k(key, b"chacha|" + label), iv2, inner, aad, cc=True)   # 第二層 ChaCha20


def unseal_bytes(data, label):
    """解密；不是加密過的直接回傳（舊資料）"""
    if not data.startswith(SEAL_BIN):
        return data
    if not _seal_lib():
        raise ValueError("這台主機找不到 libcrypto，解不開加密的資料")
    key = seal_key()
    if not key:
        raise ValueError(f"找不到加密鑰匙 {SEAL_KEY_PATH}，解不開加密的資料")
    aad = SEAL_BIN + label
    inner = _gcm(True, _seal_k(key, b"chacha|" + label), data[16:28], data[28:], aad, cc=True)
    return _gcm(True, _seal_k(key, b"aes|" + label), data[4:16], inner, aad)


def seal_val(k, v):
    """設定檔裡的一個值"""
    if not v or k not in SEAL_CONF or v.startswith(SEAL_TXT):
        return v
    b = seal_bytes(v.encode("utf-8"), b"conf:" + k.encode())
    return SEAL_TXT + base64.urlsafe_b64encode(b[4:]).decode().rstrip("=")


def unseal_val(k, v):
    if not v.startswith(SEAL_TXT):
        return v
    try:
        b = v[len(SEAL_TXT):]
        raw = base64.urlsafe_b64decode(b + "=" * (-len(b) % 4))
        return unseal_bytes(SEAL_BIN + raw, b"conf:" + k.encode()).decode("utf-8")
    except (ValueError, UnicodeDecodeError) as e:
        print(f"設定檔的 {k} 解不開：{e}", file=sys.stderr, flush=True)
        return ""


def sec_read(path):
    """讀一個可能加密過的資料檔（回傳 bytes；檔案不在丟出 FileNotFoundError，解不開丟出 ValueError）"""
    with open(path, "rb") as f:
        data = f.read()
    return unseal_bytes(data, b"file:" + os.path.basename(path).encode())


def sec_load(path):
    """讀 JSON 資料檔（加密過的、明碼的都可以）；讀不到或壞了丟出 OSError／ValueError，跟 json.load 一樣"""
    return json.loads(sec_read(path).decode("utf-8"))


def sec_write(path, data, plain=False):
    """加密後寫入（先寫暫存檔再換掉，一開始就只有 root 讀得到）；data 可以是字串或 bytes"""
    if isinstance(data, str):
        data = data.encode("utf-8")
    if not plain:
        data = seal_bytes(data, b"file:" + os.path.basename(path).encode())
    tmp = f"{path}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(tmp, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def sec_dump(path, obj, **kw):
    sec_write(path, json.dumps(obj, ensure_ascii=False, **kw))


def _seal_conf_text(text, fn):
    """設定檔每一行要加密的值換成 fn(名稱, 值)"""
    out = []
    for line in text.splitlines(keepends=True):
        m = re.match(r"^(\s*)([A-Z0-9_]+)(\s*=\s*)(.*?)(\r?\n?)$", line)
        if m and m.group(2) in SEAL_CONF:
            v = m.group(4).strip().strip('"').strip("'")
            nv = fn(m.group(2), v)
            if nv != v:
                line = f"{m.group(1)}{m.group(2)}={nv}{m.group(5)}"
        out.append(line)
    return "".join(out)


def seal_all(data_dir, plain=False):
    """把設定檔和資料夾裡的資料全部換成加密的（plain=True 換回明碼）；回傳換了幾個"""
    if not plain and not seal_key(make=True):
        raise OSError("無法取得加密鑰匙，已中止加密")
    n = 0
    try:
        with open(CONF_PATH, encoding="utf-8") as f:
            text = f.read()
        new = _seal_conf_text(text, unseal_val if plain else seal_val)
        if new != text:
            tmp = CONF_PATH + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(new)
            os.replace(tmp, CONF_PATH)
            n += 1
    except OSError:
        pass
    for name in SEAL_FILES:
        p = os.path.join(data_dir, name)
        try:
            with open(p, "rb") as f:
                raw = f.read()
            if raw.startswith(SEAL_BIN) != plain:
                continue
            sec_write(p, sec_read(p), plain=plain)
            n += 1
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as e:
            print(f"{name} 無法{'解開' if plain else '加密'}：{e}", file=sys.stderr, flush=True)
    return n


def seal_cli(args):
    """sudo python3 sentinel.py --unseal：全部換回明碼（要退回不認得加密資料的舊版時用）
    --conf-get 名稱：印出設定檔裡某個值（安裝畫面用）"""
    if args[:1] == ["--conf-get"] and len(args) == 2:
        conf = {}
        try:
            with open(CONF_PATH, encoding="utf-8") as f:
                for line in f:
                    if "=" in line and not line.lstrip().startswith("#"):
                        k, v = line.split("=", 1)
                        conf[k.strip()] = v.strip().strip('"').strip("'")
        except OSError:
            pass
        print(unseal_val(args[1], conf.get(args[1], "")))
        sys.exit(0)
    conf = {}
    try:
        with open(CONF_PATH, encoding="utf-8") as f:
            conf = dict(x.strip().split("=", 1) for x in f if "=" in x and not x.lstrip().startswith("#"))
    except OSError:
        pass
    n = seal_all(conf.get("DATA_DIR", "/var/lib/vps-sentinel-lite").strip(), plain=True)
    print(f"換回明碼：{n} 個")
    sys.exit(0)


if __name__ == "__main__" and sys.argv[1:2] in (["--unseal"], ["--conf-get"]):
    seal_cli(sys.argv[1:])


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """被轉址到別的網站（或從 https 降成 http）時，不把密碼、連線鑰匙一起帶過去"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            a, b = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(new.full_url)
            if (a.hostname, a.port) != (b.hostname, b.port) or (a.scheme == "https" and b.scheme != "https"):
                for h in ("X-token", "X-Token", "Authorization"):
                    new.headers.pop(h, None)
                    new.unredirected_hdrs.pop(h, None)
        return new


TLS_PINS = {}                                   # "主機:連接埠" → 憑證指紋：沒網域的主機用自己簽的憑證，只認這張


def pin_key(url):
    u = urllib.parse.urlsplit(url)
    return f"{(u.hostname or '').lower()}:{u.port or (443 if u.scheme == 'https' else 80)}"


class _PinConn(http.client.HTTPSConnection):
    """連到自己簽憑證的主機：不看憑證是誰發的，改成比對事先記下的指紋（比一般的檢查更嚴：只認這一張）"""
    def connect(self):
        super().connect()
        want = TLS_PINS.get(f"{str(self.host).lower()}:{self.port}")
        got = hashlib.sha256(self.sock.getpeercert(binary_form=True) or b"").hexdigest()
        if not want or not hmac.compare_digest(want, got):
            self.sock.close()
            raise ssl.SSLError("對方的憑證跟配對時記下的不一樣，已拒絕連線")


class _PinHTTPS(urllib.request.HTTPSHandler):
    def https_open(self, req):
        if pin_key(req.full_url) not in TLS_PINS:
            return super().https_open(req)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE   # 改由 _PinConn 比對指紋
        return self.do_open(lambda host, **kw: _PinConn(host, **{**kw, "context": ctx}), req)


urllib.request.install_opener(urllib.request.build_opener(_SafeRedirect, _PinHTTPS))


def load_config():
    path = CONF_PATH
    conf = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                conf[k.strip()] = unseal_val(k.strip(), v.strip().strip('"').strip("'"))   # 加密過的密碼在這裡解開
    for k, v in os.environ.items():   # 環境變數優先
        if k.startswith("SENTINEL_") and k != "SENTINEL_CONF":
            conf[k[len("SENTINEL_"):]] = v
    return conf


C = load_config()
NAME = C.get("NAME") or socket.gethostname()
def _load_links():
    """這台主機的常用網頁（例如 3x-ui 後台、n8n），會在名稱旁邊出現連結"""
    try:
        v = json.loads(C.get("LINKS") or "[]")
        links = [{"name": str(x["name"])[:30], "url": str(x["url"])[:300]} for x in v if isinstance(x, dict) and x.get("url")]
    except (ValueError, TypeError, KeyError):
        links = []
    if not links and C.get("PANEL_URL"):           # 舊版只有一個「管理後台網址」
        links = [{"name": "管理後台", "url": C["PANEL_URL"]}]
    return links


LINKS = _load_links()
CLOUD_URL = C.get("CLOUD_URL", "")              # 雲端硬碟（cloud.sh 安裝後自動填）
CLOUD_DIR = C.get("CLOUD_DIR", "/srv/cloud")
CLOUD_PORT = int(C.get("CLOUD_PORT") or 8099)    # 雲端硬碟在本機的連接埠；網址 /cloud/ 開頭的都轉給它
CLOUD_IMG = os.environ.get("SENTINEL_CLOUD_IMG") or "/var/lib/vps-cloud/disk.img"


def cloud_unmounted():
    """雲端硬碟空間檔存在，但目前沒有掛載上去"""
    return bool(CLOUD_URL) and os.path.isfile(CLOUD_IMG) and not os.path.ismount(CLOUD_DIR)


def all_links():
    """使用者設定的常用連結＋雲端硬碟（雲端硬碟是固定的，不能在網頁上刪）"""
    return LINKS + ([{"name": "雲端硬碟", "url": CLOUD_URL, "fixed": True}] if CLOUD_URL else [])


# ── 雲端硬碟一鍵登入：已經登入哨兵，就不用再登入雲端硬碟 ──
CLOUD_USER_HEADER = "X-Sentinel-User"           # 哨兵轉送時告訴雲端硬碟「這是主人」（外面送進來的同名標頭一律丟掉）
CLOUD_OWNER = "owner"


def _sign(msg):
    return hmac.new(TOKEN.encode(), msg.encode(), hashlib.sha256).hexdigest()


CLOUD_DAYS = 30                                 # 舊版通行證最長的天數
CLOUD_HOURS = 12                                # 驗證過 PIN 碼或手機金鑰後，這個瀏覽器能用雲端硬碟幾小時（關掉瀏覽器就要重新驗證）


CLOUD_GEN = {"n": None}


def cloud_gen():
    """雲端硬碟通行證的「代」：登出裝置時加 1，之前發的通行證全部失效（還登入著的裝置從哨兵點進去會自動拿新的）"""
    if CLOUD_GEN["n"] is None:
        try:
            with open(os.path.join(DATA_DIR, "cloud-gen"), encoding="utf-8") as f:
                CLOUD_GEN["n"] = max(0, int(f.read().strip() or 0))
        except (OSError, ValueError):
            CLOUD_GEN["n"] = 0
    return CLOUD_GEN["n"]


def cloud_revoke():
    n = cloud_gen() + 1
    CLOUD_GEN["n"] = n
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(os.path.join(DATA_DIR, "cloud-gen"), "w", encoding="utf-8") as f:
            f.write(str(n))
    except OSError as e:
        log("無法寫入雲端硬碟通行證的代數：", e)


def cloud_cookie_value(exp=None):
    """雲端硬碟通行證：裡面寫著到期時間和「代」並簽章，過期或登出過裝置就要重新從哨兵點進去（就算被偷看到也不能一直用）"""
    exp, g = int(exp or time.time() + CLOUD_DAYS * 86400), cloud_gen()
    return f"{exp}.{g}.{_sign(f'cloud-cookie:v3:{g}:{exp}')}"


def cloud_cookie_ok(v):
    p = (v or "").split(".")
    if len(p) == 2:                               # 舊版（沒有代數）：還沒登出過裝置前照樣能用
        exp, sig = p
        return (cloud_gen() == 0 and bool(re.fullmatch(r"[0-9]{1,12}", exp)) and int(exp) > time.time()
                and hmac.compare_digest(sig.encode(), _sign(f"cloud-cookie:v2:{exp}").encode()))
    if len(p) != 3:
        return False
    exp, g, sig = p
    return (bool(re.fullmatch(r"[0-9]{1,12}", exp)) and int(exp) > time.time() and g == str(cloud_gen())
            and hmac.compare_digest(sig.encode(), _sign(f"cloud-cookie:v3:{g}:{exp}").encode()))


CLOUD_TK_MIN = 15                               # 一次性登入票的有效分鐘數
CLOUD_TK_USED = {}                              # 用過的票（到期前都記著，同一張不能用第二次）
CLOUD_TK_LOCK = threading.Lock()


def cloud_sso_url():
    base = CLOUD_URL[:-len("cloud/")] if CLOUD_URL.endswith("cloud/") else CLOUD_URL.rstrip("/") + "/"
    return base + "cloud-sso"


def cloud_ticket():
    """一次性登入票：網頁點雲端硬碟時用表單送出（不放在網址裡），用過一次或 15 分鐘後就失效"""
    n, exp = secrets.token_urlsafe(12), int(time.time()) + CLOUD_TK_MIN * 60
    return f"{n}.{exp}.{_sign(f'cloud-sso:v3:{n}:{exp}')}"


def cloud_ticket_use(t):
    n, exp, sig = (str(t or "").split(".") + ["", "", ""])[:3]
    if not (re.fullmatch(r"[A-Za-z0-9_-]{8,40}", n) and re.fullmatch(r"[0-9]{1,12}", exp)
            and hmac.compare_digest(sig.encode(), _sign(f"cloud-sso:v3:{n}:{exp}").encode())):
        return False
    now = time.time()
    with CLOUD_TK_LOCK:
        for k in [k for k, v in CLOUD_TK_USED.items() if v < now]:
            del CLOUD_TK_USED[k]
        if int(exp) < now or n in CLOUD_TK_USED:
            return False
        CLOUD_TK_USED[n] = int(exp)
    return True


def cloud_info():
    if not CLOUD_URL:
        return None
    info = {"url": CLOUD_URL, "login": cloud_sso_url(), "verify": True}   # 登入票要先驗證 PIN 碼或手機金鑰才給（/api/cloud-open）
    if os.path.ismount(CLOUD_DIR):
        d = disk(CLOUD_DIR)          # 跟 df 一樣的算法：系統預留的一小塊（約 16 MB）不算「已用」
        if d:
            info.update(total=d["total"], used=d["used"], pct=d["pct"])
    elif os.path.isfile(CLOUD_IMG):
        info["unmounted"] = True
    return info
BIND = C.get("BIND", "0.0.0.0")
PORT = int(C.get("PORT", "8787"))
TOKEN = C.get("TOKEN", "")
SERVICES = [s.strip() for s in C.get("SERVICES", "").split(",") if s.strip()]
DISKS = [d.strip() for d in C.get("DISKS", "/").split(",") if d.strip()]
TG_BOT = C.get("TG_BOT_TOKEN", "")
TG_CHAT = C.get("TG_CHAT_ID", "")
try:
    TG_KEEP = max(0.0, min(47.0, float(C.get("TG_KEEP_HOURS", "0") or 0)))   # 通知保留幾小時後自動刪除（0＝不刪；Telegram 只允許刪 48 小時內的）
except ValueError:
    TG_KEEP = 0.0
ALERT_CPU = float(C.get("ALERT_CPU", "90"))
ALERT_MEM = float(C.get("ALERT_MEM", "90"))
ALERT_DISK = float(C.get("ALERT_DISK", "90"))
CPU_MINUTES = float(C.get("ALERT_CPU_MINUTES", "5"))
DATA_DIR = C.get("DATA_DIR", "/var/lib/vps-sentinel-lite")
if __name__ == "__main__" and not sys.argv[1:] and os.environ.get("SENTINEL_SEAL") != "off":
    try:
        if seal_all(DATA_DIR):                    # 舊版留下的明碼（設定檔的密碼、PIN 碼、登入…）換成加密的
            print("已把存著的密碼和資料換成加密的", flush=True)
    except Exception as e:  # noqa: BLE001         # 加密不成也不能讓哨兵起不來
        print("資料加密失敗，照舊使用：", e, file=sys.stderr, flush=True)


def _num(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


# 每日備份（說明在下面「每日備份」那一段）
BACKUP_ON = C.get("BACKUP", "on").lower() not in ("off", "0", "no")
BACKUP_TG_PW = C.get("BACKUP_TG_PW", "off").lower() in ("on", "1", "yes", "true")   # Telegram 備份預設不附解密密碼（避免密文與密碼在同一管道）
BACKUP_HOUR = int(min(23, max(0, _num(C.get("BACKUP_HOUR"), 4))))
BACKUP_KEEP = 7                                   # 每個地方都只留最近 7 份
BACKUP_KEY = C.get("BACKUP_KEY", "")              # 備份檔的解開密碼（所有主機共用；第一次備份時自動產生）
try:
    BACKUP_TZ = int(C.get("BACKUP_TZ", ""))      # 備份檔名用哪個時區（跟使用者的瀏覽器一樣，分鐘；所有主機共用）
except ValueError:
    BACKUP_TZ = None
BK_LOCAL_DIR = os.path.join(DATA_DIR, "backups")  # 沒有雲端硬碟時，備份放這裡
BK_CLOUD_SUB = "哨兵備份"                          # 有雲端硬碟時，備份放在雲端硬碟的這個資料夾
BK_FILE_MAX = 300 * 1024 * 1024                   # 單一檔案超過這個大小就跳過（多半是記錄檔或暫存）
BK_UPLOAD_MAX = 2 * 1024 ** 3
TG_FILE_MAX = 49 * 1024 * 1024                    # Telegram 機器人最多只能傳 50 MB 的檔案
TG_PART = int(os.environ.get("SENTINEL_TG_PART") or 45 * 1024 * 1024)   # 備份比這個大就切成好幾段傳（每段都在 50 MB 以下）
TG_PARTS_MAX = 20                                  # 最多切幾段（大約 900 MB）；再大就不傳 Telegram
BK_SKIP_DIRS = {"cache", ".cache", "tmp", "log", "logs", "node_modules"}
BK_RUN = threading.Lock()                         # 同一時間只跑一次備份
BK_MAKE = threading.Lock()                        # 同一時間只打包一份
BK = {"last": None, "ok_t": None, "day": None, "key_t": 0, "names": {}, "tg": {}, "running": False}  # 會存檔
# tg：每台主機在 Telegram 裡最新那份備份的訊息 [聊天編號, 訊息編號]，傳了新的就把舊的刪掉
# names：每台主機上次用的名稱（""＝這台；其他主機用代號），主機改名後把舊資料夾搬到新名稱

TRAFFIC_LIMIT_GB = _num(C.get("TRAFFIC_LIMIT_GB"), 0)            # 0 = 不限制
TRAFFIC_RESET_DAY = int(min(28, max(1, _num(C.get("TRAFFIC_RESET_DAY"), 1))))
TRAFFIC_COUNT = C.get("TRAFFIC_COUNT", "both") if C.get("TRAFFIC_COUNT") in ("both", "out", "in", "max") else "both"


def parse_peers(raw):
    """PEERS=東京=http://100.x.x.x:8787,大阪=http://100.y.y.y:8787|另一組密碼"""
    peers = []
    for item in raw.split(","):
        item = item.strip()
        if "=" not in item:
            continue
        name, rest = item.split("=", 1)
        url, _, tok = rest.partition("|")
        url = url.strip()
        if "://" not in url:
            url = "http://" + url
        # 容錯：直接貼上手機用的網址（含 #t=密碼 或舊的 ?t=密碼）也可以
        u = urllib.parse.urlsplit(url)
        qtok = (urllib.parse.parse_qs(u.query).get("t", [""])[0]
                or urllib.parse.parse_qs(u.fragment).get("t", [""])[0])
        path = u.path.rstrip("/")
        for tail in ("/api/status", "/api/all", "/index.html"):
            if path.endswith(tail):
                path = path[: -len(tail)]
        peers.append({"name": name.strip(), "url": f"{u.scheme}://{u.netloc}{path}",
                      "token": tok.strip() or qtok or TOKEN})
    return peers


PEERS = parse_peers(C.get("PEERS", ""))


def peers_conf():
    """把 PEERS 寫回設定檔的格式（密碼跟這台一樣就不寫）"""
    return ",".join(f"{p['name']}={p['url']}" + (f"|{p['token']}" if p["token"] != TOKEN else "") for p in PEERS)


def set_peer(name, url, token, force=False):
    """網頁上修改其他主機的連線網址；會先試連，連不上就問要不要照樣儲存"""
    i = next((k for k, p in enumerate(PEERS) if p["name"] == name), None)
    if i is None:
        return False, "找不到這台主機", False
    url = re.sub(r"[\s,|]", "", str(url or ""))
    if not url:
        return False, "網址不能是空白", False
    token = re.sub(r"[\s,|]", "", str(token or "")) or PEERS[i]["token"]
    if PEERS[i]["token"].startswith("vsk_"):     # 用配對鑰匙連的：跟那台的登入密碼無關，鑰匙照留
        token = PEERS[i]["token"]
    new = parse_peers(f"{name}={url}|{token}")[0]
    pu = urllib.parse.urlsplit(new["url"])
    try:
        pu.port
    except ValueError:
        pu = None
    if not pu or pu.scheme not in ("http", "https") or not pu.hostname:
        return False, "網址格式不對，例如 https://網域:9443 或 http://IP:8787", False
    if not force:
        try:
            req = urllib.request.Request(new["url"] + "/api/status", headers={"X-Token": new["token"]})
            with urllib.request.urlopen(req, timeout=6) as r:
                json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            return False, peer_error(e, new["url"]), True
    PEERS[i] = new
    try:
        write_conf({"PEERS": peers_conf()})
    except OSError as e:
        return False, f"無法寫入設定檔：{e}", False
    log(f"更改「{name}」的連線網址：{new['url']}")
    return True, f"已更新「{name}」的連線網址", False
PEER_SEEN = {}                                  # 其他主機最後一次連上的時間（會存檔）
PEER_NAME = {}                                  # 其他主機最後一次連上時的名稱（連不上時照樣用它自己的名稱稱呼，會存檔）
PEER_GEO = {}                                   # 其他主機最後一次連上時的國家、城市（連不上時照樣顯示國旗和地點，會存檔）


def geo_keep(g):
    """其他主機的國家、城市：只留顯示要用的兩個欄位（IP、電信商不存）"""
    if not isinstance(g, dict) or not re.fullmatch(r"[A-Z]{2}", str(g.get("cc") or "")):
        return None
    return {"cc": g["cc"], "city": city_zh(str(g.get("city") or "")[:40], g["cc"])}


CITY_ZH = None


def city_zh(city, cc):
    """查到的城市是英文（Tokyo）：用機場資料表的中文城市名換掉；查不到中文就不寫，網頁只寫國家"""
    global CITY_ZH
    if not city or not re.search(r"[A-Za-z]", city):
        return city
    if CITY_ZH is None:
        t = {}
        try:
            with open(os.path.join(HERE, "data", "airports.tsv"), encoding="utf-8") as f:
                for line in f:
                    x = line.rstrip("\n").split("\t")
                    if len(x) >= 8 and x[2] and x[7]:
                        t.setdefault((x[2].lower(), x[3]), x[7])
        except OSError:
            pass
        CITY_ZH = t
    return CITY_ZH.get((city.lower(), cc), "")


TG_SENT = {}                                    # 每台主機已經通知到哪一筆事件（事件時間，會存檔）
TG_MSGS = []                                    # 傳出去的通知 [時間, 聊天, 訊息編號]，到期自動刪除（會存檔）
TG_QUEUE = []                                   # 還沒傳出去的通知 [時間, 走哪個 Telegram, 內容]（會存檔）；""＝這台的，"w"＝主要主機給的

if not TOKEN:
    sys.exit("錯誤：設定檔裡沒有 TOKEN（存取密碼），請先設定。")


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


# ───────────────────────── 讀取系統狀態 ─────────────────────────

def read(path, default=""):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return default


def run(cmd, timeout=15):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, "LANG": "C", "LC_ALL": "C"})
        return r.returncode, r.stdout
    except (OSError, subprocess.SubprocessError):
        return -1, ""


def cpu_times():
    parts = read("/proc/stat").split("\n", 1)[0].split()[1:9]
    v = [int(x) for x in parts] + [0] * (8 - len(parts))
    return sum(v), v[3] + v[4], v[1]    # 總時間, 閒置(含等待磁碟), 最低優先順序的程式用掉的


def cpu_alert_pct(d_total, d_idle, d_nice):
    """判斷「處理器持續偏高」用的使用率：調低優先順序的工作（相簿轉檔、防回收）別的程式一要就讓出來，不算在忙"""
    if d_total <= 0:
        return 0
    return round(max(0.0, 100 * (1 - (d_idle + d_nice) / d_total)), 1)


def default_ifaces():
    """對外的網卡：有預設路由的那張（IPv4 或 IPv6）"""
    ifs = set()
    for line in read("/proc/net/route").splitlines()[1:]:
        f = line.split()
        if len(f) > 2 and f[1] == "00000000":
            ifs.add(f[0])
    for line in read("/proc/net/ipv6_route").splitlines():
        f = line.split()
        if len(f) >= 10 and f[0] == "0" * 32 and f[1] == "00" and f[9] != "lo":
            ifs.add(f[9])
    return ifs


def iface_bytes():
    """{網卡: (收, 送)}；找得到對外網卡就只算那張，避免 Docker、翻牆內部轉送被重複計算"""
    out = {}
    for line in read("/proc/net/dev").splitlines()[2:]:
        if ":" not in line:
            continue
        iface, data = line.split(":", 1)
        f = data.split()
        try:
            out[iface.strip()] = (int(f[0]), int(f[8]))
        except (IndexError, ValueError):
            pass
    wanted = default_ifaces() & set(out)
    if wanted:
        return {k: v for k, v in out.items() if k in wanted}
    return {k: v for k, v in out.items()
            if k != "lo" and not k.startswith(("docker", "veth", "br-", "virbr", "tun", "wg", "tailscale"))}


def net_bytes():
    vals = iface_bytes().values()
    return sum(v[0] for v in vals), sum(v[1] for v in vals)


def disk_devs():
    """要算讀寫量的磁碟：實體（或虛擬機的）整顆磁碟，不算分割區、loop、加密、RAID 這些疊在上面的（不然會重複算）"""
    try:
        names = os.listdir("/sys/block")
    except OSError:
        return set()
    skip = ("loop", "ram", "zram", "dm-", "md", "sr", "fd", "nbd")
    real = {n for n in names if not n.startswith(skip) and os.path.exists(f"/sys/block/{n}/device")}
    return real or {n for n in names if not n.startswith(skip)}


DISK_DEVS = {"t": 0, "s": set()}


def disk_bytes():
    """整台磁碟累計讀、寫了多少位元組"""
    if time.time() - DISK_DEVS["t"] > 600:          # 磁碟不常變，10 分鐘重新找一次
        DISK_DEVS.update(t=time.time(), s=disk_devs())
    rd = wr = 0
    for line in read("/proc/diskstats").splitlines():
        f = line.split()
        if len(f) > 9 and f[2] in DISK_DEVS["s"]:
            try:
                rd += int(f[5]) * 512
                wr += int(f[9]) * 512
            except ValueError:
                pass
    return rd, wr


CPU_MODEL = {}


def cpu_model():
    """處理器型號（例如 AMD EPYC 7763、Neoverse-N1）；查不到就空白"""
    if "m" not in CPU_MODEL:
        m = ""
        for line in read("/proc/cpuinfo").splitlines():
            k, _, v = line.partition(":")
            if k.strip() in ("model name", "Model", "cpu model") and v.strip():
                m = v.strip()
                break
        if not m:
            try:
                r = subprocess.run(["lscpu"], capture_output=True, text=True, timeout=5, env={**os.environ, "LC_ALL": "C"})
                m = next((ln.split(":", 1)[1].strip() for ln in r.stdout.splitlines() if ln.startswith("Model name:")), "")
            except (OSError, subprocess.SubprocessError):
                pass
        m = re.sub(r"\((R|TM|tm)\)|\bCPU\b|\bProcessor\b|@.*$|\s+\d+-Core", "", m)
        CPU_MODEL["m"] = re.sub(r"\s+", " ", m).strip()[:60]
    return CPU_MODEL["m"]


PROC_TOP = {"prev": {}, "t": 0, "top": []}
CLK_TCK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
PG_SIZE = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096


def proc_scan(keep_pid=None):
    """最吃資源的前 5 個程式（同名的加在一起）：處理器佔整台的 %、記憶體位元組"""
    now, cur, by = time.time(), {}, {}
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return []
    for pid in pids:
        try:
            with open(f"/proc/{pid}/stat", "rb") as fh:
                s = fh.read().decode("utf-8", "replace")
        except OSError:
            continue
        a, b = s.find("("), s.rfind(")")
        f = s[b + 2:].split()
        if a < 0 or len(f) < 22:
            continue
        try:
            ticks, rss = int(f[11]) + int(f[12]), int(f[21]) * PG_SIZE
        except ValueError:
            continue
        name = "哨兵" if int(pid) == os.getpid() else "防回收補量" if keep_pid and int(pid) == keep_pid else s[a + 1:b][:24]
        if f[0] == "Z" or (not rss and name.startswith("kworker")):
            continue
        cur[pid] = ticks
        prev = PROC_TOP["prev"].get(pid)
        g = by.setdefault(name, [0.0, 0])
        g[0] += max(0, ticks - prev) if prev is not None else 0
        g[1] += rss
    dt = now - PROC_TOP["t"] if PROC_TOP["t"] else 0
    PROC_TOP.update(prev=cur, t=now)
    if dt <= 0:
        return []
    cores, total = os.cpu_count() or 1, meminfo()["total"] or 1
    rows = [{"n": n, "c": round(t / CLK_TCK / dt / cores * 100, 1), "m": m} for n, (t, m) in by.items()]
    rows.sort(key=lambda r: r["c"] * 2 + r["m"] / total * 100, reverse=True)
    PROC_TOP["top"] = rows[:5]
    return PROC_TOP["top"]


HK = ("cpu", "mem", "rx", "tx", "rd", "wr", "ld", "cn")   # 圖表每一筆的欄位（前面是時間）
HKR = (1, 1, 0, 0, 0, 0, 2, 0)                            # 取平均時留幾位小數


def hist_dict(src):
    return {"t": [h[0] for h in src], **{k: [h[i + 1] for h in src] for i, k in enumerate(HK)}}


def boot_id():
    return read("/proc/sys/kernel/random/boot_id").strip()


SSH_WAY = {"publickey": "用金鑰", "password": "用密碼", "keyboard-interactive/pam": "用密碼"}


def ssh_logins(since_us):
    """從系統紀錄找出 since_us（微秒）之後成功登入的 SSH：[(時間微秒, 帳號, 來源 IP, 方式)]"""
    try:
        r = subprocess.run(["journalctl", "-t", "sshd", "-t", "sshd-session", "--since", f"@{since_us // 1_000_000}",
                            "-o", "json", "--no-pager", "-q"], capture_output=True, encoding="utf-8",
                           errors="replace", timeout=15)
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for line in r.stdout.splitlines():
        try:
            e = json.loads(line)
            t, msg = int(e.get("__REALTIME_TIMESTAMP") or 0), e.get("MESSAGE")
        except (ValueError, TypeError, AttributeError):
            continue
        m = re.match(r"Accepted (\S+) for (\S+) from (\S+)", msg) if isinstance(msg, str) else None
        if m and t > since_us:
            out.append((t, m.group(2), m.group(3), SSH_WAY.get(m.group(1), "")))
    return out


def oom_count():
    """系統因為記憶體不夠、強制關掉程式的累計次數（開機到現在）；讀不到回傳 None"""
    m = re.search(r"^oom_kill (\d+)$", read(os.environ.get("SENTINEL_VMSTAT", "/proc/vmstat")), re.M)
    return int(m.group(1)) if m else None


def oom_names(since_s, lines=None):
    """從系統紀錄找出 since_s 之後被強制關掉的程式名稱（照順序、不重複）"""
    if lines is None:
        try:
            r = subprocess.run(["journalctl", "-k", "--since", f"@{int(since_s)}", "-o", "cat", "--no-pager", "-q"],
                               capture_output=True, encoding="utf-8", errors="replace", timeout=15)
            lines = r.stdout.splitlines()
        except (OSError, subprocess.SubprocessError):
            return []
    out = []
    for line in lines:
        m = re.search(r"Killed process \d+ \(([^)]{1,40})\)", line)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


def oom_text(n, names):
    """「記憶體不夠，系統強制關掉了 xray」：名稱最多寫 3 個"""
    if names:
        more = f" 等 {len(names)} 個程式" if len(names) > 3 else ""
        return "記憶體不夠，系統強制關掉了 " + "、".join(names[:3]) + more
    return f"記憶體不夠，系統強制關掉了 {n} 個程式" if n > 1 else "記憶體不夠，系統強制關掉了一個程式"


def cycle_bounds(day=None):
    """這個計費週期的開始、結束日期（依每月重置日）"""
    day = day or date.today()
    d = TRAFFIC_RESET_DAY
    if day.day >= d:
        start = date(day.year, day.month, d)
    else:
        y, m = (day.year, day.month - 1) if day.month > 1 else (day.year - 1, 12)
        start = date(y, m, d)
    y, m = (start.year, start.month + 1) if start.month < 12 else (start.year + 1, 1)
    return start, date(y, m, d)


def meminfo():
    m = {}
    for line in read("/proc/meminfo").splitlines():
        k, _, v = line.partition(":")
        try:
            m[k] = int(v.split()[0]) * 1024
        except (ValueError, IndexError):
            pass
    total = m.get("MemTotal", 0)
    avail = m.get("MemAvailable", m.get("MemFree", 0))
    st, sf = m.get("SwapTotal", 0), m.get("SwapFree", 0)
    return {
        "total": total, "used": total - avail,
        "pct": round((total - avail) / total * 100, 1) if total else 0,
        "swap_total": st, "swap_used": st - sf,
        "swap_pct": round((st - sf) / st * 100, 1) if st else 0,
    }


def disk(path):
    try:
        s = os.statvfs(path)
    except OSError:
        return None
    total = s.f_blocks * s.f_frsize
    used = total - s.f_bfree * s.f_frsize
    avail = s.f_bavail * s.f_frsize
    base = used + avail
    return {"path": path, "total": total, "used": used,
            "pct": round(used / base * 100, 1) if base else 0}


def os_name():
    for line in read("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip('"')
    return "Linux"


def docker_containers():
    if not shutil.which("docker"):
        return None
    code, out = run(["docker", "ps", "-a", "--format",
                     "{{.Names}}\t{{.State}}\t{{.Status}}\t{{.Image}}\t{{.Label \"com.docker.compose.project\"}}"], 10)
    if code != 0:
        return None
    items = []
    for line in out.strip().splitlines():
        p = line.split("\t")
        if len(p) >= 4:
            items.append({"name": p[0], "state": p[1], "status": p[2], "image": p[3],
                          "project": p[4].strip() if len(p) > 4 else ""})
    items.sort(key=lambda c: (c["state"] == "running", c["name"]))
    return items


def service_states():
    out = []
    for name in SERVICES:
        _, s = run(["systemctl", "is-active", name], 5)
        out.append({"name": name, "state": s.strip() or "unknown"})
    return out


def apt_updates():
    if not shutil.which("apt-get"):
        return None
    code, out = run(["apt-get", "-s", "-o", "Debug::NoLocking=1", "upgrade"], 90)
    if code != 0:
        return None
    lines = [l for l in out.splitlines() if l.startswith("Inst ")]
    return {"total": len(lines), "security": sum("-security" in l for l in lines)}


# ───────────────────────── 更新哨兵本身 ─────────────────────────

HERE = os.path.dirname(os.path.abspath(__file__))


def rev_read(d=None):
    """這份程式是 GitHub 上哪一次的提交（沒有版本號了，2026-12-04 使用者要求以同步 GitHub 為主）：
    安裝時 install.sh 寫在 .rev（短代碼、提交時間）；直接從 git 目錄跑的就問 git；都沒有回 {}"""
    d = d or HERE
    try:
        with open(os.path.join(d, ".rev"), encoding="utf-8") as f:
            h, t = f.read().split()[:2]
        return {"h": h[:12], "t": int(t)}
    except (OSError, ValueError):
        pass
    if os.path.isdir(os.path.join(d, ".git")) and shutil.which("git"):
        try:
            out = subprocess.run(["git", "-C", d, "log", "-1", "--format=%h %ct"], capture_output=True, text=True, timeout=5).stdout.split()
            return {"h": out[0][:12], "t": int(out[1])}
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            pass
    return {}


REV = rev_read()


def include(name):
    """把同資料夾的另一個檔案載入到這裡，跟這個檔案共用同一組變數（出錯時會顯示是那個檔案的第幾行）"""
    path = os.path.join(HERE, name)
    with open(path, encoding="utf-8") as f:
        exec(compile(f.read(), path, "exec"), globals())   # noqa: S102


SRC_FILES = ["sentinel.py", "pair.py", "download.py", "backup.py", "guard.py", "fly.py", "notes.py", "adblock.py", "photo.py", "album.py", "design-system/motion.tokens.css", "design-system/motion.presets.css", "web/index.html", "web/style.css", "web/fly.css", "web/app.js", "web/nav.js", "web/pin.js", "web/icons.js", "web/motion.js", "web/motion.css", "web/fly.js", "web/font.woff2", "web/seed.txt", "web/seed-rg.bin", "web/seed-bd.bin", "web/album.html", "web/album.css", "web/album.js", "web/album-sw.js", "web/i18n/album-en.json", "web/i18n/album-zh-Hans.json", "web/i18n/album-ja.json", "web/i18n/album-ko.json", "web/i18n/album-th.json", "web/i18n/album-vi.json", "data/airports.tsv", "data/coast.tsv", "data/terrain.bin", "data/actypes.tsv", "data/apmap.tsv", "data/s2t.tsv", "data/aerodromes.tsv", "data/poi_tw.tsv", "data/landmarks.tsv"]   # 程式本體（含機場起降）＋網頁三個檔＋機場資料、海岸線、地形、機型分類


SH_FILES = ("install.sh", "cloud.sh")              # 安裝腳本：不在指紋裡（不會複製到主機的程式資料夾），只改它們也要算有新版，不然雲端硬碟的「更新」一直跑舊的 cloud.sh


def build_of(blobs):
    """把所有檔案內容合起來算一個指紋，用來判斷是不是最新版"""
    h = hashlib.sha1(usedforsecurity=False)
    for b in blobs:
        h.update(b)
    return h.hexdigest()[:7]


def page_tag(data):
    """網頁內容的指紋：內容一樣，指紋就一樣"""
    return hashlib.sha256(data).hexdigest()[:20]


FLY_JS = {"js": None, "v": ""}                  # 機場起降的畫面程式：另外下載（首頁不用等它）


FONT = {"b": b""}                                # 英數字型檔（啟動時讀進來）
FLAG_MISS = {}                                   # 抓不到的國旗：國家代碼 → 幾點以後再試


def flag_img(cc):
    """主機上存一份國旗（第一次用到才去 flagcdn 抓），網頁打開不用等外面的網站、也不會讓外面看到誰在看"""
    fn = os.path.join(DATA_DIR, "flags", cc + ".png")
    try:
        with open(fn, "rb") as f:
            old = f.read()
        if time.time() - os.path.getmtime(fn) < 180 * 86400:
            return old
    except OSError:
        old = None
    if FLAG_MISS.get(cc, 0) > time.time():
        return old
    try:
        url = (os.environ.get("SENTINEL_FLAG_URL") or "https://flagcdn.com/w80/{cc}.png").replace("{cc}", cc)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 vps-sentinel"})
        with urllib.request.urlopen(req, timeout=8) as r:
            b = r.read(256 * 1024 + 1)
        if len(b) > 256 * 1024 or not b.startswith(b"\x89PNG"):
            raise ValueError("不是圖片")
        os.makedirs(os.path.dirname(fn), exist_ok=True)
        with open(fn + ".tmp", "wb") as f:
            f.write(b)
        os.replace(fn + ".tmp", fn)
        return b
    except Exception:  # noqa: BLE001
        FLAG_MISS[cc] = time.time() + 3600
        return old


def load_page():
    """網頁放在 web/ 資料夾：啟動時把樣式和程式塞回 index.html；機場起降的 fly.js 另外給，網頁用到才下載"""
    def rd(p):
        with open(os.path.join(HERE, p), encoding="utf-8") as f:
            return f.read()
    try:
        html = rd("web/index.html").rstrip("\n")
        fly = rd("web/fly.js").encode("utf-8")
        FLY_JS.update(js=fly, v=page_tag(fly)[:12])
        try:                                       # 英數字型（Plus Jakarta Sans 拉丁字母那一份，SIL OFL）：自己給，不用等 Google
            with open(os.path.join(HERE, "web/font.woff2"), "rb") as f:
                FONT["b"] = f.read()
        except OSError:
            FONT["b"] = b""
        js = rd("web/icons.js") + "\n" + rd("web/pin.js") + "\n" + rd("web/nav.js") + "\n" + rd("web/motion.js") + "\n" + rd("web/app.js").replace("/*@flyv*/", FLY_JS["v"])   # 共用圖示、PIN 碼鍵盤、導覽放在最前面（被監看那頁另外用 /pin.js）
        css = rd("design-system/motion.tokens.css") + "\n" + rd("design-system/motion.presets.css") + "\n" + rd("web/style.css").replace("/*@fly.css*/\n", rd("web/fly.css")) + "\n" + rd("web/motion.css")   # 機場起降的樣式放在 web/fly.css； 動態效果的數值和核准類別（Motion Guard）放最前面
        return html.replace("/*@style.css*/\n", css).replace("/*@app.js*/\n", js)
    except OSError as e:
        log(f"找不到網頁檔案（{e}）：請重新執行 bash install.sh")
        return "<meta charset=utf-8><p style='font:16px sans-serif;padding:24px'>找不到網頁檔案，請在主機上重新執行 <b>bash install.sh</b></p>"


def _read_bytes(p):
    try:
        with open(os.path.join(HERE, p), "rb") as f:
            return f.read()
    except OSError:
        return b""


BUILD = build_of(_read_bytes(p) for p in SRC_FILES)
SELF_UNIT = "vps-sentinel-selfupdate"
SELF_LOG = "/var/log/vps-sentinel-selfupdate.log"
SELF = {"checked": 0, "has": None, "changes": [], "err": "", "lock": threading.Lock()}


def git_raw(d, *args, timeout=30):
    try:
        r = subprocess.run(["git", "-C", d, *args], capture_output=True, timeout=timeout,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        return r.stdout if r.returncode == 0 else b""
    except (OSError, subprocess.SubprocessError):
        return b""


def git(d, *args, timeout=30):
    try:
        r = subprocess.run(["git", "-C", d, *args], capture_output=True,
                           encoding="utf-8", errors="replace", timeout=timeout,
                           env={**os.environ, "LANG": "C.UTF-8", "GIT_TERMINAL_PROMPT": "0"})
        return r.returncode, r.stdout, r.stderr
    except (OSError, subprocess.SubprocessError) as e:
        return -1, "", str(e)


UPDATE_SOURCE_ERR = "找不到安全的安裝目錄，請用 root 在 /root/vps-sentinel 重新下載並執行 bash install.sh"


def trusted_checkout(d):
    """root 執行更新前，確認整條路徑、專案檔案和 Git 資料都不能由一般帳號更改。"""
    parents = []
    parent = d
    while parent != "/":
        parent = os.path.dirname(parent)
        parents.append(parent)
    try:
        for path in reversed(parents):
            st = os.lstat(path)
            if st.st_uid != 0 or st.st_mode & 0o022 or not stat.S_ISDIR(st.st_mode):
                return False
        pending = [d]
        while pending:
            path = pending.pop()
            st = os.lstat(path)
            if st.st_uid != 0 or st.st_mode & 0o022:
                return False
            if stat.S_ISDIR(st.st_mode):
                with os.scandir(path) as entries:
                    pending.extend(entry.path for entry in entries)
            elif not stat.S_ISREG(st.st_mode):  # 包括捷徑
                return False
        metadata = os.path.join(d, ".git")
        return (os.path.isdir(metadata) and os.path.isfile(os.path.join(d, "install.sh"))
                and not os.path.exists(os.path.join(metadata, "commondir"))
                and not os.path.exists(os.path.join(metadata, "objects", "info", "alternates")))
    except OSError:
        return False


def src_dir():
    """找可以交給 root 的安裝來源；舊設定不安全時，改找預設目錄。"""
    for path in (C.get("SRC_DIR", ""), "/root/vps-sentinel"):
        if os.path.isabs(path):
            d = "/" + os.path.normpath(path).lstrip("/")
            if d != "/" and trusted_checkout(d):
                return d
    return ""


FAKE_UP = float(os.environ.get("SENTINEL_FAKE_UPDATE") or 0)   # 測試用（tools/ui_e2e.js）：假裝更新這麼多秒，不真的裝；SENTINEL_FAKE_UPDATE_FAIL=1 假裝新版打不開
FAKEUP = {"run": False, "stage": "", "last": None, "done": False}


def fake_update():
    global BUILD
    FAKEUP.update(run=True, stage="dl")
    for stage in ("inst", "boot", ""):
        time.sleep(FAKE_UP / 3)
        FAKEUP["stage"] = stage
    bad = os.environ.get("SENTINEL_FAKE_UPDATE_FAIL") == "1"
    if not bad:
        BUILD = BUILD[:-4] + "beef"
    FAKEUP.update(run=False, done=not bad, last={"ok": not bad, "time": time.time(), "rolled": bad})


def self_running():
    if FAKE_UP:
        return FAKEUP["run"]
    _, out = run(["systemctl", "is-active", SELF_UNIT], 5)
    return out.strip() in ("active", "activating")


def self_last():
    """最後一次更新的結果（last：ok、time、rolled＝新版打不開已換回原本的）和還在跑時跑到哪（stage）：
    dl 下載新版、inst 安裝、boot 重新啟動"""
    if FAKE_UP:
        return FAKEUP["last"], FAKEUP["stage"]
    try:
        with open(SELF_LOG, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()[-400:]
    except OSError:
        return None, ""
    last, stage, start = None, "", -1
    for i, line in enumerate(lines):
        if line.startswith("=== 開始更新"):
            start, stage = i, "dl"
        elif stage and (line.startswith("__STEP__ inst") or re.match(r"\s*\[\d+/\d+\]", line)):   # 安裝程式每一步印「[1/4] …」
            stage = "boot" if "啟動哨兵" in line else "inst" if stage == "dl" else stage
        elif line.startswith("__RESULT__"):
            p = line.split()
            try:
                last = {"ok": p[1] == "ok", "time": float(p[2]),
                        "rolled": any("已換回原本的版本" in x for x in lines[max(start, 0):i])}
            except (IndexError, ValueError):
                last = None
            stage = ""
    return last, stage


def self_check(force=False):
    """看 GitHub 上有沒有新版（3 小時查一次，或手動按「檢查」）"""
    d = src_dir()
    last, stage = self_last()
    run_ = self_running()
    base = {"build": BUILD, "rev": REV, "running": run_, "last": last, "stage": stage if run_ else ""}
    if FAKE_UP:
        return {**base, "supported": True, "has": not FAKEUP["done"], "changes": ["測試用的新版"], "err": "", "checked": time.time()}
    if not d:
        return {**base, "supported": False, "err": UPDATE_SOURCE_ERR}
    if not shutil.which("git") or not shutil.which("systemd-run"):
        return {**base, "supported": False, "err": "缺少 Git 或 systemd-run，請在主機上手動更新"}
    with SELF["lock"]:
        if force or time.time() - SELF["checked"] > 3 * 3600:
            code, _, err = git(d, "fetch", "--quiet", "origin")
            SELF["checked"] = time.time()
            if code != 0:
                SELF.update(has=None, changes=[], err="連不上 GitHub，暫時沒辦法檢查新版")
            else:
                blobs = [git_raw(d, "show", f"@{{u}}:{p}") for p in SRC_FILES]   # 原本的位元組（地形是二進位檔，當文字讀會變，就一直以為有新版）
                new_build = build_of(blobs) if blobs[0] else ""
                sh_new = any(git_raw(d, "show", f"HEAD:{p}") != git_raw(d, "show", f"@{{u}}:{p}") for p in SH_FILES)
                _, logs, _ = git(d, "log", "--format=%s", "-n", "8", "HEAD..@{u}")
                SELF.update(has=(bool(new_build) and new_build != BUILD) or sh_new, err="",
                            changes=[x.strip() for x in logs.splitlines() if x.strip()])
        return {**base, "supported": True, "has": SELF["has"], "changes": SELF["changes"], "err": SELF["err"],
                "checked": SELF["checked"]}


def self_update():
    if FAKE_UP:
        if FAKEUP["run"]:
            return False, "已經在更新中了"
        threading.Thread(target=fake_update, daemon=True).start()
        return True, "已開始更新"
    d = src_dir()
    if not d:
        return False, UPDATE_SOURCE_ERR
    if self_running():
        return False, "已經在更新中了"
    q = shlex.quote(d)
    script = f"""set -u
echo "=== 開始更新哨兵 $(date '+%F %T') ==="
res=fail
cd {q} && git fetch origin && git reset --hard '@{{u}}' && echo "__STEP__ inst" && bash install.sh && res=ok
echo "__RESULT__ $res $(date +%s)"
"""
    try:
        if os.path.getsize(SELF_LOG) > 1_000_000:
            open(SELF_LOG, "w").close()
    except OSError:
        pass
    try:                                          # 安裝畫面會印出登入網址（含密碼）：記錄檔只給 root 看
        os.close(os.open(SELF_LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600))
        os.chmod(SELF_LOG, 0o600)
    except OSError:
        pass
    run(["systemctl", "reset-failed", SELF_UNIT], 5)
    code, _ = run(["systemd-run", f"--unit={SELF_UNIT}", "--collect",
                   f"--property=StandardOutput=append:{SELF_LOG}",
                   f"--property=StandardError=append:{SELF_LOG}",
                   "/bin/bash", "-c", script], 15)
    if code != 0:
        return False, "無法開始更新"
    log("開始更新哨兵本身")
    return True, "已開始更新，大約 10～30 秒後會自動重新啟動"


# ───────────────────────── 雲端硬碟的更新 ─────────────────────────

CLOUD_IMAGE = "ghcr.io/gtsteffaniak/filebrowser"
CLOUD_TAG = "stable"
CLOUD_UNIT = "vps-cloud-update"
CLOUDUP = {"checked": 0, "has": None, "err": "", "lock": threading.Lock()}


def docker_json(*args):
    code, out = run(["docker", *args], 15)
    try:
        return json.loads(out) if code == 0 and out.strip() else None
    except ValueError:
        return None


def cloud_local():
    """雲端硬碟容器目前用的映像檔：(摘要清單, 版本)"""
    info = docker_json("inspect", "--format", "{{json .Image}}", "vps-cloud")
    if not info:
        return None, ""
    img = docker_json("image", "inspect", "--format", "{{json .}}", info) or {}
    labels = (img.get("Config") or {}).get("Labels") or {}
    digests = [d.split("@", 1)[1] for d in img.get("RepoDigests") or [] if "@" in d]
    return digests, labels.get("org.opencontainers.image.version", "")


def cloud_remote_digest():
    """直接問 GitHub 的映像檔倉庫，官方最新穩定版的摘要（不用下載整個映像檔）"""
    repo = CLOUD_IMAGE.split("/", 1)[1]
    with urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{repo}:pull", timeout=10) as r:
        tok = json.loads(r.read())["token"]
    req = urllib.request.Request(f"https://ghcr.io/v2/{repo}/manifests/{CLOUD_TAG}", method="HEAD", headers={
        "Authorization": f"Bearer {tok}",
        "Accept": ", ".join(["application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json",
                             "application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json"])})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.headers.get("Docker-Content-Digest", "")


def cloud_running():
    _, out = run(["systemctl", "is-active", CLOUD_UNIT], 5)
    return out.strip() in ("active", "activating")


def cloud_enc():
    """雲端硬碟整顆加密了沒：{"on"}；沒安裝是 None"""
    try:
        with open(CLOUD_IMG, "rb") as f:
            return {"on": f.read(6) == b"LUKS\xba\xbe"}
    except OSError:
        return None


def cloud_check(force=False):
    if not CLOUD_URL or not shutil.which("docker"):
        return None
    digests, ver = cloud_local()
    base = {"version": ver, "running": cloud_running(), "enc": cloud_enc()}
    if digests is None:
        return {**base, "has": None, "err": "雲端硬碟程式沒有在跑"}
    if base["running"]:                         # 更新中先不查：不然會拿舊版去比，更新完還一直說「有新版」
        return {**base, "has": None, "err": ""}
    with CLOUDUP["lock"]:
        if force or time.time() - CLOUDUP["checked"] > 3 * 3600:
            CLOUDUP["checked"] = time.time()
            try:
                dg = cloud_remote_digest()
                CLOUDUP.update(has=bool(dg) and dg not in digests, err="")
            except Exception:  # noqa: BLE001
                CLOUDUP.update(has=None, err="連不上官方的下載點，暫時沒辦法檢查新版")
        return {**base, "has": CLOUDUP["has"], "err": CLOUDUP["err"]}


def cloud_update():
    d = src_dir()
    if not CLOUD_URL:
        return False, "這台還沒安裝雲端硬碟"
    if not d:
        return False, UPDATE_SOURCE_ERR
    if not os.path.isfile(os.path.join(d, "cloud.sh")):
        return False, "找不到雲端硬碟的安裝程式，請先更新哨站"
    if cloud_running():
        return False, "雲端硬碟已經在更新中了"
    run(["systemctl", "reset-failed", CLOUD_UNIT], 5)
    code, _ = run(["systemd-run", f"--unit={CLOUD_UNIT}", "--collect", "/bin/bash", os.path.join(d, "cloud.sh"), "更新"], 15)
    if code != 0:
        return False, "無法開始更新"
    CLOUDUP["has"] = None
    CLOUDUP["checked"] = 0                     # 更新完下次再查一次
    log("開始更新雲端硬碟")
    return True, "已開始更新雲端硬碟"


# ───────────────────────── 雲端硬碟掉了自己恢復 ─────────────────────────
# 每分鐘看一次，連續兩次壞掉才動手（更新、開機那一下不算）；修不好就越等越久再試，最多一小時一次。

CLOUD_LOCK = "/run/vps-cloud.lock"               # cloud.sh 調整容量、更新時拿著這把鎖：它在忙就不能去掛，檔案系統會壞
CLOUD_HEAL = {"bad": 0, "n": 0, "at": 0}


def cloud_other_disk(mountinfo, dev):
    """雲端硬碟程式看到的 /folder 是不是別的磁碟（空間掛上之前就啟動的話，它看到的是空資料夾）"""
    for ln in mountinfo.splitlines():
        p = ln.split()
        if len(p) > 4 and p[4] == "/folder":
            return p[2] != f"{os.major(dev)}:{os.minor(dev)}"
    return False


def cloud_stale():
    code, pid = run(["docker", "inspect", "--format", "{{.State.Pid}}", "vps-cloud"], 15)
    pid = pid.strip()
    if code != 0 or not pid.isdigit() or pid == "0":
        return False
    try:
        with open(f"/proc/{pid}/mountinfo", encoding="utf-8", errors="replace") as f:
            return cloud_other_disk(f.read(), os.stat(CLOUD_DIR).st_dev)
    except OSError:
        return False


def cloud_heal():
    """空間沒掛上就解鎖、掛回去；雲端硬碟程式沒回應、或看到的是空資料夾就重開它"""
    if not CLOUD_URL or not os.path.isfile(CLOUD_IMG):
        return
    off = cloud_unmounted()
    up, _, why = (False, None, "") if off else check_link(f"http://127.0.0.1:{CLOUD_PORT}/cloud/health")
    if up and not cloud_stale():
        CLOUD_HEAL.update(bad=0, n=0, at=0)
        return
    CLOUD_HEAL["bad"] += 1
    slow = not off and not up and not why.startswith("拒絕連線")      # 只是回應慢（正在傳大檔案）：等久一點，不然會打斷上傳
    if CLOUD_HEAL["bad"] < (5 if slow else 2) or time.time() < CLOUD_HEAL["at"] or upall_busy():
        return
    with open(CLOUD_LOCK, "w") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return
        CLOUD_HEAL["at"] = time.time() + min(120 * 2 ** CLOUD_HEAL["n"], 3600)
        CLOUD_HEAL["n"] += 1
        if off:
            run(["systemctl", "reset-failed", "vps-cloud-unlock.service", "srv-cloud.mount"], 10)
            # 解鎖服務寫著「好了」但磁碟其實沒解鎖：要重開才會真的再解一次
            run(["systemctl", "start" if os.path.exists("/dev/mapper/vps-cloud") else "restart", "vps-cloud-unlock.service"], 60)
            run(["systemctl", "start", "srv-cloud.mount"], 60)
            if cloud_unmounted():
                log("雲端硬碟空間掛不回去，晚點再試")
                return                               # 沒掛上就不能開雲端硬碟程式：檔案會寫到錯的地方
        code, out = run(["docker", "restart", "vps-cloud"], 120)
        log("雲端硬碟掉了，已重新" + ("掛上" if off else "打開") if code == 0 else f"雲端硬碟程式重開失敗：{out.strip()[:160]}")


def cloud_loop():
    while True:
        time.sleep(60)
        try:
            cloud_heal()
        except Exception as e:      # noqa: BLE001  背景迴圈不能停
            log("雲端硬碟檢查失敗：", e)


# ───────────────────────── 網頁按的更新：由這台主機負責跑完 ─────────────────────────
# 網頁按「更新」／「全部更新」後，順序（先更新一台別的、確定新版跑得起來再更新其他台、這台最後）由這台記在 upall.json 自己跑，
# 網頁只負責顯示；網頁關掉、手機鎖屏都不影響，這台自己重新啟動後也會接著跑完。全部有結果才記一筆事件（Telegram 只傳一則）。

UPALL = {"lock": threading.Lock(), "thr": None, "st": None}
UPALL_END = ("done", "fail", "skip")
UPALL_STEP = ("wait", "dl", "inst", "boot", "done")
UPALL_MAX = 15 * 60                              # 一項超過 15 分鐘沒結果就算失敗


def upall_path():
    return os.path.join(DATA_DIR, "upall.json")


def upall_get():
    """目前（或最近一次）的更新流程；第一次讀從檔案拿"""
    if UPALL["st"] is None:
        try:
            st = sec_load(upall_path())
            UPALL["st"] = st if isinstance(st, dict) and isinstance(st.get("jobs"), list) else {}
        except (OSError, ValueError):
            UPALL["st"] = {}
    return UPALL["st"]


def upall_save():
    try:
        sec_dump(upall_path(), UPALL["st"] or {}, separators=(",", ":"))
    except OSError as e:
        log("更新流程存檔失敗：", e)


def upall_active():
    st = upall_get()
    return bool(st.get("jobs")) and any(j.get("st") not in UPALL_END for j in st["jobs"])


def upall_busy():
    """正在更新（網頁按的、或這台的哨站／雲端硬碟正在裝）：重新開機、還原這類會打斷更新的先不做"""
    return upall_active() or self_running() or bool(CLOUD_URL and cloud_running())


UPALL_BUSY = "正在更新，好了再試"


def upall_name(node, kind=""):
    n = NAME if not node else (PEER_NAME.get(node) or node)
    return n + ("的雲端硬碟" if kind == "cloud" else "")


def upall_peer(node, action, timeout=15):
    p = next((x for x in PEERS if x["name"] == node), None)
    if not p:
        raise RuntimeError("找不到這台主機")
    req = urllib.request.Request(p["url"] + "/api/self", data=json.dumps({"action": action}).encode(), method="POST",
                                 headers={"X-Token": p["token"], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read() or b"{}")
        except ValueError:
            d = {}
        raise RuntimeError(d.get("message") or ("這台還是舊版，請先手動更新一次" if e.code == 404 else f"主機回應錯誤（{e.code}）")) from None
    except (OSError, ValueError) as e:
        raise RuntimeError(peer_error(e, p["url"])) from None
    return d if isinstance(d, dict) else {}


def upall_status(node):
    """這一台的更新狀態（跟網頁 /api/self 的 status 一樣的欄位）"""
    if node:
        return upall_peer(node, "status", 10)
    last, stage = self_last()
    run_ = self_running()
    return {"build": BUILD, "running": run_, "stage": stage if run_ else "", "last": last, "cloud": cloud_check()}


def upall_kick(j):
    """開始更新這一項；開不了就標失敗"""
    now = time.time()
    try:
        if j["node"]:
            d = upall_peer(j["node"], "cloud_update" if j["kind"] == "cloud" else "update", 20)
            ok, msg = bool(d.get("ok", True)), str(d.get("message") or "")
        else:
            ok, msg = cloud_update() if j["kind"] == "cloud" else self_update()
    except RuntimeError as e:
        ok, msg = False, str(e)
    j.update(t0=now, ts=now, st="dl" if ok else "fail", msg="" if ok else msg)


def upall_start(jobs):
    """網頁按的更新：jobs＝[{node, kind}]。回傳 (成功與否, 訊息)"""
    want = []
    for x in jobs if isinstance(jobs, list) else []:
        if not isinstance(x, dict):
            continue
        node, kind = str(x.get("node") or ""), x.get("kind")
        if kind not in ("self", "cloud") or (node and not any(p["name"] == node for p in PEERS)):
            return False, "要更新的主機不對"
        if (node, kind) not in [(j["node"], j["kind"]) for j in want]:
            want.append({"node": node, "kind": kind, "name": upall_name(node, kind), "st": "", "msg": "", "from": ""})
    if not want:
        return False, "沒有要更新的項目"
    with UPALL["lock"]:
        if upall_active():
            return False, "已經在更新中了"
        for j in want:                                   # 先記下現在的版本，之後才知道換好了沒
            try:
                d = upall_status(j["node"])
                j["from"] = str((d.get("cloud") or {}).get("version") or "") if j["kind"] == "cloud" else str(d.get("build") or "")
            except RuntimeError as e:
                j.update(st="fail", msg=str(e))
        want.sort(key=lambda j: j["node"] == "" and j["kind"] == "self")     # 這台的哨站最後（更新完會重新啟動）
        selfs = [j for j in want if j["kind"] == "self" and not j["st"]]
        first = next((j for j in selfs if j["node"]), None) if len(selfs) > 1 else None
        for j in want:
            if not j["st"]:
                j["st"] = "wait" if first and j["kind"] == "self" and j is not first else ""
        UPALL["st"] = {"id": secrets.token_hex(6), "t": time.time(), "first": first["node"] if first else None, "jobs": want, "end": 0, "said": ""}
        for j in want:
            if j["st"] == "":
                upall_kick(j)
        if first and first["st"] == "fail":            # 先試的那台根本沒開始（例如剛好斷線）：其他台照常更新
            for j in want:
                if j["st"] == "wait":
                    upall_kick(j)
        upall_save()
        upall_finish()
    upall_watch()
    return True, ""


def upall_judge(j, d, now):
    """看這一項現在走到哪；d 是那台的狀態（連不上是 None）"""
    age = now - j.get("t0", now)

    def to(st, msg=""):
        if st in UPALL_END or UPALL_STEP.index(st) > UPALL_STEP.index(j["st"]):   # 步驟只往前不往回
            j.update(st=st, msg=msg, ts=now)
    if d is None:                                        # 正在重新啟動，連不上是正常的
        if j["kind"] == "self" and age > 4:
            to("boot")
    elif j["kind"] == "self":
        new = j["from"] and d.get("build") and d["build"] != j["from"]
        if new:
            to("done")
        elif d.get("running"):
            stage = d.get("stage") or ("dl" if age < 4 else "inst")
            to(stage if stage in UPALL_STEP[1:4] else "inst")
        elif age > 15:
            last = d.get("last") if isinstance(d.get("last"), dict) else None
            if last and last.get("ok") is False and float(last.get("time") or 0) >= j.get("t0", 0) - 60:
                to("fail", "新版打不開，已換回原本的版本" if last.get("rolled") else "沒更新成功，還是原本的版本")
            else:
                to("done", "" if last or not j["from"] else "已經是最新版")
    else:
        c = d.get("cloud")
        if isinstance(c, dict) and not c.get("running") and age > 4:
            if c.get("err") and not c.get("version"):
                to("fail", str(c["err"]))
            else:
                to("done")
    if j["st"] not in UPALL_END and age > UPALL_MAX:
        to("fail", "太久沒回應，請到主機上看看")


def upall_step():
    """問一輪每一項走到哪；第一台好了換其他台；全部有結果就記一筆事件"""
    st, now = upall_get(), time.time()
    live = [j for j in st.get("jobs", []) if j["st"] not in UPALL_END and j["st"] != "wait"]
    stat = {}
    for node in dict.fromkeys(j["node"] for j in live):
        try:
            stat[node] = upall_status(node)
        except RuntimeError:
            stat[node] = None
    with UPALL["lock"]:
        for j in live:
            upall_judge(j, stat[j["node"]], now)
        first = next((j for j in st["jobs"] if j["kind"] == "self" and j["node"] == st.get("first")), None)
        waits = [j for j in st["jobs"] if j["st"] == "wait"]
        if waits and first and first["st"] == "done":
            for j in waits:
                upall_kick(j)
        elif waits and (not first or first["st"] in ("fail", "skip")):
            for j in waits:
                j.update(st="skip", msg="先不更新", ts=now)
        upall_save()
        upall_finish()


def upall_finish():
    """全部有結果了：記一筆事件（網頁紀錄＋Telegram 一則）"""
    st = UPALL["st"] or {}
    if not st.get("jobs") or upall_active() or st.get("said"):
        return
    good = [j["name"] for j in st["jobs"] if j["st"] == "done"]
    bad = [f"{j['name']}（{j['msg'] or '沒更新成功'}）" for j in st["jobs"] if j["st"] != "done"]
    if not bad:
        text = f"更新好了：{'、'.join(good)}"
    else:
        text = ("更新沒成功：" if not good else "更新沒全部成功：") + "、".join(bad) + (f"；好了：{'、'.join(good)}" if good else "")
    st.update(end=time.time(), said=text)
    COL.add_event("bad" if bad else "ok", text)
    COL.save()
    upall_save()


def upall_loop():
    while upall_active():
        time.sleep(2)
        try:
            upall_step()
        except Exception as e:  # noqa: BLE001  問不到這一輪就等下一輪
            log("更新流程這一輪出錯：", e)


def upall_watch():
    """還有沒結果的就在背景盯著（啟動時也叫一次：這台自己更新完重新啟動後接著跑）"""
    with UPALL["lock"]:
        t = UPALL["thr"]
        if upall_active() and not (t and t.is_alive()):
            UPALL["thr"] = threading.Thread(target=upall_loop, daemon=True)
            UPALL["thr"].start()
        elif not upall_active():
            upall_finish()


def upall_view():
    st = upall_get()
    if not st.get("jobs"):
        return None
    return {"id": st.get("id", ""), "active": upall_active(), "end": st.get("end", 0), "said": st.get("said", ""),
            "jobs": [{k: j.get(k, "") for k in ("node", "kind", "name", "st", "msg")} for j in st["jobs"]]}


# ───────────────────────── 常用連結健康檢查 ─────────────────────────

LINK_STATE = {}                                 # 網址 → {"up", "ms", "err", "fails"}


def check_link(url):
    """打開網址看看有沒有回應：有回應（就算要登入、404）都算活著，連不上或 5xx 才算掛掉"""
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "vps-sentinel"})
        with urllib.request.urlopen(req, timeout=8, context=ssl._create_unverified_context()) as r:  # noqa: S323 使用者自訂連結可能採自簽憑證，僅探測存活狀態
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    except Exception as e:  # noqa: BLE001
        t = str(e)
        why = ("等太久沒有回應" if "timed out" in t.lower() else "拒絕連線（服務可能沒在跑）" if "refused" in t
               else "找不到這個網域" if "Name or service" in t or "getaddrinfo" in t else "連不上")
        return False, None, why
    ms = int((time.time() - t0) * 1000)
    if code >= 500:
        return False, ms, f"網站出錯（代碼 {code}）"
    return True, ms, ""


def check_links():
    links = all_links()
    urls = [x["url"] for x in links]
    for u in list(LINK_STATE):
        if u not in urls:
            del LINK_STATE[u]
    # 雲端硬碟直接在本機檢查（從主機連自己的公開 IP，有些雲端主機會連不到，造成誤報）
    targets = [f"http://127.0.0.1:{CLOUD_PORT}/cloud/health" if x.get("fixed") else x["url"] for x in links]
    for u, (up, ms, err) in zip(urls, POOL.map(check_link, targets)):
        st = LINK_STATE.setdefault(u, {"fails": 0})
        st["fails"] = 0 if up else st["fails"] + 1
        st.update(up=True if up else (None if st["fails"] < 2 else False), ms=ms, err=err)   # 連續 2 次失敗才算掛掉，避免偶爾慢一下就誤報
    check_certs()


CERT_STATE = {}                                 # 網址 → {"exp": 到期時間, "expired": 已過期, "checked": 上次檢查}


def cert_expiry(url):
    """看網址的安全憑證什麼時候到期：回傳 (到期時間, 已過期)；不是 https、用 IP 或自己簽的憑證就不管"""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or not u.hostname:
        return None, False
    try:
        ipaddress.ip_address(u.hostname)
        return None, False
    except ValueError:
        pass
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((u.hostname, u.port or 443), timeout=8) as raw, \
                ctx.wrap_socket(raw, server_hostname=u.hostname) as s:
            return ssl.cert_time_to_seconds(s.getpeercert()["notAfter"]), False
    except ssl.SSLCertVerificationError as e:
        return None, e.verify_code == 10            # 10 ＝ 憑證已過期；其他原因（自己簽的、網域不符）不算
    except (OSError, KeyError, ValueError, TypeError):
        return None, False


def check_certs():
    """每 6 小時看一次常用連結的憑證"""
    now, urls = time.time(), [x["url"] for x in all_links()]
    for u in list(CERT_STATE):
        if u not in urls:
            del CERT_STATE[u]
    due = [u for u in urls if now - CERT_STATE.get(u, {}).get("checked", 0) > 6 * 3600]
    for u, (exp, expired) in zip(due, POOL.map(cert_expiry, due)):
        CERT_STATE[u] = {"exp": exp, "expired": expired, "checked": now}


# ── 用 acme.sh 申請的憑證（例如 3x-ui）：80 埠被 nginx 等佔走時，acme.sh 自己續不了，由哨兵幫忙 ──
ACME_HOME = C.get("ACME_HOME", "/root/.acme.sh")
ACME_UNIT = "vps-sentinel-acme"
ACME_LOG = "/var/log/vps-sentinel-acme.log"
ACME = {"last": {}, "lock": threading.Lock()}   # 網域 → 上次幫忙續期的時間


def acme_certs():
    """acme.sh 管的憑證：[{"domain", "ecc", "mode", "next"}]；mode 是 "no" 代表要用 80 埠驗證"""
    out = []
    for conf in glob.glob(os.path.join(ACME_HOME, "*", "*.conf")):
        d = os.path.basename(os.path.dirname(conf))
        name = d[:-4] if d.endswith("_ecc") else d
        if os.path.basename(conf) != name + ".conf":
            continue                                  # 略過 .csr.conf 之類的
        kv = {}
        for line in read(conf).splitlines():
            k, _, v = line.partition("=")
            kv[k.strip()] = v.strip().strip("'\"")
        try:
            nxt = int(kv.get("Le_NextRenewTime") or 0)
        except ValueError:
            nxt = 0
        out.append({"domain": name, "ecc": d.endswith("_ecc"), "mode": kv.get("Le_Webroot", ""), "next": nxt})
    return out


def port80_holder():
    """80 埠被誰佔著：(有沒有被佔, 佔用的系統服務名稱)"""
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", 80))
            return False, ""
        except OSError:
            pass
    _, out = run(["ss", "-ltnpH", "sport = :80"], 10)
    for pid in dict.fromkeys(re.findall(r"pid=(\d+)", out)):
        m = re.search(r"/([\w@.-]+\.service)$", read(f"/proc/{pid}/cgroup"), re.M)
        if m:
            return True, m.group(1)
    return True, ""


def acme_name(domain):
    """用常用連結的名稱稱呼這個網域（例如「3x-ui」），沒有就直接用網域"""
    for x in all_links():
        if urllib.parse.urlsplit(x["url"]).hostname == domain:
            return x["name"]
    return domain


def acme_renew_due():
    """acme.sh 該續期了、但 80 埠被別的服務佔著：暫停那個服務幾秒、續期、再打開"""
    if not os.path.isfile(os.path.join(ACME_HOME, "acme.sh")) or not shutil.which("systemd-run"):
        return
    if not ACME["lock"].acquire(blocking=False):
        return
    try:
        now = time.time()
        for c in acme_certs():
            if c["mode"] != "no" or not c["next"] or now < c["next"]:
                continue
            if now - ACME["last"].get(c["domain"], 0) < 12 * 3600:
                continue                              # 失敗的話 12 小時後再試，不要一直重來
            busy, unit = port80_holder()
            if not busy or not unit:
                continue                              # 80 埠空著：acme.sh 自己就續得了
            if unit in ("docker.service", "containerd.service"):
                continue                              # 80 埠是容器在用：停掉會讓所有容器（n8n、雲端硬碟）一起停，不幫忙
            ACME["last"][c["domain"]] = now
            acme = shlex.quote(os.path.join(ACME_HOME, "acme.sh"))
            u = shlex.quote(unit)
            script = f"""set -u
echo "=== 續期 {c['domain']}：暫停 {unit} $(date '+%F %T') ==="
trap 'systemctl start {u}' EXIT
systemctl stop {u}
{acme} --home {shlex.quote(ACME_HOME)} --renew -d {shlex.quote(c['domain'])} {'--ecc ' if c['ecc'] else ''}--force"""
            run(["systemctl", "reset-failed", ACME_UNIT], 5)
            code, _ = run(["systemd-run", f"--unit={ACME_UNIT}", "--collect", "--wait", "--quiet",
                           f"--property=StandardOutput=append:{ACME_LOG}",
                           f"--property=StandardError=append:{ACME_LOG}",
                           "/bin/bash", "-c", script], 300)
            name = acme_name(c["domain"])
            if code == 0:
                log(f"已自動續期 {c['domain']} 的憑證")
                COL.add_event("ok", f"「{name}」的安全憑證已自動續期")
                for st in CERT_STATE.values():
                    st["checked"] = 0                 # 下一分鐘就重新檢查，提醒會自己消失
            else:
                log(f"自動續期 {c['domain']} 失敗，詳細記錄在 {ACME_LOG}")
                COL.add_event("bad", f"「{name}」的安全憑證自動續期失敗")
    finally:
        ACME["lock"].release()


def links_status():
    return [{**x, **{k: v for k, v in LINK_STATE.get(x["url"], {}).items() if k != "fails"}} for x in all_links()]


# ───────────────────────── 換密碼 ─────────────────────────

def change_token():
    """換一組新的存取密碼：舊密碼、每台裝置的登入、雲端硬碟通行證、一鍵登入網址全部失效"""
    global TOKEN
    old, new = TOKEN, secrets.token_urlsafe(18)
    TOKEN = new
    vals = {"TOKEN": new}
    if PEERS:
        vals["PEERS"] = peers_conf()             # 其他主機原本跟這台用同一組密碼的，要把舊密碼寫明，才不會連不上
    try:
        write_conf(vals)
    except OSError as e:
        TOKEN = old
        return False, f"無法寫入設定檔：{e}", ""
    sess_del()                                   # 每台裝置都要用新密碼重新登入
    log("已換成新的存取密碼")
    COL.add_event("info", "存取密碼已換新")
    return True, "已換成新密碼", new


def set_peer_token(name, token):
    """幫另一台換了密碼後，這邊記住它的新密碼"""
    p = next((p for p in PEERS if p["name"] == name), None)
    if not p or not token or p["token"].startswith("vsk_"):      # 用配對鑰匙連的：跟那台的登入密碼無關
        return
    p["token"] = token
    try:
        write_conf({"PEERS": peers_conf()})
    except OSError as e:
        log("無法記住新密碼：", e)


# ───────────────────────── 手機金鑰登入 ─────────────────────────
# 用手機的指紋／臉部辨識登入（WebAuthn 通行金鑰）。登記好的金鑰存在 DATA_DIR/passkeys.json，
# 登入成功就把目前的存取密碼交給這台裝置，之後跟輸入密碼登入完全一樣（換密碼後金鑰照樣能用）。
# 內建模組沒有驗證簽名的工具，下面自己做：讀 CBOR 格式、驗 P-256 橢圓曲線簽名、RSA 簽名。

PASSKEY_MAX = 5
PK_LOCK = threading.Lock()
PK_TTL = 120                                    # 驗證題目 2 分鐘內有效
PK_SECRET = secrets.token_bytes(32)             # 簽驗證題目用（每次啟動換一把）
PK_USED_LK = threading.Lock()
PK_USED = {}                                    # 驗證成功用過的題目 → 到期時間（只有真的登入成功才會記，塞不滿）


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s):
    s = str(s or "")
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def cbor_load(data, i=0):
    """讀一筆 CBOR（金鑰資料用的格式），回傳 (內容, 下一筆的位置)"""
    ib = data[i]
    major, info = ib >> 5, ib & 31
    i += 1
    if info < 24:
        n = info
    elif info in (24, 25, 26, 27):
        size = 1 << (info - 24)
        n = int.from_bytes(data[i:i + size], "big")
        i += size
    else:
        raise ValueError("不支援的 CBOR 長度")
    if major == 0:
        return n, i
    if major == 1:
        return -1 - n, i
    if major in (2, 3):
        if i + n > len(data):
            raise ValueError("CBOR 資料不完整")
        v = data[i:i + n]
        return (v if major == 2 else v.decode()), i + n
    if major == 4:
        out = []
        for _ in range(n):
            v, i = cbor_load(data, i)
            out.append(v)
        return out, i
    if major == 5:
        out = {}
        for _ in range(n):
            k, i = cbor_load(data, i)
            out[k], i = cbor_load(data, i)
        return out, i
    if major == 7:
        return {20: False, 21: True, 22: None}.get(n), i
    raise ValueError("不支援的 CBOR 型別")


# P-256 橢圓曲線（手機通行金鑰幾乎都用這個）
_P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
_A = _P - 3
_B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
_G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
      0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)


def _ec_add(p, q):
    if p is None:
        return q
    if q is None:
        return p
    if p[0] == q[0]:
        if (p[1] + q[1]) % _P == 0:
            return None
        lam = (3 * p[0] * p[0] + _A) * pow(2 * p[1], -1, _P) % _P
    else:
        lam = (q[1] - p[1]) * pow(q[0] - p[0], -1, _P) % _P
    x = (lam * lam - p[0] - q[0]) % _P
    return x, (lam * (p[0] - x) - p[1]) % _P


def _ec_mul(k, p):
    out = None
    while k:
        if k & 1:
            out = _ec_add(out, p)
        p = _ec_add(p, p)
        k >>= 1
    return out


def ec_on_curve(x, y):
    return 0 <= x < _P and 0 <= y < _P and (y * y - x * x * x - _A * x - _B) % _P == 0


def _der_sig(sig):
    """把 DER 格式的簽名拆成 (r, s)"""
    if len(sig) < 8 or sig[0] != 0x30 or sig[1] != len(sig) - 2:
        raise ValueError("簽名格式不對")
    out, i = [], 2
    for _ in range(2):
        if sig[i] != 0x02:
            raise ValueError("簽名格式不對")
        n = sig[i + 1]
        out.append(int.from_bytes(sig[i + 2:i + 2 + n], "big"))
        i += 2 + n
    if i != len(sig):
        raise ValueError("簽名格式不對")
    return out


def ecdsa_verify(x, y, msg, sig):
    """驗證 P-256 + SHA-256 簽名（sig 是 DER 格式）"""
    try:
        r, s = _der_sig(sig)
    except (ValueError, IndexError):
        return False
    if not (0 < r < _N and 0 < s < _N) or not ec_on_curve(x, y):
        return False
    e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    w = pow(s, -1, _N)
    pt = _ec_add(_ec_mul(e * w % _N, _G), _ec_mul(r * w % _N, (x, y)))
    return pt is not None and pt[0] % _N == r


def rsa_verify(n, e, msg, sig):
    """驗證 RSA PKCS#1 v1.5 + SHA-256 簽名（Windows 電腦的金鑰會用這個）"""
    k = (n.bit_length() + 7) // 8
    if len(sig) != k or n.bit_length() < 2048:
        return False
    em = pow(int.from_bytes(sig, "big"), e, n).to_bytes(k, "big")
    t = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(msg).digest()
    return hmac.compare_digest(em, b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t)


def cose_key(raw):
    """把金鑰裡的公開鑰匙轉成可以存檔的格式；不支援的種類回傳 None"""
    k = raw if isinstance(raw, dict) else cbor_load(raw)[0]
    if k.get(1) == 2 and k.get(3) == -7 and k.get(-1) == 1:            # P-256
        x, y = int.from_bytes(k[-2], "big"), int.from_bytes(k[-3], "big")
        return {"alg": -7, "x": f"{x:x}", "y": f"{y:x}"} if ec_on_curve(x, y) else None
    if k.get(1) == 3 and k.get(3) == -257:                             # RSA
        n = int.from_bytes(k[-1], "big")
        return {"alg": -257, "n": f"{n:x}", "e": int.from_bytes(k[-2], "big")} if n.bit_length() >= 2048 else None
    return None


def pk_sig_ok(key, msg, sig):
    if key.get("alg") == -7:
        return ecdsa_verify(int(key["x"], 16), int(key["y"], 16), msg, sig)
    if key.get("alg") == -257:
        return rsa_verify(int(key["n"], 16), int(key["e"]), msg, sig)
    return False


def pk_path():
    return os.path.join(DATA_DIR, "passkeys.json")


def pk_load():
    try:
        v = sec_load(pk_path())
        return [x for x in v if isinstance(x, dict) and x.get("id") and x.get("key")] if isinstance(v, list) else []
    except (OSError, ValueError):
        return []


def pk_save(keys):
    os.makedirs(DATA_DIR, exist_ok=True)
    sec_dump(pk_path(), keys)


def pk_list():
    return [{"id": k["id"], "name": k.get("name") or "手機", "added": k.get("added"), "used": k.get("used")} for k in pk_load()]


def pk_challenge(kind):
    """驗證題目：裡面寫著用途和到期時間並簽章，主機不用先記下來（有人一直要題目也塞不滿、擠不掉你的）"""
    body = secrets.token_bytes(16) + int(time.time() + PK_TTL).to_bytes(5, "big")
    return b64u(body + hmac.new(PK_SECRET, kind.encode() + body, hashlib.sha256).digest()[:16])


def pk_challenge_ok(c, kind):
    try:
        raw = unb64u(c)
    except (ValueError, TypeError):
        return False
    body, mac = raw[:21], raw[21:]
    return (len(raw) == 37 and hmac.compare_digest(mac, hmac.new(PK_SECRET, kind.encode() + body, hashlib.sha256).digest()[:16])
            and int.from_bytes(body[16:], "big") >= time.time())


def pk_use(c):
    """驗證通過後把題目記成用過（到期前同一題不能再用）；已經用過回傳 False"""
    now = time.time()
    with PK_USED_LK:
        for k in [k for k, t in PK_USED.items() if t < now]:
            del PK_USED[k]
        if c in PK_USED:
            return False
        PK_USED[c] = now + PK_TTL
    return True


def pk_rp(host):
    """網址的主機名稱（不含連接埠），金鑰會綁在這個名稱上"""
    h = (host or "").strip().lower()
    h = h[1:h.index("]")] if h.startswith("[") and "]" in h else h.rsplit(":", 1)[0] if h.count(":") == 1 else h
    return h


def _pk_client(cdj, kind, expected_host=""):
    """檢查瀏覽器送來的 clientDataJSON：題目要對、沒過期、網址與來源要對；回傳主機名稱（一次性在驗證成功後由 pk_use 擋）"""
    try:
        cd = json.loads(cdj)
    except ValueError:
        return None, "資料格式不對"
    if not isinstance(cd, dict) or cd.get("type") != kind or cd.get("crossOrigin") is True:
        return None, "資料格式不對"
    if not pk_challenge_ok(str(cd.get("challenge") or ""), kind):
        return None, "等太久了，請再試一次"
    o = urllib.parse.urlsplit(str(cd.get("origin") or ""))
    host = (o.hostname or "").lower()
    if not host or not (o.scheme == "https" or host == "localhost"):
        return None, "要用 https 網址才能使用手機金鑰"
    if expected_host:
        eh = str(expected_host).strip().lower()
        if host != pk_rp(eh):
            return None, "網址不符"
        if ":" in eh and not eh.endswith("]"):
            ep = eh.rsplit(":", 1)[1]
            if ep.isdigit():
                op = o.port or (443 if o.scheme == "https" else 80)
                if op != int(ep):
                    return None, "網址不符"
    return host, ""


def _pk_auth_data(ad, rp):
    """檢查驗證資料：要是這個網址、手機要確認過是本人（指紋、臉部或螢幕鎖）"""
    if len(ad) < 37 or not hmac.compare_digest(ad[:32], hashlib.sha256(rp.encode()).digest()):
        return "網址不符"
    if ad[32] & 0x05 != 0x05:
        return "手機沒有確認是你本人"
    return ""


def pk_register_begin(host):
    rp = pk_rp(host)
    keys = pk_load()
    if len(keys) >= PASSKEY_MAX:
        return False, {"message": f"最多只能登記 {PASSKEY_MAX} 支，請先刪掉一支"}
    return True, {"challenge": pk_challenge("webauthn.create"), "rp": rp, "name": NAME,
                  "user": b64u(hashlib.sha256(f"vps-sentinel:{rp}".encode()).digest()[:16]),
                  "exclude": [k["id"] for k in keys if k.get("rp") == rp]}


def pk_register_finish(d, host=""):
    try:
        cdj, att = unb64u(d.get("clientDataJSON")), unb64u(d.get("attestationObject"))
        rp, err = _pk_client(cdj, "webauthn.create", host)
        if err:
            return False, err
        ao = cbor_load(att)[0]
        ad = ao["authData"]
        err = _pk_auth_data(ad, rp)
        if err:
            return False, err
        if not ad[32] & 0x40 or len(ad) < 55:
            return False, "沒有收到金鑰"
        cnt = int.from_bytes(ad[33:37], "big")
        n = int.from_bytes(ad[53:55], "big")
        cid = ad[55:55 + n]
        key = cose_key(cbor_load(ad, 55 + n)[0])
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return False, "資料格式不對"
    if not key:
        return False, "這種金鑰還不支援"
    name = re.sub(r"\s+", " ", str(d.get("name") or "")).strip()[:20] or "手機"
    with PK_LOCK:
        keys = pk_load()
        if len(keys) >= PASSKEY_MAX:
            return False, f"最多只能登記 {PASSKEY_MAX} 支，請先刪掉一支"
        if any(k["id"] == b64u(cid) for k in keys):
            return False, "這支已經登記過了"
        if not pk_use(json.loads(cdj)["challenge"]):
            return False, "等太久了，請再試一次"
        keys.append({"id": b64u(cid), "rp": rp, "key": key, "name": name, "cnt": cnt, "added": int(time.time()), "used": None})
        try:
            pk_save(keys)
        except OSError as e:
            return False, f"無法存檔：{e}"
    log(f"登記了手機金鑰「{name}」")
    COL.add_event("info", f"登記了手機金鑰「{name}」")
    return True, f"已登記「{name}」，下次可以直接用它登入"


def pk_login_finish(d, host=""):
    try:
        cid = str(d.get("id") or "")
        cdj, ad, sig = unb64u(d.get("clientDataJSON")), unb64u(d.get("authenticatorData")), unb64u(d.get("signature"))
    except (ValueError, TypeError, AttributeError):
        return False, "資料格式不對"
    rp, err = _pk_client(cdj, "webauthn.get", host)
    if err:
        return False, err
    with PK_LOCK:
        keys = pk_load()
        k = next((k for k in keys if k["id"] == cid), None)
        if not k or k.get("rp") != rp:
            return False, "這支手機沒有登記過，請先用密碼登入，再到設定裡登記"
        err = _pk_auth_data(ad, rp)
        if err:
            return False, err
        if not pk_sig_ok(k["key"], ad + hashlib.sha256(cdj).digest(), sig):
            return False, "金鑰驗證失敗"
        cnt = int.from_bytes(ad[33:37], "big")
        prev = int(k.get("cnt") or 0)
        if (cnt > 0 or prev > 0) and cnt <= prev:        # 依 WebAuthn 規範偵測金鑰複製（雲端同步金鑰兩邊皆 0 放行）
            COL.add_event("warn", f"手機金鑰「{k.get('name') or '手機'}」計數異常，已拒絕登入")
            return False, "這支金鑰計數異常，可能被複製過"
        if not pk_use(json.loads(cdj)["challenge"]):     # 同一次登入的資料被拿來再送一次：擋掉
            return False, "等太久了，請再試一次"
        k["cnt"] = cnt
        k["used"] = int(time.time())
        try:
            pk_save(keys)
        except OSError:
            pass
    return True, k.get("name") or "手機"


def pk_delete(cid):
    with PK_LOCK:
        keys = pk_load()
        k = next((k for k in keys if k["id"] == cid), None)
        if not k:
            return False, "找不到這支"
        try:
            pk_save([x for x in keys if x is not k])
        except OSError as e:
            return False, f"無法存檔：{e}"
    log(f"刪除了手機金鑰「{k.get('name')}」")
    COL.add_event("info", f"刪除了手機金鑰「{k.get('name')}」")
    return True, f"已刪除「{k.get('name')}」，它不能再登入了"


# ───────────────────────── 每台裝置自己的登入 ─────────────────────────
# 用密碼、PIN 碼或手機金鑰登入後，裝置拿到的是自己的一把鑰匙（vss_ 開頭），不是存取密碼本身。
# 主機只存鑰匙的雜湊（DATA_DIR/sessions.json）：勾「30 天內不用再登入」的 30 天後失效，沒勾的一天沒用就失效；
# 設定裡看得到哪些裝置登入過，可以單獨登出一台；換密碼時全部登出。

SESS_DAYS, SESS_IDLE, SESS_MAX = 30, 86400, 30
SESS_LK = threading.Lock()
SESS = {"list": None}


def sess_path():
    return os.path.join(DATA_DIR, "sessions.json")


def _sess_all():
    """所有還有效的登入（已經上鎖時呼叫）"""
    if SESS["list"] is None:
        try:
            v = sec_load(sess_path())
            SESS["list"] = [x for x in v if isinstance(x, dict) and x.get("h")] if isinstance(v, list) else []
        except (OSError, ValueError):
            SESS["list"] = []
    now = time.time()
    SESS["list"] = [x for x in SESS["list"] if x.get("exp", 0) > now and (x.get("keep") or now - x.get("seen", 0) < SESS_IDLE)]
    return SESS["list"]


def _sess_save():
    os.makedirs(DATA_DIR, exist_ok=True)
    sec_dump(sess_path(), SESS["list"] or [])


def _sess_h(key):
    return hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()


def sess_dev(dev):
    return re.sub(r"\s+", " ", str(dev or ""))[:40].strip()


def sess_os(os_):
    """裝置的系統（清單上的廠商圖示）：ios、mac、win、android、linux"""
    os_ = str(os_ or "")
    return os_ if os_ in ("ios", "mac", "win", "android", "linux") else ""


def sess_new(dev, keep, how, os_=""):
    """發一把新的登入鑰匙給這台裝置"""
    key, now = "vss_" + secrets.token_urlsafe(24), time.time()
    dev = sess_dev(dev) or "某台裝置"
    with SESS_LK:
        lst = _sess_all()
        lst.append({"id": secrets.token_hex(4), "h": _sess_h(key), "dev": dev, "os": sess_os(os_), "how": how, "keep": bool(keep),
                    "t0": now, "seen": now, "exp": now + SESS_DAYS * 86400})
        lst.sort(key=lambda x: x["seen"])
        del lst[:-SESS_MAX]                          # 太多就把最久沒用的擠掉
        try:
            _sess_save()
        except OSError as e:
            log("無法寫入登入紀錄：", e)
    return key


def sess_find(key):
    """這把鑰匙還有效就回傳那一筆（順便記下最後用的時間）"""
    if not key.startswith("vss_"):
        return None
    h = _sess_h(key)
    with SESS_LK:
        for x in _sess_all():
            if hmac.compare_digest(x["h"], h):
                now = time.time()
                if now - x.get("seen", 0) > 600:     # 10 分鐘才寫一次檔
                    x["seen"] = now
                    try:
                        _sess_save()
                    except OSError:
                        pass
                return x
    return None


def sess_name(me_id, dev, os_):
    """這台裝置打開清單時，順便把名字換成現在抓得到的詳細型號（舊的登入也會換）"""
    dev, os_ = sess_dev(dev), sess_os(os_)
    if not me_id or not dev:
        return
    with SESS_LK:
        for x in _sess_all():
            if x["id"] == me_id and (x["dev"], x.get("os", "")) != (dev, os_):
                x["dev"], x["os"] = dev, os_
                try:
                    _sess_save()
                except OSError:
                    pass


def sess_list(me_id=""):
    with SESS_LK:
        lst = sorted(_sess_all(), key=lambda x: -x["seen"])
        return [{"id": x["id"], "dev": x["dev"], "os": x.get("os", ""), "how": x.get("how", ""), "t0": int(x["t0"]), "seen": int(x["seen"]),
                 "keep": x.get("keep", False), "me": x["id"] == me_id} for x in lst]


def sess_del(sid=None):
    """登出一台（sid）或全部（None）"""
    with SESS_LK:
        lst = _sess_all()
        gone = [x for x in lst if sid is None or x["id"] == sid]
        SESS["list"] = [x for x in lst if x not in gone]
        try:
            _sess_save()
        except OSError:
            pass
    return gone


# ───────────────────────── PIN 碼登入 ─────────────────────────
# 4～8 位數字，存在 DATA_DIR/pin.json（只存加鹽雜湊，不存 PIN 碼本身）。登入成功就發一把這台裝置自己的鑰匙（見上面）。
# 同一來源連續輸錯 5 次，暫停該來源 15 分鐘。PIN 檔案只由設定操作修改。
PIN_LOCK_AFTER, PIN_LOCK_MIN = 5, 15
PIN_MAX_SOURCES = 16384
PIN_ATTEMPTS = {}                               # 來源 → (次數, 到期時間)
PIN_ATTEMPT_HASH = None
PIN_LK = threading.RLock()


RECHECK = {}                                     # 登入鑰匙的 id → 再次確認過、到幾點前不用再問
RECHECK_SECS = 300


def recheck_need(path, d):
    """會讓別人接管這台的動作：已經登入的裝置也要先再確認一次是本人（PIN 碼、手機金鑰或密碼）"""
    act = d.get("action") if isinstance(d, dict) else None
    return (path == "/api/token" or (path == "/api/pin" and act in ("set", "off"))
            or (path == "/api/passkey" and act in ("begin", "delete")) or (path == "/api/telegram" and act == "save")
            or (path == "/api/backup" and act in ("key", "show_key", "tg_pw")) or (path == "/api/pair-admin" and act == "code")
            or (path == "/api/sec" and act in ("fix", "undo", "key", "gen")) or (path == "/api/notes" and act in ("on", "show", "new", "wipe"))
            or (path == "/api/album" and act in ("add", "precheck")))


def recheck_ok(a, host, source):
    """a 是網頁送來的確認資料：{"pin": {nonce, proof}}、手機金鑰的簽章，或 {"pw": 存取密碼}"""
    if not isinstance(a, dict):
        return False, "要先確認是你"
    if isinstance(a.get("pin"), dict):
        return pin_login(a["pin"], source)
    if a.get("clientDataJSON"):
        ok, msg = pk_login_finish(a, host)
        return ok, "" if ok else msg
    pw = str(a.get("pw") or "")
    return bool(pw) and hmac.compare_digest(pw.encode(), TOKEN.encode()), "密碼不對"


def pin_path():
    return os.path.join(DATA_DIR, "pin.json")


def pin_load():
    with PIN_LK:
        try:
            v = sec_load(pin_path())
        except (OSError, ValueError):
            return None
        if isinstance(v, dict) and v.get("hash"):
            if not re.fullmatch(r"[0-9a-f]{64}", str(v["hash"])):
                return None
            v["verifier"] = pin_verifier(v.pop("hash"))
            pin_save(v)
        return v if isinstance(v, dict) and v.get("verifier") else None


def pin_save(v):
    os.makedirs(DATA_DIR, exist_ok=True)
    if v is None:
        try:
            os.remove(pin_path())
        except FileNotFoundError:
            pass
        return
    sec_dump(pin_path(), v)


def _pin_hash(pin, salt, n):
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), n).hex()


def pin_attempts(p):
    """主機上用指令重設 PIN 碼時，也解除舊 PIN 碼留下的限制；呼叫時需持有 PIN_LK。"""
    global PIN_ATTEMPT_HASH
    if p["verifier"] != PIN_ATTEMPT_HASH:
        PIN_ATTEMPT_HASH = p["verifier"]
        PIN_ATTEMPTS.clear()
    return PIN_ATTEMPTS


def pin_status(source):
    with PIN_LK:
        p = pin_load()
        if not p:
            return {"on": False}
        fails, expires = pin_attempts(p).get(source, (0, 0))
        left = expires - time.monotonic()
        return {"on": True, "locked": int(left) + 1 if fails >= PIN_LOCK_AFTER and left > 0 else 0,
                "temp": bool(p.get("temp"))}


# 臨時 PIN 碼：第一次安裝（或忘了 PIN 碼時在主機上 --new-pin）隨機給 8 位數，登入後一定要先換掉才能用其他功能
PIN_TMP = {"m": None, "v": False}


def pin_temp():
    """現在的 PIN 碼是不是臨時的（照檔案的修改時間記著，不用每次都解密）"""
    try:
        m = os.stat(pin_path()).st_mtime_ns
    except OSError:
        return False
    if PIN_TMP["m"] != m:
        p = pin_load()
        PIN_TMP.update(m=m, v=bool(p and p.get("temp")))
    return PIN_TMP["v"]


def pin_temp_new():
    """隨機產生一組 8 位數的臨時 PIN 碼存起來，回傳 PIN 碼本身（只印在主機畫面上）"""
    pin = ""
    while len(set(pin)) < 4:                       # 不要 11112222 這種
        pin = "".join(secrets.choice("0123456789") for _ in range(8))
    salt, n = secrets.token_hex(16), 200_000
    with PIN_LK:
        pin_save({"verifier": pin_verifier(_pin_hash(pin, salt, n)), "salt": salt, "n": n,
                  "set": int(time.time()), "temp": True})
    return pin


def pin_set(pin):
    """pin 是網頁算好的 {"salt", "n", "hash"}（PIN 碼本身不送過來；太好猜的網頁那邊先擋），舊的寫法直接給數字也行"""
    if isinstance(pin, dict):
        salt, n, h = str(pin.get("salt") or ""), pin.get("n"), str(pin.get("hash") or "")
        if not (re.fullmatch(r"[0-9a-f]{32}", salt) and n == 200_000 and re.fullmatch(r"[0-9a-f]{64}", h)):
            return False, "PIN 碼的資料不對，請重新整理網頁再試一次"
    else:
        pin = str(pin or "")
        if not re.fullmatch(r"[0-9]{4,8}", pin):
            return False, "PIN 碼要是 4 到 8 位數字"
        if len(set(pin)) == 1 or pin in "0123456789" or pin in "9876543210":
            return False, "這組太好猜了（同一個數字或連號），換一組吧"
        salt, n = secrets.token_hex(16), 200_000
        h = _pin_hash(pin, salt, n)
    with PIN_LK:
        try:
            pin_save({"verifier": pin_verifier(h), "salt": salt, "n": n,
                      "set": int(time.time())})
            PIN_ATTEMPTS.clear()
        except OSError as e:
            return False, f"無法存檔：{e}"
    log("設定了 PIN 碼")
    COL.add_event("info", "PIN 碼登入已設定")
    return True, "PIN 碼設定好了"


def pin_off(reason=""):
    with PIN_LK:
        try:
            pin_save(None)
            PIN_ATTEMPTS.clear()
        except OSError as e:
            return False, f"無法存檔：{e}"
    log("關閉了 PIN 碼" + (f"：{reason}" if reason else ""))
    COL.add_event("warn" if reason else "info", reason or "PIN 碼登入已關閉")
    return True, "PIN 碼已關閉"


PIN_NONCE = {}                                   # 一次性的題目：PIN 碼不在網路上傳，網頁拿題目算出答案再送


def pin_begin():
    """給網頁算答案要用的鹽、次數和一次性題目（2 分鐘內、用一次就失效）"""
    p = pin_load()
    if not p:
        return {"pin": False}
    n, now = secrets.token_hex(16), time.time()
    with PIN_LK:
        for k in [k for k, v in PIN_NONCE.items() if v < now]:
            del PIN_NONCE[k]
        if len(PIN_NONCE) > 200:
            PIN_NONCE.clear()
        PIN_NONCE[n] = now + 120
    return {"pin": True, "salt": p["salt"], "n": int(p["n"]), "nonce": n}


def pin_verifier(derived):
    client_key = hmac.digest(bytes.fromhex(derived), b"Client Key", "sha256")
    return hashlib.sha256(client_key).hexdigest()


def pin_verify_proof(verifier, nonce, proof):
    # SCRAM client proof: recover ClientKey, then compare its hash with StoredKey.
    signature = hmac.digest(bytes.fromhex(verifier), nonce.encode(), "sha256")
    client_key = bytes(a ^ b for a, b in zip(bytes.fromhex(proof), signature))
    return hmac.compare_digest(hashlib.sha256(client_key).hexdigest(), verifier)


def pin_login(pin, source):
    """核對一次性答案，也接受舊版直接送的 PIN 碼。"""
    with PIN_LK:
        p = pin_load()
        if not p:
            return False, "這台主機沒有設定 PIN 碼"
        now = time.monotonic()
        attempts = pin_attempts(p)
        fails, expires = attempts.get(source, (0, 0))
        if expires <= now:
            fails = 0
            attempts.pop(source, None)
        if fails >= PIN_LOCK_AFTER:
            minutes = int((expires - now) / 60) + 1
            return False, f"輸錯太多次，請 {minutes} 分鐘後再試，或改用密碼登入"
        if not fails and len(attempts) >= PIN_MAX_SOURCES:
            for address in [address for address, (_, expires) in attempts.items() if expires <= now]:
                del attempts[address]
            if len(attempts) >= PIN_MAX_SOURCES:
                return False, "PIN 碼登入忙碌中，請稍後再試，或改用密碼登入"
        try:
            if isinstance(pin, dict):
                nonce, proof = str(pin.get("nonce") or ""), str(pin.get("proof") or "")
                fresh = PIN_NONCE.pop(nonce, 0) > time.time()
                ok = fresh and bool(re.fullmatch(r"[0-9a-f]{64}", proof)) and pin_verify_proof(p["verifier"], nonce, proof)
            else:
                pin = str(pin or "")
                ok = bool(re.fullmatch(r"[0-9]{4,8}", pin)) and hmac.compare_digest(pin_verifier(_pin_hash(pin, p["salt"], int(p["n"]))), p["verifier"])
        except (KeyError, ValueError, TypeError):
            ok = False
        if ok:
            attempts.pop(source, None)
            return True, ""
        fails += 1
        attempts[source] = (fails, now + PIN_LOCK_MIN * 60)
        if fails >= PIN_LOCK_AFTER:
            return False, f"輸錯太多次，請 {PIN_LOCK_MIN} 分鐘後再試，或改用密碼登入"
        return False, f"PIN 碼不對（再錯 {PIN_LOCK_AFTER - fails} 次會暫停 {PIN_LOCK_MIN} 分鐘）"


# ───────────────────────── 改名 ─────────────────────────

CONF_LOCK = threading.Lock()


def write_conf(values):
    """把多個設定寫回設定檔（有就取代，沒有就加在最後）"""
    with CONF_LOCK:                               # 兩邊同時改設定檔時，後寫的不會把先寫的蓋掉
        _write_conf(values)


def _write_conf(values):
    try:
        with open(CONF_PATH, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        text = ""
    for k, v in values.items():
        line = f"{k}={seal_val(k, v)}"                    # 密碼這類的值加密後才寫
        if re.search(rf"(?m)^{k}=.*$", text):
            text = re.sub(rf"(?m)^{k}=.*$", lambda _: line, text, count=1)
        else:
            text = text.rstrip("\n") + "\n" + line + "\n"
    tmp = CONF_PATH + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # 裡面有密碼：一開始就只有 root 讀得到
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONF_PATH)


def set_traffic(cfg):
    global TRAFFIC_LIMIT_GB, TRAFFIC_RESET_DAY, TRAFFIC_COUNT
    try:
        limit = max(0.0, float(cfg.get("limit_gb") or 0))
        day = int(cfg.get("reset_day") or 1)
        mode = cfg.get("count") or "both"
    except (TypeError, ValueError):
        return False, "數字格式不對"
    if not 1 <= day <= 28:
        return False, "重置日要在 1～28 號之間"
    if mode not in ("both", "out", "in", "max"):
        return False, "計算方式不對"
    if limit > 1e6:
        return False, "上限太大了"
    try:
        write_conf({"TRAFFIC_LIMIT_GB": f"{limit:g}", "TRAFFIC_RESET_DAY": str(day), "TRAFFIC_COUNT": mode})
    except OSError as e:
        return False, f"無法寫入設定檔：{e}"
    TRAFFIC_LIMIT_GB, TRAFFIC_RESET_DAY, TRAFFIC_COUNT = limit, day, mode
    log(f"流量設定：上限 {limit:g} GB、每月 {day} 號重置、計算方式 {mode}")
    return True, "已儲存"


def clean_url(url):
    url = re.sub(r"[\x00-\x20\x7f]", "", str(url or ""))
    if not url:
        return None, "網址不能是空白"
    if not re.match(r"(?i)^https?://", url):
        if re.match(r"(?i)^[a-z][a-z0-9+.-]*:(?!\d)", url):
            return None, "只能填 http:// 或 https:// 開頭的網址"
        url = "https://" + url                     # 沒打 https:// 就自動補上
    if not re.match(r"(?i)^https?://[^/\s]+", url) or len(url) > 300:
        return None, "網址格式不對，例如 https://你的網域:2053/路徑/"
    return url, ""


def set_links(items):
    """儲存常用連結（最多 6 個）；空的清單就是全部拿掉"""
    global LINKS
    if not isinstance(items, list):
        return False, "格式不對"
    out = []
    for x in items[:6]:
        if not isinstance(x, dict):
            continue
        name = re.sub(r"[\x00-\x1f\x7f]", "", str(x.get("name") or "")).strip()[:30]
        if not str(x.get("url") or "").strip():
            continue                               # 網址空白的那一列直接略過
        url, err = clean_url(x.get("url"))
        if err:
            return False, f"「{name or '連結'}」{err}"
        out.append({"name": name or "管理後台", "url": url})
    try:
        write_conf({"LINKS": json.dumps(out, ensure_ascii=False, separators=(",", ":")), "PANEL_URL": ""})
    except OSError as e:
        return False, f"無法寫入設定檔：{e}"
    LINKS = out
    log("常用連結：" + ("、".join(f"{x['name']} {x['url']}" for x in out) or "（全部拿掉）"))
    return True, f"已儲存 {len(out)} 個連結" if out else "已拿掉所有連結"


def set_name(new):
    """把新名稱寫回設定檔，並立刻生效"""
    global NAME
    new = re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]", "", str(new or "")).strip().strip('"').strip("'")
    if not new:
        return False, "名稱不能是空白"
    if len(new) > 40:
        return False, "名稱太長了（最多 40 個字）"
    try:
        write_conf({"NAME": new})
    except OSError as e:
        return False, f"無法寫入設定檔：{e}"
    log(f"名稱改為：{new}")
    NAME = new
    return True, "已改名"


# ───────────────────────── IP 所在國家 ─────────────────────────

def lookup_geo():
    manual = {"cc": C["COUNTRY"].upper(), "city": C.get("CITY", ""), "org": ""} if C.get("COUNTRY") else None
    for url in ("https://ipinfo.io/json", "https://api.country.is/"):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "vps-sentinel-lite",
                                                       "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=8) as r:
                d = json.loads(r.read())
            cc = (d.get("country") or "").upper()
            if len(cc) == 2:
                g = {"cc": cc, "city": d.get("city", ""), "ip": d.get("ip", ""),
                     "org": re.sub(r"^AS\d+\s+", "", d.get("org", ""))}
                if manual:                             # 設定檔手動指定的國家優先，只借用查到的 IP
                    manual["ip"] = g["ip"]
                    return manual
                return g
        except Exception:  # noqa: BLE001
            pass
    return manual


IF_INET6 = os.environ.get("SENTINEL_IF_INET6", "/proc/net/if_inet6")
V6_TARGETS = [("2606:4700:4700::1111", 443), ("2001:4860:4860::8888", 443)]   # Cloudflare、Google 的 IPv6 位址


def ipv6_addr():
    """這台主機對外的 IPv6 位址（沒有就回傳空字串）"""
    found = []
    try:
        with open(IF_INET6) as f:
            for line in f:
                p = line.split()
                if len(p) < 6 or p[3] != "00" or p[5] == "lo":       # 只要「全球」範圍的位址
                    continue
                a = ipaddress.IPv6Address(int(p[0], 16))
                if a.is_private or a.is_link_local:
                    continue
                found.append((int(p[4], 16) & 0x01, str(a)))           # 臨時位址排後面
    except (OSError, ValueError):
        return ""
    return sorted(found)[0][1] if found else ""


def ipv6_ok():
    """實際試著用 IPv6 連到外面"""
    for host, port in V6_TARGETS:
        try:
            with socket.create_connection((host, port), timeout=5):
                return True
        except OSError:
            continue
    return False


def tcp_conns():
    """目前建立中的 TCP 連線數（IPv4＋IPv6）"""
    n = 0
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            with open(f) as fh:
                next(fh, None)
                n += sum(1 for line in fh if line.split(None, 4)[3:4] == ["01"])
        except OSError:
            pass
    return n


# ───────────────────────── 系統更新 ─────────────────────────

UPDATE_UNIT = "vps-sentinel-update"
UPDATE_LOG = "/var/log/vps-sentinel-update.log"
UPDATE_SCRIPT = r"""set -u
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1 LC_ALL=C.UTF-8
echo "=== 開始更新 $(date '+%F %T') ==="
if apt-get update \
   && apt-get -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold upgrade \
   && apt-get -y autoremove; then
  echo "__RESULT__ ok $(date +%s)"
else
  echo "__RESULT__ fail $(date +%s)"
fi"""


def update_supported():
    return bool(shutil.which("apt-get") and shutil.which("systemd-run"))


def update_running():
    _, out = run(["systemctl", "is-active", UPDATE_UNIT], 5)
    return out.strip() in ("active", "activating")


def update_last():
    try:
        with open(UPDATE_LOG, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()[-500:]
    except OSError:
        return None
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].startswith("__RESULT__"):
            parts = lines[i].split()
            try:
                res = {"ok": parts[1] == "ok", "time": float(parts[2])}
            except (IndexError, ValueError):
                return None
            n = None                               # 這次實際裝了幾個更新（找「N upgraded」）
            for line in reversed(lines[:i]):
                if line.startswith("=== 開始更新"):
                    break
                m = re.match(r"(\d+) upgraded", line)
                if m:
                    n = max(n or 0, int(m.group(1)))
            res["n"] = n
            return res
    return None


def start_update():
    if not update_supported():
        return False, "這台主機不支援一鍵更新"
    if update_running():
        return False, "已經在更新中了"
    try:                                       # 記錄檔太大就清掉
        if os.path.getsize(UPDATE_LOG) > 2_000_000:
            open(UPDATE_LOG, "w").close()
    except OSError:
        pass
    run(["systemctl", "reset-failed", UPDATE_UNIT], 5)
    # 交給 systemd 在背景跑：就算哨兵本身被更新重啟，更新也不會中斷
    code, _ = run(["systemd-run", f"--unit={UPDATE_UNIT}", "--collect",
                   f"--property=StandardOutput=append:{UPDATE_LOG}",
                   f"--property=StandardError=append:{UPDATE_LOG}",
                   "/bin/bash", "-c", UPDATE_SCRIPT], 15)
    if code != 0:
        return False, "無法開始更新"
    log("已開始系統更新")
    return True, "已開始"


# ───────────────────────── Oracle 免費主機防回收 ─────────────────────────
# Oracle 的「永久免費」主機連續 7 天太閒（處理器第 95 百分位、網路、A1 的記憶體都低於 20%）就可能被收回。
# 只要處理器那一項超過就不算閒置：每天 4 個整點（前後各多 5 分鐘）把整台的處理器用量補到 25%。
# 補的工作用最低優先（SCHED_IDLE），其他程式要用處理器時會立刻讓出來；本來就夠忙時完全不補。

KEEP_ON = C.get("KEEPALIVE", "on").lower() not in ("off", "0", "no")
KEEP_TARGET = 25                                    # 補到整台 25%（Oracle 的門檻是 20%，留一點餘裕）
KEEP_HOURS = sorted({int(h) % 24 for h in re.findall(r"\d+", C.get("KEEPALIVE_HOURS") or "1,7,13,19")})
KEEP_MARGIN = 5                                     # 整點前後各多補幾分鐘（就算 Oracle 用每小時平均來算也穩）
KEEP_FREE = ("VM.Standard.E2.1.Micro", "VM.Standard.A1.Flex")   # 永久免費的機型
KEEP_LOW = 20                                       # 7 天第 95 百分位低於這個就提醒
KEEP = {"oracle": None, "shape": "", "checked": 0, "days": {}, "proc": None, "base": None}   # days 會存檔
KEEP_LK = threading.Lock()

# 補處理器的小程式（另外開一個程序，才不會卡到哨兵自己）：每秒看整台用量，少多少補多少
KEEP_CHILD = r"""
import hashlib, os, sys, threading, time
try:
    os.sched_setscheduler(0, os.SCHED_IDLE, os.sched_param(0))
except (AttributeError, OSError):
    pass
try:
    os.nice(19)
except OSError:
    pass
target, parent, n = float(sys.argv[1]) / 100, os.getppid(), os.cpu_count() or 1
duty, buf = [0.0], os.urandom(1 << 16)
def burn():
    while True:
        t0 = time.monotonic()
        end = t0 + 0.1 * duty[0]
        while time.monotonic() < end:
            hashlib.sha256(buf).digest()            # 大塊資料的雜湊會放開 GIL，多個執行緒才能分到多核心
        time.sleep(max(0.0, 0.1 - (time.monotonic() - t0)))
def stat():
    v = [int(x) for x in open("/proc/stat").readline().split()[1:9]]
    return sum(v), v[3] + v[4]
for _ in range(n):
    threading.Thread(target=burn, daemon=True).start()
last = stat()
while os.getppid() == parent:
    time.sleep(1)
    cur = stat()
    tot, idle = cur[0] - last[0], cur[1] - last[1]
    last = cur
    if tot > 0:
        duty[0] = min(0.95, max(0.0, duty[0] + 0.6 * (target - (1 - idle / tot))))
"""


def keep_detect():
    """是不是 Oracle 的免費主機：先看主機板上的雲端標記，再問 Oracle 的主機資訊服務是哪種機型"""
    fake = C.get("ORACLE_SHAPE")                    # 測試用：SENTINEL_ORACLE_SHAPE=機型（none＝不是 Oracle）
    if fake:
        return (fake.lower() != "none"), ("" if fake.lower() == "none" else fake)
    if read("/sys/class/dmi/id/chassis_asset_tag").strip() != "OracleCloud.com":
        return False, ""
    shape = ""
    try:
        req = urllib.request.Request("http://169.254.169.254/opc/v2/instance/shape", headers={"Authorization": "Bearer Oracle"})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=3) as r:
            shape = r.read(100).decode("ascii", "replace").strip()
    except (OSError, ValueError):
        pass
    return True, shape


def keep_free():
    """要不要幫忙：Oracle 上的免費機型（問不到機型時也幫，寧可多補一點）"""
    return bool(KEEP["oracle"]) and (not KEEP["shape"] or KEEP["shape"] in KEEP_FREE)


def keep_window(now=None):
    now = now or datetime.now()
    m = now.hour * 60 + now.minute
    for h in KEEP_HOURS:
        d = (m - h * 60) % 1440                     # 從這個整點開始過了幾分鐘（跨午夜也算得對）
        if d < 60 + KEEP_MARGIN or d >= 1440 - KEEP_MARGIN:
            return True
    return False


def keep_until(now=None):
    """這一段補量到幾點結束（時間戳）；不在補量時段回 None"""
    now = now or datetime.now()
    m = now.hour * 60 + now.minute
    for h in KEEP_HOURS:
        d = (m - h * 60) % 1440
        if d < 60 + KEEP_MARGIN or d >= 1440 - KEEP_MARGIN:
            left = (60 + KEEP_MARGIN - d) % 1440        # 整點前那幾分鐘：d 接近 1440，取餘數一樣算得對
            return int((now.replace(second=0, microsecond=0) + timedelta(minutes=left)).timestamp())
    return None


def keep_ticks():
    """補處理器的程序到現在用了多少處理器時間（跟 /proc/stat 一樣的單位）：(程序編號, 累計)"""
    p = KEEP["proc"]
    if not p or p.poll() is not None:
        return None, 0
    f = read(f"/proc/{p.pid}/stat").rsplit(")", 1)[-1].split()
    try:
        return p.pid, int(f[11]) + int(f[12])
    except (IndexError, ValueError):
        return p.pid, 0


def keep_start():
    with KEEP_LK:
        p = KEEP["proc"]
        if p and p.poll() is None:
            return
        try:
            KEEP["proc"] = subprocess.Popen([sys.executable, "-I", "-c", KEEP_CHILD, str(KEEP_TARGET)],
                                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            KEEP["proc"] = None
            log("防回收：無法啟動：", e)


def keep_stop():
    with KEEP_LK:
        p, KEEP["proc"] = KEEP["proc"], None
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()


def keep_record(pct, day=None):
    """記一分鐘的整台處理器用量（每天一張 0–100% 的次數表，只留 8 天）"""
    day = day or date.today().isoformat()
    with KEEP_LK:
        d = KEEP["days"].setdefault(day, [0] * 101)
        d[min(100, max(0, int(pct)))] += 1
        for k in sorted(KEEP["days"])[:-8]:
            del KEEP["days"][k]


def keep_p95():
    """最近 7 天每分鐘處理器用量的第 95 百分位（Oracle 判斷閒置用的那個數字）、有幾天的資料"""
    since = (date.today() - timedelta(days=6)).isoformat()
    with KEEP_LK:
        rows = [v for k, v in KEEP["days"].items() if k >= since]
    cnt = [sum(r[i] for r in rows) for i in range(101)]
    n = sum(cnt)
    if not n:
        return None, 0
    need, acc = n * 0.95, 0
    for i, c in enumerate(cnt):
        acc += c
        if acc >= need:
            return i, round(n / 1440, 1)
    return 100, round(n / 1440, 1)


def keep_info():
    """給網頁看的狀態；不是 Oracle 免費主機就不顯示"""
    if not keep_free():
        return None
    p95, days = keep_p95()
    p = KEEP["proc"]
    return {"on": KEEP_ON, "shape": KEEP["shape"], "p95": p95, "days": days, "target": KEEP_TARGET,
            "now": bool(p and p.poll() is None), "until": keep_until(), "hours": KEEP_HOURS}


def keep_notice():
    """快要被當成閒置時的提醒（2 天以上的資料才判斷，免得剛裝好就誤報）"""
    if not keep_free():
        return ""
    p95, days = keep_p95()
    if p95 is not None and days >= 2 and p95 < KEEP_LOW:
        return "處理器太閒，Oracle 可能會收回這台"
    return ""


def set_keepalive(on):
    global KEEP_ON
    try:
        write_conf({"KEEPALIVE": "on" if on else "off"})
    except OSError as e:
        return False, f"無法寫入設定檔：{e}"
    KEEP_ON = bool(on)
    if not on:
        keep_stop()
    return True, "已開啟防回收" if on else "已關閉防回收"


def keep_loop():
    """每 10 秒看一次要不要補；每分鐘記一筆整台用量（含補的部分，這才是 Oracle 看到的）"""
    last, t_rec = cpu_times(), time.time()
    while True:
        try:
            now = time.time()
            if now - KEEP["checked"] > 86400:       # 每天確認一次是不是 Oracle 免費主機
                KEEP["oracle"], KEEP["shape"] = keep_detect()
                KEEP["checked"] = now
                if KEEP["oracle"]:
                    log(f"防回收：這台是 Oracle（{KEEP['shape'] or '機型不明'}），{'會' if keep_free() else '不用'}幫忙")
            if now - t_rec >= 60:
                cur = cpu_times()
                if keep_free() and cur[0] > last[0]:
                    keep_record(100 * (1 - (cur[1] - last[1]) / (cur[0] - last[0])))
                last, t_rec = cur, now
            if KEEP_ON and keep_free() and keep_window():
                keep_start()
            elif KEEP["proc"]:
                keep_stop()
        except Exception as e:  # noqa: BLE001
            log("防回收出錯：", repr(e))
        time.sleep(10)


# ───────────────────────── 背景收集 ─────────────────────────

SAVE_LOCK = threading.Lock()


def ev_key(t):
    """同一個問題的代號：拿掉會變動的數字（百分比、天數、個數），名稱裡的數字要留著（容器 app-1 和 app-2 是兩件事）"""
    return re.sub(r"^\d+\s*|\s*[（(]?\d+(\.\d+)?\s*%[）)]?$| \d+ 天後", "", t)


class Collector:
    def __init__(self):
        self.lock = threading.Lock()
        self.cpu_pct = 0.0
        self.net = {"rx": 0.0, "tx": 0.0}
        self.containers = None
        self.services = []
        self.updates = None
        self.cpu_high_since = None
        self.started = time.time()
        self.geo = None
        self.hist = deque(maxlen=180)          # 最近 30 分鐘，每 10 秒一筆
        self.conn_hist = deque(maxlen=360)     # 最近 1 小時的連線數，用來判斷「跟平常比」
        self.v6 = {"addr": "", "ok": None, "fails": 0, "seen": False}   # IPv6：位址、能不能連出去
        self.events = deque(maxlen=40)         # 事件紀錄
        self.prev_keys = None
        self.oom = (None, 0)                 # 記憶體不夠被強制關掉的累計次數、那時候的時間（啟動前的不算）
        self.upd_running = False
        self.upd_last = update_last()
        self.h24 = deque(maxlen=288)            # 24 小時，每 5 分鐘一筆
        self.h7d = deque(maxlen=336)            # 7 天，每 30 分鐘一筆
        self._b5 = self._b30 = None
        self.traffic = {"since": time.time(), "days": {}, "last": None}
        self.up = {"days": {}, "last": None}     # 每天每台主機在線幾分鐘：{日期: {代號: [在線, 看了]}}
        self.ssh_since = int(time.time() * 1_000_000)   # 從現在開始看 SSH 登入，不補報以前的
        self.saved_boot = None
        self.jobs = {}                          # 背景工作（查更新、IPv6、連結…）
        self.load()
        if self.saved_boot and self.saved_boot != boot_id():
            self.add_event("warn", "主機重新開機了")
        flag = os.path.join(HERE, ".rolled-back")      # 安裝程式留的：新版起不來，已經換回這一版
        if os.path.isfile(flag):
            try:
                os.remove(flag)
                self.add_event("bad", "哨兵更新失敗，已退回原本的版本")
            except OSError:
                pass

    # ── 存檔 ──
    def state_path(self):
        return os.path.join(DATA_DIR, "state.json")

    def load(self):
        try:
            st = sec_load(self.state_path())
        except (OSError, ValueError):
            return
        now = time.time()
        try:
            pad = lambda x: tuple(x) + (0,) * (len(HK) + 1 - len(x))   # 舊版存的少了磁碟讀寫、負載、連線：補 0
            self.hist.extend(pad(x) for x in st.get("hist", []) if now - x[0] < 1800)
            self.h24.extend(pad(x) for x in st.get("h24", []) if now - x[0] < 86400)
            self.h7d.extend(pad(x) for x in st.get("h7d", []) if now - x[0] < 7 * 86400)
            up = st.get("up") or {}
            if isinstance(up.get("days"), dict):
                self.up = {"days": up["days"], "last": up.get("last")}
            self.events.extend(tuple(x) for x in st.get("events", []))
            tr = st.get("traffic") or {}
            if isinstance(tr.get("days"), dict):
                self.traffic = {"since": tr.get("since", now), "days": tr["days"], "last": tr.get("last")}
            names = {p["name"] for p in PEERS}           # 已經從設定拿掉的主機就不留了
            PEER_SEEN.update({k: float(v) for k, v in (st.get("peer_seen") or {}).items() if k in names})
            PEER_NAME.update({k: str(v)[:40] for k, v in (st.get("peer_name") or {}).items() if k in names and v})
            PEER_GEO.update({k: geo_keep(v) for k, v in (st.get("peer_geo") or {}).items() if k in names and geo_keep(v)})
            TG_SENT.update({k: float(v) for k, v in (st.get("tg_sent") or {}).items() if k == "" or k in names})
            TG_MSGS.extend(list(m) for m in (st.get("tg_msgs") or []) if len(m) == 3)
            TG_QUEUE.extend(list(q) for q in (st.get("tg_queue") or []) if isinstance(q, list) and len(q) == 3)
            self.saved_boot = st.get("boot")
            bk = st.get("backup") or {}
            BK.update({k: bk[k] for k in ("last", "ok_t", "day", "key_t", "names", "tg") if k in bk})
            KEEP["days"].update({k: v for k, v in (st.get("keep") or {}).items() if isinstance(v, list) and len(v) == 101})
            if st.get("prev_keys") is not None:
                self.prev_keys = {("b:" if v[0] == "bad" else "w:") + ev_key(v[1]): tuple(v)   # 舊版存的代號格式不同：重新算
                                  for v in st["prev_keys"].values()}
            log(f"已讀取存檔：歷史 {len(self.hist)}/{len(self.h24)}/{len(self.h7d)} 筆、事件 {len(self.events)} 筆、流量 {len(self.traffic['days'])} 天")
        except (TypeError, ValueError, IndexError, AttributeError) as e:
            log("存檔格式有問題，略過：", e)

    def save(self):
        with SAVE_LOCK:                           # 收集、備份、關機可能同時存檔：一次只存一個
            with self.lock:
                st = {"v": 1, "saved": time.time(), "boot": boot_id(), "hist": list(self.hist), "h24": list(self.h24), "h7d": list(self.h7d),
                      "events": list(self.events), "traffic": self.traffic, "up": self.up,
                      "prev_keys": self.prev_keys, "peer_seen": dict(PEER_SEEN), "peer_name": dict(PEER_NAME), "peer_geo": dict(PEER_GEO),
                      "tg_sent": dict(TG_SENT), "tg_msgs": list(TG_MSGS), "tg_queue": list(TG_QUEUE),
                      "backup": {k: BK[k] for k in ("last", "ok_t", "day", "key_t", "names", "tg")}}
                with KEEP_LK:
                    st["keep"] = {k: list(v) for k, v in KEEP["days"].items()}
                st = json.dumps(st, ensure_ascii=False, separators=(",", ":"))   # 鎖著的時候就轉好，別的執行緒改到一半也不會出錯
            try:
                os.makedirs(DATA_DIR, exist_ok=True)
                sec_write(self.state_path(), st)
            except OSError as e:
                log("存檔失敗：", e)

    # ── 長期歷史：每 5 分鐘、每 30 分鐘各取一次平均 ──
    @staticmethod
    def _avg(t, pts):
        n = len(pts)
        return (int(t), *(round(sum(p[i + 1] for p in pts) / n, HKR[i]) for i in range(len(HK))))

    def roll(self, now):
        b5 = int(now // 300)
        if self._b5 is None:
            self._b5 = b5
        elif b5 != self._b5:
            pts = [h for h in self.hist if self._b5 * 300 <= h[0] < (self._b5 + 1) * 300]
            if pts:
                self.h24.append(self._avg(self._b5 * 300, pts))
            self._b5 = b5
        b30 = int(now // 1800)
        if self._b30 is None:
            self._b30 = b30
        elif b30 != self._b30:
            pts = [h for h in self.h24 if self._b30 * 1800 <= h[0] < (self._b30 + 1) * 1800]
            if pts:
                self.h7d.append(self._avg(self._b30 * 1800, pts))
            self._b30 = b30

    # ── 上線紀錄：每分鐘記一次每台主機在不在線（這台以外的，主要主機問得到才算在線） ──
    def up_tick(self, now):
        day = date.today().isoformat()
        last = self.up.get("last")
        gone = int((now - last) // 60) - 1 if last and 150 < now - last < 86400 * 30 else 0   # 哨兵沒在跑的那段（例如整台關機）：這台算不在線
        rows = [("", True)] + [(p["name"], bool((peer_get(p) or {}).get("online"))) for p in PEERS]
        with self.lock:
            d = self.up["days"].setdefault(day, {})
            for k, on in rows:
                v = d.setdefault(k, [0, 0])
                v[0] += 1 if on else 0
                v[1] += 1 + (gone if k == "" else 0)
                v[1] = min(v[1], 1440)
            for k in sorted(self.up["days"])[:-31]:
                del self.up["days"][k]
            self.up["last"] = now

    def up30(self, key):
        """最近 30 天每天的在線比例（%），沒有紀錄的那天是 None；最後一個是今天"""
        today = date.today()
        with self.lock:
            out = []
            for i in range(29, -1, -1):
                v = self.up["days"].get((today - timedelta(days=i)).isoformat(), {}).get(key)
                out.append(round(v[0] / v[1] * 100, 2) if v and v[1] else None)
        return out

    # ── 流量：依網卡計數器的增加量累加到每天 ──
    def count_traffic(self):
        cur, bid, tr = iface_bytes(), boot_id(), self.traffic
        last = tr.get("last")
        drx = dtx = 0
        if last:
            same_boot = last.get("boot") == bid
            prev = last.get("ifs", {})
            for k, (rx, tx) in cur.items():
                if k in prev:
                    prx, ptx = prev[k]
                    drx += rx - prx if (same_boot and rx >= prx) else rx
                    dtx += tx - ptx if (same_boot and tx >= ptx) else tx
                elif not same_boot:               # 重開機後才出現的網卡：開機以來的量都算
                    drx += rx
                    dtx += tx
        if drx or dtx:
            key = date.today().isoformat()
            with self.lock:
                d = tr["days"].setdefault(key, [0, 0])
                d[0] += drx
                d[1] += dtx
                if len(tr["days"]) > 400:          # 只留一年多
                    for k in sorted(tr["days"])[:-400]:
                        del tr["days"][k]
        tr["last"] = {"boot": bid, "ifs": {k: list(v) for k, v in cur.items()}}

    def traffic_info(self):
        start, end = cycle_bounds()
        today = date.today()
        with self.lock:
            days = dict(self.traffic["days"])
            since = self.traffic.get("since", time.time())

        def total(a, b):
            rx = tx = 0
            d = a
            while d < b:
                v = days.get(d.isoformat())
                if v:
                    rx += v[0]
                    tx += v[1]
                d += timedelta(days=1)
            return rx, tx

        def used(rx, tx):
            return {"both": rx + tx, "out": tx, "in": rx, "max": max(rx, tx)}[TRAFFIC_COUNT]

        rx, tx = total(start, end)
        pstart, _ = cycle_bounds(start - timedelta(days=1))
        prx, ptx = total(pstart, start)
        start_ts = datetime.combine(start, datetime.min.time()).timestamp()
        end_ts = datetime.combine(end, datetime.min.time()).timestamp()
        now = time.time()
        counted_from = max(start_ts, since)
        frac = (now - counted_from) / max(1, end_ts - counted_from)
        u = used(rx, tx)
        projected = u / frac if frac > 0.03 else None
        limit = TRAFFIC_LIMIT_GB * 1024 ** 3
        daily = []
        d = start
        while d <= today and d < end:
            v = days.get(d.isoformat(), [0, 0])
            daily.append({"d": f"{d.month}/{d.day}", "rx": v[0], "tx": v[1]})
            d += timedelta(days=1)
        return {
            "rx": rx, "tx": tx, "used": u, "limit": limit, "count": TRAFFIC_COUNT, "reset_day": TRAFFIC_RESET_DAY,
            "pct": round(u / limit * 100, 1) if limit else None,
            "projected": round(projected) if projected else None,
            "start": start.isoformat(), "end": end.isoformat(), "days_left": (end - today).days,
            "cycle_days": (end - start).days, "daily": daily,
            "prev": used(prx, ptx) if (prx or ptx) else None,
            "partial": since > start_ts, "since": since,
        }

    def history(self, rng):
        with self.lock:
            src = list(self.h24 if rng == "24h" else self.h7d if rng == "7d" else self.hist)
        return hist_dict(src)

    def loop(self):
        last_cpu, last_keep = cpu_times(), keep_ticks()
        last_net, last_t, last_io = net_bytes(), time.time(), (time.time(), *disk_bytes())
        tick, last_err = 0, None
        while True:
            time.sleep(2)
            try:
                now_cpu, now_net, now_t, now_keep = cpu_times(), net_bytes(), time.time(), keep_ticks()
                dt_total = now_cpu[0] - last_cpu[0]
                dt_idle = now_cpu[1] - last_cpu[1]
                busy = cpu_alert_pct(dt_total, dt_idle, now_cpu[2] - last_cpu[2])
                if now_keep[0]:                   # 防回收補的部分不算進畫面上的數字（只是讓 Oracle 看到，不是真的在忙）
                    dt_idle += max(0, now_keep[1] - (last_keep[1] if last_keep[0] == now_keep[0] else 0))
                last_keep = now_keep
                dt = max(now_t - last_t, 0.001)
                with self.lock:
                    if dt_total > 0:
                        self.cpu_pct = round(max(0.0, 100 * (1 - dt_idle / dt_total)), 1)
                    self.net = {"rx": max(0, (now_net[0] - last_net[0]) / dt),
                                "tx": max(0, (now_net[1] - last_net[1]) / dt)}
                    if busy >= ALERT_CPU:                # 畫面照樣是真的數字；通知不算調低優先順序的工作
                        self.cpu_high_since = self.cpu_high_since or now_t
                    else:
                        self.cpu_high_since = None
                last_cpu, last_net, last_t = now_cpu, now_net, now_t
                if tick % 5 == 0:                         # 每 10 秒記一筆歷史、算一次流量
                    m, c, io = meminfo(), tcp_conns(), (time.time(), *disk_bytes())
                    di = max(io[0] - last_io[0], 0.001)
                    rd, wr = max(0, (io[1] - last_io[1]) / di), max(0, (io[2] - last_io[2]) / di)
                    last_io = io
                    with self.lock:
                        self.hist.append((round(now_t), self.cpu_pct, m["pct"],
                                          round(self.net["rx"]), round(self.net["tx"]),
                                          round(rd), round(wr), round(os.getloadavg()[0], 2), c))
                        self.roll(now_t)
                        self.conn_hist.append(c)
                    try:
                        proc_scan(now_keep[0])
                    except Exception as e:  # noqa: BLE001
                        log("讀取程式清單失敗：", e)
                    try:
                        self.count_traffic()
                    except Exception as e:  # noqa: BLE001
                        log("流量計算失敗：", e)
                if tick % 30 == 0 and tick > 0:           # 每 1 分鐘記上線、存檔
                    self.up_tick(now_t)
                    self.save()

                if tick % 15 == 0:        # 每 30 秒：容器與服務；記憶體不夠被系統強制關掉的程式
                    n = oom_count()
                    if n is not None and self.oom[0] is not None and n > self.oom[0]:
                        self.add_event("bad", oom_text(n - self.oom[0], oom_names(self.oom[1] - 5)))
                    if n is not None:
                        self.oom = (n, now_t)
                    c, s = docker_containers(), service_states()
                    with self.lock:
                        self.containers, self.services = c, s
                recheck = False
                if self.upd_running or tick % 15 == 0:    # 更新中每 2 秒看一次，平常 30 秒
                    was, now = self.upd_running, update_running()
                    if was and not now:                   # 剛更新完
                        last = update_last()
                        with self.lock:
                            self.upd_last = last
                        recheck = True
                        ok = bool(last and last["ok"])
                        log("系統更新完成" if ok else "系統更新失敗")
                        self.add_event("ok" if ok else "bad", "系統更新完成" if ok else "系統更新失敗")
                    self.upd_running = now
                if tick % 15 == 0 and tick > 0:
                    self.track_events()
                    self.track_ssh()
                # 下面這些要連網路或跑別的程式，可能要等好幾秒：放到背景做，處理器、網速的數字才不會停住
                if tick % 900 == 0 or recheck:            # 每 30 分鐘：可更新套件數
                    self.bg("apt", self.check_apt)
                if tick % 150 == 3:                       # 每 5 分鐘：IPv6 還能不能用
                    self.bg("v6", self.check_v6)
                if tick % 5400 == 10:                     # 每 3 小時：GitHub 上有沒有新版的哨兵
                    self.bg("self", self_check)
                    self.bg("cloud", cloud_check)
                if all_links() and tick % 30 == 0:        # 每 1 分鐘：常用連結打不打得開
                    self.bg("links", check_links)
                if tick % 1800 == 120:                    # 每 1 小時：有沒有憑證要幫忙續期
                    self.bg("acme", acme_renew_due)
                if tick % 10800 == 0:                     # 每 6 小時：IP 所在國家
                    self.bg("geo", self.check_geo)
                if tick % 30 == 7 and tick > 300 and BACKUP_ON:  # 每 1 分鐘看一下：今天到了備份時間還沒備份就開始（剛啟動先等 10 分鐘，讓其他台也更新好）
                    now = bk_time(time.time())            # 用網頁那邊（你）的時區：主機多半用世界標準時間，不然「清晨 4 點」會變成中午
                    if now.hour >= BACKUP_HOUR and BK["day"] != now.strftime("%Y-%m-%d"):
                        BK["day"] = now.strftime("%Y-%m-%d")
                        self.bg("backup", backup_run)
            except Exception as e:  # noqa: BLE001
                # 某一項出錯不能讓整個收集停掉（不然畫面上的數字會一直停住）；同樣的錯誤只記一次
                if str(e) != last_err:
                    log("收集資料時出錯：", repr(e))
                    last_err = str(e)
                last_cpu, last_net, last_t = cpu_times(), net_bytes(), time.time()
            tick += 1

    def bg(self, name, fn):
        """在背景做一件事；上一次的還沒做完就先不重複做"""
        t = self.jobs.get(name)
        if t and t.is_alive():
            return

        def job():
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                log(f"背景工作 {name} 出錯：", repr(e))
        self.jobs[name] = t = threading.Thread(target=job, daemon=True)
        t.start()

    def check_apt(self):
        u = apt_updates()
        with self.lock:
            self.updates = u

    def check_v6(self):
        a = ipv6_addr()
        ok = ipv6_ok() if a else None
        with self.lock:
            v = self.v6
            v["fails"] = 0 if ok or not a else v["fails"] + 1
            v.update(addr=a, ok=None if not a else (True if ok else (False if v["fails"] >= 2 else v["ok"])))
            v["seen"] = v["seen"] or bool(a)

    def check_geo(self):
        g = lookup_geo()
        if g:
            g["city"] = city_zh(g.get("city") or "", g.get("cc") or "")
            with self.lock:
                self.geo = g

    def add_event(self, kind, text):
        with self.lock:
            self.events.append((round(time.time()), kind, text))

    def track_ssh(self):
        """有人從 SSH 登入就記一筆（同一個帳號、同一個地方連續登入只記一筆，免得洗版）"""
        logins = ssh_logins(self.ssh_since)
        if not logins:
            return
        self.ssh_since = max(t for t, *_ in logins)
        groups = {}
        for _, user, ip, way in logins:
            groups.setdefault((user, ip, way), 0)
            groups[(user, ip, way)] += 1
        for (user, ip, way), n in list(groups.items())[:5]:
            more = f"・{n} 次" if n > 1 else ""
            self.add_event("info", f"{user} 從 {ip} 登入了主機（{way or 'SSH'}{more}）")

    def track_events(self):
        """比較這次和上次的問題，記錄「發生」與「恢復」"""
        snap = self.snapshot()
        cur = {}
        for t in snap["problems"]:
            cur["b:" + ev_key(t)] = ("bad", t)
        for t in snap["notices"]:
            cur["w:" + ev_key(t)] = ("warn", t)
        if self.prev_keys is None:
            self.add_event("info", "哨兵開始監看這台主機")
            for k, (kind, t) in cur.items():
                self.add_event(kind, t)
        else:
            for k, (kind, t) in cur.items():
                if k not in self.prev_keys:
                    self.add_event(kind, t)
            for k, (kind, t) in self.prev_keys.items():
                if k not in cur:
                    self.add_event("ok", f"已恢復：{t}")
        self.prev_keys = cur

    def snapshot(self):
        with self.lock:
            cpu, net = self.cpu_pct, dict(self.net)
            containers, services, updates = self.containers, list(self.services), self.updates
            high_since = self.cpu_high_since
            hist = list(self.hist)
            events = [{"t": e[0], "kind": e[1], "text": e[2]} for e in reversed(self.events)][:20]
            geo, upd = self.geo, {"supported": update_supported(),
                                  "running": self.upd_running, "last": self.upd_last}
        mem = meminfo()
        disks = [d for d in (disk(p) for p in DISKS) if d]
        load = os.getloadavg()
        reboot = os.path.exists("/var/run/reboot-required")

        problems = []
        if high_since and time.time() - high_since >= CPU_MINUTES * 60:
            problems.append(f"處理器持續偏高 {cpu:.0f}%")
        if mem["pct"] >= ALERT_MEM:
            problems.append(f"記憶體 {mem['pct']:.0f}%")
        for d in disks:
            if d["pct"] >= ALERT_DISK:
                problems.append(f"磁碟 {d['path']} 剩下不多（{d['pct']:.0f}%）")
        for c in containers or []:
            if c["state"] in ("exited", "dead", "restarting") and "Exited (0)" not in c["status"]:
                problems.append(f"容器 {c['name']} 停止")
            elif "unhealthy" in c["status"]:
                problems.append(f"容器 {c['name']} 不健康")
        for s in services:
            if s["state"] != "active":
                problems.append(f"服務 {s['name']} 沒在執行")
        for x in links_status():
            if x.get("up") is False:
                problems.append(f"「{x['name']}」打不開")
        cert_soon = []
        for x in all_links():
            c = CERT_STATE.get(x["url"]) or {}
            if c.get("expired") or (c.get("exp") and c["exp"] < time.time()):
                problems.append(f"「{x['name']}」的安全憑證過期了")
            elif c.get("exp") and c["exp"] - time.time() < 14 * 86400:
                cert_soon.append(f"「{x['name']}」的安全憑證 {max(1, int((c['exp'] - time.time()) // 86400))} 天後到期")

        traffic = self.traffic_info()
        notices = []
        if traffic["limit"]:
            if traffic["used"] >= traffic["limit"]:
                problems.append("本月流量已經用完")
            elif traffic["pct"] >= 90:
                notices.append(f"本月流量已用 {traffic['pct']:.0f}%")
            elif (traffic["projected"] and traffic["projected"] > traffic["limit"]
                  and traffic["days_left"] < traffic["cycle_days"] - 3):   # 週期剛開始幾天不預估，免得誤報
                notices.append("本月流量預計會超過上限")
        if reboot:
            notices.append("需要重新開機")
        cloud = cloud_info()
        if cloud_unmounted():
            problems.append("雲端硬碟沒有掛載")
        elif cloud and cloud.get("pct", 0) >= 90:
            notices.append(f"雲端硬碟快滿了（{cloud['pct']:.0f}%）")
        v6 = dict(self.v6)
        if v6["addr"] and v6["ok"] is False:
            notices.append("IPv6 連不出去")
        elif v6["seen"] and not v6["addr"]:
            notices.append("IPv6 位址不見了")
        if updates and updates["security"]:
            notices.append(f"{updates['security']} 個安全更新")
        if BACKUP_ON and BK["ok_t"] and time.time() - BK["ok_t"] > 50 * 3600:
            notices.append(f"{int((time.time() - BK['ok_t']) // 86400)} 天沒有成功備份")
        elif BACKUP_ON and not BK["ok_t"] and BK["last"] and not BK["last"].get("ok"):
            notices.append("備份還沒成功過")
        notices += cert_soon
        sb, sw = ssh_risks()                       # 機器人最常大量猜的就是 SSH 密碼
        problems += sb
        notices += sw
        if keep_notice():
            notices.append(keep_notice())
        problems += ab_problems()                  # 擋廣告 DNS 打開了卻停了

        return {
            "name": NAME, "node": "", "online": True, "rev": REV, "time": time.time(), "links": links_status(), "build": BUILD, "self_has": bool(SELF["has"] or (CLOUD_URL and CLOUDUP["has"])), "upall": upall_active(),
            "os": os_name(), "kernel": os.uname().release,
            "uptime": float(read("/proc/uptime", "0").split()[0] or 0),
            "cores": os.cpu_count() or 1, "cpu": cpu, "load": [round(x, 2) for x in load],
            "ipv6": {"addr": v6["addr"], "ok": v6["ok"]} if v6["addr"] or v6["seen"] else None,
            "cloud": cloud, "keep": keep_info(),
            "conns": tcp_conns(), "conns_avg": round(sum(self.conn_hist) / len(self.conn_hist), 1) if len(self.conn_hist) >= 30 else None, "procs": int((read("/proc/loadavg", "0 0 0 0/0").split()[3:4] or ["0/0"])[0].split("/")[-1] or 0),
            "mem": mem, "disks": disks, "net": net,
            "containers": containers, "services": services,
            "updates": updates, "reboot": reboot, "geo": geo, "update": upd, "events": events, "traffic": traffic, "bk_tz": BACKUP_TZ,
            "hist": hist_dict(hist), "top": list(PROC_TOP["top"]), "cpum": cpu_model(),
            "problems": problems, "notices": notices, "tg_self": pair_load().get("self_t") or 0, "tlsfp": TLS["fp"], "sec": sec_info(), "notes": bool(note_conf().get("pw")), "adblock": ab_brief(), "albums": alb_count(), "albums_pend": alb_pending(), "dl": dl_brief(),
            "tg_off": not (TG_BOT and TG_CHAT) and not watchers(),   # 還沒設定 Telegram：首頁提醒一行
            "level": "bad" if problems else ("warn" if notices else "ok"),
        }


COL = Collector()


# ───────────────────────── 其他 VPS ─────────────────────────

def peer_cloud_revoke():
    """登出裝置後叫其他主機的雲端硬碟通行證也作廢（連不上的就算了：通行證最多 30 天也會過期）"""
    for p in list(PEERS):
        try:
            req = urllib.request.Request(p["url"] + "/api/cloud-revoke", data=b"{}", method="POST",
                                         headers={"X-Token": p["token"], "Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=10).close()
        except Exception as e:  # noqa: BLE001
            log(f"沒通知到「{p.get('name')}」作廢雲端硬碟通行證：", e)


def fetch_peer(p, since=0):
    try:
        q = f"?since={since}" if since else ""     # 已經有的圖表資料不用再傳一次
        req = urllib.request.Request(p["url"] + "/api/status" + q, headers={"X-Token": p["token"], "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=5) as r:
            raw = r.read()
            if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                raw = gzip.decompress(raw)
            data = json.loads(raw)
        tls_upgrade(p, data)                      # 那台有自己的憑證了：改走 https
        data["node"] = p["name"]                  # 代號：用來把指令轉給這台
        data["name"] = data.get("name") or p["name"]   # 顯示：用那台自己的名稱
        PEER_SEEN[p["name"]] = time.time()
        if isinstance(data["name"], str):
            PEER_NAME[p["name"]] = data["name"][:40]
        g = geo_keep(data.get("geo"))
        if g:
            PEER_GEO[p["name"]] = g
            data["geo"] = {**data["geo"], "city": g["city"]}     # 舊版的主機給英文城市名：這裡換成中文
        return data
    except Exception as e:  # noqa: BLE001
        return {"name": PEER_NAME.get(p["name"]) or BK["names"].get(p["name"]) or p["name"], "node": p["name"], "online": False, "level": "bad",
                "problems": ["連不上"], "error": peer_error(e, p["url"]), "last_seen": PEER_SEEN.get(p["name"]),
                "geo": PEER_GEO.get(p["name"]), "peer_url": p["url"]}


def peer_error(e, url):
    """把連線錯誤翻成看得懂的中文"""
    text = str(e)
    if isinstance(e, urllib.error.HTTPError):
        if e.code == 401:
            return "連線密碼不對，請重新配對"
        if e.code == 404:
            return f"這個網址不是哨站（{url}），請確認網址和連接埠"
        return f"對方回應錯誤（代碼 {e.code}）"
    if isinstance(e, ValueError):          # 回傳的不是哨兵的資料
        return f"這個網址不是哨站（{url}），請檢查連接埠，例如 https://網域:9443"
    if "timed out" in text or "timeout" in text.lower():
        return "等太久沒有回應：請確認對方開著，防火牆有開放這個連接埠"
    if "refused" in text:
        return "對方拒絕連線：請確認對方有安裝哨站，或連接埠打錯了"
    if "Name or service not known" in text or "getaddrinfo" in text or "nodename" in text:
        return "找不到這個網域：請確認網址有沒有打錯"
    if "CERTIFICATE" in text.upper() or "SSL" in text.upper():
        return "加密憑證有問題：對方可能還在申請憑證，等幾分鐘再看看"
    if "unreachable" in text.lower() or "No route" in text:
        return "網路不通：請確認對方開著、網址沒打錯"
    return f"連不上（{text[:120]}）"


POOL = ThreadPoolExecutor(max_workers=8)
PEER_POOL = ThreadPoolExecutor(max_workers=16)  # 問其他主機專用，不跟連結檢查搶
PEER_CACHE = {}                                 # (代號, 網址, 鑰匙) → {"t": 問到的時間, "d": 資料, "busy": 問的那一次, "fails": 連續連不上幾次}
PEER_LOCK = threading.Lock()
PEER_FRESH = 2                                  # 資料超過幾秒就在背景重問（網頁照樣先拿現成的）
PEER_WAIT = 10                                  # 連不上的主機最久隔幾秒再問一次


def peer_key(p):
    return (p["name"], p["url"], p["token"])


def hist_last(d):
    """存著的圖表資料最後一筆的時間（沒有就 0）"""
    try:
        return float(d["hist"]["t"][-1])
    except (KeyError, IndexError, TypeError, ValueError):
        return 0


def hist_cut(d, since):
    """只留 since 之後的圖表資料（對方已經有前面的），標上 part"""
    h = d.get("hist") if isinstance(d, dict) else None
    if not since or not isinstance(h, dict) or not isinstance(h.get("t"), list):
        return d
    try:
        i = bisect.bisect_right(h["t"], float(since))
    except (TypeError, ValueError):
        return d
    return {**d, "hist": {**{k: v[i:] for k, v in h.items() if isinstance(v, list)}, "part": True}}


def hist_join(old, new):
    """把新收到的一小段圖表資料接在存著的後面，只留最近 30 分鐘"""
    h = new.get("hist") if isinstance(new, dict) else None
    if not isinstance(h, dict) or not h.get("part"):
        return new                                 # 整段給的（或舊版主機）：直接用
    o = (old or {}).get("hist")
    try:
        keys = [k for k in h if k != "part"]
        last = hist_last(old)
        add = [i for i, t in enumerate(h["t"]) if t > last]
        m = {k: list(o[k]) + [h[k][i] for i in add] for k in keys}
        end = m["t"][-1] if m["t"] else 0
        i = bisect.bisect_left(m["t"], end - 1800)
        return {**new, "hist": {k: v[i:] for k, v in m.items()}}
    except (KeyError, IndexError, TypeError):
        return {**new, "hist": {k: v for k, v in h.items() if k != "part"}}


def peer_pull(p):
    """問一台，把結果存起來（圖表資料只問新的那一段）"""
    k, d = peer_key(p), None
    with PEER_LOCK:
        old = (PEER_CACHE.get(k) or {}).get("d")
    try:
        d = fetch_peer(p, hist_last(old) if old and old.get("online") else 0)
        if d.get("online"):
            d = hist_join(old, d)
        elif old and old.get("hist"):              # 連不上：圖表留著上次的
            d = {**d, "hist": old["hist"]}
        return d
    finally:                                     # 就算出錯也要把「正在問」清掉，下次才會再問
        with PEER_LOCK:
            c = PEER_CACHE.setdefault(k, {})
            c["busy"] = None
            if d is not None:
                c.update(t=time.time(), d=d, fails=0 if d.get("online") else c.get("fails", 0) + 1)


def peer_get(p, fresh=False):
    """先給存著的資料，舊了就在背景重問；連不上的越隔越久才再問。第一次（或 fresh）才等它回來"""
    k = peer_key(p)
    with PEER_LOCK:
        c = PEER_CACHE.get(k) or {}
        fut = c.get("busy")
        if fut is None:
            age = time.time() - c.get("t", 0)
            due = min(PEER_FRESH * 2 ** c.get("fails", 0), PEER_WAIT) if c.get("fails") else PEER_FRESH
            if fresh or "d" not in c or age >= due:
                fut = PEER_POOL.submit(peer_pull, p)
                PEER_CACHE.setdefault(k, {})["busy"] = fut
    if "d" in c and not fresh:
        return c["d"]
    try:
        return fut.result(timeout=8) if fut else c["d"]
    except Exception:  # noqa: BLE001  逾時：先當連不上，背景那次問完會更新
        return c.get("d") or {"name": PEER_NAME.get(p["name"]) or p["name"], "node": p["name"], "online": False, "level": "bad",
                              "problems": ["連不上"], "error": "等太久沒有回應", "last_seen": PEER_SEEN.get(p["name"]),
                              "geo": PEER_GEO.get(p["name"]), "peer_url": p["url"]}


def peer_cache_path():
    return os.path.join(DATA_DIR, "peers-cache.json")


def peer_cache_save():
    """關掉前把其他主機最後的狀態存起來：重新啟動（例如更新完）後網頁一打開就有，不用等每一台回應"""
    with PEER_LOCK:
        out = [{"name": k[0], "url": k[1], "d": c["d"]} for k, c in PEER_CACHE.items() if c.get("d")]
    try:
        sec_dump(peer_cache_path(), out, separators=(",", ":"))
    except OSError as e:
        log("其他主機的狀態存檔失敗：", e)


def peer_cache_load():
    """讀回上次存的狀態（只認現在還在設定裡、網址沒改的），然後在背景馬上重問一次"""
    try:
        saved = {(x["name"], x["url"]): x["d"] for x in sec_load(peer_cache_path()) if isinstance(x, dict) and isinstance(x.get("d"), dict)}
    except (OSError, ValueError, KeyError, TypeError):
        saved = {}
    with PEER_LOCK:
        for p in PEERS:
            d = saved.get((p["name"], p["url"]))
            if d:
                PEER_CACHE.setdefault(peer_key(p), {}).update(t=0, d=d, fails=0)
    all_status()                                   # 舊了的都會在背景重問


def all_status(fresh=False, since=None):
    """這台＋其他主機。網頁每幾秒問一次，不用每次都當場去問每一台：直接拿背景問好的。
    since：網頁已經有的圖表資料到哪裡（{"@self" 或代號: 時間}），只給之後的"""
    if since:
        return [hist_cut(s, since.get(s.get("node") or "@self")) for s in all_status(fresh)]
    peers = list(PEERS)
    with PEER_LOCK:                              # 已經拿掉、改過網址或鑰匙的就不留
        keep = {peer_key(p) for p in peers}
        for k in [k for k in PEER_CACHE if k not in keep]:
            PEER_CACHE.pop(k, None)
    if fresh:
        out = [COL.snapshot()] + list(PEER_POOL.map(lambda p: peer_get(p, True), peers))
    else:
        out = [COL.snapshot()] + [peer_get(p) for p in peers]
    return [{**s, "up30": COL.up30(s.get("node") or "")} if isinstance(s, dict) else s for s in out]


# ───────────────────────── 配對暗號（新增主機）、被監看模式（在 pair.py）─────────────────────────

include("pair.py")


# ───────────────────────── 從網頁重新開機 ─────────────────────────
# 要先拿到傳到 Telegram 的一次性驗證碼（沒設定 Telegram 就改輸入這台的密碼或 PIN 碼），免得被隨手重開

REBOOT_MIN, REBOOT_TRIES = 5, 5                      # 驗證碼幾分鐘內有效、最多輸錯幾次
REBOOT_CMD = os.environ.get("SENTINEL_REBOOT_CMD", "systemctl reboot").split()   # 測試時換成不會真的重開的指令
REBOOT = {"code": "", "t": 0, "tries": 0, "msg": None, "going": False}
REBOOT_LK = threading.Lock()


def reboot_tg():
    """這台能用的 Telegram：自己設定的；被監看的主機用主要主機給的"""
    if TG_BOT and TG_CHAT:
        return TG_BOT, TG_CHAT
    tg = pair_load().get("tg") or {}
    return (tg["bot"], tg["chat"]) if tg.get("bot") and tg.get("chat") else None


def reboot_ask():
    """傳驗證碼到 Telegram。回傳 (成功與否, 結果)"""
    if upall_busy():                                # 重新開機會讓更新斷在一半
        return False, {"ok": False, "message": UPALL_BUSY}
    tg = reboot_tg()
    if not tg:
        return True, {"ok": True, "mode": "pw"}
    with REBOOT_LK:
        if REBOOT["going"]:
            return False, {"ok": False, "message": "已經在重新開機了"}
        if REBOOT["code"] and time.time() - REBOOT["t"] < 30:      # 連按不要一直傳
            return True, {"ok": True, "mode": "tg", "message": "驗證碼剛傳過，請看 Telegram"}
        old, code = REBOOT["msg"], f"{secrets.randbelow(10 ** 6):06d}"
        REBOOT.update(code=code, t=time.time(), tries=0, msg=None)
    if old:
        tg_api(old[0], "deleteMessage", {"chat_id": old[1], "message_id": old[2]})
    text = f"🔐 <b>{html.escape(NAME)}</b>　重新開機驗證碼：<code>{code}</code>（{REBOOT_MIN} 分鐘內有效）"
    d, err = tg_api(tg[0], "sendMessage", {"chat_id": tg[1], "text": text, "parse_mode": "HTML"})
    if err:
        with REBOOT_LK:
            REBOOT.update(code="")
        return False, {"ok": False, "message": f"驗證碼傳不出去：{err}"}
    with REBOOT_LK:
        if REBOOT["code"] == code:
            REBOOT["msg"] = (tg[0], tg[1], d["result"]["message_id"])
    log("重新開機驗證碼已傳到 Telegram")
    return True, {"ok": True, "mode": "tg"}


def reboot_check(given, source=""):
    """回傳 (通過與否, 訊息)"""
    if isinstance(given, dict):                     # PIN 碼（網頁算好的答案）
        return pin_login(given, source) if not reboot_tg() and pin_load() else (False, "驗證碼不對")
    given = str(given or "").strip()
    if not reboot_tg():                             # 沒有 Telegram：用這台的密碼或 PIN 碼
        if given and hmac.compare_digest(given.encode(), TOKEN.encode()):
            return True, ""
        if re.fullmatch(r"[0-9]{4,8}", given) and pin_load():
            return pin_login(given, source)
        return False, "密碼不對"
    with REBOOT_LK:
        if not REBOOT["code"] or time.time() - REBOOT["t"] > REBOOT_MIN * 60:
            REBOOT["code"] = ""
            return False, "驗證碼過期了，請重新傳送"
        if re.fullmatch(r"[0-9]{6}", given) and hmac.compare_digest(given, REBOOT["code"]):
            REBOOT["code"] = ""                     # 用一次就失效
            return True, ""
        REBOOT["tries"] += 1
        if REBOOT["tries"] >= REBOOT_TRIES:
            REBOOT["code"] = ""
            return False, f"輸錯 {REBOOT_TRIES} 次，驗證碼已失效，請重新傳送"
        return False, "驗證碼不對"


def reboot_go(given, source):
    """驗證通過就在幾秒後重新開機（先讓網頁收到回覆）"""
    if upall_busy():
        return False, UPALL_BUSY
    with REBOOT_LK:
        if REBOOT["going"]:
            return False, "已經在重新開機了"
    ok, msg = reboot_check(given, source)
    if not ok:
        return False, msg
    with REBOOT_LK:
        REBOOT["going"] = True
        msg_old, REBOOT["msg"] = REBOOT["msg"], None
    log("從網頁重新開機")
    COL.add_event("info", "從網頁重新開機")
    tg = reboot_tg()

    def later():
        if msg_old:                                 # 用過的驗證碼訊息刪掉
            tg_api(msg_old[0], "deleteMessage", {"chat_id": msg_old[1], "message_id": msg_old[2]})
        if tg:                                      # 等不到一般通知流程就重開了：直接傳
            tg_api(tg[0], "sendMessage", {"chat_id": tg[1], "parse_mode": "HTML",
                                          "text": tg_host_msg(NAME, ["🔄 從網頁重新開機"])})
        time.sleep(2)
        COL.save()
        rc, _ = run(REBOOT_CMD, 30)
        if rc != 0:
            with REBOOT_LK:
                REBOOT["going"] = False
            COL.add_event("bad", "重新開機失敗")
    threading.Thread(target=later, daemon=True).start()
    return True, "正在重新開機"


UNW = {"code": "", "t": 0, "tries": 0, "msg": None}   # 被監看的那頁：取消用的 Telegram 驗證碼（沒設密碼、PIN 碼時用）
UNW_LK = threading.Lock()


def unwatch_ask():
    """傳 8 位數驗證碼到 Telegram（主要主機給的或這台自己的），5 分鐘內有效、錯 3 次失效"""
    tg = reboot_tg()
    if not tg:
        return False, "沒有 Telegram 可以傳"
    with UNW_LK:
        if time.time() - UNW["t"] < 60:                  # 這頁不用登入，不讓人一直傳
            return True, "剛傳過，請看 Telegram"
        old, code = UNW["msg"], f"{secrets.randbelow(10 ** 8):08d}"
        UNW.update(code=code, t=time.time(), tries=0, msg=None)
    if old:
        tg_api(old[0], "deleteMessage", {"chat_id": old[1], "message_id": old[2]})
    text = f"🔐 <b>{html.escape(NAME)}</b>　取消被監看驗證碼：<code>{code}</code>（{REBOOT_MIN} 分鐘內有效）"
    d, err = tg_api(tg[0], "sendMessage", {"chat_id": tg[1], "text": text, "parse_mode": "HTML"})
    if err:
        with UNW_LK:
            UNW.update(code="")
        return False, f"傳不出去：{err}"
    with UNW_LK:
        if UNW["code"] == code:
            UNW["msg"] = (tg[0], tg[1], d["result"]["message_id"])
    return True, "已傳到 Telegram"


def unwatch_code_ok(given):
    with UNW_LK:
        if not UNW["code"] or time.time() - UNW["t"] > REBOOT_MIN * 60 or not re.fullmatch(r"[0-9]{8}", given):
            return False
        if hmac.compare_digest(given, UNW["code"]):
            UNW["code"] = ""
            msg, UNW["msg"] = UNW["msg"], None
        else:
            UNW["tries"] += 1
            if UNW["tries"] >= 3:
                UNW["code"] = ""
            return False
    if msg:
        tg_api(msg[0], "deleteMessage", {"chat_id": msg[1], "message_id": msg[2]})
    return True


def watch_page(names):
    who = html.escape("、".join(names))
    return f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(NAME)}・哨站</title><link rel="icon" href="/icon.svg"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<style>
:root{{color-scheme:light dark;--bg:#f0f4f9;--card:#ffffff;--field:#edf0f5;--line:#dce1e8;--text:#1f1f1f;--sub:#5f6368;--p:#1a73e8;--on-p:#fff;--bad:#b3261e}}
@media (prefers-color-scheme:dark){{:root{{--bg:#131314;--card:#1e1f20;--field:#26282b;--line:#33363b;--text:#e3e3e3;--sub:#8e918f;--p:#a8c7fa;--on-p:#062e6f;--bad:#f2b8b5}}}}
*{{box-sizing:border-box;scrollbar-width:none}}*::-webkit-scrollbar{{display:none}}
body{{margin:0;min-height:100vh;display:grid;place-items:center;padding:16px;background:var(--bg);color:var(--text);
  font:15px/1.6 -apple-system,BlinkMacSystemFont,"PingFang TC","Noto Sans TC","Microsoft JhengHei",sans-serif}}
.c{{width:100%;max-width:360px;padding:32px 24px 24px;border-radius:24px;background:var(--card);border:1px solid var(--line);text-align:center}}
h1{{margin:14px 0 4px;font-size:26px;font-weight:500}}p{{margin:0;color:var(--sub)}}
details{{margin-top:22px}}summary{{cursor:pointer;color:var(--p);font-size:14px;font-weight:500;list-style:none}}
input,button{{width:100%;font:inherit;font-size:16px;border:0;padding:14px 16px;margin-top:10px}}
input{{background:var(--field);color:var(--text);border-radius:16px}}button{{cursor:pointer;font-weight:500;color:var(--on-p);background:var(--p);border-radius:999px}}
.tg{{display:inline-block;margin-top:12px;color:var(--p);font-size:14px;font-weight:500;text-decoration:none}}
.m{{min-height:20px;margin-top:8px;font-size:13.5px;color:var(--bad)}}
.pl{{display:inline-block;margin:12px 10px 0;color:var(--p);font-size:14px;font-weight:500;text-decoration:none}}
.ppad{{display:flex;flex-direction:column;align-items:center;gap:18px;margin-top:16px}}.ppad.ppwait{{opacity:.55;pointer-events:none}}
.ppdots{{display:flex;gap:12px;min-height:12px}}.ppdots i{{width:12px;height:12px;border-radius:50%;background:var(--field)}}.ppdots i.on{{background:var(--p)}}
.ppkeys{{display:grid;grid-template-columns:repeat(3,64px);gap:12px 16px}}
.ppkeys button{{margin:0;padding:0;height:64px;border-radius:50%;background:var(--field);color:var(--text);font-size:22px;font-weight:600;display:grid;place-items:center}}
.ppkeys .ppfn{{background:none}}.ppgo{{margin:0}}.ppgo:disabled{{background:var(--field);color:var(--sub)}}
.ppkeys svg{{width:26px;height:26px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}}
</style></head><body><div class="c"><img src="/icon.svg" width="60" height="60" alt="">
<h1>{html.escape(NAME)}</h1><p>由「{who}」監看中，請到那邊看這台</p>
<details><summary>取消被監看</summary><form><input type="password" placeholder="{"密碼或 Telegram 驗證碼" if reboot_tg() else "這台的密碼"}" autocomplete="current-password" required>
<button>取消被監看</button>{'<a class="tg" href="#">傳驗證碼到 Telegram</a>' if reboot_tg() else ""}{'<a class="pl" href="#">用 PIN 碼</a>' if pin_load() else ""}<div class="m"></div></form><div class="pp"></div></details></div>
<script src="/pin.js"></script>
<script>
const unwatch = async body => {{
  const r = await fetch("/api/pair", {{method:"POST", headers:{{"Content-Type":"application/json"}}, body:JSON.stringify({{action:"unwatch", ...body}})}});
  return r.json().catch(() => ({{}}));
}};
const begin = () => fetch("/api/pin-login", {{method:"POST", headers:{{"Content-Type":"application/json"}}, body:'{{"action":"begin"}}'}}).then(r => r.json());
document.querySelector(".pl")?.addEventListener("click", e => {{   // 用 PIN 碼：打亂的數字鍵盤，PIN 碼不原樣送出
  e.preventDefault();
  const f = document.querySelector("form"), m = f.querySelector(".m"), box = document.querySelector(".pp");
  f.querySelectorAll("input,button,a").forEach(x => {{ x.style.display = "none"; }}); m.textContent = "";
  const pad = pinPad(box, {{ok: async p => {{
    pad.busy(true); m.textContent = "";
    try {{ const d = await unwatch({{pin: await pinProof(p, begin)}}); if (d.ok) return location.reload(); m.textContent = d.message || "沒有成功，請再試一次"; }}
    catch(err) {{ m.textContent = err.message || "連線失敗，請稍後再試"; }}
    pad.busy(false); pad.again();
  }}}});
}});
document.querySelector(".tg")?.addEventListener("click", async e => {{
  e.preventDefault();
  const m = document.querySelector(".m");
  try {{
    const r = await fetch("/api/pair", {{method:"POST", headers:{{"Content-Type":"application/json"}}, body:'{{"action":"unwatch-code"}}'}});
    const d = await r.json().catch(() => ({{}}));
    m.textContent = d.message || "沒有成功，請再試一次"; m.style.color = d.ok ? "var(--sub)" : "";
  }} catch(err) {{ m.textContent = "連線失敗，請稍後再試"; }}
}});
document.querySelector("form").addEventListener("submit", async e => {{
  e.preventDefault();
  const b = e.target.querySelector("button"), m = e.target.querySelector(".m");
  b.disabled = true; m.textContent = ""; m.style.color = "";
  try {{
    const v = e.target.querySelector("input").value.trim();
    const pin = {"true" if pin_load() else "false"} && /^\\d{{4,{7 if reboot_tg() else 8}}}$/.test(v);   // 打的是 PIN 碼：一樣不原樣送出（8 位數是 Telegram 驗證碼）
    const d = await unwatch(pin ? {{pin: await pinProof(v, begin)}} : {{pw: v}});
    if (d.ok) return location.reload();
    m.textContent = d.message || "沒有成功，請再試一次";
  }} catch(err) {{ m.textContent = "連線失敗，請稍後再試"; }}
  b.disabled = false;
}});
</script></body></html>"""


# ───────────────────────── Telegram 通知 ─────────────────────────

TG_BASE = os.environ.get("SENTINEL_TG_API", "https://api.telegram.org/bot")   # 測試時可以換成假的伺服器


def tg_api(token, method, params=None):
    """呼叫 Telegram，失敗時回傳看得懂的中文原因"""
    try:
        data = urllib.parse.urlencode(params).encode() if params else None
        with urllib.request.urlopen(TG_BASE + token + "/" + method, data=data, timeout=10) as r:
            return json.loads(r.read()), None
    except urllib.error.HTTPError as e:
        try:
            desc = json.loads(e.read()).get("description", "")
        except Exception:  # noqa: BLE001
            desc = ""
        if e.code in (401, 404):
            return None, "機器人密碼不對，請重新複製 @BotFather 給你的那一串"
        if e.code == 409:
            return None, "這個機器人被其他程式（例如 n8n）佔用了，請手動填聊天編號，或另建一個機器人"
        if "chat not found" in desc:
            return None, "找不到這個聊天：請先傳一句話給機器人（群組的話要先把機器人加進去）"
        if "blocked" in desc:
            return None, "你把這個機器人封鎖了，請在 Telegram 解除封鎖後再試"
        if "kicked" in desc or "not a member" in desc:
            return None, "機器人不在這個群組裡，請先把它加進群組"
        if e.code == 429 or e.code >= 500:
            return None, "Telegram 暫時沒回應，等一下再試"
        return None, f"Telegram 回應錯誤：{desc or e.code}"
    except Exception:  # noqa: BLE001
        return None, "連不上 Telegram，請確認這台主機能連外網"


def norm_chat(v):
    """聊天編號：全形轉半形、拿掉空白和多餘的字（例如貼成「id: -100123」）"""
    v = str(v or "").translate(str.maketrans("０１２３４５６７８９－−—＠", "0123456789---@")).strip()
    v = re.sub(r"\s+", "", v)
    m = re.search(r"-?\d{3,}", v)
    if m and not re.search(r"\d{5,}:", v) and not v.startswith("@"):
        return m.group(0)
    return v


def tg_chat_name(c):
    if c.get("type") == "private":
        n = " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x)
        return f"{n or '我自己'}（私訊）"
    return f"{c.get('title') or '群組'}（{'頻道' if c.get('type') == 'channel' else '群組'}）"


def telegram(cfg):
    """網頁設定 Telegram 通知：status 查狀態、find 自動尋找聊天、test 測試、save 儲存（都留空就是關閉）"""
    global TG_BOT, TG_CHAT, TG_KEEP
    act = cfg.get("action")
    token = str(cfg.get("token") or "").strip() or TG_BOT
    chat = norm_chat(cfg.get("chat"))
    token = token.replace(" ", "")
    if act == "status":
        # 不去問 Telegram（以前每次都問機器人名字，網頁沒用到，還讓視窗慢好幾秒才打開）
        return True, {"ok": True, "on": bool(TG_BOT and TG_CHAT), "chat": TG_CHAT, "has_token": bool(TG_BOT), "keep": TG_KEEP}
    if act == "save" and not cfg.get("token") and not chat and cfg.get("off"):
        try:
            write_conf({"TG_BOT_TOKEN": "", "TG_CHAT_ID": ""})
        except OSError as e:
            return False, f"無法寫入設定檔：{e}"
        TG_BOT = TG_CHAT = ""
        log("Telegram 通知已關閉")
        return True, "已關閉 Telegram 通知"
    if not re.fullmatch(r"\d{5,}:[\w-]{20,}", token):
        return False, "機器人密碼格式不對，應該長得像 123456789:AAH…"
    me, err = tg_api(token, "getMe")
    if err:
        return False, err
    bot = "@" + me["result"]["username"]
    picked = None
    if act == "find" or not chat:                  # 沒填聊天編號：自動幫忙找
        up, err = tg_api(token, "getUpdates", {"limit": 100})
        if err:
            return False, err
        chats = {}
        for u in up.get("result", []):
            m = u.get("message") or u.get("channel_post") or u.get("my_chat_member") or u.get("edited_message") or {}
            c = m.get("chat")
            if c and "id" in c:
                chats[c["id"]] = {"id": str(c["id"]), "name": tg_chat_name(c)}
        found = list(chats.values())[::-1]
        if not found:
            return False, f"還沒收到訊息：請先在 Telegram 找到 {bot}，傳一句話給它，再按一次「自動尋找」"
        if act == "find":
            return True, {"ok": True, "bot": bot, "chats": found}
        if len(found) > 1:
            return False, "找到不只一個聊天，請先按「自動尋找」，點選要傳去哪裡"
        chat, picked = found[0]["id"], found[0]
    if ":" in chat and re.search(r"\d{5,}:", chat):
        return False, "「要傳到哪裡」貼成機器人密碼了，這格可以留空，按「自動尋找」"
    if not re.fullmatch(r"-?\d{3,}|@\w{4,}", chat):
        return False, "聊天編號是一串數字（群組是 - 開頭）；不確定就留空，按「自動尋找」"
    text = f"✅ 「{NAME}」的通知會傳到這裡" if act == "save" else f"🔔 測試通知（{NAME}）"
    sent, err = tg_api(token, "sendMessage", {"chat_id": chat, "text": text})
    if err:
        return False, err
    if act == "test":
        where = "到「" + picked["name"] + "」" if picked else ""
        return True, {"ok": True, "chat": chat, "message": f"測試通知已送出{where}"}
    try:
        keep = max(0.0, min(47.0, float(cfg.get("keep") or 0)))
        write_conf({"TG_BOT_TOKEN": token, "TG_CHAT_ID": chat, "TG_KEEP_HOURS": f"{keep:g}"})
    except (OSError, ValueError) as e:
        return False, f"無法寫入設定檔：{e}"
    TG_BOT, TG_CHAT, TG_KEEP = token, chat, keep
    if keep:                                       # 這則確認訊息也照保留時間刪掉
        TG_MSGS.append([time.time(), chat, sent["result"]["message_id"]])
    log(f"Telegram 通知已設定：{bot} → {chat}")
    return True, {"ok": True, "chat": chat, "message": f"已開啟，通知會由 {bot} 傳送"}


TG_QLK, TG_FLK = threading.Lock(), threading.Lock()
TG_QUEUE_KEEP = 24 * 3600                       # 超過一天還傳不出去就算了
TG_QUEUE_MAX = 100
TG_LATE = 120                                   # 晚了這麼多秒才送到的，後面註明是幾點的通知
TG_AGAIN = ("連不上 Telegram", "Telegram 暫時沒回應")    # 這些錯誤等一下再補傳；其他（密碼錯、被封鎖）傳幾次都一樣


def tg_via(via):
    if via == "w":
        tg = pair_load().get("tg") or {}
        return tg.get("bot") or "", tg.get("chat") or ""
    return TG_BOT, TG_CHAT


def tg_send(text, via=""):
    """傳通知；網路斷了、Telegram 暫時沒回應就先排隊，之後照順序補傳"""
    bot, chat = tg_via(via)
    if not (bot and chat):
        return
    with TG_QLK:
        TG_QUEUE.append([time.time(), via, text])
        del TG_QUEUE[:-TG_QUEUE_MAX]
    tg_flush()


def tg_flush():
    """把排隊的通知照順序傳出去；還是連不上就停，下一輪（30 秒後）再試"""
    if not TG_FLK.acquire(blocking=False):      # 別人正在傳：它會一路傳到排隊的都清空
        return
    try:
        while True:
            with TG_QLK:
                now = time.time()
                TG_QUEUE[:] = [q for q in TG_QUEUE if now - q[0] < TG_QUEUE_KEEP]
                if not TG_QUEUE:
                    return
                q = TG_QUEUE[0]
            t, via, text = q
            bot, chat = tg_via(via)
            if bot and chat:
                if now - t > TG_LATE:
                    text += f"\n<i>（{bk_time(t):%m/%d %H:%M} 的通知）</i>"
                d, err = tg_api(bot, "sendMessage", {"chat_id": chat, "text": text, "parse_mode": "HTML"})
                if err and err.startswith(TG_AGAIN):
                    log("Telegram 傳送失敗，等一下再傳：", err)
                    return
                if err:
                    log("Telegram 傳送失敗：", err)
                elif TG_KEEP and via == "" and ((d or {}).get("result") or {}).get("message_id"):
                    TG_MSGS.append([time.time(), chat, d["result"]["message_id"]])
            with TG_QLK:
                if TG_QUEUE and TG_QUEUE[0] is q:
                    TG_QUEUE.pop(0)
    finally:
        TG_FLK.release()


def tg_cleanup():
    """把超過保留時間的通知刪掉（Telegram 規定只能刪 48 小時內的，太舊的就放棄）"""
    if not TG_MSGS or not TG_BOT:
        return
    now = time.time()
    for m in list(TG_MSGS):
        if TG_KEEP and now - m[0] < TG_KEEP * 3600:
            continue
        if not TG_KEEP:                            # 改成「不刪除」：之前排隊要刪的也不刪了
            TG_MSGS.remove(m)
            continue
        if now - m[0] < 48 * 3600:
            tg_api(TG_BOT, "deleteMessage", {"chat_id": m[1], "message_id": m[2]})
        TG_MSGS.remove(m)


def ev_line(e):
    """事件 → 一句通順的通知；不需要通知的回傳空字串"""
    k, t = e.get("kind"), str(e.get("text") or "")
    if t in ("哨兵開始監看這台主機", "開始系統更新"):     # 自己按的更新不用再通知「開始」，等結果就好
        return ""
    if t == "系統更新完成":
        return "✅ 系統更新完成"
    if t == "系統更新失敗":
        return "❌ 系統更新失敗"
    if t.startswith("已恢復："):
        return f"✅ 已解決：{t[4:]}"
    if "自動續期" in t:
        return ("✅ " if k == "ok" else "❌ ") + t
    if t == "主機重新開機了":
        return "🔄 主機重新開機了"
    if t == "從網頁重新開機":                       # 重開前已經直接傳了，不用再傳一次
        return ""
    if t.startswith("哨兵更新") and "失敗" in t:
        return "❌ " + t
    if t.startswith(("更新沒成功：", "更新沒全部成功：")):   # 網頁按的更新：全部有結果才一則
        return "❌ " + t
    if t.startswith("更新好了："):
        return "✅ " + t
    if t == "重新開機失敗":
        return "❌ 重新開機失敗"
    if t.startswith("下載失敗："):
        return "❌ " + t
    if t.startswith("下載好了："):
        return "✅ " + t
    if t.startswith("相簿上傳："):
        return "📥 " + t[5:]                           # 朋友在分享的相簿放了照片
    if t.startswith("相簿請求："):
        return "📲 " + t[5:]                           # 名額滿了，有裝置請你放行
    if t.startswith("相簿亂試："):
        return "🚫 " + t[5:]                           # 有人一直試不存在的相簿網址、被擋住
    if t.startswith("相簿截圖："):
        return "🔒 " + t[5:]                           # 朋友按了截圖鍵、手機被鎖住
    if t.startswith("安全檢查："):
        return "🔐 " + t[5:]                           # 安全設定變差了
    if k == "info" and "登入了主機" in t:
        return "🔑 " + t
    if k == "info" and ("配對" in t or "監看" in t):
        return "🔗 " + t                               # 主機之間的連線有變動
    if k == "info" and ("密碼" in t or "手機金鑰" in t or "PIN" in t):
        return "🔐 " + t                               # 登入方式有變動：換密碼、手機金鑰、PIN 碼
    return {"bad": "🔴 ", "warn": "🟠 ", "ok": "✅ "}.get(k, "ℹ️ ") + t


def tg_flag(geo):
    """主機所在國家的國旗（🇯🇵），放在通知的主機名稱前面；不知道就空白"""
    cc = str((geo or {}).get("cc") or "").upper() if isinstance(geo, dict) else ""
    return "".join(chr(0x1F1E6 + ord(c) - 65) for c in cc) + " " if len(cc) == 2 and cc.isalpha() and cc.isascii() else ""


def tg_host_msg(name, lines, geo=None):
    """同一台主機的通知合成一則：只有一件事就一行，多件事就主機名稱當標題；主機名稱前面放國旗"""
    name = tg_flag(geo) + html.escape(name)
    lines = [html.escape(x) for x in dict.fromkeys(lines)]          # 同樣的內容只留一次
    if len(lines) == 1:
        icon, _, rest = lines[0].partition(" ")
        return f"{icon} <b>{name}</b>　{rest}"
    return f"<b>{name}</b>\n" + "\n".join(lines)


def alert_loop():
    """每 30 秒看一次所有主機的「事件紀錄」，有新事件就傳到 Telegram（跟網頁上的事件紀錄一致）"""
    time.sleep(20)                     # 等第一輪資料收集完
    offline_count, down, seen_ev = {}, set(), {}
    while True:
        try:
            pair_expire()
            peer_forget_retry()
            if watchers():                     # 被監看：事件由主要主機轉發，這邊只注意主要主機有沒有失聯
                watch_check()
                TG_SENT.clear()                         # 取消被監看後從那一刻開始通知，不補發被監看期間的事件
            elif TG_BOT and TG_CHAT:
                for s in all_status(fresh=True):
                    key, name = s.get("node") or "", s.get("name") or "主機"
                    if not s.get("online"):
                        offline_count[key] = offline_count.get(key, 0) + 1
                        if offline_count[key] == 6 and key not in down:     # 連續約 3 分鐘連不上才通知
                            down.add(key)
                            tg_send(f"🔌 {tg_flag(s.get('geo'))}<b>{html.escape(name)}</b>　連不上了\n{html.escape(s.get('error') or '')}".strip())
                        continue
                    offline_count[key] = 0
                    if key in down:
                        down.discard(key)
                        tg_send(f"✅ {tg_flag(s.get('geo'))}<b>{html.escape(name)}</b>　恢復連線了")
                    evs = sorted((e for e in s.get("events") or [] if isinstance(e, dict) and isinstance(e.get("t"), (int, float))),
                                 key=lambda e: e["t"])          # 格式不對的事件跳過，不要害全部通知停擺
                    if not evs:
                        continue
                    last = TG_SENT.get(key)
                    if last is None:                   # 第一次看到這台：從現在開始通知，不補發以前的
                        TG_SENT[key] = evs[-1]["t"]
                        seen_ev[key] = {(e["t"], e.get("text")) for e in evs}
                        continue
                    done = seen_ev.get(key)
                    if done is None:                   # 剛重新啟動：已經通知過的（時間不晚於上次那筆）不要再發
                        done = seen_ev[key] = {(e["t"], e.get("text")) for e in evs if e["t"] <= last}
                    own = s.get("tg_self") or 0        # 這台失聯時，那台自己通知到這裡了
                    new = [e for e in evs if e["t"] >= last and e["t"] > own and (e["t"], e.get("text")) not in done]
                    lines = [x for x in (ev_line(e) for e in new) if x]
                    if lines:
                        tg_send(tg_host_msg(name, lines[-10:], s.get("geo")))
                    done.update((e["t"], e.get("text")) for e in new)
                    if len(done) > 200:
                        seen_ev[key] = {(e["t"], e.get("text")) for e in evs}
                    TG_SENT[key] = evs[-1]["t"]
            else:
                TG_SENT.clear()                         # 關閉期間不累積，重新開啟時從那一刻開始通知
            if PEERS:
                peer_beats()
            tg_flush()
            tg_cleanup()
        except Exception as e:  # noqa: BLE001
            log("通知檢查失敗：", e)
        time.sleep(30)


# ───────────────────────── 遠端下載、影片網站下載（在 download.py）─────────────────────────

include("download.py")


# ───────────────────────── 每日備份、網頁還原（在 backup.py）─────────────────────────

include("backup.py")


# ───────────────────────── 網頁伺服器 ─────────────────────────

# App 圖示（蘋果風格：圓角方形、藍色漸層、白色盾牌，勾勾用挖空呈現）
ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">\n<defs>\n<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5b9bff"/><stop offset="1" stop-color="#2f4fe0"/></linearGradient>\n<linearGradient id="hl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".22"/><stop offset=".45" stop-color="#fff" stop-opacity="0"/></linearGradient>\n<linearGradient id="sh" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity=".86"/></linearGradient>\n<mask id="m"><rect width="512" height="512" fill="#fff"/><path d="M204 258l36 36 72-76" fill="none" stroke="#000" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"/></mask>\n<filter id="d" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="10" stdDeviation="14" flood-color="#001040" flood-opacity=".28"/></filter>\n</defs><rect width="512" height="512" rx="115" fill="url(#bg)"/><rect width="512" height="512" rx="115" fill="url(#hl)"/><path d="M256 108 371 150c9 3 15 12 15 22v72c0 84-52 140-122 168-5 2-11 2-16 0-70-28-122-84-122-168v-72c0-10 6-19 15-22Z" fill="url(#sh)" mask="url(#m)" filter="url(#d)" transform="translate(256 262) scale(.88) translate(-256 -258)"/></svg>'
# iPhone 加到主畫面用的圖示（PNG，正方形，iPhone 會自己切圓角）
ICON_PNG_180 = base64.b64decode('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')
ICON_PNG_512 = base64.b64decode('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')

MANIFEST = json.dumps({
    "name": "哨站", "short_name": "哨站", "start_url": "/", "display": "standalone",
    "background_color": "#121317", "theme_color": "#121317",
    "icons": [{"src": "/icon.svg?v=2", "sizes": "any", "type": "image/svg+xml"},
              {"src": "/icon-512.png?v=2", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
              {"src": "/apple-touch-icon.png?v=2", "sizes": "180x180", "type": "image/png"}],
}, ensure_ascii=False)


# ───────────────────────── 機場起降（在 fly.py） ─────────────────────────

try:                                            # 機場起降載入失敗（檔案壞了、少了）：監控、備份這些照常，只有機場起降不能用
    include("fly.py")
    FLY_OK = True
except Exception as e:  # noqa: BLE001
    FLY_OK = False
    log(f"機場起降載入失敗（{type(e).__name__}：{str(e)[:120]}），其他功能照常")
FLY_MAX = 48                                    # 機場起降同時最多處理幾個連線：看的人再多，也留位置給監控
FLY_BUSY = {"n": 0, "lock": threading.Lock()}
FLY_API = ("/api/fly", "/api/flights", "/api/opensky")


def fly_enter():
    """要處理一個機場起降的連線：滿了就回 False"""
    with FLY_BUSY["lock"]:
        if FLY_BUSY["n"] >= FLY_MAX:
            return False
        FLY_BUSY["n"] += 1
        return True


def fly_leave():
    with FLY_BUSY["lock"]:
        FLY_BUSY["n"] -= 1


HTML_CSP = {}


def html_csp(data):
    """網頁只能跑自己的程式：網頁裡寫好的那幾段（照內容算指紋）和這台給的檔案，別的一律不跑。
    萬一別台主機名稱、航班資料裡夾帶程式碼，瀏覽器也不會執行"""
    key = hashlib.sha256(data).digest()
    if key not in HTML_CSP:
        hs = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(m).digest()).decode() + "'"
                      for m in re.findall(rb"<script>(.*?)</script>", data, re.S))
        if len(HTML_CSP) > 8:
            HTML_CSP.clear()
        HTML_CSP[key] = ("; default-src 'self'; script-src 'self' " + hs + "; style-src 'self' 'unsafe-inline'"
                         "; img-src 'self' data: blob: https:; connect-src 'self' https://api.open-meteo.com https://api.bigdatacloud.net"
                         "; font-src 'self' data:; object-src 'none'; base-uri 'none'")
    return HTML_CSP[key]


GZ_TYPES = {"application/json", "text/html", "text/javascript", "application/javascript", "text/css", "image/svg+xml", "application/manifest+json", "application/octet-stream"}   # octet-stream：雷達的地形高度（98 KB → 26 KB）
GZ_KEEP = {}                                     # 網頁、機場程式這類固定內容：壓過一次就留著（指紋 → 壓好的）


def gz_of(data, tag=None):
    """壓縮；固定內容（有指紋的）只壓一次"""
    if tag and tag in GZ_KEEP:
        return GZ_KEEP[tag]
    z = gzip.compress(data, 6 if tag else 4, mtime=0)
    if tag:
        if len(GZ_KEEP) > 8:
            GZ_KEEP.clear()
        GZ_KEEP[tag] = z
    return z


# ───────────────────────── 安全檢查、SSH 上鎖、錯太多次封鎖（在 guard.py）─────────────────────────

include("guard.py")
include("notes.py")
include("photo.py")
include("album.py")
include("adblock.py")


MAX_CONN = max(16, int(os.environ.get("SENTINEL_MAX_CONN") or 200))   # 同時最多處理幾個連線（測試可以調小）

# ── 沒有網域的主機：自己簽一張憑證走 https（只用 TLS 1.3）──
# 瀏覽器第一次會說「不安全」（憑證不是公開機構發的），按繼續後一樣全程加密；主機之間只認這張憑證的指紋（TLS_PINS）。
# 同一個連接埠 http、https 都收：從外面用 http 打開網頁會被轉到 https；/api/ 照舊收 http，舊版主機才連得上。
TLS_DIR = os.path.join(DATA_DIR, "tls")
TLS = {"ctx": None, "fp": ""}
TLS_PIN_FILE = os.path.join(DATA_DIR, "tls-pins.json")


def tls_self_on():
    if (os.environ.get("SENTINEL_TLS") or C.get("TLS") or "").lower() == "off" or C.get("DOMAIN"):
        return False
    try:
        if ipaddress.ip_address(BIND).is_loopback:     # 只讓本機連（前面有 Caddy）
            return False
    except ValueError:
        if BIND in ("localhost",):
            return False
    return bool(shutil.which("openssl"))


def tls_self_load():
    """產生（或讀回）自己簽的憑證：P-384 金鑰、10 年；失敗就照舊只用 http"""
    if not tls_self_on():
        return
    cert, key = os.path.join(TLS_DIR, "cert.pem"), os.path.join(TLS_DIR, "key.pem")
    try:
        if not (os.path.isfile(cert) and os.path.isfile(key)):
            os.makedirs(TLS_DIR, mode=0o700, exist_ok=True)
            r = subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-384", "-nodes",
                                "-keyout", key + ".tmp", "-out", cert + ".tmp", "-days", "3650", "-sha384", "-subj", "/CN=vps-sentinel"],
                               capture_output=True, timeout=60)
            if r.returncode != 0:
                raise OSError(r.stderr.decode(errors="replace")[:200])
            os.chmod(key + ".tmp", 0o600)
            os.replace(key + ".tmp", key)
            os.replace(cert + ".tmp", cert)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.load_cert_chain(cert, key)
        with open(cert, encoding="ascii") as f:
            TLS["fp"] = hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest()
        TLS["ctx"] = ctx
    except (OSError, ssl.SSLError, ValueError, subprocess.SubprocessError) as e:
        log("自己簽的憑證做不出來，照舊用 http：", e)


def tls_pins_load():
    try:
        d = sec_load(TLS_PIN_FILE)
        TLS_PINS.update({str(k): str(v) for k, v in d.items() if re.fullmatch(r"[0-9a-f]{64}", str(v))})
    except (OSError, ValueError, AttributeError):
        pass


def tls_pin_set(url, fp):
    """記下某台主機的憑證指紋（配對暗號裡帶的，或那台用 http 回報的）"""
    if not re.fullmatch(r"[0-9a-f]{64}", str(fp or "")):
        return
    TLS_PINS[pin_key(url)] = fp
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        sec_dump(TLS_PIN_FILE, dict(TLS_PINS))
    except OSError as e:
        log("憑證指紋存不起來：", e)


def tls_upgrade(p, data):
    """其他主機還用 http 連、那台已經有自己的憑證：記下指紋、換成 https（之後只認這張）"""
    fp = data.get("tlsfp") if isinstance(data, dict) else None
    if not fp or not p["url"].startswith("http://"):
        return
    new = "https://" + p["url"][7:]
    tls_pin_set(new, fp)
    with PEER_LOCK:
        p["url"] = new
    try:
        write_conf({"PEERS": peers_conf()})
        log(f"「{p['name']}」改用加密連線")
    except OSError as e:
        log("設定檔寫不進去：", e)


class Server(ThreadingHTTPServer):
    """每個連線一個處理，但有上限：被大量亂連時多的直接斷掉，記憶體不會一直漲"""
    daemon_threads = True

    def __init__(self, *a, **k):
        self.slots = threading.BoundedSemaphore(MAX_CONN)
        super().__init__(*a, **k)

    def process_request(self, request, client_address):
        if not self.slots.acquire(timeout=2):    # 滿了：等一下下，還是滿就不接
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def finish_request(self, request, client_address):
        """第一個位元組是 0x16 就是加密連線（TLS），其他照舊當 http"""
        ctx = TLS["ctx"]
        if ctx:
            try:
                request.settimeout(15)
                first = request.recv(1, socket.MSG_PEEK)
            except OSError:
                return
            if first == b"\x16":
                try:
                    tls = ctx.wrap_socket(request, server_side=True)
                except (OSError, ssl.SSLError):
                    return
                try:
                    self.RequestHandlerClass(tls, client_address, self)
                except (OSError, ssl.SSLError):         # 對方握手完就斷掉（例如指紋對不上）：不用記錯誤
                    pass
                finally:
                    try:
                        tls.close()
                    except OSError:
                        pass
                return
        self.RequestHandlerClass(request, client_address, self)


class Handler(BaseHTTPRequestHandler):
    server_version = "VPSSentinelLite"
    timeout = 120                               # 連上來卻一直不送資料的連線，2 分鐘後自動斷掉，不會越積越多把哨兵拖垮

    def log_message(self, *a):
        pass

    def parse_request(self):
        """沒網域、用自己簽的憑證時：從外面用 http 打開網頁，轉到 https（主機之間的 /api/ 照舊收，舊版才連得上）"""
        if not super().parse_request():
            return False
        if TLS["ctx"] and not isinstance(self.connection, ssl.SSLSocket) and not self.path.startswith("/api/"):
            try:
                local = ipaddress.ip_address(self.client_address[0]).is_loopback
            except ValueError:
                local = False
            host = (self.headers.get("Host") or "").strip()
            dom = (C.get("DOMAIN") or "").strip().lower()
            host_ok = re.fullmatch(r"[A-Za-z0-9.\-]+(:\d+)?|\[[0-9A-Fa-f:.]+\](:\d+)?", host)
            if dom and host_ok and pk_rp(host) != dom:
                host_ok = None
            safe_path = self.path if self.path.startswith("/") and not self.path.startswith("//") else "/"
            if not local and host_ok:
                self.send_response(301)
                self.send_header("Location", f"https://{host}{safe_path}")
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                return False
        return True

    def https(self):
        if isinstance(self.connection, ssl.SSLSocket):
            return True
        if self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            return (self.headers.get("X-Forwarded-Proto") or "").lower() == "https"
        return False

    def read_body(self, limit):
        """安全讀取請求內文：拒絕負值、非數字或超過上限的 Content-Length，避免讀爆記憶體或 keep-alive 錯位"""
        raw = (self.headers.get("Content-Length") or "0").strip()
        if not re.fullmatch(r"\d+", raw):
            self.close_connection = True
            return None
        n = int(raw)
        if n > limit:
            self.close_connection = True
            return None
        try:
            return self.rfile.read(n) if n else b""
        except OSError:
            self.close_connection = True
            return None

    def send(self, code, body, ctype="application/json; charset=utf-8", cache=False, csp="", etag=False, extra=()):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        if not csp and ctype.startswith("text/html") and code == 200:
            csp = html_csp(data)
        tag = None
        if etag:                                  # 網頁：瀏覽器先問一聲「有沒有改」，沒改就用它存的那份，不用重新下載
            tag = page_tag(data)
            have = {re.sub(r'-(?:gzip|br|zstd)$', "", re.sub(r'^W/|"', "", t.strip())) for t in (self.headers.get("If-None-Match") or "").split(",")}
            if code == 200 and tag in have:
                code, data = 304, b""
        zipped = False
        if len(data) > 1024 and ctype.split(";")[0] in GZ_TYPES and "gzip" in (self.headers.get("Accept-Encoding") or "").lower():
            data, zipped = gz_of(data, tag), True        # 壓縮後大約剩 1/3～1/10（沒經過 Caddy 的主機、主機之間互傳都用得到）
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if zipped:
            self.send_header("Content-Encoding", "gzip")
        if ctype.split(";")[0] in GZ_TYPES:
            self.send_header("Vary", "Accept-Encoding")
        if code != 304:
            self.send_header("Content-Length", str(len(data)))
        if tag:
            self.send_header("ETag", f'W/"{tag}"')
        self.send_header("Cache-Control", f"max-age={86400 if cache is True else cache}" if cache else "no-cache" if tag else "no-store")   # cache：True＝一天，數字＝幾秒
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")              # 不讓別的網站把哨兵嵌進去騙你點按鈕
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'" + csp)
        self.send_header("Referrer-Policy", "no-referrer")       # 點外部連結時不帶出哨兵的網址
        if isinstance(self.connection, ssl.SSLSocket):
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        if data:
            self.wfile.write(data)

    def client_ip(self):
        """連進來的人在哪裡（經過本機的 Caddy 時看它轉來的；IPv6 同一段 /64 當成同一個人）"""
        ip = self.client_address[0]
        if ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            ip = ((self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()) or ip
        try:
            a = ipaddress.ip_address(ip)
            return str(ipaddress.ip_network(f"{a}/64", strict=False)) if a.version == 6 else str(a)
        except ValueError:
            return ip[:64]

    def restore_code_ok(self):
        return rsw_code_ok(self.headers.get("X-Restore-Code", ""), self.client_ip())

    def restore_denied(self, msg):
        left = rsw_locked(self.client_ip())
        time.sleep(1)
        if left:
            msg = f"輸錯太多次，請 {left // 60 + 1} 分鐘後再試"
        return self.send(401, json.dumps({"active": bool(rsw_state()), "ok": False, "error": msg, "message": msg}, ensure_ascii=False))

    sess = None                                       # 這次是哪一台裝置登入的（用自己的登入鑰匙時）
    peer = None                                       # 這次是哪一台配對主機連進來的（用 vsk_ 鑰匙時）

    def sess_cookie_tok(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "vs_sess" and v.startswith("vss_"):
                return v
        return ""

    def sess_cookie(self, tok, keep=True):
        secure = "; Secure" if self.https() else ""
        age = f"; Max-Age={SESS_DAYS * 86400}" if keep else ""
        return ("Set-Cookie", f"vs_sess={tok}; Path=/; HttpOnly; SameSite=Strict{secure}{age}")

    def sess_clear_cookie(self):
        secure = "; Secure" if self.https() else ""
        return ("Set-Cookie", f"vs_sess=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict{secure}")

    def authed(self):
        given = self.headers.get("X-Token", "")
        self.sess = None                             # 同一條連線上一次的不能沿用
        self.peer = None
        if given and given != "cookie":
            if given.startswith("vss_"):
                self.sess = sess_find(given)
                return bool(self.sess)
            if hmac.compare_digest(given.encode(), TOKEN.encode()):
                return True
            self.peer = pair_key_find(given)
            return bool(self.peer)
        ctok = self.sess_cookie_tok()
        if ctok:
            if self.command not in ("GET", "HEAD"):
                sfs = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
                if given != "cookie" and self.headers.get("X-Requested-With") != "1" and sfs != "same-origin":
                    return False
                orig = (self.headers.get("Origin") or "").strip()
                host = (self.headers.get("Host") or "").strip().lower()
                if orig and host and urllib.parse.urlsplit(orig).netloc.lower() != host:
                    return False
            self.sess = sess_find(ctok)
            return bool(self.sess)
        return False

    def recheck(self):
        """這台裝置 5 分鐘內確認過就放行；不然看 X-Recheck（base64 的 JSON），沒有或不對就回 403 要網頁先問"""
        sid, now = self.sess.get("id", ""), time.time()
        if RECHECK.get(sid, 0) > now:
            return True
        raw = self.headers.get("X-Recheck", "")
        msg = "要先確認是你"
        if raw:
            try:
                a = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
            except (ValueError, TypeError):
                a = None
            ok, msg = recheck_ok(a, self.headers.get("Host") or "", self.client_ip())
            if ok:
                for k in [k for k, v in RECHECK.items() if v < now]:
                    del RECHECK[k]
                RECHECK[sid] = now + RECHECK_SECS
                return True
            time.sleep(1)
        self.send(403, json.dumps({"ok": False, "message": msg or "驗證失敗", "recheck": True}, ensure_ascii=False))
        return False

    def sess_give(self, d, how):
        """登入成功：發一把這台裝置自己的鑰匙"""
        tok = sess_new(d.get("dev") or "", d.get("keep", True), how, d.get("os"))
        if how in ("密碼", "手機金鑰"):
            with PIN_LK:
                PIN_ATTEMPTS.pop(self.client_ip(), None)
        return tok

    # ── /cloud/ 開頭：整個轉給本機的雲端硬碟（沒有網域時，雲端硬碟就跟哨兵用同一個連接埠） ──
    HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade"}

    def is_cloud(self):
        p = urllib.parse.urlsplit(self.path).path
        return bool(CLOUD_URL) and (p == "/cloud" or p.startswith("/cloud/") or p == "/cloud-sso")

    def cloud_authed(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "vs_cloud" and cloud_cookie_ok(v):
                return True
        return False

    def cloud_cookie(self):
        secure = "; Secure" if self.https() else ""
        return f"vs_cloud={cloud_cookie_value(time.time() + CLOUD_HOURS * 3600)}; Path=/; HttpOnly; SameSite=Lax{secure}"   # 關掉瀏覽器就失效

    def proxy_cloud(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path == "/cloud-sso":                     # 從哨兵點進來：一次性登入票（表單送的，不在網址上）換一張 30 天的通行證
            ok = False
            if self.command == "POST":
                raw = self.read_body(4096)
                t = urllib.parse.parse_qs(raw.decode("utf-8", "replace")).get("t", [""])[0] if raw is not None else ""
                ok = cloud_ticket_use(t)
            go = ok or self.cloud_authed()             # 票用過了，但已經有通行證：一樣直接進去
            self.send_response(303)
            if ok:
                self.send_header("Set-Cookie", self.cloud_cookie())
            self.send_header("Location", "/cloud/" if go else "/?go=cloud")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        raw_p = urllib.parse.unquote(u.path)
        norm_p = posixpath.normpath(raw_p)
        if (".." in raw_p.split("/") or "//" in u.path or "\\" in raw_p
                or re.search(r"%2[ef]|%5c", u.path, re.I)
                or not (norm_p == "/cloud" or norm_p.startswith("/cloud/"))):
            self.close_connection = True
            return self.send(400, '{"error":"路徑不合法"}')
        if u.path.endswith("/") and not norm_p.endswith("/"):
            norm_p += "/"
        authed = self.cloud_authed()
        public = norm_p.startswith(("/cloud/public/", "/cloud/static/", "/cloud/health"))
        if not authed and not public and self.command == "GET" and "text/html" in (self.headers.get("Accept") or ""):
            self.send_response(302)                     # 還沒登入哨兵：先到哨兵登入，登入後自動回來
            self.send_header("Location", "/?go=cloud")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.close_connection = True
        if not authed and not public and self.command not in ("GET", "HEAD", "OPTIONS"):
            return self.send(401, '{"error":"請先登入"}')    # 還沒登入就想上傳、修改：內容不收，直接擋掉
        if norm_p != "/cloud/health" and cloud_unmounted():
            if self.command == "GET" and "text/html" in (self.headers.get("Accept") or ""):
                return self.send(
                    503,
                    "<meta charset=utf-8><p style='font:16px/1.6 sans-serif;padding:24px'>"
                    "雲端硬碟空間目前沒有掛載（你的檔案還在加密空間檔裡，不是不見了），正在自動恢復，等兩分鐘再打開。<br>"
                    "一直沒好的話，在主機上執行：<b>sudo systemctl start vps-cloud-unlock.service srv-cloud.mount &amp;&amp; sudo docker restart vps-cloud</b></p>",
                    "text/html; charset=utf-8",
                )
            return self.send(503, json.dumps({"ok": False, "error": "雲端硬碟空間沒有掛載"}, ensure_ascii=False))
        length = self.headers.get("Content-Length")
        if length is not None and not re.fullmatch(r"\d+", length.strip()):
            return self.send(400, '{"error":"請求大小不合法"}')
        spool = None
        try:
            conn = http.client.HTTPConnection("127.0.0.1", CLOUD_PORT, timeout=3600)
            conn.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
            for k, v in self.headers.items():
                if k.lower() not in self.HOP and k.lower() not in ("content-length", CLOUD_USER_HEADER.lower(),
                                                                   "x-forwarded-for", "x-forwarded-proto"):
                    conn.putheader(k, v)
            conn.putheader("X-Forwarded-For", self.client_ip())
            conn.putheader("X-Forwarded-Proto", "https" if self.https() else "http")
            if authed:
                conn.putheader(CLOUD_USER_HEADER, CLOUD_OWNER)
            if length is None and "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
                spool = tempfile.SpooledTemporaryFile(max_size=8 << 20)   # 分段上傳：先收齊（大的放暫存檔）再轉
                tot = 0
                while True:
                    tok = self.rfile.readline(64).split(b";")[0].strip()
                    if not re.fullmatch(rb"[0-9a-fA-F]{1,16}", tok):
                        raise OSError("分段格式不對")
                    n = int(tok, 16)
                    if n == 0:
                        for _ in range(32):
                            if not self.rfile.readline(1024).strip():
                                break
                        break
                    tot += n
                    if tot > (2 << 30):
                        raise OSError("檔案太大")
                    while n > 0:                       # 一次最多讀 1 MB，對方說一段很大也不會一口氣吃掉記憶體
                        buf = self.rfile.read(min(n, 1 << 20))
                        if not buf:
                            raise OSError("傳到一半斷掉了")
                        spool.write(buf)
                        n -= len(buf)
                    self.rfile.readline(4)
                length = str(spool.tell())
                spool.seek(0)
            if length is not None:
                conn.putheader("Content-Length", length.strip())
            conn.endheaders()
            src = spool or self.rfile
            if length is not None:                     # 上傳的檔案邊收邊轉，不會整個放進記憶體
                left = int(length)
                while left > 0:
                    buf = src.read(min(left, 1 << 20))
                    if not buf:
                        break
                    conn.send(buf)
                    left -= len(buf)
            r = conn.getresponse()
        except Exception:  # noqa: BLE001
            return self.send(502, "<meta charset=utf-8><p style='font:16px sans-serif;padding:24px'>雲端硬碟目前打不開，正在自動恢復，等兩分鐘再試；一直沒好就在主機上執行 <b>bash cloud.sh 檢查</b></p>",
                             "text/html; charset=utf-8")
        finally:
            if spool is not None:
                spool.close()
        self.send_response(r.status, r.reason)
        for k, v in r.getheaders():
            if k.lower() not in self.HOP:
                self.send_header(k, v)
        if re.match(r"/cloud/(?:public/)?(?:api|raw)/", norm_p):   # 雲端硬碟裡的檔案（可能是網路上下載來的網頁）直接打開時不能跑程式，不然讀得到哨兵的登入
            self.send_header("Content-Security-Policy", "sandbox")
            self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            while True:
                buf = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
                if not buf:
                    break
                self.wfile.write(buf)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            conn.close()

    def is_notes(self):
        return note_is(urllib.parse.urlsplit(self.path).path)

    def is_agh(self):
        return ab_is(urllib.parse.urlsplit(self.path).path)

    def do_PUT(self):
        if self.is_notes():
            return note_dav(self)
        if self.is_agh():
            return ab_proxy(self)
        return self.proxy_cloud() if self.is_cloud() else self.send(404, '{"error":"找不到"}')
    do_PATCH = do_DELETE = do_OPTIONS = do_PROPFIND = do_PROPPATCH = do_MKCOL = do_COPY = do_MOVE = do_LOCK = do_UNLOCK = do_PUT

    def jbody(self, body):
        try:
            d = json.loads(body or b"{}")
        except (ValueError, RecursionError):
            d = {}
        return d if isinstance(d, dict) else {}

    def passkey(self, body):
        """登記、列出、刪除手機金鑰（已登入才能用）"""
        d = self.jbody(body)
        act = d.get("action")
        if act == "begin":
            ok, out = pk_register_begin(self.headers.get("Host"))
            return self.send(200 if ok else 400, json.dumps({"ok": ok, **out}, ensure_ascii=False))
        if act == "finish":
            ok, msg = pk_register_finish(d, self.headers.get("Host") or "")
        elif act == "delete":
            ok, msg = pk_delete(str(d.get("id") or ""))
        else:
            return self.send(200, json.dumps({"ok": True, "keys": pk_list(), "max": PASSKEY_MAX}, ensure_ascii=False))
        return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg, "keys": pk_list()}, ensure_ascii=False))

    def agh_open(self, body):
        d = self.jbody(body)
        ok, msg = recheck_ok(d, self.headers.get("Host") or "", self.client_ip())
        if not ok:
            time.sleep(1)
            return self.send(401, json.dumps({"ok": False, "message": msg or "驗證失敗"}, ensure_ascii=False))
        node = str(d.get("node") or "")
        if not node:
            if not ab_conf().get("on") or not ab_base():
                return self.send(404, json.dumps({"ok": False, "message": "這台還沒打開 AdGuard Home"}, ensure_ascii=False))
            return self.send(200, json.dumps(ab_ticket()))
        peer = next((p for p in PEERS if p["name"] == node), None)
        if not peer:
            return self.send(404, json.dumps({"ok": False, "message": "找不到這台主機"}, ensure_ascii=False))
        try:
            req = urllib.request.Request(peer["url"] + "/api/adguard-ticket", data=b"{}", method="POST",
                                         headers={"X-Token": peer["token"], "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                t = json.loads(r.read())
            return self.send(200, json.dumps({"ok": True, "ticket": str(t["ticket"]), "login": str(t["login"])}))
        except urllib.error.HTTPError as e:
            msg = f"「{node}」要先更新哨站" if e.code == 404 else "那台主機不給登入票"
        except Exception as e:  # noqa: BLE001
            msg = peer_error(e, peer["url"])
        return self.send(502, json.dumps({"ok": False, "message": msg}, ensure_ascii=False))

    def cloud_open(self, body):
        d = self.jbody(body)
        ok, msg = recheck_ok(d, self.headers.get("Host") or "", self.client_ip())
        if not ok:
            time.sleep(1)
            return self.send(401, json.dumps({"ok": False, "message": msg or "驗證失敗"}, ensure_ascii=False))
        node = str(d.get("node") or "")
        if not node:
            if not CLOUD_URL:
                return self.send(404, json.dumps({"ok": False, "message": "這台沒有雲端硬碟"}, ensure_ascii=False))
            return self.send(200, json.dumps({"ok": True, "ticket": cloud_ticket(), "login": cloud_sso_url()}))
        peer = next((p for p in PEERS if p["name"] == node), None)
        if not peer:
            return self.send(404, json.dumps({"ok": False, "message": "找不到這台主機"}, ensure_ascii=False))
        try:
            req = urllib.request.Request(peer["url"] + "/api/cloud-ticket", data=b"{}", method="POST",
                                         headers={"X-Token": peer["token"], "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                t = json.loads(r.read())
            return self.send(200, json.dumps({"ok": True, "ticket": str(t["ticket"]), "login": str(t["login"])}))
        except urllib.error.HTTPError as e:
            msg = f"「{node}」要先更新哨站" if e.code == 404 else "那台主機不給登入票"
        except Exception as e:  # noqa: BLE001
            msg = peer_error(e, peer["url"])
        return self.send(502, json.dumps({"ok": False, "message": msg}, ensure_ascii=False))

    def passkey_login(self, body):
        d = self.jbody(body)
        act = d.get("action")
        if act == "has":                             # 登入頁問：有沒有登記過手機金鑰、有沒有設定 PIN 碼（沒有就不顯示）
            rp = pk_rp(self.headers.get("Host"))
            return self.send(200, json.dumps({"has": any(k.get("rp") == rp for k in pk_load()), "pin": bool(pin_load()), "temp": pin_temp()}))
        if act == "begin":
            return self.send(200, json.dumps({"challenge": pk_challenge("webauthn.get"), "rp": pk_rp(self.headers.get("Host"))}))
        ok, res = pk_login_finish(d, self.headers.get("Host") or "")
        if not ok:
            time.sleep(1)
            return self.send(401, json.dumps({"ok": False, "message": res}, ensure_ascii=False))
        log(f"用手機金鑰「{res}」登入")
        tok = self.sess_give(d, "手機金鑰")
        return self.send(200, json.dumps({"ok": True, "token": tok}), extra=[self.sess_cookie(tok, d.get("keep", True))])

    def do_HEAD(self):
        if self.is_notes():
            return note_dav(self)
        if self.is_agh():
            return ab_proxy(self)
        if self.is_cloud():
            return self.proxy_cloud()
        if urllib.parse.urlsplit(self.path).path.startswith("/a/"):
            return self.send(405, b"", extra=[("Allow", "GET, POST")])
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        if self.is_notes():
            return note_dav(self)
        if self.is_agh():
            return ab_proxy(self)
        if not self.must_pin():
            self.fly_gate(self.route_get)

    def do_POST(self):
        if self.is_notes():
            return note_dav(self)
        if self.is_agh():
            return ab_proxy(self)
        if not self.must_pin():
            self.fly_gate(self.route_post)

    PIN_FREE = ("/api/pin", "/api/pin-login", "/api/login", "/api/passkey-login", "/api/sessions", "/api/session-cookie")

    def must_pin(self):
        """還在用臨時 PIN 碼：登入的裝置只能先換 PIN 碼（或登出），其他 API 一律回 403 mustpin"""
        path = urllib.parse.urlsplit(self.path).path
        tok = self.headers.get("X-Token", "")
        if tok in ("", "cookie"):
            tok = self.sess_cookie_tok()
        if not path.startswith("/api/") or path in self.PIN_FREE or not tok.startswith("vss_") or not pin_temp() or not sess_find(tok):
            return False
        self.close_connection = True               # 沒讀的資料不要留在連線上
        self.send(403, json.dumps({"mustpin": True, "message": "要先換掉臨時 PIN 碼"}, ensure_ascii=False))
        return True

    def fly_gate(self, run):
        """機場起降的連線另外算：載入失敗或同時太多就先不處理，不會拖到監控"""
        if self.is_cloud() or not urllib.parse.urlsplit(self.path).path.startswith(FLY_API):
            return run()
        if not FLY_OK:
            return self.send(503, json.dumps({"ok": False, "error": "機場起降暫時不能用"}, ensure_ascii=False))
        if not fly_enter():
            return self.send(503, json.dumps({"ok": False, "error": "看的人太多，等一下再試"}, ensure_ascii=False))
        try:
            run()
        finally:
            fly_leave()

    def route_get(self):
        if self.is_cloud():
            return self.proxy_cloud()
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith("/a/") and alb_http(self, "GET"):   # 相簿分享連結（不用登入，靠連結上的代碼和密碼）
            return None
        if path == "/fly" or re.fullmatch(r"/s/[A-Za-z0-9]{8}", path):   # 機場起降分享連結：只給網頁，資料要靠連結上的代碼
            return self.send(200, share_page(), "text/html; charset=utf-8", etag=True)
        if path == "/":
            rs = rsw_state()
            busy = rs and (rs.get("stage") == "wait" or rs.get("stage") == "running" and time.time() - rs.get("start_t", 0) < 7200)
            w = [] if busy else watchers()        # 等著網頁還原、還原中：照樣給完整網頁
            return self.send(200, watch_page(w) if w else page(), "text/html; charset=utf-8", etag=True)
        if path == "/pin.js":                      # PIN 碼鍵盤（被監看那頁用；首頁已經塞在網頁裡）
            return self.send(200, _read_bytes("web/pin.js"), "text/javascript; charset=utf-8", etag=True)
        if path == "/fly.js":                      # 機場起降的畫面程式（公開的程式碼，不用登入；分享連結也要用）
            return self.send(200, fly_js(), "text/javascript; charset=utf-8", cache=True, etag=True)
        if path == "/manifest.webmanifest":
            return self.send(200, MANIFEST, "application/manifest+json", cache=True)
        if path == "/apple-touch-icon.png":
            return self.send(200, ICON_PNG_180, "image/png", cache=True)
        if path == "/icon-512.png":
            return self.send(200, ICON_PNG_512, "image/png", cache=True)
        if path in ("/icon.svg", "/favicon.ico"):
            return self.send(200, ICON, "image/svg+xml", cache=True)
        if path == "/font.woff2":                  # 英數字型（公開的，不用登入）
            return self.send(200, FONT["b"], "font/woff2", cache=30 * 86400) if FONT["b"] else self.send(404, '{"error":"找不到"}')
        if path == "/dns.mobileconfig":            # iPhone 描述檔：網頁先拿一次性代碼（10 分鐘、用一次就失效）
            b = ab_profile_get(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("k", [""])[0])
            return self.send(200, b, "application/x-apple-aspen-config") if b else self.send(404, '{"error":"連結過期了，回網頁再按一次"}')
        m = re.fullmatch(r"/flag/([a-z]{2})\.png", path)
        if m:                                      # 國旗（公開的，不用登入）
            b = flag_img(m[1])
            return self.send(200, b, "image/png", cache=30 * 86400) if b else self.send(404, '{"error":"找不到"}')
        if path == "/api/history":
            if not self.authed():
                time.sleep(1)
                return self.send(401, '{"error":"密碼錯誤"}')
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            rng, node = q.get("range", ["24h"])[0], q.get("node", [""])[0]
            if node:
                peer = next((p for p in PEERS if p["name"] == node), None)
                if not peer:
                    return self.send(404, '{"error":"找不到這台主機"}')
                try:
                    req = urllib.request.Request(peer["url"] + "/api/history?range=" + urllib.parse.quote(rng),
                                                 headers={"X-Token": peer["token"]})
                    with urllib.request.urlopen(req, timeout=8) as r:
                        return self.send(200, r.read())
                except urllib.error.HTTPError as e:
                    return self.send(e.code, '{"error":"那台主機還沒更新到新版"}' if e.code == 404 else e.read())
                except Exception as e:  # noqa: BLE001
                    return self.send(502, json.dumps({"error": peer_error(e, peer["url"])}, ensure_ascii=False))
            return self.send(200, json.dumps(COL.history(rng)))
        if path in ("/api/backup", "/api/backup-file"):
            return self.backup_get(path)
        if path == "/api/album-thumb":                  # 其他主機的相簿縮圖：由這台代抓，免得被瀏覽器 CSP 或自簽憑證擋掉
            if not self.authed():
                time.sleep(1)
                return self.send(401, '{"error":"密碼錯誤"}')
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            node = q.get("node", [""])[0]
            code = q.get("code", [""])[0]
            pid = q.get("i", [""])[0]
            kind = q.get("k", ["s"])[0]
            v = q.get("v", [""])[0]
            own = q.get("own", [""])[0]
            if (kind not in ("s", "l") or not re.fullmatch(r"[A-Za-z0-9]{10}", code)
                    or not re.fullmatch(r"[0-9a-f]{12}", pid) or not re.fullmatch(r"[A-Za-z0-9._-]{0,32}", v)
                    or not re.fullmatch(r"[0-9a-f]{0,64}", own)):
                return self.send(400, '{"error":"參數不對"}')
            peer = next((p for p in PEERS if p["name"] == node), None)
            if not peer:
                return self.send(404, '{"error":"找不到這台主機"}')
            qs = urllib.parse.urlencode([(k, val) for k, val in (("v", v), ("own", own)) if val])
            url = f"{peer['url'].rstrip('/')}/a/{code}/i/{pid}/{kind}" + (f"?{qs}" if qs else "")
            try:
                req = urllib.request.Request(url, headers={"X-Token": peer["token"]})
                with urllib.request.urlopen(req, timeout=15) as r:
                    ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                    if not ct.startswith("image/"):
                        return self.send(502, '{"error":"不是圖片"}')
                    data = r.read((8 << 20) + 1)
                    if len(data) > (8 << 20):
                        return self.send(502, '{"error":"圖片太大"}')
                    return self.send(200, data, ct, cache=False)
            except urllib.error.HTTPError as e:
                return self.send(e.code, '{"error":"抓不到縮圖"}')
            except Exception as e:  # noqa: BLE001
                return self.send(502, json.dumps({"error": peer_error(e, peer["url"])}, ensure_ascii=False))
        if path == "/api/restore":                      # 網頁還原：沒有代碼只回答「有沒有在等待還原」
            if self.authed() or self.restore_code_ok():
                return self.send(200, json.dumps({"ok": True, **rsw_status()}, ensure_ascii=False))
            if self.headers.get("X-Restore-Code"):
                return self.restore_denied("代碼不對")
            return self.send(200, json.dumps({"active": bool(rsw_state())}))
        if path == "/api/backup-dl":                    # 新主機還原：不用登入，靠連結上的簽章
            f = bk_link_file(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query))
            if not f:
                time.sleep(1)
                return self.send(403, '{"error":"還原連結過期或不對"}')
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(os.path.getsize(f)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with open(f, "rb") as fh:
                shutil.copyfileobj(fh, self.wfile, 1 << 20)
            return
        if path.startswith(("/api/fly", "/api/flights")) and watchers():   # 被監看的主機不提供機場起降（主要主機自己抓）
            return self.send(404, '{"error":"找不到"}')
        if path == "/api/fly-terrain":                # 地形高度（公開資料，不用登入）
            ter = fly_ter()
            return self.send(200, ter[1], "application/octet-stream", cache=True) if ter else self.send(404, '{"error":"找不到"}')
        if path == "/api/fly-logo":                   # 標誌圖：只給固定清單裡的，不用登入（分享連結也看得到）
            key = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("k", [""])[0][:3].upper()
            r = fly_logo(key) if re.fullmatch(r"[A-Z0-9]{2,3}|@[A-Z]{2}", key) else None
            if not r:
                return self.send(404, '{"error":"找不到"}')
            return self.send(200, r[0], r[1], cache=True, csp="; default-src 'none'; style-src 'unsafe-inline'; sandbox")   # 官網的 SVG 不能跑程式
        if path == "/api/flights":
            sh = None if self.authed() else share_ok(self.headers.get("X-Share"))
            if not (sh or self.authed()):
                time.sleep(1)
                return self.send(401, '{"error":"密碼錯誤"}')
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, keep_blank_values=True)
            if sh and sh["ap"]:                       # 只分享一個機場：不管網址有沒有帶 ap，其他機場一律換成這個
                q["ap"] = [sh["ap"]]
                for k in ("geo", "trk"):
                    if k in q:
                        q[k] = [sh["ap"]]
            return self.send(200, json.dumps(fly_api(q), ensure_ascii=False))
        if path in ("/api/status", "/api/all"):
            if not self.authed():
                time.sleep(1)
                return self.send(401, '{"error":"密碼錯誤"}')
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if path == "/api/status":
                data = hist_cut(COL.snapshot(), (q.get("since") or [""])[0][:20])
            else:
                try:
                    since = json.loads((q.get("since") or ["{}"])[0][:20000])
                    since = {str(k): float(v) for k, v in since.items()} if isinstance(since, dict) else None
                except (ValueError, TypeError, AttributeError):
                    since = None
                data = all_status(since=since)
            return self.send(200, json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        self.send(404, '{"error":"找不到"}')

    def backup_get(self, path):
        """備份狀態、下載最新的備份（node=其他主機：轉給那台）"""
        if not self.authed():
            time.sleep(1)
            return self.send(401, '{"error":"密碼錯誤"}')
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        node = q.get("node", [""])[0]
        if node:
            peer = next((p for p in PEERS if p["name"] == node), None)
            if not peer:
                return self.send(404, '{"error":"找不到這台主機"}')
            try:
                req = urllib.request.Request(peer["url"] + path + "?fresh=1", headers={"X-Token": peer["token"]})
                r = urllib.request.urlopen(req, timeout=600 if path == "/api/backup-file" else 15)
            except urllib.error.HTTPError as e:
                return self.send(e.code, '{"error":"那台主機還沒更新到新版"}' if e.code == 404 else e.read())
            except Exception as e:  # noqa: BLE001
                return self.send(502, json.dumps({"error": peer_error(e, peer["url"])}, ensure_ascii=False))
            with r:
                if path == "/api/backup":
                    return self.send(200, r.read())
                self.send_response(200)
                for h in ("Content-Type", "Content-Length", "Content-Disposition", "X-Backup-Name", "X-Backup-Host", "X-Backup-TG"):
                    if r.headers.get(h):
                        self.send_header(h, r.headers[h])
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                shutil.copyfileobj(r, self.wfile, 1 << 20)
            return
        if path == "/api/backup":
            return self.send(200, json.dumps(backup_status(), ensure_ascii=False))
        try:
            f, _ = bk_latest(20 * 3600)           # 太舊就先打包一份新的
        except Exception as e:  # noqa: BLE001
            return self.send(500, json.dumps({"error": f"打包失敗：{e}"}, ensure_ascii=False))
        name = os.path.basename(f)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(os.path.getsize(f)))
        self.send_header("Content-Disposition", f"attachment; filename=\"backup.vsbk\"; filename*=UTF-8''{urllib.parse.quote(name)}")
        self.send_header("X-Backup-Name", urllib.parse.quote(name))
        self.send_header("X-Backup-Host", urllib.parse.quote(NAME))         # 這台在網頁上顯示的名稱，拿走的那台用它當資料夾名稱
        self.send_header("X-Backup-TG", "1" if TG_BOT and TG_CHAT else "0")   # 這台自己會傳到 Telegram，拿走的那台就不用再幫忙傳
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        with open(f, "rb") as fh:
            shutil.copyfileobj(fh, self.wfile, 1 << 20)

    def route_post(self):
        if self.is_cloud():
            return self.proxy_cloud()
        u = urllib.parse.urlsplit(self.path)
        if u.path.startswith("/a/") and alb_http(self, "POST"):   # 相簿分享：朋友輸入密碼
            return None
        if u.path not in ("/api/update", "/api/rename", "/api/traffic", "/api/telegram", "/api/links", "/api/self", "/api/cloud-open", "/api/cloud-ticket", "/api/cloud-revoke", "/api/peer",
                          "/api/token", "/api/passkey", "/api/passkey-login", "/api/pin", "/api/pin-login", "/api/login", "/api/sessions", "/api/session-cookie", "/api/backup", "/api/backup-store",
                          "/api/restore-upload", "/api/restore-run", "/api/pair", "/api/pair-admin", "/api/reboot", "/api/keepalive", "/api/download", "/api/fly-share", "/api/fly-claim", "/api/opensky", "/api/sec", "/api/notes", "/api/adblock", "/api/adblock-profile", "/api/adguard-open", "/api/adguard-ticket", "/api/ab-probe", "/api/album"):
            return self.send(404, '{"error":"找不到"}')
        if u.path in ("/api/restore-upload", "/api/restore-run"):   # 網頁還原：要有安裝時給的代碼（或已經登入）
            if not (self.authed() or self.restore_code_ok()):
                return self.restore_denied("代碼不對，請看安裝完成時終端機上顯示的還原代碼")
            if u.path == "/api/restore-upload":
                raw_len = (self.headers.get("Content-Length") or "0").strip()
                length = int(raw_len) if re.fullmatch(r"\d+", raw_len) else -1
                ok, msg = (False, "大小不對") if length < 0 else rsw_store(self.rfile, length)
                if not ok:
                    self.close_connection = True       # 沒讀完的內容不要留在連線裡
            else:
                raw = self.read_body(4096)
                if raw is None:
                    return self.send(400, '{"ok":false,"message":"請求大小不合法"}')
                ok, msg = rsw_start(self.jbody(raw).get("pw"))
            return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
        if u.path.startswith("/api/fly") and watchers():   # 被監看的主機不提供機場起降
            return self.send(404, '{"error":"找不到"}')
        if u.path == "/api/fly-claim":               # 朋友打開分享連結（不用登入）
            raw = self.read_body(4096)
            if raw is None:
                return self.send(400, '{"ok":false,"error":"請求大小不合法"}')
            b = self.jbody(raw)
            dev, left, ap = share_claim(b.get("code"), b.get("dev"))
            if not dev:
                time.sleep(1)
                return self.send(403, json.dumps({"ok": False, "error": left}, ensure_ascii=False))
            return self.send(200, json.dumps({"ok": True, "dev": dev, "left": left, "ap": ap}))
        if u.path == "/api/fly-share":               # 做新的分享連結（op=list 看清單、op=del 收回）
            if not self.authed():
                time.sleep(1)
                return self.send(401, '{"error":"密碼錯誤"}')
            raw = self.read_body(4096)
            if raw is None:
                return self.send(400, '{"ok":false,"error":"請求大小不合法"}')
            b = self.jbody(raw) if raw else {}
            if b.get("op") == "list":
                return self.send(200, json.dumps({"ok": True, "list": share_list()}, ensure_ascii=False))
            if b.get("op") == "del":
                return self.send(200, json.dumps({"ok": share_del(b.get("id")), "list": share_list()}, ensure_ascii=False))
            code, secs = share_new(b.get("secs"), b.get("devs", 1), b.get("ap"), b.get("name"))
            return self.send(200, json.dumps({"ok": True, "code": code, "secs": secs}))
        if u.path == "/api/backup-store":            # 其他主機傳來的備份（檔案很大，邊收邊存，不先讀進記憶體）
            if not self.authed():
                time.sleep(1)
                return self.send(401, '{"error":"密碼錯誤"}')
            q = urllib.parse.parse_qs(u.query)
            raw_len = (self.headers.get("Content-Length") or "0").strip()
            length = int(raw_len) if re.fullmatch(r"\d+", raw_len) else -1
            if self.peer:                            # 配對鑰匙連進來：來源資料夾強制綁定配對紀錄中的主機名稱，不得用 was 搬移他台目錄
                owner = (self.peer.get("name") or "其他主機")[:40]
                aliases = ()
            else:
                owner = (q.get("from") or ["其他主機"])[0][:40]
                was = (q.get("was") or [""])[0][:40]
                aliases = (was,) if was else ()
            ok, msg, _ = ((False, "大小不對", None) if length < 0 else
                          bk_store(owner, (q.get("file") or [""])[0], self.rfile, length, aliases=aliases))
            if not ok:
                self.close_connection = True       # 沒收完的資料不要留在連線上
            return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
        limit = (16384 if u.path.startswith("/api/passkey") or u.path in ("/api/cloud-open", "/api/adguard-open")
                 else 131072 if u.path == "/api/album"
                 else 400000 if u.path == "/api/download" else 4096)
        body = self.read_body(limit)
        if body is None:
            return self.send(400, '{"ok":false,"error":"請求大小不合法"}')
        if u.path == "/api/passkey-login":           # 還沒登入：用手機金鑰換到存取密碼
            return self.passkey_login(body)
        if u.path == "/api/pin-login":               # 還沒登入：用 PIN 碼換到這台裝置自己的登入鑰匙
            d = self.jbody(body)
            if d.get("action") == "begin":
                return self.send(200, json.dumps(pin_begin()))
            ok, msg = pin_login(d.get("pin"), self.client_ip())
            if not ok:
                time.sleep(1)
                return self.send(401, json.dumps({"ok": False, "message": msg}, ensure_ascii=False))
            log("用 PIN 碼登入")
            tok = self.sess_give(d, "PIN 碼")
            return self.send(200, json.dumps({"ok": True, "token": tok}), extra=[self.sess_cookie(tok, d.get("keep", True))])
        if u.path == "/api/login":                   # 還沒登入：用存取密碼換到這台裝置自己的登入鑰匙（舊版存著密碼的也從這裡換）
            d = self.jbody(body)
            pw = str(d.get("pw") or "")
            if not (pw and hmac.compare_digest(pw.encode(), TOKEN.encode())):
                time.sleep(1)
                return self.send(401, json.dumps({"ok": False, "message": "密碼不對，再試一次"}, ensure_ascii=False))
            tok = self.sess_give(d, "密碼")
            return self.send(200, json.dumps({"ok": True, "token": tok}), extra=[self.sess_cookie(tok, d.get("keep", True))])
        if u.path == "/api/pair":                    # 還沒登入：主要主機拿配對暗號來對（或主要主機移除這台時把鑰匙作廢）
            d = self.jbody(body)
            if d.get("action") == "unwatch":         # 被監看的那頁：用這台的密碼或 PIN 碼取消
                pw = d.get("pin") if isinstance(d.get("pin"), dict) else str(d.get("pw") or "")
                if isinstance(pw, dict):                 # PIN 碼：網頁算好的答案
                    ok, msg = pin_login(pw, self.client_ip())
                else:
                    ok = bool(pw) and (hmac.compare_digest(pw.encode(), TOKEN.encode()) or unwatch_code_ok(pw))
                    msg = "密碼或驗證碼不對"
                    if not ok and re.fullmatch(r"[0-9]{4,8}", pw) and pin_load():
                        ok, msg = pin_login(pw, self.client_ip())
                if not ok:
                    time.sleep(1)
                    return self.send(401, json.dumps({"ok": False, "message": msg}, ensure_ascii=False))
                ok, msg = pair_unwatch()
                return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
            if d.get("action") == "unwatch-code":    # 被監看的那頁：沒設密碼、PIN 碼時改傳 Telegram 驗證碼
                if not watchers():
                    return self.send(400, '{"ok":false,"message":"這台沒有被監看"}')
                ok, msg = unwatch_ask()
                return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
            if d.get("action") == "beat":            # 主要主機的心跳
                if not self.authed():
                    return self.send(401, '{"error":"密碼錯誤"}')
                pair_beat_store(d.get("tg"), d.get("lead"))
                return self.send(200, '{"ok":true}')
            if d.get("action") == "forget":
                if not self.authed():
                    return self.send(401, '{"error":"密碼錯誤"}')
                ok, msg = pair_revoke(given=self.headers.get("X-Token", ""))
                return self.send(200 if ok else 404, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
            ok, msg, res = pair_accept(d)
            if not ok:
                time.sleep(1)
                return self.send(401, json.dumps({"ok": False, "message": msg}, ensure_ascii=False))
            return self.send(200, json.dumps(res, ensure_ascii=False))
        if not self.authed():
            time.sleep(1)
            return self.send(401, '{"error":"密碼錯誤"}')
        if u.path == "/api/session-cookie":          # 舊版瀏覽器升級：把原本存在 localStorage 的 vss_ 鑰匙換成主機 HttpOnly Cookie
            given = self.headers.get("X-Token", "")
            if not (self.sess and given.startswith("vss_")):
                return self.send(400, '{"ok":false}')
            return self.send(200, '{"ok":true}', extra=[self.sess_cookie(given, self.sess.get("keep", True))])
        if u.path == "/api/adguard-open":           # 打開 AdGuard Home 管理頁：跟雲端硬碟一樣先驗證，過了才給登入票
            return self.agh_open(body)
        if u.path == "/api/cloud-open":             # 打開雲端硬碟：每次都在這台驗證 PIN 碼、手機金鑰或密碼，過了才發登入票
            return self.cloud_open(body)
        first = u.path == "/api/pin" and "node=" not in u.query and self.jbody(body).get("action") == "set" and pin_temp()
        if self.sess and not first and recheck_need(u.path, self.jbody(body)) and not self.recheck():
            return None                              # 用登入鑰匙的裝置要先再確認一次（主機之間、存取密碼本身不用；剛用臨時 PIN 碼登入、要換掉它時不用）
        node = urllib.parse.parse_qs(u.query).get("node", [""])[0]
        if node:                                  # 轉給其他 VPS
            peer = next((p for p in PEERS if p["name"] == node), None)
            if not peer:
                return self.send(404, '{"ok":false,"message":"找不到這台主機"}')
            try:
                req = urllib.request.Request(peer["url"] + u.path, data=body, method="POST",
                                             headers={"X-Token": peer["token"],
                                                      "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=60 if u.path == "/api/album" else 20) as r:
                    data = r.read()
                    try:
                        x = json.loads(data)
                        if isinstance(x, dict) and not x.get("base"):
                            x["base"] = peer["url"].rstrip("/")
                            data = json.dumps(x, ensure_ascii=False).encode()
                    except ValueError:
                        pass
                if u.path == "/api/token":           # 那台換了密碼：這邊也要記住，不然下次就連不上它
                    try:
                        set_peer_token(node, json.loads(data).get("token"))
                    except (ValueError, AttributeError):
                        pass
                return self.send(r.status, data)
            except urllib.error.HTTPError as e:
                return self.send(e.code, e.read())
            except Exception as e:  # noqa: BLE001
                return self.send(502, json.dumps({"ok": False, "message": peer_error(e, peer["url"])}, ensure_ascii=False))
        if u.path == "/api/pair-admin":              # 這台：產生配對暗號、看配對過來的主機、解除配對
            d = self.jbody(body)
            if d.get("action") == "code":
                ok, code = pair_code(d.get("url"))
                return self.send(200 if ok else 400, json.dumps({"ok": ok, "code": code if ok else "", "message": "" if ok else code,
                                                                 "hours": PAIR_HOURS}, ensure_ascii=False))
            if d.get("action") == "revoke":
                ok, msg = pair_revoke(kid=str(d.get("id") or "")[:20] or None)
                return self.send(200 if ok else 404, json.dumps({"ok": ok, "message": msg, **pair_status()}, ensure_ascii=False))
            return self.send(200, json.dumps({"ok": True, **pair_status()}, ensure_ascii=False))
        if u.path == "/api/peer":
            d = self.jbody(body)
            if d.get("action") == "add":
                ok, msg = peer_add(d.get("code"))
                return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
            if d.get("action") == "remove":
                ok, msg = peer_remove(d.get("name"))
                return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
            ok, msg, tf = set_peer(d.get("name"), d.get("url"), d.get("token"), bool(d.get("force")))
            return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg, "test_failed": tf}, ensure_ascii=False))
        if u.path == "/api/passkey":
            return self.passkey(body)
        if u.path == "/api/reboot":                  # 先要驗證碼（ask），再帶著驗證碼重新開機（go）
            d = self.jbody(body)
            if d.get("action") == "go":
                ok, msg = reboot_go(d.get("code"), self.client_ip())
                if not ok:
                    time.sleep(1)
                return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
            ok, res = reboot_ask()
            return self.send(200 if ok else 400, json.dumps(res, ensure_ascii=False))
        if u.path == "/api/backup":
            d = self.jbody(body)
            if d.get("action") == "run":
                if BK["running"]:
                    return self.send(200, json.dumps({"ok": True, "message": "正在備份中"}, ensure_ascii=False))
                COL.bg("backup", lambda: backup_run(manual=True))
                return self.send(200, json.dumps({"ok": True, "message": "開始備份"}, ensure_ascii=False))
            if d.get("action") == "show_key":        # 查解開密碼（網頁裝置需通過 recheck；配對主機不能直接讀取）
                if self.peer:
                    return self.send(403, '{"ok":false}')
                return self.send(200, json.dumps({"ok": True, "key": bk_key()}))
            if d.get("action") == "tg_pw":           # Telegram 備份是否附帶單檔打碼密碼（預設關閉）
                if self.peer:
                    return self.send(403, '{"ok":false}')
                ok, msg = set_backup_tg_pw(bool(d.get("on")))
                return self.send(200 if ok else 500, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
            if d.get("action") == "key":             # 換解開密碼（網頁上改：sync＝其他主機也一起改；主要那台同步過來的：不再往外傳）
                if "tz" in d:
                    bk_set_tz(d["tz"])
                ok, msg = bk_set_key(d.get("key"), sync=bool(d.get("sync")))
                return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg, "name": NAME}, ensure_ascii=False))
            if d.get("action") == "tz":              # 網頁告訴主機使用者在哪個時區（備份檔名上的時間用）
                ok = bk_set_tz(d.get("tz"))
                if ok:
                    for p in PEERS:
                        bk_send_key(p)
                return self.send(200 if ok else 400, json.dumps({"ok": ok}))
            if d.get("action") == "link":            # 產生新主機還原用的下載連結
                q = bk_link(d.get("host"))
                return self.send(200 if q else 404, json.dumps({"ok": bool(q), "q": q or "", "hours": BK_LINK_HOURS,
                                                                "message": "" if q else "這台上沒有那台的備份"}, ensure_ascii=False))
            if d.get("action") == "set":
                ok, msg = set_backup(bool(d.get("on")))
                return self.send(200 if ok else 500, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
            return self.send(400, '{"ok":false}')
        if u.path == "/api/download":                # 遠端下載：加入、取消／移除、重試、看清單
            d = self.jbody(body)
            act = d.get("action")
            if act in ("add", "stop", "retry", "cookies"):
                ok, msg = (dl_add(d.get("url"), audio=bool(d.get("audio"))) if act == "add" else yt_cookies_set(d.get("text")) if act == "cookies" else
                           dl_stop(str(d.get("id") or "")) if act == "stop" else dl_retry(str(d.get("id") or "")))
                return self.send(200 if ok else 400, json.dumps({**dl_status(), "ok": ok, "message": msg}, ensure_ascii=False))
            return self.send(200, json.dumps(dl_status(), ensure_ascii=False))
        if u.path == "/api/sec":                     # 安全檢查頁：看全部、修好某一項、放 SSH 金鑰
            d = self.jbody(body)
            if d.get("action") in (None, "", "info"):
                return self.send(200, json.dumps(sec_detail(), ensure_ascii=False))
            ok, msg, extra = sec_act(d)
            return self.send(200 if ok else 400, json.dumps({**sec_detail(), **extra, "ok": ok, "message": msg}, ensure_ascii=False))
        if u.path == "/api/album":                   # 相簿分享：清單、選資料夾、新增、修改、收回
            code, out = alb_api(self.jbody(body))
            return self.send(code, json.dumps(out, ensure_ascii=False))
        if u.path == "/api/notes":                   # 加密筆記（Joplin 同步）：看狀態、打開、看密碼、換密碼、關掉
            d = self.jbody(body)
            if d.get("action") in (None, "", "info"):
                return self.send(200, json.dumps(note_info(), ensure_ascii=False))
            ok, msg, extra = note_act(d)
            return self.send(200 if ok else 400, json.dumps({**note_info(), **extra, "ok": ok, "message": msg}, ensure_ascii=False))
        if u.path == "/api/adblock":                 # 擋廣告 DNS：看狀態、打開、關掉
            d = self.jbody(body)
            if d.get("action") in (None, "", "info"):
                return self.send(200, json.dumps(ab_info(), ensure_ascii=False))
            ok, msg, extra = ab_act(d)
            return self.send(200 if ok else 400, json.dumps({**ab_info(), **extra, "ok": ok, "message": msg}, ensure_ascii=False))
        if u.path == "/api/adblock-profile":         # iPhone 描述檔：給一次性的下載連結（網址可以是別台主機的）
            d = self.jbody(body)
            k = ab_profile(str(d.get("url") or ""), str(d.get("name") or NAME))
            if not k:
                return self.send(400, '{"ok":false,"message":"網址不對"}')
            return self.send(200, json.dumps({"ok": True, "k": k}))
        if u.path == "/api/keepalive":               # 開關 Oracle 防回收
            ok, msg = set_keepalive(bool(self.jbody(body).get("on")))
            return self.send(200 if ok else 500, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
        if u.path == "/api/pin":                     # 設定、關閉 PIN 碼（已登入才能用）
            d = self.jbody(body)
            if d.get("action") == "begin":           # 這台的 PIN 碼題目（重新開機時用；別台的照 ?node= 轉過去）
                return self.send(200, json.dumps(pin_begin()))
            if d.get("action") == "set":
                ok, msg = pin_set(d.get("pin"))
            elif d.get("action") == "off":
                ok, msg = pin_off()
            else:
                return self.send(200, json.dumps({"ok": True, **pin_status(self.client_ip())}))
            return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg, **pin_status(self.client_ip())}, ensure_ascii=False))
        if u.path == "/api/token":
            me = self.sess
            ok, msg, tok = change_token()
            out = {"ok": ok, "message": msg, "token": tok}
            extra = []
            if ok and me:                              # 換密碼會登出所有裝置：這台直接換一把新的
                out["sess"] = sess_new(me["dev"], me.get("keep"), me.get("how", ""), me.get("os"))
                extra = [self.sess_cookie(out["sess"], me.get("keep", True))]
            return self.send(200 if ok else 500, json.dumps(out, ensure_ascii=False), extra=extra)
        if u.path == "/api/sessions":                # 登入的裝置：列出來、登出一台、登出自己
            d = self.jbody(body)
            act, me = d.get("action"), (self.sess or {}).get("id", "")
            extra = []
            if act in ("del", "out"):
                sid = me if act == "out" else str(d.get("id") or "")
                gone = sess_del(sid) if sid else []
                if gone:                             # 登出的那台也不能再開雲端硬碟（這台和其他主機的）
                    cloud_revoke()
                    threading.Thread(target=peer_cloud_revoke, daemon=True).start()
                if act == "del" and gone:
                    log(f"登出了「{gone[0]['dev']}」")
                if act == "out":
                    extra = [self.sess_clear_cookie()]
            if act == "list" and d.get("dev"):
                sess_name(me, d.get("dev"), d.get("os"))
            return self.send(200, json.dumps({"ok": True, "list": sess_list(me)}, ensure_ascii=False), extra=extra)
        if u.path == "/api/cloud-revoke":           # 主要主機登出了一台裝置：這台的雲端硬碟通行證也全部作廢
            cloud_revoke()
            return self.send(200, '{"ok":true}')
        if u.path == "/api/adguard-ticket":         # 主要主機驗證過了，來拿這台 AdGuard Home 管理頁的登入票（只給主機之間的鑰匙）
            if self.sess or not ab_conf().get("on") or not ab_base():
                return self.send(403 if self.sess else 404, '{"ok":false}')
            return self.send(200, json.dumps(ab_ticket()))
        if u.path == "/api/ab-probe":               # 別台請這台從外面試連它的 853（看主機商的防火牆有沒有開；只給主機之間的鑰匙）
            if self.sess:
                return self.send(403, '{"ok":false}')
            try:
                raw_h = str(json.loads(body or b"{}").get("host") or "").strip().lower().rstrip(".")
            except (ValueError, AttributeError):
                raw_h = ""
            if not AB_DOMRE.fullmatch(raw_h) or "." not in raw_h:
                return self.send(400, '{"ok":false}')
            h, ips = ab_probe_ips(raw_h)
            if not h or not ips:
                return self.send(200, json.dumps({"ok": True, "err": f"{AB_DOT} 埠連不上（找不到合法公網位址）"}, ensure_ascii=False))
            return self.send(200, json.dumps({"ok": True, "err": ab_dot_probe(h, ips)}, ensure_ascii=False))
        if u.path == "/api/cloud-ticket":           # 主要主機驗證過了，來拿這台雲端硬碟的登入票（只給主機之間的鑰匙）
            if self.sess or not CLOUD_URL:
                return self.send(403 if self.sess else 404, '{"ok":false}')
            return self.send(200, json.dumps({"ok": True, "ticket": cloud_ticket(), "login": cloud_sso_url()}))
        if u.path == "/api/self":
            try:
                act = json.loads(body or b"{}").get("action")
            except (ValueError, AttributeError):
                act = ""
            if act == "update":
                ok, msg = self_update()
            elif act == "cloud_update":
                ok, msg = cloud_update()
            elif act == "run":                       # 網頁按的更新：這台負責照順序跑完（網頁關掉也會繼續）
                try:
                    jobs = json.loads(body or b"{}").get("jobs")
                except (ValueError, AttributeError):
                    jobs = None
                ok, msg = upall_start(jobs)
                return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg, "run": upall_view()}, ensure_ascii=False))
            else:
                return self.send(200, json.dumps({"ok": True, **self_check(act == "check"), "cloud": cloud_check(act == "check"),
                                                  "run": upall_view()}, ensure_ascii=False))
            return self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))
        if u.path == "/api/opensky":
            try:
                cfg = json.loads(body or b"{}")
            except ValueError:
                cfg = {}
            ok, res = sky_conf(cfg if isinstance(cfg, dict) else {})
            out = res if isinstance(res, dict) else {"ok": ok, "message": res}
            return self.send(200 if ok else 400, json.dumps(out, ensure_ascii=False))
        if u.path == "/api/telegram":
            try:
                cfg = json.loads(body or b"{}")
            except ValueError:
                cfg = {}
            ok, res = telegram(cfg if isinstance(cfg, dict) else {})
            out = res if isinstance(res, dict) else {"ok": ok, "message": res}
            return self.send(200 if ok else 400, json.dumps(out, ensure_ascii=False))
        if u.path == "/api/traffic":
            try:
                cfg = json.loads(body or b"{}")
            except ValueError:
                cfg = {}
            ok, msg = set_traffic(cfg if isinstance(cfg, dict) else {})
        elif u.path == "/api/links":
            try:
                items = json.loads(body or b"{}").get("links", [])
            except (ValueError, AttributeError):
                items = None
            ok, msg = set_links(items)
        elif u.path == "/api/rename":
            try:
                new = json.loads(body or b"{}").get("name", "")
            except (ValueError, AttributeError):
                new = ""
            ok, msg = set_name(new)
        else:
            ok, msg = start_update()
            if ok:
                COL.upd_running = True
                COL.add_event("info", "開始系統更新")
        self.send(200 if ok else 400, json.dumps({"ok": ok, "message": msg}, ensure_ascii=False))


PAGE = None if watchers() else load_page()       # 被監看的主機不載入完整網頁


def page():
    global PAGE
    if PAGE is None:                              # 取消被監看後第一次打開才載入
        PAGE = load_page()
    return PAGE


def fly_js():
    page()                                        # 跟網頁一起讀，版本才對得上
    return FLY_JS["js"] or b""


def share_page():
    """分享連結打開的網頁：直接是機場起降，不出現哨兵的名字、圖示和開場畫面"""
    h = page()
    h = h.replace("</title>", f'</title>\n<link rel="preload" as="script" href="/fly.js?v={FLY_JS["v"]}">', 1)   # 一打開就開始下載機場起降
    h = re.sub(r'<link rel="(?:manifest|icon|apple-touch-icon)"[^>]*>\n?', "", h)
    h = h.replace("<title>哨站</title>", '<title>機場起降</title>\n<meta name="referrer" content="no-referrer">')
    h = h.replace('content="哨站"', 'content="機場起降"')
    return re.sub(r'<div id="splash">.*?</div></div>\n', "", h, count=1, flags=re.S)


def main():
    def stop(*_):
        keep_stop()
        COL.save()
        peer_cache_save()
        if FLY_OK and FLY["used"]:
            fly_seen_save()
        log("已存檔，結束")
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    threading.Thread(target=COL.loop, daemon=True).start()
    threading.Thread(target=peer_cache_load, daemon=True).start()   # 其他主機：先用上次的狀態，背景馬上重問
    threading.Thread(target=keep_loop, daemon=True).start()       # 只有 Oracle 免費主機才會真的做事
    threading.Thread(target=yt_update_loop, daemon=True).start()  # 有裝 yt-dlp／deno 才會真的做事
    threading.Thread(target=alert_loop, daemon=True).start()      # 沒設定時也會跑，網頁上一設定好就開始通知
    upall_watch()                                                 # 網頁按的更新還沒跑完（例如這台剛更新完重新啟動）：接著跑
    threading.Thread(target=guard_loop, daemon=True).start()      # SSH 錯太多次封鎖（要 root）
    threading.Thread(target=sec_watch_loop, daemon=True).start()  # 安全檢查哪一項變差就通知
    threading.Thread(target=cloud_loop, daemon=True).start()      # 雲端硬碟掉了自己恢復：有裝才會真的做事
    threading.Thread(target=ab_loop, daemon=True).start()         # 擋廣告 DNS：有打開才會真的做事
    threading.Thread(target=pic_et_loop, daemon=True).start()     # 相簿讀相機資料的 ExifTool：有用相簿才裝，每天跟官網對版本
    dl_load()                                                     # 上次沒下載完的接著下載
    if FLY_OK:
        try:
            fly_seen_load(); fly_tracks_load()                         # 有在用機場起降：背景接著抓
        except Exception as e:  # noqa: BLE001  機場的存檔有問題也不影響監控
            log(f"機場起降的存檔讀不出來（{str(e)[:120]}）")
    tls_pins_load()
    tls_self_load()
    srv = Server((BIND, PORT), Handler)
    log(f"哨站已啟動（{REV.get('h') or '不是從 GitHub 裝的'}）：{'https' if TLS['ctx'] else 'http'}://{BIND}:{PORT}  名稱={NAME}  其他主機={len(PEERS)} 台  "
        f"Telegram={'開' if TG_BOT and TG_CHAT else '關'}")
    srv.serve_forever()


if __name__ == "__main__" and sys.argv[1:2] == ["--unwatch"]:      # 忘了密碼時：在主機上取消被監看
    print(pair_unwatch()[1])
    sys.exit(0)
if __name__ == "__main__" and sys.argv[1:2] == ["--sec-setup"]:     # 第一次安裝：安全的先設好，其他的列出來
    sec_setup()
    sys.exit(0)
if __name__ == "__main__" and sys.argv[1:2] in (["--first-pin"], ["--new-pin"]):   # 第一次安裝／忘了 PIN 碼：給一組臨時的
    if sys.argv[1] == "--first-pin" and pin_load():
        sys.exit(0)                                # 已經有 PIN 碼（例如重新安裝）：不動
    tp = pin_temp_new()
    print(tp if sys.argv[1] == "--first-pin" else f"臨時 PIN 碼：{tp}（登入後要換一組）")
    sys.exit(0)
if __name__ == "__main__" and sys.argv[1:2] == ["--pair-code"]:   # 安裝畫面用：產生配對暗號
    ok, out = pair_code(sys.argv[2] if len(sys.argv) > 2 else "")
    print(out)
    sys.exit(0 if ok else 1)
if __name__ == "__main__":
    main()
