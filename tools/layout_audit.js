#!/usr/bin/env node
/* 版面量測（開發用，要 Node＋Playwright；來自 Sentinel Layout Review v1.0 的 layout_audit.py，改成這個專案能直接跑的版本）
   做什麼：照 tools/layout_audit.json 打開每個寬度（手機、平板、電腦）、每一頁，量同一組列裡每個欄位（圖示、名字、狀態、箭頭…）
   相對於那一列的位置，差超過容差（預設 1 px）就列出來；也查整頁有沒有左右多出來、主控台有沒有錯誤，每一頁存一張截圖。
   只量幾何位置：看起來好不好、手指好不好點、真機的表現，還是要人看截圖、跑 ui_e2e.js、拿真的手機試。
   找不到的列、只有一筆的群組不算通過，會寫「沒量到」。
   另外每一頁都跑「對齊鐵律」（iron，下面有說明）：整頁找差一點沒對齊的地方，不用設定；
   還有「列一樣大」（rowsame）：同一張清單卡片裡每一列的內距、字的大小要一樣。
   設定檔裡寫 dialogs 的那一頁：一個一個打開視窗，每個視窗裡面也跑對齊鐵律。

   用法：node tools/layout_audit.js [設定檔] [輸出資料夾]
        沒給網址（SENTINEL_URL）時自己在暫存資料夾開三台測試主機（跟 ui_e2e.js 同一套），量完關掉
   可選：ONLY=home,list（只量這幾頁）  PROFILES=android-360,desktop-1440  PLAYWRIGHT_BROWSERS_PATH */
const fs = require("fs"), os = require("os"), path = require("path"), net = require("net"), {spawn} = require("child_process");
const pw = require("playwright"), { launch } = require("./pw_launch");
const ROOT = path.dirname(__dirname);
const cfgPath = process.argv[2] || path.join(__dirname, "layout_audit.json");
const out = process.argv[3] || fs.mkdtempSync(path.join(os.tmpdir(), "vs-layout-"));
const cfg = JSON.parse(fs.readFileSync(cfgPath, "utf8"));
const tol = +(cfg.tolerance_css_px ?? 1), TOKEN = process.env.SENTINEL_TOKEN || cfg.token || "e2e-token-123";
const TAP = {on: true, min_px: 44, ...(cfg.tap || {})};   // 手指點的範圍：關不掉、只能變大（tests/test_layout_baseline.py 會查）
const IRON = {on: true, near_px: 8, v_near_px: 6, ...(cfg.iron || {})};   // 對齊鐵律：關不掉、範圍只能變大（tests/test_layout_baseline.py 會查）
const wait = ms => new Promise(r => setTimeout(r, ms));
fs.mkdirSync(out, {recursive: true});

/* 測試主機：東京（主要）、首爾（名字很長）、大阪（連不上） */
const freePort = () => new Promise(r => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => r(p)); }); });
async function fixture(){
  if (process.env.SENTINEL_URL) return {url: process.env.SENTINEL_URL, async stop(){}};
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "vs-la-")), pa = await freePort(), pb = await freePort(), dead = await freePort(), cp = await freePort(), procs = [];
  const now = Math.floor(Date.now() / 1000), ev = n => Array.from({length: n}, (_, i) => [now - 60 - i * 1700, ["bad", "ok", "warn", "info"][i % 4], ["磁碟用量超過 90%", "磁碟用量恢復正常", "有 3 個安全更新", "SSH 登入：root 從 192.0.2.4"][i % 4]]);
  for (const [name, port, peers] of [["首爾", pb, ""], ["東京測試主機", pa, `首爾-名字特別長的一台測試主機=http://127.0.0.1:${pb},大阪=http://127.0.0.1:${dead}`]]) {
    const d = path.join(dir, String(port)); fs.mkdirSync(path.join(d, "data"), {recursive: true});
    fs.writeFileSync(path.join(d, "data", "state.json"), JSON.stringify({v: 1, events: ev(12)}));
    fs.writeFileSync(path.join(d, "test.conf"), `BIND=127.0.0.1\nPORT=${port}\nTOKEN=${TOKEN}\nNAME=${name}\nDATA_DIR=${d}/data\nTLS=off\nCLOUD_URL=http://127.0.0.1:${port}/\nCLOUD_PORT=${cp}\n${peers ? "PEERS=" + peers + "\n" : ""}`);
    const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !k.startsWith("SENTINEL_")));
    procs.push(spawn("python3", [path.join(ROOT, "sentinel.py")], {cwd: d, env: {...env, SENTINEL_CONF: path.join(d, "test.conf"), SENTINEL_REBOOT_CMD: "true"}, stdio: "ignore"}));
  }
  // 雲端硬碟（常用工具放滿 4 個、下面還留得到兩個工具可量）：健康檢查連 CLOUD_PORT，有回應就算活著，開一個空的小服務給它
  procs.push(spawn("python3", ["-m", "http.server", String(cp), "--bind", "127.0.0.1", "--directory", dir], {stdio: "ignore"}));
  const url = `http://127.0.0.1:${pa}/`;
  for (let i = 0; i < 80; i++) { try { const r = await fetch(url + "api/all", {headers: {"X-Token": TOKEN}}); if (r.ok && (await r.json()).length === 3) break; } catch(e) {} await wait(250); }
  await wait(6000);   // 等第一筆圖表資料
  return {url, async stop(){ procs.forEach(p => p.kill()); await wait(500); try { fs.rmSync(dir, {recursive: true, force: true}); } catch(e) {} }};
}

