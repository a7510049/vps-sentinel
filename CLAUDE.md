# 哨站 Outpost：給 Claude 的專案說明

## 跟使用者溝通

- 使用者**看不懂英文**。回覆、說明、提交訊息（commit message）、README 都用**繁體中文（台灣用語）**。
- 避免英文術語。非用不可時，用中文解釋它是什麼。
- 寫給一般人看，不是寫給工程師看。要講「這樣做之後你會看到什麼」，不要講實作細節。
- 網頁上的文字也一樣：自然、口語，不要像機器翻譯（例如寫「IPv6 連不出去」，不要寫「IPv6 連線失敗狀態」）。
- **新增或修改任何文字都要簡單扼要**（網頁、Telegram 通知、安裝畫面、對話框都一樣）：一句話講完，只留使用者需要知道或要做的事。不要「點這裡開始」「一切平靜」這種沒資訊的字，也不要解釋背後原理；狀態說明只寫結果（「還沒設定」「舊密碼會立刻失效」）。

## 開發流程

- 照需求自己挑合適的技能、代理、MCP，使用者不用指定；純討論只回答，不改程式。
- 本專案技能（`.claude/skills/`）：`regression-test`（交付前驗收）、`release-check`（提交前）、`frontend-audit`、`performance-audit`、`cross-platform-debug`、`security-audit`、`api-contract-audit`；通用的用 Superpowers（除錯、先寫測試、完成前驗證）和內建的 `/code-review`、`/security-review`。動畫、轉場、閃爍、掉幀、手勢一律先走 `sentinel-motion`，再按「動態效果規範」那一節自己挑外部技能。
- 代理（`.claude/agents/`，都是唯讀）：`frontend-reviewer`、`security-reviewer`、`performance-reviewer`、`independent-qa`、`device-debugger`；改哪類檔的細則在 `.claude/rules/`。瀏覽器用 Playwright、Chrome DevTools MCP，查第三方文件用 Context7。
- 改完自己跑「改完要做的檢查」並看畫面；沒跑過的不能說通過，編譯成功不等於功能正常。
- 不經使用者同意不能：推送到沒指定的分支、合併、部署、刪正式資料、移除既有功能、改資料格式、改產品需求。

## 這是什麼

單一主機就能跑的 VPS 監控網頁：處理器、記憶體、磁碟、網路、Docker、系統服務、流量、Telegram 通知、雲端硬碟。
**只用 Python 內建模組，不能加任何第三方套件**（主機上不會 pip install）。

## 檔案結構

