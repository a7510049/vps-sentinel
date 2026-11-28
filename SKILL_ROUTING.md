# 動畫技能來源與調用策略 v2

## 優先級（必須遵循）
擁有者批准的需求與 Motion Guard 白名單 > IBM Carbon 動畫數值 > 專案 sentinel-motion skill > 專業技能建議 > AI 推測。技能提供知識，不授予改規則或新增動畫的權限。衝突以較高層規則為準。

## 已核對的上游來源（2026-11-29）
- Emil Kowalski: https://github.com/emilkowalski/skills （作者原始 repo，MIT）。優先 review-animations、improve-animations、remove-animations、animation-performance、mobile-native；emil-design-eng、apple-design 作為輔助。animate、gestures 只限修復既有核准互動；find-animation-opportunities、prototype 等不預設調用。不要將作者建議當作 IBM 規格。
- GreenSock: https://github.com/greensock/gsap-skills （官方技能 repo，MIT）。gsap-performance / gsap-core / 對應框架技能只在既有 GSAP 程式需診斷時使用。官方技能的 MIT 授權不等同於 GSAP runtime 的授權條款。禁止自動添加 GSAP runtime 或 ScrollTrigger 等特效。
- Motion: https://motion.dev/docs/ai-kit 與 https://motion.dev/docs/ai-kit-install （官方 Skill/MCP）。已有 Motion 時參考 API；外部服務、MCP 或 Motion+ 需先經擁有者同意。免費文件搜尋與付費效能功能不可混淆。禁止生成 spring 或改用其動畫參數。
- Claude Code 技能格式: https://code.claude.com/docs/en/skills 。本包實際提供本地 `.claude/skills/sentinel-motion/SKILL.md`，並非第三方技能的原文副本。

## 安裝階段（不執行專案或上游技能）
1. 複製本地 skill 至 repo 的 `.claude/skills/sentinel-motion/`；保留其餘技能與現有設定。將 integration/CLAUDE.motion.md 內容合併到根 CLAUDE.md（不要覆蓋）。
2. 若擁有者要求安裝上游技能，先從上述原始 repo 查可用版本、檢查 SKILL.md、腳本、相依項與授權，記錄 commit SHA；只從經審查的固定 commit 複製需要的 skill 及其相依參考文件到專案技能目錄，保留授權與來源。不要執行未知腳本、不要自動更新、不要把安裝技能當作安裝 npm runtime。
3. 官方安裝命令僅供參考，會抓取上游版本，不能直接用於本專案的固定版本策略：`npx skills@latest add emilkowalski/skills`；`npx skills add https://github.com/greensock/gsap-skills`。Motion AI Kit 參照官方安裝頁；未批准 MCP 不安裝。
4. 若在一般 Claude 對話或無 shell 的環境，讀取本包 SKILL.md、依本文件執行；不可宣稱已安裝上游技能或執行瀏覽器測試。若環境無法取網路，標記未取得上游原文，使用本地規則繼續審查。

## 調用時機
| 任務 | 調用順序 | 邊界 |
|---|---|---|
| 日常 UI 修改 | sentinel-motion → review-animations | 只看本次改動及相關元件 |
| 全站重構 | sentinel-motion → improve-animations → remove-animations | 不新增特效 |
| 卡頓/閃爍 | sentinel-motion → animation-performance → mobile-native | 必須用 trace 或實測驗證 |
| iOS/Android 互動問題 | sentinel-motion → mobile-native；必要時 apple-design / gestures | 手勢不得破壞捲動/返回/點擊 |
| 已有 GSAP/Motion 問題 | sentinel-motion → 對應官方 API/效能參考 | 不引入新 runtime；例外需批准 |
| 任務結束 | sentinel-motion → 靜態 guard → build/test → 執行階段驗收 | 未通過不能宣告完成 |

上游 skill 若尚未安裝，上表是參考順序，不是已存在的可執行指令。調用由 agent 遵循專案規則，並非硬性工具權限；真正阻擋未批准程式碼仍依靠 CI、受保護分支與擁有者審查。