/* 在網頁裡量：每一組的每個欄位相對於列的左邊（或右邊）、寬高 */
function measure({groups, rails, tol}){
  const vis = e => e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden" && e.getBoundingClientRect().width > 0 && +getComputedStyle(e).opacity > 0;   // 寬度 0、透明的（收起來的「取消」）不算
  const rect = e => { const r = e.getBoundingClientRect(); return {x: r.x, y: r.y, w: r.width, h: r.height}; };
  const issues = [], ms = [];
  if (document.documentElement.scrollWidth > innerWidth + tol) issues.push(`整頁左右多出 ${document.documentElement.scrollWidth - innerWidth}px`);
  for (const g of groups) {
    const rows = [...document.querySelectorAll(g.rows)].filter(r => vis(r) && !r.closest(".gone,.under"));
    if (rows.length < 2) { issues.push(`${g.name}：畫面上不到兩列，沒量到`); continue; }
    for (const [role, sel] of Object.entries(g.columns)) {
      const data = rows.map(r => { const e = r.querySelector(sel); if (!vis(e)) return null; const a = rect(e), b = rect(r); return {left: a.x - b.x, right: b.x + b.w - a.x - a.w, center: a.x + a.w / 2 - b.x - b.w / 2, top: a.y - b.y, bottom: b.y + b.h - a.y - a.h, middle: a.y + a.h / 2 - b.y - b.h / 2, w: a.w, h: a.h}; });
      const got = data.filter(Boolean);
      if ((g.optional || []).includes(role) ? got.length < 2 : got.length !== data.length) { if (!(g.optional || []).includes(role)) issues.push(`${g.name}/${role}：有 ${data.length - got.length} 列找不到`); continue; }
      const spread = k => Math.max(...got.map(x => x[k])) - Math.min(...got.map(x => x[k]));
      const edge = (g.align_edges || {})[role] || "left";
      const EN = {left: "左邊", right: "右邊", center: "中線", top: "上緣", bottom: "下緣", middle: "垂直中線"};
      if (spread(edge) > tol) issues.push(`${g.name}/${role}：${EN[edge] || edge}差 ${spread(edge).toFixed(1)}px`);
      if ((g.equal_size || []).includes(role) && (spread("w") > tol || spread("h") > tol)) issues.push(`${g.name}/${role}：大小不一樣（寬差 ${spread("w").toFixed(1)}、高差 ${spread("h").toFixed(1)}）`);
      if (g.min_target && role === g.min_target.role) { const s = Math.min(...got.map(x => Math.min(x.w, x.h))); if (s < g.min_target.px) issues.push(`${g.name}/${role}：點的範圍只有 ${s.toFixed(0)}px（至少 ${g.min_target.px}）`); }
      ms.push({group: g.name, role, rows: got.length, edge, edgeSpread: +spread(edge).toFixed(2), wSpread: +spread("w").toFixed(2), hSpread: +spread("h").toFixed(2)});
    }
  }
  /* 不同群組要在同一條線上的（例如首頁主機列的名字和工具列的名字）：各取第一個看得到的，比左邊（畫面上的位置） */
  for (const r of rails || []) {
    const xs = r.sels.map(q => [...document.querySelectorAll(q)].find(e => vis(e) && !e.closest(".gone,.under"))).map(e => e ? e.getBoundingClientRect().left : null);
    if (xs.some(x => x == null)) { issues.push(`${r.name}：有一邊找不到，沒量到`); continue; }
    const d = Math.max(...xs) - Math.min(...xs);
    if (d > tol) issues.push(`${r.name}：起點差 ${d.toFixed(1)}px`);
    ms.push({rail: r.name, spread: +d.toFixed(2)});
  }
  /* 字被切掉：一般文字元素內容比框寬又沒有用 … 收尾（文字放大時最常見） */
  const cut = [...document.querySelectorAll("#app :is(b,span,small,em,label,button)")].filter(e => vis(e) && e.clientWidth > 0 && !e.closest(".gone,.under") && e.children.length === 0 && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).textOverflow !== "ellipsis" && getComputedStyle(e).overflow === "hidden").slice(0, 5).map(e => e.className || e.tagName);
  if (cut.length) issues.push(`字被切掉（沒有…）：${cut.join("、")}`);
  return {issues, ms, viewport: [innerWidth, innerHeight]};
}

