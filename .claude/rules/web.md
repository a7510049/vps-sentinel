---
paths:
  - "web/**"
---

# 改網頁時（web/）

- 三種平台介面（`data-plat`：iOS／Android／電腦）各照 Telegram 原生版本（DESIGN.md 第 0、15 節）；改版面、導覽、對話框、選單時三個平台都要看，平台差異寫在 style.css「平台介面」那段。
- 先看 DESIGN.md 相關段落；顏色、圓角、字級、動畫時間、z-index 只能用 `:root` 變數。
- 新區塊要有 `data-key`；自動更新是比對差異，不能整塊重畫。不能寫 `onclick=` 這類（`html_csp`）。
- 換頁、返回、浮層一律走 `web/nav.js`（`navGo`／`navBack`／`tabGo`、`histMark`／`histDrop`）；不要自己 `history.pushState`／`history.back()`，也不要加計數器或延遲去補瀏覽紀錄。
- 改完 `python3 tools/style_check.py`、`node --check 檔案.js`；動到導覽、返回、對話框、選單再跑 `node tools/ui_e2e.js`（自己開測試主機，三平台×手機／電腦×深淺色×Chromium、WebKit）；收工前照 `regression-test`（開網頁看）。
- 介面改動照 `frontend-audit`；動畫、捲動、CSS 照 `performance-audit`；只在某些設備壞照 `cross-platform-debug`。
- 動畫、轉場、閃爍、掉幀、手勢：先照 `sentinel-motion`（`MOTION_SPEC.md`），再依 `SKILL_ROUTING.md` 和 CLAUDE.md「動態效果規範」自己挑已裝的技能，不用等指定；只能刪、換成核准類別、修問題，不新增特效；改完 `python3 tools/check_motion.py --root .`。
- 版面、間距、清單列：照 DESIGN.md 第 16 節的佈局契約，用共用變數（`--lead`、`--svi`、`--qki`、`--readw`），改完跑 `node tools/layout_audit.js` 並看截圖；圖示只用 `web/icons.js`、不改線條（`tools/icon_guard.py verify`）。版面基準已鎖定（`tools/layout-baseline.json`）：改數值先問使用者、記在 DESIGN.md 第 16 節變更紀錄。不能為了通過放寬容差、刪群組、改基準檔或重建快照。
- 新增網頁檔要改 `SRC_FILES`、`load_page()`、`install.sh`。
- 改某個功能前先讀 `docs/功能/` 裡對應的說明（機場起降、相簿分享、網頁畫面…，索引在 CLAUDE.md）；功能改了，同一份說明要跟著改，不要寫回 CLAUDE.md。
