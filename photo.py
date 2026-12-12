# ruff: noqa: F821
"""照片解碼的細節（相簿用，`pic_` 開頭）：
- 色彩：讀出照片的色彩描述檔（ICC），做小圖大圖時照原樣放回去；沒放描述檔、只在 EXIF 標 Adobe RGB 的相機照片補上 Adobe RGB
- HEIC／HEIF：自己拆拼圖（iPhone 的照片是 512×512 一塊一塊），交給 ffmpeg 解 HEVC 再拼回來（ffmpeg 6 打不開 HEIC）
- HDR：iPhone（HEIC／JPEG）的增益圖、Android Ultra HDR、ISO 21496-1，做成大圖時一起帶著（Ultra HDR JPEG：XMP＋ISO＋MPF）
- 相機原始檔：取出相機放在裡面的全尺寸 JPEG 預覽
sentinel.py 用 include("photo.py") 載入（在 album.py 前面），跟它共用同一組變數"""

import math as _pm
import struct
import threading
import zlib as _pz

# ── 色彩描述檔（ICC） ──
PIC_PRIM = {                                       # 原色和白點（CIE xy）
    "p3": ((0.680, 0.320), (0.265, 0.690), (0.150, 0.060)),
    "adobe": ((0.640, 0.330), (0.210, 0.710), (0.150, 0.060)),
    "2020": ((0.708, 0.292), (0.170, 0.797), (0.131, 0.046)),
    "srgb": ((0.640, 0.330), (0.300, 0.600), (0.150, 0.060)),
}
PIC_D65 = (0.3127, 0.3290)
PIC_D50 = (0.9642, 1.0, 0.8249)
PIC_CSN = {"p3": "Display P3", "adobe": "Adobe RGB", "2020": "Rec. 2020", "srgb": "sRGB"}
PIC_ICC = {}


