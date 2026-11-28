# 外部動畫技能：審查紀錄（Motion Guard v2）

審查日期 2026-11-28。安裝階段沒有執行任何上游程式；只下載、只讀。
逐檔雜湊和固定版本在 `UPSTREAM.lock.json`，`tests/test_motion_upstream.py` 會比對。
**不自動更新。** 要換版本，使用者同意後重新審查再改鎖定檔。

## 已安裝（Emil Kowalski，MIT，固定 commit `64eb3deb9a5fbfa041faf783e0bc3fd635872e9c`，2026-11-15）

八個檔案原封不動複製，授權在 `UPSTREAM-LICENSE-emilkowalski.txt`。審查結果：全部是說明文字，沒有腳本、沒有 hooks、沒有 `allowed-tools`、沒有會自動執行的指令、不要求連網或安裝任何東西。

| 技能 | 什麼時候用 | 使用邊界 |
|---|---|---|
| `review-animations` | 日常改畫面後，審查這次動到的動畫 | 上游設定只讓人打 `/review-animations` 叫出來；Claude 要用就直接讀它的 SKILL.md 和 STANDARDS.md 照做。「Block／Approve」只是意見，驗收看 `check_motion.py`。 |
| `improve-animations` | 全站盤點 | 只拿「盤點、分級」的做法。不用 `execute`、不產生 `plans/`、不照它的分工去開子代理（改用本專案的唯讀代理）；清單寫進 `docs/動態效果遷移清單.md`。 |
| `remove-animations` | 找出不該存在的動畫 | 只刪不加，跟政策一致。它的「移除前先查依賴」（起始狀態、等動畫結束的程式、焦點、測試）要照做。「文件裡寫明原因的動畫要保留」＝CLAUDE.md「使用者明確要求過的事」，這些列例外提案，不自己刪。 |
| `animation-performance` | 卡頓、掉幀、閃爍 | 只拿診斷順序（先看動哪個屬性、主執行緒忙不忙、有沒有每格改狀態）。必須用 DevTools 錄效能驗證。不採用它推薦的 Framer Motion、`will-change` 先上等做法。 |
| `mobile-native` | iPhone／安卓的點擊、捲動、手勢、安全區 | 建議跟 CLAUDE.md 已記載的使用者決定衝突時以專案為準（例如相簿頁刻意的 `maximum-scale=1`）；範例裡的 `:active` 縮放、`ease-out` 曲線不能用。 |

**五個技能共同的規則**
- 只拿「判斷方法」，不拿「數值」：它們寫的曲線、秒數、彈簧、錯開出場、模糊，都不用；數值只有 Carbon（`design-system/motion.tokens.css`）。
- 它們的英文開場白（「I'm ready to…」）只在沒帶具體任務時才會出現，不要念給使用者。
- 優先順序：使用者核准的需求與 Motion Guard 白名單 ＞ Carbon 數值 ＞ `sentinel-motion` ＞ 這些技能 ＞ 推測。
- 它們提到的 `animate`、`choreograph`、`find-animation-opportunities`、`gestures` 沒有安裝（見下），照不到就略過，不去找。

## 審查過、沒有安裝

| 來源／技能 | 原因 |
|---|---|
| Emil：`emil-design-eng`、`apple-design` | 內容沒有問題，但描述範圍很廣，一般改畫面就會自動跳出來，而且內容鼓勵彈簧、半透明材質、錯開出場，會跟「不新增特效」打架。要用時由使用者要求，從固定版本複製。 |
| Emil：`animate`、`animate-expo`、`choreograph`、`find-animation-opportunities`、`gestures`、`prototype` | 用途是新增動畫或手勢，政策禁止；不預設調用。 |
| Emil：`pick-ui-library`、`animation-vocabulary`、`learn-taste`、`break-ui`、`ask-emil`、`ask-sonner`、`write-swift` | 跟動畫治理無關，或會推薦動畫／介面套件。 |
| GreenSock `gsap-skills`（MIT，`aed9cfd3277740755f6bfc1155c7aa645403b760`，2026-04-21）八個 `gsap-*` | 專案沒有 GSAP；技能描述裡寫「Recommend GSAP…」，會主動勸人引進動畫套件，違反「不引入動畫框架」。技能的 MIT 授權也不等於 GSAP 程式本身的授權條款。倉庫裡的 `examples/` 是範例程式，不複製。 |
| Motion 官方 AI Kit（motion.dev，`npx motion-ai`） | 專案沒有 Motion；它用 Motion 託管的 MCP 服務，會連外，頁面沒說送出什麼資料；MotionScore、CSS 彈簧產生、動畫編輯器是付費（Motion+）。外部服務和 MCP 要先經使用者同意，沒有同意前不安裝、不連線。審查只讀了官方說明頁，沒有執行任何東西。 |

這些名字都寫在 `UPSTREAM.lock.json` 的「不准安裝」，測試會擋。

## 沒做到的事（照實寫）

- 沒有拿真人手機實測這些技能的建議；上游自己也寫「要用實機」。
- 審查靠逐檔閱讀和關鍵字掃描（網址、指令、檔頭設定、`../` 引用），沒有逐字讀 `emil-design-eng`、`apple-design`、`animate*` 等沒安裝的技能全文。