```
sentinel.py        後端：收集資料、API、Telegram、雲端硬碟轉接、自我更新（全部 Python 內建模組）
pair.py            配對暗號、被監看模式（`pair_`、`watch_` 開頭）
download.py        遠端下載、影片網站下載（`dl_`、`yt_` 開頭）
guard.py           安全檢查頁（`sec_`）、SSH 上鎖和金鑰（`ssh_`）、錯太多次封鎖（`guard_`）、自動安全更新（`autoupd_`）
backup.py          每日備份、網頁還原（`bk_`、`rsw_` 開頭；.vsbk 格式和 `--restore`／`--decrypt` 留在 sentinel.py，單獨一個檔就能解開、還原）
                   以上三個跟 fly.py 一樣用 include() 載入、共用同一組變數，位置照原本的順序（include 定義在 HERE 下面）；這三個出錯整個哨兵就起不來（安裝會自動換回舊版）
notes.py           加密筆記（Joplin 同步，`note_` 開頭）：同樣用 include() 載入
photo.py           照片的色彩描述檔（ICC）、自己拆 HEIC、HDR 增益圖（Apple → Ultra HDR／ISO 21496-1）、相機原始檔的內建預覽、製造商資料（`pic_` 開頭）：同樣用 include() 載入，在 album.py 前面
album.py           相簿分享（`alb_` 開頭）：同樣用 include() 載入；朋友的頁面是 web/album.html＋album.css＋album.js（獨立一頁，`alb_page()` 塞在一起）；web/album-sw.js 是在看的人瀏覽器裡解開加密照片的背景程式（主機給 `/a/sw.js`）
adblock.py         擋廣告 DNS（AdGuard Home，`ab_` 開頭）：同樣用 include() 載入
fly.py             機場起降、分享的後端；sentinel.py 用 include("fly.py") 載入到自己裡面，兩邊共用同一組變數（不是獨立模組）
web/index.html     網頁骨架；/*@style.css*/ 和 /*@app.js*/ 兩個記號會在啟動時被換成對應檔案的內容
web/style.css      所有樣式，最前面的 :root 是共用設計規則
web/app.js         所有畫面邏輯與動畫；機場起降的 web/fly.js 用到才下載（`flyLib`／`flyEnter`，`/fly.js?v=` 版本由主機換掉 /*@flyv*/；用過機場起降的首頁好了就先在背景下載；跟 app.js 共用名字，最外層不能重複）
web/icons.js       共用圖示系統（Sentinel Icon Kit：`ICONS`、`icon()`；24 格、2px 圓頭線條、不填色）：首頁塞在最前面（`load_page()`），相簿由 album.py 的 `alb_asset` 接在 album.js 前面；app.js 用 `PMAP` 短名字對照、album.js 的 `P` 也指到這裡；規則在 DESIGN.md 第 8 節
web/pin.js         PIN 碼數字鍵盤（每次打亂）和 PIN 碼答案的算法（`pinPad`／`pinProof`／`pinMake`）；首頁塞在 app.js 前面，被監看那頁用 /pin.js
web/nav.js         導覽：現在在哪一頁（`STK`，手機、電腦寬度、三種介面共用一份）、瀏覽紀錄（每筆存整份位置，上一頁／下一頁／重新整理照那筆還原；`hNow` 排隊，自己退的那一下回來前不改紀錄）、浮層（選單、對話框、Android 搜尋列：`histMark`／`histDrop`／`ovSync`）；首頁塞在 pin.js 後面、app.js 前面（`load_page()`），`navBoot()` 在 app.js 裡呼叫；機場起降的 fly.js 用 `hMark`／`hBack` 記、退
web/motion.js      哨站動態（`GM`，2026-11-28 使用者要求改用 GSAP 技能的做法重新設計）：一塊一塊依序浮上來（`rise`：標題先、內容一個接一個、圖表最後，每個差 28 毫秒以內、總長不超過 500 毫秒）、數字滾到新值（`set`／`text`，同時最多 16 個，被打斷從現在的值接著滾）、條／儀表／圖表長出來（`fill`）、狀態變差或恢復那一列亮一下（`ping`，`render()` 比對前後等級）、圖示線條畫出來（`stroke`，提示和對話框）；首頁塞在 nav.js 後面、app.js 前面（`load_page()`）；時間曲線照 IBM Carbon，不用外部程式庫（GSAP 授權和大小沒查）；掛在 `scrSwap`（換分頁、推進一層）、`swapIn`（電腦換主機）、`paint`（第一次畫出來）、`patch`／`morph`（每 5 秒的數字）
web/motion.css     哨站動態的樣式：條、儀表每 5 秒更新時滑到新長度（transform）、確認視窗的字依序浮上來（`gm-up`）；接在 style.css 後面；沒有 `@starting-style`（搬位置會重播）
web/font.woff2     英數字型（Plus Jakarta Sans 拉丁字母那份，SIL OFL；主機給 /font.woff2，不用等 Google）
web/seed-rg.woff2、seed-bd.woff2  相簿用的中文字型 LINE Seed TW（SIL OFL，只留 Big5 常用字約 5400 個，每個約 1 MB；主機給 /a/seed-rg.woff2，`ALB_FONTS`；使用者選只用在相簿，標題、英文數字也都用它，`--serif` 指到 `--font`）
web/fly.css        機場起降的樣式（從 style.css 搬出來，style.css 裡的 /*@fly.css*/ 在啟動時換成這個檔案；style_check 會放回原位置一起檢查；SRC_FILES、install.sh 都有）
web/fly.js         機場起降、整頁雷達、分享的畫面（主機另外給 /fly.js；app.js 一定要先有的 FLYS、SHARE、flyHM 放在 app.js；style_check、test_webjs 會跟 app.js 一起檢查）
DESIGN.md          美術設計規範
README.md          GitHub 首頁的介紹（功能改了要跟著改）；docs/ 放介紹用的截圖
install.sh         安裝／更新哨兵（複製到 /opt/vps-sentinel-lite、設定檔、Caddy、systemd）
cloud.sh           雲端硬碟（FileBrowser Quantum）安裝、調整容量、檢查、更新、移除
data/airports.tsv  全世界的機場（機場起降用；改了也要在 SRC_FILES、install.sh）
data/coast.tsv     台灣附近的海岸線（Natural Earth，雷達底圖；同上）
data/actypes.tsv   國際民航組織的機型分類（ICAO Doc 8643：種類、引擎、尾流等級；雷達畫哪種形狀、算不算私人飛機；tools/actypes.py 產生；同上）
data/apmap.tsv     四個機場的跑道、滑行道、機坪、航廈（OpenStreetMap，ODbL；雷達放大才畫；tools/apmap.py 在 GitHub Actions 的 apmap 產生；同上）
data/terrain.bin   台灣附近的地形高度（Mapzen Terrain Tiles，雷達畫山；同上，由 tools/terrain.py 產生）
tools/style_check.py  檢查樣式有沒有照共用規則
tools/check_motion.py 動態效果檢查（Motion Guard v2；掃描全部 css／js／html／svg，鎖定檔雜湊對不上也算失敗；用法見「動態效果規範」）
MOTION_SPEC.md、SKILL_ROUTING.md  動態效果規範、外部動畫技能調用規則（鎖定，不能改）
design-system/     動態效果的數值（Carbon）、核准類別、鎖定檔（不能改）
tools/motion-baseline.json 動態效果筆數基準（只准往下調，見「動態效果規範」）；遷移清單 docs/動態效果遷移清單.md；外部技能審查 .claude/skills/UPSTREAM.md
tools/terrain.py      產生 data/terrain.bin（AWS 上公開的地形圖塊，0.01 度一格、16 公尺一級）
tools/airports_zh.py  幫 data/airports.tsv 補中文城市名（維基數據，連不到，要在 GitHub Actions 上跑）
tools/fly_db_audit.py 用真實飛機訊號核對航空公司表、機型表，列出對不上的（跟 fly_audit 一起在 fly-audit 跑）
tools/fly_perf.py     量機場起降會不會拖慢監控（GitHub Actions 手動執行 fly-perf，ARM 主機；2026-11-13 量的：整個程式處理器 1%、監控定時工作最多晚 7 毫秒，不用搬成獨立程式）
tools/fly_audit.py    機場起降：用真實資料把四個機場跑一遍、列出不合理的地方（這台連不到，到 GitHub Actions 手動執行 fly-audit）
tools/layout_audit.js 版面量測（開發用，要 Node＋Playwright；設定在 tools/layout_audit.json）：三平台、320～1440 寬、大字、深色，量同一組列的欄位對不對齊、不同群組的名字在不在同一條線、整頁有沒有左右多出來、字有沒有被切掉，存截圖；自己開測試主機
tools/layout-baseline.json 版面正式基準（2026-11-28 鎖定）：各平台 `--lead`／`--svi`／`--qki`、主機資訊和主機頁最寬、layout_audit 的容差、平台、群組；tests/test_layout_baseline.py 比對，改要使用者同意
tools/icon_guard.py   圖示快照（tools/icon-baseline.json，每個圖示一個 SHA-256）：`verify` 比對，test_webjs 也會跑；圖示改、刪、加都要使用者同意才重建
tools/ui_e2e.js       跨平台操作測試（開發用，要 Node＋Playwright）：iOS／Android／電腦三種介面 × Chromium、WebKit，真的點、滑、返回、等自動更新（用法寫在檔案開頭；只連測試用的哨兵）
tests/             基本功能測試（含 test_motion_guard、test_motion_upstream、test_motion_baseline；只用 Python 內建模組；test_project_rules 查只用內建模組、網頁呼叫的 API 後端都有）
```

