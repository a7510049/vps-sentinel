"""相簿的色彩、HEIC、HDR、相機原始檔（photo.py）：顏色不能偏、亮部倍數跟原檔一樣"""
import ast
from pathlib import Path
import http.client
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import unittest
import zlib
from unittest import mock

from test_smoke import TOKEN, Server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = tempfile.mkdtemp(prefix="vs-photo-")


def load():
    """把 photo.py 和相簿影像工具載進一個字典"""
    G = {"struct": struct, "os": os, "re": re, "zlib": zlib}
    with open(os.path.join(ROOT, "album.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    G.update(ALB_LOCK=threading.RLock(), ALB_CV_RETRY={}, time=time)
    funcs = ("alb_cv_delay", "alb_cv_due", "alb_cv_redo", "_alb_cap_dict", "alb_make", "alb_get", "alb_hdr_put", "alb_boxes", "alb_has_gain", "alb_jpeg_wh",
             "alb_cv", "alb_cv_ok", "alb_cv_mark", "alb_v", "alb_cfile")
    constants = ("TIFF_SZ",)
    for n in tree.body:
        if (isinstance(n, ast.FunctionDef) and n.name in funcs) or (isinstance(n, ast.Assign) and any(getattr(t, "id", "") in constants for t in n.targets)):
            exec(compile(ast.Module([n], []), "album.py", "exec"), G)   # noqa: S102
    with open(os.path.join(ROOT, "photo.py"), encoding="utf-8") as f:
        exec(compile(f.read(), "photo.py", "exec"), G)                 # noqa: S102
    return G


P = load()

# ── 色彩換算（量色差用）：RGB（有曲線）→ 線性 → XYZ(D50) → Lab ──


def srgb_lin(v):
    v /= 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def lab(rgb, name):
    m = P["pic_rgb2xyz50"](name)
    if name == "adobe":
        lin = [(c / 255) ** (563 / 256) for c in rgb]
    else:
        lin = [srgb_lin(c) for c in rgb]
    xyz = [sum(m[i][j] * lin[j] for j in range(3)) for i in range(3)]
    wn = P["PIC_D50"]

    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116
    fx, fy, fz = (f(xyz[i] / wn[i]) for i in range(3))
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def de(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


PATCH = [(200, 40, 40), (40, 170, 60), (40, 60, 200), (224, 172, 140), (120, 170, 230), (250, 210, 40), (128, 128, 128), (30, 30, 30)]


def patches_rgb(w=8 * 96, h=96):
    row = b"".join(bytes(PATCH[x // 96]) for x in range(w))
    return row * h


def ff(*args, data=None):
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *args], input=data, capture_output=True, check=True)
    return r.stdout


def mean_patches(rgb, w, h):
    out = []
    for i in range(8):
        acc = [0, 0, 0]
        n = 0
        for y in range(h // 4, h * 3 // 4):
            for x in range(i * 96 + 24, i * 96 + 72):
                p = (y * w + x) * 3
                for c in range(3):
                    acc[c] += rgb[p + c]
                n += 1
        out.append([a / n for a in acc])
    return out


# ── HEIF：自己組一個（拼圖、轉向、Apple 的增益圖、HLG） ──
def box(t, *parts):
    b = b"".join(parts)
    return struct.pack(">I", 8 + len(b)) + t + b


def fbox(t, v, fl, *parts):
    return box(t, bytes([v]) + fl.to_bytes(3, "big"), *parts)


def hevc(color, size, ten=False, gray=False):
    """一格 HEVC（Annex B）→ (hvcC, 長度前綴的資料)"""
    args = ["-f", "lavfi", "-i", f"color=c={color}:s={size}", "-frames:v", "1", "-c:v", "libx265", "-x265-params", "log-level=none"]
    if ten:
        args += ["-pix_fmt", "yuv420p10le", "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc"]
    elif gray:
        args += ["-pix_fmt", "gray"]
    else:
        args += ["-pix_fmt", "yuv420p"]
    bs = ff(*args, "-f", "hevc", "-")
    nals = [n for n in re.split(b"\x00\x00\x00\x01|\x00\x00\x01", bs) if n]
    ps = {32: [], 33: [], 34: []}
    data = b""
    for n in nals:
        t = (n[0] >> 1) & 0x3F
        if t in ps:
            ps[t].append(n)
        elif t < 32:
            data += struct.pack(">I", len(n)) + n
    hv = bytes([1]) + b"\0" * 20 + bytes([0xF3, 3])
    for t in (32, 33, 34):
        hv += bytes([t]) + struct.pack(">H", len(ps[t])) + b"".join(struct.pack(">H", len(n)) + n for n in ps[t])
    return hv, data


def heif(items, pitm, refs, props, assoc, idat_items=()):
    """items: [(編號, 類型, 資料)]；refs: [(類型, 從, [到])]；props: [盒子]；assoc: {編號: [屬性序號]}"""
    infe = b"".join(fbox(b"infe", 2, 0, struct.pack(">HH", i, 0), t, b"\0") for i, t, _ in items)
    iinf = fbox(b"iinf", 0, 0, struct.pack(">H", len(items)), infe)
    iref = fbox(b"iref", 0, 0, *(box(t, struct.pack(">HH", f, len(to)), *(struct.pack(">H", x) for x in to)) for t, f, to in refs))
    ipco = box(b"ipco", *props)
    ipma = fbox(b"ipma", 0, 0, struct.pack(">I", len(assoc)), *(struct.pack(">HB", i, len(ps)) + bytes(p | 0x80 if k == 0 else p for k, p in enumerate(ps)) for i, ps in assoc.items()))
    iprp = box(b"iprp", ipco, ipma)
    hdlr = fbox(b"hdlr", 0, 0, b"\0\0\0\0pict" + b"\0" * 12 + b"\0")
    pit = fbox(b"pitm", 0, 0, struct.pack(">H", pitm))
    idat = b"".join(d for i, t, d in items if i in idat_items)

    def build(mdat_at):
        ents, off, ioff = [], mdat_at + 8, 0
        for i, t, d in items:
            if i in idat_items:
                ents.append(struct.pack(">HHHHII", i, 1, 0, 1, ioff, len(d)))
                ioff += len(d)
            else:
                ents.append(struct.pack(">HHHHII", i, 0, 0, 1, off, len(d)))
                off += len(d)
        iloc = fbox(b"iloc", 1, 0, bytes([0x44, 0x00]), struct.pack(">H", len(items)), *ents)
        meta = fbox(b"meta", 0, 0, hdlr, pit, iinf, iref, iprp, iloc, box(b"idat", idat))
        return meta
    ftyp = box(b"ftyp", b"heic", b"\0\0\0\0", b"mif1heic")
    meta = build(0)
    meta = build(len(ftyp) + len(meta))
    mdat = box(b"mdat", *(d for i, t, d in items if i not in idat_items))
    return ftyp + meta + mdat


def ispe(w, h):
    return fbox(b"ispe", 0, 0, struct.pack(">II", w, h))


def apple_exif(a33, a48):
    """Exif（大端序）：IFD0 → Exif IFD → MakerNote（Apple iOS，標籤 33、48 是分數）"""
    mk_ifd = struct.pack(">H", 2)
    vals = b""
    base_vals = 14 + 2 + 2 * 12 + 4
    for k, (tag, v) in enumerate(((0x21, a33), (0x30, a48))):
        mk_ifd += struct.pack(">HHII", tag, 10, 1, base_vals + 8 * k)
        vals += struct.pack(">ii", int(v * 1000000), 1000000)
    mk = b"Apple iOS\0\0\x01MM" + mk_ifd + b"\0\0\0\0" + vals
    # TIFF：IFD0（1 格：Exif 指標）→ Exif IFD（1 格：MakerNote）→ MakerNote
    t = b"MM\0\x2a" + struct.pack(">I", 8)
    t += struct.pack(">H", 1) + struct.pack(">HHII", 0x8769, 4, 1, 8 + 18) + b"\0\0\0\0"
    t += struct.pack(">H", 1) + struct.pack(">HHII", 0x927C, 7, len(mk), 26 + 18) + b"\0\0\0\0"
    t += mk
    return struct.pack(">I", 6) + b"Exif\0\0" + t


def rw2(jpeg):
    """很像 Panasonic RW2 的檔案：IIU、IFD0 的 0x2E 是整張 JPEG"""
    t = b"IIU\0" + struct.pack("<I", 8) + struct.pack("<H", 1) + struct.pack("<HHII", 0x2E, 7, len(jpeg), 8 + 18) + b"\0\0\0\0"
    return t + jpeg


def ifd(ents, at, e="<"):
    """一個 IFD（ents: [(標籤, 型別, 值)]，值是 int、str 或 bytes），放在 at；回傳 (IFD, 後面的資料)"""
    n = len(ents)
    data = b""
    head = struct.pack(e + "H", n)
    dat_at = at + 2 + n * 12 + 4
    for tag, typ, val in ents:
        if isinstance(val, str):
            raw = val.encode() + b"\0"
        elif isinstance(val, bytes):
            raw = val
        elif typ == 3:
            raw = struct.pack(e + "H", val)
        else:
            raw = struct.pack(e + "I", val)
        cnt = len(raw) // {3: 2, 4: 4, 5: 8, 8: 2, 9: 4}.get(typ, 1)
        if len(raw) <= 4:
            head += struct.pack(e + "HHI", tag, typ, cnt) + raw.ljust(4, b"\0")
        else:
            head += struct.pack(e + "HHII", tag, typ, cnt, dat_at + len(data))
            data += raw
            data += b"\0" * (len(data) % 2)
    return head + b"\0\0\0\0" + data


def mk_exif(make, note):
    """Exif（小端序）：IFD0 有 Make、Exif IFD；Exif IFD 只有 MakerNote；note(開始位置) 回傳 MakerNote 位元組"""
    i0 = ifd([(0x010F, 2, make), (0x8769, 4, 0)], 8)
    ex_at = 8 + len(i0)
    mn_at = ex_at + 2 + 12 + 4
    mn = note(mn_at)
    i0 = ifd([(0x010F, 2, make), (0x8769, 4, ex_at)], 8)
    ex = struct.pack("<H", 1) + struct.pack("<HHII", 0x927C, 7, len(mn), mn_at) + b"\0\0\0\0"
    return b"II*\0" + struct.pack("<I", 8) + i0 + ex + mn


class PhotoUnit(unittest.TestCase):
    """不用 ffmpeg 的部分：描述檔、增益圖的換算、Ultra HDR 的結構"""

    def test_xl_busy_or_failed_never_returns_normal(self):
        class Busy(Exception):
            pass

        gen = mock.Mock(side_effect=Busy)
        with tempfile.TemporaryDirectory() as root, mock.patch.dict(
            P, ALB_CACHE=root, ALB_XL=3840, AlbBusy=Busy, alb_ckey=lambda *a: "test",
            alb_gen_do=gen, sec_read=lambda f: Path(f).read_bytes()
        ):
            args = ({}, "pid", "x", {"n": "photo.jpg", "w": 4032, "h": 3024})
            with self.assertRaises(Busy):
                P["alb_get"](*args, quick=True)
            gen.assert_not_called()
            Path(root, "test-l.jpg").write_bytes(b"normal")
            with self.assertRaises(Busy):
                P["alb_get"](*args, quick=True)
            gen.assert_called_once()
            gen.side_effect = None
            gen.return_value = False
            self.assertIsNone(P["alb_get"](*args, quick=True)[0])
            Path(root, "test-x.jpg").write_bytes(b"sharp")
            self.assertEqual(P["alb_get"](*args, quick=True)[0], b"sharp")

    def test_icc_p3_matches_apple(self):
        """自己算的 Display P3 跟 Apple 內建的描述檔一樣（小數點後四位）"""
        m = P["pic_rgb2xyz50"]("p3")
        apple = [[0.5151, 0.2920, 0.1571], [0.2412, 0.6922, 0.0666], [-0.0011, 0.0419, 0.7841]]
        for i in range(3):
            for j in range(3):
                self.assertAlmostEqual(m[i][j], apple[i][j], places=3)
        icc = P["pic_icc_make"]("p3")
        self.assertEqual(struct.unpack(">I", icc[:4])[0], len(icc))
        self.assertEqual(icc[36:40], b"acsp")
        self.assertEqual(P["pic_icc_name"](icc), "Display P3")
        self.assertEqual(P["pic_icc_name"](P["pic_icc_make"]("adobe")), "Adobe RGB")

    def test_icc_put(self):
        """ICC 放進 JPEG（換掉原本的），讀得回來"""
        jpg = b"\xff\xd8" + b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\xff\xda\x00\x02" + b"\x00" * 10 + b"\xff\xd9"
        icc = P["pic_icc_make"]("p3")
        out = P["pic_icc_put"](jpg, icc)
        self.assertEqual(P["pic_jpeg_icc"](out), icc)
        out2 = P["pic_icc_put"](out, P["pic_icc_make"]("adobe"))
        self.assertEqual(P["pic_icc_name"](P["pic_jpeg_icc"](out2)), "Adobe RGB")
        self.assertEqual(out2.count(b"ICC_PROFILE"), 1)

    def test_webp_icc_put(self):
        """ICC 放進 WebP（VP8／VP8L 自動補 VP8X＋ICCP，VP8X 原地替換），讀得回來"""
        icc_p3 = P["pic_icc_make"]("p3")
        icc_ad = P["pic_icc_make"]("adobe")
        # 最小 VP8（16x12）
        vp8_d = b"\x00\x00\x00\x9d\x01\x2a" + struct.pack("<HH", 16, 12) + b"\x00\x00"
        w_vp8 = b"RIFF" + struct.pack("<I", 4 + 8 + len(vp8_d)) + b"WEBP" + b"VP8 " + struct.pack("<I", len(vp8_d)) + vp8_d
        out = P["pic_icc_put"](w_vp8, icc_p3)
        self.assertEqual((out[:4], out[8:12], out[12:16]), (b"RIFF", b"WEBP", b"VP8X"))
        self.assertEqual(P["pic_webp_icc"](out), icc_p3)
        out2 = P["pic_icc_put"](out, icc_ad)
        self.assertEqual(P["pic_icc_name"](P["pic_webp_icc"](out2)), "Adobe RGB")
        self.assertEqual(out2.count(b"ICCP"), 1)
        # 最小 VP8L（8x6 含透明）
        bits = (8 - 1) | ((6 - 1) << 14) | (1 << 28)
        vp8l_d = b"\x2f" + struct.pack("<I", bits) + b"\x00"
        w_vp8l = b"RIFF" + struct.pack("<I", 4 + 8 + len(vp8l_d)) + b"WEBP" + b"VP8L" + struct.pack("<I", len(vp8l_d)) + vp8l_d
        out_l = P["pic_webp_icc_put"](w_vp8l, icc_p3)
        self.assertEqual(P["pic_webp_icc"](out_l), icc_p3)
        self.assertEqual(out_l[20] & 0x30, 0x30)                             # ICCP + Alpha 旗標都在

    def test_apple_stops(self):
        """Apple 公開的算法：33、48 → 亮幾級"""
        self.assertAlmostEqual(P["pic_apple_stops"](1.0255, 0.0016857), -70 * 0.0016857 + 3.0, places=6)
        self.assertAlmostEqual(P["pic_apple_stops"](0.5, 0.5), -0.101 * 0.5 + 1.601, places=6)
        self.assertEqual(P["pic_apple_stops"](1.5, 20), 0.0)

    def test_apple_lut_reverse(self):
        """Apple 的增益圖換成 Ultra HDR 後，反算回去的亮度倍數一樣（差不到 2%）"""
        st = 2.88
        lut = P["pic_apple_lut"](st)
        hr = 2 ** st
        for v in range(0, 256, 5):
            x = v / 255
            g = x / 4.5 if x < 0.081 else ((x + 0.099) / 1.099) ** (1 / 0.45)
            apple = 1 + (hr - 1) * g                          # Apple：線性倍數
            uhdr = 2 ** (lut[v] / 255 * st)                   # Ultra HDR：2 的（復原值 × 最大級數）次方
            self.assertLess(abs(uhdr / apple - 1), 0.02, v)

    def test_preview_cache_versions(self):
        with tempfile.TemporaryDirectory() as root, mock.patch.dict(P, ALB_CACHE=root):
            Path(root, "12345678-c4.jpg").touch()
            version = P["alb_v"]
            self.assertEqual(version("12345678", {}), "12345678")
            self.assertEqual(version("12345678", {"hdr": True, "vid": True}), "12345678c4")
            self.assertEqual(version("12345678", {"hdr": True}), "12345678")
            adobe = {"cs": "Adobe RGB"}
            self.assertEqual(version("12345678", adobe), "12345678")
            Path(root, "12345678-c6.jpg").touch()
            self.assertEqual(version("12345678", adobe), "12345678c6")
            self.assertEqual(version("12345678", {"cs": "Display P3"}), "12345678c6")
            Path(root, "12345678-c5.jpg").touch()
            self.assertEqual(version("12345678", {"hdr": True}), "12345678c5")

    def test_failed_upgrade_preserves_preview_and_backs_off(self):
        clock = mock.Mock()
        clock.monotonic.return_value = 100
        make = mock.Mock(side_effect=[False, OSError("busy")])
        with tempfile.TemporaryDirectory() as root, mock.patch.dict(
            P, ALB_CACHE=root, ALB_GEN=threading.Lock(), ALB_CPU=4, ALB={"req": 0}, ALB_CV_RETRY={}, time=clock,
            alb_all=lambda: {"a": {}}, alb_small_wait=lambda aid: None, alb_ckey=lambda *a: "test", alb_make=make, sec_write=lambda f, b: Path(f).write_bytes(b)
        ):
            for key in ("s", "l", "x", "c4"):
                Path(root, "test-" + key + ".jpg").write_bytes(b"old")
            args = ({}, "a", {"order": ["p"], "ph": {"p": {}}})
            redo = P["alb_cv_redo"]
            redo(*args)
            redo(*args)
            self.assertEqual(make.call_count, 1)
            clock.monotonic.return_value = 161
            redo(*args)
            self.assertEqual(make.call_count, 2)
            self.assertFalse(P["alb_cv_ok"]("test", {}))
            self.assertEqual(Path(root, "test-x.jpg").read_bytes(), b"old")
            self.assertEqual(Path(root, "test-l.jpg").read_bytes(), b"old")
            clock.monotonic.return_value = 400
            self.assertFalse(P["alb_cv_due"]("test"))
            clock.monotonic.return_value = 462
            self.assertTrue(P["alb_cv_due"]("test"))
            P["alb_cv_mark"]("test", {}, True)
            self.assertTrue(P["alb_cv_ok"]("test", {}))
            self.assertFalse(Path(root, "test-x.jpg").exists())
            self.assertNotIn("test", P["ALB_CV_RETRY"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "需要 ffmpeg")
    def test_jpeg420_hdr_preview(self):
        def run(args, src=None, data=None, **kw):
            return subprocess.check_output(["ffmpeg", "-v", "error", *[src if k == "{src}" else k for k in args]], input=data)

        def jpeg(size):
            return run(["-f", "lavfi", "-i", "testsrc2=s=" + size, "-frames:v", "1", "-c:v", "mjpeg", "-f", "image2pipe", "-"])

        has_webp = b"libwebp " in subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True).stdout
        with tempfile.TemporaryDirectory() as root, mock.patch.dict(
            P, ALB_CACHE=root, ALB_CPU=2, ALB_ROT={}, ALB_HEIF=set(), PIC_RAW=set(), alb_path=lambda d: root, alb_ckey=lambda *a: "test",
            alb_ff_enc=lambda n: has_webp, alb_ff=lambda: None, alb_run_ff=run, alb_src_icc=lambda *a: None,
            alb_qa_make=mock.Mock(), alb_wm_bake=lambda a: False, alb_gen_do=lambda fn, quick: fn(), sec_read=lambda f: Path(f).read_bytes(),
            sec_write=lambda f, b: Path(f).write_bytes(b)
        ):
            g = dict(mn=0., mx=2., ga=1., os=0., oh=0., cn=0., cx=2.)
            src = Path(root, "sample.jpg")
            src.write_bytes(P["pic_uhdr"](jpeg("2400x1600"), jpeg("600x400"), g))
            meta = {"hdr": True, "n": src.name}
            get = P["alb_get"]
            args = ({"dir": ""}, "pid", "l", meta)
            b, _ = get(*args)
            self.assertTrue(b and P["alb_has_gain"](b))
            self.assertEqual(P["alb_jpeg_wh"](b)[0], 2048)
            sof = b.index(b"\xff\xc0")
            self.assertEqual(b[sof + 11:sof + 18:3], bytes([34, 17, 17]))
            self.assertEqual(sorted(os.listdir(root)), ["sample.jpg", "test-c5.jpg", "test-l.jpg", "test-q.jpg", "test-s.jpg"])
            self.assertEqual(Path(root, "test-s.jpg").read_bytes()[8:12] == b"WEBP", has_webp)
            with mock.patch.dict(P, alb_make=mock.Mock(side_effect=AssertionError)):
                self.assertEqual(get(*args)[0], b)

    def test_webp_preview_quality(self):
        outputs = []
        def encode(args, **kw):
            outputs.append(args)
            return b"RIFF" + bytes(4) + b"WEBP"
        with tempfile.TemporaryDirectory() as root, mock.patch.dict(
            P, ALB_CACHE=root, ALB_CPU=2, ALB_ROT={}, ALB_HEIF=set(), PIC_RAW=set(), alb_path=lambda d: root,
            alb_ckey=lambda *a: "test", alb_ff_enc=lambda n: True, alb_ff=lambda: None, alb_run_ff=encode,
            alb_src_icc=lambda *a: None, alb_qa_make=mock.Mock(), alb_wm_bake=lambda a: False, sec_write=mock.Mock()
        ):
            for edge in (2048, 3840):
                outputs.clear()
                self.assertTrue(P["alb_make"]({"dir": ""}, "p", {"n": "test.jpg"}, edge))
                args = outputs[0]
                self.assertIn("libwebp", args)
                self.assertEqual(args[args.index("-q:v") + 1], "95" if edge == 3840 else "90")

    def test_uhdr_roundtrip(self):
        """Ultra HDR：XMP、ISO 21496-1、MPF 都對，讀得回同一組參數、增益圖位置正確"""
        base = b"\xff\xd8" + b"\xff\xdb\x00\x04\x00\x00" + b"\xff\xda\x00\x02" + b"\x11" * 40 + b"\xff\xd9"
        gm = b"\xff\xd8" + b"\xff\xe0\x00\x04\x00\x00" + b"\xff\xda\x00\x02" + b"\x22" * 20 + b"\xff\xd9"
        g = {"mn": 0.0, "mx": 2.5, "ga": 1.0, "os": 1 / 64, "oh": 1 / 64, "cn": 0.0, "cx": 2.5}
        out = P["pic_uhdr"](base, gm, g)
        self.assertTrue(P["alb_has_gain"](out))
        self.assertLess(out.index(b"MPF\0"), out.index(b"\xff\xdb"))
        self.assertFalse(P["alb_has_gain"](base))
        self.assertFalse(P["alb_has_gain"](out[:-10]))
        self.assertFalse(P["alb_has_gain"](P["pic_sdr"](out)))
        imgs = P["pic_mpf_imgs"](out)
        self.assertEqual(len(imgs), 1)
        s, n = imgs[0]
        self.assertEqual(s + n, len(out))
        sec = out[s:s + n]
        for parse in (P["pic_gm_xmp"](P["pic_jpeg_xmp"](sec)), P["pic_iso_meta"](P["pic_jpeg_iso"](sec))):
            for k, v in g.items():
                self.assertAlmostEqual(parse[k], v, places=3)
        self.assertIn(b"Item:Length=\"%d\"" % n, out[:s])
        self.assertTrue(sec.endswith(b"\x22" * 20 + b"\xff\xd9"))
        sdr = P["pic_sdr"](out)                        # 安卓沒開 HDR：拿掉增益圖、MPF、hdrgm、ISO 標記，留一般的底圖
        self.assertFalse(P["pic_mpf_imgs"](sdr))
        for k in (b"hdrgm", b"MPF\0", b"21496", b"\x22" * 20):
            self.assertNotIn(k, sdr)
        self.assertTrue(sdr.startswith(b"\xff\xd8") and sdr.endswith(b"\x11" * 40 + b"\xff\xd9"))
        self.assertEqual(P["pic_sdr"](base), base)

    def test_iso_common_denominator(self):
        """ISO 21496-1 共用分母的寫法（iPhone 用的）也讀得懂"""
        d = struct.pack(">HHB", 0, 0, 0x08) + struct.pack(">III", 1000, 0, 2300) + struct.pack(">iiIii", 0, 2300, 1000, 15, 15)
        g = P["pic_iso_meta"](d)
        self.assertAlmostEqual(g["mx"], 2.3)
        self.assertAlmostEqual(g["cx"], 2.3)
        self.assertAlmostEqual(g["os"], 0.015)
    def test_makernote(self):
        """相機的風格設定：松下（L.單色D＋紅色濾鏡、LUT、機身＋鏡頭防手震）、富士、Sony、Canon、Nikon；表上沒有的數值不寫"""
        def maker(b):
            return P["pic_maker"](b, P["pic_exif_more"](b))
        pana = mk_exif("Panasonic", lambda at: b"Panasonic\0\0\0" + ifd([(0x07, 3, 7), (0x1A, 3, 11), (0x51, 2, "LUMIX S 20-60/F3.5-5.6"),
                       (0x44, 3, 5600), (0x89, 3, 15), (0xAC, 3, 3), (0xD2, 3, 3), (0xE9, 3, 12), (0xF1, 2, "Teal Orange"), (0xF3, 1, b"\x50")], at + 12))
        self.assertEqual(maker(pana), {"sl": "相片風格", "st": "L.單色D", "fx": ["紅色濾鏡", "粒子 強"], "lut": "Teal Orange 80%",
                                       "is": "機身＋鏡頭防手震", "af": "連續對焦", "sub": "飛機", "ln": "LUMIX S 20-60/F3.5-5.6", "k": 5600})
        odd = mk_exif("Panasonic", lambda at: b"Panasonic\0\0\0" + ifd([(0x89, 3, 1), (0xAC, 3, 3)], at + 12))
        self.assertEqual(maker(odd), {"sl": "相片風格", "st": "標準或自訂"})   # 1 是「標準或自訂」相機分不出來（2026-12-09 使用者要顯示），彩色時濾鏡也不算
        fuji = mk_exif("FUJIFILM", lambda at: b"FUJIFILM" + struct.pack("<I", 12) + ifd([(0x1047, 4, 64), (0x1401, 3, 0x600)], 12))
        self.assertEqual(maker(fuji), {"sl": "底片模擬", "st": "經典正片 CLASSIC CHROME", "fx": ["粒子 強"]})
        acros = mk_exif("FUJIFILM", lambda at: b"FUJIFILM" + struct.pack("<I", 12) + ifd([(0x1003, 3, 0x501), (0x1401, 3, 0)], 12))
        self.assertEqual(maker(acros)["st"], "ACROS＋紅色濾鏡")
        sony = mk_exif("SONY", lambda at: b"SONY DSC \0\0\0" + ifd([(0xB020, 2, "FL")], at + 12))
        self.assertEqual(maker(sony), {"sl": "創意外觀", "st": "FL"})
        pi = struct.pack("<" + "h" * 12, 24, *([0] * 9), 0x83, 0)
        canon = mk_exif("Canon", lambda at: ifd([(0xA0, 3, pi)], at))
        self.assertEqual(maker(canon), {"sl": "相片風格", "st": "風景"})
        pc = b"0200" + b"FLAT".ljust(20, b"\0") + b"FLAT".ljust(20, b"\0")
        nikon = mk_exif("NIKON CORPORATION", lambda at: b"Nikon\0\x02\x10\0\0" + b"II*\0" + struct.pack("<I", 8) + ifd([(0x23, 7, pc)], 8))
        self.assertEqual(maker(nikon), {"sl": "優化校準", "st": "平面"})

    def test_focus_bracket(self):
        """對焦點：松下（比例）、Sony（像素＋參考大小）、富士（像素）；手動對焦不算；包圍曝光幾張"""
        def maker(b):
            return P["pic_maker"](b, P["pic_exif_more"](b))
        rat = struct.pack("<IIII", 3, 10, 7, 10)
        pana = mk_exif("Panasonic", lambda at: b"Panasonic\0\0\0" + ifd([(0x07, 3, 7), (0x45, 3, 4), (0x4D, 5, rat), (0x89, 3, 3)], at + 12))
        m = maker(pana)
        self.assertEqual((round(m["fp"][0], 2), round(m["fp"][1], 2), m["fp"][2:]), (.3, .7, (1, 1)))
        self.assertEqual(m["bk"], 5)
        mf = mk_exif("Panasonic", lambda at: b"Panasonic\0\0\0" + ifd([(0x07, 3, 2), (0x4D, 5, rat), (0x89, 3, 3)], at + 12))
        self.assertNotIn("fp", maker(mf))
        # 松下的特殊拍法（raw.pixls.us 的 S9 真實檔案 0xBB 是 0x1001 高解析模式）：pm 寫一句，照重要的順序只挑一個
        pm = lambda ents: maker(mk_exif("Panasonic", lambda at: b"Panasonic\0\0\0" + ifd(ents, at + 12))).get("pm")
        self.assertEqual(pm([(0xBB, 4, 0x1001)]), "高解析模式")
        self.assertEqual(pm([(0xBB, 4, 0x408)]), "景深合成")
        self.assertEqual(pm([(0xBB, 4, 0x04)]), "後對焦")
        self.assertEqual(pm([(0xBB, 4, 0x810)]), "6K 連拍")
        self.assertEqual(pm([(0xBB, 4, 0x48)]), "4K 連拍")
        self.assertEqual(pm([(0x9E, 3, 200)]), "HDR 合成")
        self.assertEqual(pm([(0xB4, 3, 2)]), "多重曝光")
        self.assertEqual(pm([(0xBD, 3, 3)]), "對焦包圍")
        self.assertIsNone(pm([(0xBB, 4, 0x01), (0x9E, 3, 0), (0xB4, 3, 1), (0xBD, 3, 0)]))   # 都沒開
        # 動態範圍：智慧動態範圍（0x79）、亮部陰影（0xAD，兩個有號數：亮部、陰影）；都是 0 不寫
        dr = lambda ents: maker(mk_exif("Panasonic", lambda at: b"Panasonic\0\0\0" + ifd(ents, at + 12))).get("dr")
        hs = lambda a, b_: struct.pack("<hh", a, b_)
        self.assertEqual(dr([(0xAD, 3, hs(-1, 2))]), "亮部陰影 亮部 −1、陰影 +2")
        self.assertEqual(dr([(0xAD, 3, hs(0, 3))]), "亮部陰影 陰影 +3")
        self.assertEqual(dr([(0x79, 3, 2), (0xAD, 3, hs(1, 0))]), "智慧動態範圍 標準、亮部陰影 亮部 +1")
        self.assertEqual(dr([(0x79, 3, 3)]), "智慧動態範圍 高")
        self.assertIsNone(dr([(0x79, 3, 0), (0xAD, 3, hs(0, 0))]))      # 你的五台松下都是這樣：不寫
        self.assertIsNone(dr([(0xAD, 3, hs(9, 0))]))                   # 超出範圍的怪值不寫
        # 照片真正的大小（0x4B／0x4C）：RW2 裡的預覽只有 1920 寬，高解析模式是 12000×8000
        rs = maker(mk_exif("Panasonic", lambda at: b"Panasonic\0\0\0" + ifd([(0x4B, 4, 12000), (0x4C, 4, 8000)], at + 12)))
        self.assertEqual(rs.get("rs"), (12000, 8000))
        sony = mk_exif("SONY", lambda at: b"SONY DSC \0\0\0" + ifd([(0x2027, 3, struct.pack("<HHHH", 6000, 4000, 1500, 1000))], at + 12))
        self.assertEqual(maker(sony), {"fp": (1500, 1000, 6000, 4000)})
        fuji = mk_exif("FUJIFILM", lambda at: b"FUJIFILM" + struct.pack("<I", 12) + ifd([(0x1031, 3, struct.pack("<HH", 300, 200)), (0x1100, 3, 1)], 12))
        self.assertEqual(maker(fuji), {"sl": "底片模擬", "fp": (300, 200, 0, 0), "bk": 1})
        # 動態範圍：手動（0x1402=1）看 0x1403、自動（0x1402=0）看 0x140B；100% 是預設不寫
        fuji = mk_exif("FUJIFILM", lambda at: b"FUJIFILM" + struct.pack("<I", 12) + ifd([(0x1402, 3, 1), (0x1403, 3, 400)], 12))
        self.assertEqual(maker(fuji), {"sl": "底片模擬", "fx": ["動態範圍 400%"]})
        fuji = mk_exif("FUJIFILM", lambda at: b"FUJIFILM" + struct.pack("<I", 12) + ifd([(0x1402, 3, 0), (0x140B, 3, 200)], 12))
        self.assertEqual(maker(fuji), {"sl": "底片模擬", "fx": ["動態範圍 自動 200%"]})
        fuji = mk_exif("FUJIFILM", lambda at: b"FUJIFILM" + struct.pack("<I", 12) + ifd([(0x1402, 3, 1), (0x1403, 3, 100)], 12))
        self.assertEqual(maker(fuji), {})                   # 只剩「底片模擬」這個標題時本來就不回

    def test_focal_and_afp(self):
        """等效焦距：用感光元件解析度算、沒有就查型號；對焦點照轉向換成轉正後的位置"""
        import math
        import re
        src = open(os.path.join(ROOT, "album.py"), encoding="utf-8").read()
        G = {"math": math, "re": re}
        for n in ast.parse(src).body:
            if (isinstance(n, ast.FunctionDef) and n.name in ("alb_crop", "alb_afp", "_rat")) or \
               (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "ALB_CROP"):
                exec(compile(ast.Module([n], []), "album.py", "exec"), G)   # noqa: S102
        crop, afp = G["alb_crop"], G["alb_afp"]
        # 一吋（13.2×8.8 mm）5472×3648：每公分 4145 點 → 約 2.73 倍
        t = {"fpx": (41454, 10), "fpy": (41454, 10), "fpu": 3, "pw": 5472, "ph": 3648}
        self.assertAlmostEqual(crop(t, {}), 2.73, places=1)
        self.assertEqual(crop({}, {"mk": "Panasonic", "md": "DC-S5M2X"}), 1.0)
        self.assertEqual(crop({}, {"mk": "Panasonic", "md": "DC-GH6"}), 2.0)
        self.assertEqual(crop({}, {"mk": "FUJIFILM", "md": "X-T5"}), 1.53)
        self.assertEqual(crop({}, {"mk": "FUJIFILM", "md": "GFX100S"}), .79)
        self.assertEqual(crop({}, {"mk": "SONY", "md": "ILCE-7M4"}), 1.0)
        self.assertEqual(crop({}, {"mk": "SONY", "md": "ILCE-6700"}), 1.53)
        self.assertEqual(crop({}, {"mk": "Canon", "md": "Canon EOS R7"}), 1.6)
        self.assertEqual(crop({}, {"mk": "Canon", "md": "Canon EOS R5"}), 1.0)
        self.assertIsNone(crop({}, {"mk": "Apple", "md": "iPhone 16 Pro"}))
        self.assertEqual(afp({}, {"fp": (.3, .7, 1, 1)}, 1, 0, 6000, 4000), [.3, .7, .1])
        self.assertEqual(afp({}, {"fp": (.3, .7, 1, 1)}, 6, 0, 6000, 4000), [.3, .3, .1])   # 轉 90 度：(1−y, x)
        self.assertEqual(afp({}, {"fp": (.3, .7, 1, 1)}, 1, 3, 6000, 4000), [.3, .3, .1])   # HEIC 的 irot 3＝順時針 90 度
        self.assertEqual(afp({"pw": 4032, "ph": 3024}, {}, 1, 0, 4032, 3024)is None, True)
        self.assertEqual(afp({"sa": [2016, 1512, 2217, 1330], "pw": 4032, "ph": 3024}, {}, 1, 0, 4032, 3024), None)   # 中間一大塊：不是對焦點
        self.assertEqual(afp({"sa": [1008, 756, 400, 300], "pw": 4032, "ph": 3024}, {}, 1, 0, 4032, 3024), [.25, .25, .099])
        self.assertEqual(afp({}, {"fp": (300, 200, 0, 0)}, 1, 0, 600, 400), [.5, .5, .1])


    def test_wb_shift_faces(self):
        """白平衡微調（松下 B 是正的要反過來、Canon、富士一格 20）和相機偵測到的臉"""
        def maker(b):
            return P["pic_maker"](b, P["pic_exif_more"](b))
        fd = struct.pack("<9H", 2, 160, 120, 40, 50, 80, 60, 20, 20)
        pana = mk_exif("Panasonic", lambda at: b"Panasonic\0\0\0" + ifd([(0x46, 8, struct.pack("<h", -2)), (0x47, 8, struct.pack("<h", 1)), (0x4E, 7, fd), (0x89, 3, 3), (0x9F, 3, 1)], at + 12))
        m = maker(pana)
        self.assertEqual(m["sh"], "e")                          # 電子快門
        self.assertEqual(m["ws"], [2, 1, "ab"])                 # 往琥珀 2、往綠 1
        self.assertEqual(m["fc"], [(160, 132.5, 52.0, 65.0), (80, 65.0, 26.0, 26.0)])   # 記的是眼睛：往下移一點、放大到整張臉
        self.assertEqual(m["fcr"], (320, -1))
        fuji = mk_exif("FUJIFILM", lambda at: b"FUJIFILM" + struct.pack("<I", 12) + ifd([(0x100A, 9, struct.pack("<ii", 40, -20)), (0x1050, 3, 3),
                       (0x4100, 3, 1), (0x4103, 3, struct.pack("<4H", 100, 200, 300, 500))], 12))
        m = maker(fuji)
        self.assertEqual(m["ws"], [2, -1, "rb"])
        self.assertEqual(m["sh"], "efc")                        # 電子前簾
        self.assertEqual(m["fc"], [(200, 350, 200, 300)])
        pi = struct.pack("<" + "h" * 14, 28, *([0] * 9), 0x83, 0, 3, -2)
        canon = mk_exif("Canon", lambda at: ifd([(0xA0, 3, pi)], at))
        self.assertEqual(maker(canon)["ws"], [3, -2, "ab"])
        zero = mk_exif("Panasonic", lambda at: b"Panasonic\0\0\0" + ifd([(0x46, 8, struct.pack("<h", 0)), (0x47, 8, struct.pack("<h", 0)), (0x89, 3, 3)], at + 12))
        self.assertNotIn("ws", maker(zero))
        src = open(os.path.join(ROOT, "album.py"), encoding="utf-8").read()
        G = {}
        for n in ast.parse(src).body:
            if isinstance(n, ast.FunctionDef) and n.name == "alb_faces":
                exec(compile(ast.Module([n], []), "album.py", "exec"), G)   # noqa: S102
        f = G["alb_faces"]
        self.assertEqual(f({}, {"fc": [(160, 120, 32, 48)], "fcr": (320, 240)}, 1, 0, 6000, 4000), [[.5, .5, .1, .2]])
        self.assertEqual(f({}, {"fc": [(80, 60, 32, 48)], "fcr": (320, 240)}, 6, 0, 6000, 4000), [[.75, .25, .2, .1]])   # 轉 90 度：寬高對調
        self.assertEqual(f({}, {"fc": [(160, 64, 32, 32)], "fcr": (320, -1)}, 1, 0, 6000, 4000), [[.5, .3, .1, .15]])   # 3:2：320×213
        self.assertIsNone(f({}, {"fc": [(0, 0, 0, 0)], "fcr": (320, 240)}, 1, 0, 6000, 4000))

    def test_canon_nikon_af(self):
        """Canon AFInfo2（畫面中間是原點、往上是正，對準的點用位元標）、Nikon Z 系列 AFInfo2（左上角原點）"""
        n = 3                                           # 三個點：左上、中間（對準）、右下（對準）
        w = [0, 2, n, n, 6000, 4000, 6000, 4000, *[200] * n, *[200] * n, -1000, 0, 1000, 1000, 0, -1000, 0b110, 0]
        cf = P["pic_canon_af"](struct.pack("<%dh" % len(w), *w), "<")
        self.assertEqual(cf, ([(3000, 2000, 6000, 4000, .05), (4000, 3000, 6000, 4000, .05)], None))
        w[-2:] = [0, 0b100]
        self.assertEqual(P["pic_canon_af"](struct.pack("<%dh" % len(w), *w), "<", eos=True),
                         ([(4000, 3000, 6000, 4000, .05)], "selected"))
        w[1] = 0
        self.assertIsNone(P["pic_canon_af"](struct.pack("<%dh" % len(w), *w), "<"))   # 手動對焦
        # R 系列新機（R8 Mark II、R5 Mark II 的真實資料）：「對準的點」全是 0，只寫「有效的點」1 個＝自己選的那個對焦框
        n = 1053                                        # R8 Mark II、R5 Mark II 有 1053 個點（超過 1024）
        z = [0] * (n - 1)
        w = [0, 2, n, 1, 6000, 4000, 6000, 4000, 300, *z, 300, *z, 36, *z, 462, *z, *[0] * ((n + 15) // 16)]
        cf = P["pic_canon_af"](struct.pack("<%dh" % len(w), *w), "<")
        self.assertEqual(cf, ([(3036, 1538, 6000, 4000, .075)], "area"))
        w[3] = 0
        self.assertIsNone(P["pic_canon_af"](struct.pack("<%dh" % len(w), *w), "<"))   # 沒有有效的點
        d = bytearray(0x50)
        d[:4], d[7] = b"0400", 1
        struct.pack_into(">6H", d, 0x3E, 8256, 5504, 2064, 4128, 500, 500)
        self.assertEqual(P["pic_nikon_af"](bytes(d), ">")[:4], (2064, 4128, 8256, 5504))
        d[7] = 0
        self.assertIsNone(P["pic_nikon_af"](bytes(d), ">"))   # 沒有座標（只有點的編號）

    def test_camera_clock(self):
        """相機時間：時區沒換的照手機換成當地時間；跟手機拍到很像的畫面兩組以上、差的時間一致，整台相機照手機調"""
        import bisect
        import calendar
        src = open(os.path.join(ROOT, "album.py"), encoding="utf-8").read()
        G = {"re": re, "time": time, "calendar": calendar, "bisect": bisect}
        for n in ast.parse(src).body:
            if (isinstance(n, ast.FunctionDef) and n.name in ("alb_clock", "alb_oz_s", "alb_is_phone")) or \
               (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("ALB_PHONE", "ALB_XPERIA")):
                exec(compile(ast.Module([n], []), "album.py", "exec"), G)   # noqa: S102
        ph = lambda i, dt, dh: {"i": i, "n": i, "dh": dh, "x": {"mk": "Apple", "md": "iPhone 16", "dt": dt, "oz": "+09:00"}}
        cam = lambda i, dt, dh, oz=None: {"i": i, "n": i, "dh": dh, "x": {"mk": "Panasonic", "md": "DC-S5M2X", "dt": dt, **({"oz": oz} if oz else {})}}
        out = G["alb_clock"]([ph("p1", "2026:05:01 10:00:00", "00ff00ff00ff00ff"), ph("p2", "2026:05:01 15:00:00", "ffff0000ffff0000"),
                              cam("c1", "2026:05:01 09:56:40", "00ff00ff00ff00fe"), cam("c2", "2026:05:01 14:56:45", "ffff0000ffff0001"),
                              cam("c3", "2026:05:01 12:00:00", "123456789abcdef0")])
        x = {o["i"]: o["x"] for o in out}
        self.assertEqual(x["c3"]["dt"], "2026:05:01 12:03:18")   # 慢 3 分 18 秒（兩組的中位數）
        self.assertEqual(x["c3"]["dtc"][0], 198)
        self.assertEqual(x["c3"]["oz"], "+09:00")
        self.assertEqual([o["i"] for o in out], ["c1", "p1", "c3", "p2", "c2"])
        out = G["alb_clock"]([ph("p1", "2026:05:01 10:00:00", None), cam("c1", "2026:05:01 09:10:00", None, "+08:00")])
        c = next(o for o in out if o["i"] == "c1")["x"]
        self.assertEqual((c["dt"], c["oz"], c["dtc"]), ("2026:05:01 10:10:00", "+09:00", [0, "2026:05:01 09:10:00", "+08:00"]))
        out = G["alb_clock"]([ph("p1", "2026:05:01 10:00:00", "00ff00ff00ff00ff"), cam("c1", "2026:05:01 09:56:40", "00ff00ff00ff00fe")])
        self.assertNotIn("dtc", out[1]["x"] if out[1]["i"] == "c1" else out[0]["x"])   # 只有一組：不調
        # 站在同一個位置拍很多張（煙火、演唱會）：每一對都很像，以前每一對又跟其他每一對比，260 張就要 10 秒，而且每次打開都重算
        many = [ph(f"p{k}", f"2026:05:01 19:{k:02d}:00", "00ff00ff00ff00ff") for k in range(60)] + \
               [cam(f"c{k}", f"2026:05:01 19:{k // 4:02d}:{k % 4 * 15:02d}", "00ff00ff00ff00ff") for k in range(200)]
        t0 = time.perf_counter()
        self.assertEqual(len(G["alb_clock"](many)), 260)
        self.assertLess(time.perf_counter() - t0, 3)

    def test_gps_timezone(self):
        """沒寫時區的照片（很多相機）：用定位附帶的世界標準時間算出時區，差 5 分鐘內才算"""
        src = open(os.path.join(ROOT, "album.py"), encoding="utf-8").read()
        tree = ast.parse(src)
        from datetime import datetime, timedelta
        G = {"datetime": datetime, "timedelta": timedelta}
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and n.name == "alb_gps_oz":
                exec(compile(ast.Module([n], []), "album.py", "exec"), G)   # noqa: S102
        oz = G["alb_gps_oz"]
        self.assertEqual(oz("2026:11:10 07:30:15", "2026:11:09", [(22, 1), (30, 1), (15, 1)]), "+09:00")
        self.assertEqual(oz("2026:07:01 10:00:00", "2026:07:01", [(14, 1), (30, 1), (2, 1)]), "-04:30")
        self.assertEqual(oz("2026:07:01 10:00:00", "2026:07:01", [(1, 1), (22, 1), (30, 1)]), "")   # 差 8 小時 37 分半：相機時間沒對準，不算
        self.assertEqual(oz("2026:07:01 10:00:00", None, None), "")

    def test_security_regressions(self):
        """安全回歸測試：暫存檔不跟隨符號連結、上傳檔名保留副檔名、HEIF／EXIF／XMP 邊界防護"""
        import io as _io
        import re as _re
        import secrets as _sec
        import stat as _stat
        import time as _time
        with open(os.path.join(ROOT, "album.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        G = {"os": os, "stat": _stat, "re": _re, "time": _time, "secrets": _sec}
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and n.name in ("alb_safe_open", "alb_safe_read", "alb_up_name"):
                exec(compile(ast.Module([n], []), "album.py", "exec"), G)   # noqa: S102
        with tempfile.TemporaryDirectory() as td:
            real = os.path.join(td, "real.bin")
            with open(real, "wb") as f:
                f.write(b"hello world")
            link = os.path.join(td, "link.bin")
            os.symlink(real, link)
            with self.assertRaises(OSError):
                G["alb_safe_open"](link)
            self.assertEqual(G["alb_safe_read"](real, 32), b"hello world")
            self.assertEqual(G["alb_safe_read"](real, 5), b"")
            self.assertTrue(G["alb_up_name"](td, "..mp4", ".mp4").endswith(".mp4"))
            self.assertTrue(G["alb_up_name"](td, "a" * 200 + ".jpg", ".jpg").endswith(".jpg"))
        # HEIF 超大偏移與上限、hvcC 截斷、XMP 無限大數值、Apple stops 夾限
        H = {"it": {1: {"t": "hvc1", "p": [], "ext": [(1 << 63, 10)], "cm": 0},
                    2: {"t": "hvc1", "p": [], "ext": [(0, 1000)], "cm": 0}}, "idat": b""}
        self.assertEqual(P["pic_heif_data"](_io.BytesIO(b"x" * 200), H, 1, cap=64), b"")
        self.assertEqual(P["pic_heif_data"](_io.BytesIO(b"x" * 200), H, 2, cap=64), b"")
        self.assertEqual(P["pic_hvcc_ps"](bytes([0] * 21 + [3, 1, 0, 0, 5, 0, 10]))[0], b"")
        self.assertIsNone(P["pic_gm_xmp"]('hdrgm:Version="1.0" hdrgm:GainMapMax="1e400"'))
        self.assertLessEqual(P["pic_apple_stops"](1.0, -1e9), 16.0)
        # 畸形 TIFF SubIFDs (0x014A) 不得拋出 struct.error
        bad_tiff = b"II*\x00\x08\x00\x00\x00\x01\x00\x4a\x01\x01\x00\x02\x00\x00\x00\x00\x00\x00\x00"
        self.assertIsInstance(list(P["pic_tiff_walk"](bad_tiff)), list)

    def test_audit_regressions(self):
        """相簿稽核回歸測試：HEIF imir/iden/ipma/grid/hvc1/iref、TIFF 多 SubIFD/RW2、MakerNote 記憶體上限、ICC/XMP/CR3 邊界"""
        import io as _io
        import zlib as _zlib

        # 1. HEIF imir 軸向（ISO/IEC 23008-12：axis=1 水平翻轉 hflip、axis=0 垂直翻轉 vflip）與 iden 衍生鏈、多 ipma 合併
        icc = P["pic_icc_make"]("p3")
        hvcc_min = bytes([1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 3, 0])
        props = [box(b"hvcC", hvcc_min), ispe(64, 64), box(b"imir", b"\x01"), box(b"imir", b"\x00"), box(b"colr", b"prof", icc)]
        ipco = box(b"ipco", *props)
        # 兩個 ipma：分別把 item 1 綁到 (1,2) 與 item 2 (iden -> 1) 綁到 (3,5)
        ipma1 = fbox(b"ipma", 0, 0, struct.pack(">I", 1) + struct.pack(">HB", 1, 2) + bytes([1, 2]))
        ipma2 = fbox(b"ipma", 0, 0, struct.pack(">I", 1) + struct.pack(">HB", 2, 2) + bytes([3, 5]))
        iprp = box(b"iprp", ipco, ipma1, ipma2)
        infe1 = fbox(b"infe", 2, 0, struct.pack(">HH", 1, 0) + b"hvc1\x00")
        infe2 = fbox(b"infe", 2, 0, struct.pack(">HH", 2, 0) + b"iden\x00")
        iinf = fbox(b"iinf", 0, 0, struct.pack(">H", 2) + infe1 + infe2)
        iref = fbox(b"iref", 0, 0, box(b"dimg", struct.pack(">HHH", 2, 1, 1)))
        pitm = fbox(b"pitm", 0, 0, struct.pack(">H", 2))
        meta_payload = b"\x00\x00\x00\x00" + pitm + iinf + iref + iprp
        H = P["pic_heif_meta"](meta_payload)
        self.assertEqual(H["pitm"], 2)
        self.assertEqual([t for t, _ in H["it"][1]["p"]], ["hvcC", "ispe"])
        self.assertEqual([t for t, _ in H["it"][2]["p"]], ["imir", "colr"])
        # iden 衍生鏈繼承色域
        self.assertEqual(P["pic_heif_colr"](H, 2)[0], icc)
        # 直接驗證 pic_heif_hevc 對大尺寸 hvc1、grid 預裁切畫布 DoS 拒絕，以及 imir 軸向
        vps_sps = bytes([1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 3, 1, 32, 0, 1, 0, 2, 0x40, 0x01])
        nal = struct.pack(">I", 4) + b"\x26\x01\xaf\x00"
        with tempfile.NamedTemporaryFile(suffix=".heic", delete=False) as tf:
            tf.write(nal)
            heic_tmp = tf.name
        try:
            H_big = {"pitm": 1, "it": {1: {"t": "hvc1", "p": [("hvcC", vps_sps), ("ispe", struct.pack(">III", 0, 20000, 20000))], "ext": [(0, len(nal))], "cm": 0}}, "ref": {}, "idat": b""}
            self.assertIsNone(P["pic_heif_hevc"](heic_tmp, H_big, 1))
            # grid 預裁切：2x2 的 6000x6000 瓦片（1.44 億像素 > 1 億上限）即使宣告輸出 100x100 也必須拒絕
            grid_hdr = bytes([0, 0, 1, 1]) + struct.pack(">HH", 100, 100)
            tile_p = [("hvcC", vps_sps), ("ispe", struct.pack(">III", 0, 6000, 6000))]
            H_grid = {"pitm": 5, "it": {
                1: {"t": "hvc1", "p": tile_p, "ext": [(0, len(nal))], "cm": 0},
                2: {"t": "hvc1", "p": tile_p, "ext": [(0, len(nal))], "cm": 0},
                3: {"t": "hvc1", "p": tile_p, "ext": [(0, len(nal))], "cm": 0},
                4: {"t": "hvc1", "p": tile_p, "ext": [(0, len(nal))], "cm": 0},
                5: {"t": "grid", "p": [], "ext": [(0, len(grid_hdr))], "cm": 1},
            }, "ref": {("dimg", 5): [1, 2, 3, 4]}, "idat": grid_hdr}
            self.assertIsNone(P["pic_heif_hevc"](heic_tmp, H_grid, 5))
            # imir 軸向：axis=1 -> hflip，axis=0 -> vflip
            H_m1 = {"pitm": 1, "it": {1: {"t": "hvc1", "p": [("hvcC", vps_sps), ("ispe", struct.pack(">III", 0, 64, 64)), ("imir", b"\x01")], "ext": [(0, len(nal))], "cm": 0}}, "ref": {}, "idat": b""}
            H_m0 = {"pitm": 1, "it": {1: {"t": "hvc1", "p": [("hvcC", vps_sps), ("ispe", struct.pack(">III", 0, 64, 64)), ("imir", b"\x00")], "ext": [(0, len(nal))], "cm": 0}}, "ref": {}, "idat": b""}
            self.assertEqual(P["pic_heif_hevc"](heic_tmp, H_m1, 1)["vf"], "hflip")
            self.assertEqual(P["pic_heif_hevc"](heic_tmp, H_m0, 1)["vf"], "vflip")
        finally:
            os.unlink(heic_tmp)

        # 2. 多個 SubIFD 不互蓋且支援 TIFF type 13 (IFD)
        s0_off = 34
        s1_off = 52
        ifd0 = struct.pack("<H", 1) + struct.pack("<HHII", 0x014A, 13, 2, 26) + struct.pack("<I", 0)
        sub_offs = struct.pack("<II", s0_off, s1_off)
        sub0 = struct.pack("<H", 1) + struct.pack("<HHII", 0x0100, 4, 1, 111) + struct.pack("<I", 0)
        sub1 = struct.pack("<H", 1) + struct.pack("<HHII", 0x0100, 4, 1, 222) + struct.pack("<I", 0)
        t_multi = b"II*\x00" + struct.pack("<I", 8) + ifd0 + sub_offs + sub0 + sub1
        walked = {}
        for kind, tag, typ, cnt, vo, end in P["pic_tiff_walk"](t_multi):
            walked.setdefault(kind, {})[tag] = struct.unpack_from(end + "I", t_multi, vo)[0] if typ == 4 else vo
        self.assertIn("s0", walked)
        self.assertIn("s1", walked)
        self.assertEqual(walked["s0"][0x0100], 111)
        self.assertEqual(walked["s1"][0x0100], 222)

        # 3. Panasonic RW2 超過 4 MiB 的內嵌 JPEG（tag 0x2E）可由 pic_raw_jpeg 讀出
        big_jpg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\x00" * (4 * 1024 * 1024 + 1024) + b"\xff\xd9"
        rw2_hdr = b"IIU\x00" + struct.pack("<I", 8) + struct.pack("<H", 1) + struct.pack("<HHII", 0x002E, 7, len(big_jpg), 26) + struct.pack("<I", 0)
        with tempfile.NamedTemporaryFile(suffix=".rw2", delete=False) as tf:
            tf.write(rw2_hdr + big_jpg)
            rw2_path = tf.name
        try:
            got = P["pic_raw_jpeg"](rw2_path)
            self.assertEqual(got, (26, len(big_jpg)))
        finally:
            os.unlink(rw2_path)

        # 4. MakerNote 大型未列管標籤不放大記憶體
        huge_mn = b"Panasonic\x00\x00\x00" + struct.pack("<H", 1) + struct.pack("<HHII", 0x9999, 7, 500000, 26) + b"\x00" * 500000
        tiff_mn = b"II*\x00\x08\x00\x00\x00" + huge_mn
        self.assertEqual(P["pic_maker"](tiff_mn, {"make": "Panasonic", "mkn": (8, len(huge_mn))}), {})

        # 5. ICC 截斷／缺片／錯誤壓縮方法防護
        # JPEG ICC 缺片（seq=1, tot=2）
        bad_j_icc = b"\xff\xd8\xff\xe2" + struct.pack(">H", 20) + b"ICC_PROFILE\x00\x01\x021234" + b"\xff\xd9"
        self.assertIsNone(P["pic_jpeg_icc"](bad_j_icc))
        # PNG iCCP 錯誤壓縮法（非 0）
        iccp_bad = b"icc\x00\x01" + _zlib.compress(b"abcd")
        png_bad = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", len(iccp_bad)) + b"iCCP" + iccp_bad + b"\x00\x00\x00\x00"
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tf.write(png_bad)
            png_path = tf.name
        with tempfile.NamedTemporaryFile(suffix=".webp", delete=False) as tf:
            tf.write(b"RIFF\x14\x00\x00\x00WEBPICCP\xff\xff\x00\x00abcd")
            webp_path = tf.name
        try:
            self.assertIsNone(P["pic_png_icc"](png_path))
            # WebP 截斷 chunk
            self.assertIsNone(P["pic_webp_icc"](webp_path))
        finally:
            os.unlink(png_path)
            os.unlink(webp_path)

        # 6. pic_sdr 清除超過 4 KiB 才出現 hdrgm 的 XMP APP1
        xmp_big = b"http://ns.adobe.com/xap/1.0/\x00" + (b" " * 5000) + b'<rdf:Description hdrgm:Version="1.0"/>'
        j_uhdr = b"\xff\xd8\xff\xe1" + struct.pack(">H", len(xmp_big) + 2) + xmp_big + b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\x00\xff\xd9"
        sdr_out = P["pic_sdr"](j_uhdr)
        self.assertNotIn(b"hdrgm", sdr_out)
        self.assertTrue(sdr_out.startswith(b"\xff\xd8") and sdr_out.endswith(b"\xff\xd9"))

        # 7. CR3 超大 64-bit box size 不得拋出 OverflowError
        cr3_bad = b"\x00\x00\x00\x18ftypcrx \x00\x00\x00\x01crx isom\x00\x00\x00\x01moov\xff\xff\xff\xff\xff\xff\xff\xff"
        self.assertEqual(P["pic_cr3_jpeg"](_io.BytesIO(cr3_bad), len(cr3_bad)), [])
        with tempfile.NamedTemporaryFile(suffix=".cr3", delete=False) as tf:
            tf.write(cr3_bad)
            cr3_path = tf.name
        try:
            self.assertIsNone(P["pic_raw_jpeg"](cr3_path))
        finally:
            os.unlink(cr3_path)


def shot(c, code, want, timeout=90):
    deadline, ps = time.time() + timeout, {}
    while time.time() < deadline:
        c.request("GET", f"/a/{code}/m")
        ps = {p["n"]: p for p in json.loads(c.getresponse().read())["photos"]}
        if want(ps):
            return ps
        time.sleep(0.5)
    raise AssertionError(f"等太久：{ps}")


def sof_sampling(jpg):
    """JPEG 每個顏色通道的取樣（0x11＝全彩、0x22＝顏色只留四分之一）"""
    i = 2
    while i + 4 <= len(jpg):
        mk, ln = jpg[i + 1], struct.unpack(">H", jpg[i + 2:i + 4])[0]
        if mk in (0xC0, 0xC1, 0xC2):
            n = jpg[i + 9]
            return [jpg[i + 11 + 3 * k] for k in range(n)]
        i += 2 + ln
    return []


def get(c, path):
    c.request("GET", path)
    r = c.getresponse()
    return r.status, r.read()


@unittest.skipUnless(shutil.which("ffmpeg"), "沒有 ffmpeg")
class PhotoRaw(unittest.TestCase):
    """相機原始檔、空拍機（2026-12-09 使用者給的 Ricoh GR IV、DJI Mavic 3 樣本）：用組出來的小檔測，不放真照片"""

    @staticmethod
    def dng(path):
        """仿 DNG：s0 是感光元件原始資料（無損 JPEG、比較大），s1 是一般看得到的預覽 JPEG"""
        lossless = b"\xff\xd8\xff\xc3\x00\x0b\x0e\x0f\xa0\x17\x70\x01\x01\x11\x00" + b"\x00" * 200000
        preview = b"\xff\xd8\xff\xc0\x00\x11\x08\x0f\x30\x17\x30\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01" + b"\x00" * 50000 + b"\xff\xd9"

        def ifd(tags):
            return struct.pack("<H", len(tags)) + b"".join(struct.pack("<HHI", t, ty, c) + v for t, ty, c, v in tags) + struct.pack("<I", 0)
        n0 = 2 + 1 * 12 + 4
        sub_at = 8 + n0
        s0_at = sub_at + 8
        s0_n = 7
        s1_at = s0_at + 2 + s0_n * 12 + 4
        s1_n = 3
        data_at = s1_at + 2 + s1_n * 12 + 4
        raw_at = data_at
        pv_at = raw_at + len(lossless)
        ifd0 = ifd([(0x014A, 4, 2, struct.pack("<I", sub_at))])
        s0 = ifd([(0x00FE, 4, 1, struct.pack("<I", 0)), (0x0100, 4, 1, struct.pack("<I", 6000)), (0x0101, 4, 1, struct.pack("<I", 4000)),
                  (0x0106, 3, 1, struct.pack("<HH", 32803, 0)), (0x0111, 4, 1, struct.pack("<I", raw_at)),
                  (0x0117, 4, 1, struct.pack("<I", len(lossless))), (0xC620, 3, 2, struct.pack("<HH", 5990, 3990))])
        s1 = ifd([(0x00FE, 4, 1, struct.pack("<I", 1)), (0x0111, 4, 1, struct.pack("<I", pv_at)), (0x0117, 4, 1, struct.pack("<I", len(preview)))])
        b = b"II*\x00" + struct.pack("<I", 8) + ifd0 + struct.pack("<II", s0_at, s1_at) + s0 + s1 + lossless + preview
        with open(path, "wb") as f:
            f.write(b)
        return b, pv_at, len(preview)

    def test_dng_skips_lossless_raw(self):
        """GR IV：感光元件原始資料是無損 JPEG、比預覽大，不能被當成預覽（以前整張讀不出來，變成 4×3）"""
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.dng")
            b, pv_at, pv_n = self.dng(p)
            self.assertEqual(P["pic_raw_jpeg"](p), (pv_at, pv_n))
            self.assertEqual(P["pic_raw_size"](b), (5990, 3990))     # 照片資訊寫感光元件的大小（DJI 以前寫成預覽的 960×720）

    @staticmethod
    def ricoh_mkn(tone):
        """理光（GR III／IV）的製造商資料：「RICOH\\0」＋位元組順序＋Pentax 格式的 IFD；影像控制在 0x004F"""
        return b"RICOH\x00II" + struct.pack("<H", 1) + struct.pack("<HHIHH", 0x004F, 3, 1, tone, 0) + struct.pack("<I", 0)

    def test_ricoh_image_control(self):
        """GR IV 的 JPEG（EXIF 的 MakerNote）和 DNG（DNGPrivateData）都讀得到影像控制；表上沒有的數值不寫"""
        mkn = self.ricoh_mkn(257)
        self.assertEqual(P["pic_maker"](b"II*\x00" + mkn, {"make": "RICOH IMAGING COMPANY, LTD.", "mkn": (4, len(mkn))}), {"sl": "影像控制", "st": "鮮豔"})
        self.assertEqual(P["pic_maker"](b"II*\x00" + self.ricoh_mkn(33027), {"mkn": (4, len(mkn))}), {"sl": "影像控制", "st": "高對比"})
        self.assertEqual(P["pic_maker"](b"II*\x00" + self.ricoh_mkn(999), {"mkn": (4, len(mkn))}), {})
        # DNG：IFD0 的 DNGPrivateData（0xC634）開頭就是「RICOH」
        tiff = b"II*\x00" + struct.pack("<I", 8) + struct.pack("<H", 1) + struct.pack("<HHII", 0xC634, 1, len(mkn), 26) + struct.pack("<I", 0) + mkn
        more = P["pic_exif_more"](tiff)
        self.assertEqual(more.get("mkn"), (26, len(mkn)))
        self.assertEqual(P["pic_maker"](tiff, more).get("st"), "鮮豔")

    def test_drone(self):
        """DJI 空拍機的 XMP：離起飛點、鏡頭角度（海拔照片定位裡已經有，不重複讀）"""
        xmp = (b'<rdf:Description drone-dji:AbsoluteAltitude="+1910.114" drone-dji:RelativeAltitude="+195.500"\n'
               b'   drone-dji:GimbalPitchDegree="-16.90" drone-dji:GpsLatitude="+43.7"/>')
        self.assertEqual(P["pic_drone"](xmp), {"ra": 195.5, "gp": -16.9})
        self.assertEqual(P["pic_drone"](b"<drone-dji:RelativeAltitude>+12.3</drone-dji:RelativeAltitude>"), {"ra": 12.3})
        self.assertEqual(P["pic_drone"](b"nothing here"), {})
        self.assertEqual(P["pic_drone"](b'drone-dji:RelativeAltitude="+99999"'), {})     # 不合理的值不放

    def test_drone_speed(self):
        """DJI 的 FlightXSpeed／FlightYSpeed 是水平兩個方向（公尺／秒），合起來是水平速度 sp；只有一個方向或不合理就不放"""
        xmp = (b'<rdf:Description drone-dji:FlightXSpeed="+3.0" drone-dji:FlightYSpeed="-4.0" drone-dji:FlightZSpeed="+1.2"'
               b' drone-dji:RelativeAltitude="+31.965"/>')
        self.assertEqual(P["pic_drone"](xmp), {"ra": 32.0, "sp": 5.0})
        self.assertEqual(P["pic_drone"](b'<drone-dji:FlightXSpeed>0.0</drone-dji:FlightXSpeed><drone-dji:FlightYSpeed>-0.1</drone-dji:FlightYSpeed>'), {"sp": 0.1})
        self.assertEqual(P["pic_drone"](b'drone-dji:FlightXSpeed="+3.0"'), {})
        self.assertEqual(P["pic_drone"](b'drone-dji:FlightXSpeed="+300.0" drone-dji:FlightYSpeed="0"'), {})


class PhotoAlbum(Server):
    ENV = {"SENTINEL_ALB_E": "0", "SENTINEL_ALB_DIR": ROOT_DIR, "SENTINEL_ALB_GEO": "http://127.0.0.1:9/none", "SENTINEL_ALB_WX": "http://127.0.0.1:9/none", "SENTINEL_ALB_WX2": "http://127.0.0.1:9/none"}

    @classmethod
    def setUpClass(cls):
        d = os.path.join(ROOT_DIR, "色彩")
        os.makedirs(d, exist_ok=True)
        # 用固定的全範圍 JPEG 色塊，避免測試原圖先被不同版本的 FFmpeg RGB 轉換染色。
        patches = []
        for r, g, b in PATCH:
            y = .299 * r + .587 * g + .114 * b
            patches.append((round(y), round(128 + (b - y) / 1.772), round(128 + (r - y) / 1.402)))
        planes = b"".join(b"".join(bytes([px[i]]) * 96 for px in patches) * 96 for i in range(3))
        jpg = ff("-f", "rawvideo", "-pix_fmt", "yuvj444p", "-s", "768x96", "-i", "-", "-q:v", "1", "-f", "image2pipe", "-c:v", "mjpeg", "-", data=planes)
        with open(os.path.join(d, "p3.jpg"), "wb") as f:                     # 手機的 Display P3
            f.write(P["pic_icc_put"](jpg, P["pic_icc_make"]("p3")))
        t = (b"II*\0" + struct.pack("<I", 8) + struct.pack("<H", 1) + struct.pack("<HHII", 0x8769, 4, 1, 26) + b"\0\0\0\0"
             + struct.pack("<H", 2) + struct.pack("<HHII", 0xA001, 3, 1, 0xFFFF) + struct.pack("<HHII", 0xA005, 4, 1, 26 + 30) + b"\0\0\0\0"
             + struct.pack("<H", 1) + struct.pack("<HHI", 1, 2, 4) + b"R03\0" + b"\0\0\0\0")
        app1 = b"Exif\0\0" + t
        with open(os.path.join(d, "_DSC0001.jpg"), "wb") as f:              # 相機設 Adobe RGB：沒放描述檔，只在 EXIF 標
            f.write(jpg[:2] + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + jpg[2:])
        with open(os.path.join(d, "P1000001.RW2"), "wb") as f:              # Panasonic 原始檔（同名的 JPEG 也在）
            f.write(rw2(jpg))
        with open(os.path.join(d, "P1000001.JPG"), "wb") as f:
            f.write(jpg)
        with open(os.path.join(d, "P1000002.RW2"), "wb") as f:              # 只有原始檔
            f.write(rw2(jpg))
        with open(os.path.join(d, "srgb.jpg"), "wb") as f:                  # 一般照片：沒放描述檔（sRGB）
            f.write(jpg)
        lw, lh = 4096, 512                                                  # 左半黑白一條一條（縮小一半要變成亮灰 188，不是暗灰 128）、右半紅色
        lines = b"".join(b"".join(((b"\xff\xff\xff" if x % 2 == 0 else b"\0\0\0") if x < lw // 2 else bytes((200, 30, 60))) for x in range(lw)) for _ in range(lh))
        with open(os.path.join(d, "lines.png"), "wb") as f:
            f.write(ff("-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{lw}x{lh}", "-i", "-", "-f", "image2pipe", "-c:v", "png", "-", data=lines))
        # 暗部黑灰相間，縮小一半後 Adobe RGB 與 sRGB 的結果不同。
        dark = bytes((0, 0, 0, 32, 32, 32)) * (4096 * 64 // 2)
        png = ff("-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "4096x64", "-i", "-", "-f", "image2pipe", "-c:v", "png", "-", data=dark)
        profile = b"iCCPAdobe RGB\0\0" + zlib.compress(P["pic_icc_make"]("adobe"))
        chunk = struct.pack(">I", len(profile) - 4) + profile + struct.pack(">I", zlib.crc32(profile))
        Path(d, "adobe-lines.png").write_bytes(png[:33] + chunk + png[33:])
        # HEIC：2×2 拼圖（左上紅、右上綠、左下藍、右下白），轉 90 度，Apple 的增益圖（一片灰 128）
        tiles = [hevc(c, "256x256") for c in ("red", "lime", "blue", "white")]
        gmv = hevc("gray", "256x256", gray=True)
        icc = P["pic_icc_make"]("p3")
        props = [box(b"hvcC", tiles[0][0]), ispe(256, 256), ispe(512, 512), box(b"irot", b"\x01"),
                 box(b"colr", b"prof", icc), box(b"hvcC", gmv[0]), fbox(b"auxC", 0, 0, P["PIC_APPLE_GM"].encode() + b"\0"), box(b"hvcC", tiles[1][0]),
                 box(b"hvcC", tiles[2][0]), box(b"hvcC", tiles[3][0])]
        items = [(1, b"hvc1", tiles[0][1]), (2, b"hvc1", tiles[1][1]), (3, b"hvc1", tiles[2][1]), (4, b"hvc1", tiles[3][1]),
                 (5, b"grid", bytes([0, 0, 1, 1]) + struct.pack(">HH", 512, 512)), (6, b"hvc1", gmv[1]), (7, b"Exif", apple_exif(1.0255, 0.0016857))]
        assoc = {1: [1, 2], 2: [8, 2], 3: [9, 2], 4: [10, 2], 5: [3, 4, 5], 6: [6, 2, 4, 7]}
        with open(os.path.join(d, "IMG_0001.HEIC"), "wb") as f:
            f.write(heif(items, 5, [(b"dimg", 5, [1, 2, 3, 4]), (b"auxl", 6, [5]), (b"cdsc", 7, [5])], props, assoc, idat_items=(5,)))
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(ROOT_DIR, ignore_errors=True)

    def album(self, c, folder):
        c.request("POST", "/api/album", body=json.dumps({"action": "add", "private": False, "dir": folder}), headers={"X-Token": TOKEN})
        return next(x for x in json.loads(c.getresponse().read())["list"] if x["dir"] == folder)["code"]

    def test_color(self):
        """WebP 沿用原有的 ΔE < 2 標準，4:4:4 JPEG 備援仍須 < 1，移除 ICC 的對照組應超過 3。"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        code = self.album(c, "色彩")
        ps = shot(c, code, lambda ps: {"p3.jpg", "_DSC0001.jpg", "IMG_0001.HEIC", "P1000001.JPG", "P1000002.RW2"} <= set(ps) and all("qs" in p for p in ps.values()))
        self.assertEqual(ps["p3.jpg"]["cs"], "Display P3")
        self.assertEqual(ps["_DSC0001.jpg"]["cs"], "Adobe RGB")
        src = patches_rgb()
        for name, space in (("p3.jpg", "p3"), ("_DSC0001.jpg", "adobe")):
            st, big = get(c, f"/a/{code}/i/{ps[name]['i']}/l")
            self.assertEqual(st, 200)
            is_wp = big[:4] == b"RIFF" and big[8:12] == b"WEBP"
            icc_out = P["pic_webp_icc"](big) if is_wp else P["pic_jpeg_icc"](big)
            self.assertEqual(P["pic_icc_name"](icc_out), {"p3": "Display P3", "adobe": "Adobe RGB"}[space])
            out = ff("-f", "webp_pipe" if is_wp else "mjpeg", "-i", "-", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-", data=big)
            a, b = mean_patches(src, 768, 96), mean_patches(out, 768, 96)
            worst = max(de(lab(x, space), lab(y, space)) for x, y in zip(a, b))
            strip = max(de(lab(x, space), lab(y, "srgb")) for x, y in zip(a, b))   # 以前：描述檔被丟掉，瀏覽器當 sRGB 看
            print(f"\n  {name}：色差 {worst:.2f}（以前丟掉描述檔 {strip:.1f}）", end="")
            self.assertLess(worst, 2.0 if is_wp else 1.0, f"{name} 色差 {worst:.2f}")
            self.assertGreater(strip, 3)

    def test_sdr_webp_srgb(self):
        """SDR 大小圖優先 WebP，沒放描述檔的一般照片也要標 sRGB。"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        code = self.album(c, "色彩")
        ps = shot(c, code, lambda ps: "srgb.jpg" in ps and "qs" in ps["srgb.jpg"])
        st, big = get(c, f"/a/{code}/i/{ps['srgb.jpg']['i']}/l")
        self.assertEqual(st, 200)
        webp = b"libwebp " in subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True).stdout
        self.assertEqual(big[8:12] == b"WEBP", webp)
        st, xl = get(c, f"/a/{code}/i/{ps['srgb.jpg']['i']}/x")
        self.assertEqual(st, 200)
        self.assertEqual(xl[8:12] == b"WEBP", webp)
        if not webp:
            self.assertEqual(len(set(sof_sampling(big))), 1)
        for b in (big, get(c, f"/a/{code}/i/{ps['srgb.jpg']['i']}/s")[1]):
            is_wp = b[:4] == b"RIFF" and b[8:12] == b"WEBP"
            icc = P["pic_webp_icc"](b) if is_wp else P["pic_jpeg_icc"](b)
            self.assertTrue(icc, "沒有標 sRGB")
            self.assertEqual(P["pic_icc_name"](icc), "")              # 名稱是 sRGB：照片資訊不寫色彩空間
        self.assertNotIn("cs", ps["srgb.jpg"])

    @unittest.skipUnless((os.cpu_count() or 1) >= 4, "線性光縮小只在 4 核以上的主機開")
    def test_linear_scale(self):
        """照光線比例縮小：黑白細條紋縮一半是亮灰（約 188），不是暗灰 128；紅色不能偏（以前 ffmpeg 6.1 一律報錯、退回一般縮小）"""
        if b"zscale" not in subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True).stdout:
            self.skipTest("ffmpeg 沒有 zscale")
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        code = self.album(c, "色彩")
        ps = shot(c, code, lambda ps: "lines.png" in ps and "qs" in ps["lines.png"])
        _, big = get(c, f"/a/{code}/i/{ps['lines.png']['i']}/l")
        out = ff("-f", "webp_pipe" if big[8:12] == b"WEBP" else "mjpeg", "-i", "-", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-", data=big)
        w = len(out) // 3 // 256
        self.assertEqual(w, 2048)

        def px(x):
            o = (128 * w + x) * 3
            return out[o:o + 3]
        gray, red = px(w // 4), px(w * 3 // 4)
        self.assertTrue(all(170 <= v <= 200 for v in gray), f"條紋縮小後 {list(gray)}（線性光約 188、一般縮小 128）")
        for v, want in zip(red, (200, 30, 60)):
            self.assertLessEqual(abs(v - want), 6, f"紅色變成 {list(red)}")

        _, big = get(c, f"/a/{code}/i/{ps['adobe-lines.png']['i']}/l")
        self.assertEqual(P["pic_icc_name"](P["pic_webp_icc" if big[8:12] == b"WEBP" else "pic_jpeg_icc"](big)), "Adobe RGB")
        rgb = ff("-f", "webp_pipe" if big[8:12] == b"WEBP" else "mjpeg", "-i", "-", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-", data=big)
        pos = (16 * 2048 + 1024) * 3
        mid = rgb[pos:pos + 3]
        expected = round(32 * 0.5 ** (256 / 563))
        self.assertEqual(len(mid), 3)
        for v in mid:
            self.assertLessEqual(abs(v - expected), 1, list(mid))

    def test_redo_old(self):
        """以前做法做的小圖大圖：網址版本沒有 c6，背景會重做、做好網址就換（舊的照常給人看）"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        code = self.album(c, "色彩")
        ps = shot(c, code, lambda ps: "srgb.jpg" in ps and "qs" in ps["srgb.jpg"] and ps["srgb.jpg"]["v"].endswith("c6"))
        cache = os.path.join(self.tmp.name, "data", "album-cache")
        for fn in os.listdir(cache):
            if fn.endswith("-c6.jpg"):
                os.remove(os.path.join(cache, fn))
        c.request("GET", f"/a/{code}/m")
        old = {p["n"]: p for p in json.loads(c.getresponse().read())["photos"]}["srgb.jpg"]
        st, _ = get(c, f"/a/{code}/i/{old['i']}/l")
        self.assertEqual(st, 200)                                         # 舊的照常給人看
        if old["v"].endswith("c6"):
            return                                                        # 背景已經重做好了（很快的機器）
        ps = shot(c, code, lambda ps: ps["srgb.jpg"]["v"].endswith("c6"))
        self.assertEqual(ps["srgb.jpg"]["v"], old["v"] + "c6")

    def test_heic_grid_hdr(self):
        """HEIC：拼圖拼對、轉向對、Display P3、Apple 增益圖換成 Ultra HDR（倍數跟原檔一樣）"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        code = self.album(c, "色彩")
        ps = shot(c, code, lambda ps: "qs" in ps.get("IMG_0001.HEIC", {}))
        p = ps["IMG_0001.HEIC"]
        self.assertEqual(p["cs"], "Display P3")
        st = P["pic_apple_stops"](1.0255, 0.0016857)
        self.assertAlmostEqual(p["hdr"], round(st, 2))
        for size in ("l", "x"):
            status, hdr = get(c, f"/a/{code}/i/{p['i']}/{size}?gain=1")
            self.assertEqual(status, 200)
            self.assertTrue(P["alb_has_gain"](hdr))
            status, _ = get(c, f"/a/{code}/i/{ps['srgb.jpg']['i']}/{size}?gain=1")
            self.assertEqual(status, 422)
        _, big = get(c, f"/a/{code}/i/{p['i']}/l")
        out = ff("-f", "mjpeg", "-i", "-", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-", data=big)
        self.assertEqual(len(out), 512 * 512 * 3)

        def px(x, y):
            o = (y * 512 + x) * 3
            return out[o:o + 3]
        # 逆時針轉 90 度：右上（綠）到左上、右下（白）到右上、左上（紅）到左下、左下（藍）到右下
        tl, tr, bl, br = px(128, 128), px(384, 128), px(128, 384), px(384, 384)
        self.assertGreater(tl[1], 200)
        self.assertLess(tl[0], 80)
        self.assertGreater(min(tr), 200)
        self.assertGreater(bl[0], 200)
        self.assertLess(bl[1], 80)
        self.assertGreater(br[2], 200)
        self.assertLess(br[0], 80)
        imgs = P["pic_mpf_imgs"](big)
        self.assertEqual(len(imgs), 1)
        sec = big[imgs[0][0]:sum(imgs[0])]
        g = P["pic_iso_meta"](P["pic_jpeg_iso"](sec))
        self.assertAlmostEqual(g["mx"], st, places=3)
        gm = ff("-f", "mjpeg", "-i", "-", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-", data=sec)
        v = sorted(gm)[len(gm) // 2]
        # 增益圖一片 128：Apple 算出來的倍數，跟 Ultra HDR 反算的一樣
        x = 128 / 255
        lin = ((x + 0.099) / 1.099) ** (1 / 0.45)
        apple = 1 + (2 ** st - 1) * lin
        self.assertLess(abs(2 ** (v / 255 * g["mx"]) / apple - 1), 0.05)
        _, small = get(c, f"/a/{code}/i/{p['i']}/s")
        self.assertEqual(P["pic_mpf_imgs"](small), [])                      # 小圖不帶增益圖

    def test_raw(self):
        """相機原始檔：同名的 JPEG 在就收在它底下（標 RW2），只有原始檔的用相機的預覽做小圖"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        code = self.album(c, "色彩")
        ps = shot(c, code, lambda ps: "qs" in ps.get("P1000002.RW2", {}))
        self.assertNotIn("P1000001.RW2", ps)
        self.assertEqual(ps["P1000001.JPG"]["rw"], "RW2")
        self.assertEqual(ps["P1000002.RW2"]["rw"], "RW2")
        st, s = get(c, f"/a/{code}/i/{ps['P1000002.RW2']['i']}/s")
        self.assertEqual(st, 200)
        self.assertTrue(s[:2] == b"\xff\xd8" or (s[:4] == b"RIFF" and s[8:12] == b"WEBP"))


if __name__ == "__main__":
    unittest.main()
