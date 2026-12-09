"""相簿讀相機資料：Canon CR3 原始檔、修圖縮小過的照片（等效焦距）"""
import os
import struct
import tempfile
import unittest

from test_passkey import load_sentinel

S = load_sentinel()


def tiff(entries):
    """小端 TIFF，只有一層 IFD；entries = [(標籤, 型別, 個數, 值的位元組)]，放不進 4 個位元組的放後面"""
    n = len(entries)
    head = 8 + 2 + 12 * n + 4
    body, tail = b"", b""
    for tag, typ, cnt, val in entries:
        if len(val) <= 4:
            body += struct.pack("<HHI", tag, typ, cnt) + val.ljust(4, b"\0")
        else:
            body += struct.pack("<HHII", tag, typ, cnt, head + len(tail))
            tail += val + (b"\0" if len(val) & 1 else b"")
    return b"II*\0" + struct.pack("<I", 8) + struct.pack("<H", n) + body + struct.pack("<I", 0) + tail


def asc(s):
    b = s.encode() + b"\0"
    return (2, len(b), b)


def rat(*v):
    return (5, len(v), b"".join(struct.pack("<II", a, b) for a, b in v))


def box(t, data):
    return struct.pack(">I", 8 + len(data)) + t + data


def cr3():
    """最小的 CR3：moov 裡 Canon 的 uuid 放 CMT1～CMT4，一條軌道指到全尺寸預覽 JPEG"""
    cmt1 = tiff([(0x010F, *asc("Canon")), (0x0110, *asc("Canon EOS R8"))])
    cmt2 = tiff([(0x829A, *rat((1, 400))), (0x829D, *rat((56, 10))), (0x8827, 3, 1, struct.pack("<H", 100)),
                 (0x9003, *asc("2026:01:04 10:20:30"))])
    cmt3 = tiff([(0x95, *asc("RF85mm F1.4 L VCM"))])
    cmt4 = tiff([(1, *asc("N")), (2, *rat((25, 1), (2, 1), (0, 1))), (3, *asc("E")), (4, *rat((121, 1), (30, 1), (0, 1)))])
    uid = box(b"uuid", bytes.fromhex("85c0b687820f11e08111f4ce462b6a48") + box(b"CMT1", cmt1) + box(b"CMT2", cmt2)
              + box(b"CMT3", cmt3) + box(b"CMT4", cmt4))
    jpg = b"\xff\xd8" + b"\xff\xc0" + struct.pack(">HBHHB", 17, 8, 4000, 6000, 3) + b"\x01\x11\x00\x02\x11\x01\x03\x11\x01" + b"\xff\xfe" + struct.pack(">H", 1002) + b"\0" * 1000 + b"\xff\xd9"   # 預覽要超過 512 位元組才算
    ftyp = box(b"ftyp", b"crx \0\0\0\1crx isom")

    def moov(off):
        stsz = box(b"stsz", b"\0\0\0\0" + struct.pack(">II", len(jpg), 1))
        stco = box(b"stco", b"\0\0\0\0" + struct.pack(">II", 1, off))
        trak = box(b"trak", box(b"mdia", box(b"minf", box(b"stbl", stsz + stco))))
        return box(b"moov", uid + trak)
    off = len(ftyp) + len(moov(0))
    return ftyp + moov(off) + jpg


class Cr3Test(unittest.TestCase):
    def test_cr3_camera_data(self):
        """CR3 的相機資料不在預覽 JPEG 裡：要從 CMT1～CMT4 讀，光圈、快門、鏡頭、時間、定位都要有"""
        with tempfile.NamedTemporaryFile(suffix=".CR3", delete=False) as f:
            f.write(cr3())
            p = f.name
        try:
            m = S.alb_meta(p)
        finally:
            os.remove(p)
        x = m["x"]
        self.assertEqual((m["w"], m["h"]), (6000, 4000))
        self.assertEqual(x.get("mk"), "Canon")
        self.assertEqual(x.get("md"), "Canon EOS R8")
        self.assertEqual(x.get("et"), [1, 400])
        self.assertEqual(x.get("f"), 5.6)
        self.assertEqual(x.get("iso"), 100)
        self.assertEqual(x.get("ln"), "RF85mm F1.4 L VCM")
        self.assertTrue(x.get("dt", "").startswith("2026:01:04"))
        self.assertIsNotNone(m.get("g"))
        self.assertAlmostEqual(m["g"][0], 25.0333, places=3)


class CropTest(unittest.TestCase):
    def test_resized_in_editor(self):
        """修圖軟體縮小過的照片：感光元件解析度還是原尺寸的，不能拿縮小後的寬高算（80D 的 105 mm 以前算成 462 mm）"""
        # 80D：22.3 mm 寬 6000 點 → 每英吋 6834 點；縮小成 2200×1467
        t = {"fpx": (6834, 1), "fpy": (6834, 1), "fpu": 2, "pw": 2200, "ph": 1467, "sw": "Adobe Photoshop CC 2019 (Macintosh)"}
        x = {"mk": "Canon", "md": "Canon EOS 80D"}
        self.assertEqual(S.alb_crop(t, x), 1.6)
        t2 = dict(t, pw=6000, ph=4000, sw="Firmware Version 1.0.2")   # 相機直出：照感光元件解析度算
        self.assertAlmostEqual(S.alb_crop(t2, x), 1.6, delta=.05)


if __name__ == "__main__":
    unittest.main()