def _m3(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _inv3(m):
    a, b, c = m[0]
    d, e, f = m[1]
    g, h, i = m[2]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return [[(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
            [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
            [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]]


def _xyz(xy):
    return [xy[0] / xy[1], 1.0, (1 - xy[0] - xy[1]) / xy[1]]


def pic_rgb2xyz50(name):
    """這組原色換成 D50 的 XYZ（Bradford，ICC 規定的做法）"""
    p = PIC_PRIM[name]
    cols = [_xyz(c) for c in p]
    m = [[cols[j][i] for j in range(3)] for i in range(3)]
    w = _xyz(PIC_D65)
    s = [sum(r * w2 for r, w2 in zip(row, w)) for row in _inv3(m)]
    m = [[m[i][j] * s[j] for j in range(3)] for i in range(3)]
    return _m3(pic_chad(), m)


def pic_chad():
    ba = [[0.8951, 0.2664, -0.1614], [-0.7502, 1.7135, 0.0367], [0.0389, -0.0685, 1.0296]]
    ws, wd = _xyz(PIC_D65), PIC_D50
    cs = [sum(ba[i][k] * ws[k] for k in range(3)) for i in range(3)]
    cd = [sum(ba[i][k] * wd[k] for k in range(3)) for i in range(3)]
    d = [[cd[i] / cs[i] if i == j else 0 for j in range(3)] for i in range(3)]
    return _m3(_inv3(ba), _m3(d, ba))


def _s15(v):
    return struct.pack(">i", int(round(v * 65536)))


def pic_icc_make(name):
    """自己做一份 ICC v4 的描述檔（Display P3、Adobe RGB）"""
    if name in PIC_ICC:
        return PIC_ICC[name]
    m = pic_rgb2xyz50(name)

    def mluc(s):
        u = s.encode("utf-16-be")
        return b"mluc\0\0\0\0" + struct.pack(">II", 1, 12) + b"enUS" + struct.pack(">II", len(u), 28) + u

    def xyz(v):
        return b"XYZ \0\0\0\0" + b"".join(_s15(x) for x in v)
    if name == "adobe":
        trc = b"para\0\0\0\0" + struct.pack(">HH", 0, 0) + _s15(563 / 256)
    elif name == "2020":                           # Rec.709／2020 的曲線
        trc = b"para\0\0\0\0" + struct.pack(">HH", 3, 0) + b"".join(_s15(x) for x in (1 / 0.45, 1 / 1.099, 0.099 / 1.099, 1 / 4.5, 0.081))
    else:                                          # sRGB 那條曲線（Display P3 也用這條）
        trc = b"para\0\0\0\0" + struct.pack(">HH", 3, 0) + b"".join(_s15(x) for x in (2.4, 1 / 1.055, 0.055 / 1.055, 1 / 12.92, 0.04045))
    tags = [(b"desc", mluc(PIC_CSN[name])), (b"cprt", mluc("No copyright, use freely")), (b"wtpt", xyz(PIC_D50)),
            (b"chad", b"sf32\0\0\0\0" + b"".join(_s15(x) for r in pic_chad() for x in r)),
            (b"rXYZ", xyz([m[0][0], m[1][0], m[2][0]])), (b"gXYZ", xyz([m[0][1], m[1][1], m[2][1]])),
            (b"bXYZ", xyz([m[0][2], m[1][2], m[2][2]])), (b"rTRC", trc), (b"gTRC", trc), (b"bTRC", trc)]
    off = 128 + 4 + 12 * len(tags)
    table, body, seen = [], b"", {}
    for sig, data in tags:
        if data in seen:
            table.append((sig, *seen[data]))
            continue
        while (off + len(body)) % 4:
            body += b"\0"
        seen[data] = (off + len(body), len(data))
        table.append((sig, off + len(body), len(data)))
        body += data
    while len(body) % 4:
        body += b"\0"
    size = off + len(body)
    hdr = (struct.pack(">I", size) + b"\0\0\0\0" + struct.pack(">I", 0x04300000) + b"mntrRGB XYZ " + struct.pack(">6H", 2024, 1, 1, 0, 0, 0)
           + b"acsp" + b"\0" * 24 + struct.pack(">I", 0) + b"".join(_s15(x) for x in PIC_D50) + b"\0" * 4 + b"\0" * 16 + b"\0" * 28)
    out = hdr + struct.pack(">I", len(tags)) + b"".join(s + struct.pack(">II", o, n) for s, o, n in table) + body
    PIC_ICC[name] = out
    return out


def pic_icc_name(icc):
    """描述檔叫什麼（給網頁看的）：sRGB 回空字串"""
    if not icc or len(icc) < 132:
        return ""
    try:
        n = struct.unpack(">I", icc[128:132])[0]
        for i in range(min(n, 64)):
            sig, o, ln = struct.unpack(">4sII", icc[132 + i * 12:144 + i * 12])
            if sig != b"desc":
                continue
            t = icc[o:o + ln]
            if t[:4] == b"mluc":
                cnt, rs = struct.unpack(">II", t[8:16])
                if cnt:
                    sl, so = struct.unpack(">II", t[20:28])
                    s = t[so:so + sl].decode("utf-16-be", "replace")
                else:
                    s = ""
            elif t[:4] == b"desc":
                cnt = struct.unpack(">I", t[8:12])[0]
                s = t[12:12 + cnt].split(b"\0")[0].decode("latin-1")
            else:
                s = ""
            s = s.strip()
            low = s.lower()
            if "srgb" in low or "iec61966" in low:
                return ""
            if "p3" in low:
                return "Display P3"
            if "adobe" in low or "1998" in low:
                return "Adobe RGB"
            if "2020" in low:
                return "Rec. 2020"
            if "prophoto" in low or "romm" in low:
                return "ProPhoto RGB"
            return s[:40]
    except (struct.error, ValueError):
        pass
    return ""


def pic_jpeg_segs(b, limit=None):
    """JPEG 的每一段：(標記, 內容開始, 內容結束)，到 SOS 為止"""
    if len(b) < 4 or b[:2] != b"\xff\xd8":
        return
    p, n = 2, len(b) if limit is None else min(len(b), limit)
    while p + 4 <= n and b[p] == 0xFF:
        mk = b[p + 1]
        if mk == 0xFF:
            p += 1
            continue
        if mk in (0x00, 0xD9):
            return
        if mk in (0xD8, 0x01) or 0xD0 <= mk <= 0xD7:
            p += 2
            continue
        ln = struct.unpack(">H", b[p + 2:p + 4])[0]
        if ln < 2 or p + 2 + ln > n:
            return
        yield mk, p + 4, p + 2 + ln
        if mk == 0xDA:
            return
        p += 2 + ln


def pic_jpeg_icc(b):
    """JPEG 裡的 ICC（APP2 ICC_PROFILE，可能分好幾段）"""
    parts, tot = {}, None
    for mk, s, e in pic_jpeg_segs(b):
        if mk == 0xE2 and e >= s + 14 and b[s:s + 12] == b"ICC_PROFILE\0":
            seq, n = b[s + 12], b[s + 13]
            if not (1 <= seq <= n) or (tot is not None and n != tot):
                return None
            tot = n
            parts[seq] = b[s + 14:e]
    return b"".join(parts[k] for k in range(1, tot + 1)) if tot and len(parts) == tot else None


def pic_icc_put(jpeg, icc):
    """把 ICC 放進 ffmpeg 做出來的 JPEG 或 WebP（拿掉原本的，補上色彩描述檔）"""
    if jpeg and jpeg[:4] == b"RIFF" and jpeg[8:12] == b"WEBP":
        return pic_webp_icc_put(jpeg, icc)
    if not jpeg or jpeg[:2] != b"\xff\xd8":
        return jpeg
    keep, at = [], 2
    for mk, s, e in pic_jpeg_segs(jpeg):
        if mk == 0xE0 and at == s - 4:
            at = e
        if mk == 0xE2 and jpeg[s:s + 12] == b"ICC_PROFILE\0":
            keep.append((s - 4, e))
    chunks, p = [], 0
    for s, e in keep:
        chunks.append(jpeg[p:s])
        p = e
    chunks.append(jpeg[p:])
    out = b"".join(chunks)
    at -= sum(e - s for s, e in keep if s < at)
    if not icc:
        return out
    n = (len(icc) + 65518) // 65519
    if n > 255:
        return out
    segs = []
    for i in range(n):
        c = icc[i * 65519:(i + 1) * 65519]
        segs.append(b"\xff\xe2" + struct.pack(">H", 2 + 14 + len(c)) + b"ICC_PROFILE\0" + bytes([i + 1, n]) + c)
    return out[:at] + b"".join(segs) + out[at:]


def pic_png_icc(path):
    try:
        with open(path, "rb") as f:
            b = f.read(1 << 20)
    except OSError:
        return None
    if len(b) < 20 or b[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    p = 8
    while p + 12 <= len(b):
        ln, typ = struct.unpack(">I4s", b[p:p + 8])
        if p + 12 + ln > len(b):
            return None
        if typ == b"iCCP":
            d = b[p + 8:p + 8 + ln]
            z = d.find(b"\0")
            if z < 0 or z + 2 >= len(d) or d[z + 1] != 0:
                return None
            try:
                dec = _pz.decompressobj()
                out = dec.decompress(d[z + 2:], (2 << 20) + 1)
                return out if dec.eof and len(out) <= (2 << 20) and not dec.unconsumed_tail else None
            except (_pz.error, ValueError):
                return None
        if typ in (b"IDAT", b"IEND"):
            return None
        p += 12 + ln
    return None


def pic_webp_icc(path):
    if isinstance(path, (bytes, bytearray)):
        b = bytes(path[:1 << 20])
    else:
        try:
            with open(path, "rb") as f:
                b = f.read(1 << 20)
        except OSError:
            return None
    if len(b) < 12 or b[:4] != b"RIFF" or b[8:12] != b"WEBP":
        return None
    p = 12
    while p + 8 <= len(b):
        typ, ln = b[p:p + 4], struct.unpack("<I", b[p + 4:p + 8])[0]
        if p + 8 + ln > len(b):
            return None
        if typ == b"ICCP":
            return b[p + 8:p + 8 + ln]
        if typ in (b"VP8 ", b"VP8L", b"ANIM"):
            return None
        p += 8 + ln + (ln & 1)
    return None


def pic_webp_icc_put(webp, icc):
    """把 ICC 色彩描述檔寫進 WebP（補上 VP8X 標頭與 ICCP 區塊，保留廣色域）"""
    if not webp or not icc or len(webp) < 20 or webp[:4] != b"RIFF" or webp[8:12] != b"WEBP":
        return webp
    chunks, p = [], 12
    while p + 8 <= len(webp):
        typ, ln = webp[p:p + 4], struct.unpack("<I", webp[p + 4:p + 8])[0]
        end = p + 8 + ln
        if end > len(webp):
            return webp
        chunks.append((typ, webp[p + 8:end]))
        p = end + (ln & 1)
    if not chunks:
        return webp
    iccp = b"ICCP" + struct.pack("<I", len(icc)) + icc + (b"\x00" if len(icc) & 1 else b"")
    pack = lambda t, d: t + struct.pack("<I", len(d)) + d + (b"\x00" if len(d) & 1 else b"")
    t0, d0 = chunks[0]
    if t0 == b"VP8X" and len(d0) == 10:
        vp8x = bytes([d0[0] | 0x20]) + d0[1:]
        body = pack(b"VP8X", vp8x) + iccp + b"".join(pack(t, d) for t, d in chunks[1:] if t != b"ICCP")
    elif t0 == b"VP8 " and len(d0) >= 10 and d0[3:6] == b"\x9d\x01\x2a":
        w, h = struct.unpack("<HH", d0[6:10])
        w, h = (w & 0x3FFF), (h & 0x3FFF)
        if not w or not h:
            return webp
        vp8x = bytes([0x20, 0, 0, 0]) + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
        body = pack(b"VP8X", vp8x) + iccp + b"".join(pack(t, d) for t, d in chunks if t != b"ICCP")
    elif t0 == b"VP8L" and len(d0) >= 5 and d0[0] == 0x2F:
        bits = struct.unpack("<I", d0[1:5])[0]
        w, h, alpha = (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1, 0x10 if (bits >> 28) & 1 else 0
        vp8x = bytes([0x20 | alpha, 0, 0, 0]) + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
        body = pack(b"VP8X", vp8x) + iccp + b"".join(pack(t, d) for t, d in chunks if t != b"ICCP")
    else:
        return webp
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WEBP" + body


# ── TIFF（EXIF）的每一格：給相機專屬資訊、色彩空間、Apple 的 HDR 數值用 ──
def pic_tiff_walk(b, base=0, e=None, off=None, depth=0, kind="0", _vis=None, _bud=None, max_end=None):
    """走過 TIFF 的 IFD：產生 (哪一層, 標籤, 型別, 個數, 值在 b 的位置)；e 是位元組順序"""
    if e is None:
        if len(b) < base + 8 or b[base:base + 2] not in (b"II", b"MM"):
            return
        e = "<" if b[base:base + 2] == b"II" else ">"
        off = struct.unpack_from(e + "I", b, base + 4)[0]
    if _vis is None:
        _vis, _bud = set(), [2048]
    seen = 0
    while off and depth < 6 and seen < 4 and _bud[0] > 0:
        p0 = base + off
        if (p0, kind) in _vis or not 0 <= p0 < len(b) - 2:
            return
        _vis.add((p0, kind))
        n = struct.unpack_from(e + "H", b, p0)[0]
        if n > 1024 or p0 + 2 + n * 12 > len(b):
            return
        sub_done = set()
        for i in range(n):
            if _bud[0] <= 0:
                return
            _bud[0] -= 1
            p = p0 + 2 + i * 12
            tag, typ, cnt = struct.unpack_from(e + "HHI", b, p)
            sz = TIFF_SZ.get(typ, 0) * cnt
            vo = p + 8 if sz <= 4 else base + struct.unpack_from(e + "I", b, p + 8)[0]
            lim = max_end if (max_end is not None and tag == 0x2E and typ == 7) else len(b)
            if not sz or vo < 0 or vo + sz > lim:
                continue
            yield kind, tag, typ, cnt, vo, e
            sub = {0x8769: "x", 0x8825: "g", 0xA005: "i"}.get(tag)
            if sub and typ in (4, 13) and sub not in sub_done and vo + 4 <= len(b):
                sub_done.add(sub)
                yield from pic_tiff_walk(b, base, e, struct.unpack_from(e + "I", b, vo)[0], depth + 1, sub, _vis, _bud, max_end)
            elif tag == 0x014A and kind == "0" and typ in (4, 13) and "s" not in sub_done:    # SubIFDs（相機原始檔的大圖在這裡）
                sub_done.add("s")
                for j in range(min(cnt, 8)):
                    if vo + 4 * j + 4 <= len(b):
                        yield from pic_tiff_walk(b, base, e, struct.unpack_from(e + "I", b, vo + 4 * j)[0], depth + 1, f"s{j}", _vis, _bud, max_end)
        if kind not in ("0", "1", "2", "3"):
            return
        p = p0 + 2 + n * 12
        off = struct.unpack_from(e + "I", b, p)[0] if p + 4 <= len(b) else 0
        seen += 1
        kind = str(seen)


def pic_tval(b, typ, cnt, vo, e):
    """一格的值（數字、分數變小數、文字）"""
    if typ == 2:
        return b[vo:vo + cnt].split(b"\0")[0].decode("utf-8", "replace").strip()
    if typ in (5, 10):
        r = [struct.unpack_from(e + ("II" if typ == 5 else "ii"), b, vo + 8 * j) for j in range(min(cnt, 16))]
        r = [x / y if y else 0.0 for x, y in r]
    elif typ in (3, 8):
        r = list(struct.unpack_from(e + ("H" if typ == 3 else "h") * min(cnt, 64), b, vo))
    elif typ in (4, 9, 13):
        r = list(struct.unpack_from(e + ("I" if typ in (4, 13) else "i") * min(cnt, 64), b, vo))
    elif typ == 11:
        r = list(struct.unpack_from(e + "f" * min(cnt, 64), b, vo))
    elif typ == 12:
        r = list(struct.unpack_from(e + "d" * min(cnt, 64), b, vo))
    elif typ in (1, 6, 7):
        return b[vo:vo + cnt]
    else:
        return None
    return r[0] if len(r) == 1 else r


def pic_exif_more(b):
    """EXIF 裡 album.py 沒讀的：色彩空間、Apple 的 HDR 數值、製造商資料（MakerNote）的位置"""
    out = {}
    for kind, tag, typ, cnt, vo, e in pic_tiff_walk(b):
        if kind == "x" and tag == 0xA001:
            out["csp"] = pic_tval(b, typ, cnt, vo, e)
        elif kind == "i" and tag == 0x0001:
            out["iop"] = pic_tval(b, typ, cnt, vo, e)
        elif kind == "x" and tag == 0x927C:
            out["mkn"] = (vo, cnt)
        elif kind == "0" and tag == 0x010F:
            out["make"] = pic_tval(b, typ, cnt, vo, e)
        elif kind == "0" and tag == 0xC634 and "mkn" not in out and b[vo:vo + 6] == b"RICOH\0":
            out["mkn"] = (vo, cnt)                         # 理光的 DNG：製造商資料放在 DNGPrivateData
    mk = out.get("mkn")
    if mk and b[mk[0]:mk[0] + 9] == b"Apple iOS":         # Apple：「Apple iOS\0」＋版本＋位元組順序，IFD 的位置從 MakerNote 開頭算
        s = mk[0]
        e = "<" if b[s + 12:s + 14] == b"II" else ">"
        for kind, tag, typ, cnt, vo, e2 in pic_tiff_walk(b, s, e, 14, 1, "a"):
            if tag in (0x21, 0x30):
                v = pic_tval(b, typ, cnt, vo, e2)
                if isinstance(v, (int, float)):
                    out[f"a{tag}"] = float(v)
    return out


# ── 製造商資料（MakerNote）：相機的風格設定；標籤和數值照 ExifTool 整理的表，表上沒有的一律不寫 ──
PIC_PANA_ST = {0: "自動", 1: "標準或自訂", 2: "鮮豔", 3: "自然", 4: "單色", 5: "風景", 6: "人像", 8: "Cinelike D", 9: "Cinelike V",
               11: "L.單色", 12: "Like709", 15: "L.單色D", 17: "V-Log", 18: "Cinelike D2"}
PIC_PANA_IS = {2: "光學防手震", 3: "關", 5: "光學防手震・追焦", 6: "機身防手震", 7: "機身防手震・追焦",
               9: "機身＋鏡頭防手震", 10: "機身＋鏡頭防手震・追焦", 11: "機身＋鏡頭防手震", 12: "機身＋鏡頭防手震・追焦"}   # Dual I.S.／Dual I.S. 2
PIC_PANA_AF = {1: "自動對焦", 2: "手動對焦", 4: "自動對焦", 5: "連續對焦", 6: "單次對焦", 7: "連續對焦", 8: "彈性對焦"}   # 5 是 G9II、S5II 這些新機的連續對焦
PIC_PANA_SUB = {1: "人（眼、臉、身體）", 2: "動物", 3: "人（眼、臉）", 4: "動物身體", 5: "動物（眼、身體）", 6: "汽車", 7: "機車",
                8: "汽車", 9: "機車", 10: "火車", 11: "火車", 12: "飛機", 13: "飛機"}
PIC_PANA_MF = {1: "黃色濾鏡", 2: "橘色濾鏡", 3: "紅色濾鏡", 4: "綠色濾鏡"}
PIC_PANA_PM = {0x1001: "高解析模式", 0x408: "景深合成", 0x04: "後對焦", 0x810: "6K 連拍", 0x820: "6K 連拍",
               0x18: "4K 連拍", 0x28: "4K 連拍", 0x48: "4K 連拍"}   # VideoBurstMode（0xBB）：松下的特殊拍法
PIC_PANA_BK = {1: 3, 2: 3, 3: 5, 4: 5, 5: 7, 6: 7}    # 包圍曝光：幾張
PIC_PANA_GR = {1: "粒子 弱", 2: "粒子 標準", 3: "粒子 強"}
PIC_FUJI_FM = {0x000: "PROVIA／標準", 0x100: "F1 攝影棚人像", 0x110: "F1a 攝影棚人像 加強飽和", 0x120: "ASTIA／柔和",
               0x130: "F1c 攝影棚人像 加強銳利", 0x300: "F3 攝影棚人像 Ex", 0x200: "Velvia／鮮豔", 0x400: "Velvia", 0x500: "PRO Neg. Std",
               0x501: "PRO Neg. Hi", 0x600: "經典正片 CLASSIC CHROME", 0x700: "ETERNA／電影", 0x800: "經典負片 CLASSIC Neg.",
               0x900: "ETERNA 漂白效果", 0xa00: "懷舊負片 NOSTALGIC Neg.", 0xb00: "REALA ACE", 0xc00: "FORTE CHROME"}
PIC_FUJI_BW = {0x300: "單色", 0x301: "單色＋紅色濾鏡", 0x302: "單色＋黃色濾鏡", 0x303: "單色＋綠色濾鏡", 0x310: "棕褐色",
               0x500: "ACROS", 0x501: "ACROS＋紅色濾鏡", 0x502: "ACROS＋黃色濾鏡", 0x503: "ACROS＋綠色濾鏡"}
PIC_FUJI_GR = {16: "粒子 弱・小", 32: "粒子 弱", 48: "粒子 強・小", 64: "粒子 強"}
PIC_FUJI_CC = {32: "色彩效果 弱", 64: "色彩效果 強"}
PIC_SONY_ST = {"Standard": "標準", "Vivid": "鮮豔", "Portrait": "人像", "Landscape": "風景", "Sunset": "日落", "Nightview": "夜景",
               "BW": "黑白", "Neutral": "中性", "Clear": "清晰", "Deep": "深色", "Light": "淺色", "Autumnleaves": "秋葉",
               "Sepia": "棕褐色", "VV2": "VV2", "FL": "FL", "IN": "IN", "SH": "SH", "Real": "真實", "AdobeRGB": "Adobe RGB"}
PIC_CANON_ST = {0x81: "標準", 0x82: "人像", 0x83: "風景", 0x84: "中性", 0x85: "忠實", 0x86: "單色", 0x87: "自動", 0x88: "細緻",
                0x21: "使用者自訂 1", 0x22: "使用者自訂 2", 0x23: "使用者自訂 3",
                0x41: "下載的風格 1", 0x42: "下載的風格 2", 0x43: "下載的風格 3",   # 從 Canon 官網下載、裝進相機的風格
                0x01: "標準", 0x02: "人像", 0x03: "高飽和度", 0x04: "Adobe RGB", 0x05: "低飽和度", 0x06: "色彩矩陣 1", 0x07: "色彩矩陣 2"}   # 舊機
PIC_NIKON_CR = {"DREAM", "MORNING", "POP", "SUNDAY", "SOMBER", "DRAMATIC", "SILENCE", "BLEACHED", "MELANCHOLIC", "PURE", "DENIM", "TOY",
                "SEPIA", "BLUE", "RED", "PINK", "CHARCOAL", "GRAPHITE", "BINARY", "CARBON"}   # 創意優化校準：相機寫的字沒人整理過，不當成自訂
PIC_NIKON_ST = {"STANDARD": "標準", "NEUTRAL": "中性", "VIVID": "鮮豔", "MONOCHROME": "單色", "PORTRAIT": "人像",
                "LANDSCAPE": "風景", "FLAT": "平面", "AUTO": "自動", "RICH TONE PORTRAIT": "豐富色調人像",
                "FLAT MONOCHROME": "平面單色", "DEEP TONE MONOCHROME": "深色調單色"}


# 理光 GR III／IV 的影像控制（ImageTone，照 ExifTool；33024 起是 GR IV Monochrome，自訂 1～3 也寫 33024，分不出來）
PIC_RICOH_ST = {256: "標準", 257: "鮮豔", 258: "單色", 259: "柔和單色", 260: "硬調單色", 261: "高反差黑白", 262: "正片",
                263: "漂白效果", 264: "復古", 265: "HDR 色調", 266: "交叉沖印", 267: "負片",
                33024: "標準或自訂", 33025: "紮實", 33026: "柔和", 33027: "高對比", 33028: "粗顆粒", 33029: "HDR 色調"}


PIC_PANA_SH = {0: "m", 1: "e", 2: "efc"}               # 快門種類（照 ExifTool）：m 機械、e 電子、efc 電子前簾
PIC_FUJI_SH = {0: "m", 1: "e", 2: "e", 3: "efc"}
PIC_NIKON_SH = {0: "m", 16: "e", 48: "efc", 64: "e", 80: "m", 81: "efc", 96: "e"}


PIC_MKN_TAGS = {
    "pana": {0x07, 0x1A, 0x44, 0x45, 0x46, 0x47, 0x4B, 0x4C, 0x4D, 0x4E, 0x51, 0x79, 0x89, 0x9E, 0x9F, 0xAC, 0xAD, 0xB4, 0xBB, 0xBD, 0xD2, 0xD4, 0xE9, 0xF1, 0xF3, 0xF4, 0xF5},
    "fuji": {0x1002, 0x1003, 0x1005, 0x100A, 0x1031, 0x1047, 0x1048, 0x1050, 0x1100, 0x1401, 0x1402, 0x1403, 0x140B, 0x4100, 0x4103},
    "sony": {0x2027, 0xB020, 0xB021},
    "canon": {0x04, 0x26, 0x3C, 0x95, 0xA0},
    "nikon": {0x23, 0x34, 0xB7},
    "ricoh": {0x4F},
    "apple": {0x2D},
}


def pic_nikon_style(d):
    """Nikon 的 PictureControlData：內建的寫名字；自己存的寫「自訂（以○○為基礎）」；創意優化校準、認不得的不寫"""
    if d[:2] not in (b"01", b"02", b"03"):
        return None
    o, ob = (8, 28) if d[:2] == b"03" else (4, 24)
    pc = d[o:o + 20].split(b"\0")[0].decode("ascii", "replace").strip().upper()
    pb = d[ob:ob + 20].split(b"\0")[0].decode("ascii", "replace").strip().upper()   # PictureControlBase：自己存的是從哪個改的
    if pc in PIC_NIKON_ST:
        return PIC_NIKON_ST[pc]
    if pc and pc not in PIC_NIKON_CR and pb in PIC_NIKON_ST and pb != pc:
        return f"自訂（以{PIC_NIKON_ST[pb]}為基礎）"
    return None


def pic_mkn_walk(b, more):
    """製造商資料從哪裡開始走：回傳 (哪一家, 走法, 偏移的基準)；認不得的回 None"""
    mk = more.get("mkn")
    make = (more.get("make") or "").upper()
    if not mk or len(b) < 8:
        return None
    s = mk[0]
    e0 = "<" if b[:2] == b"II" else ">"
    if b[s:s + 9] == b"Panasonic":
        return "pana", pic_tiff_walk(b, 0, e0, s + 12, 1, "m"), (0, e0)
    if b[s:s + 8] == b"FUJIFILM":
        return "fuji", pic_tiff_walk(b, s, "<", struct.unpack_from("<I", b, s + 8)[0], 1, "m"), (s, "<")
    if b[s:s + 6] == b"Nikon\0" and b[s + 10:s + 12] in (b"II", b"MM"):
        e = "<" if b[s + 10:s + 12] == b"II" else ">"
        return "nikon", pic_tiff_walk(b, s + 10, e, struct.unpack_from(e + "I", b, s + 14)[0], 1, "m"), (s + 10, e)
    if b[s:s + 9] in (b"SONY DSC ", b"SONY CAM "):
        return "sony", pic_tiff_walk(b, 0, e0, s + 12, 1, "m"), (0, e0)
    if b[s:s + 6] == b"RICOH\0" and b[s + 6:s + 8] in (b"II", b"MM"):   # GR III／IV：「RICOH\0」＋位元組順序，IFD 從開頭算第 8 個位元組
        e = "<" if b[s + 6:s + 8] == b"II" else ">"
        return "ricoh", pic_tiff_walk(b, s, e, 8, 1, "m"), (s, e)
    if b[s:s + 10] == b"Apple iOS\0" and b[s + 12:s + 14] in (b"II", b"MM"):   # iPhone：「Apple iOS\0」＋版本＋位元組順序，IFD 從第 14 個位元組，偏移從製造商資料開頭算
        e = "<" if b[s + 12:s + 14] == b"II" else ">"
        return "apple", pic_tiff_walk(b, s, e, 14, 1, "m"), (s, e)
    if b[s:s + 8] == b"OLYMPUS\0" and b[s + 8:s + 10] in (b"II", b"MM"):   # Olympus／OM：偏移從製造商資料開頭算
        e = "<" if b[s + 8:s + 10] == b"II" else ">"
        return "olympus", pic_tiff_walk(b, s, e, 12, 1, "m"), (s, e)
    if b[s:s + 12] == b"OM SYSTEM\0\0\0" and b[s + 12:s + 14] in (b"II", b"MM"):
        e = "<" if b[s + 12:s + 14] == b"II" else ">"
        return "olympus", pic_tiff_walk(b, s, e, 16, 1, "m"), (s, e)
    if make.startswith("CANON"):
        return "canon", pic_tiff_walk(b, 0, e0, s, 1, "m"), (0, e0)
    return None


def pic_maker(b, more):
    """回傳 {"sl": 這家怎麼叫, "st": 風格, "fx": [效果], "lut": LUT, "is": 防手震, "af": 對焦, "sub": 辨識, "ln": 鏡頭}；讀不到的不放"""
    mk = more.get("mkn")
    if not mk or len(b) < 8:
        return {}
    s, n = mk
    v, raw = {}, {}
    try:
        got = pic_mkn_walk(b, more)
        if not got or got[0] not in PIC_MKN_TAGS:
            return {}
        name, walk, _ = got
        e0 = "<" if b[:2] == b"II" else ">"
        want = PIC_MKN_TAGS[name]
        tot_b = 0
        for kind, tag, typ, cnt, vo, e in walk:
            if tag not in want:
                continue
            sz = TIFF_SZ.get(typ, 0) * cnt
            if vo + sz > s + n + (1 << 16):   # 跑出製造商資料太遠的不算
                continue
            if tag in (0x26, 0x3C, 0xB7) and name in ("canon", "nikon"):   # 對焦點的整段資料（比 pic_tval 讀的 64 格長）
                if sz <= (64 << 10) and tot_b + sz <= (256 << 10):
                    raw[tag] = (b[vo:vo + sz], e)
                    tot_b += sz
                continue
            if typ in (1, 2, 6, 7) and (cnt > 4096 or tot_b + cnt > (256 << 10)):
                continue
            v[tag] = (typ, pic_tval(b, typ, cnt, vo, e))
            if typ in (1, 2, 6, 7):
                tot_b += cnt
    except (struct.error, IndexError, ValueError):
        return {}

    def num(tag, typs=(3, 4, 8, 9)):
        t = v.get(tag)
        return t[1] if t and t[0] in typs and isinstance(t[1], int) else None

    def txt(tag):
        t = v.get(tag)
        return t[1].strip() if t and t[0] == 2 and isinstance(t[1], str) else ""

    def arr(tag, e):                                   # 一串 16 位元整數（有的相機標成 undefined，自己拆）
        t = v.get(tag)
        if not t:
            return []
        if isinstance(t[1], bytes):
            return list(struct.unpack_from(e + "H" * (len(t[1]) // 2), t[1]))
        return t[1] if isinstance(t[1], list) else [t[1]] if isinstance(t[1], int) else []

    def s16(n):
        return n - 65536 if isinstance(n, int) and n > 32767 else n
    out, fx, kv = {}, [], None
    if name == "pana":
        out["sl"] = "相片風格"
        st = num(0x89)
        if st in PIC_PANA_ST:
            out["st"] = PIC_PANA_ST[st]
        if st in (4, 11, 15):                          # 單色才有濾鏡、粒子
            if num(0xAC) in PIC_PANA_MF:
                fx.append(PIC_PANA_MF[num(0xAC)])
            if num(0xD2) in PIC_PANA_GR:
                fx.append(PIC_PANA_GR[num(0xD2)])
        luts = []
        for nt, ot in ((0xF1, 0xF3), (0xF4, 0xF5)):
            ln, op = txt(nt), v.get(ot)
            op = op[1] if op else None
            op = op[0] if isinstance(op, bytes) and len(op) == 1 else op if isinstance(op, int) else None   # int8u 讀出來是位元組
            if ln and op:
                luts.append(f"{ln[:40]} {op}%" if op != 100 else ln[:40])
        if luts:
            out["lut"] = "＋".join(luts)
        if num(0x1A) in PIC_PANA_IS:
            out["is"] = PIC_PANA_IS[num(0x1A)]
        if num(0x07) in PIC_PANA_AF:
            out["af"] = PIC_PANA_AF[num(0x07)]
        if num(0xE9) in PIC_PANA_SUB:
            out["sub"] = PIC_PANA_SUB[num(0xE9)]
        if num(0xD4) == 1:
            out["hlg"] = 1
        kv = num(0x44)
        if txt(0x51):
            out["ln"] = txt(0x51)[:80]
        t = v.get(0x4D)                                # AFPointPosition：對焦點（0～1 的比例），手動對焦不算
        if num(0x07) != 2 and t and t[0] == 5 and isinstance(t[1], list) and len(t[1]) == 2:
            out["fp"] = (t[1][0], t[1][1], 1, 1)
        if num(0x9F) in PIC_PANA_SH:                   # ShutterType：機械、電子、電子前簾
            out["sh"] = PIC_PANA_SH[num(0x9F)]
        iw, ih = num(0x4B), num(0x4C)                  # PanasonicImageWidth／Height：照片真正的大小（RW2 裡的預覽只有 1920 寬）
        if isinstance(iw, int) and isinstance(ih, int) and 64 <= iw <= 65535 and 64 <= ih <= 65535:
            out["rs"] = (iw, ih)
        bf = s16(num(0xBD))                            # 特殊拍法（只挑一個）：高解析、景深合成…；HDR（0x9E）、多重曝光（0xB4＝2）、對焦包圍（0xBD）
        pm = PIC_PANA_PM.get(num(0xBB)) or ("HDR 合成" if num(0x9E) else "多重曝光" if num(0xB4) == 2 else "對焦包圍" if bf else None)
        if pm:
            out["pm"] = pm
        dr = []                                        # 動態範圍：智慧動態範圍（0x79）、亮部陰影（0xAD：亮部、陰影各 −5～+5）
        if num(0x79) in (1, 2, 3):
            dr.append("智慧動態範圍 " + "低標高"[num(0x79) - 1].replace("標", "標準"))
        hs = [s16(n) for n in arr(0xAD, e0)][:2]
        if len(hs) == 2 and all(isinstance(n, int) and -5 <= n <= 5 for n in hs) and any(hs):
            sg = lambda n: f"{'+' if n > 0 else '−'}{abs(n)}"
            dr.append("亮部陰影 " + "、".join(f"{t} {sg(n)}" for t, n in zip(("亮部", "陰影"), hs) if n))
        if dr:
            out["dr"] = "、".join(dr)
        if num(0x45) in PIC_PANA_BK:                   # BracketSettings：包圍曝光幾張
            out["bk"] = PIC_PANA_BK[num(0x45)]
        ab, gm = s16(num(0x46)), s16(num(0x47))        # WBShiftAB（正的往藍）、WBShiftGM（正的往綠）
        if isinstance(ab, int) and isinstance(gm, int) and (ab or gm) and abs(ab) <= 9 and abs(gm) <= 9:
            out["ws"] = [-ab, gm, "ab"]
        fd = arr(0x4E, e0)                             # FaceDetInfo：幾張臉，每張 X、Y 和寬、高（寬 320、高照照片比例的畫面）
        if fd and 0 < fd[0] <= 5 and len(fd) >= 1 + 4 * fd[0]:
            # 拿使用者 S5IIX 的照片核對過：X、Y 是眼睛（跟對焦點同一點），框比整張臉小一點：往下移一點、放大 1.3 倍才包住額頭到下巴
            out["fc"] = [(f[0], f[1] + f[3] * .25, f[2] * 1.3, f[3] * 1.3) for f in (fd[1 + 4 * k:5 + 4 * k] for k in range(fd[0]))]
            out["fcr"] = (320, -1)
    elif name == "fuji":
        out["sl"] = "底片模擬"
        sat = num(0x1003)
        if sat in PIC_FUJI_BW:
            out["st"] = PIC_FUJI_BW[sat]
        elif num(0x1401) in PIC_FUJI_FM:
            out["st"] = PIC_FUJI_FM[num(0x1401)]
        if num(0x1047) in PIC_FUJI_GR:
            fx.append(PIC_FUJI_GR[num(0x1047)])
        if num(0x1048) in PIC_FUJI_CC:
            fx.append(PIC_FUJI_CC[num(0x1048)])
        dr = num(0x1403) if num(0x1402) == 1 else num(0x140B) if num(0x1402) == 0 else None   # 動態範圍：手動、自動各寫在不同格；100% 是預設不寫
        if dr in (200, 400):
            fx.append(f"動態範圍 {'自動 ' if num(0x1402) == 0 else ''}{dr}%")
        kv = num(0x1005) if num(0x1002) == 0xFF0 else None   # 富士只有白平衡設成「色溫」時才寫
        t = v.get(0x1031)                              # FocusPixel：對焦點（照片的像素位置）
        if t and t[0] == 3 and isinstance(t[1], list) and len(t[1]) == 2:
            out["fp"] = (t[1][0], t[1][1], 0, 0)
        if num(0x1050) in PIC_FUJI_SH:                 # ShutterType
            out["sh"] = PIC_FUJI_SH[num(0x1050)]
        if num(0x1100) == 1:                           # AutoBracketing
            out["bk"] = 1
        t = v.get(0x100A)                              # WhiteBalanceFineTune：紅、藍各偏多少（一格是 20）
        if t and t[0] in (8, 9) and isinstance(t[1], list) and len(t[1]) == 2 and any(t[1]):
            u = 20 if all(n % 20 == 0 for n in t[1]) else 10 if all(n % 10 == 0 for n in t[1]) else 1
            r_, b_ = t[1][0] // u, t[1][1] // u
            if abs(r_) <= 9 and abs(b_) <= 9:
                out["ws"] = [r_, b_, "rb"]
        n_ = num(0x4100)                               # FacesDetected＋FacePositions：每張臉的左、上、右、下（照片本身的像素）
        fp_ = arr(0x4103, "<")
        if n_ and 0 < n_ <= 5 and len(fp_) >= 4 * n_:
            out["fc"] = [((fp_[4 * k] + fp_[4 * k + 2]) / 2, (fp_[4 * k + 1] + fp_[4 * k + 3]) / 2, fp_[4 * k + 2] - fp_[4 * k], fp_[4 * k + 3] - fp_[4 * k + 1]) for k in range(n_)]
            out["fcr"] = (0, 0)
    elif name == "sony":
        cs = txt(0xB020)
        if cs in PIC_SONY_ST:
            out["sl"] = "創意外觀" if cs in ("VV2", "FL", "IN", "SH") else "創意風格"
            out["st"] = PIC_SONY_ST[cs]
        kv = num(0xB021)                               # 0 是自動（沒寫幾 K）
        t = v.get(0x2027)                              # FocusLocation：寬、高、對焦點 X、Y
        if t and t[0] == 3 and isinstance(t[1], list) and len(t[1]) == 4 and t[1][0] and t[1][1]:
            out["fp"] = (t[1][2], t[1][3], t[1][0], t[1][1])
    elif name == "canon":
        t = v.get(0xA0)
        if t and t[0] == 3 and isinstance(t[1], list) and len(t[1]) > 10 and t[1][10] in PIC_CANON_ST:
            out["sl"] = "相片風格"
            out["st"] = PIC_CANON_ST[t[1][10]]
        if t and t[0] == 3 and isinstance(t[1], list) and len(t[1]) > 9:
            kv = t[1][9]
        if t and t[0] in (3, 8) and isinstance(t[1], list) and len(t[1]) > 13:   # ProcessingInfo 12／13：WBShiftAB（正的往琥珀）、WBShiftGM（正的往綠）
            ab, gm = s16(t[1][12]), s16(t[1][13])
            if (ab or gm) and abs(ab) <= 9 and abs(gm) <= 9:
                out["ws"] = [ab, gm, "ab"]
        if txt(0x95):
            out["ln"] = txt(0x95)[:80]
        t = v.get(0x04)                                # ShotInfo：對焦距離的上下限（公分，655.35 公尺以上是無限遠）
        if t and t[0] == 3 and isinstance(t[1], list) and len(t[1]) > 20 and t[1][19]:
            up, lo = t[1][19] / 100, t[1][20] / 100
            if up < 655:
                out["fd"] = round((up + lo) / 2 if 0 < lo <= up else up, 2)
        fp = pic_canon_af(*(raw.get(0x26) or raw.get(0x3C) or (b"", "<")))
        if fp:
            out["fp"] = fp
    elif name == "nikon":
        t = v.get(0x23)
        st = pic_nikon_style(t[1]) if t and t[0] == 7 and isinstance(t[1], bytes) else None
        if st:
            out["sl"] = "優化校準"
            out["st"] = st
        if num(0x34) in PIC_NIKON_SH:                  # ShutterMode
            out["sh"] = PIC_NIKON_SH[num(0x34)]
        fp = pic_nikon_af(*(raw.get(0xB7) or (b"", "<")))
        if fp:
            out["fp"] = fp
    elif name == "apple":
        kv = num(0x2D)                                 # ColorTemperature（iPhone 12 以後才有）：自動白平衡算出來的色溫
    elif name == "ricoh":
        out["sl"] = "影像控制"
        if num(0x4F) in PIC_RICOH_ST:
            out["st"] = PIC_RICOH_ST[num(0x4F)]
    if fx:
        out["fx"] = fx
    if isinstance(kv, int) and 1800 <= kv <= 15000:   # 拍攝時的白平衡色溫（K）
        out["k"] = kv
    if list(out) in (["sl"], []):
        return {}
    return out


def pic_canon_af(d, e):
    """Canon AFInfo2／AFInfo3：對準的那幾個對焦點合起來的中心和大小；座標以畫面中間為原點、往上是正"""
    if len(d) < 16:
        return None
    w = list(struct.unpack_from(e + "%dh" % (len(d) // 2), d))
    n, aw, ah = w[2], w[6], w[7]
    if w[1] == 0 or not 0 < n <= 4096 or aw <= 0 or ah <= 0 or len(w) < 8 + 4 * n + (n + 15) // 16:
        return None                                    # 手動對焦
    ws, hs, xs, ys = (w[8 + k * n:8 + (k + 1) * n] for k in range(4))
    bits = w[8 + 4 * n:8 + 4 * n + (n + 15) // 16]
    on = [i for i in range(n) if (bits[i // 16] >> (i % 16)) & 1 and ws[i] > 0]
    if not on and 0 < w[3] <= 9:                       # R 系列新機（R8 Mark II、R5 Mark II）：「對準的點」全是 0，前面 w[3] 個「有效的點」就是自己選的對焦框
        on = [i for i in range(min(w[3], n)) if ws[i] > 0]
    if not on:
        return None
    x0 = min(xs[i] - ws[i] / 2 for i in on) + aw / 2
    x1 = max(xs[i] + ws[i] / 2 for i in on) + aw / 2
    y0 = ah / 2 - max(ys[i] + hs[i] / 2 for i in on)
    y1 = ah / 2 - min(ys[i] - hs[i] / 2 for i in on)
    return ((x0 + x1) / 2, (y0 + y1) / 2, aw, ah, max(.04, min(.3, max(x1 - x0, y1 - y0) / min(aw, ah))))


PIC_NIKON_AF = {b"0100": (0x10, 1), b"0101": (0x46, 1), b"0300": (0x2A, 0), b"0301": (0x2A, 0),
                b"0400": (0x3E, 0), b"0401": (0x3E, 0), b"0402": (0x3E, 0)}   # 版本 → (寬高、位置、框大小那段的位置, 只有反差對焦才有)


def pic_nikon_af(d, e):
    """Nikon AFInfo2：對焦框的中心和大小（左上角是原點）；Z 系列要「有座標」那一格是 1"""
    o = PIC_NIKON_AF.get(d[:4])
    if not o or len(d) < o[0] + 12:
        return None
    if (d[4] != 1) if o[1] else (d[7] != 1):           # 單眼的觀景窗對焦只有點的編號，沒有座標
        return None
    iw, ih, x, y, bw, bh = struct.unpack_from(e + "6H", d, o[0])
    if not (iw and ih and x and y):
        return None
    return (x, y, iw, ih, max(.04, min(.3, max(bw, bh) / min(iw, ih))) if bw and bh else .1)


def pic_cs(icc, more):
    """照片的色彩空間：(ICC 位元組, 名稱)；sRGB 回 (None, "")"""
    if icc:
        n = pic_icc_name(icc)
        return (icc, n) if n else (None, "")
    if more.get("csp") == 0xFFFF and more.get("iop") == "R03":   # 相機設 Adobe RGB：EXIF 色彩空間「未校正」＋ R03
        return pic_icc_make("adobe"), "Adobe RGB"
    return None, ""


# ── HEIF／HEIC：拆項目、拼圖 ──
def pic_heif(path):
    """讀 HEIF 的項目表；回傳 dict 或 None"""
    try:
        with open(path, "rb") as f:
            size = os.path.getsize(path)
            meta = next(((s, e) for t, s, e in alb_boxes(f, 0, min(size, 1 << 26)) if t == "meta"), None)
            if not meta or meta[1] - meta[0] > 8 << 20:
                return None
            f.seek(meta[0])
            mb = f.read(meta[1] - meta[0])
    except (OSError, struct.error, OverflowError):
        return None
    return pic_heif_meta(mb)


def _bx(b, s, e):
    while s + 8 <= e:
        sz, t = struct.unpack_from(">I4s", b, s)
        hl = 8
        if sz == 1:
            if s + 16 > e:
                return
            sz, hl = struct.unpack_from(">Q", b, s + 8)[0], 16
        elif sz == 0:
            sz = e - s
        if sz < hl or s + sz > e:
            return
        yield t.decode("latin-1"), s + hl, s + sz
        s += sz


def pic_heif_meta(mb):
    H = {"it": {}, "ref": {}, "pitm": None, "idat": b"", "props": []}
    try:
        kids = {t: (s, e) for t, s, e in _bx(mb, 4, len(mb))}
        if "pitm" in kids:
            s, e = kids["pitm"]
            if s + 4 < e:
                need = 6 if mb[s] == 0 else 8
                if s + need <= e:
                    H["pitm"] = struct.unpack_from(">H" if mb[s] == 0 else ">I", mb, s + 4)[0]
        if "iinf" in kids:
            s, e = kids["iinf"]
            if s < e:
                off = 6 if mb[s] == 0 else 8
                if s + off <= e:
                    for t, bs, be in _bx(mb, s + off, e):
                        if t != "infe" or bs >= be or mb[bs] < 2:
                            continue
                        v = mb[bs]
                        if (v == 2 and bs + 12 > be) or (v != 2 and bs + 14 > be):
                            continue
                        iid, typ = (struct.unpack_from(">H", mb, bs + 4)[0], mb[bs + 8:bs + 12]) if v == 2 else (struct.unpack_from(">I", mb, bs + 4)[0], mb[bs + 10:bs + 14])
                        H["it"][iid] = {"t": typ.decode("latin-1"), "p": [], "ext": [], "cm": 0}
        if "iref" in kids:
            s, e = kids["iref"]
            if s + 4 <= e:
                v = mb[s]
                w = ">H" if v == 0 else ">I"
                n = 2 if v == 0 else 4
                tot_ref = 0
                for t, bs, be in _bx(mb, s + 4, e):
                    if bs + n + 2 > be:
                        continue
                    fr = struct.unpack_from(w, mb, bs)[0]
                    c = struct.unpack_from(">H", mb, bs + n)[0]
                    if bs + n + 2 + n * c > be or tot_ref + c > 8192:
                        break
                    tot_ref += c
                    H["ref"].setdefault(t, {}).setdefault(fr, []).extend(
                        struct.unpack_from(w, mb, bs + n + 2 + n * j)[0] for j in range(c)
                    )
        if "idat" in kids:
            H["idat"] = mb[kids["idat"][0]:kids["idat"][1]]
        if "iloc" in kids:
            s, e = kids["iloc"]
            v = mb[s]
            osz, lsz, bsz, isz = mb[s + 4] >> 4, mb[s + 4] & 15, mb[s + 5] >> 4, mb[s + 5] & 15
            p = s + 6
            cnt = struct.unpack_from(">H" if v < 2 else ">I", mb, p)[0]
            p += 2 if v < 2 else 4

            def num(k):
                nonlocal p
                if k and p + k > e:
                    raise IndexError("iloc eof")
                r = int.from_bytes(mb[p:p + k], "big") if k else 0
                p += k
                return r
            tot_ext = 0
            for _ in range(min(cnt, 8192)):
                if p >= e:
                    break
                iid = num(2 if v < 2 else 4)
                cm = num(2) & 15 if v in (1, 2) else 0
                num(2)
                base = num(bsz)
                ec = num(2)
                if (osz == 0 and lsz == 0 and ec > 1) or tot_ext + ec > 4096:
                    break
                tot_ext += ec
                ext = []
                for _ in range(ec):
                    if v in (1, 2) and isz:
                        num(isz)
                    ext.append((base + num(osz), num(lsz)))
                if iid in H["it"]:
                    H["it"][iid]["ext"], H["it"][iid]["cm"] = ext, cm
        if "iprp" in kids:
            ipco, ipmas = None, []
            for t, s, e in _bx(mb, *kids["iprp"]):
                if t == "ipco" and ipco is None:
                    ipco = (s, e)
                elif t == "ipma":
                    ipmas.append((s, e))
            if ipco is not None:
                H["props"] = [(t, mb[s:e]) for t, s, e in _bx(mb, *ipco)]
            for s, e in ipmas:
                if s + 8 > e:
                    continue
                v, fl = mb[s], int.from_bytes(mb[s + 1:s + 4], "big")
                p = s + 4
                n = struct.unpack_from(">I", mb, p)[0]
                p += 4
                id_sz = 2 if v < 1 else 4
                ix_sz = 2 if fl & 1 else 1
                for _ in range(min(n, 8192)):
                    if p + id_sz + 1 > e:
                        break
                    iid = struct.unpack_from(">H" if v < 1 else ">I", mb, p)[0]
                    p += id_sz
                    c = mb[p]
                    p += 1
                    if p + c * ix_sz > e:
                        break
                    for _ in range(c):
                        if fl & 1:
                            ix = struct.unpack_from(">H", mb, p)[0] & 0x7FFF
                        else:
                            ix = mb[p] & 0x7F
                        p += ix_sz
                        if iid in H["it"] and 1 <= ix <= len(H["props"]) and len(H["it"][iid]["p"]) < 64:
                            H["it"][iid]["p"].append(H["props"][ix - 1])
    except (struct.error, IndexError, ValueError):
        return None
    return H if H["it"] else None


def pic_heif_prop(H, iid, typ):
    return next((d for t, d in H["it"].get(iid, {}).get("p", []) if t == typ), None)


def pic_heif_data(f, H, iid, cap=64 << 20):
    it = H["it"].get(iid)
    if not it or cap <= 0 or it["cm"] not in (0, 1):
        return b""
    parts, tot = [], 0
    for off, ln in it["ext"]:
        if off < 0 or off >= (1 << 63):
            return b""
        rem = cap - tot + 1
        if it["cm"] == 1:
            end = min(off + ln, off + rem) if ln else off + rem
            chunk = H["idat"][off:end]
        else:
            f.seek(off)
            chunk = f.read(min(ln, rem) if ln else rem)
        tot += len(chunk)
        if tot > cap:
            return b""
        parts.append(chunk)
    return b"".join(parts)


def pic_heif_chain(H, iid):
    """沿著 iden 衍生鏈走到實體圖，回傳 (底層項目 ID, [底層, ..., 最外層])"""
    chain, seen = [], set()
    for _ in range(5):
        if iid is None or iid in seen:
            break
        seen.add(iid)
        chain.append(iid)
        it = H["it"].get(iid)
        if it and it["t"] == "iden":
            iid = (H["ref"].get("dimg", {}).get(iid) or [None])[0]
        else:
            return iid, list(reversed(chain))
    return iid, list(reversed(chain))


def pic_heif_target(H, iid):
    """iden（換個說法的同一張）就跟過去"""
    return pic_heif_chain(H, iid)[0]


def pic_hvcc_ps(hv):
    """hvcC 裡的 VPS／SPS／PPS（Annex B 格式），NAL 長度用幾個位元組"""
    if not hv or len(hv) < 23:
        return b"", 4
    nl = (hv[21] & 3) + 1
    p, parts, tot = 23, [], 0
    for _ in range(hv[22]):
        if p + 3 > len(hv):
            break
        n = struct.unpack_from(">H", hv, p + 1)[0]
        p += 3
        for _ in range(n):
            if p + 2 > len(hv):
                return b"".join(parts), nl
            ln = struct.unpack_from(">H", hv, p)[0]
            if p + 2 + ln > len(hv) or tot + 4 + ln > (64 << 10):
                return b"".join(parts), nl
            parts.append(b"\0\0\0\1" + hv[p + 2:p + 2 + ln])
            tot += 4 + ln
            p += 2 + ln
    return b"".join(parts), nl


def pic_annexb(data, nl):
    out, p = [], 0
    while p + nl <= len(data):
        ln = int.from_bytes(data[p:p + nl], "big")
        p += nl
        if ln <= 0 or p + ln > len(data):
            break
        out.append(b"\0\0\0\1" + data[p:p + ln])
        p += ln
    return b"".join(out)


def pic_heif_hevc(path, H, iid):
    """一張（單張或拼圖）→ {"bs": HEVC 位元組, "c": 幾欄, "r": 幾列, "w": 寬, "h": 高, "vf": 裁切轉向}；做不到回 None"""
    iid, chain = pic_heif_chain(H, iid)
    it = H["it"].get(iid)
    if not it:
        return None
    max_px = globals().get("ALB_UP_PX", 100_000_000)
    try:
        with open(path, "rb") as f:
            if it["t"] == "hvc1":
                tiles, cols, rows = [iid], 1, 1
                isp = pic_heif_prop(H, iid, "ispe")
                ow, oh = struct.unpack_from(">II", isp, 4) if isp and len(isp) >= 12 else (0, 0)
                if not (ow > 0 and oh > 0 and ow * oh <= max_px):
                    return None
            elif it["t"] == "grid":
                g = pic_heif_data(f, H, iid, cap=64)
                if len(g) < 8:
                    return None
                big = g[1] & 1
                if len(g) < (12 if big else 8):
                    return None
                rows, cols = g[2] + 1, g[3] + 1
                if rows * cols > 1024:
                    return None
                ow, oh = struct.unpack_from(">II" if big else ">HH", g, 4)
                if not (ow > 0 and oh > 0 and ow * oh <= max_px):
                    return None
                tiles = H["ref"].get("dimg", {}).get(iid) or []
                if len(tiles) != rows * cols or any(H["it"].get(t, {}).get("t") != "hvc1" for t in tiles):
                    return None
                tw0 = th0 = 0
                for t in tiles:
                    tisp = pic_heif_prop(H, t, "ispe")
                    if not tisp or len(tisp) < 12:
                        return None
                    tw, th = struct.unpack_from(">II", tisp, 4)
                    if tw <= 0 or th <= 0 or (tw0 and (tw != tw0 or th != th0)):
                        return None
                    tw0, th0 = tw, th
                if (cols * tw0) * (rows * th0) > max_px or ow > cols * tw0 or oh > rows * th0:
                    return None
            else:
                return None
            bs, tot_b = [], 0
            for t in tiles:
                ps, nl = pic_hvcc_ps(pic_heif_prop(H, t, "hvcC"))
                d = pic_heif_data(f, H, t, cap=(64 << 20) - tot_b)
                if not ps or not d:
                    return None
                ab = pic_annexb(d, nl)
                if not ab:
                    return None
                chunk = ps + ab
                tot_b += len(chunk)
                if tot_b > (64 << 20):
                    return None
                bs.append(chunk)
    except (OSError, struct.error, OverflowError):
        return None
    vf = []
    if it["t"] == "grid" or len(tiles) == 1:
        vf.append(f"crop={ow}:{oh}:0:0" if it["t"] == "grid" else "")
    cw0, ch0 = ow, oh
    for cid in chain:                               # 裁切、轉向、鏡像照底層到 iden 外層順序套用
        for t, d in H["it"].get(cid, {}).get("p", []):
            if t == "clap" and len(d) >= 32:
                wn, wd, hn, hd, xn, xd, yn, yd = struct.unpack(">IIIIiIiI", d[:32])
                if wd and hd and xd and yd:
                    cw, ch = wn // wd, hn // hd
                    x0 = int((cw0 - 1) / 2 + xn / xd - (cw - 1) / 2)
                    y0 = int((ch0 - 1) / 2 + yn / yd - (ch - 1) / 2)
                    if 0 < cw <= cw0 and 0 < ch <= ch0:
                        x0 = max(0, min(cw0 - cw, x0))
                        y0 = max(0, min(ch0 - ch, y0))
                        vf.append(f"crop={cw}:{ch}:{x0}:{y0}")
                        cw0, ch0 = cw, ch
            elif t == "irot" and d:
                r = d[0] & 3
                vf.append({1: "transpose=2", 2: "hflip,vflip", 3: "transpose=1"}.get(r, ""))
                if r in (1, 3):
                    cw0, ch0 = ch0, cw0
            elif t == "imir" and d:                 # ISO/IEC 23008-12 §6.5.12：axis=0 上下翻轉、axis=1 左右鏡像
                vf.append("hflip" if d[0] & 1 else "vflip")
    tile = f"tile={cols}x{rows}" if cols * rows > 1 else ""
    return {"bs": b"".join(bs), "c": cols, "r": rows, "w": ow, "h": oh, "vf": ",".join(x for x in [tile, *vf] if x)}


def pic_heif_colr(H, iid):
    """HEIF 的色彩：(ICC 位元組, nclx (原色, 轉換曲線, 矩陣, 全範圍))"""
    tid, chain = pic_heif_chain(H, iid)
    cands = list(reversed(chain)) + ((H["ref"].get("dimg", {}).get(tid) or [])[:1])
    icc = nclx = None
    for c in cands:
        for t, d in H["it"].get(c, {}).get("p", []):
            if t != "colr" or len(d) < 4:
                continue
            if d[:4] in (b"prof", b"rICC") and not icc:
                icc = d[4:]
            elif d[:4] == b"nclx" and len(d) >= 11 and not nclx:
                nclx = struct.unpack(">HHHB", d[4:11])
    return icc, nclx


def pic_heif_aux(H, master, urn):
    for a, tos in H["ref"].get("auxl", {}).items():
        if master in tos:
            c = pic_heif_prop(H, a, "auxC")
            if c and c[4:].split(b"\0")[0].decode("latin-1") == urn:
                return a
    return None


# ── HDR 增益圖 ──
PIC_APPLE_GM = "urn:com:apple:photo:2020:aux:hdrgainmap"
PIC_ISO = b"urn:iso:std:iso:ts:21496:-1\0"


def pic_apple_stops(a33, a48):
    """Apple 公開的算法：MakerNote 33、48 → HDR 比 SDR 亮幾級"""
    if a33 is None or a48 is None or not (_pm.isfinite(a33) and _pm.isfinite(a48)):
        return None
    if a33 < 1.0:
        st = -20.0 * a48 + 1.8 if a48 <= 0.01 else -0.101 * a48 + 1.601
    else:
        st = -70.0 * a48 + 3.0 if a48 <= 0.01 else -0.303 * a48 + 2.303
    return min(max(st, 0.0), 16.0)


def pic_apple_lut(stops):
    """Apple 的增益圖（Rec.709 曲線、線性倍數 1＋(H−1)g）換成 Ultra HDR 的（log2，0～最大級數）：256 格對照表"""
    hr = 2.0 ** stops
    out = bytearray(256)
    for v in range(256):
        x = v / 255
        g = x / 4.5 if x < 0.081 else ((x + 0.099) / 1.099) ** (1 / 0.45)
        out[v] = max(0, min(255, int(_pm.log2(1 + (hr - 1) * g) / stops * 255 + 0.5))) if stops > 0 else 0
    return bytes(out)


def pic_gm_xmp(xmp):
    """Ultra HDR（Adobe hdrgm）XMP → 增益圖參數（log2 單位）"""
    def one(k, dv):
        m = re.search(r"hdrgm:" + k + r"\s*=\s*\"([-0-9.eE+]+)\"", xmp) or re.search(r"<hdrgm:" + k + r">\s*([-0-9.eE+]+)\s*<", xmp)
        if not m:
            m2 = re.search(r"<hdrgm:" + k + r">\s*<rdf:Seq>(.*?)</rdf:Seq>", xmp, re.S)
            if m2:
                vs = re.findall(r"<rdf:li>\s*([-0-9.eE+]+)\s*</rdf:li>", m2[1])
                if vs:
                    return sum(float(v) for v in vs) / len(vs)
            return dv
        return float(m[1])
    if "hdrgm:Version" not in xmp and "hdrgm:GainMapMax" not in xmp:
        return None
    try:
        g = {"mn": one("GainMapMin", 0.0), "mx": one("GainMapMax", None), "ga": one("Gamma", 1.0),
             "os": one("OffsetSDR", 1 / 64), "oh": one("OffsetHDR", 1 / 64),
             "cn": one("HDRCapacityMin", 0.0), "cx": one("HDRCapacityMax", None)}
    except ValueError:
        return None
    if g["mx"] is None or re.search(r"hdrgm:BaseRenditionIsHDR\s*=\s*['\"]true['\"]|<hdrgm:BaseRenditionIsHDR>\s*true\s*<", xmp, re.I):
        return None
    if g["cx"] is None:
        g["cx"] = g["mx"]
    if not all(_pm.isfinite(v) and abs(v) <= 1e5 for v in g.values()):
        return None
    return g if g["mx"] > g["mn"] and g["ga"] > 0 and g["cx"] > g["cn"] and g["cn"] >= 0 else None


def pic_iso_meta(d):
    """ISO 21496-1 的二進位資料 → 增益圖參數（多聲道取平均；反方向〔底圖是 HDR〕的不處理）"""
    try:
        if len(d) < 5 or struct.unpack_from(">H", d, 0)[0] != 0:
            return None
        fl = d[4]
        if fl & 0x04:
            return None
        ch = 3 if fl & 0x80 else 1
        p = 5
        if fl & 0x08:                              # 共用一個分母
            cd = struct.unpack_from(">I", d, p)[0]
            bn, an = struct.unpack_from(">II", d, p + 4)
            p += 12
            bd = ad = cd
            vals = []
            for _ in range(ch):
                mn, mx, ga, os_, oh = struct.unpack_from(">iiIii", d, p)
                vals.append((mn, cd, mx, cd, ga, cd, os_, cd, oh, cd))
                p += 20
        else:
            bn, bd, an, ad = struct.unpack_from(">IIII", d, p)
            p += 16
            vals = []
            for _ in range(ch):
                vals.append(struct.unpack_from(">iIiIIIiIiI", d, p))
                p += 40
        avg = [sum(v[i] / v[i + 1] for v in vals) / ch for i in (0, 2, 4, 6, 8)]
        g = {"mn": avg[0], "mx": avg[1], "ga": avg[2], "os": avg[3], "oh": avg[4], "cn": bn / bd, "cx": an / ad}
    except (struct.error, ZeroDivisionError):
        return None
    if not (all(_pm.isfinite(v) and abs(v) <= 1e5 for v in g.values()) and g["mx"] > g["mn"] and g["ga"] > 0 and g["cx"] > g["cn"] and g["cn"] >= 0):
        return None
    return g


def _frac(v, signed):
    d = 10000
    n = int(round(max(-2e5, min(2e5, v)) * d))
    if signed:
        n = max(-2147483648, min(2147483647, n))
    else:
        n = max(0, min(4294967295, n))
    return n, d


def pic_iso_bytes(g):
    out = struct.pack(">HHB", 0, 0, 0x40)
    out += struct.pack(">II", *_frac(g["cn"], False)) + struct.pack(">II", *_frac(g["cx"], False))
    out += struct.pack(">iI", *_frac(g["mn"], True)) + struct.pack(">iI", *_frac(g["mx"], True))
    out += struct.pack(">II", *_frac(g["ga"], False))
    out += struct.pack(">iI", *_frac(g["os"], True)) + struct.pack(">iI", *_frac(g["oh"], True))
    return out


def _app(mk, data):
    return bytes([0xFF, mk]) + struct.pack(">H", len(data) + 2) + data


def pic_uhdr(base, gm, g, *, iso_only=False):
    """底圖＋增益圖 → Ultra HDR JPEG（Chrome、Android、新的 iPhone 都看得到 HDR；看不了的就是底圖）"""
    if not (base and gm and base[:2] == b"\xff\xd8" and gm[:2] == b"\xff\xd8"):
        return base
    ns = b"http://ns.adobe.com/xap/1.0/\0"
    gx = ('<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="Adobe XMP Core 5.1.2"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
          '<rdf:Description rdf:about="" xmlns:hdrgm="http://ns.adobe.com/hdr-gain-map/1.0/" hdrgm:Version="1.0"'
          f' hdrgm:GainMapMin="{g["mn"]:.6f}" hdrgm:GainMapMax="{g["mx"]:.6f}" hdrgm:Gamma="{g["ga"]:.6f}"'
          f' hdrgm:OffsetSDR="{g["os"]:.6f}" hdrgm:OffsetHDR="{g["oh"]:.6f}" hdrgm:HDRCapacityMin="{g["cn"]:.6f}"'
          f' hdrgm:HDRCapacityMax="{g["cx"]:.6f}" hdrgm:BaseRenditionIsHDR="False"/></rdf:RDF></x:xmpmeta>').encode()
    sec_parts, gm_sos = [b"\xff\xd8", b"" if iso_only else _app(0xE1, ns + gx), _app(0xE2, PIC_ISO + pic_iso_bytes(g))], False
    for mk, s, e in pic_jpeg_segs(gm):            # 增益圖原本的 APP 段都拿掉
        if 0xE0 <= mk <= 0xEF:
            continue
        sec_parts.append(gm[s - 4:e])
        if mk == 0xDA:
            sec_parts.append(gm[e:])
            gm_sos = True
            break
    if not gm_sos:
        return base
    sec = b"".join(sec_parts)
    px = ('<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="Adobe XMP Core 5.1.2"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
          '<rdf:Description rdf:about="" xmlns:Container="http://ns.google.com/photos/1.0/container/" xmlns:Item="http://ns.google.com/photos/1.0/container/item/"'
          ' xmlns:hdrgm="http://ns.adobe.com/hdr-gain-map/1.0/" hdrgm:Version="1.0"><Container:Directory><rdf:Seq>'
          '<rdf:li rdf:parseType="Resource"><Container:Item Item:Semantic="Primary" Item:Mime="image/jpeg"/></rdf:li>'
          f'<rdf:li rdf:parseType="Resource"><Container:Item Item:Semantic="GainMap" Item:Mime="image/jpeg" Item:Length="{len(sec)}"/></rdf:li>'
          '</rdf:Seq></Container:Directory></rdf:Description></rdf:RDF></x:xmpmeta>').encode()
    sos = next((s - 4 for mk, s, e in pic_jpeg_segs(base) if mk == 0xDA), None)
    if sos is None:
        return base
    jfif = next((base[s - 4:e] for mk, s, e in pic_jpeg_segs(base) if mk == 0xE0), b"")
    icc = b"".join(base[s - 4:e] for mk, s, e in pic_jpeg_segs(base) if mk == 0xE2 and base[s:s + 12] == b"ICC_PROFILE\0")
    other = b"".join(base[s - 4:e] for mk, s, e in pic_jpeg_segs(base) if not (0xE0 <= mk <= 0xEF) and mk != 0xDA)
    # MPF 和 ISO 都放在 JPEG 編碼表、影像框架之前，讓只掃描檔頭的解碼器也能找到第二張。
    pre = b"\xff\xd8" + jfif + (b"" if iso_only else _app(0xE1, ns + px)) + icc + _app(0xE2, PIC_ISO + b"\0\0\0\0")
    mpf_len = 2 + 4 + 4 + 4 + 2 + 3 * 12 + 4 + 2 * 16       # APP2 長度欄位＋「MPF\0」＋內容
    prim = len(pre) + 2 + mpf_len + len(other) + (len(base) - sos)
    tiff_at = len(pre) + 2 + 2 + 4                 # MPF 的 TIFF 開頭（偏移從這裡算）
    body = b"MM\0\x2a" + struct.pack(">I", 8) + struct.pack(">H", 3)
    body += struct.pack(">HHI", 0xB000, 7, 4) + b"0100"
    body += struct.pack(">HHII", 0xB001, 4, 1, 2)
    body += struct.pack(">HHII", 0xB002, 7, 32, 8 + 2 + 36 + 4) + struct.pack(">I", 0)
    body += struct.pack(">IIIHH", 0x030000, prim, 0, 0, 0)
    body += struct.pack(">IIIHH", 0, len(sec), prim - tiff_at, 0, 0)
    mpf = _app(0xE2, b"MPF\0" + body)
    out = pre + mpf + other + base[sos:] + sec
    return out if len(out) == prim + len(sec) else base


def pic_uhdr_header(b):
    """舊相簿快取的 MPF 在編碼表後面。只重新封裝本程式產生的雙圖 JPEG，不重新壓縮。"""
    pos = None
    for mk, s, e in pic_jpeg_segs(b):
        if pos is None and mk in (0xDB, 0xC0, 0xC1, 0xC2, 0xC4):
            pos = s - 4
        if mk != 0xE2 or b[s:s + 4] != b"MPF\0":
            continue
        if pos is None or e - s != 86 or b[s + 4:s + 8] != b"MM\0*":
            return b
        imgs = pic_mpf_imgs(b)
        if len(imgs) != 1 or sum(imgs[0]) != len(b):
            return b
        # 同 pic_uhdr 的固定雙圖目錄，只更新第二張相對 TIFF 起點的位移。
        offset = struct.pack(">I", imgs[0][0] - (pos + 8))
        out = b"".join((b[:pos], b[s - 4:e - 8], offset, b[e - 4:e], b[pos:s - 4], memoryview(b)[e:]))
        return out if pic_mpf_imgs(out) == imgs else b
    return b


def pic_sdr(b):
    """Ultra HDR JPEG → 只留一般的底圖（拿掉增益圖和它的標記；安卓 Chrome 畫面上一有增益圖整頁就會重畫、閃一下）"""
    if not b or b[:2] != b"\xff\xd8":
        return b
    out, sos, sos_end = [b"\xff\xd8"], None, None
    for mk, s, e in pic_jpeg_segs(b):
        if mk == 0xDA:
            sos, sos_end = s - 4, e
            break
        d = b[s:e]
        if (mk == 0xE1 and b"hdrgm" in d) or (mk == 0xE2 and (d[:4] == b"MPF\0" or d[:len(PIC_ISO)] == PIC_ISO)):
            continue
        out.append(b[s - 4:e])
    if sos is None:
        return b
    end = b.find(b"\xff\xd9", sos_end)             # 第一張的結尾（從 SOS 標頭後面開始找，壓縮資料裡不會出現 D9）
    if end < 0:
        return b
    out.append(b[sos:end + 2])
    return b"".join(out)


def _pic_mpf_entries(b):
    """從 JPEG 檔頭的 APP2 MPF 讀出後續圖片清單：[(檔案偏移, 長度)]，嚴格限制在 APP2 區段內"""
    for mk, s, e in pic_jpeg_segs(b):
        if mk == 0xE2 and e >= s + 12 and b[s:s + 4] == b"MPF\0":
            t, end = s + 4, min(e, len(b))
            if b[t:t + 4] not in (b"II*\x00", b"MM\x00*"):
                return []
            e2 = "<" if b[t:t + 2] == b"II" else ">"
            try:
                off = struct.unpack_from(e2 + "I", b, t + 4)[0]
                if t + off + 2 > end:
                    return []
                n = struct.unpack_from(e2 + "H", b, t + off)[0]
                if t + off + 2 + 12 * min(n, 32) > end:
                    return []
                for i in range(min(n, 32)):
                    tag, typ, cnt, vo = struct.unpack_from(e2 + "HHII", b, t + off + 2 + 12 * i)
                    if tag == 0xB002:
                        out = []
                        for j in range(min(cnt // 16, 8)):
                            p = t + vo + 16 * j
                            if p < t or p + 16 > end:
                                break
                            at, sz, of, _, _ = struct.unpack_from(e2 + "IIIHH", b, p)
                            if of and sz > 0:
                                out.append((t + of, sz))
                        return out
            except struct.error:
                return []
    return []


def pic_mpf_imgs(b):
    """JPEG 後面接的其他張（MPF）：[(開始, 長度)]（不含第一張）"""
    return [(o, sz) for o, sz in _pic_mpf_entries(b) if o + sz <= len(b) and b[o:o + 2] == b"\xff\xd8"]


def pic_jpeg_xmp(b):
    for mk, s, e in pic_jpeg_segs(b):
        if mk == 0xE1 and b[s:s + 29] == b"http://ns.adobe.com/xap/1.0/\0":
            return b[s + 29:e].decode("utf-8", "replace")
    return ""


def pic_jpeg_iso(b):
    for mk, s, e in pic_jpeg_segs(b):
        if mk == 0xE2 and b[s:s + len(PIC_ISO)] == PIC_ISO:
            return b[s + len(PIC_ISO):e]
    return None


def pic_jpeg_gm(path, apple_stops=None):
    """JPEG 照片裡的增益圖：(增益圖 JPEG, 參數, 是不是 Apple 的)；沒有回 None（只讀檔頭再用 seek 跳去讀增益圖，不讀整張）"""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(512 << 10)
            for s, n in _pic_mpf_entries(head):
                if n > (16 << 20) or s + n > size:
                    continue
                f.seek(s)
                gm = f.read(n)
                if len(gm) != n or gm[:2] != b"\xff\xd8":
                    continue
                iso = pic_jpeg_iso(gm)
                g = pic_iso_meta(iso) if iso and len(iso) > 8 else None
                if not g:
                    g = pic_gm_xmp(pic_jpeg_xmp(gm))
                if g:
                    return gm, g, False
                x = pic_jpeg_xmp(gm)
                if "HDRGainMap" in x and apple_stops:
                    return gm, {"mn": 0.0, "mx": apple_stops, "ga": 1.0, "os": 0.0, "oh": 0.0, "cn": 0.0, "cx": apple_stops}, True
    except (OSError, OverflowError):
        return None
    return None


# ── 相機原始檔：拿出相機放在裡面的全尺寸 JPEG 預覽 ──
PIC_RAW = {".rw2", ".arw", ".cr2", ".cr3", ".nef", ".nrw", ".raf", ".orf", ".dng", ".pef", ".srw", ".rwl", ".3fr", ".iiq", ".x3f", ".srf", ".sr2", ".erf", ".kdc", ".mrw", ".raw"}


def pic_oly_sub(b, s, sub, want):
    """Olympus／OM 製造商資料（從 s 開始）裡某個子目錄（0x2020 CameraSettings、0x2040 ImageProcessing）的幾個標籤；偏移從製造商資料開頭算"""
    if b[s:s + 8] == b"OLYMPUS\0" and b[s + 8:s + 10] in (b"II", b"MM"):
        e, ifd = ("<" if b[s + 8:s + 10] == b"II" else ">"), 12
    elif b[s:s + 12] == b"OM SYSTEM\0\0\0" and b[s + 12:s + 14] in (b"II", b"MM"):
        e, ifd = ("<" if b[s + 12:s + 14] == b"II" else ">"), 16
    else:
        return {}
    for _k, tag, typ, _c, vo, _e in pic_tiff_walk(b, s, e, ifd, 1, "m"):
        if tag == sub:
            off = struct.unpack_from(e + "I", b, vo)[0] if typ in (4, 13) else vo - s   # 子目錄：寫位置，或直接放在值裡
            return {t2: pic_tval(b, ty2, c2, v2, e2) for _k2, t2, ty2, c2, v2, e2 in pic_tiff_walk(b, s, e, off, 2, "q") if t2 in want}
    return {}


def pic_oly_mkn(b):
    """ORF 的製造商資料從哪裡開始（Exif 的 MakerNote）；不是 Olympus／OM 的回 None"""
    try:
        for kind, tag, _t, _c, vo, _e in pic_tiff_walk(b):
            if tag == 0x927C and kind == "x":
                return vo if b[vo:vo + 8] == b"OLYMPUS\0" or b[vo:vo + 12] == b"OM SYSTEM\0\0\0" else None
    except (struct.error, IndexError, ValueError):
        pass
    return None


def pic_oly_size(b):
    """ORF 的照片大小（ImageProcessing 的 CropWidth／Height，5184×3888 這種；原始資料那層多了邊）"""
    s = pic_oly_mkn(b)
    d = pic_oly_sub(b, s, 0x2040, (0x614, 0x615)) if s is not None else {}
    w, h = d.get(0x614), d.get(0x615)
    return (w, h) if isinstance(w, int) and isinstance(h, int) and 64 <= w <= 65535 and 64 <= h <= 65535 else None


def pic_oly_preview(b, s):
    """Olympus／OM 的原始檔（ORF）：大預覽圖在製造商資料的 CameraSettings（0x2020）裡，0x101 開始、0x102 長度（從製造商資料開頭算）"""
    st = pic_oly_sub(b, s, 0x2020, (0x101, 0x102))
    o, n = st.get(0x101), st.get(0x102)
    if isinstance(o, int) and isinstance(n, int) and o and n:
        return [(s + o, n), (o, n)]                    # 照規格從製造商資料開頭算；有的機型寫的是整個檔案的位置，兩個都試
    return []


def pic_raw_jpeg(path):
    """回傳 (開始, 長度) 或 None：挑最大的那張 JPEG"""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(1 << 20)
            cands = []
            if head[:15] == b"FUJIFILMCCD-RAW":           # Fuji RAF：檔頭第 84 個位元組寫 JPEG 在哪
                o, n = struct.unpack_from(">II", head, 84)
                cands.append((o, n))
            elif head[4:8] == b"ftyp" and head[8:12] == b"crx ":   # Canon CR3：掃描軌道找出全尺寸 JPEG
                cands += pic_cr3_jpeg(f, size)
            elif head[:2] in (b"II", b"MM"):
                b = head if size <= len(head) else head + f.read(min(size, 4 << 20) - len(head))
                offs, lens, mkn = {}, {}, None
                for kind, tag, typ, cnt, vo, e in pic_tiff_walk(b, max_end=size):
                    if tag == 0x927C and kind == "x":
                        mkn = vo
                    if tag == 0x2E and typ == 7 and cnt > 1024:   # Panasonic RW2：JpgFromRaw（可大於 4MB）
                        cands.append((vo, cnt))
                    elif tag in (0x201, 0x111, 0x202, 0x117):
                        v = pic_tval(b, typ, cnt, vo, e)
                        if isinstance(v, int):
                            if tag in (0x201, 0x111):
                                offs[(kind, tag)] = v
                            else:
                                lens[(kind, {0x202: 0x201, 0x117: 0x111}[tag])] = v
                for k, o in offs.items():
                    if k in lens:
                        cands.append((o, lens[k]))
                if mkn is not None:
                    cands += pic_oly_preview(b, mkn)
            good = []
            for o, n in cands:
                if 0 < o and 512 < n <= (64 << 20) and o + n <= size:
                    f.seek(o)
                    if f.read(3) == b"\xff\xd8\xff" and pic_jpeg_viewable(f, o):
                        good.append((n, o))
            if good:
                n, o = max(good)
                return o, n
    except (OSError, struct.error, OverflowError):
        pass
    return None


def pic_jpeg_viewable(f, o):
    """這段 JPEG 是一般看得到的照片嗎：DNG 的感光元件原始資料也是 JPEG，但是無損壓縮（SOF3）的，瀏覽器解不開
    （Ricoh GR IV 的原始資料比預覽大，以前被當成預覽，整張讀不出來）；前 128 KB 找不到畫面大小就當看得到"""
    f.seek(o)
    b = f.read(128 << 10)
    for mk, s, e in pic_jpeg_segs(b):
        if 0xC0 <= mk <= 0xCF and mk not in (0xC4, 0xC8, 0xCC):
            return mk in (0xC0, 0xC1, 0xC2)
    return True


def pic_raw_size(b):
    """相機原始檔感光元件的大小（寬, 高）：DNG 有 DefaultCropSize 用它，不然用原始資料那層的寬高；找不到回 None
    （DJI 的 DNG 裡最大的預覽只有 960×720，照片資訊不能寫成這個）"""
    ifds = {}
    try:
        for kind, tag, typ, cnt, vo, e in pic_tiff_walk(b):
            if tag in (0x00FE, 0x0100, 0x0101, 0x0106, 0xC620):
                ifds.setdefault(kind, {})[tag] = pic_tval(b, typ, cnt, vo, e)
    except (struct.error, IndexError, ValueError):
        return None
    for d in ifds.values():
        if d.get(0x0106) not in (32803, 34892) or d.get(0x00FE, 0) not in (0, None):    # 只看原始資料那層（CFA／LinearRaw、全尺寸）
            continue
        crop = d.get(0xC620)
        w, h = (crop if isinstance(crop, list) and len(crop) == 2 else (d.get(0x0100), d.get(0x0101)))
        if isinstance(w, (int, float)) and isinstance(h, (int, float)) and 64 <= w <= 65535 and 64 <= h <= 65535:
            return int(round(w)), int(round(h))
    return None


PIC_DRONE = re.compile(rb'drone-dji:(RelativeAltitude|GimbalPitchDegree|FlightXSpeed|FlightYSpeed)(?:\s*=\s*["\']|>)\s*([+-]?\d{1,6}(?:\.\d+)?)')
PIC_DRONE_K = {b"RelativeAltitude": "ra", b"GimbalPitchDegree": "gp", b"FlightXSpeed": "vx", b"FlightYSpeed": "vy"}


def pic_drone(b):
    """DJI 空拍機寫在 XMP 的：離起飛點 ra（公尺）、鏡頭上下角度 gp（負的是往下）、水平速度 sp（公尺／秒，南北、東西兩個方向合起來）；
    不合理的值不放（海拔照片的定位裡已經有）"""
    out = {}
    for m in PIC_DRONE.finditer(b[:1 << 20]):
        k, v = PIC_DRONE_K[m.group(1)], float(m.group(2))
        if k in out:
            continue
        if (k == "ra" and -1000 <= v <= 10000) or (k == "gp" and -90.5 <= v <= 90.5) or (k in ("vx", "vy") and abs(v) <= 60):
            out[k] = round(v, 1)
    vx, vy = out.pop("vx", None), out.pop("vy", None)
    if vx is not None and vy is not None:
        out["sp"] = round((vx * vx + vy * vy) ** .5, 1)
    return out


PIC_CR3_PRVW = bytes.fromhex("eaf42b5e1c984b88b9fbb7dc406e4d16")


def pic_cr3_hevc(path):
    """Canon CR3 開 HDR PQ 拍的（R5 Mark II 這類）：裡面的預覽全是 HEVC、沒有 JPEG；拿 PRVW 那張（約 1620×1080）
    → {"bs": HEVC 位元組（Annex B）, "w", "h", "vf": 裁掉補齊的邊, "nclx": (原色, 轉換曲線, 矩陣, 全範圍)}；PRVW 是 JPEG 或找不到回 None"""
    d = None
    try:
        with open(path, "rb") as f:
            size = os.fstat(f.fileno()).st_size
            for t, s, e in alb_boxes(f, 0, size):
                if t != "uuid" or not 24 < e - s <= (16 << 20):
                    continue
                f.seek(s)
                if f.read(16) != PIC_CR3_PRVW:
                    continue
                d = f.read(e - s - 16)
                break
    except (OSError, struct.error, ValueError, OverflowError):
        return None
    i = d.find(b"PRVW", 0, 64) if d else -1
    if i < 0 or len(d) < i + 20:
        return None
    w, h, ln = struct.unpack_from(">HHxxI", d, i + 10)
    d = d[i + 20:i + 20 + ln]
    if not (16 <= w <= 8192 and 16 <= h <= 8192) or d[:2] == b"\xff\xd8":
        return None
    bx, q = {}, 0
    while q + 8 <= len(d) and len(bx) < 16:
        n, t = struct.unpack_from(">I4s", d, q)
        if n < 8 or q + n > len(d):
            break
        bx.setdefault(t, d[q + 8:q + n])
        q += n
    im, cl = bx.get(b"IMGD", b""), bx.get(b"colr", b"")
    if len(im) < 4:
        return None
    ps, nl = pic_hvcc_ps(bx.get(b"hvcC"))
    ab = pic_annexb(im[4:4 + struct.unpack(">I", im[:4])[0]], nl)
    if not ps or not ab:
        return None
    nclx = struct.unpack(">HHHB", cl[4:11]) if cl[:4] == b"nclx" and len(cl) >= 11 else None
    return {"bs": ps + ab, "w": w, "h": h, "vf": f"crop={w}:{h}:0:0", "nclx": nclx}


def pic_cr3_jpeg(f, size):
    out = []
    moov = next(((s, e) for t, s, e in alb_boxes(f, 0, size) if t == "moov"), None)
    if not moov:
        return out

    def find(rng, path):
        for t, s, e in alb_boxes(f, *rng):
            if t == path[0]:
                return (s, e) if len(path) == 1 else find((s, e), path[1:])
        return None
    seen = 0
    for t, ts, te in alb_boxes(f, *moov):
        if t != "trak":
            continue
        seen += 1
        if seen > 16:
            break
        stbl = find((ts, te), ["mdia", "minf", "stbl"])
        if not stbl:
            continue
        kids = {kt: (ks, ke) for kt, ks, ke in alb_boxes(f, *stbl)}
        if "stsz" in kids and ("co64" in kids or "stco" in kids):
            s0, e0 = kids["stsz"]
            if e0 - s0 < 12:
                continue
            f.seek(s0)
            b = f.read(min(16, e0 - s0))
            if len(b) < 12:
                continue
            n, cnt = struct.unpack(">II", b[4:12])
            if not n:
                if cnt < 1 or len(b) < 16:
                    continue
                n = struct.unpack(">I", b[12:16])[0]
            if "co64" in kids:
                cs, ce = kids["co64"]
                if ce - cs < 16:
                    continue
                f.seek(cs + 8)
                cb = f.read(8)
                if len(cb) < 8:
                    continue
                o = struct.unpack(">Q", cb)[0]
            else:
                cs, ce = kids["stco"]
                if ce - cs < 12:
                    continue
                f.seek(cs + 8)
                cb = f.read(4)
                if len(cb) < 4:
                    continue
                o = struct.unpack(">I", cb)[0]
            out.append((o, n))
    return out


def pic_jpeg_hdr(path, apple_stops=None):
    """建清單用（只讀檔頭）：這張 JPEG 有 HDR 增益圖嗎；有就回傳最多亮幾級"""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            b = f.read(256 << 10)
            for o, sz in _pic_mpf_entries(b):
                if o >= size:
                    continue
                f.seek(o)
                gm = f.read(min(sz, 128 << 10))
                if gm[:2] != b"\xff\xd8":
                    continue
                iso = pic_jpeg_iso(gm)
                g = pic_iso_meta(iso) if iso and len(iso) > 8 else None
                g = g or pic_gm_xmp(pic_jpeg_xmp(gm))
                if g:
                    return round(g["cx"], 2)
                if "HDRGainMap" in pic_jpeg_xmp(gm) and apple_stops:
                    return round(apple_stops, 2)
    except (OSError, struct.error, OverflowError):
        pass
    return None


# ── 朋友下載原圖：把認得出是哪台相機、誰的相機的欄位蓋掉（序號、擁有者姓名）；長度不變，照片其他內容一個位元組都不動 ──
# Sony 的內部序號是加密存的（要專門工具才讀得出來），位置隨機型不同，不動
PIC_PRIV_EXIF = {0xA430, 0xA431, 0xA435, 0xC62F}            # 擁有者姓名、機身序號、鏡頭序號、DNG 的相機序號
PIC_PRIV_MKN = {"canon": {0x09, 0x0C, 0x96, 0x4019}, "nikon": {0x1D}, "fuji": {0x10}, "olympus": {0x0209},
                "pana": {0x25, 0x33, 0x52, 0x54, 0x61, 0x65, 0x66, 0x67, 0x69, 0x6B, 0x6D, 0x6F, 0x80, 0x8010}}   # 松下：內部、鏡頭、配件序號，相機裡自己打的寶寶名字和年紀、標題、旅遊地點，人臉辨識登錄的名字
PIC_PRIV_OLY = {0x0101, 0x0102, 0x0202, 0x0302, 0x1003}     # Olympus／OM 的 Equipment：機身、內部、鏡頭、增距鏡、閃光燈序號
_PIC_PRIV_K = rb"(?:aux:SerialNumber|aux:LensSerialNumber|aux:OwnerName|exifEX:BodySerialNumber|exifEX:LensSerialNumber|exifEX:CameraOwnerName|drone-dji:CameraSerialNumber)"
PIC_PRIV_XA = re.compile(_PIC_PRIV_K + rb'\s*=\s*(?:"([^"<>]{1,200})"|\'([^\'<>]{1,200})\')')   # XMP 寫成屬性（雙引號或單引號）
PIC_PRIV_XE = re.compile(rb"<(" + _PIC_PRIV_K + rb")>([^<]{1,200})</\1>")   # XMP 寫成元素
PIC_PRIV_EX = re.compile(rb"Exif\x00\x00(?:II\*\x00|MM\x00\*)")


def pic_priv_tiff(b, base, canon=False):
    """一段 TIFF（b 從 TIFF 開頭）裡要蓋掉的 [(位置, 長度, 填的字)]，位置加上 base；canon：整段就是 Canon 的製造商資料（CR3 的 CMT3）"""
    out = []
    try:
        more = pic_exif_more(b)
        if canon and b[:2] in (b"II", b"MM"):
            more = {"mkn": (struct.unpack_from(("<" if b[:2] == b"II" else ">") + "I", b, 4)[0], len(b)), "make": "Canon"}
        for kind, tag, typ, cnt, vo, e in pic_tiff_walk(b):
            if tag in PIC_PRIV_EXIF and kind in ("0", "x"):
                out.append((base + vo, min(TIFF_SZ.get(typ, 1) * cnt, 256), 0))
        got = pic_mkn_walk(b, more)
        if got and got[0] in PIC_PRIV_MKN:
            name, walk, (mb, me) = got
            want = PIC_PRIV_MKN[name]
            for kind, tag, typ, cnt, vo, e in walk:
                sz = TIFF_SZ.get(typ, 1) * cnt
                if name == "olympus" and tag == 0x2010:       # Equipment 子目錄：偏移從製造商資料開頭算
                    off = struct.unpack_from(e + "I", b, vo)[0] if typ in (4, 13) else vo - mb
                    for _k, t2, ty2, c2, v2, _e in pic_tiff_walk(b, mb, me, off, 2, "q"):
                        if t2 in PIC_PRIV_OLY:
                            out.append((base + v2, min(TIFF_SZ.get(ty2, 1) * c2, 256), 0))
                    continue
                if tag in want:
                    out.append((base + vo, 5 if name == "canon" and tag == 0x4019 else min(sz, 256), 0))   # Canon LensInfo：前 5 個位元組是鏡頭序號
    except (struct.error, IndexError, ValueError, OverflowError):
        pass
    return out


def pic_priv_spans(f):
    """朋友下載原圖前：這個檔案（開好的，看完會回到開頭）裡要蓋掉的地方 [(位置, 長度, 填的字)]（EXIF 0、XMP 空白）"""
    out = set()
    try:
        size = os.fstat(f.fileno()).st_size
        f.seek(0)
        head = f.read(16 << 20)
        if head[:2] in (b"II", b"MM"):                     # TIFF 類的原始檔（NEF、ARW、DNG、RW2、ORF…）
            out.update(pic_priv_tiff(head, 0))
        if head[4:12] == b"ftypcrx ":                      # Canon CR3
            for k, (p0, d) in alb_cr3_cmt(f, size, pos=True).items():
                if k in ("CMT1", "CMT2", "CMT3"):
                    out.update(pic_priv_tiff(d, p0, canon=k == "CMT3"))
        hits, pos, tail = [], 0, b""
        f.seek(0)
        while pos < size and len(hits) < 64:              # 整個檔案找 EXIF（JPEG 裡的預覽、MPF 第二張也有一份）和 XMP
            ch = f.read(8 << 20)
            if not ch:
                break
            buf, b0 = tail + ch, pos - len(tail)
            for m in PIC_PRIV_EX.finditer(buf):
                if b0 + m.start() not in hits:
                    hits.append(b0 + m.start())
            for rx, gs in ((PIC_PRIV_XA, (1, 2)), (PIC_PRIV_XE, (2,))):
                for m in rx.finditer(buf):
                    g = next(g for g in gs if m.start(g) >= 0)
                    out.add((b0 + m.start(g), m.end(g) - m.start(g), 0x20))
            pos += len(ch)
            tail = buf[-1024:]
        for q in hits[:64]:
            f.seek(q + 6)
            out.update(pic_priv_tiff(f.read(1 << 20), q + 6))
    except (OSError, struct.error, ValueError, OverflowError):
        pass
    try:
        f.seek(0)
    except OSError:
        pass
    return sorted(s for s in out if s[1] > 0)


def pic_priv_patch(buf, at, spans):
    """buf 是檔案從 at 開始的一段：蓋掉落在裡面的部分（回傳同長度）"""
    if not spans:
        return buf
    b, end = None, at + len(buf)
    for p, n, fill in spans:
        if p >= end or p + n <= at:
            continue
        if b is None:
            b = bytearray(buf)
        s0, s1 = max(p, at) - at, min(p + n, end) - at
        b[s0:s1] = bytes([fill]) * (s1 - s0)
    return bytes(b) if b is not None else buf


def pic_priv_copy(f, w, spans):
    """從 f 現在的位置讀到底、蓋掉後寫進 w（一次 1 MB）"""
    at = f.tell()
    while True:
        ch = f.read(1 << 20)
        if not ch:
            return
        w.write(pic_priv_patch(ch, at, spans))
        at += len(ch)


# ── ExifTool（2026-12-09 使用者同意）：官方的程式，讀各家製造商資料比自己寫完整；只拿防手震、對焦方式、偵測到的主體、快門種類，
#    其他（序號、姓名、定位）一律不拿。裝在 PIC_ET_DIR（跟哨兵分開，更新哨兵不會蓋掉），每天跟官網對版本，SHA2-256 對過、試跑過才換上；
#    跑的時候只從標準輸入給照片開頭一段、不准寫檔、限記憶體和時間、root 跑的哨兵換成 nobody；沒裝、沒 Perl、出錯一律照舊用自己讀的 ──
PIC_ET_DIR = os.environ.get("SENTINEL_EXIFTOOL_DIR") or "/opt/vps-sentinel-exiftool"
PIC_ET_VER = "https://exiftool.org/ver.txt"
PIC_ET_SUM = "https://exiftool.org/checksums.txt"
PIC_ET_TGZ = "https://sourceforge.net/projects/exiftool/files/Image-ExifTool-{v}.tar.gz/download"
PIC_ET_TAGS = ("ImageStabilization", "VibrationReduction", "FocusMode", "FocusMode2", "AFAreaMode", "AFDetectedSubject", "SubjectDetection",
               "AISubjectTrackingMode", "ShutterMode", "ShutterType", "ElectronicFrontCurtainShutter",
               # 機內動態範圍（dr）：Canon、Sony、Nikon、松下、Pentax、OM（富士自己讀得到）
               "HighlightTonePriority", "AutoLightingOptimizer", "DynamicRangeOptimizer", "ActiveD-Lighting", "IntelligentD-Range",
               "DynamicRangeExpansion", "Gradation",
               # 特殊拍法（pm）：高解析、景深合成、HDR、多重曝光、即時合成這類（松下自己讀得到，讀到的優先）
               "StackedImage", "MultipleExposureMode", "PixelShiftActive", "PixelShiftShots", "CompositeImageMode", "HDR", "HDRSetting",
               "MultiFrameNoiseReduction", "FocusBracketing",
               # 相片風格（st）：OM／Olympus 圖像模式和藝術濾鏡、Sigma 色彩模式、賓得士自訂影像（其他家自己讀得到）
               "PictureMode", "ArtFilter", "ImageTone")
PIC_ET_MAKES = re.compile(r"SONY|CANON|NIKON|OLYMPUS|OM DIGITAL|OM SYSTEM|FUJIFILM|PENTAX|RICOH|PANASONIC|LEICA|SIGMA", re.I)
# 照 ExifTool 的英文值（小寫、去掉空白）；表上沒有的不寫
PIC_ET_OLY_PM = {"vivid": "鮮豔", "natural": "自然", "muted": "平淡", "portrait": "人像", "i-enhance": "i-Finish", "e-portrait": "e-Portrait",
                 "colorcreator": "色彩創作", "underwater": "水中", "colorprofile1": "色彩設定檔 1", "colorprofile2": "色彩設定檔 2",
                 "colorprofile3": "色彩設定檔 3", "monochromeprofile1": "單色設定檔 1", "monochromeprofile2": "單色設定檔 2",
                 "monochromeprofile3": "單色設定檔 3", "monochromeprofile4": "單色設定檔 4", "monotone": "單色", "sepia": "棕褐色"}
PIC_ET_OLY_ART = {"softfocus": "柔焦", "popart": "普普藝術", "pale&lightcolor": "淡雅色彩", "lighttone": "柔光", "pinhole": "針孔",
                  "grainyfilm": "粗粒子底片", "underwater": "水中", "diorama": "立體模型", "crossprocess": "交叉沖印", "fisheye": "魚眼",
                  "drawing": "素描", "gentlesepia": "柔和棕褐色", "dramatictone": "戲劇色調", "punk": "龐克", "sparkle": "星光",
                  "watercolor": "水彩", "keyline": "線條", "miniature": "微縮", "reflection": "倒影", "fragmented": "碎片",
                  "vintage": "復古", "partialcolor": "局部色彩", "bleachbypass": "漂白效果", "instantfilm": "即時底片"}
PIC_ET_SIGMA = {"standard": "標準", "vivid": "鮮豔", "neutral": "中性", "portrait": "人像", "landscape": "風景", "cinema": "電影",
                "sunsetred": "夕陽紅", "forestgreen": "森林綠", "fovclassicblue": "FOV 經典藍", "fovclassicyellow": "FOV 經典黃",
                "tealandorange": "青橙", "monochrome": "單色", "b&w": "黑白", "sepia": "棕褐色", "powderblue": "粉藍", "warmgold": "暖金"}
PIC_ET_PTX = {"natural": "自然", "bright": "明亮", "portrait": "人像", "landscape": "風景", "vibrant": "鮮豔", "monochrome": "單色",
              "muted": "柔和", "reversalfilm": "正片", "bleachbypass": "漂白效果", "radiant": "豔麗", "crossprocessing": "交叉處理",
              "flat": "平淡", "standard": "標準", "hard": "硬調", "soft": "柔和", "vivid": "鮮豔", "monotone": "單色",
              "softmonotone": "柔和單色", "hardmonotone": "硬調單色", "hi-contrastb&w": "高反差黑白", "positivefilm": "正片",
              "bleachbypass2": "漂白效果", "retro": "復古", "hdrtone": "HDR 色調", "crossprocessing2": "交叉沖印", "negativefilm": "負片",
              "solid": "紮實", "highcontrast": "高對比", "grainy": "粗顆粒"}
PIC_ET_SEM = threading.Semaphore(2)                          # 同時最多兩個，建相簿時不吃光處理器
PIC_ET_ST = {"v": "", "t": 0, "err": ""}


def pic_et_bin():
    """(perl, exiftool) 或 None"""
    perl, et = shutil.which("perl"), os.path.join(PIC_ET_DIR, "cur", "exiftool")
    return (perl, et) if perl and os.path.isfile(et) else None


def pic_et_run(args, data=b"", bins=None, timeout=20):
    """跑 ExifTool（照片從標準輸入給）；回傳 CompletedProcess 或 None"""
    bins = bins or pic_et_bin()
    if not bins:
        return None
    cmd = ["/bin/sh", "-c", 'ulimit -v 1048576 2>/dev/null; ulimit -t 30 2>/dev/null; ulimit -f 0 2>/dev/null; exec "$@"', "sh",
           bins[0], bins[1], "-config", "", *args]
    kw = {"user": 65534, "group": 65534, "extra_groups": []} if hasattr(os, "geteuid") and os.geteuid() == 0 else {}
    try:
        with PIC_ET_SEM:
            return subprocess.run(cmd, input=data, capture_output=True, timeout=timeout, cwd="/",   # noqa: S603
                                  env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": "/nonexistent"}, **kw)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def pic_et_style(d, make):
    """相片風格（自己讀不到的幾家）：OM／Olympus 圖像模式（藝術濾鏡寫哪一種）、Sigma 色彩模式、賓得士自訂影像"""
    k = lambda x: re.sub(r"\s", "", str(x or "").split(";")[0]).lower()
    mk = str(make or "").upper()
    if re.search(r"OLYMPUS|OM DIGITAL|OM SYSTEM", mk):
        pm, art = k(d.get("PictureMode")), k(d.get("ArtFilter"))
        for suf in ("", "iii", "ii", "i"):            # Pop Art II、Watercolor I 這種：後面的羅馬數字照寫
            if art and art != "off" and art.endswith(suf) and art[:len(art) - len(suf)] in PIC_ET_OLY_ART:
                return {"sl": "藝術濾鏡", "st": PIC_ET_OLY_ART[art[:len(art) - len(suf)]] + (" " + suf.upper() if suf else "")}
        if pm in PIC_ET_OLY_PM:
            return {"sl": "圖像模式", "st": PIC_ET_OLY_PM[pm]}
    elif "SIGMA" in mk:
        if k(d.get("PictureMode")) in PIC_ET_SIGMA:
            return {"sl": "色彩模式", "st": PIC_ET_SIGMA[k(d.get("PictureMode"))]}
    elif re.search(r"PENTAX|RICOH", mk):
        if k(d.get("ImageTone")) in PIC_ET_PTX:
            return {"sl": "自訂影像" if "PENTAX" in mk else "影像控制", "st": PIC_ET_PTX[k(d.get("ImageTone"))]}
    return {}


def pic_et_map(d, make=""):
    """ExifTool 給的英文值 → {is 防手震, af 對焦方式, sub 偵測到的主體, sh 快門種類, dr 機內動態範圍, pm 特殊拍法, sl／st 相片風格}；認不得的不寫（不會冒出英文）"""
    out = dict(pic_et_style(d, make))
    v = lambda k: str(d.get(k) if d.get(k) is not None else "").strip().lower()
    for k in ("ImageStabilization", "VibrationReduction"):
        s = v(k)
        if not s or s in ("n/a", "unknown"):
            continue
        if re.search(r"\boff\b|^none\b", s) and not re.search(r"\bon\b", s):
            out["is"] = "關"
        elif "pan" in s:
            out["is"] = "開・追焦"
        elif re.search(r"^(on|shoot only|dynamic|optical|sensor-shift|normal|sport|active)\b|\bon\b|s-is", s):
            out["is"] = "開"
        break
    for s in (v("FocusMode").split(";")[0], v("FocusMode2")):   # 富士的 FocusMode 只寫 Auto／Manual，AF-S／AF-C 在 FocusMode2
        for rx, t in ((r"manual|^mf\b|^m$|^af-m$", "手動對焦"), (r"af-c|ai servo|continuous|c-af|servo", "連續對焦"),
                      (r"af-s|one-shot|single|s-af|dmf", "單次對焦"), (r"af-a|ai focus", "自動對焦"), (r"af-f", "彈性對焦")):
            if s and re.search(rx, s):
                out["af"] = t
                break
        if "af" in out:
            break

    def subj(s):
        for rx, t in ((r"human|person|people|face", "人"), (r"bird", "鳥"), (r"insect", "昆蟲"), (r"animal|dog|cat", "動物"),
                      (r"airplane|aircraft|plane", "飛機"), (r"train", "火車"), (r"motorsport|car\b|vehicle|motorcycle", "交通工具")):
            if re.search(rx, s):
                return t + ("（眼）" if "eye" in s else "")
        return None
    oly = v("AISubjectTrackingMode")
    for s in (v("AFDetectedSubject"), oly.split(";")[0] if "found" in oly and "not found" not in oly else "", v("AFAreaMode"), v("SubjectDetection")):
        t = subj(s) if s else None
        if t:
            out["sub"] = t
            break
    else:
        if v("SubjectDetection") == "auto":
            out["sub"] = "自動辨識"
    for s in (v("ShutterType"), v("ShutterMode")):
        if not s:
            continue
        if re.search(r"first curtain|front curtain|efc", s):
            out["sh"] = "efc"
        elif "electronic" in s or "silent" in s:
            out["sh"] = "e"
        elif "mechanical" in s:
            out["sh"] = "m"
        if "sh" in out:
            break
    if "sh" not in out and v("ElectronicFrontCurtainShutter") == "on":
        out["sh"] = "efc"
    lv = {"low": "弱", "standard": "標準", "normal": "標準", "strong": "強", "high": "強", "auto": "自動", "advanced auto": "自動"}
    dr = []
    s = v("HighlightTonePriority")                     # Canon：高光色調優先（新機型 2 是「加強」）
    if s in ("on", "enable"):
        dr.append("高光色調優先")
    elif s == "unknown (2)":
        dr.append("高光色調優先 加強")
    if v("AutoLightingOptimizer") in ("low", "standard", "strong"):
        dr.append("自動亮度優化 " + lv[v("AutoLightingOptimizer")])
    s = v("DynamicRangeOptimizer")                     # Sony：動態範圍優化
    m = re.fullmatch(r"(?:advanced )?lv(\d)", s)
    if s in lv or m:
        dr.append("動態範圍優化 " + (f"等級 {m[1]}" if m else lv[s]))
    s = v("ActiveD-Lighting")                          # Nikon：動態 D-Lighting
    m = re.fullmatch(r"extra high(?: (\d))?", s)
    if s in ("low", "normal", "high", "auto") or m:
        dr.append("動態 D-Lighting " + (("極高" + (f" {m[1]}" if m[1] else "")) if m else {"high": "高", "low": "低"}.get(s, lv.get(s))))
    if v("IntelligentD-Range") in ("low", "standard", "high"):   # 松下：智慧動態範圍
        dr.append("智慧動態範圍 " + {"low": "低", "standard": "標準", "high": "高"}[v("IntelligentD-Range")])
    if re.match(r"on\b", v("DynamicRangeExpansion")):  # Pentax：高光補償
        dr.append("高光補償")
    s = v("Gradation").split(";")[0].strip()           # OM：階調
    if s in ("low key", "high key"):
        dr.append("階調 " + ("低調" if s == "low key" else "高調"))
    if dr:
        out["dr"] = "、".join(dr)
    s = v("StackedImage")                              # OM：即時合成、即時減光、高解析、景深合成
    n = re.search(r"\((\d+) images\)", s)
    n = f"（{n[1]} 張）" if n else ""
    for rx, t in ((r"^live composite", "即時合成" + n), (r"^live time|^live bulb", "即時 B 快門" + n), (r"^gnd(\d+)", "即時漸層減光"),
                  (r"^nd(\d+)", "即時減光"), (r"^hdr", "HDR 合成"), (r"^tripod high", "高解析模式（腳架）"),
                  (r"^hand-held high", "高解析模式（手持）"), (r"^focus-stacked", "景深合成" + n)):
        m = re.search(rx, s)
        if m:
            out["pm"] = t + (f" {'G' if '漸層' in t else ''}ND{m[1]}" if "減光" in t else "")
            break
    if "pm" not in out:
        s = v("MultipleExposureMode").split(";")[0].strip()
        if s == "live composite":
            out["pm"] = "即時合成"
        elif s.startswith("on"):
            out["pm"] = "多重曝光"
    if "pm" not in out:
        ps = v("PixelShiftShots")
        if v("PixelShiftActive") == "yes" or (ps.isdigit() and int(ps) > 1):
            out["pm"] = "像素偏移高解析" + (f"（{ps} 張）" if ps.isdigit() and int(ps) > 1 else "")
    if "pm" not in out:
        s = v("CompositeImageMode")                    # 富士
        t = {"hdr": "HDR 合成", "multi-exposure": "多重曝光", "pro low-light": "多張降噪", "panorama": "全景"}.get(s)
        if not t and (re.match(r"(on|auto)\b", v("HDR")) or v("HDRSetting").startswith("on")):
            t = "HDR 合成"
        if not t and v("MultiFrameNoiseReduction") == "on":
            t = "多張降噪"
        if not t and v("FocusBracketing") in ("on", "enable"):
            t = "對焦包圍"
        if t:
            out["pm"] = t
    return out


def pic_et_maker(path, make, raw=False, model=""):
    """用 ExifTool 補自己讀不到的製造商資料（只給照片開頭：JPEG 2 MB、原始檔 16 MB）"""
    if not PIC_ET_MAKES.search(str(make or "")) or not pic_et_bin():
        return {}
    try:
        with open(path, "rb") as f:
            data = f.read((16 if raw else 2) << 20)
    except OSError:
        return {}
    r = pic_et_run(["-j", "-G0", "-fast", "-q", "-q", *[f"-{t}" for t in PIC_ET_TAGS], "-"], data)
    if not r or not r.stdout:
        return {}
    try:
        j = json.loads(r.stdout.decode("utf-8", "replace"))[0]
    except (ValueError, IndexError, KeyError, TypeError):
        return {}
    if not isinstance(j, dict):
        return {}
    return pic_et_map({k.split(":", 1)[1]: x for k, x in j.items() if k.startswith("MakerNotes:") and k.split(":", 1)[1] in PIC_ET_TAGS},
                      f"{make} {model}")


def pic_et_get(url, cap):
    req = urllib.request.Request(url, headers={"User-Agent": "vps-sentinel"})
    with urllib.request.urlopen(req, timeout=120) as r:
        b = r.read(cap + 1)
    if len(b) > cap:
        raise ValueError("檔案太大")
    return b


def pic_et_sum(text, v):
    """官網 checksums.txt 裡這一版的 SHA2-256"""
    m = re.search(rf"^SHA2-256\(Image-ExifTool-{re.escape(v)}\.tar\.gz\)=\s*([0-9a-f]{{64}})\s*$", text, re.M)
    return m[1] if m else None


def pic_et_untar(tgz, dst, v):
    """安全解開：只收 Image-ExifTool-版本/ 底下的一般檔案和資料夾；連結、裝置不收；跑出去的路徑整包不要"""
    top = f"Image-ExifTool-{v}"
    total = 0
    with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as t:
        for k, m in enumerate(t):
            if k > 5000:
                raise ValueError("檔案太多")
            parts = m.name.split("/")
            if parts[0] != top or ".." in parts or "\\" in m.name or m.name.startswith("/"):
                raise ValueError("壓縮檔裡有不該有的路徑")
            rel = "/".join(x for x in parts[1:] if x)
            if not rel:
                continue
            p = os.path.join(dst, rel)
            if m.isdir():
                os.makedirs(p, mode=0o755, exist_ok=True)
                os.chmod(p, 0o755)
            elif m.isfile():
                total += m.size
                if total > 128 << 20:
                    raise ValueError("解開太大")
                os.makedirs(os.path.dirname(p), mode=0o755, exist_ok=True)
                with t.extractfile(m) as src, open(p, "wb") as o:
                    shutil.copyfileobj(src, o)
                os.chmod(p, 0o644)


def pic_et_cur():
    try:
        return os.readlink(os.path.join(PIC_ET_DIR, "cur")).removeprefix("Image-ExifTool-")
    except OSError:
        return ""


def pic_et_update():
    """跟官網對版本：新版下載下來、跟官網公布的 SHA2-256 對過、試跑過才換上；任何一步失敗就留舊版"""
    perl = shutil.which("perl")
    if not perl:
        return "主機沒有 Perl，不裝"
    v = pic_et_get(PIC_ET_VER, 64).decode("ascii", "replace").strip()
    if not re.fullmatch(r"\d{1,3}\.\d{1,3}", v):
        raise ValueError("官網的版本號看不懂")
    if pic_et_cur() == v and pic_et_bin():
        return f"已是最新（{v}）"
    want = pic_et_sum(pic_et_get(PIC_ET_SUM, 1 << 16).decode("utf-8", "replace"), v)
    if not want:
        raise ValueError("官網沒有這一版的雜湊值")
    tgz = pic_et_get(PIC_ET_TGZ.format(v=v), 64 << 20)
    if hashlib.sha256(tgz).hexdigest() != want:
        raise ValueError("下載的檔案跟官網公布的雜湊值對不上")
    os.makedirs(PIC_ET_DIR, mode=0o755, exist_ok=True)
    os.chmod(PIC_ET_DIR, 0o755)
    tmp = os.path.join(PIC_ET_DIR, f".new-{v}")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, mode=0o755)
    os.chmod(tmp, 0o755)
    try:
        pic_et_untar(tgz, tmp, v)
        r = pic_et_run(["-ver"], b"", (perl, os.path.join(tmp, "exiftool")))
        if not r or r.returncode or r.stdout.decode("ascii", "replace").strip() != v:
            raise ValueError("新版試跑不起來")
        final = os.path.join(PIC_ET_DIR, f"Image-ExifTool-{v}")
        shutil.rmtree(final, ignore_errors=True)
        os.rename(tmp, final)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    old = pic_et_cur()
    ln = os.path.join(PIC_ET_DIR, "cur.new")
    if os.path.lexists(ln):
        os.remove(ln)
    os.symlink(f"Image-ExifTool-{v}", ln)
    os.replace(ln, os.path.join(PIC_ET_DIR, "cur"))
    for n in os.listdir(PIC_ET_DIR):                        # 留新版和上一版，其他的清掉
        if n.startswith("Image-ExifTool-") and n not in (f"Image-ExifTool-{v}", f"Image-ExifTool-{old}"):
            shutil.rmtree(os.path.join(PIC_ET_DIR, n), ignore_errors=True)
    return f"更新到 {v}"


def pic_et_loop():
    """有用相簿、主機有 Perl 才做：開機 2 分鐘後、之後每天跟官網對一次"""
    time.sleep(120)
    while True:
        if os.path.exists(ALB_FILE) and shutil.which("perl"):
            try:
                msg = pic_et_update()
                PIC_ET_ST.update(v=pic_et_cur(), t=time.time(), err="")
                if not msg.startswith("已是最新"):
                    log(f"相簿讀相機資料的 ExifTool：{msg}")
            except (OSError, ValueError, urllib.error.URLError, tarfile.TarError, subprocess.SubprocessError) as e:
                PIC_ET_ST.update(t=time.time(), err=str(e)[:200])
                log(f"相簿讀相機資料的 ExifTool 更新失敗：{e!r}"[:300])
        time.sleep(86400)
