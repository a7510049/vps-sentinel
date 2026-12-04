---
paths:
  - "web/**"
---

# 改網頁時（web/）

- 只有一套介面（2026-12-03 使用者要求電腦手機一樣，照 Telegram for Android，DESIGN.md 第 0、15 節）：不准照裝置分平台寫（`data-plat` 這類，test_webjs 會擋），寬度不同才用寬度的 `@media`；改版面、導覽、對話框、選單時手機、平板、電腦寬度都要看。
- 先看 DESIGN.md 相關段落；顏色、圓角、字級、動畫時間、z-index 只能用 `:root` 變數。
- 新區塊要有 `data-key`；自動更新是比對差異，不能整塊重畫。不能寫 `onclick=` 這類（`html_csp`）。
- 換頁、返回、浮層一律走 `web/nav.js`（`navGo`／`navBack`／`tabGo`、`histMark`／`histDrop`）；不要自己 `history.pushState`／`history.back()`，也不要加計數器或延遲去補瀏覽紀錄。
- 改完 `python3 tools/style_check.py`、`node --check 檔案.js`；動到導覽、返回、對話框、選單再跑 `node tools/ui_e2e.js`（自己開測試主機，手機／平板／電腦×深淺色×Chromium、WebKit）；收工前照 `regression-test`（開網頁看）。
- 介面改動照 `frontend-audit`；動畫、捲動、CSS 照 `performance-audit`；只在某些設備壞照 `cross-platform-debug`。
- 動畫、轉場、閃爍、掉幀、手勢：先看 `sentinel-motion`，規則在 CLAUDE.md「動態效果規範」（既有的可修可刪，新增不能讓 `tests/test_motion_baseline.py` 變多）。
- 對齊鐵律（2026-12-03 使用者要求，DESIGN.md 第 5 節）：橫的直的都不能差一點沒對齊；卡片邊 16、卡片裡和段落標題 32；新頁面加進 `tools/layout_audit.json`，`layout_audit.js` 會整頁找。
- 版面、間距、清單列：照 DESIGN.md 第 16 節的佈局契約，用共用變數（`--lead`、`--svi`、`--qki`、`--readw`），改完跑 `node tools/layout_audit.js` 並看截圖；圖示只用 `web/icons.js`、不改線條（`tools/icon_guard.py verify`）。版面基準已鎖定（`tools/layout-baseline.json`）：改數值先問使用者、記在 DESIGN.md 第 16 節變更紀錄。不能為了通過放寬容差、刪群組、改基準檔或重建快照。
- 新增網頁檔要改 `SRC_FILES`、`load_page()`、`install.sh`。
- 改某個功能前先讀 `docs/功能/` 裡對應的說明（機場起降、相簿分享、網頁畫面…，索引在 CLAUDE.md）；功能改了，同一份說明要跟著改，不要寫回 CLAUDE.md。
