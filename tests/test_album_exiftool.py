"""相簿：ExifTool 補製造商資料（只拿四樣、對照成中文）、自動更新（雜湊對過才換）、朋友下載原圖蓋掉序號和擁有者姓名"""
import hashlib
import io
import os
import shutil
import struct
import tarfile
import tempfile
import unittest

from test_passkey import load_sentinel

S = load_sentinel()


def tiff(entries, mkn=None):
    """小端 TIFF：IFD0 → ExifIFD（entries）；mkn 給了就當 MakerNote（0x927C）放進 ExifIFD"""
    ents = list(entries) + ([(0x927C, 7, len(mkn), mkn)] if mkn else [])
    ifd0 = 8
    exif = ifd0 + 2 + 12 + 4
    data = exif + 2 + 12 * len(ents) + 4
    body, tail = b"", b""
    for tag, typ, cnt, val in sorted(ents):
        if len(val) <= 4:
            body += struct.pack("<HHI", tag, typ, cnt) + val.ljust(4, b"\0")
        else:
            body += struct.pack("<HHII", tag, typ, cnt, data + len(tail))
            tail += val + (b"\0" if len(val) & 1 else b"")
    return (b"II*\0" + struct.pack("<I", ifd0) + struct.pack("<H", 1) + struct.pack("<HHII", 0x8769, 4, 1, exif) + struct.pack("<I", 0)
            + struct.pack("<H", len(ents)) + body + struct.pack("<I", 0) + tail)


def asc(s):
    b = s.encode() + b"\0"
    return (2, len(b), b)


def jpeg(exif_tiff, xmp):
    app1 = b"Exif\0\0" + exif_tiff
    x = b"http://ns.adobe.com/xap/1.0/\0" + xmp
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 17, 8, 10, 10, 3) + b"\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    return (b"\xff\xd8" + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + b"\xff\xe1" + struct.pack(">H", len(x) + 2) + x
            + sof + b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00" + b"\x12\x34\xff\x00\x56" + b"\xff\xd9")


