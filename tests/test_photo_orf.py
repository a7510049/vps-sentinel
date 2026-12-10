"""OM／Olympus 的原始檔（ORF）：大預覽圖在製造商資料的 CameraSettings 裡，以前找不到，整張打不開"""
import os
import shutil
import struct
import subprocess
import tempfile
import unittest

from test_passkey import load_sentinel

S = load_sentinel()


def orf(jpg, header=b"OM SYSTEM\0\0\0II\x04\0", ifd_at=16):
    """做一個最小的 ORF：IIRO 檔頭 → IFD0（Make、ExifIFD）→ Exif IFD（MakerNote）→ 製造商資料 IFD（0x2020）→ CameraSettings（0x101、0x102）→ JPEG"""
    e = "<"

    def ifd(entries, nxt=0):
        out = struct.pack(e + "H", len(entries))
        for tag, typ, cnt, val in entries:
            out += struct.pack(e + "HHI", tag, typ, cnt) + val
        return out + struct.pack(e + "I", nxt)
    make = b"OM Digital Solutions\0"
    p_ifd0 = 8
    p_make = p_ifd0 + 2 + 2 * 12 + 4
    p_exif = p_make + len(make)
    mkn_len = ifd_at + 2 + 2 * 12 + 4 + 2 * (2 + 2 * 12 + 4)
    p_mkn = p_exif + 2 + 12 + 4
    p_jpg = p_mkn + mkn_len + 64
    cs_rel = ifd_at + 2 + 2 * 12 + 4                   # CameraSettings、ImageProcessing 接在製造商資料的 IFD 後面（從製造商資料開頭算）
    ip_rel = cs_rel + 2 + 2 * 12 + 4
    mkn = header + b"\0" * (ifd_at - len(header))
    mkn += ifd([(0x2020, 13, 1, struct.pack(e + "I", cs_rel)), (0x2040, 13, 1, struct.pack(e + "I", ip_rel))])
    mkn += ifd([(0x101, 4, 1, struct.pack(e + "I", p_jpg - p_mkn)), (0x102, 4, 1, struct.pack(e + "I", len(jpg)))])
    mkn += ifd([(0x614, 4, 1, struct.pack(e + "I", 5184)), (0x615, 4, 1, struct.pack(e + "I", 3888))])
    b = b"IIRO" + struct.pack(e + "I", p_ifd0)
    b += ifd([(0x010F, 2, len(make), struct.pack(e + "I", p_make)), (0x8769, 4, 1, struct.pack(e + "I", p_exif))])
    b += make
    b += ifd([(0x927C, 7, len(mkn), struct.pack(e + "I", p_mkn))])
    b += mkn
    b += b"\0" * (p_jpg - len(b))
    return b + jpg


@unittest.skipUnless(shutil.which("ffmpeg"), "沒有 ffmpeg")
class Orf(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp(prefix="vs-orf-")
        j = os.path.join(cls.d, "p.jpg")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x480", "-frames:v", "1", j], check=True)
        with open(j, "rb") as f:
            cls.jpg = f.read()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def put(self, name, data):
        p = os.path.join(self.d, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def test_om_system(self):
        b = orf(self.jpg)
        f = self.put("P1.ORF", b)
        self.assertEqual(S.pic_raw_jpeg(f), (len(b) - len(self.jpg), len(self.jpg)))
        m = S.alb_meta(f)
        self.assertNotIn("bad", m)
        self.assertEqual((m["w"], m["h"]), (640, 480))
        self.assertEqual(m["x"].get("mk"), "OM Digital Solutions")
        self.assertEqual(m["x"].get("rs"), [5184, 3888])                 # 照片資訊寫真的像素數，不寫預覽的

    def test_olympus(self):
        b = orf(self.jpg, b"OLYMPUS\0II\x03\0", 12)
        f = self.put("P2.ORF", b)
        self.assertEqual(S.pic_raw_jpeg(f), (len(b) - len(self.jpg), len(self.jpg)))

    def test_not_jpeg(self):
        """位置上不是 JPEG 就不算（照舊當打不開）"""
        f = self.put("P3.ORF", orf(b"\0" * len(self.jpg)))
        self.assertIsNone(S.pic_raw_jpeg(f))


if __name__ == "__main__":
    unittest.main()
