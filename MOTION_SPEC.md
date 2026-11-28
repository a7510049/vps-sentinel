# Sentinel 動態效果規範 v1

## 核心
單一來源：IBM Carbon Productive Motion 的公開數值。禁止因 iOS/Android/桌面主題切換而任意替換動畫時間、曲線或增加裝飾。平台差異僅保留必要的原生互動、滑鼠/觸控與無障礙邏輯。既有 TG 風格、版面、圖示、欄位和功能不是本次重構範圍。

|元件/行為|允許|時長|
|---|---|---|
|按鈕/切換|sm-feedback，顏色/邊框變化|70ms|
|簡單顯示/隱藏|sm-fade-in / sm-fade-out|110ms|
|選單/Popover|sm-menu-in；退出即時或 sm-fade-out|150/110ms|
|Modal/Toast|sm-dialog-in/out、sm-toast-in/out|240/110ms|
|側欄|sm-drawer，位移不改佈局|240ms|
|頁面切換|預設即時；必要時 sm-fade-in|0/110ms|
|即時監控、圖表輪詢、數字更新|即時更新，不重播入場|0ms|
|載入/同步|靜態文字、進度、靜態 skeleton；不添加循環|0ms|

禁止：transition: all、自訂 keyframes/動畫時間/曲線、彈跳、呼吸、閃光、裝飾性 blur、視差、滾動平滑動畫、自動重播、任意 scale、動畫套件新增。靜態既有 blur/陰影不在本次移除範圍，需另做效能評估。不得以特效控制業務狀態或阻塞點擊；不依賴 animationend/transitionend 才能關閉、解鎖或顯示內容。進出場動畫只有在既有元件生命週期正確時使用；無法安全支援退出動畫就即時關閉。抽屜外層維持定位與佈局，內層負責移動；既有框架管理 hidden/inert/aria/focus、背景點擊及滾動鎖。選單如已有 transform 定位，另包內層，不能覆蓋定位 transform。不要將 transform 套到 fixed 定位祖先。不得因導入新 CSS 造成焦點遺失或動畫重啟。

## 測試門檻
- 基準盤點：記錄所有現有特效、元件、使用原因、保留/移除/遷移決策；不要盲刪進度、圖表或第三方交互。
- 對 iOS Safari/WebKit、Android Chrome、Windows Chrome/Edge，覆蓋兩種既有 UI 模式、各自寬度/旋轉、快速反覆開關、返回、鍵盤、觸控、焦點、即時更新、正常及 reduced motion。
- Playwright WebKit/Chromium 是代理驗證，不等於實體 iPhone/Android。未測實機就明列未測。
- 用 getAnimations() 觀測 UI 範圍；輪詢與背景閒置不應反覆動畫；截圖確認無跳動。性能用 DevTools trace 驗證，勿以單張截圖聲稱流暢。
- 檢查 CSS/JS 之外的 framework directives、第三方套件、SVG、Canvas、Web Animations API、CSS 動態注入；靜態檢查只是一層，不可宣稱全覆蓋。
- 不得為通過檢查而修改規則、排除來源、隱藏功能或更新雜湊。例外由擁有者批准後才能加入具名規則。
