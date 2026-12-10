"""相簿：相機的 AVCHD 影片（.MTS／.M2TS）：像素不是正方形要拉成 16:9、交錯掃描先去鋸齒、拍攝時間交給 ExifTool；朋友不能上傳"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from types import SimpleNamespace

from test_passkey import load_sentinel

S = load_sentinel()


@unittest.skipUnless(shutil.which("ffmpeg"), "沒有 ffmpeg")
class Avchd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp(prefix="vs-avchd-")
        cls.f = os.path.join(cls.d, "00000.MTS")
        # 跟真的 Sony AVCHD 一樣：像素 4:3（480×360 看起來是 640×360）、上場先的交錯掃描、杜比 AC-3 聲音、MPEG-TS 外殼
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=480x360:r=30:d=1", "-f", "lavfi", "-i", "sine=d=1",
                        "-vf", "setsar=4/3", "-c:v", "libx264", "-flags", "+ildct+ilme", "-x264-params", "tff=1", "-c:a", "ac3", "-f", "mpegts", cls.f], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def test_formats(self):
        self.assertTrue({".mts", ".m2ts"} <= S.ALB_VID)
        self.assertEqual(S.ALB_VTS, {".mts", ".m2ts"})

    def test_meta(self):
        """寬度照像素比例拉開、記下交錯掃描和像素比例；沒裝 ExifTool 就沒有拍攝時間（之後照檔案時間排）"""
        old = S.alb_et_avchd
        S.alb_et_avchd = lambda p: {}
        try:
            m = S.alb_vmeta(self.f)
        finally:
            S.alb_et_avchd = old
        self.assertEqual((m["w"], m["h"]), (640, 360))
        self.assertEqual(m.get("il"), 1)
        self.assertEqual(m.get("sar"), 1)
        self.assertNotIn("dt", m["x"])
        self.assertEqual(S.alb_vfix(m), "bwdif=mode=send_frame,scale='trunc(iw*sar/2)*2':ih,setsar=1,")
        self.assertEqual(S.alb_vfix({"vid": 1}), "")                  # 一般影片不多做事

    def test_filter_runs(self):
        """真的用 ffmpeg 跑一次封面、轉檔前面那段：出來是 640×360、正方形像素、不再是交錯掃描"""
        out = os.path.join(self.d, "o.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", self.f, "-vf", S.alb_vfix({"il": 1, "sar": 1}) + "scale=-2:360", "-c:v", "libx264", "-an", out], check=True)
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height,sample_aspect_ratio,field_order",
                            "-of", "json", out], capture_output=True, text=True, check=True)
        st = json.loads(r.stdout)["streams"][0]
        self.assertEqual((st["width"], st["height"]), (640, 360))
        self.assertIn(st.get("sample_aspect_ratio", "1:1"), ("1:1", "0:1"))
        self.assertIn(st.get("field_order", "progressive"), ("progressive", "unknown"))

    def test_exiftool_date(self):
        """ExifTool 讀到的拍攝時間（拿真的 Sony AVCHD 的值）：時間、時區、廠牌、定位"""
        old_bin, old_run = S.pic_et_bin, S.pic_et_run
        out = [{"SourceFile": "-", "DateTimeOriginal": "2007:08:12 13:37:45-04:00", "Make": "Sony", "GPSLatitude": 25.0339, "GPSLongitude": 121.5645}]
        S.pic_et_bin = lambda: ("perl", "exiftool")
        S.pic_et_run = lambda args, data=b"", bins=None, timeout=20: SimpleNamespace(stdout=json.dumps(out).encode())
        try:
            e = S.alb_et_avchd(self.f)
            out[0] = {"SourceFile": "-", "DateTimeOriginal": "0000:00:00 00:00:00"}
            bad = S.alb_et_avchd(self.f)
            S.pic_et_bin = lambda: None
            none = S.alb_et_avchd(self.f)
        finally:
            S.pic_et_bin, S.pic_et_run = old_bin, old_run
        self.assertEqual(e, {"dt": "2007:08:12 13:37:45", "oz": "-04:00", "mk": "Sony", "g": [25.0339, 121.5645, None, None]})
        self.assertEqual(bad, {})                                       # 相機沒設時間：不寫
        self.assertEqual(none, {})                                      # 沒裝 ExifTool


if __name__ == "__main__":
    unittest.main()