/* 對齊鐵律（2026-12-03 使用者要求：橫的、直的都不能看起來突出或差一點沒對齊）：不用另外設定，整頁自己找，每一欄（手機整個畫面；電腦側欄、左欄、右欄各自）分開量。
   ① 行首：卡片的左邊、每一行最左邊的字或圖示，起點要嘛一樣、要嘛差很多；差超過容差（1px）又不到 near（8px）就是「差一點沒對齊」；
   ② 右邊：卡片的右邊、每一行最右邊的東西（時間、數字、箭頭）同理；
   ③ 直的：同一行的圖示和旁邊的字垂直中線要對齊；並排的卡片、格子上緣和下緣要齊（一高一低就是突出）；
   ④ 卡片外面的段落標題，字要跟下面那張卡片裡的東西同一條線。
   置中的東西、圖表裡一根一根的柱子、左右捲出畫面的不算行首。 */
function iron({tol, near, vnear, dump, root}){
  const ROOT = root ? [...document.querySelectorAll(root)].filter(e => e.offsetWidth).pop() : null;   // 量視窗：只看最上面那一個
  if (root && !ROOT) return ["對齊鐵律：視窗沒有打開，沒量到"];
  const R = e => e.getBoundingClientRect();
  const vis = e => e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden" && R(e).width > 0 && +getComputedStyle(e).opacity > 0 && !e.closest(".gone,.under,.sr,[hidden]");
  const bgOf = e => { const c = getComputedStyle(e); return c.backgroundColor !== "rgba(0, 0, 0, 0)" && c.backgroundColor !== "transparent" || c.backgroundImage !== "none" || parseFloat(c.borderTopWidth) > 0 && c.borderTopStyle !== "none" && parseFloat(c.borderLeftWidth) > 0 || c.boxShadow !== "none"; };
  const name = e => (e.className && typeof e.className === "string" && e.className.trim() ? "." + e.className.trim().split(/\s+/).slice(0, 2).join(".") : e.tagName.toLowerCase()) + (e.textContent.trim() ? "「" + e.textContent.trim().slice(0, 6) + "」" : "");
  const issues = [], seen = new Set(), say = t => { if (!seen.has(t)) { seen.add(t); issues.push(t); } };
  const inX = r => r.right > 0 && r.left < innerWidth;   // 上下捲出畫面的也量（整頁都要齊），左右捲出去的不算
  const col = e => ROOT || e.closest(".dcol,.pcol,.sbar") || document.body;
  const isIcon = e => e.tagName === "svg" || e.tagName === "IMG" || e.matches(".ico,.svi,.cav,.flag") || !e.children.length && !e.textContent.trim() && R(e).width <= 24 && R(e).height <= 24 && bgOf(e);
  const series = e => e.parentElement && e.parentElement.children.length >= 8 && [...e.parentElement.children].every(x => x.tagName === e.tagName);   // 圖表的柱子、刻度
  const centered = e => { for (let x = e; x && x !== document.body; x = x.parentElement) { const c = getComputedStyle(x), p = x.parentElement && getComputedStyle(x.parentElement);
      if (/center|right|end/.test(c.textAlign) && !x.children.length) return true;
      if (p && /flex|grid/.test(p.display) && (p.justifyContent === "center" || p.justifyItems === "center" || p.placeItems === "center") && p.flexDirection !== "column") return true;
      if (p && /flex/.test(p.display) && p.flexDirection === "column" && p.alignItems === "center") return true;
      if (bgOf(x) && x !== e) return false; }
    return false; };
  /* 靠右放的：自己靠右對齊、或被前面撐開的東西擠到最右邊（左邊排過來剛好停在那裡的不算） */
  const trailing = (g, h) => { for (let x = g; x && x !== h; x = x.parentElement) { const p = x.parentElement; if (!p) return false; const pc = getComputedStyle(p), xc = getComputedStyle(x);
      if (/auto|scroll/.test(pc.overflowX) && p.scrollWidth > p.clientWidth + 1) return false;   // 左右捲的一排（篩選膠囊）
      if (!x.children.length && /right|end/.test(xc.textAlign)) return true;
      if (/grid/.test(pc.display) && /end|right/.test(xc.justifySelf)) return true;
      if (/flex/.test(pc.display) && pc.flexDirection.startsWith("row")) { const kids = [...p.children].filter(k => vis(k) && getComputedStyle(k).position !== "absolute"); if (kids[kids.length - 1] !== x) return false;
        if (/space-between|flex-end|end|right/.test(pc.justifyContent) || kids.slice(0, -1).some(k => +getComputedStyle(k).flexGrow > 0) || parseFloat(xc.marginLeft) > 16) return true; }
      if (/grid/.test(pc.display) && x === p.lastElementChild && /right|end/.test(xc.textAlign)) return true; }
    return false; };
  const app = ROOT || document.querySelector("#app") || document.body;
  const own = e => ROOT && (e.closest(".dx") || !e.matches(".seg") && e.closest(".seg"));   // 視窗裡：右上角的 ×（點的範圍比看得到的大）、分段按鈕膠囊裡的選項（固定內縮 3）不算
  const all = [...app.querySelectorAll("*")].filter(e => (!e.closest("svg") || e.tagName === "svg") && vis(e) && inX(R(e)) && !e.closest(".tabbar,.toast,.ovl,.menu,.lmenu,.modal") && !own(e));
  /* 卡片：有底色或框、佔那一欄寬度六成以上（但不是整欄的底） */
  const cards = all.filter(e => { if (!bgOf(e)) return false; const r = R(e), cr = R(col(e)); return r.height >= 24 && r.width >= cr.width * 0.6 && r.width < cr.width - 2 && !e.matches(".tbar,.tbar *,.sbar *,.ebb"); });   // 紀錄的聊天泡泡寬度跟著字走，不算卡片
  const top = cards.filter(c => !cards.some(o => o !== c && o.contains(c)));
  const near1 = (vals, what) => { const xs = [...new Set(vals.map(v => Math.round(v.x * 2) / 2))].sort((a, b) => a - b); for (let i = 1; i < xs.length; i++) { const d = xs[i] - xs[i - 1]; if (d > tol && d < near) { const a = vals.find(v => Math.abs(v.x - xs[i - 1]) < .5), b = vals.find(v => Math.abs(v.x - xs[i]) < .5); say(`對齊鐵律：${what}差 ${d.toFixed(1)}px（${a.n} 在 ${xs[i - 1]}、${b.n} 在 ${xs[i]}）`); } } };
  const per = new Map(), put = (e, k, v) => { const c = col(e); const m = per.get(c) || per.set(c, {L: [], Rt: []}).get(c); m[k].push(v); };
  for (const c of top) { put(c, "L", {x: R(c).left, n: "卡片" + name(c)}); put(c, "Rt", {x: R(c).right, n: "卡片" + name(c)}); }
  /* 每一行最左邊的東西：字、圖示、有底色的小方塊（按鈕、膠囊、格子） */
  const items = all.filter(e => { const r = R(e); if (r.width < 2 || r.height < 2 || series(e) || top.includes(e)) return false;
    if (isIcon(e)) return !e.parentElement.closest(".ico,.svi,.cav");
    if (e.closest(".ico,.svi,.cav,svg")) return false;
    return bgOf(e) && r.height >= 16 || [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()); });
  const boxOf = e => { for (let x = e.parentElement; x && x !== document.body; x = x.parentElement) if (bgOf(x) && R(x).height >= 24 || top.includes(x)) return x; return col(e); };
  const lines = new Map();
  for (const e of items) { const h = boxOf(e), r = R(e);
    const L = lines.get(h) || lines.set(h, []).get(h); let ln = L.find(l => r.top < l.b - 2 && r.bottom > l.t + 2); if (!ln) L.push(ln = {t: r.top, b: r.bottom, its: []}); ln.its.push(e); ln.t = Math.min(ln.t, r.top); ln.b = Math.max(ln.b, r.bottom); }
  for (const [h, L] of lines) for (const ln of L) {
    const f = ln.its.reduce((a, b) => R(a).left <= R(b).left ? a : b);
    const wideBox = h === col(h) || top.includes(h) || R(h).width >= R(col(h)).width * 0.5;   // 小按鈕、膠囊裡面的字不算（它們自己的左右邊算在外面那一行）
    if (!centered(f) && wideBox) put(h, "L", {x: R(f).left, n: name(f)});
    const g = ln.its.reduce((a, b) => R(a).right >= R(b).right ? a : b);
    if (wideBox && g !== f && !centered(g) && trailing(g, h)) put(h, "Rt", {x: R(g).right, n: name(g)});   // 每一行靠右放的東西（時間、數字、箭頭）右邊也要齊
    /* 同一行：圖示和緊接在右邊的字，垂直中線要一樣 */
    for (const i of ln.its.filter(isIcon)) { const ir = R(i), m = (ir.top + ir.bottom) / 2;
      const t = ln.its.filter(x => !isIcon(x) && !x.contains(i) && R(x).left >= ir.right - 1 && R(x).left - ir.right < 24 && R(x).height < ir.height * 1.6).sort((a, b) => R(a).left - R(b).left)[0];
      if (t) { const tr = R(t), d = Math.abs((tr.top + tr.bottom) / 2 - m); if (d > tol + 1 && d < vnear) say(`對齊鐵律：圖示和字沒有置中對齊，差 ${d.toFixed(1)}px（${name(i)} 和 ${name(t)}）`); } } }
  for (const [c, m] of per) { near1(m.L, "行首"); near1(m.Rt, "右邊"); }
  /* 段落標題（卡片外面的小標題）：字要跟緊接在下面那張卡片裡的東西同一條線 */
  for (const h of all.filter(e => e.matches(".hsec>h2,.lbl") && (ROOT || !e.closest(".form,.modal,.ovl")))) { const hr = R(h);
    const tx = [...h.childNodes].find(n => n.nodeType === 3 && n.textContent.trim()); if (!tx) continue; const rg = document.createRange(); rg.selectNodeContents(tx); const x = rg.getBoundingClientRect().left;
    const c = top.filter(c => col(c) === col(h) && R(c).top >= hr.bottom - 1 && R(c).top - hr.bottom < 40).sort((a, b) => R(a).top - R(b).top)[0]; if (!c) continue;
    const inn = items.filter(e => c.contains(e) && e !== c && !centered(e) && R(e).width < R(c).width * 0.9).map(e => R(e).left); if (!inn.length) continue; const x0 = Math.min(...inn);
    if (Math.abs(x - x0) > tol) say(`對齊鐵律：段落標題「${h.textContent.trim().slice(0, 8)}」在 ${x.toFixed(1)}，下面卡片裡的東西從 ${x0.toFixed(1)} 開始`); }
  /* 並排的卡片、格子（同一個上層、左右排在一起）：上緣、下緣都要齊 */
  const tiles = all.filter(e => bgOf(e) && R(e).height >= 32 && R(e).width >= 48 && !isIcon(e));
  const sib = new Map(); for (const t of tiles) { const p = t.parentElement; (sib.get(p) || sib.set(p, []).get(p)).push(t); }
  for (const [p, ts] of sib) { if (ts.length < 2) continue; const used = new Set();
    for (const a of ts) { if (used.has(a)) continue; const ra = R(a), row = ts.filter(b => b !== a && Math.abs(R(b).top - ra.top) < near && (R(b).left >= ra.right - 1 || R(b).right <= ra.left + 1)); if (!row.length) continue; row.push(a); row.forEach(x => used.add(x));
      const tp = row.map(x => R(x).top), bt = row.map(x => R(x).bottom), dt = Math.max(...tp) - Math.min(...tp), db = Math.max(...bt) - Math.min(...bt);
      if (dt > tol) say(`對齊鐵律：並排的 ${name(a)} 上緣差 ${dt.toFixed(1)}px`);
      if (db > tol) say(`對齊鐵律：並排的 ${name(a)} 下緣差 ${db.toFixed(1)}px（一高一低）`); } }
  if (dump) return {issues, starts: [...per.entries()].map(([c, m]) => [name(c).slice(0, 24), [...new Set(m.L.map(x => x.x + " " + x.n))].sort((a, b) => parseFloat(a) - parseFloat(b))])};
  return issues;
}

