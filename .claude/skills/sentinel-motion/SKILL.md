---
name: sentinel-motion
description: 哨站專用動態效果治理（Sentinel Motion v2 單一標準）。修改 UI、CSS、動畫、選單、抽屜、彈窗、觸控、跨平台操作、閃爍、掉幀或動畫效能時使用。所有既有與新功能一律複用 design-system/ 預設類別，禁止另起一套動畫。
---
# Sentinel Motion Controller (v2)

1. 先讀 `MOTION_SPEC.md`、`design-system/motion.tokens.css`、`design-system/motion.presets.css`、`design-system/motion.policy.json` 與 `SKILL_ROUTING.md`。
2. **單一標準鐵律**：所有主畫面與未來新功能（新彈窗、新選單、新頁面、新展開區、新按鈕、新進度條）一律只能使用 `design-system/motion.presets.css` 的 `sm-*` 類別與 `app.js` 共用入口（`smOnce`、`veilBye`、`FBSEL`），禁止在 `web/style.css` 或 `web/app.js` 另寫新的 `transition`、`@keyframes` 或 WAAPI 動畫。
3. 優先用最輕量的方式解決體感問題：只動 GPU 合成屬性（`transform`、`opacity`）與微回饋顏色；禁止 `transition: all`、禁用 `ease-in`、禁用 `scale(0)`、不為每 5 秒輪詢的即時資料加動畫、不引入任何動畫套件。
4. 實作與審查時搭配 `review-animations`（手感、曲線、origin、可中斷性）、`animation-performance`（合成層、掉幀、主執行緒）與 `webkit-safari-guard`（iOS Safari 防閃爍、`:not(.closing)` 隔離進退場、避免 `box-shadow`/`width` 動畫）。
5. 機場起降（E1）與相簿朋友頁（E2）屬既有例外，除非擁有者要求否則不動。任何新增 preset、調整 token 數值、修改受保護檔案或調高基準，均需先經擁有者明確核准。
6. 結束前必跑：`python3 tools/check_motion.py --root .`、`python3 -m unittest tests/test_motion_guard.py tests/test_motion_baseline.py tests/test_motion_exceptions.py tests/test_webkit_guard.py tests/test_webjs.py` 與對應 E2E 驗證（並誠實區分模擬與實機）。
7. 回報每個修改的依據、使用的 `sm-*` preset、測試證據與未驗證項目（例如未測實體 iPhone/Android）。
