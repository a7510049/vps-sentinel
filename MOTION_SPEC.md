# Sentinel 動態效果規範 v2（單一標準）

## 核心
全站唯一來源：`design-system/motion.tokens.css` 與 `design-system/motion.presets.css`（IBM Carbon 時長階梯 `70 / 110 / 150 / 220ms` × Emil Kowalski / Material 3 現代強 `ease-out` 曲線）。
**單一標準鐵律**：主畫面與所有未來新功能一律只能複用既有的 `--sm-*` 變數、`sm-*` 預設類別與共用入口（`smOnce`、`veilBye`、`FBSEL`），禁止在元件 CSS/JS 另寫新的 `transition`、`@keyframes` 或另起第二套動畫系統。機場起降（E1）與相簿朋友頁（E2）屬既有例外，不動。

|元件／行為|唯一核准寫法|時長|曲線|
|---|---|---|---|
|按鈕／列／分頁／膠囊微回饋|`sm-feedback`（由 `FBSEL` 集中套用）；觸控按下 `.prs` 取消過渡|70ms|`--sm-standard`|
|簡單淡入淡出（啟動遮罩等）|`sm-fade-in` / `sm-fade-out`|110ms|`--sm-enter` / `--sm-exit`|
|選單／Popover|`sm-menu-in` / `sm-menu-out`（從 `transform-origin` 微縮放 `0.94`）|150 / 110ms|`--sm-enter` / `--sm-exit`|
|對話框與遮罩|`sm-dialog-in` / `sm-dialog-out`、`sm-scrim-in` / `sm-scrim-out`（`.veil` 自動套用，關閉走 `veilBye`）|220 / 150ms|`--sm-enter` / `--sm-exit`|
|通知 Toast|`sm-toast-in` / `sm-toast-out`|150 / 110ms|`--sm-enter` / `--sm-exit`|
|階層推頁／按鈕返回／分頁切換|`sm-page-push` / `sm-page-pop` / `sm-tab-in`（透過 `smOnce` 單次套在新層，不殘留舊層）|220 / 150 / 110ms|`--sm-enter`|
|內容區塊展開（主機卡／收合區）|`sm-reveal-in`（點擊觸發單次進場，輪詢不重播）；CSS Grid 折疊（`.eb .ehs`、`.ev .ehs`）用 `sm-collapse`|220ms|`--sm-enter` / `--sm-standard`|
|開關滑動／箭頭旋轉|`sm-switch`（`.tog::after`）、`sm-chevron`（`.hxc svg`、`.dlyth .chev`、`.ev button.eh i`）|150ms|`--sm-standard`|
|單選滑動指示器（底部分頁列／側欄／分段／外觀）|`[data-slide]` 透過 `slideSel` GPU 平滑滑動（支援中途轉向與 R05 取消保底）|220ms|`--sm-standard`|
|選中指示器／提示框／解模糊|`sm-indicator`、`sm-tip`、`sm-unblur`|110–150ms|`--sm-enter`|
|進度條（確定進度）|`sm-progress`（僅動 GPU `transform: scaleX(--k)`，禁動 `width`）|220ms|`--sm-standard`|
|側欄抽屜|`sm-drawer`（外層維持定位與佈局，內層位移）|220ms|`--sm-standard`|
|即時監控、每 5 秒輪詢、圖表、數字|即時更新，不重播入場|0ms|—|
|載入／同步|靜態文字、進度、既有轉圈／更新進度視窗；不新加裝飾循環|0ms|—|

禁止：`transition: all`、`ease-in` 用於 UI 互動、`scale(0)`、動畫 `width`/`height`/`top`/`left`/`box-shadow`、自訂 keyframes／時間／曲線、彈跳、呼吸、水波紋、裝飾性 blur、視差、滾動平滑動畫、自動重播、新增動畫套件（GSAP／Motion 等）。不得以動畫控制業務狀態或阻塞點擊；不得依賴 `animationend` / `transitionend` 才能關閉、解鎖或顯示內容；進出場動畫必須用 `:not(.closing)` 或先移除進場類別再套退場，防止 WebKit / iOS Safari 閃爍。`[data-motion="off"]` 與 `@media (prefers-reduced-motion: reduce)` 統一收斂在 `design-system/motion.presets.css`。

## 測試門檻
- 每次改動必跑 `python3 tools/check_motion.py --root .`、`python3 -m unittest tests/test_motion_guard.py tests/test_motion_baseline.py tests/test_motion_exceptions.py tests/test_webkit_guard.py tests/test_webjs.py` 及相關 UI E2E（R03、R04、R05、R06、N01）。
- Playwright WebKit/Chromium 是代理驗證，不等於實體 iPhone/Android；未測實機須明列未測。
- 不得為通過檢查而修改規則、排除來源、隱藏功能或偷改雜湊；修改受保護檔案或新增 preset 須經擁有者核准。
