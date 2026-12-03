#!/usr/bin/env node
/* 版面量測（開發用，要 Node＋Playwright；來自 Sentinel Layout Review v1.0 的 layout_audit.py，改成這個專案能直接跑的版本）
   做什麼：照 tools/layout_audit.json 打開每個平台（Android／電腦）、每一頁，量同一組列裡每個欄位（圖示、名字、狀態、箭頭…）
   相對於那一列的位置，差超過容差（預設 1 px）就列出來；也查整頁有沒有左右多出來、主控台有沒有錯誤，每一頁存一張截圖。
   只量幾何位置：看起來好不好、手指好不好點、真機的表現，還是要人看截圖、跑 ui_e2e.js、拿真的手機試。
   找不到的列、只有一筆的群組不算通過，會寫「沒量到」。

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
        const wide = !mob && prof.mode === "desktop";
        const ctx = await br.newContext({viewport: {width: prof.width, height: prof.height}, hasTouch: !!prof.touch, isMobile: !!prof.touch && mob && prof.engine === "chromium", colorScheme: prof.theme || "light"});
        await ctx.addInitScript(([tok, prefs, plat]) => { if (sessionStorage.getItem("la")) return; sessionStorage.setItem("la", 1); sessionStorage.setItem("vs-plat", plat); localStorage.setItem("vps-sentinel-token", tok); localStorage.setItem("vps-prefs", JSON.stringify(prefs)); }, [TOKEN, {motion: false, ...prof.prefs}, prof.mode || ""]);
        const p = await ctx.newPage(), errs = [];
        p.on("pageerror", e => errs.push(e.message));
        p.on("console", m => { if (m.type() === "error" && !/flagcdn|open-meteo|ipinfo|favicon|Failed to load resource/.test(m.text())) errs.push(m.text()); });
        try {
          await p.goto(fx.url); await p.waitForSelector(".crow", {timeout: 20000}); await p.waitForTimeout(1200);
          if (prof.mode && !(await p.evaluate(m => document.documentElement.dataset.plat === m, prof.mode))) throw new Error(`介面沒有換成 ${prof.mode}`);
          const steps = (wide ? route.steps_wide : null) || route.steps || [];
          for (const s0 of steps) {   // 「?」開頭的步驟：有那個東西才點（例如主機卡已經展開就不用再點）
            const s = typeof s0 === "string" ? s0 : (mob ? s0.phone : s0.desk), opt = s.startsWith("?"), loc = p.locator(opt ? s.slice(1) : s).first();
            if (opt && !(await loc.count())) continue;
            await loc.click({timeout: 6000}); await p.waitForTimeout(700);
          }
          const ready = (wide ? route.ready_wide : null) || route.ready;
          if (ready) await p.locator(ready).first().waitFor({state: "visible", timeout: 8000});
          await p.waitForTimeout(400);
          const shot = `${prof.name}-${route.name}.png`.replace(/[^\w.-]/g, "_");
          await p.screenshot({path: path.join(out, shot)});
          Object.assign(rec, await p.evaluate(measure, {groups: route.groups || [], rails: route.rails || [], tol}), {shot});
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
