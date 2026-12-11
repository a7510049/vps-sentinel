"""iPhone 的色溫：iPhone 12 以後寫在 Apple 自己的製造商資料（0x002D ColorTemperature），照片資訊畫色溫刻度"""
import os
import shutil
import struct
import subprocess
import tempfile
import unittest

from test_passkey import load_sentinel

S = load_sentinel()


def apple_exif(k=5358, model=b"iPhone 15 Pro\0"):
    """EXIF（大端）：IFD0 的 Make、Model、ExifIFD → Exif IFD 的 MakerNote（Apple iOS，偏移從製造商資料開頭算）"""
    e = ">"

    def ifd(entries):
        out = struct.pack(e + "H", len(entries))
        for tag, typ, cnt, val in entries:
            out += struct.pack(e + "HHI", tag, typ, cnt) + val
        return out + struct.pack(e + "I", 0)
    make = b"Apple\0"
    p_ifd0 = 8
    p_make = p_ifd0 + 2 + 3 * 12 + 4
    p_model = p_make + len(make)
    p_exif = p_model + len(model)
    p_mkn = p_exif + 2 + 2 * 12 + 4
    mkn = b"Apple iOS\0\0\x01MM" + ifd([(0x0001, 9, 1, struct.pack(e + "i", 14)), (0x002D, 9, 1, struct.pack(e + "i", k))])
    b = b"MM\0*" + struct.pack(e + "I", p_ifd0)
    b += ifd([(0x010F, 2, len(make), struct.pack(e + "I", p_make)), (0x0110, 2, len(model), struct.pack(e + "I", p_model)),
              (0x8769, 4, 1, struct.pack(e + "I", p_exif))])
    b += make + model
    b += ifd([(0xA403, 3, 1, struct.pack(e + "HH", 0, 0)), (0x927C, 7, len(mkn), struct.pack(e + "I", p_mkn))])
    return b + mkn


class Apple(unittest.TestCase):
    def test_maker(self):
        b = apple_exif()
        self.assertEqual(S.pic_maker(b, S.pic_exif_more(b)).get("k"), 5358)
        b = apple_exif(k=1200)                              # 不合理的不寫
        self.assertNotIn("k", S.pic_maker(b, S.pic_exif_more(b)))

    @unittest.skipUnless(shutil.which("ffmpeg"), "沒有 ffmpeg")
    def test_jpeg(self):
        """一張真的 JPEG 塞進 iPhone 的 EXIF：照片資訊有色溫、白平衡自動"""
        d = tempfile.mkdtemp(prefix="vs-apple-")
        try:
            j = os.path.join(d, "a.jpg")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240", "-frames:v", "1", j], check=True)
            with open(j, "rb") as f:
                jpg = f.read()
            app1 = b"Exif\0\0" + apple_exif()
            f2 = os.path.join(d, "IMG_0001.jpg")
            with open(f2, "wb") as f:
                f.write(jpg[:2] + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + jpg[2:])
            x = S.alb_meta(f2)["x"]
            self.assertEqual(x.get("md"), "iPhone 15 Pro")
            self.assertEqual(x.get("wb"), 0)
            self.assertEqual((x.get("ms") or {}).get("k"), 5358)
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
