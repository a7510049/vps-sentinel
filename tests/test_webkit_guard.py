"""WebKit／iOS Safari 效能與相容性守門測試：避免前端各頁踩到會導致掉幀、閃爍或捲動卡頓的寫法。"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")


def web_files(ext):
    return sorted(
        f for f in os.listdir(WEB)
        if f.endswith(ext) and os.path.isfile(os.path.join(WEB, f))
    )


def read_web(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def strip_css_comments(text):
    return re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)


class WebKitGuardTests(unittest.TestCase):
    def test_no_transition_all(self):
        """禁止 transition: all，避免 WebKit 連帶對版面屬性做補間造成掉幀。"""
        bad = []
        rx = re.compile(r"\btransition(?:-property)?\s*:[^;{}]*\ball\b", re.I)
        for name in web_files(".css"):
            src = strip_css_comments(read_web(name))
            for m in rx.finditer(src):
                line = src[:m.start()].count("\n") + 1
                bad.append(f"web/{name}:{line}: {m.group(0).strip()}")
        self.assertEqual(bad, [], "WebKit 守門：請明確指定 transition 屬性（如 opacity、transform），不要用 all")

    def test_no_global_non_passive_touchmove(self):
        """禁止對 document／window 常駐掛載 {passive:false} 的 touchmove，否則 iOS WebKit 無法走原生非同步捲動。"""
        bad = []
        rx = re.compile(r"\b(?:document|window)\.addEventListener\(\s*[\"']touchmove[\"']")
        for name in web_files(".js"):
            src = read_web(name)
            for m in rx.finditer(src):
                # 往後找這個 addEventListener 呼叫的結尾（約 600 字元內足夠涵蓋）
                chunk = src[m.start():m.start() + 600]
                if re.search(r"passive\s*:\s*false", chunk):
                    line = src[:m.start()].count("\n") + 1
                    bad.append(f"web/{name}:{line}")
        self.assertEqual(bad, [], "WebKit 守門：不可在 document/window 常駐 passive:false 的 touchmove（請改在雙指/遮罩啟用時動態掛載）")

    def test_no_sync_image_decoding(self):
        """禁止把圖片 decoding 切成 sync，避免 WebKit 捲動或升級大圖時卡住主執行緒。"""
        bad = []
        rx = re.compile(r"\.decoding\s*=\s*[\"']sync[\"']")
        for name in web_files(".js"):
            src = read_web(name)
            for m in rx.finditer(src):
                line = src[:m.start()].count("\n") + 1
                bad.append(f"web/{name}:{line}: {m.group(0)}")
        self.assertEqual(bad, [], "WebKit 守門：請維持圖片 decoding='async'，避免阻塞捲動")

    def test_no_tile_has_selector(self):
        """禁止在大量重複的圖磚（.ph）上使用 :has()，改由 JS 切換 class。"""
        bad = []
        rx = re.compile(r"\.ph\s*:has\(")
        for name in web_files(".css"):
            src = strip_css_comments(read_web(name))
            for m in rx.finditer(src):
                line = src[:m.start()].count("\n") + 1
                bad.append(f"web/{name}:{line}: {m.group(0)}")
        self.assertEqual(bad, [], "WebKit 守門：大量重複圖磚請改用明確 class（如 .ph.ld），避免捲動時大範圍樣式重算")

    def test_scroll_driven_animation_desktop_only(self):
        """animation-timeline: view()/scroll() 必須包在 @media (hover:hover) and (pointer:fine) 內，讓手機捲動維持原生合成。"""
        bad = []
        for name in web_files(".css"):
            src = strip_css_comments(read_web(name))
            # 簡易括號堆疊追蹤目前的 @media 條件
            stack = []
            i, n = 0, len(src)
            while i < n:
                ch = src[i]
                if ch == "{":
                    # 取這個 { 之前的 header
                    prev = max(src.rfind("}", 0, i), src.rfind("{", 0, i), src.rfind(";", 0, i))
                    hdr = src[prev + 1:i].strip()
                    stack.append(hdr)
                    i += 1
                elif ch == "}":
                    if stack:
                        stack.pop()
                    i += 1
                elif src.startswith("animation-timeline", i):
                    desktop_ok = any(
                        h.startswith("@media") and "pointer:fine" in re.sub(r"\s+", "", h)
                        for h in stack
                    )
                    if not desktop_ok:
                        line = src[:i].count("\n") + 1
                        bad.append(f"web/{name}:{line}")
                    i += len("animation-timeline")
                else:
                    i += 1
        self.assertEqual(bad, [], "WebKit 守門：animation-timeline 請包在 @media (hover:hover) and (pointer:fine) 內")

    def test_no_clip_path_on_scrolling_album_containers(self):
        """禁止在相簿捲動區大卡片／圖磚／地圖上使用 clip-path: inset(...)，改用 overflow:hidden/clip + border-radius。"""
        src = strip_css_comments(read_web("album.css"))
        bad = []
        for sel in (r"\.hero\s+\.cv", r"\.ph\.wt", r"\.map\.tld"):
            rx = re.compile(sel + r"\s*\{[^}]*clip-path\s*:\s*inset\(", re.S)
            if rx.search(src):
                bad.append(sel)
        self.assertEqual(bad, [], "WebKit 守門：捲動容器（.hero .cv / .ph.wt / .map.tld）不可使用 clip-path: inset()")

    def test_coarse_pointer_overrides_light_mode(self):
        """相簿 @media (pointer:coarse) 降級必須同時匹配 :root:not([data-mode=\"dark\"])，避免淺色模式特異度壓過降級。"""
        src = strip_css_comments(read_web("album.css"))
        m = re.search(r"@media\s*\(pointer\s*:\s*coarse\)\s*\{([^}]+)\}", src)
        self.assertIsNotNone(m, "找不到 @media (pointer:coarse) 降級規則")
        self.assertIn(':root:not([data-mode="dark"])', m.group(1),
                      "WebKit 守門：@media (pointer:coarse) 須包含 :root:not([data-mode=\"dark\"]) 才能覆蓋淺色模式模糊")


if __name__ == "__main__":
    unittest.main()