class MapTest(unittest.TestCase):
    def test_real_values(self):
        """你給的範例照片裡 ExifTool 讀到的值（13.67）→ 中文"""
        self.assertEqual(S.pic_et_map({"ImageStabilization": "On", "FocusMode": "AF-C", "AFAreaMode": "Human Eye Tracking",
                                       "ElectronicFrontCurtainShutter": "On"}),
                         {"is": "開", "af": "連續對焦", "sub": "人（眼）", "sh": "efc"})                    # Sony A7 V
        self.assertEqual(S.pic_et_map({"VibrationReduction": "On", "FocusMode": "AF-C", "SubjectDetection": "Auto",
                                       "ShutterMode": "Electronic", "AFAreaMode": "3D-tracking"}),
                         {"is": "開", "af": "連續對焦", "sub": "自動辨識", "sh": "e"})                     # Nikon Z6 III
        self.assertEqual(S.pic_et_map({"ImageStabilization": "On (2)", "FocusMode": "AI Servo AF", "AFDetectedSubject": "Person",
                                       "ShutterMode": "Electronic First Curtain", "AFAreaMode": "Flexizone Single"}),
                         {"is": "開", "af": "連續對焦", "det": "人", "sh": "efc"})                         # Canon R8 II
        self.assertEqual(S.pic_et_map({"ImageStabilization": "On, S-IS Auto", "FocusMode": "Single AF; S-AF, Imager AF",
                                       "AISubjectTrackingMode": "Human; Object Found"}),
                         {"is": "開", "af": "單次對焦", "det": "人"})                                      # OM PEN
        self.assertEqual(S.pic_et_map({"SubjectDetection": "Animal", "AFDetectedSubject": "Bird"}),
                         {"sub": "動物", "det": "鳥"})
        self.assertEqual(S.pic_et_map({"AISubjectTrackingMode": "Human; Object Not Found"}), {})
        self.assertEqual(S.pic_et_map({"ImageStabilization": "Sensor-shift; On (mode 1, continuous); 0", "FocusMode": "Auto", "FocusMode2": "AF-S",
                                       "ShutterType": "Electronic"}),
                         {"is": "開", "af": "單次對焦", "sh": "e"})                                       # 富士 X-T5（raw.pixls.us）：FocusMode 只寫 Auto
        self.assertEqual(S.pic_et_map({"FocusMode": "Auto", "FocusMode2": "AF-C"})["af"], "連續對焦")
        self.assertEqual(S.pic_et_map({"FocusMode": "Manual", "FocusMode2": "AF-M"})["af"], "手動對焦")

    def test_unknown_values_dropped(self):
        """認不得的值不寫（網頁不會冒出英文）；關掉的、沒找到主體的不寫成有"""
        self.assertEqual(S.pic_et_map({"FocusMode": "Something New", "AFAreaMode": "Wide", "ShutterMode": "Auto"}), {})
        self.assertEqual(S.pic_et_map({"ImageStabilization": "Off"}), {"is": "關"})
        self.assertEqual(S.pic_et_map({"AISubjectTrackingMode": "Birds; Object Not Found"}), {})
        self.assertEqual(S.pic_et_map({"AFDetectedSubject": "No Face Detected", "AFAreaMode": "Face Detection Off"}), {})
        self.assertEqual(S.pic_et_map({"FocusMode": "Manual Focus (3)"}), {"af": "手動對焦"})
        self.assertEqual(S.pic_et_map({"ImageStabilization": "Panning"}), {"is": "開・追焦"})

    def test_dynamic_range(self):
        """機內動態範圍：範例照片的值（Canon R8 II、Nikon Z6III、Sony、OM、松下）→ 中文；關掉的不寫"""
        m = S.pic_et_map
        self.assertEqual(m({"HighlightTonePriority": "On", "AutoLightingOptimizer": "Standard"})["dr"], "高光色調優先、自動亮度優化 標準")
        self.assertEqual(m({"HighlightTonePriority": "Off", "AutoLightingOptimizer": "Standard"})["dr"], "自動亮度優化 標準")
        self.assertEqual(m({"HighlightTonePriority": "Unknown (2)"})["dr"], "高光色調優先 加強")
        self.assertEqual(m({"ActiveD-Lighting": "Auto"})["dr"], "動態 D-Lighting 自動")
        self.assertEqual(m({"ActiveD-Lighting": "Extra High 2"})["dr"], "動態 D-Lighting 極高 2")
        self.assertEqual(m({"ActiveD-Lighting": "Normal"})["dr"], "動態 D-Lighting 標準")
        self.assertEqual(m({"DynamicRangeOptimizer": "Auto"})["dr"], "動態範圍優化 自動")
        self.assertEqual(m({"DynamicRangeOptimizer": "Advanced Lv3"})["dr"], "動態範圍優化 等級 3")
        self.assertEqual(m({"IntelligentD-Range": "High"})["dr"], "智慧動態範圍 高")
        self.assertEqual(m({"Gradation": "High Key; User-Selected"})["dr"], "階調 高調")
        self.assertEqual(m({"DynamicRangeExpansion": "On; 0"})["dr"], "高光補償")
        for d in ({"HighlightTonePriority": "Off", "AutoLightingOptimizer": "Off"}, {"ActiveD-Lighting": "Off"}, {"DynamicRangeOptimizer": "Off"},
                  {"IntelligentD-Range": "Off"}, {"Gradation": "Normal; User-Selected"}, {"DynamicRangeExpansion": "Off; 0"},
                  {"ActiveD-Lighting": "Something New"}):
            self.assertNotIn("dr", m(d), d)

    def test_special_modes(self):
        """特殊拍法：高解析、景深合成、即時合成、多重曝光、HDR；範例照片的「沒有」都不寫"""
        m = S.pic_et_map
        self.assertEqual(m({"StackedImage": "Focus-stacked (8 images)"})["pm"], "景深合成（8 張）")
        self.assertEqual(m({"StackedImage": "Live Composite (120 images)"})["pm"], "即時合成（120 張）")
        self.assertEqual(m({"StackedImage": "ND8 (3EV)"})["pm"], "即時減光 ND8")
        self.assertEqual(m({"StackedImage": "GND4 (2EV)"})["pm"], "即時漸層減光 GND4")
        self.assertEqual(m({"StackedImage": "Hand-held high resolution (11 16)"})["pm"], "高解析模式（手持）")
        self.assertEqual(m({"StackedImage": "HDR2"})["pm"], "HDR 合成")
        self.assertEqual(m({"MultipleExposureMode": "On (2 frames); 1"})["pm"], "多重曝光")
        self.assertEqual(m({"MultipleExposureMode": "On (Series)"})["pm"], "多重曝光")
        self.assertEqual(m({"PixelShiftActive": "Yes"})["pm"], "像素偏移高解析")
        self.assertEqual(m({"PixelShiftShots": "20"})["pm"], "像素偏移高解析（20 張）")
        self.assertEqual(m({"CompositeImageMode": "Multi-exposure"})["pm"], "多重曝光")
        self.assertEqual(m({"HDR": "Auto"})["pm"], "HDR 合成")
        self.assertEqual(m({"HDRSetting": "On (Manual)"})["pm"], "HDR 合成")
        self.assertEqual(m({"MultiFrameNoiseReduction": "On"})["pm"], "多張降噪")
        self.assertEqual(m({"FocusBracketing": "Enable"})["pm"], "對焦包圍")
        for d in ({"StackedImage": "No"}, {"MultipleExposureMode": "Off; 1"}, {"MultipleExposureMode": "Off"}, {"PixelShiftActive": "No"},
                  {"PixelShiftShots": "0"}, {"CompositeImageMode": "n/a"}, {"HDR": "Off; Uncorrected image"}, {"HDRSetting": "Off"},
                  {"MultiFrameNoiseReduction": "Off"}, {"FocusBracketing": "Off"}, {"StackedImage": "Something New"}):
            self.assertNotIn("pm", m(d), d)

    def test_only_safe_tags(self):
        """只跟 ExifTool 要這幾樣：不拿序號、姓名、定位；照片從標準輸入給、不給路徑；不讀設定檔"""
        bad = ("serial", "owner", "artist", "copyright", "gps", "name", "author", "comment")
        for t in S.PIC_ET_TAGS:
            self.assertFalse(any(b in t.lower() for b in bad), t)
        seen = {}

        def fake(args, data=b"", bins=None, timeout=20):
            seen["args"], seen["data"] = args, data
            return None
        old_run, old_bin = S.pic_et_run, S.pic_et_bin
        S.pic_et_run, S.pic_et_bin = fake, lambda: ("perl", "exiftool")
        try:
            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
                f.write(b"\xff\xd8" + b"x" * 100)
                p = f.name
            self.assertEqual(S.pic_et_maker(p, "SONY"), {})
            self.assertEqual(S.pic_et_maker(p, "Apple"), {})            # 手機不跑
        finally:
            S.pic_et_run, S.pic_et_bin = old_run, old_bin
            os.remove(p)
        self.assertEqual(seen["args"][-1], "-")
        self.assertNotIn(p, seen["args"])
        self.assertTrue(seen["data"].startswith(b"\xff\xd8"))


