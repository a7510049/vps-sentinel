"""網頁按的更新由主機負責跑完（upall_）：網頁關掉也會照順序更新完、結果只記一筆、更新途中不能重新開機或還原。
只用 Python 內建模組；不連網、不真的更新（其他主機、更新程式都換成假的）。"""
import os
import time
import unittest

from test_passkey import load_sentinel

S = load_sentinel()


class Fake:
    """假的其他主機和這台：每台有自己的版本、正在不正在更新"""

    def __init__(self):
        self.build = {"": "aaa", "b": "bbb", "c": "ccc"}
        self.running = {}
        self.last = {}
        self.down = set()
        self.started = []
        self.refuse = {}

    def status(self, node):
        if node in self.down:
            raise RuntimeError("連不上")
        return {"build": self.build[node], "running": self.running.get(node, False), "stage": "inst" if self.running.get(node) else "",
                "last": self.last.get(node), "cloud": None}

    def peer(self, node, action, timeout=15):
        if action == "status":
            return self.status(node)
        if node in self.refuse:
            raise RuntimeError(self.refuse[node])
        self.started.append((node, action))
        self.running[node] = True
        return {"ok": True}


class UpAll(unittest.TestCase):
    def setUp(self):
        self.f = f = Fake()
        self.events = []
        S.PEERS[:] = [{"name": "b", "url": "http://127.0.0.1:1", "token": "t"}, {"name": "c", "url": "http://127.0.0.1:2", "token": "t"}]
        S.PEER_NAME.clear()
        S.PEER_NAME.update(b="大阪", c="首爾")
        S.NAME = "東京"
        S.upall_peer = f.peer
        S.upall_status = lambda node: f.peer(node, "status") if node else f.status("")
        S.self_update = lambda: (f.started.append(("", "update")), f.running.__setitem__("", True), (True, ""))[-1]
        S.cloud_update = lambda: (f.started.append(("", "cloud_update")), (True, ""))[-1]
        S.self_running = lambda: False
        S.cloud_running = lambda: False
        S.watchers = lambda: []
        S.upall_watch = lambda: None                 # 不開背景執行緒：測試自己一輪一輪推
        S.COL.add_event = lambda k, t: self.events.append((k, t))
        S.COL.save = lambda: None
        S.UPALL.update(st={}, thr=None)
        try:
            os.remove(S.upall_path())
        except OSError:
            pass

    def jobs(self):
        return {(j["node"], j["kind"]): j for j in S.UPALL["st"]["jobs"]}

    def age(self, sec):
        """假裝每一項都已經開始 sec 秒"""
        for j in S.UPALL["st"]["jobs"]:
            if "t0" in j:
                j["t0"] -= sec

    def test_first_host_then_others_and_this_one_last(self):
        ok, _ = S.upall_start([{"node": "", "kind": "self"}, {"node": "b", "kind": "self"}, {"node": "c", "kind": "self"}])
        self.assertTrue(ok)
        self.assertEqual(self.f.started, [("b", "update")])             # 先只更新一台別的
        j = self.jobs()
        self.assertEqual((j[("", "self")]["st"], j[("c", "self")]["st"]), ("wait", "wait"))
        self.assertEqual(S.upall_view()["jobs"][-1]["node"], "")       # 這台排最後
        self.f.build["b"], self.f.running["b"] = "bbb2", False         # 第一台換好了
        S.upall_step()
        self.assertEqual(set(self.f.started), {("b", "update"), ("c", "update"), ("", "update")})
        self.assertEqual(self.events, [])
        self.f.build.update(c="ccc2")
        self.f.running.clear()
        S.upall_step()
        self.assertTrue(S.upall_active())                              # 這台還在更新
        self.f.build[""] = "aaa2"                                      # 這台重新啟動、換好了
        S.upall_step()
        self.assertFalse(S.upall_active())
        self.assertEqual(self.events, [("ok", "更新好了：大阪、首爾、東京")])
        S.upall_step()
        S.upall_finish()
        self.assertEqual(len(self.events), 1)                          # 只記一筆

    def test_first_host_fails_others_skip(self):
        S.upall_start([{"node": "", "kind": "self"}, {"node": "b", "kind": "self"}])
        self.f.running["b"] = False
        self.f.last["b"] = {"ok": False, "time": time.time(), "rolled": True}
        self.age(20)
        S.upall_step()
        j = self.jobs()
        self.assertEqual(j[("b", "self")]["st"], "fail")
        self.assertEqual(j[("", "self")]["st"], "skip")
        self.assertNotIn(("", "update"), self.f.started)                # 這台沒動
        self.assertEqual(self.events, [("bad", "更新沒成功：大阪（新版打不開，已換回原本的版本）、東京（先不更新）")])

    def test_first_host_cannot_start_others_go_on(self):
        self.f.refuse["b"] = "已經在更新中了"
        S.upall_start([{"node": "", "kind": "self"}, {"node": "b", "kind": "self"}, {"node": "c", "kind": "self"}])
        self.assertEqual(set(self.f.started), {("c", "update"), ("", "update")})
        self.assertEqual(self.jobs()[("b", "self")]["msg"], "已經在更新中了")

    def test_survives_restart(self):
        """這台自己更新完重新啟動：從檔案接著跑"""
        S.upall_start([{"node": "", "kind": "self"}])
        S.UPALL.update(st=None, thr=None)                              # 程式重新啟動，記憶體裡的都沒了
        self.assertTrue(S.upall_active())
        self.f.build[""] = "aaa2"
        S.upall_step()
        self.assertEqual(self.events, [("ok", "更新好了：東京")])

    def test_unreachable_while_restarting_then_timeout(self):
        S.upall_start([{"node": "b", "kind": "self"}])
        self.f.down.add("b")
        self.age(5)
        S.upall_step()
        self.assertEqual(self.jobs()[("b", "self")]["st"], "boot")     # 連不上：重新啟動中
        self.age(16 * 60)
        S.upall_step()
        self.assertEqual(self.jobs()[("b", "self")]["st"], "fail")
        self.assertIn("太久沒回應", self.events[0][1])

    def test_old_failure_not_counted(self):
        """以前失敗過的紀錄不算這次的"""
        self.f.last["b"] = {"ok": False, "time": time.time() - 86400, "rolled": True}
        S.upall_start([{"node": "b", "kind": "self"}])
        self.f.running["b"] = False
        self.age(20)
        S.upall_step()
        self.assertEqual(self.jobs()[("b", "self")]["st"], "done")

    def test_rejects(self):
        self.assertFalse(S.upall_start([])[0])
        self.assertFalse(S.upall_start([{"node": "zz", "kind": "self"}])[0])
        self.assertFalse(S.upall_start([{"node": "", "kind": "rm"}])[0])
        self.assertTrue(S.upall_start([{"node": "b", "kind": "self"}])[0])
        self.assertEqual(S.upall_start([{"node": "c", "kind": "self"}]), (False, "已經在更新中了"))

    def test_busy_blocks_reboot_and_restore(self):
        S.upall_start([{"node": "b", "kind": "self"}])
        self.assertEqual(S.reboot_ask(), (False, {"ok": False, "message": S.UPALL_BUSY}))
        self.assertEqual(S.reboot_go("123456", "test"), (False, S.UPALL_BUSY))
        self.assertEqual(S.rsw_start("pw"), (False, S.UPALL_BUSY))

    def test_summary_icons(self):
        self.assertTrue(S.ev_line({"kind": "ok", "text": "更新好了：東京"}).startswith("✅ "))
        self.assertTrue(S.ev_line({"kind": "bad", "text": "更新沒全部成功：大阪（沒更新成功）；好了：東京"}).startswith("❌ "))


if __name__ == "__main__":
    unittest.main()
