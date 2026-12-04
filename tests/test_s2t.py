"""相簿地名的簡轉繁（album.py 的 alb_zh，字表在 data/s2t.tsv）：簡體要轉對，台灣、香港、澳門本來的繁體不能被改壞。只用 Python 內建模組。"""
import ast
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = {"_ALB_S2T_PAIRS", "ALB_S2T", "ALB_HAS_ZH", "ALB_ZH_SAFE", "_ALB_S2T", "_ALB_JP2T", "ALB_JP_KEEP", "ALB_JP_FIX", "_ALB_OLD", "alb_s2t", "alb_zh", "alb_place_zh"}


def load():
    with open(os.path.join(ROOT, "album.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    g = {"os": os, "re": re, "HERE": ROOT}
    for n in tree.body:
        names = {t.id for t in n.targets if isinstance(t, ast.Name)} if isinstance(n, ast.Assign) else {getattr(n, "name", None)}
        if names & NAMES:
            exec(compile(ast.Module([n], []), "album.py", "exec"), g)  # noqa: S102
    return g


class S2T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = load()
        cls.zh = staticmethod(cls.g["alb_zh"])

    def test_simplified(self):
        """中國的地名：完整轉成繁體（以前手寫的表只有 274 字，「筼筜」這種沒收就留著簡體）"""
        for s, t in [("筼筜街道", "篔簹街道"), ("思明区・福建省・中国", "思明區・福建省・中國"), ("沈阳", "瀋陽"), ("后面的体育路", "後面的體育路"),
                     ("鼓浪屿", "鼓浪嶼"), ("大岙村", "大嶴村"), ("湖滨北路", "湖濱北路"), ("干净的面条", "乾淨的麵條"), ("湿地公园", "濕地公園"), ("钟楼", "鐘樓"), ("台湾", "台灣")]:
            self.assertEqual(self.zh(s, "CN"), t)
        self.assertEqual(self.zh("纽约", "US"), "紐約")                              # 其他國家的中文地名也轉

    def test_traditional_kept(self):
        """台灣、香港、澳門本來就是繁體：只轉純簡體字，「台」「里」「后」這種兩邊都用的字不動"""
        self.assertEqual(self.zh("台北市大安區信義路里長辦公處", "TW"), "台北市大安區信義路里長辦公處")
        self.assertEqual(self.zh("皇后大道中", "HK"), "皇后大道中")
        self.assertEqual(self.zh("湾仔区", "HK"), "灣仔區")
        self.assertEqual(self.zh("设计规则", "TW"), "設計規則")
        self.assertEqual(self.zh("設計規則", "CN"), "設計規則")                        # 已經是繁體的不會被轉回簡體

    def test_japan(self):
        """日本的地名：地圖資料常給簡體（「横滨市」「爱知县」）或日本新字體（「心斎橋」「浅草」），都轉成台灣用字（2026-12-03 使用者要求，以前日本不轉）；
        「台」「岳」「庄」這種台灣也這樣寫的字不動"""
        for s, t in [("东京", "東京"), ("横滨市", "橫濱市"), ("爱知县名古屋市中村区", "愛知縣名古屋市中村區"), ("心斎橋筋一丁目", "心齋橋筋一丁目"),
                     ("浅草", "淺草"), ("伏見稲荷", "伏見稻荷"), ("楼門", "樓門"), ("桜木町駅", "櫻木町驛"), ("台東区", "台東區"), ("穂高岳", "穗高岳"), ("庄内", "庄內"),
                     ("京都府京都市東山区清水一丁目", "京都府京都市東山區清水一丁目"), ("冲绳县那霸市", "沖繩縣那霸市"), ("广岛县廿日市市", "廣島縣廿日市市"), ("千叶县", "千葉縣"), ("岛根县出云市", "島根縣出雲市"),
                     ("深草稲荷御前町", "深草稻荷御前町"), ("並木通り", "並木通り"), ("八重洲連絡通路", "八重洲連絡通路"), ("天満宮為楽", "天滿宮為樂"),
                     ("自衛隊", "自衛隊"), ("鎮守", "鎮守"), ("由緒", "由緒"), ("煙突", "煙突"), ("餅屋", "餅屋"), ("真駒内", "真駒內"),
                     ("富士山頂郵便局", "富士山頂郵便局"), ("証券", "證券")]:
            self.assertEqual(self.zh(s, "JP"), t)

    def test_korean_old_forms(self):
        """韓國地址的漢字是舊字形（「淸雲孝子洞」），台灣寫「清」（2026-12-04 稽核：景福宮的地址）"""
        self.assertEqual(self.zh("首爾特別市鍾路區淸雲孝子洞", "KR"), "首爾特別市鍾路區清雲孝子洞")
        self.assertEqual(self.zh("眞", "TW"), "真")

    def test_japan_table(self):
        """日本新字體表（s2t.tsv 的 j 行）不能把台灣常用字（Big5 第一級）換掉：2026-12-03 稽核抓到「御前町」被轉成「禦前町」；
        只有日本自己簡化、台灣另有寫法的「証虫缶糸」例外"""
        bad = []
        with open(os.path.join(ROOT, "data", "s2t.tsv"), encoding="utf-8") as f:
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) == 3 and p[2] == "j" and p[0] not in "証虫缶糸":
                    try:
                        v = int.from_bytes(p[0].encode("big5"), "big")
                    except UnicodeEncodeError:
                        continue
                    if 0xA440 <= v <= 0xC67E:
                        bad.append(p[0] + "→" + p[1])
        self.assertEqual(bad, [])

    def test_table_file(self):
        """字表檔讀得到、夠大（不是退回手寫的小表），也在版本指紋和安裝清單裡"""
        ch, safe, ph, mx = self.g["alb_s2t"]()
        self.assertGreater(len(ch), 3000)
        self.assertGreater(len(ph), 5000)
        with open(os.path.join(ROOT, "sentinel.py"), encoding="utf-8") as f:
            self.assertIn('"data/s2t.tsv"', f.read())
        with open(os.path.join(ROOT, "install.sh"), encoding="utf-8") as f:
            self.assertIn('"$HERE/data/s2t.tsv"', f.read())


if __name__ == "__main__":
    unittest.main()