class RenameTest(unittest.TestCase):
    def test_instant_film(self):
        """OM 藝術濾鏡的 Instant Film 叫「拍立得底片」；讀過的照片存著舊字也要換"""
        self.assertEqual(S.PIC_ET_OLY_ART["instantfilm"], "拍立得底片")
        o = {"n": "a.jpg", "mv": 1, "x": {"cam": "OM-1", "ms": {"sl": "藝術濾鏡", "st": "即時底片 II"}}}
        self.assertEqual(S.alb_renamed(o)["x"], {"cam": "OM-1", "ms": {"sl": "藝術濾鏡", "st": "拍立得底片 II"}})
        self.assertEqual(o["x"]["ms"]["st"], "即時底片 II")          # 原本那份不動，才看得出有變、會存檔
        for same in ({"n": "b"}, {"n": "c", "x": {}}, {"n": "d", "x": {"ms": {"st": "柔焦"}}}):
            self.assertEqual(S.alb_renamed(same), same)


class UpdateTest(unittest.TestCase):
    def test_checksum_line(self):
        text = ("SHA2-256(Image-ExifTool-13.67.tar.gz)= " + "a" * 64 + "\nSHA1(Image-ExifTool-13.67.tar.gz)= " + "b" * 40 + "\n")
        self.assertEqual(S.pic_et_sum(text, "13.67"), "a" * 64)
        self.assertIsNone(S.pic_et_sum(text, "13.68"))

    def test_untar_rejects_escape(self):
        """壓縮檔裡有跑出去的路徑、別的資料夾：整包不要"""
        for bad in ("../evil", "Image-ExifTool-1.0/../../evil", "/etc/evil", "Other/exiftool"):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as t:
                ti = tarfile.TarInfo(bad)
                ti.size = 1
                t.addfile(ti, io.BytesIO(b"x"))
            d = tempfile.mkdtemp()
            try:
                with self.assertRaises(ValueError):
                    S.pic_et_untar(buf.getvalue(), d, "1.0")
            finally:
                shutil.rmtree(d)

    def _tgz(self, v, script):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            for name, data in ((f"Image-ExifTool-{v}/exiftool", script), (f"Image-ExifTool-{v}/lib/x.pm", b"1;\n")):
                ti = tarfile.TarInfo(name)
                ti.size = len(data)
                t.addfile(ti, io.BytesIO(data))
            ln = tarfile.TarInfo(f"Image-ExifTool-{v}/link")      # 連結不收
            ln.type, ln.linkname = tarfile.SYMTYPE, "/etc/passwd"
            t.addfile(ln)
        return buf.getvalue()

    @unittest.skipUnless(shutil.which("perl"), "沒有 Perl")
    def test_update_verifies_hash(self):
        """新版要跟官網雜湊值對得上、試跑得起來才換上；對不上就留舊的"""
        d = tempfile.mkdtemp()
        os.chmod(d, 0o755)
        tgz = self._tgz("9.99", b'print "9.99\\n";\n')
        urls = {S.PIC_ET_VER: b"9.99\n", S.PIC_ET_SUM: f"SHA2-256(Image-ExifTool-9.99.tar.gz)= {hashlib.sha256(tgz).hexdigest()}\n".encode(),
                S.PIC_ET_TGZ.format(v="9.99"): tgz}
        old_dir, old_get = S.PIC_ET_DIR, S.pic_et_get
        S.PIC_ET_DIR, S.pic_et_get = os.path.join(d, "et"), lambda u, cap: urls[u]
        try:
            self.assertEqual(S.pic_et_update(), "更新到 9.99")
            self.assertEqual(S.pic_et_cur(), "9.99")
            self.assertFalse(os.path.lexists(os.path.join(S.PIC_ET_DIR, "Image-ExifTool-9.99", "link")))
            self.assertTrue(S.pic_et_update().startswith("已是最新"))
            urls[S.PIC_ET_VER] = b"10.00\n"                         # 下一版被動過手腳：雜湊對不上
            urls[S.PIC_ET_SUM] = b"SHA2-256(Image-ExifTool-10.00.tar.gz)= " + b"0" * 64 + b"\n"
            urls[S.PIC_ET_TGZ.format(v="10.00")] = self._tgz("10.00", b'print "10.00\\n";\n')
            with self.assertRaises(ValueError):
                S.pic_et_update()
            self.assertEqual(S.pic_et_cur(), "9.99")
        finally:
            S.PIC_ET_DIR, S.pic_et_get = old_dir, old_get
            shutil.rmtree(d)


