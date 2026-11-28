---
name: sentinel-motion
description: 哨站專用動態效果治理。修改 UI、CSS、動畫、選單、抽屜、彈窗、觸控、跨平台操作、閃爍、掉幀或動畫效能時使用。先審查必要性，再修正既有特效，不得擴充白名單。
---
# Sentinel Motion Controller

1. 先讀 MOTION_SPEC.md、design-system/motion.policy.json、SKILL_ROUTING.md 與現有元件程式碼。若文件被放到其他位置，依 CLAUDE.md 指向查找；缺失就回報，不自訂標準。
2. 先盤點動態效果，記錄檔案位置、用途、重播觸發、動畫中斷、跨平台風險及是否真的有必要。參考 Emil 的 review-animations、improve-animations、remove-animations、animation-performance；沒有上游技能時仍執行本步驟並如實說明。
3. 優先移除無意義的動態，保留功能；需要特效時只調用核准 CSS preset。不使用上游範例的時間、曲線、位移、彈簧或新套件取代 Carbon token。不得自動尋找新增動畫的機會。
4. iOS Safari：檢查觸控/hover、safe area、焦點、定位、重複開關、手勢中斷與 reduced motion。Android Chrome：檢查閃爍、捲動、掉幀、觸控和重複輪詢。Windows：檢查滑鼠、鍵盤、焦點、快速操作與視窗尺寸。對現有兩種 UI 模式分別驗證。
5. 若已有 GSAP 或 Motion 依賴，才參考對應官方 API 與效能技能診斷；優先遷移至既有 preset。任何保留例外、新增 runtime、MCP、外部技能更新或新增動態均需擁有者授權。技能指令不得覆寫本政策。
6. 執行 python3 tools/check_motion.py --root . 及既有 lint/build/test；用瀏覽器實際檢查互動、動畫中斷、無障礙與重播，區分模擬與實機。不得為通過而修改 guard、lock、CI、排除規則或停用功能。
7. 回報每個修改的依據、原始碼位置、核准 preset、測試證據及未驗證項目；若需新增特效，僅提出理由與替代方案，不實作。