/* 同一張清單卡片裡的列要一樣大（2026-12-04 使用者要求：「選項間距不同…明顯能看出大小不一樣」）：
   卡片（.group）裡每一列的上下內距、最矮高度、標題字、說明小字的大小都要一樣；差超過容差就列出來。
   列本身多一行字、多一排說明而變高是內容，不算；這裡擋的是同一張卡片混用不同元件、不同內距（以前哨站那列比旁邊高一截）。 */
function rowsame({tol}){
  const vis = e => e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden" && e.getBoundingClientRect().width > 0 && !e.closest(".gone,.under,[hidden]");
  const name = e => (e.className && typeof e.className === "string" && e.className.trim() ? "." + e.className.trim().split(/\s+/).slice(0, 2).join(".") : e.tagName.toLowerCase()) + (e.textContent.trim() ? "「" + e.textContent.trim().slice(0, 6) + "」" : "");
  const issues = [], seen = new Set(), say = t => { if (!seen.has(t)) { seen.add(t); issues.push(t); } };
  const px = v => parseFloat(v) || 0;
  for (const g of document.querySelectorAll("#app .group:not(.pane)")) {
    if (!vis(g) || g.closest(".form,.modal,.ovl,.lmenu")) continue;
    const rows = [...g.children].filter(r => vis(r) && getComputedStyle(r).position !== "absolute" && !r.matches(".col"));   // .li.col 是「小標題貼著下面一排選項」那種，本來就不是一般的列
    if (rows.length < 2) continue;
    const m = rows.map(r => { const c = getComputedStyle(r), lab = r.querySelector(":scope>.lab"), sm = lab && lab.querySelector(":scope>small");
      return {r, pt: px(c.paddingTop), pb: px(c.paddingBottom), mh: px(c.minHeight), fs: lab ? px(getComputedStyle(lab).fontSize) : null, ss: sm ? px(getComputedStyle(sm).fontSize) : null}; });
    const gn = g.dataset.key ? `卡片 ${g.dataset.key}` : "卡片";
    for (const [k, what] of [["pt", "上內距"], ["pb", "下內距"], ["mh", "最矮高度"], ["fs", "標題字"], ["ss", "說明小字"]]) {
      const got = m.filter(x => x[k] != null); if (got.length < 2) continue;
      const lo = got.reduce((a, b) => a[k] <= b[k] ? a : b), hi = got.reduce((a, b) => a[k] >= b[k] ? a : b);
      if (hi[k] - lo[k] > tol) say(`列不一樣大：${gn} 的${what} ${name(lo.r)} ${lo[k]}px、${name(hi.r)} ${hi[k]}px`);
    }
    const odd = rows.filter(r => !r.matches(".li"));   // 同一張卡片裡混了別的元件
    if (odd.length && odd.length < rows.length) say(`列不一樣大：${gn} 裡有不是共用列（.li）的 ${odd.slice(0, 3).map(name).join("、")}`);
  }
  return issues;
}

