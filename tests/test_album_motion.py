"""相簿：安卓的動態照片（Samsung、Google Pixel）：照片檔案後面接著一段 MP4，要找出來當原況照片那段會動的"""
import os
import shutil
import struct
import subprocess
import tempfile
import unittest

from test_passkey import load_sentinel

S = load_sentinel()

MP4 = b"\0\0\0\x18ftypmp42\0\0\0\0mp42isom" + b"\0\0\0\x08free" + b"m" * 500   # 假的 MP4 開頭就夠找位置
JPG = b"\xff\xd8\xff\xe1" + b"\0" * 200 + b"\xff\xd9"


def xmp(body):
    return b"\xff\xd8\xff\xe1\x01\x00http://ns.adobe.com/xap/1.0/\0<x:xmpmeta>" + body.encode() + b"</x:xmpmeta>" + b"\0" * 100 + b"\xff\xd9"


def sef(photo, clip, name=b"MotionPhoto_Data"):
    """Samsung 舊款的檔尾：資料區塊（標記、名字長度、名字、影片）＋ SEFH 目錄 ＋ 目錄長度 ＋ SEFT"""
    blk = b"\0\0\x30\x0a" + struct.pack("<I", len(name)) + name + clip
    d = b"SEFH" + struct.pack("<II", 106, 1)
    noff = len(blk)                                    # 從目錄開頭往前數幾個位元組是資料區塊
    d += struct.pack("<HHII", 0, 0x0a30, noff, len(blk))
    return photo + blk + d + struct.pack("<I", len(d)) + b"SEFT"


class Motion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp(prefix="vs-motion-")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def put(self, name, data):
        f = os.path.join(self.d, name)
        with open(f, "wb") as fh:
            fh.write(data)
        return f

    def test_google_container(self):
        """Google 新版：Container 列出主圖和 MotionPhoto 兩項，影片長度從檔尾算回來"""
        head = xmp('<rdf:Description Camera:MotionPhoto="1" Camera:MotionPhotoVersion="1"><Container:Directory><rdf:Seq>'
                   '<rdf:li><Container:Item Item:Mime="image/jpeg" Item:Semantic="Primary" Item:Length="0" Item:Padding="0"/></rdf:li>'
                   f'<rdf:li><Container:Item Item:Mime="video/mp4" Item:Semantic="MotionPhoto" Item:Length="{len(MP4)}"/></rdf:li>'
                   '</rdf:Seq></Container:Directory></rdf:Description>')
        f = self.put("pxl.jpg", head + MP4)
        self.assertEqual(S.alb_motion(f), (len(head), len(MP4)))

    def test_google_old(self):
        """Google 舊版：MicroVideoOffset 就是影片從檔尾往前幾個位元組"""
        head = xmp(f'<rdf:Description GCamera:MicroVideo="1" GCamera:MicroVideoVersion="1" GCamera:MicroVideoOffset="{len(MP4)}"/>')
        f = self.put("mv.jpg", head + MP4)
        self.assertEqual(S.alb_motion(f), (len(head), len(MP4)))

    def test_samsung_sef(self):
        f = self.put("sm.jpg", sef(JPG, MP4))
        self.assertEqual(S.alb_motion(f), (len(JPG) + 8 + 16, len(MP4)))

    def test_heic_mpvd(self):
        """Samsung 的 HEIC：最上層的 mpvd 盒子裝影片"""
        ftyp = b"\0\0\0\x18ftypheic\0\0\0\0mif1heic"
        meta = struct.pack(">I", 40) + b"meta" + b"\0" * 32
        f = self.put("sm.heic", ftyp + meta + struct.pack(">I", 8 + len(MP4)) + b"mpvd" + MP4)
        self.assertEqual(S.alb_motion(f), (len(ftyp) + len(meta) + 8, len(MP4)))

    def test_not_motion(self):
        """一般照片、寫了是動態照片但位置不是 MP4、亂寫的長度：都不算"""
        self.assertIsNone(S.alb_motion(self.put("plain.jpg", JPG + b"x" * 1000)))
        head = xmp('<rdf:Description GCamera:MicroVideo="1" GCamera:MicroVideoOffset="600"/>')
        self.assertIsNone(S.alb_motion(self.put("bad.jpg", head + b"z" * 600)))
        head = xmp('<rdf:Description GCamera:MicroVideo="1" GCamera:MicroVideoOffset="99999999"/>')
        self.assertIsNone(S.alb_motion(self.put("big.jpg", head + MP4)))
        self.assertIsNone(S.alb_motion(self.put("other.jpg", sef(JPG, MP4, b"Image_UTC_Data"))))
        self.assertIsNone(S.alb_motion(self.put("heif.heic", b"\0\0\0\x18ftypheic\0\0\0\0mif1heic" + b"\0\0\0\x10meta" + b"\0" * 8)))
        self.assertIsNone(S.alb_motion(os.path.join(self.d, "nope.jpg")))

    def test_clip(self):
        """切出來的短片跟原本那段一樣"""
        f = self.put("sm2.jpg", sef(JPG, MP4))
        off, ln = S.alb_motion(f)
        with S.alb_motion_clip(f, [off, ln]) as t:
            self.assertEqual(t.read(), MP4)

    @unittest.skipUnless(shutil.which("ffmpeg"), "沒有 ffmpeg")
    def test_real_clip_plays(self):
        """真的 MP4 接在照片後面：ffmpeg 從切出來的那段讀得到 1 秒影片"""
        mp4 = os.path.join(self.d, "c.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=1", "-c:v", "libx264", "-movflags", "+faststart", mp4], check=True)
        with open(mp4, "rb") as fh:
            clip = fh.read()
        f = self.put("real.jpg", sef(JPG, clip))
        sub = S.alb_motion(f)
        self.assertEqual(sub[1], len(clip))
        with S.alb_motion_clip(f, sub) as t:
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "-i", "fd:"], stdin=t, capture_output=True, text=True)
        self.assertAlmostEqual(float(r.stdout.strip()), 1.0, delta=0.1)

    def test_meta_and_pair(self):
        """讀照片資料時記下位置；版本號加一，舊照片會重讀一次"""
        f = self.put("pair.jpg", sef(JPG, MP4))
        self.assertGreaterEqual(S.ALB_MV, 17)
        m = S.alb_meta(f)
        self.assertEqual(m.get("mp"), list(S.alb_motion(f)))


if __name__ == "__main__":
    unittest.main()