class PrivacyTest(unittest.TestCase):
    def test_serial_and_owner_blanked(self):
        """朋友下載的原檔：機身序號、鏡頭序號、擁有者姓名（EXIF、Nikon 製造商資料、XMP）蓋掉；長度不變、其他位元組不動"""
        nikon = b"Nikon\0\x02\x11\0\0" + b"II*\0" + struct.pack("<I", 8) + struct.pack("<H", 1) + struct.pack("<HHII", 0x1D, 2, 8, 26) + b"\0\0\0\0" + b"7777777\0"
        t = tiff([(0x010F, *asc("NIKON CORPORATION")), (0xA431, *asc("1234567")), (0xA435, *asc("LENS98765")), (0xA430, *asc("Wang Xiao")),
                  (0x829D, 5, 1, struct.pack("<II", 28, 10))], mkn=nikon)
        xmp = b'<x:xmpmeta><rdf:Description aux:SerialNumber="1234567" aux:Lens="24-70"><aux:OwnerName>Wang Xiao</aux:OwnerName></rdf:Description></x:xmpmeta>'
        src = jpeg(t, xmp)
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(src)
            p = f.name
        try:
            with open(p, "rb") as f:
                sp = S.pic_priv_spans(f)
                out = io.BytesIO()
                S.pic_priv_copy(f, out, sp)
        finally:
            os.remove(p)
        b = out.getvalue()
        self.assertEqual(len(b), len(src))
        for secret in (b"1234567", b"LENS98765", b"Wang Xiao", b"7777777"):
            self.assertNotIn(secret, b)
        for keep in (b"NIKON CORPORATION", b'aux:Lens="24-70"', b"\x12\x34\xff\x00\x56"):
            self.assertIn(keep, b)
        changed = sum(x != y for x, y in zip(src, b))
        self.assertLessEqual(changed, 7 + 9 + 9 + 7 + 7 + 9)          # 只動到那幾個值

    def test_dji_xmp_serial(self):
        """大疆空拍機把序號另外寫在 XMP 的 drone-dji:CameraSerialNumber（屬性、元素兩種寫法都要蓋）"""
        xmp = (b'<x:xmpmeta><rdf:Description drone-dji:CameraSerialNumber="849TESTSER01" drone-dji:RelativeAltitude="+31.965">'
               b'<drone-dji:CameraSerialNumber>849TESTSER02</drone-dji:CameraSerialNumber></rdf:Description>'
               b"<rdf:Description aux:SerialNumber='849TESTSER03'/></x:xmpmeta>")   # XMP 屬性也可以用單引號
        src = jpeg(tiff([(0x010F, *asc("DJI"))]), xmp)
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(src)
            p = f.name
        try:
            with open(p, "rb") as f:
                sp = S.pic_priv_spans(f)
                out = io.BytesIO()
                S.pic_priv_copy(f, out, sp)
        finally:
            os.remove(p)
        b = out.getvalue()
        self.assertEqual(len(b), len(src))
        self.assertNotIn(b"849TESTSER01", b)
        self.assertNotIn(b"849TESTSER02", b)
        self.assertNotIn(b"849TESTSER03", b)
        self.assertIn(b'drone-dji:RelativeAltitude="+31.965"', b)

    def test_panasonic_private(self):
        """松下（raw.pixls.us 的 S9、G9II、GH7、S5II、S1RII 真實檔案都有）：鏡頭序號、配件序號，還有自己在相機裡打的寶寶名字、旅遊地點、
        人臉辨識登錄的名字；鏡頭型號留著"""
        ents = [(0x51, *asc("LUMIX S 50/F1.8")), (0x52, *asc("8512178")), (0x54, *asc("ACC4455")), (0x66, *asc("Xiao Ming")),
                (0x6D, *asc("Kyoto Home")), (0x61, 7, 52, b"\1\0\0\0" + b"Grandma".ljust(20, b"\0") + bytes(28))]
        mk_at = 56 + 10                                  # tiff()：Make「Panasonic」放在 56、製造商資料接在後面
        base = mk_at + 12 + 2 + 12 * len(ents) + 4
        body, tail = b"", b""
        for tag, typ, cnt, val in ents:
            body += struct.pack("<HHII", tag, typ, cnt, base + len(tail))
            tail += val + (b"\0" if len(val) & 1 else b"")
        mkn = b"Panasonic\0\0\0" + struct.pack("<H", len(ents)) + body + struct.pack("<I", 0) + tail
        src = jpeg(tiff([(0x010F, *asc("Panasonic"))], mkn=mkn), b"<x:xmpmeta/>")
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(src)
            p = f.name
        try:
            with open(p, "rb") as f:
                sp = S.pic_priv_spans(f)
                out = io.BytesIO()
                S.pic_priv_copy(f, out, sp)
        finally:
            os.remove(p)
        b = out.getvalue()
        self.assertEqual(len(b), len(src))
        for secret in (b"8512178", b"ACC4455", b"Xiao Ming", b"Kyoto Home", b"Grandma"):
            self.assertNotIn(secret, b)
        self.assertIn(b"LUMIX S 50/F1.8", b)

    def test_patch_chunks(self):
        """分段送的時候，跨兩段的也要蓋到"""
        sp = [(3, 4, 0)]
        self.assertEqual(S.pic_priv_patch(b"abcde", 0, sp) + S.pic_priv_patch(b"fghij", 5, sp), b"abc\0\0\0\0hij")


if __name__ == "__main__":
    unittest.main()