/* 手指點的範圍（2026-12-04 使用者同意：手機上能點的東西至少 44×44）：只在有觸控的寬度量。
   看得到、點得到的按鈕、連結、開關、有 data-go 的列；外框不夠大但用 ::before／::after 往外擴的也算數（量擴出去的範圍）。 */
function taps({min}){
  const R = e => e.getBoundingClientRect();
  const vis = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden" && R(e).width > 0 && +getComputedStyle(e).opacity > 0 && getComputedStyle(e).pointerEvents !== "none" && !e.closest(".gone,.under,[hidden],[inert]");
  const ext = e => { const r = R(e); let w = r.width, h = r.height;
    for (const ps of ["::before", "::after"]) { const c = getComputedStyle(e, ps); if (c.content === "none" || c.position !== "absolute") continue;
      const t = parseFloat(c.top), b = parseFloat(c.bottom), l = parseFloat(c.left), rr = parseFloat(c.right);
      if ([t, b, l, rr].every(Number.isFinite)) { w = Math.max(w, r.width - l - rr); h = Math.max(h, r.height - t - b); } }
    return {w, h}; };
  const name = e => (e.className && typeof e.className === "string" && e.className.trim() ? "." + e.className.trim().split(/\s+/).slice(0, 2).join(".") : e.tagName.toLowerCase()) + (e.textContent.trim() ? "「" + e.textContent.trim().slice(0, 6) + "」" : e.getAttribute("aria-label") ? "「" + e.getAttribute("aria-label").slice(0, 6) + "」" : "");
  const els = [...document.querySelectorAll("#app :is(button,a[href],[data-go],input:not([type=hidden]),select,label:has(input),[role=button],[role=tab])")]
    .filter(e => vis(e) && !e.disabled && !e.parentElement.closest("button,a[href],[data-go],label,[role=button]") && R(e).right > 0 && R(e).left < innerWidth);
  const bad = new Map();
  for (const e of els) { if (e.matches("input") && e.closest("label")) continue; const {w, h} = ext(e); if (w < min - .5 || h < min - .5) { const k = name(e); if (!bad.has(k)) bad.set(k, `${k} ${Math.round(w)}×${Math.round(h)}`); } }
  return [...bad.values()].map(x => `手指點的範圍不到 ${min}：${x}`);
}