**新增程式或網頁檔案時要一起改三個地方**（後端檔案不用改 `load_page()`，改 `include()`；也要加進 check.yml 的 py_compile）：
1. `sentinel.py` 的 `SRC_FILES`（版本指紋）
2. `sentinel.py` 的 `load_page()`
3. `install.sh` 複製檔案的那一行

不然「網頁一鍵更新」會判斷錯版本，或主機上會缺檔案。

## 主機上的位置

- 程式：`/opt/vps-sentinel-lite/`（sentinel.py ＋ web/）；安裝時舊版留在 `.prev`，新版 40 秒內打不開網頁就換回來，並留 `.rolled-back` 讓哨兵記一筆「更新失敗，已退回」（會傳 Telegram）；網頁「全部更新」先更新一台別的主機，成功才更新其他台
- 更新進度視窗（app.js 的 `upv` 開頭、`UPW.rows`）：按「更新」／「全部更新」後跳出，每一項一條波浪進度條，哨兵標出「下載・安裝・重新啟動・完成」走到哪（`self_last()` 從更新記錄檔讀 `stage`：`__STEP__ inst`、安裝畫面的「[4/4] 啟動哨兵」；連不上就算重新啟動），進度條只在那一步的範圍裡慢慢走（`UPRG`）；新版打不開換回舊版時 `last.rolled`；這台好了先畫「好了」再整頁淡出重新載入；「在背景更新」關掉後照舊只跳一則通知
- 設定：`/etc/vps-sentinel-lite.conf`（用 `write_conf` 修改；狀態存在 state.json）
- 服務：`systemctl status vps-sentinel-lite`
- 安裝來源：使用者把專案 clone 在 `~/vps-sentinel`，設定檔的 `SRC_DIR` 會記錄位置
- **各功能的細部說明在 `docs/功能/`**（內容原封不動；改那塊功能前先讀，沒碰到就不用讀）：
  - `docs/功能/機場起降.md`：機場起降（fly.py、web/fly.js、web/fly.css、tools/fly_*.py、data/*.tsv）
  - `docs/功能/相簿分享.md`：相簿分享（album.py、photo.py、web/album.*）
  - `docs/功能/擋廣告DNS.md`：擋廣告 DNS（AdGuard Home）（adblock.py）
  - `docs/功能/登入與安全.md`：登入、PIN 碼、加密、SSH 與安全檢查（guard.py、sentinel.py 的登入／加密／TLS 段）
  - `docs/功能/加密筆記.md`：加密筆記（Joplin 同步）（notes.py）
  - `docs/功能/備份與還原.md`：每日備份與網頁還原（backup.py）
  - `docs/功能/主機管理.md`：主機配對、被監看、重新開機、Oracle 防回收（pair.py、sentinel.py 的 keep_／reboot_）
  - `docs/功能/下載.md`：遠端下載與影片網站下載（download.py）
  - `docs/功能/網頁畫面.md`：網頁畫面細節（圖形化、對話框、總覽、各分頁版面）（web/app.js、web/style.css）
- 網頁只跑自己的程式（`html_csp`）：網頁裡的 `<script>` 照內容算指紋放進 Content-Security-Policy，所以**不能在標籤上寫 onclick=、onerror= 這類程式**（改用 addEventListener）；外部連線只開 open-meteo（天氣），要加別的網站要改 `html_csp`
- 還沒設定 Telegram（`tg_off`，被監看的主機不算）：首頁主機下面（電腦在右邊欄）一行「Telegram 通知 還沒設定」（`tgHint`），點了直接設定
- Telegram 通知排隊（`tg_send`／`tg_flush`、`TG_QUEUE`，存在 state.json）：連不上、429、5xx（`TG_AGAIN`）先留著，每 30 秒照順序補傳，晚 2 分鐘以上的註明幾點，一天還傳不出去就丟掉；密碼錯、被封鎖直接丟掉；驗證碼這類即時的不排隊
- 其他主機的狀態（`peer_get`／`PEER_CACHE`）：網頁 `/api/all` 直接拿存著的，超過 2 秒才在背景重問，同一台同時只問一次；連不上的越隔越久（最多 10 秒）才再問；通知那邊（`alert_loop`）用 `all_status(fresh=True)` 等最新的
- 城市名一律中文（`city_zh`：ipinfo 給的英文城市用 data/airports.tsv 第 8 欄換，查不到就不寫；這台在 `check_geo`、其他台在 `geo_keep`／`peer_get` 換，舊版主機也是中文）
- 波浪條捲出畫面就停（`waveIO`＋MutationObserver，`.wv.zz`）
- 國旗由主機給（`/flag/jp.png`、`flag_img`：第一次用到才抓 flagcdn，存在 `DATA_DIR/flags/`，180 天重抓，不備份；測試用 SENTINEL_FLAG_URL），網頁打開不用等外面的網站；連不上的其他主機照樣有上次的國旗和城市（`PEER_GEO`、`geo_keep`，存在 state.json）
- 網頁 `/` 帶 ETag（`page_tag`），沒改就回 304，瀏覽器用存的那份；Caddy 壓縮時加的 `-gzip` 會先拿掉再比
- 省流量：30 分鐘圖表資料只傳新的那一段（網頁 `/api/all?since={"@self"或代號: 最後時間}`、主要主機問其他台 `/api/status?since=`，回 `hist.part`；`hist_cut`／`hist_join`，網頁 `HIST`／`histJoin` 接起來）；網頁、程式、API 回應哨兵自己壓縮（`gz_of`、`GZ_TYPES`，沒經過 Caddy 也有；主機之間要求壓縮）；網頁看不到（`document.hidden`）時不更新，回來馬上更新
- 重新啟動（例如更新完）不用等其他主機：關掉前把其他主機最後的狀態存在 `DATA_DIR/peers-cache.json`（`peer_cache_save`／`peer_cache_load`，網址改了不用；不備份），啟動後先給這份、背景馬上重問
- 同時連線上限（`Server`、`MAX_CONN` 200）：滿了等 2 秒，還是滿就斷掉；測試用 SENTINEL_MAX_CONN
- Caddy：主設定用 `import /etc/caddy/sites/vps-sentinel.d/*.caddy`；雲端硬碟的轉接寫在 `cloud.caddy`

## 使用者的兩台主機

**這個專案是公開的：不要把網域、IP、登入碼或任何個人資訊寫進專案的任何檔案或提交訊息。**需要時直接問使用者。

| | A（日本／Oracle，主要） | B |
|---|---|---|
| 網址 | 有網域，用 https（9443 埠） | 有網域，用 https（9443 埠） |
| 其他服務 | 3x-ui（xray，佔用 443 埠）、n8n | — |
| IPv6 | 有 | 沒有 |

兩台都裝了雲端硬碟。A 會從網頁上同時顯示 B 的資料（`PEERS`，用 `?node=` 轉送）。

## 網頁的設計規則（不能破壞）

- **三種平台介面**（使用者要求，V4.0）：`<html data-plat="ios|android|desktop">`，照 Telegram 各自的原生版本（Telegram-iOS、Telegram for Android、Telegram Desktop），不是同一套手機介面換顏色。設定 → 外觀 →「介面」選自動／iOS／Android／電腦（`PREF.plat`、`platOf`、`PLAT`；`index.html` 開頭同一套判斷，畫面出來前就套好）。平台管長相和操作，螢幕寬度（`DESK`）管幾欄，兩個分開。
  - 四個分頁 首頁・主機・紀錄・設定（`NAVS`、`ROOTS`、`tabGo`；`STK[0]` 是四個分頁之一；離開「首頁」時多記一筆瀏覽紀錄，返回先回「首頁」不離開網站，再換別的分頁不再多記）。iOS、Android 是下面的分頁列（`tabBar`，只在最底層出現），電腦介面夠寬時是左邊側欄（`sideBar`、`SIDE()`；1280 以下只剩圖示，最下面夜間模式、重新整理、版本），電腦介面不夠寬時也是下面的分頁列。iOS 標題置中、左邊「‹ 上一層名字」（`.nbk`）、頭像在右、沒有水波紋；Android 標題靠左、右下新增圓鈕、主機一張一張卡片、換頁從右邊 48 淡入。
  - 電腦：沒有 ☰ 主選單、設定也不再蓋一層（2026-11 改版照使用者給的設計稿：側欄／清單／主機三欄），設定在中間那欄一層一層；Android 的 ⋮（`mainMenu`）只剩機場起降、夜間模式、重新整理。
  - 平台的樣式都在 style.css 最後「平台介面」那段，用 `[data-plat="…"]` 開頭；只有真的不一樣才分平台寫。確認視窗是 `.dialog.dlga`（**不能用 `.alert`，主機頁的告警已經用了**）。數值和出處在 DESIGN.md 第 0、15 節。
  - Telegram 的原始碼都是 GPL：只讀數值和流程自己寫，不能複製程式或圖示。
- **完整的美術設計規範在 `DESIGN.md`**（顏色、文字、圓角、間距、陰影、圖示、控制項、動畫、深淺模式），改網頁前先看。
- **共用設計規則**都在 `web/style.css` 開頭的 `:root`：
  - 圓角：`--r-xs/sm/md/lg/xl/2xl/pill`
  - 字級：`--fs-xs` 到 `--fs-4xl`
  - 動畫時間：`--t-fast/mid/slow/long`
  - 曲線：`--ease/--dec/--exit`；彈簧（Google 官方數值，時間和曲線一起）：`--sp-fast/--sp/--sp-slow`
  - 陰影：`--sh-1/2/3`
  - 疊放順序：`--z-bar/det/ptr/fade/veil/toast/menu`
  - 顏色全部從主題色 `--seed` 算出來（`--bg`、`--s1`～`--s4`、`--p`、`--pc`、狀態色 `--warnc/--badc`…），深淺模式在 `[data-mode]` 換值

  不要寫死 px 圓角、px 字級、cubic-bezier、linear()、毫秒數、z-index 或顏色（顏色只能寫在 `--變數:` 和 `.ico.名稱` 裡，白色、黑色例外）。
- **圖示一律用共用圖示系統 `web/icons.js`**（使用者給的 Sentinel Icon Kit；不能混用別的圖示庫或另外畫一套，缺的照 DESIGN.md 第 8 節的規格補進 `ICONS`）。
- **圖示顏色**（`python3 tools/style_check.py` 會檢查圓形圖示有沒有用規定的顏色；設定、主機資訊、電腦側欄裡的圖示方塊在三個平台都換成實心彩色方塊（同一套角色，只是 `--pc` 這些在那裡改成實心色），其他地方照下面）：
  - 圓形圖示：**統一使用 Google Material You 同色系柔和底色**（從 `--seed` 算出的三個角色：`--pc`／`--on-pc` 主色柔和底、`--sc`／`--on-sc` 中性柔和底、`--tc-bg`／`--on-tc` 配角色柔和底），讓整頁安靜協調，不再每個圖示各自一種彩虹色；只有警告與異常保留橘紅（`--warnc`、`--badc`）。**每個概念的線條圖案仍不能重複**（`ICO` 第二個值，檢查會擋）。新增圖示時挑合適的角色（`--pc`／`--sc`／`--tc-bg`）加一個 `.ico.名稱`。
  - 確認視窗的圖示和確定鈕看「動作」：一般用主題色；要小心的（重新開機、換密碼）用 `warn` 橘色；刪除、移除、解除配對用 `bad` 紅色（`modal({cls:"bad"})` 會連確定鈕一起變紅）。iOS、電腦介面的確認視窗照原生版本不放圖示，只靠確定鈕的顏色；Android 放在左上。
  - 線條圖示：一般灰色；連結和重點用 `var(--p)`；選單裡有風險的項目，圖示和文字一起變色。
  - 綠／橘／紅的文字、圓點、線條圖示只用來表示狀態（正常／注意／異常）或有風險的動作，不拿來裝飾（開關打開用主題色）。
  - 進度條（波浪條）平常用主題色，75% 變橘、90% 變紅；不用資料色（磁碟橘、負載綠會跟狀態色搞混）。
- **iPhone 點擊**：點擊在 document 上委派，iPhone 點到不是按鈕的東西時收不到，所以 body 下每個區塊掛一個空的點擊監聽（app.js、album.js 最上面的 `_tapOk`），不能拿掉；往右滑退回要確定往右才畫上一層（`.scr.under`），手指按下時不能先建（`tests/test_webjs.py` 會查）。
- JS 動畫時間用 `T.fast/T.mid/T.slow`，曲線用 `EASE/EXIT`；彈簧用 `T.spf`＋`SPRING_F`、`T.sp`＋`SPRING`。
- **按鈕動畫**（使用者要求，規則在 `DESIGN.md` 第 9 節「按鈕動畫」；2026-11-28 使用者同意按壓縮放、彈簧拿掉，按鈕、開關、列只改顏色：`sm-feedback`，`fbMark`／`FBSEL` 統一加，不要自己寫 transition）：選到的底色是按鈕裡的 `::before` 原地淡入撐開（`style.css`「選到的底色」那一組，字色用 `--tsel` 在一半時換），不准用 JS 疊一塊再拿掉（連按「左右左右」時底色會整塊消失）；漸層不能直接切換；`slideSel` 只給 `.pane`、`.dock`。
- 首頁小標題 `.lbl` 旁的文字按鈕樣式只給視窗外面（`.lbl:not(.form .lbl) button`）；視窗裡 `.form .lbl` 包的按鈕不能吃到它（以前讓 Telegram 視窗的「自動尋找」、保留時間那排疊在一起）
- **對齊**：清單、看板同一種資料每一列都要在同一條線上（規則在 `DESIGN.md` 第 5 節「對齊」，使用者要求必須遵守）。
- **版面規範**（Sentinel Layout Review v1.0，2026-11-28 合進來；佈局契約和候選基準在 `DESIGN.md` 第 16 節）：
  - 先實際渲染再判斷：改版面要開網頁看三個平台、窄螢幕、大字、深色，跑 `node tools/layout_audit.js`；編譯成功、看程式碼不算通過。
  - 同一種東西用同一個共用元件和變數（清單列的起始欄 `--lead`、工具圖示 `--svi`、常用工具圖示 `--qki`、主機資訊最寬 `--readw`），不為單一頁另造一套；三個平台可以不一樣，差異集中寫在 style.css 平台那段。
  - 圖示系統已驗收：只能用 `web/icons.js`，顯示大小由容器（`--svi`、`--qki`…）決定，不能改線條、拉伸變形（`tools/icon_guard.py` 會查）。
  - **版面基準已鎖定**（2026-11-28 使用者驗收，值在 `tools/layout-baseline.json`，`tests/test_layout_baseline.py` 會比對）：要改得先問、改基準檔、在 DESIGN.md 第 16 節「基準變更紀錄」寫舊值、新值、原因，再跑回歸。不能自己重建快照、改基準檔、刪測試、放寬容差或刪掉 layout_audit.json 的群組來讓檢查通過，也不能把沒量到的頁面寫成通過。
- **畫面更新**是比對差異（`data-key`／`data-keyed`／`data-x`／`data-keep`），不是整塊重畫。新增區塊要給 key，不然自動更新時會閃。判斷「有沒有變」不要拿 `innerHTML` 跟 `I()` 圖示字串比（瀏覽器存的寫法不一樣，永遠不同，會一直重播進場動畫；`stSet` 改記 `data-v`）。切換（換分頁、換主機、換時段）的動畫還在跑時，自動更新要先等（主畫面 `settle()`／`uiBusy()`，機場看板 `FLYBZ`／`flyLater`），不然舊的還在收、新的長出來會疊在一起。
- **自動更新的動畫要省力**（每 5 秒一次，主機多時最吃電）：每 5 秒更新的數字、曲線、使用量條、儀表**直接換成新值、不播動畫**（2026-11-28 Motion Guard：以前的 `tween()`、`morphPath()`、`slidePath()`、`data-tf` 都拿掉了，不要加回來；`patch()` 對 `data-v` 直接寫字）；波浪條 `.wv` 的長短用位移（`.wf` 往左、`.wq` 往右移回來，`.wr` 同理）不用 width／clip-path；30 分鐘圖表照時間放點（每條固定 2N 個點，前 N 個是滑出左邊的舊資料）；選取底色用 WAAPI 位移／縮放，交給顯示卡跑（手機上方分頁底線滑過去；電腦左邊分頁、浮在下面的膠囊分頁用 `::before` 原地撐開；其他有底色的按鈕在 `slideSel` 裡原地撐開 `.grow`，不從別的按鈕上滑過去）；網頁在背景時 `tick()` 不抓不畫。
- 版面（`web/app.js` 的「版面」那段＋`web/nav.js`，細節在 `DESIGN.md` 第 0-1 節；分頁列、側欄、各平台標題列見上面「三種平台介面」）：位置只有一份 `STK`（nav.js；`home`／`list`／`all`／`set` 是最底層，`h:主機`、`i:主機`、`set:int|sec|look` 推進來）。手機寬度一層一層疊（`phoneShell`）；1024 以上（`deskShell`）中間一欄 `.pcol` 是 `LEFT`（最上面那個不是主機的：分頁或設定裡的一頁）、右邊一欄 `.dcol` 是 `MAIN` 那台主機（`STK` 裡最上面那台，沒有就是上次選的 `SEL`，再沒有就是這台主機；自動更新時不會跳到別台），兩欄各自推進、各自返回（返回鈕帶 `data-navback="p"`／`"d"`，`navBack(col)` 只退那一欄；夠寬時點主機是原地換右邊那台、不記紀錄，`deskGo`）；寬窄互換、換介面只做 `navFix`。

## 動態效果規範（Motion Guard v2）

所有 UI / CSS / 動畫 / 觸控 / 閃爍 / 掉幀 / 跨平台任務開始前，必須讀取並遵循 `.claude/skills/sentinel-motion/SKILL.md`、`MOTION_SPEC.md`、`SKILL_ROUTING.md` 與 `design-system/motion.policy.json`。按 SKILL_ROUTING 選用已核准且已安裝的外部技能。外部技能不可改寫專案標準。沒有安裝上游技能時，以本地 skill 審查並標明限制。完成前執行 guard、測試與實際瀏覽器驗證；不得自行改動保護文件、鎖檔、檢查器、CI 或例外，亦不得安裝新動畫 runtime、添加未批准特效或使用未授權 MCP。

（上面整段來自 Motion Guard v2 的 `integration/CLAUDE.motion.md`，原文合併。下面是這個專案自己的補充。）

- **自己挑技能，不用等使用者指定**（使用者要求）。碰到下面的情況就照順序用：

  | 碰到 | 順序 |
  |---|---|
  | 日常改畫面 | `sentinel-motion` → `review-animations`（只看這次改的） |
  | 全站盤點、重構 | `sentinel-motion` → `improve-animations` → `remove-animations` |
  | 卡頓、閃爍、掉幀 | `sentinel-motion` → `animation-performance` → `mobile-native`（要用 DevTools 錄效能） |
  | iPhone／安卓手勢、捲動、點擊 | `sentinel-motion` → `mobile-native` → `cross-platform-debug` |
  | 收工 | `sentinel-motion` → `python3 tools/check_motion.py --root .` → 既有檢查 → 開網頁實測 |

- 外部技能只裝了五個：`review-animations`、`improve-animations`、`remove-animations`、`animation-performance`、`mobile-native`（Emil Kowalski，固定版本，審查紀錄和沒裝的原因在 `.claude/skills/UPSTREAM.md`）。沒裝的（GSAP、Motion、`animate` 等）不能說已裝、也不能裝；`review-animations` 上游只讓人用 `/` 叫，Claude 直接讀它的 SKILL.md 照做。
- 技能只給「判斷方法」，不給數值：它們寫的曲線、秒數、彈簧、錯開、模糊都不用，數值只有 `design-system/motion.tokens.css`。技能建議跟本檔寫明的使用者決定衝突時以本檔為準，並告訴使用者。
- **可以主動做**：審查並修正不合理的動畫（只刪、只換成核准類別、修掉重播、動畫中斷、等動畫結束才解鎖這類問題）。**不可以**：新增特效、改數值、加動畫套件、加例外、改 CI、關檢查、改鎖定檔。
- 本檔「使用者明確要求過的事」和各段寫著「使用者要求」的動畫是擁有者核准的既有功能：跟白名單衝突時不自己決定，寫成例外提案給使用者（`docs/動態效果遷移清單.md`）；同意前保持原樣，不刪、不改、不擴充。
- 不能改：`MOTION_SPEC.md`、`SKILL_ROUTING.md`、`design-system/`、`tools/check_motion.py`、`tests/test_motion_guard.py`、`sentinel-motion` 技能、`.claude/skills/UPSTREAM*`。要改先問使用者。
- 動畫範圍是畫面上的 UI 動畫；數字更新、輪詢、業務計時器不是動畫，不要混在一起。
- **目前狀態**（2026-11-28）：嚴格模式還沒通過（297 筆，已扣掉核准的例外；不扣例外是 1154 筆），清單和要使用者決定的例外提案在 `docs/動態效果遷移清單.md`。遷移完成前 `tests/test_motion_baseline.py` 守住「只准減少」：筆數比 `tools/motion-baseline.json` 多就失敗（不能新增特效）；變少了用 `python3 tests/test_motion_baseline.py --lower` 把基準調低；基準不能自己往上調。檢查器掃不到 `.py`，這個測試補掃後端字串裡的 css 動畫。
- 檢查器已能讀例外（`design-system/motion.policy.json` 的 `exceptions`，每條要寫檔案、規則名稱、原因、核准者；太寬的不收），例外**必須使用者看過同意**才能放進去。2026-11-28 使用者同意了 E1（機場起降：`web/fly.js`、`web/fly.css`）和 E2（相簿：`web/album.css`、`web/album.js`），其餘（`style.css`、`app.js`）還沒有例外，說明在 `docs/動態效果例外提案.md`；`tests/test_motion_baseline.py` 照樣算例外裡的筆數。自動檢查（check.yml）有跑嚴格模式，例外處理完之前會一直失敗；`.github/CODEOWNERS` 已建立（受保護分支要擁有者自己到 GitHub 設定）。
- 每 5 秒更新的即時資料（數字、曲線、使用量條、儀表）一律直接換，不播動畫（`tools/ui_e2e.js` R04）；切換內容不能靠動畫結束才顯示、被取消也要繼續（R05，`swapIn` 的 `go`）。更新進度視窗（`.upj`）的條是「進度」，照舊。

- **哨站動態（2026-11-28 使用者要求，`web/motion.js`、`web/motion.css`）**：使用者說動畫壓得太死、改了跟沒改一樣，要求先不管上面的動態規則、照 GSAP 技能的做法重新設計、細節交給 Claude 決定。新增的動態全部放在這兩個檔案，不放進 `style.css`／`app.js`，`app.js` 只多呼叫 `GM.…`。每 5 秒的自動更新現在只多三件輕的事（數字 0.4 秒滾到新值、條和儀表 0.4 秒滑過去、狀態變化那一列亮 0.7 秒），其他照舊直接換；不准加淡入淡出（安卓上會閃）。**例外 E3 已經使用者同意（2026-11-28）**（說明在 `docs/動態效果例外提案.md`）：policy、鎖定檔、基準（`motion.js` 9、`motion.css` 15 筆）和 `tools/ui_e2e.js` R04（自動更新期間只准條、儀表的 transform／筆畫長度／顏色過場）已跟著改；這兩個檔案的筆數照樣不能變多，要加動態先問使用者。
- 首頁大標題「哨站」跟著捲動縮進標題列沒做：標題列不蓋在內容上，縮小字不會讓出空間，要靠改高度才像 iOS，會碰版面基準；主機頁原本就有跟著捲動的標題。

## 使用者明確要求過的事（不要改回去）

- 「檢查更新」按鈕（系統更新，在設定 → 主機）的文字固定不變，只有左邊的說明文字會變。
- 不要眼睛圖示：IP 是霧化的，點一下顯示。
- 主機沒有 IPv6 時，整行都不顯示。
- 「全部更新」只跳出一則通知。
- 機場頁面同一件事只寫一次（使用者說重複資訊太多、不夠現代）：新增資訊前先看看別處是不是已經有了。
- 不要「運作正常」這種多餘的狀態字。
- Telegram 兩台主機都要通知；舊訊息會依設定的保留時間自動刪除。
- 每一則 Telegram 通知開頭都要有狀態符號（✅ ❌ 🔴 🟠 🔄 🔑 🔐 🔌 ℹ️ 這類，不是笑臉）。新增通知時，要在 `ev_line()` 給它合適的符號，並加進 `tests/test_tg_icons.py`。
- 雲端硬碟不用另外的帳號密碼，靠哨兵登入（SSO：`/cloud-sso` 簽章連結＋`vs_cloud` 通行證，哨兵轉接時加上 `X-Sentinel-User: owner`）。

## 雲端硬碟（FileBrowser Quantum）注意事項

- 映像檔是 `ghcr.io/gtsteffaniak/filebrowser:stable`，目前是 v2.0.0。
- 設定檔會嚴格檢查欄位，多一個不認得的欄位就整個起不來。例如 `auth.methods.password.adminUsername` 是 2.1 才有的，stable 用的是 `auth.adminUsername`。
- 容器只開在 `127.0.0.1:8099`，一律經由哨兵轉送（`/cloud/...`）。
- 容量限制靠的是 `/var/lib/vps-cloud/disk.img`（ext4 映像檔），掛在 `/srv/cloud`；調整容量時要先卸載。
- 整顆加密（使用者要求：新裝的一律加密，沒有不加密的選項）：空間檔是 LUKS2（AES-256-XTS、argon2id），鑰匙 `/etc/vps-cloud.key`（跟著每日備份的「雲端硬碟設定」），開機由 `vps-cloud-unlock.service` 解鎖成 `/dev/mapper/vps-cloud` 再掛上；調整容量三層一起改（`luks_grow`、縮小時留 32 MB 給檔頭）；4.25 起拿掉「加密」鈕和沒加密的寫法（兩台都加密好了，使用者要求），cloud.sh 遇到沒加密的空間檔直接停下

## 改完要做的檢查

照改動大小分三級，不用每次都跑全套。**沒跑過的不能說通過。**

**第 0 級：存檔就自動跑**（`tools/quick_check.py`，設在 `.claude/settings.json` 的 hooks）：改 `.py` 查語法、改 `.js` 用 `node --check`、改 `web/` 底下的檔案再跑 `style_check.py`；有問題會直接回報，不用自己再跑。

**第 1 級：小改（改文字、小樣式、單一函式）**
1. `python3 tools/style_check.py`（要顯示「全部符合規則」）
2. `python3 -m unittest discover -s tests -v`（把哨兵跑起來，確認網頁和主要 API 有回應）

**第 2 級：動到畫面行為（版面、導覽、對話框、選單、清單列、自動更新）**
- 先跑第 1 級，再加：
- 在本機跑起來看畫面：`SENTINEL_CONF=/某處/test.conf python3 sentinel.py`（設定檔至少要有 `PORT=`、`TOKEN=`、`NAME=`、`DATA_DIR=`，指到測試用資料夾；可用 `SENTINEL_TG_API` 假的 Telegram 伺服器、`SENTINEL_IF_INET6` 假的 IPv6 資料）。
- 電腦（1440 寬）和手機（375 寬）各截圖看一次，主控台沒有錯誤；改到版面、導覽、對話框時三個平台（iOS、Android、電腦）都要看。
- 動到版面、間距、清單列：`node tools/layout_audit.js`（全部要「對齊」，報告和截圖要自己看過）、`python3 tools/icon_guard.py verify`（要「沒有變動」）。
- 動到導覽、返回、對話框、選單：`node tools/ui_e2e.js`（自己開測試主機；Chromium＋WebKit，Firefox 用 `ENGINES=firefox`；WebKit、Firefox 另外裝時設 `PLAYWRIGHT_BROWSERS_PATH`；WebKit 不等於 iPhone Safari、Chromium 手機模擬不等於安卓實機）。
- 碰到網頁更新邏輯：確認自動更新兩次後畫面沒有東西跳動或閃爍。

**第 3 級：收工、提交前**（改動大、跨多處、或使用者要求全面測試）
- 照 `regression-test` 全跑：第 1、2 級加 `shellcheck *.sh`、`python3 tools/check_motion.py --root .`（動態效果；目前狀態看「動態效果規範」那節）。`ui_e2e.js` 最後一次不要用 `ONLY` 跳過。
- 這幾項在 GitHub 上每次推送或開合併請求時也會自動跑（`.github/workflows/check.yml`）。

## 提交

- 提交訊息用中文，寫「使用者會看到什麼改變」。
- 版本號在 `sentinel.py` 的 `VERSION`；改動比較大時才往上加。
- 使用者在主機上的更新方式：網頁設定裡的「軟體更新」，或手動執行 `cd ~/vps-sentinel && git pull && bash install.sh`。