/* 照步驟點過去：「?」開頭的，有那個東西才點（例如主機卡已經展開就不用再點） */
async function go(p, steps, mob){
  for (const s0 of steps) {
    const s = typeof s0 === "string" ? s0 : (mob ? s0.phone : s0.desk), opt = s.startsWith("?"), loc = p.locator(opt ? s.slice(1) : s).first();
    if (opt && !(await loc.count())) continue;
    await loc.click({timeout: 6000}); await p.waitForTimeout(700);
  }
}
const DLG = "#layer .veil:not(.closing) .dialog", BACK = "?.scr:not(.gone,.under) [data-navback]";

(async () => {
  const fx = await fixture(), res = [];
  const onlyP = process.env.PROFILES ? process.env.PROFILES.split(",") : null, onlyR = process.env.ONLY ? process.env.ONLY.split(",") : null;
  try {
    for (const prof of cfg.profiles) {
      if (onlyP && !onlyP.includes(prof.name)) continue;
      let br; try { br = await launch(prof.engine); } catch(e) { res.push({profile: prof.name, status: "blocked", issues: ["瀏覽器打不開：" + e.message.split("\n")[0]]}); continue; }
      for (const route of cfg.routes) {
        if (onlyR && !onlyR.includes(route.name)) continue;
        if (route.only && !route.only.some(x => prof.name.startsWith(x))) continue;
        const rec = {profile: prof.name, route: route.name, status: "blocked", issues: []};
        const mob = prof.width < 1024;   // 1024 以下是一層一層的手機排法（點的地方不一樣）
        const wide = !mob;   // 只有一套介面：1024 以上一律左邊側欄＋兩欄
        const ctx = await br.newContext({viewport: {width: prof.width, height: prof.height}, hasTouch: !!prof.touch, isMobile: !!prof.touch && mob && prof.engine === "chromium", colorScheme: prof.theme || "light"});
        await ctx.addInitScript(([tok, prefs]) => { if (sessionStorage.getItem("la")) return; sessionStorage.setItem("la", 1); localStorage.setItem("vps-sentinel-token", tok); localStorage.setItem("vps-prefs", JSON.stringify(prefs)); }, [TOKEN, {motion: false, ...prof.prefs}]);
        const p = await ctx.newPage(), errs = [];
        for (const [u, d] of Object.entries(route.stub || {})) await p.route("**" + u + "*", r => r.request().method() === "POST" ? r.fulfill({json: d}) : r.continue());
        p.on("pageerror", e => errs.push(e.message));
        p.on("console", m => { if (m.type() === "error" && !/flagcdn|open-meteo|ipinfo|favicon|Failed to load resource/.test(m.text())) errs.push(m.text()); });
        try {
          await p.goto(fx.url); await p.waitForSelector(".crow", {timeout: 20000}); await p.waitForTimeout(1200);
          const steps = (wide ? route.steps_wide : null) || route.steps || [];
          await go(p, steps, mob);
          const ready = (wide ? route.ready_wide : null) || route.ready;
          if (ready) await p.locator(ready).first().waitFor({state: "visible", timeout: 8000});
          await p.waitForTimeout(400);
          const shot = `${prof.name}-${route.name}.png`.replace(/[^\w.-]/g, "_");
          await p.screenshot({path: path.join(out, shot)});
          Object.assign(rec, await p.evaluate(measure, {groups: route.groups || [], rails: route.rails || [], tol}), {shot});
          if (prof.touch && TAP.on) rec.issues.push(...await p.evaluate(taps, {min: TAP.min_px}));
          rec.issues.push(...await p.evaluate(rowsame, {tol}));   // 同一張卡片的列一樣大：關不掉（tests/test_layout_baseline.py 會查）
          if (IRON.on) { const r = await p.evaluate(iron, {tol, near: IRON.near_px, vnear: IRON.v_near_px, dump: !!process.env.IRON_DUMP}); if (Array.isArray(r)) rec.issues.push(...r); else { rec.issues.push(...r.issues); rec.starts = r.starts; } }
          for (const [dn, st] of route.dialogs || []) {   // 一個一個打開視窗量，量完按 Esc 關掉；打不開也算沒過，其他的繼續量
            try {
              await go(p, [BACK, BACK, ...st], mob); await p.locator(DLG).last().waitFor({state: "visible", timeout: 6000});
              await p.waitForFunction(q => !/讀取中/.test([...document.querySelectorAll(q)].map(e => e.textContent).join("")), DLG, {timeout: 8000}); await p.waitForTimeout(300);
              await p.screenshot({path: path.join(out, `${prof.name}-${dn}.png`)});
              rec.issues.push(...(await p.evaluate(iron, {tol, near: IRON.near_px, vnear: IRON.v_near_px, root: DLG})).map(x => `視窗「${dn}」${x}`));
            } catch(e) { rec.issues.push(`視窗「${dn}」打不開，沒量到：${e.message.split("\n")[0]}`); }
            for (let i = 0; i < 4 && await p.locator(DLG).count(); i++) { await p.keyboard.press("Escape"); await p.waitForTimeout(300); }
          }
          rec.issues.push(...errs.map(e => "主控台：" + e));
          rec.status = rec.issues.length ? "要看" : "對齊";
        } catch(e) { rec.issues.push(e.message.split("\n")[0]); }
        res.push(rec); console.log(`${rec.status === "對齊" ? "✓" : rec.status === "要看" ? "!" : "✗"} ${prof.name} ${route.name}${rec.issues.length ? "：" + rec.issues.join("；") : ""}`);
        await ctx.close();
      }
      await br.close();
    }
  } finally { await fx.stop(); }
  fs.writeFileSync(path.join(out, "report.json"), JSON.stringify({note: "只量幾何位置；看起來好不好、觸控、無障礙、真機要另外驗證。截圖可能有私人資料，不要上傳。", results: res}, null, 1));
  const bad = res.filter(r => r.status !== "對齊");
  console.log(`\n${res.length - bad.length}／${res.length} 頁對齊；報告和截圖在 ${out}`);
  process.exit(bad.length ? 1 : 0);
})();
