#!/usr/bin/env node
/* 跨平台操作測試（開發用，主機上不用裝；要 Node＋Playwright）
   自己在暫存資料夾開三台測試主機：東京（主要）、首爾（名字很長）、大阪（故意連不上），不碰正式主機。
   只用真的操作（點、長按、滑、鍵盤、瀏覽器上一頁／下一頁、重新整理、改視窗大小），結果看畫面和送出去的請求，不改程式裡的變數。

   用法：node tools/ui_e2e.js
   可選：ENGINES=chromium,webkit,firefox  THEMES=light,dark  SIZES=phone,tab,desk（手機 390、平板 1180 手指、電腦 1440 滑鼠；只有一套介面，差別只在幾欄）
        ONLY=N01,S01（只跑這幾項；L01 是相簿看大圖、B01 是機場看板字有沒有切到、B02 是機場看板對齊和「接下來」）  SENTINEL_URL=已經在跑的測試哨兵（要配 SENTINEL_TOKEN；會跳過要改資料的 S01）
        PLAYWRIGHT_BROWSERS_PATH：WebKit、Firefox 裝在別的地方時指過去（Chromium 用預設的）
   注意：WebKit 不等於 iPhone Safari、Chromium 手機模擬不等於安卓實機；WebKit、Firefox 的手指滑動是在網頁裡送的模擬觸控事件，報告會寫出來。 */
const fs = require("fs"), os = require("os"), path = require("path"), net = require("net"), { spawn } = require("child_process");
const pw = require("playwright"), { launch } = require("./pw_launch");
const ROOT = path.dirname(__dirname);
const ENGINES = (process.env.ENGINES || "chromium,webkit").split(",");
const THEMES = (process.env.THEMES || "light,dark").split(","), SIZES = (process.env.SIZES || "phone,tab,desk").split(",");
const ONLY = process.env.ONLY ? new Set(process.env.ONLY.split(",")) : null;
const results = [];
let cur = "";
const ok = (id, name, cond, info = "") => { results.push({ctx: cur, id, name, pass: !!cond, info}); console.log(`  ${cond ? "✓" : "✗"} ${id} ${name}${!cond && info ? "：" + info : ""}`); };
const skip = (id, name, why) => { results.push({ctx: cur, id, name, pass: null, info: why}); console.log(`  – ${id} ${name}（沒跑：${why}）`); };
const want = id => !ONLY || ONLY.has(id);
const wait = ms => new Promise(r => setTimeout(r, ms));

/* ── 測試用主機 ── */
const TOKEN = process.env.SENTINEL_TOKEN || "e2e-token-123";
const freePort = () => new Promise(r => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => r(p)); }); });
/* 相簿用的照片：8×6 的小 JPEG（跟 tests/test_album.py 同一張），放 14 張；不用 ffmpeg、地名天氣地圖都指到連不上的地方 */
const ALBJPG = "/9j/4AAQSkZJRgABAgAAAQABAAD//gAQTGF2YzYwLjMxLjEwMgD/2wBDAAgQEBMQExYWFhYWFhoYGhsbGxoaGhobGxsdHR0iIiIdHR0bGx0dICAiIiUmJSMjIiMmJigoKDAwLi44ODpFRVP/xABMAAEBAAAAAAAAAAAAAAAAAAAABgEBAQAAAAAAAAAAAAAAAAAABQYQAQAAAAAAAAAAAAAAAAAAAAARAQAAAAAAAAAAAAAAAAAAAAD/wAARCAAGAAgDASIAAhEAAxEA/9oADAMBAAIRAxEAPwCdAVQB/9k=";
function albEnv(dir){
  const root = path.join(dir, "cloud"), d = path.join(root, "相簿"); fs.mkdirSync(d, {recursive: true});
  for (let i = 0; i < 14; i++) fs.writeFileSync(path.join(d, `IMG_${String(i).padStart(2, "0")}.jpg`), Buffer.from(ALBJPG, "base64"));
  const no = "http://127.0.0.1:9/none";
  return {SENTINEL_ALB_DIR: root, SENTINEL_ALB_FF: "none", SENTINEL_ALB_GEO: no, SENTINEL_ALB_WX: no, SENTINEL_ALB_WX2: no, SENTINEL_ALB_TILE: "http://127.0.0.1:9/{z}/{x}/{y}.png"};
}
async function fixture(){
  if (process.env.SENTINEL_URL) return {url: process.env.SENTINEL_URL, album: null, async stop(){}, own: false};
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "vs-e2e-")), pa = await freePort(), pb = await freePort(), dead = await freePort();
  const now = Math.floor(Date.now() / 1000);
  const evs = [["bad","磁碟用量超過 90%"],["ok","磁碟用量恢復正常"],["warn","有 3 個安全更新"],["info","SSH 登入：root 從 192.0.2.4"],["ok","哨兵更新到新版"],
    ["warn","記憶體用量偏高"],["ok","記憶體恢復正常"],["info","每日備份完成"],["bad","容器 n8n 停了"],["ok","容器 n8n 恢復"]];
  const ev = (n, off) => n.map(([k, t], i) => [now - off - i * 1700, k, t + (i >= 10 ? " " + i : "")]);
  const procs = [];
  for (const [name, port, peers, events] of [["首爾", pb, "", [...ev(evs.slice(0, 4), 300), ...ev(evs.slice(4, 7), 2 * 86400), ...ev(evs.slice(7), 3 * 86400)]],
      ["東京測試主機", pa, `首爾-名字特別長的一台測試主機=http://127.0.0.1:${pb},大阪=http://127.0.0.1:${dead}`, ev([...evs, ...evs, ...evs, ...evs], 60)]]) {
    const d = path.join(dir, String(port)); fs.mkdirSync(path.join(d, "data"), {recursive: true});
    fs.writeFileSync(path.join(d, "data", "state.json"), JSON.stringify({v: 1, events}));
    fs.writeFileSync(path.join(d, "test.conf"), `BIND=127.0.0.1\nPORT=${port}\nTOKEN=${TOKEN}\nNAME=${name}\nDATA_DIR=${d}/data\nTLS=off\n${peers ? "PEERS=" + peers + "\n" : ""}`);
    const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !k.startsWith("SENTINEL_")));
    procs.push(spawn("python3", [path.join(ROOT, "sentinel.py")], {cwd: d, env: {...env, SENTINEL_CONF: path.join(d, "test.conf"), SENTINEL_REBOOT_CMD: "true", ...(port === pa ? albEnv(dir) : {})}, stdio: "ignore"}));
  }
  const url = `http://127.0.0.1:${pa}/`;
  for (let i = 0; i < 80; i++) {
    try {
      const r = await fetch(url + "api/all", {headers: {"X-Token": TOKEN}});
      const rows = r.ok ? await r.json() : [];
      if (rows.length === 3 && rows.filter(s => s.online).length === 2) break;
    } catch(e) {}
    await wait(250);
  }
  let album = null;   // 東京那台做一本相簿（L01 用）
  try {
    const r = await fetch(url + "api/album", {method: "POST", headers: {"X-Token": TOKEN, "Content-Type": "application/json"}, body: JSON.stringify({action: "add", private: false, dir: "相簿", name: "測試相簿"})});
    const d = await r.json(), a = (d.list || []).find(x => x.id === d.id);
    if (a) album = `http://127.0.0.1:${pa}/a/${a.code}`;
  } catch(e) {}
  return {url, album, own: true, async stop(){
    await Promise.all(procs.map(p => new Promise(r => { if (p.exitCode != null) return r(); p.once("exit", r); p.kill(); setTimeout(r, 5000); })));
    try { fs.rmSync(dir, {recursive: true, force: true, maxRetries: 3}); } catch(e) {}
  }};
}

/* ── 打開一頁 ── */
const toList = async p => {   // 主機分頁（手機是主機卡；電腦右邊那欄一直是主機卡）
  await p.locator('[data-tab="home"]').first().click();
  await p.waitForSelector(".hcl .hrw", {timeout: 30000});
  await p.waitForTimeout(500);
};
const SIZEV = {phone: {width: 390, height: 844}, tab: {width: 1180, height: 820}, desk: {width: 1440, height: 900}};
async function open(br, engine, size, theme, url, extra0 = {}){
  const {list, ...extra} = extra0, phone = size === "phone";
  const opt = {viewport: SIZEV[size], hasTouch: size !== "desk", colorScheme: theme, reducedMotion: theme === "dark" ? "reduce" : "no-preference", ...extra};   // 深色那輪順便開「減少動態效果」
  if (phone && engine === "chromium") opt.isMobile = true;
  const ctx = await br.newContext(opt);
  await ctx.addInitScript(([tok, theme]) => { try {
    if (location.protocol === "about:" || sessionStorage.getItem("e2e")) return;
    sessionStorage.setItem("e2e", "1");
    localStorage.setItem("vps-sentinel-token", tok); localStorage.setItem("vps-sentinel-token-exp", String(Date.now() + 9e8));
    localStorage.setItem("vps-prefs", JSON.stringify({theme}));
  } catch(e) {} }, [TOKEN, theme]);
  const p = await ctx.newPage(), errs = [], reqs = [];
  p.on("pageerror", e => errs.push(e.message));
  p.on("console", m => { if (m.type() === "error" && !/flagcdn|open-meteo|ipinfo|favicon/.test(m.text())) errs.push(m.text()); });
  p.on("request", r => { if (r.method() === "POST") reqs.push({url: r.url(), body: r.postData() || ""}); });
  await p.goto("about:blank"); await p.goto(url);
  await p.waitForSelector(".ovc", {timeout: 30000}); await p.waitForTimeout(900);   // 首頁現在是總覽卡（沒有主機列）
  if (list) await toList(p);   // 要點主機卡的流程傳 {list:true}
  return {ctx, p, errs, reqs};
}
/* 畫面上看得到的：最上面那一層的標題（首頁是大字「哨站」）、有幾層、開著的選單和視窗；夠寬時 title 是右邊主機那欄、left 是中間那欄 */
const look = p => p.evaluate(() => {
  const t = sel => { const e = document.querySelector(sel); return e ? e.textContent.trim() : ""; };
  const ph = !!document.querySelector(".dash.m");
  const tt = scr => t(scr + " .tbar .tbt b") || t(scr + " .hhd .hbr b");
  return {
    phone: ph, url: location.href, hist: history.length,
    title: ph ? tt(".stage>.scr:not(.gone,.under)") : tt(".dcol>.scr:not(.gone)"),
    left: ph ? "" : tt(".pcol>.scr:not(.gone)"), side: !!document.querySelector(".sbar"),
    layers: document.querySelectorAll(".stage>.scr:not(.under)").length,
    tabs: !!document.querySelector(".tabbar"), dialogs: document.querySelectorAll("#layer .veil:not(.closing)").length,
    menus: [...document.querySelectorAll("body>.lmenu")].filter(m => m.style.pointerEvents !== "none").length,
    info: !!document.querySelector(".dcol>.scr:not(.gone)[data-key^='s:i:']"), hv: (document.querySelector("#app [data-hv].on") || {}).dataset?.hv || "",
    seg: (document.querySelector(".scr:not(.gone,.under) .mscroll[data-seg]") || {}).dataset?.seg || "",
  };
});
const settle = p => p.waitForTimeout(750);
/* 版面：最上面那一層的清單不能貼著標題列、兩塊清單之間要留空（看實際畫出來的位置，不看程式） */
const gaps = p => p.evaluate(() => {
  const scr = [...document.querySelectorAll(".stage>.scr:not(.gone,.under), .pcol>.scr:not(.gone)")].pop();
  const sc = scr && scr.querySelector(":scope>.rscroll"), hd = scr && scr.querySelector(":scope>.tbar"); if (!sc || !hd) return {ok: true, why: "沒有清單頁"};
  const kids = [...sc.children].filter(e => e.offsetHeight > 0), bad = [];
  const box = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e); return {top: r.top + parseFloat(cs.borderTopWidth), bot: r.bottom}; };
  if (kids[0] && kids[0].matches(".group") && box(kids[0]).top - hd.getBoundingClientRect().bottom < 8) bad.push("第一塊貼著標題列");
  kids.forEach((e, i) => { const n = kids[i + 1]; if (e.matches(".group") && n && n.matches(".group") && box(n).top - e.getBoundingClientRect().bottom < 8) bad.push("兩塊清單黏在一起"); });
  return {ok: !bad.length, why: bad.join("、")};
});
async function tap(p, sel, phone){ const el = p.locator(sel).first(); await el.waitFor({state: "visible", timeout: 8000}); if (phone) await el.tap(); else await el.click(); }
/* 真的觸控（Chromium 用 CDP 送，WebKit、Firefox 在網頁裡送模擬事件） */
async function touch(p, engine, pts, hold = 0){
  if (engine === "chromium") {
    const cdp = p._cdp || (p._cdp = await p.context().newCDPSession(p));
    const [x0, y0] = pts[0];
    await cdp.send("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [{x: x0, y: y0}]});
    if (hold) await wait(hold);
    for (const [x, y] of pts.slice(1)) { await cdp.send("Input.dispatchTouchEvent", {type: "touchMove", touchPoints: [{x, y}]}); await wait(25); }
    await cdp.send("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []});
    return "真的觸控（CDP）";
  }
  await p.evaluate(async ([pts, hold]) => {
    const el = document.elementFromPoint(pts[0][0], pts[0][1]) || document.body;
    const real = (() => { try { new Touch({identifier: 1, target: el, clientX: 0, clientY: 0}); return true; } catch(e) { return false; } })();   // Linux 的 WebKit 不給 new Touch：用一般事件帶上手指位置
    const mk = (x, y) => real ? new Touch({identifier: 1, target: el, clientX: x, clientY: y, pageX: x, pageY: y}) : {identifier: 1, target: el, clientX: x, clientY: y, pageX: x, pageY: y};
    const fire = (type, x, y) => {
      const t = type === "touchend" ? [] : [mk(x, y)], c = [mk(x, y)];
      if (real) return el.dispatchEvent(new TouchEvent(type, {bubbles: true, cancelable: true, touches: t, changedTouches: c}));
      const e = new Event(type, {bubbles: true, cancelable: true}); Object.defineProperty(e, "touches", {value: t}); Object.defineProperty(e, "changedTouches", {value: c});
      el.dispatchEvent(e);
    };
    fire("touchstart", ...pts[0]);
    if (hold) await new Promise(r => setTimeout(r, hold));
    for (const [x, y] of pts.slice(1)) { fire("touchmove", x, y); await new Promise(r => setTimeout(r, 25)); }
    const l = pts[pts.length - 1]; fire("touchend", l[0], l[1]);
  }, [pts, hold]);
  return "模擬觸控事件";
}
const swipe = (p, engine, dx) => touch(p, engine, [[60, 420], ...Array.from({length: 8}, (_, i) => [60 + dx * (i + 1) / 8, 420])]);
/* 主機卡（2026-12-03 方案一）：點那一列原地展開，主機不再推進一頁；主機資訊是卡裡的「主機資訊」鈕推進一層 */
const rowSel = name => `.scr:not(.gone,.under) .hbx>.hrw:has-text("${name}")`;
const cardSel = name => `.scr:not(.gone,.under) .hbx:has(>.hrw:has-text("${name}"))`;
const isOpen = (p, name) => p.locator(cardSel(name)).first().evaluate(e => e.classList.contains("open"));
async function expand(p, name, phone, on = true){ if ((await isOpen(p, name)) !== on) { await tap(p, rowSel(name), phone); await settle(p); } }
async function openInfo(p, name, phone){ await expand(p, name, phone); await tap(p, `${cardSel(name)} [data-go^="i:"]`, phone); await settle(p); }

/* ═════════ 手機寬度 ═════════ */
async function phoneFlow(o, engine, url){
  const {p} = o;
  const HOME = "哨站";
  let s = await look(p);
  ok("N04", "一開始在主機分頁、有三張主機卡、下面有分頁列", s.layers === 1 && s.title === HOME && s.tabs && await p.locator(".scr:not(.gone) .hcl>.hbx").count() === 3, JSON.stringify(s));
  if (want("N01")) {
    const h0 = await p.evaluate(() => history.length);
    await expand(p, "東京", true); s = await look(p);
    ok("N01", "點主機：原地展開、不推進一層、不多一筆紀錄", s.title === HOME && s.layers === 1 && await isOpen(p, "東京") && await p.locator(`${cardSel("東京")} .tiles`).count() === 1 && await p.evaluate(() => history.length) === h0, JSON.stringify(s));
    await openInfo(p, "東京", true); s = await look(p);
    ok("N01", "卡裡的「主機資訊」：推進一層", s.title === "主機資訊" && s.layers === 1, s.title);
    const frameHandle = await p.evaluateHandle(() => {
      const stage = document.querySelector(".stage");
      const before = stage.querySelector(":scope>.scr:not(.gone,.under)");
      const frame = {motion: !matchMedia("(prefers-reduced-motion: reduce)").matches};
      const observer = new MutationObserver(() => {
        const after = stage.querySelector(":scope>.scr:not(.gone,.under)");
        if (!after || before === after) return;
        observer.disconnect();
        frame.retained = before.isConnected;
        frame.playing = before.getAnimations().some(a => a.id === "ui" && a.playState === "running");
      });
      observer.observe(stage, {childList:true});
      return frame;
    });
    await tap(p, ".scr:not(.gone) [data-navback]", true); await settle(p); s = await look(p);
    const frame = await frameHandle.jsonValue(); await frameHandle.dispose();
    /* 2026-12-03 使用者同意拿掉換頁動畫：按返回鍵直接換，上一頁不能留著播動畫（只有手指往右滑回去才滑完） */
    ok("N01", "按返回鍵直接換回上一頁，不留著播動畫", frame.retained === false && !frame.playing, JSON.stringify(frame));
    ok("N01", "返回回到主機分頁、那台還展開著", s.title === HOME && s.layers === 1 && await isOpen(p, "東京"), JSON.stringify(s));
    await expand(p, "東京", true, false);
    ok("N01", "再點一次那一列：收起來", !(await isOpen(p, "東京")));
  }
  if (want("N02")) {
    await openInfo(p, "東京", true);
    await p.goBack(); await settle(p); s = await look(p); ok("N02", "瀏覽器上一頁：退回主機分頁", s.title === HOME, s.title);
    await p.goForward(); await settle(p); s = await look(p); ok("N02", "下一頁：回到主機資訊", s.title === "主機資訊", s.title);
    await p.reload(); await p.waitForSelector(".tbar"); await settle(p); s = await look(p);
    ok("N02", "重新整理還在主機資訊", s.title === "主機資訊", s.title);
    await p.goBack(); await settle(p); s = await look(p); ok("N02", "重新整理後上一頁照樣退一層、沒有幽靈頁", s.title === HOME && s.url.startsWith(url), JSON.stringify(s));
    await p.goBack(); await p.waitForTimeout(900);
    ok("N02", "主機分頁再上一頁可以正常離開網站", p.url() === "about:blank", p.url());
    await p.goForward(); await p.waitForSelector(".ovc", {timeout: 20000}); await settle(p);
  }
  if (want("N03")) {
    await expand(p, "東京", true);
    await tap(p, `${cardSel("東京")} [data-reboot]`, true); await p.waitForTimeout(500); s = await look(p);
    ok("N03", "卡裡的「重開機」：打開確認視窗", s.dialogs === 1, JSON.stringify(s));
    await p.goBack(); await p.waitForTimeout(600); s = await look(p);
    ok("N03", "上一頁先關對話框、還在主機分頁", s.dialogs === 0 && s.title === HOME && p.url().startsWith(url), JSON.stringify(s));
    // 很快連按：主機資訊裡開視窗、關、馬上返回
    await openInfo(p, "東京", true);
    await tap(p, ".scr:not(.gone) .qa[data-reboot]", true); await p.waitForTimeout(120);
    await tap(p, "#layer .veil [data-r='0']", true); await p.waitForTimeout(60);
    await tap(p, ".scr:not(.gone) [data-navback]", true); await settle(p); s = await look(p);
    ok("N03", "視窗剛關就按返回：直接回主機分頁、沒有殘留", s.title === HOME && s.dialogs === 0 && s.menus === 0 && s.layers === 1, JSON.stringify(s));
  }
  if (want("N07")) {
    await expand(p, "東京", true, false);
    const h0 = await p.evaluate(() => history.length), row = p.locator(rowSel("東京")).first();
    await row.tap(); await row.tap({force: true, timeout: 800}).catch(() => {}); await row.tap({force: true, timeout: 800}).catch(() => {});
    await settle(p); s = await look(p);
    ok("N07", "連點三下：還在主機分頁、只有一層、不多紀錄", s.title === HOME && s.layers === 1 && await p.evaluate(() => history.length) === h0, JSON.stringify(s));
    await openInfo(p, "東京", true);
    let how = await swipe(p, engine, 50); await settle(p); s = await look(p);
    ok("N07", `往右滑一點放手：留在原地（${how}）`, s.title === "主機資訊" && s.layers === 1, JSON.stringify(s));
    how = await swipe(p, engine, 280); await settle(p); s = await look(p);
    ok("N07", `往右滑超過三成：退一層（${how}）`, s.title === HOME && s.layers === 1, JSON.stringify(s));
    /* 慢慢拖一小段、放手前一甩（沒到三成）：要退（以前用整段平均速度算，常常不退，要再滑一次） */
    await openInfo(p, "東京", true);
    how = await touch(p, engine, [[60, 420], ...Array.from({length: 16}, (_, i) => [60 + 40 * (i + 1) / 16, 420]), [130, 420], [160, 420]]); await settle(p); s = await look(p);
    ok("N07", `慢慢拖再一甩：退一層（${how}）`, s.title === HOME && s.layers === 1, JSON.stringify(s));
    /* 拖過三成又往回拉才放手：留在原地 */
    await openInfo(p, "東京", true);
    how = await touch(p, engine, [[60, 420], ...Array.from({length: 8}, (_, i) => [60 + 200 * (i + 1) / 8, 420]), [230, 420], [200, 420]]); await settle(p); s = await look(p);
    ok("N07", `拖過三成又往回拉：留在原地（${how}）`, s.title === "主機資訊" && s.layers === 1, JSON.stringify(s));
    await tap(p, ".scr:not(.gone) [data-navback]", true); await settle(p);
    const bx = await p.locator(rowSel("東京")).first().boundingBox();
    how = await touch(p, engine, [[bx.x + 60, bx.y + 24]], 700); await settle(p); s = await look(p);
    ok("N07", `長按 0.7 秒（沒有長按選單）：沒有推進、沒有殘留（${how}）`, s.layers === 1 && s.menus === 0 && s.dialogs === 0 && s.title === HOME, JSON.stringify(s));
  }
  if (want("N05")) {   // 轉橫再轉回來：還在同一頁
    await openInfo(p, "東京", true);
    await p.setViewportSize({width: 844, height: 390}); await p.waitForTimeout(700); s = await look(p);
    ok("N05", "轉成橫的：還在主機資訊", s.title === "主機資訊" && s.layers === 1, JSON.stringify(s));
    await p.setViewportSize({width: 390, height: 844}); await p.waitForTimeout(700); s = await look(p);
    ok("N05", "轉回直的：還在主機資訊", s.title === "主機資訊" && s.layers === 1, JSON.stringify(s));
    await tap(p, ".scr:not(.gone) [data-navback]", true); await settle(p);
  }
  if (want("U01")) {
    await expand(p, "東京", true);
    ok("U01", "展開的主機卡沒有重複的紀錄", await p.locator(`${cardSel("東京")} .tl`).count() === 0);
    const sc = p.locator(".scr:not(.gone) .lscroll");
    const ov = await sc.evaluate(e => { e.scrollLeft = 60; return {w: e.scrollWidth - e.clientWidth, x: e.scrollLeft}; });
    ok("U01", "主機分頁不能左右捲", ov.w <= 0 && ov.x === 0, JSON.stringify(ov));
    const how = await touch(p, engine, [[300, 500], ...Array.from({length: 6}, (_, i) => [300 - 30 * (i + 1), 502])]); await settle(p);
    const x2 = await sc.evaluate(e => e.scrollLeft); s = await look(p);
    ok("U01", `手指往左滑：畫面不會跟著左右跑（${how}）`, x2 === 0 && s.title === HOME, `${x2} ${s.title}`);
    await openInfo(p, "東京", true);
    await tap(p, ".scr:not(.gone) .qa[data-logall]", true); await settle(p); s = await look(p);
    ok("U01", "主機資訊「紀錄」：到紀錄、只看這台", await p.locator(".scr:not(.gone) .fchipbar").isVisible() && await p.locator(".scr:not(.gone) .tl .ev").count() > 6, s.title);
    await tap(p, ".scr:not(.gone) [data-logclear]", true); await settle(p);
    for (let i = 0; i < 3 && (await look(p)).title !== HOME; i++) { await p.goBack(); await settle(p); }
    ok("U01", "上一頁回到主機分頁", (await look(p)).title === HOME);
  }
  if (want("N06")) {
    const h0 = (await look(p)).hist;
    await tap(p, '[data-tab="all"]', true); await settle(p);
    await tap(p, '[data-tab="set"]', true); await settle(p); s = await look(p);
    ok("N06", "換到設定分頁、最多多一筆紀錄", s.title === "設定" && s.hist <= h0 + 1, `${s.title} ${h0}→${s.hist}`);
    await p.goBack(); await settle(p); s = await look(p);
    ok("N06", "別的分頁按返回：回主機分頁、沒離開網站", s.title === HOME && p.url().startsWith(url), JSON.stringify(s));
    await tap(p, '[data-tab="all"]', true); await settle(p);
    await p.locator(".scr:not(.gone) .mscroll").evaluate(e => e.scrollTo(0, 0)); await p.waitForTimeout(200);
    ok("N06", "紀錄是最新的在最下面：捲上去後右下角出現「↓」", await p.locator(".scr:not(.gone).tlup .tldn").count() === 1);
    await tap(p, '[data-tab="all"]', true); await p.waitForTimeout(900);
    const y = await p.locator(".scr:not(.gone) .mscroll").evaluate(e => e.scrollHeight - e.scrollTop - e.clientHeight);
    ok("N06", "再點同一個分頁：回到最新（最下面）", y < 5, String(y));
    await tap(p, '[data-tab="home"]', true); await settle(p);
  }
  if (want("U02")) {
    await expand(p, "東京", true, false);
    await tap(p, '[data-tab="all"]', true); await settle(p);
    await tap(p, '.scr:not(.gone) .fchipbar [data-logf="bad"]', true); await settle(p);   // 種類用上面一排切換鈕（右上角的系統選擇器只挑哪一台）
    ok("U02", "紀錄篩選：點「有狀況」", await p.locator('.scr:not(.gone) .fchipbar [data-logf="bad"].on').count() === 1);
    const ev = p.locator('.scr:not(.gone) .ev.eb.go[data-go="h:@self"]').first();
    await ev.scrollIntoViewIfNeeded(); await ev.tap(); await settle(p); s = await look(p);
    const vis = await p.locator(cardSel("東京")).first().evaluate(e => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.top < innerHeight - 80; });
    ok("U02", "點一則紀錄：到主機分頁、那台展開、捲到看得到", s.title === HOME && await isOpen(p, "東京") && vis, JSON.stringify(s));
    await tap(p, '[data-tab="all"]', true); await settle(p); s = await look(p);
    ok("U02", "回到紀錄：篩選還在", s.title === "紀錄" && await p.locator('.scr:not(.gone) .fchipbar [data-logf="bad"].on').count() === 1, s.title);
    await tap(p, '.scr:not(.gone) .fchipbar [data-logf=""]', true); await settle(p);   // 種類的篩選改成上面一排切換鈕：點「全部」就回到沒篩選
    ok("U02", "點「全部」：回到沒篩選", await p.locator('.scr:not(.gone) .fchipbar [data-logf=""].on').count() === 1);
    await tap(p, '[data-tab="home"]', true); await settle(p);
  }
  if (want("U03")) {
    await tap(p, '[data-tab="home"]', true); await settle(p);   // 前面的項目可能停在別的分頁：U03 從主機分頁開始
    const lab = await p.evaluate(() => { const b = document.querySelector('.tabbar [data-tab="home"]'); return b ? b.getAttribute("aria-label") : ""; });
    ok("U03", "分頁列四個：主機、工具、紀錄、設定", (await p.locator(".tabbar .tbi .tbn").allTextContents()).join() === "主機,工具,紀錄,設定");
    ok("U03", "分頁列的數字寫清楚是幾台主機", /台主機/.test(lab || ""), lab);
    const hl = await p.locator(".ovs").first().textContent();
    ok("U03", "連線摘要：只講連線（1 台連不上、2／3 在線），點了到那台", /1 台連不上/.test(hl) && /2／3/.test(hl) && await p.locator(".ovs[data-go]").count() === 1, hl);
    ok("U03", "Telegram 還沒設定是一條提醒，不是一台主機", await p.locator(".lban[data-tg]").count() === 1 && await p.locator(".crow[data-tg]").count() === 0);
    ok("U03", "主機分頁沒有工具", await p.locator(".scr:not(.gone) .tbx").count() === 0);
    const rows = await p.evaluate(() => [...document.querySelectorAll(".scr:not(.gone) .hbx>.hrw")].map(r => ({n: r.querySelector("b").textContent, badge: (r.querySelector(".cbg") || {}).textContent || "", off: !!r.querySelector(".cbg.bad svg"),
      bars: [...r.querySelectorAll(".mb .num")].map(x => x.textContent)})));
    const osaka = rows.find(r => r.n === "大阪"), tokyo = rows.find(r => r.n === "東京測試主機");
    ok("U03", "全部主機三台", rows.length === 3, JSON.stringify(rows.map(r => r.n)));
    ok("U03", "連不上的主機：標成連不上（不是數字）、三條都是「—」", osaka && osaka.off && osaka.bars.join() === "—,—,—", JSON.stringify(rows));
    ok("U03", "在線的主機：處理器、記憶體、磁碟三條是真的數字", tokyo && tokyo.bars.length === 3 && tokyo.bars.every(x => /^\d+%$/.test(x)), JSON.stringify(tokyo));
    await tap(p, '[data-tab="tools"]', true); await settle(p); s = await look(p);
    const once = sel => p.locator(`.scr:not(.gone) .tbx${sel}`).count();
    ok("U03", "工具分頁：每日備份、加密筆記、機場起降各出現一次、沒有主機", s.title === "工具" && await once("[data-bk]") === 1 && await once("[data-fly]") === 1 && await once("[data-notes]") === 1 && await p.locator(".scr:not(.gone) .hrw").count() === 0, JSON.stringify(s));
    const chips = await p.locator(".scr:not(.gone) [data-toolh]").allTextContents();
    ok("U03", "工具分頁上面可以選哪一台（每台一顆）", chips.length === 3, chips.join());
    await tap(p, '.scr:not(.gone) [data-toolh]:has-text("首爾")', true); await settle(p);
    ok("U03", "選另一台：換成那台的工具（每日備份是那台的）", await p.locator('.scr:not(.gone) [data-toolh].on:has-text("首爾")').count() === 1 && await p.locator('.scr:not(.gone) [data-bk]:not([data-bk=""])').count() === 1);
    await tap(p, '.scr:not(.gone) [data-toolh]:has-text("東京")', true); await settle(p);
    await tap(p, '[data-tab="home"]', true); await settle(p);
    await openInfo(p, "東京", true);
    ok("U03", "主機資訊裡不再列工具（工具都在工具分頁）", await p.locator(".scr:not(.gone) .host-info :is([data-bk],[data-dl],[data-notes],[data-album],[data-ab])").count() === 0);
    await tap(p, ".scr:not(.gone) [data-navback]", true); await settle(p);
    await tap(p, '[data-tab="home"]', true); await settle(p);
  }
  if (want("P01")) {   // 工具分頁：兩欄大方塊，直接看到在運作的內容；沒有常用工具（2026-12-04 使用者說工具還沒多到要挑）
    await tap(p, '[data-tab="tools"]', true); await settle(p);
    const g = await p.evaluate(() => { const t = [...document.querySelectorAll(".scr:not(.gone) .tgrid>.tbx")], r = t.map(x => x.getBoundingClientRect());
      return {n: t.length, cols: new Set(r.map(x => Math.round(x.left))).size, pin: document.querySelectorAll(".scr:not(.gone) :is([data-pinedit],.qgrid)").length,
        dots: document.querySelectorAll(".scr:not(.gone) .tbx[data-bk] .bkdots>i").length, st: (document.querySelector(".scr:not(.gone) .tbx[data-bk] .bkbdg") || {}).className || "",
        desc: (document.querySelector(".scr:not(.gone) .tbx[data-bk] .bkst") || {}).textContent || ""}; });
    ok("P01", "工具是兩欄大方塊、沒有常用工具", g.n >= 3 && g.cols === 2 && g.pin === 0, JSON.stringify(g));
    ok("P01", "每日備份的方塊：現況已讀到、最近 7 天、沒事不放綠色膠囊（2026-12-04：膠囊只放要注意或進行中的）", g.dots === 7 && g.desc !== "" && !/讀取中/.test(g.desc) && !/\bok\b/.test(g.st), JSON.stringify(g));
    await tap(p, '[data-tab="home"]', true); await settle(p);
  }
  if (want("U04")) {
    await tap(p, '[data-tab="set"]', true);
    await settle(p);
    const cats = await p.locator(".scr:not(.gone) [data-go^='set:']").count();
    ok("U04", "設定首頁是分類", cats >= 3, String(cats));
    for (const [k, sel, nm] of [["int", "[data-tg]", "Telegram"], ["sec", "[data-pin]", "PIN 碼"], ["look", '[data-pref="theme"]', "主題"]]) {
      await tap(p, `.scr:not(.gone) [data-go="set:${k}"]`, true); await settle(p);
      ok("U04", `設定「${k}」裡找得到${nm}`, await p.locator(`.scr:not(.gone) ${sel}`).count() > 0);
      const g = await gaps(p); ok("U04", `設定「${k}」清單沒有貼著標題列、沒有黏在一起`, g.ok, g.why);
      if (k !== "look") { await tap(p, ".scr:not(.gone) [data-navback]", true); await settle(p); }
    }
    await p.goBack(); await settle(p); s = await look(p);
    ok("U04", "上一頁從外觀回到設定首頁", s.title === "設定", s.title);
    await tap(p, '[data-tab="home"]', true); await settle(p);
    s = await look(p); ok("U04", "回到主機分頁", s.title === HOME, s.title);
  }
  if (want("U07")) await barFlow(p);
  if (want("U05")) await narrowFlow(p, url);
}
/* 手機瀏覽器最上面那條的顏色（theme-color）要跟這一頁最上面同色，交界才看不出來：真的拍畫面最上面那一點來比 */
async function barDiff(p){
  const b = (await p.screenshot({clip: {x: 3, y: 1, width: 1, height: 1}})).toString("base64");
  return p.evaluate(async b => { const i = new Image(); i.src = "data:image/png;base64," + b; await i.decode(); const c = document.createElement("canvas").getContext("2d"), rd = () => [...c.getImageData(0, 0, 1, 1).data].slice(0, 3);
    c.drawImage(i, 0, 0, 1, 1); const pic = rd(); c.fillStyle = document.querySelector('meta[name="theme-color"]').content; c.fillRect(0, 0, 1, 1); const bar = rd(); const d = Math.max(...pic.map((v, k) => Math.abs(v - bar[k]))); return d > 3 ? `差 ${d}（畫面 ${pic}、瀏覽器列 ${bar}）` : ""; }, b);
}
async function barFlow(p){
  const bad = [], go = async (nm, sel) => { if (sel) { await tap(p, sel, true); await settle(p); } const r = await barDiff(p); if (r) bad.push(`${nm} ${r}`); };
  await go("主機", '[data-tab="home"]'); await go("工具", '[data-tab="tools"]'); await go("紀錄", '[data-tab="all"]'); await go("設定", '[data-tab="set"]'); await go("外觀", '.scr:not(.gone) [data-go="set:look"]');
  await tap(p, ".scr:not(.gone) [data-navback]", true); await settle(p); await go("回到主機", '[data-tab="home"]');
  ok("U07", "瀏覽器最上面那條跟每一頁最上面同一個顏色（看不出接縫）", !bad.length, bad.join("、"));
}
/* 窄手機（360 寬，最常見的安卓寬度）的小地方：都量看得到的字和框，不看程式 */
async function narrowFlow(p, url){
  await p.setViewportSize({width: 360, height: 740});
  const H = {360: [], 390: []}, out = [];
  for (const kb of [9.4, 132, 999, 1023]) {   // 網速換幾種位數（改主機回的資料，不改網頁）；流量、30 天可用率補成跟用了一陣子的主機一樣，三格都有
    await p.route("**/api/all*", async r => { const x = await r.fetch(), d = await x.json(); let k = 1; for (const h of d) if (h.online && h.net) { h.net.rx = h.net.tx = k ? kb * 1024 : 0; h.up30 = Array(30).fill(99.29); if (h.traffic) { h.traffic.used = k ? 551 * 2 ** 30 : 0; h.traffic.projected = k ? 713 * 2 ** 30 : 0; } k = 0; } await r.fulfill({response: x, json: d}); });
    await p.goto(url); await p.waitForSelector(".ovkk"); await p.waitForTimeout(700);
    for (const w of [390, 360]) { await p.setViewportSize({width: w, height: 740}); await p.waitForTimeout(150); const m = await p.evaluate(() => { const o = [], b = [...document.querySelectorAll(".ovkk>div")]; b.forEach(d => { const q = d.getBoundingClientRect(); d.querySelectorAll("b,em").forEach(e => { const g = document.createRange(); g.selectNodeContents(e); const r = g.getBoundingClientRect(); if (r.right > q.right - 8) o.push(`${e.textContent} 離邊 ${(q.right - r.right).toFixed(0)}`); }); });
      return {n: b.length, h: Math.max(...b.map(d => d.offsetHeight)), t: b[0].textContent, o}; });
    H[w].push(m.n === 3 ? m.h : -1); out.push(...m.o); }
    await p.unroute("**/api/all*");
  }
  ok("U05", "總覽三格：網速幾位數都離格子邊 8px 以上", !out.length, out.join("、"));
  ok("U05", "總覽三格：網速變了高度不變（每 5 秒更新不會忽高忽低）", Object.values(H).every(h => h[0] > 0 && new Set(h).size === 1), JSON.stringify(H));
  await tap(p, '[data-tab="all"]', true); await settle(p);
  const d = await p.evaluate(async () => { const sc = [...document.querySelectorAll(".mscroll.tlb")].find(e => e.offsetWidth); let hit = 0, top = 0;
    for (let y = sc.scrollHeight; y >= 0; y -= 30) { sc.scrollTop = y; await new Promise(requestAnimationFrame); const H = sc.getBoundingClientRect(), R = [...sc.querySelectorAll(".svc.day>span")].map(e => e.getBoundingClientRect()).filter(q => q.bottom > H.top && q.top < H.bottom).sort((a, b) => a.top - b.top);
      if (R[0] && R[0].top < H.top + 40) top++; for (let i = 1; i < R.length; i++) if (R[i - 1].bottom - R[i].top > 1) hit++; }
    return {n: sc.querySelectorAll(".svc.day").length, top, hit}; });
  ok("U05", "紀錄：好幾天的日期黏在上面時不會疊在一起", d.n >= 3 && d.top > 3 && !d.hit, JSON.stringify(d));
  const dlg = () => p.locator("#layer .veil:not(.closing) .dialog").last();
  await tap(p, '[data-tab="set"]', true); await settle(p); await tap(p, '.scr:not(.gone) [data-go="set:sec"]', true); await settle(p); await tap(p, ".scr:not(.gone) [data-pin]", true); await p.waitForTimeout(900);
  const lined = l => l.evaluate(e => { const g = document.createRange(); g.selectNodeContents(e.querySelector("h3")); return g.getBoundingClientRect().left - e.querySelector(".ico.big").getBoundingClientRect().left; });   // 標題的字離圖示左邊多遠
  const c = await lined(dlg()); ok("U05", "設定 PIN 碼的視窗：圖示和標題對在同一條線", Math.abs(c) <= 1, c.toFixed(1) + " px");
  { const cx = await p.context().browser().newContext({viewport: {width: 360, height: 740}, hasTouch: true}), q = await cx.newPage();   // 沒登入的手機：主機說有設 PIN 碼
    await q.route("**/api/passkey-login", r => r.fulfill({json: {ok: true, pin: true}})); await q.goto(url); await tap(q, "[data-pinlogin]", true); await q.waitForSelector("#layer .ppkeys"); await q.waitForTimeout(500);
    const k = await lined(q.locator("#layer .veil:not(.closing) .dialog").last()); ok("U05", "登入的 PIN 碼視窗：圖示和標題對在同一條線", Math.abs(k) <= 1, k.toFixed(1) + " px"); await cx.close(); }
  await p.keyboard.press("Escape"); await settle(p); await tap(p, ".scr:not(.gone) [data-navback]", true); await settle(p);
  await tap(p, '[data-tab="tools"]', true); await settle(p); await tap(p, ".scr:not(.gone) .tbx[data-bk]", true); await p.waitForSelector("#layer .bkday", {timeout: 8000}); await p.waitForTimeout(400);
  const b = await dlg().evaluate(e => [...e.querySelectorAll(".bkday")].map(x => { const g = document.createRange(); g.selectNodeContents(x.querySelector("small")); const r = g.getBoundingClientRect(), q = x.getBoundingClientRect(); return Math.min(r.left - q.left, q.right - r.right); }));
  ok("U05", "每日備份：七天的日期都在自己的格子裡", b.length === 7 && Math.min(...b) >= 3, b.map(v => v.toFixed(1)).join());
  await p.keyboard.press("Escape"); await settle(p); await tap(p, '[data-tab="home"]', true); await settle(p); await expand(p, "東京", true); await tap(p, `${cardSel("東京")} [data-traffic]`, true); await p.waitForTimeout(700);
  const w = await dlg().evaluate(e => [...e.querySelectorAll(".seg button")].map(x => { const t = x.firstChild, L = []; for (let i = 0; i < t.length; i++) { const g = document.createRange(); g.setStart(t, i); g.setEnd(t, i + 1); const y = g.getBoundingClientRect().top; const k = L.find(z => Math.abs(z[0] - y) < 6); if (k) k[1] += t.data[i]; else L.push([y, t.data[i]]); } return L.map(z => z[1]).join("／"); }));
  ok("U05", "流量設定：按鈕的字換行時不會剩一個字", w.length === 4 && w.every(x => !x.includes("／") || x.split("／").every(y => y.length > 1)), w.join("、"));
  await p.keyboard.press("Escape"); await settle(p); await p.setViewportSize(SIZEV.tab); await settle(p); await tap(p, '[data-tab="tools"]', true); await settle(p);   // 平板的左欄跟手機一樣窄
  const t = await p.evaluate(() => { const f = [...document.querySelectorAll(".tbx[data-bk] .tfoot")].find(e => e.offsetWidth), d = f.querySelector(".bkdots").getBoundingClientRect(), h = f.querySelector(".thint"), r = h.getBoundingClientRect(); return {w: f.offsetWidth, show: !!h.offsetWidth, dy: Math.abs((r.top + r.bottom - d.top - d.bottom) / 2)}; });
  ok("U05", "平板左欄的每日備份：「最近 7 天」跟七個點同一行，放不下就不放", !t.show || t.dy <= 2, JSON.stringify(t));
  await p.setViewportSize(SIZEV.phone); await settle(p);
}

/* ═════════ 電腦寬度：中間那欄是分頁（主機分頁是總覽卡、近期紀錄、近 30 天上線），右邊那欄是主機卡（三台以內全部展開），主機資訊推進右邊 ═════════ */
async function deskFlow(o, engine, size, url){
  const {p} = o;
  const HOSTS = "主機";
  let s = await look(p);
  ok("N04", "夠寬：中間主機分頁、右邊主機卡", s.left === "哨站" && s.title === HOSTS, JSON.stringify(s));
  await p.waitForFunction(() => document.querySelectorAll(".dcol .hbx").length === 3, undefined, {timeout: 15000}).catch(() => {});
  const opened = await p.locator(".dcol .hbx.open").count();
  ok("D01", "三台以內：右邊的主機卡一開始全部展開", opened === 3, String(opened));
  await p.waitForFunction(() => document.querySelectorAll(".pcol .desk-recent .desk-event").length === 5, undefined, {timeout: 15000}).catch(() => {});
  const headers = () => p.evaluate(() => {   // 左欄、右欄的標題列要像同一條：上下緣、底色、字級都一樣，中間的直線從最上面畫到最下面，下面第一張卡片同一個高度開始
    const on = sel => [...document.querySelectorAll(sel)].find(e => e.offsetWidth && !e.closest(".gone,.under")), R = e => e.getBoundingClientRect(), near = (a, b) => Math.abs(a - b) <= 1;
    const l = on(".pcol .tbar"), r = on(".dcol .tbar"), lb = l.querySelector(".tbt>b"), rb = r.querySelector(".tbt>b"), lc = on(".pcol .scr:not(.gone)>:last-child").firstElementChild, rc = on(".dcol .hbx"), css = e => getComputedStyle(e);
    const bad = [];
    if (!near(R(l).top, R(r).top) || !near(R(l).bottom, R(r).bottom)) bad.push("標題列高低");
    if (css(l).backgroundColor !== css(r).backgroundColor || /, ?0\)$|transparent/.test(css(l).backgroundColor)) bad.push("標題列底色");
    if (!near(R(l).right, R(r).left)) bad.push("兩條標題列中間有縫");
    if (css(lb).fontSize !== css(rb).fontSize || css(lb).fontWeight !== css(rb).fontWeight) bad.push("標題的字");
    if (!near(R(on(".pcol")).top, 0) || !near(R(on(".pcol")).bottom, innerHeight)) bad.push("直線沒有畫到底");
    if (rc && !near(R(lc).top, R(rc).top)) bad.push(`第一張卡片高低 ${R(lc).top}、${R(rc).top}`);
    if (R(on(".sbar")).width >= 90) bad.push("側欄太寬");
    return bad;
  });
  const seams = await headers(), aligned = !seams.length;
  const uptime = await p.locator(".pcol .desk-up").evaluateAll(rows => rows.length === 3 && rows.every(row => row.querySelectorAll(".desk-up-days i").length === 30));
  const recent = await p.locator(".pcol .desk-recent .desk-event").count();
  ok("D01", "圖示側欄四個（主機、工具、紀錄、設定）、標題列對齊、中間有近期紀錄和每台 30 天上線", s.side && !s.tabs && (await p.locator(".sbar .sbl .sbi>span").allTextContents()).join() === "主機,工具,紀錄,設定"
    && uptime && aligned && recent === 5, JSON.stringify({...s, uptime, seams, recent}));
  if (want("N01")) {
    const k0 = await p.evaluate(() => history.state.k);
    await expand(p, "東京", false, false); await expand(p, "東京", false, true);
    ok("N01", "收起、展開：原地換、不增加導覽層級", await isOpen(p, "東京") && await p.evaluate(() => history.state.k) === k0);
    await p.locator(`${cardSel("大阪")} [data-go^='i:']`).first().click(); await settle(p); s = await look(p);
    ok("N01", "卡裡的「主機資訊」：右邊推進那台的資訊", s.info && s.title === "主機資訊" && await p.locator(".dcol .prof .pn").innerText() === "大阪", JSON.stringify(s));
    await p.keyboard.press("Escape"); await settle(p); s = await look(p);
    ok("A01", "Esc 退回主機卡", !s.info && s.title === HOSTS, JSON.stringify(s));
    await p.goForward(); await settle(p); s = await look(p);
    ok("N01", "瀏覽器下一頁還原主機資訊", s.info && await p.locator(".dcol .prof .pn").innerText() === "大阪", JSON.stringify(s));
    await p.locator(".dcol .scr:not(.gone) [data-navback]").click(); await settle(p); s = await look(p);
    ok("N01", "主機資訊的返回：回到主機卡、中間不動", !s.info && s.title === HOSTS && s.left === "哨站", JSON.stringify(s));
  }
  if (want("U01")) {
    const ov = await p.locator(".dcol .mscroll").evaluate(e => e.scrollWidth - e.clientWidth);
    ok("U01", "電腦：主機卡那欄不能左右捲", ov <= 0, String(ov));
    await openInfo(p, "東京", false);
    await p.click(".dcol .qa[data-logall]"); await settle(p); s = await look(p);
    ok("U01", "主機資訊「紀錄」：中間換成紀錄、只看這台", s.left === "紀錄" && await p.locator(".pcol .fchipbar").isVisible() && await p.locator(".pcol .tl .ev").count() > 6, JSON.stringify(s));
    await p.locator(".pcol [data-logclear]").click(); await settle(p);
    await p.click('[data-tab="home"]'); await settle(p);
    await p.keyboard.press("Escape"); await settle(p);
  }
  if (want("N02") || want("A01")) {
    await p.click('[data-tab="set"]'); await settle(p); s = await look(p);
    ok("N02", "中間換成設定、右邊還是主機卡", s.left === "設定" && s.title === HOSTS, JSON.stringify(s));
    await p.click('.pcol [data-go="set:look"]'); await settle(p); s = await look(p);
    ok("N02", "設定裡點分類：中間推進去", s.left === "外觀", s.left);
    await p.goBack(); await settle(p); s = await look(p);
    ok("N02", "上一頁回設定首頁", s.left === "設定", s.left);
    await p.goForward(); await settle(p); s = await look(p);
    ok("N02", "下一頁又到外觀", s.left === "外觀", s.left);
    await openInfo(p, "東京", false); s = await look(p);
    ok("N02", "外觀開著時右邊推進主機資訊：兩欄各自一層", s.info && s.left === "外觀", JSON.stringify(s));
    await p.click(".pcol [data-navback]"); await settle(p); s = await look(p);
    ok("N02", "中間的返回只退中間、右邊主機資訊還在", s.left === "設定" && s.info, JSON.stringify(s));
    await p.click(".dcol [data-navback]"); await settle(p); s = await look(p);
    ok("N02", "右邊的返回只退右邊", s.left === "設定" && !s.info && s.title === HOSTS, JSON.stringify(s));
    await p.click('.pcol [data-go="set:look"]'); await settle(p);
    await p.keyboard.press("Escape"); await settle(p); s = await look(p);
    ok("A01", "Esc 退一層（外觀 → 設定）", s.left === "設定", s.left);
    await p.click('[data-tab="home"]'); await settle(p); s = await look(p);
    ok("N02", "回到主機分頁", s.left === "哨站" && s.title === HOSTS, JSON.stringify(s));
  }
  if (want("D01")) {   // 縮窄視窗後仍是圖示側欄
    await p.setViewportSize({width: 1100, height: 900}); await settle(p);
    const lab = await p.locator(".sbar .sbi[data-tab='home'] span").isVisible();
    const w = await p.locator(".sbar").evaluate(e => e.offsetWidth);
    ok("D01", "1100 寬：側欄只剩圖示（滑鼠指著有名字）", !lab && w < 100 && await p.locator(".sbar .sbi[data-tab='home'][title='主機']").count() === 1, String(w));
    await p.setViewportSize({width: 1440, height: 900}); await settle(p);
  }
  if (want("D02")) {
    const beside = async (a, b) => {
      const [left, right] = await Promise.all([p.locator(a).boundingBox(), p.locator(b).boundingBox()]);
      return !!left && !!right && Math.abs(left.y - right.y) <= 1 && right.x >= left.x + left.width;
    };
    const noOverflow = () => p.locator(".dcol .scr:not(.gone)>.mscroll").evaluate(e => e.scrollWidth <= e.clientWidth + 1);
    await expand(p, "東京", false);
    const cp = `${cardSel("東京")} [data-key="cp"]`, np = `${cardSel("東京")} [data-key="np"]`;
    await p.setViewportSize({width: 2240, height: 1000}); await settle(p);
    ok("D02", "寬右欄：兩張主要圖表並排", await beside(cp, np) && await noOverflow());
    const fill = () => p.evaluate(() => { const d = document.querySelector(".dcol").getBoundingClientRect(), c = [...document.querySelectorAll(".dcol .hbx")].find(e => e.offsetWidth).getBoundingClientRect(); return [c.left - d.left, d.right - c.right, c.width].map(Math.round); });
    for (const w of [1366, 1440, 1680]) {   // 常見的筆電、螢幕：圖表並排，卡片左右都離邊 16，右邊不空一條
      await p.setViewportSize({width: w, height: 900}); await settle(p); const f = await fill();
      ok("D02", `${w} 寬：圖表並排、卡片填滿右欄`, await beside(cp, np) && f[0] === 16 && f[1] === 16 && await noOverflow(), f.join("、"));
      const g = await p.evaluate(() => { const c = [...document.querySelectorAll(".dcol .hbx")].find(e => e.offsetWidth), r = k => { const e = c.querySelector(`[data-key="${k}"] .cbox`); return e && e.getBoundingClientRect(); };
        return [["cp", "np"], ["io", "ld"]].filter(x => x.every(r)).flatMap(([a, b]) => [r(a).top - r(b).top, r(a).bottom - r(b).bottom]).map(v => Math.round(v * 10) / 10); });
      ok("D02", `${w} 寬：並排的圖上下緣同一條線`, g.length >= 2 && g.every(v => Math.abs(v) <= 1), g.join("、"));
    }
    const f0 = await fill(); await p.click(".dcol [data-expall]"); await settle(p); const f1 = await fill();
    ok("D02", "全部收起：卡片寬度不變", f0.join() === f1.join(), `${f0} → ${f1}`);
    await p.click(".dcol [data-expall]"); await settle(p); await expand(p, "東京", false);
    await p.setViewportSize({width: 1200, height: 900}); await settle(p);
    const cpu = await p.locator(cp).boundingBox(), net = await p.locator(np).boundingBox();
    ok("D02", "縮窄後圖表恢復上下排列、那台還展開著", net.y >= cpu.y + cpu.height - 1 && await isOpen(p, "東京") && await noOverflow());
    await p.setViewportSize({width: 1440, height: 900}); await settle(p);
  }
  if (want("N05")) {   // 寬窄互換：打開的主機資訊、視窗和打到一半的字都還在
    await openInfo(p, "東京", false);
    await p.click(".dcol .qa[data-rename]"); await p.waitForTimeout(600);
    const inp = p.locator("#layer .veil input").first();
    await inp.fill("打到一半的名字");
    await p.setViewportSize({width: 1023, height: 900}); await p.waitForTimeout(900);
    s = await look(p);
    ok("N05", "1440→1023：一欄、還在那台的主機資訊、視窗還開著、字還在", s.phone && s.title === "主機資訊" && s.dialogs === 1 && await inp.inputValue() === "打到一半的名字", JSON.stringify(s));
    await p.setViewportSize({width: 1024, height: 900}); await p.waitForTimeout(900); s = await look(p);
    ok("N05", "1023→1024：回到多欄、還是那台、視窗還開著", !s.phone && s.title === "主機資訊" && s.dialogs === 1, JSON.stringify(s));
    await p.keyboard.press("Escape"); await p.waitForTimeout(600);
    ok("N05", "Esc 關掉、名字沒有被改", (await look(p)).dialogs === 0 && await p.locator(".dcol .prof .pn").innerText() === "東京測試主機");
    await p.setViewportSize({width: 1440, height: 900}); await settle(p);
    await p.keyboard.press("Escape"); await settle(p);
  }
  if (want("U02")) {
    await p.click('[data-tab="all"]'); await settle(p);
    await p.locator('.pcol [data-logf="bad"]').click(); await settle(p);
    ok("U02", "紀錄在中間那欄、可以篩選事件種類", await p.locator('.pcol [data-logf="bad"].on').count() === 1 && (await look(p)).left === "紀錄");
    await p.locator('.pcol [data-logf=""]').click(); await settle(p);
    await expand(p, "首爾", false, false);
    const ev = p.locator(`.pcol .ev.eb.go[data-go="h:首爾-名字特別長的一台測試主機"]`).first();
    if (await ev.count()) { await ev.click(); await settle(p); s = await look(p);
      ok("U02", "點一則紀錄：右邊那台展開、中間還是紀錄", await isOpen(p, "首爾") && s.title === HOSTS && s.left === "紀錄", JSON.stringify(s)); }
    else skip("U02", "電腦：點紀錄到主機", "畫面上沒有那台的紀錄");
    await p.click('[data-tab="home"]'); await settle(p);
  }
  if (want("A01")) {   // 鍵盤：Tab 在視窗裡轉、Esc 關、焦點回到按鈕
    await openInfo(p, "大阪", false);
    const rm = p.locator(".dcol [data-rmhost]").first();
    await rm.focus(); await p.keyboard.press("Enter"); await p.waitForTimeout(600);
    const f1 = await p.evaluate(() => document.activeElement && document.activeElement.textContent.trim());
    ok("A01", "危險動作的視窗：焦點先放在「取消」", f1 === "取消", f1);
    for (let i = 0; i < 6; i++) await p.keyboard.press("Tab");
    const inside = await p.evaluate(() => !!document.activeElement.closest("#layer .veil"));
    ok("A01", "Tab 不會跑出視窗", inside);
    await p.keyboard.press("Escape"); await p.waitForTimeout(600);
    const back = await p.evaluate(() => document.activeElement && document.activeElement.matches("[data-rmhost]"));
    ok("A01", "Esc 關掉後焦點回到原本的按鈕", back);
    await p.keyboard.press("Escape"); await settle(p);
    await p.locator('[data-tab="home"]').first().focus(); await p.keyboard.press("Tab"); await p.keyboard.press("Shift+Tab");
    const fv = await p.evaluate(() => { const b = document.activeElement, c = getComputedStyle(b); return b.matches("[data-tab]") && (c.outlineStyle !== "none" && parseFloat(c.outlineWidth) > 0); });
    ok("A01", "鍵盤焦點看得到（分頁鈕有框）", fv);
    /* 2026-12-04 手機上看到：視窗裡打過字、用返回關掉，下一個視窗外框和後面那一列冒出藍框（打字讓瀏覽器以為在用鍵盤） */
    await p.click('[data-tab="set"]'); await settle(p); await p.click("[data-go='set:int']"); await settle(p);
    await p.click("[data-tg]"); await p.waitForTimeout(600);
    await p.locator("#layer .veil input").first().pressSequentially("ab"); await p.waitForTimeout(200);
    await p.goBack(); await p.waitForTimeout(800);
    const ring = () => p.evaluate(() => [...document.querySelectorAll(":focus-visible")].filter(e => { const c = getComputedStyle(e); return c.outlineStyle !== "none" && parseFloat(c.outlineWidth) > 0; }).map(e => e.className || e.tagName));
    const r1 = await ring();
    ok("A01", "打過字、用返回關掉：後面那一列沒有藍框", r1.length === 0 && (await look(p)).dialogs === 0, JSON.stringify(r1));
    await p.click("[data-tg]"); await p.waitForTimeout(600);   // 從同一列再打開（手機上就是這樣冒出藍框的）
    const r2 = await ring();
    ok("A01", "再打開：視窗外框沒有藍框", r2.length === 0 && (await look(p)).dialogs === 1, JSON.stringify(r2));
    await p.keyboard.press("Escape"); await settle(p);
  }
}

/* ═════════ 自動更新、來回很多次 ═════════ */
async function refreshFlow(o, engine, phone){
  const {p} = o;
  await toList(p);
  await expand(p, "東京", phone);   // 自動更新量的是展開的主機卡
  await p.waitForFunction(() => document.querySelectorAll("#app .scr:not(.gone) .hbx.open .cbox svg").length >= 2, null, {timeout: 20000}).catch(() => {});   // 剛開的測試主機還沒有圖表資料：等圖表畫出來才開始量（不然量到的是圖表出現，不是自動更新）
  await p.waitForTimeout(1500);
  const n0 = (await p.evaluate(() => performance.getEntriesByType("resource").filter(e => /\/api\/all/.test(e.name)).length));
  await p.evaluate(() => {
    window._e2e = {scr: [...document.querySelectorAll("#app .scr:not(.gone) .hbx.open")].find(e => /東京/.test(e.querySelector(".hrw b").textContent)), muts: 0, adds: 0};
    new MutationObserver(ms => { for (const m of ms) { window._e2e.muts++; window._e2e.adds += m.addedNodes.length; } }).observe(document.querySelector("#app"), {childList: true, subtree: true});
  });
  const nodes0 = await p.evaluate(() => { window._e2e.adds = 0; window._e2e.muts = 0; return document.querySelectorAll("*").length; });
  await p.evaluate(() => {   // R04：自動更新期間有沒有新動畫出現（Motion Guard：即時資料直接換，不播動畫）
    const seen = new Set(document.getAnimations()); window._e2e.anims = new Set(); window._e2e.bars = new Set();
    // 哨站動態（E3）：自動更新時只准使用量條、儀表滑到新長度、新顏色（CSS 過場、只動 transform／筆畫長度／顏色）；其他任何新動畫都算失敗
    const BAR = ".wv>i,.mbt>i,.lgn,.lgv,.wv", BARP = ["transform", "stroke-dasharray", "color", "background-color"];
    window._e2e.iv = setInterval(() => { for (const a of document.getAnimations()) if (!seen.has(a)) {
      const t = a.effect && a.effect.target;
      if (a instanceof CSSTransition && t && t.matches && t.matches(BAR) && BARP.includes(a.transitionProperty)) { window._e2e.bars.add(a); continue; }
      window._e2e.anims.add((a.animationName || a.transitionProperty || a.id || "WAAPI") + "@" + ((t && t.className && String(t.className.baseVal != null ? t.className.baseVal : t.className).split(" ")[0]) || "?")); } }, 100);
  });
  await p.waitForTimeout(11500);
  const anims = await p.evaluate(() => { clearInterval(window._e2e.iv); return [...window._e2e.anims]; }), barN = await p.evaluate(() => window._e2e.bars.size);
  const r = await p.evaluate(() => ({same: window._e2e.scr && window._e2e.scr.isConnected, n: document.querySelectorAll("*").length, adds: window._e2e.adds, muts: window._e2e.muts,
    api: performance.getEntriesByType("resource").filter(e => /\/api\/all/.test(e.name)).length, layers: document.querySelectorAll(".stage>.scr:not(.under)").length}));
  ok("R01", "自動更新真的有抓新資料（兩次以上）", r.api - n0 >= 2, `${n0}→${r.api}`);
  ok("R01", "自動更新：同一張主機卡沿用、沒有重建", r.same, JSON.stringify(r));
  ok("R02", "自動更新兩次：元素數穩定、加進來的元素不多", Math.abs(r.n - nodes0) < nodes0 * .1 && r.adds < 400, `元素 ${nodes0}→${r.n}、新增 ${r.adds}、變動 ${r.muts}`);
  if (phone) ok("R01", "自動更新後還是一層", r.layers === 1, String(r.layers));
  if (want("R06")) {   // 按鈕、開關、列按下去只改顏色：核准類別 sm-feedback（70 毫秒），自動更新後還在
    const fb = await p.evaluate(() => { const e = [...document.querySelectorAll(".ubtn,.iconbtn,.icbtn,.crow,.qa,.tog,.trf")].filter(x => x.offsetParent); if (!e.length) return null;
      const cs = getComputedStyle(e[0]); return {n: e.length, all: e.every(x => x.classList.contains("sm-feedback")), dur: cs.transitionDuration, prop: cs.transitionProperty}; });
    if (!fb) skip("R06", "按鈕只改顏色", "畫面上沒有這類按鈕");
    else ok("R06", "按鈕、開關、列：都有 sm-feedback、70 毫秒、只動顏色與邊框（自動更新後還在）", fb.all && fb.dur.split(",").every(d => d.trim() === "0.07s") && !/transform|opacity|all|shadow/.test(fb.prop), JSON.stringify(fb));
  }
  if (want("R04")) ok("R04", "自動更新期間沒有新的動畫（只准使用量條、儀表滑過去；數字、曲線直接換）", anims.length === 0 && barN <= 60, anims.join("、") + (barN > 60 ? `（條與儀表的過場 ${barN} 個，太多）` : ""));
  if (want("R03")) {
    const h0 = await p.evaluate(() => history.length), base = await p.evaluate(() => document.querySelectorAll("*").length);
    for (let i = 0; i < 15; i++) {
      const b = p.locator(`${cardSel(i % 2 ? "大阪" : "東京")} [data-go^="i:"]`).first();   // 主機資訊進去、上一頁回來，兩台輪流
      if (await b.count()) { if (phone) await b.tap(); else await b.click(); await p.waitForTimeout(260); await p.goBack(); await p.waitForTimeout(260); }
      else { await tap(p, rowSel(i % 2 ? "大阪" : "東京"), phone); await p.waitForTimeout(260); }
    }
    await settle(p);
    const r2 = await p.evaluate(() => ({n: document.querySelectorAll("*").length, layers: document.querySelectorAll(".stage>.scr:not(.under)").length, menus: document.querySelectorAll(".lmenu").length, veils: document.querySelectorAll("#layer .veil").length, hist: history.length}));
    ok("R03", "主機資訊來回 15 次：只剩一層、沒有殘留選單和視窗", (phone ? r2.layers === 1 : true) && r2.menus === 0 && r2.veils === 0, JSON.stringify(r2));
    ok("R03", "來回 15 次：元素數沒有一直變多", r2.n < base * 1.3, `${base}→${r2.n}`);
    ok("R03", "來回 15 次：瀏覽紀錄沒有一直變長", r2.hist - h0 <= (phone ? 2 : 1), `${h0}→${r2.hist}`);
  }
  if (want("R05")) {   // 切換時動畫被中途取消（例如被別的更新打斷）：新內容照樣出現、舊的不殘留（不能靠動畫結束才顯示內容）
    for (const t of ["24h", "7d", "30m", "24h", "30m"]) {   // 換時間範圍：曲線圖「讀取中」↔ 圖是先藏新的、等舊的退場完才顯示
      await p.evaluate(t => { const b = document.querySelector(`[data-range="${t}"]`); b && b.click(); }, t);
      await p.evaluate(() => document.getAnimations().forEach(a => a.cancel())); await p.waitForTimeout(120);
      await p.evaluate(() => document.getAnimations().forEach(a => a.cancel())); await p.waitForTimeout(800);
    }
    await settle(p);
    const st = await p.evaluate(() => ({hidden: [...document.querySelectorAll("#app *")].filter(e => e.style && e.style.visibility === "hidden").length, leaving: [...document.querySelectorAll("#app *")].filter(e => e._leaving).length}));
    ok("R05", "動畫被中途取消：沒有內容卡在隱藏、沒有舊內容殘留", st.hidden === 0 && st.leaving === 0, JSON.stringify(st));
  }
  if (want("R07")) {   // 換分頁、推進、返回：舊畫面當場拿掉，新畫面從半透明開始，不會先閃過一格空白（量新畫面最淡的時候：動畫開始那一刻＋每 8 毫秒，跟 R04 一樣用計時器）
    const back = ".scr:not(.gone,.under) [data-navback]";
    for (const [nm, sel] of [["換分頁", '[data-tab="set"]'], ["推進", '[data-go="set:look"]'], ["返回", (phone ? "" : ".pcol ") + back], ["換分頁", '[data-tab="home"]']]) {
      await p.evaluate(() => { window._lo = 1; const at = () => { for (const s of document.querySelectorAll("#app .scr:not(.gone,.under)")) for (const e of [s, s.querySelector(":scope>:is(.lscroll,.mscroll,.rscroll)")]) if (e) window._lo = Math.min(window._lo, +getComputedStyle(e).opacity); };
        document.addEventListener("animationstart", at, true); const iv = setInterval(at, 8); setTimeout(() => { clearInterval(iv); document.removeEventListener("animationstart", at, true); }, 900); });
      await tap(p, sel, phone); await p.waitForTimeout(950); const lo = await p.evaluate(() => window._lo);
      ok("R07", `${nm}：第一格就看得到新畫面`, lo >= .45 && lo < 1, `最淡的時候 ${lo}`);
    }
    await settle(p);
  }
}

/* ═════════ 網路慢（U06）：工具視窗先開「讀取中」，內容換上來時視窗不能突然長高 ═════════
   五個工具視窗都回固定的假資料、慢 0.6 秒（每日備份是測試主機真的資料；工具頁會先讀一次，要更慢才看得到「讀取中」）；第一次打開用估的高度（差一點點可以），重新整理後再開一次用記住的（一點都不能變） */
async function slowFlow(br, engine, size, theme, url){
  const o = await open(br, engine, size, theme, url), {p} = o, phone = size === "phone", T = Math.floor(Date.now() / 1000);
  const RES = {download: {ok: true, cloud: true, room: 4e10, list: [], yt: {tool: true}}, notes: {ok: true, on: false, files: 0, size: 0, last: 0, user: "joplin", path: "/notes/"},
    album: {ok: true, cloud: true, base: url.slice(0, -1), list: [1, 2, 3].map(i => ({id: "a" + i, code: "c" + i, name: "相簿 " + i, n: 12, nv: 0, all: 12, dl: 1, exp: 0, cv: "", pw: 0, dev: 0, t: T}))},
    adblock: {ok: true, on: true, cert: true, ext: "", port: 853, dot: "dns.example.com", paused: 0, allow: [], stats: {q: 18234, b: 3321, pct: 18, ms: 12, hrs: Array(24).fill(9), recent: [], top: Array.from({length: 10}, (_, i) => [`ads${i}.example.com`, 800 - i])}}};
  const WIN = [["每日備份", "[data-bk]"], ["遠端下載", "[data-dl]"], ["加密筆記", "[data-notes]"], ["相簿分享", "[data-album]"], ["擋廣告", "[data-ab]"]];
  await p.route("**/api/all*", async r => { const x = await r.fetch().catch(() => null); if (!x) return; let d; try { d = await x.json(); } catch(e) {} if (!Array.isArray(d)) return r.fulfill({response: x}).catch(() => {});
    const me = d.find(h => !h.node); Object.assign(me, {cloud: {url: url + "cloud/", total: 5e10, used: 1e10, pct: 20}, dl: {}, notes: false, albums: 3, adblock: {on: true, pct: 18}}); await r.fulfill({response: x, json: d}).catch(() => {}); });
  await p.route(/\/api\/(backup|download|notes|album|adblock)(\?|$)/, async r => { const k = r.request().url().match(/api\/(\w+)/)[1]; await wait(k === "backup" ? 1600 : 600); try { if (RES[k]) await r.fulfill({json: RES[k]}); else await r.continue(); } catch(e) {} });
  const round = async () => { const out = {};
    await p.reload(); await p.waitForSelector('[data-tab="tools"]', {timeout: 20000}); await settle(p); await tap(p, '[data-tab="tools"]', phone); await p.waitForSelector(".tbx[data-ab]", {timeout: 15000}); await settle(p);
    for (const [t, sel] of WIN) {
      await p.evaluate(() => { const H = window._hs = []; clearInterval(window._iv); window._iv = setInterval(() => { const d = [...document.querySelectorAll("#layer .veil:not(.closing) .dialog")].pop(); if (!d) return;
        const s = d.querySelector(".form .abjob"), l = H[H.length - 1], h = d.offsetHeight; if (l && l.h === h && l.spin === !!s) return; let mid = 0;
        if (s) { const b = s.getBoundingClientRect(), f = d.querySelector(".form").getBoundingClientRect(), up = [...s.parentNode.parentNode.children].slice(0, [...s.parentNode.parentNode.children].indexOf(s.parentNode)).reverse().find(e => e.offsetHeight), top = up ? up.getBoundingClientRect().bottom : f.top; mid = Math.round((b.top + b.bottom) / 2 - (top + f.bottom) / 2); }
        H.push({h, spin: !!s, mid}); }, 16); });
      await tap(p, `.scr:not(.gone) .tbx${sel}`, phone); await p.waitForFunction(() => { const l = window._hs[window._hs.length - 1]; return l && !l.spin; }, null, {timeout: 8000}); await p.waitForTimeout(350);
      out[t] = await p.evaluate(() => { clearInterval(window._iv); return window._hs; }); await p.keyboard.press("Escape"); await p.waitForTimeout(300);
    }
    await tap(p, '[data-tab="home"]', phone); await settle(p); return out; };   // 回主機頁再重新整理：留在工具頁的話，每日備份的狀態會提早讀好
  const a = await round(), b = await round(), say = x => x.map(y => `${y.h}${y.spin ? "（讀取中）" : ""}`).join("→");
  for (const [t] of WIN) {
    const hs = a[t].map(y => y.h); ok("U06", `${t}：第一次讀得慢，視窗高度差不多`, a[t][0].spin && Math.max(...hs) - Math.min(...hs) <= 40, say(a[t]));
    ok("U06", `${t}：再開一次，從「讀取中」到內容高度都不變`, b[t][0].spin && new Set(b[t].map(y => y.h)).size === 1, say(b[t]));
    ok("U06", `${t}：「讀取中」在空出來的地方中間`, [...a[t], ...b[t]].filter(y => y.spin).every(y => Math.abs(y.mid) <= 8), JSON.stringify([a[t], b[t]]));
  }
  await p.unroute(/\/api\/(backup|download|notes|album|adblock)(\?|$)/); await p.route(/\/api\/notes(\?|$)/, async r => { await wait(600); await r.fulfill({json: {ok: false, message: "連不到這台主機"}}).catch(() => {}); });
  await p.reload(); await p.waitForSelector('[data-tab="tools"]', {timeout: 20000}); await settle(p); await tap(p, '[data-tab="tools"]', phone); await tap(p, ".scr:not(.gone) .tbx[data-notes]", phone); await p.waitForFunction(() => /連不到/.test((document.querySelector("#layer .dialog .msg") || {}).textContent), null, {timeout: 8000}); await p.waitForTimeout(300);
  const bad = await p.evaluate(() => { const d = document.querySelector("#layer .dialog"), m = d.querySelector(".msg").getBoundingClientRect(), s = d.querySelector(".abjob"); return {h: d.offsetHeight, gap: Math.round(m.top - d.querySelector(".thead").getBoundingClientRect().bottom), spin: !!(s && s.offsetHeight)}; });
  ok("U06", "讀不到：視窗縮回小的，原因就在標題下面，圈圈不再轉", bad.h <= 200 && bad.gap <= 30 && !bad.spin, JSON.stringify(bad));
  ok("RUN", "主控台沒有錯誤", !o.errs.length, o.errs.join(" | ").slice(0, 300));
  await o.ctx.close();
}

/* ═════════ 機場看板（B01）：字不能只露一半 ═════════
   班機用固定的（真的來源會一直變，這裡也連不到）：名字長、晚很久、改登機門、換機型都有；量畫面上實際的位置，不看程式 */
function flyDay(){
  const h = (Math.floor(Date.now() / 3600e3) + 1) * 3600, tpe = {code: "TPE", name: "台北"};   // 都排在下一個小時：同一個時段、都還沒飛
  const one = (ph, i, fn, al, code, name, model, late, gate, bx, reg, o = {}) => ({id: `t-${ph}-${i}`, fn, cs: "", al, reg, t: model, model, org: ph === "arr" ? {code, name} : tpe, dst: ph === "arr" ? tpe : {code, name}, ph,
    st: late ? "改時間" : "準時", emg: false, mil: false, rare: false, use: "客機", fids: true, sch: h + i * 240 - late * 60, est: h + i * 240, at: h + i * 240, gate, gate0: "", bx, type0: "", term: "第二航廈", share: [], kind: "wb", ...o});
  return {ok: true, t: Date.now() / 1000, ap: {code: "TPE", name: "桃園機場", city: "台北", lat: 25.0777, lon: 121.233, cc: "TW", tz: "Asia/Taipei"}, src: "測試", home: "", srcs: [], rdir: 53, fids: true, gnd: [], over: [], rest: [], cargo: [], veh: [], als: [], skyout: 0,
    ccs: {LHR: "GB", ONT: "US", HND: "JP", LAX: "US", SGN: "VN", AMS: "NL", OKA: "JP", JFK: "US"},
    arr: [one("arr", 0, "BR67", "長榮航空", "LHR", "倫敦希斯洛", "777-300ER", 48, "C8", "轉盤 5", "B-16703"), one("arr", 1, "CI5880", "中華航空", "ONT", "安大略(加州)", "A350-900", 95, "B1R", "轉盤 12", "B-18901", {st: "即將降落"}),   // 最長的狀態配六個字的航班號
      one("arr", 2, "MM1024", "樂桃航空", "HND", "東京羽田", "A321neo", 180, "A9", "轉盤 3", "JA08VA"), one("arr", 3, "JX2", "星宇航空", "LAX", "洛杉磯", "A350-1000", 0, "B6", "轉盤 7", "B-58551", {gate0: "C3"}),
      one("arr", 4, "VJ942", "越捷航空", "SGN", "胡志明市", "ATR 72-600", 0, "D7", "轉盤 4", "VN-A646", {type0: "A321"}), one("arr", 5, "KL807", "荷蘭皇家航空", "AMS", "阿姆斯特丹", "787-10", 25, "D10", "轉盤 1", "PH-BKC"), one("arr", 6, "NH853", "全日空", "OKA", "沖繩", "737-800", 0, "A2", "轉盤 2", "JA85AN", {rare: true})],
    dep: [one("dep", 0, "BR68", "長榮航空", "LHR", "倫敦希斯洛", "777-300ER", 48, "C8", "櫃檯 19", "B-16703"), one("dep", 1, "CI5881", "中華航空", "ONT", "安大略(加州)", "A350-900", 95, "B1R", "櫃檯 12–15", "B-18901"),
      one("dep", 2, "BR6052", "長榮航空", "JFK", "紐約甘迺迪", "A330-300", 755, "D10", "櫃檯 8", "B-16333"), one("dep", 3, "JX10", "星宇航空", "LAX", "洛杉磯", "A350-1000", 0, "B6", "櫃檯 2", "B-58551", {gate0: "C3"})]};
}
function flyMore(d){   // B02：剛到的兩班、取消的一班、後面幾個小時的二十班
  const h = Math.floor(Date.now() / 1000), one = (i, fn, st, at, o = {}) => ({...d.arr[2], id: `m-${i}`, fn, st, sch: at, est: at, at, rare: false, gate0: "", type0: "", ...o});
  d.arr.unshift(one("a", "ZZ801", "已到", h - 1500), one("b", "ZZ802", "已到", h - 600));
  d.arr.push(one("c", "ZZ900", "取消", d.arr[8].est + 60)); for (let i = 0; i < 20; i++) d.arr.push(one(i, `ZZ${100 + i}`, "準時", d.arr[8].est + 1200 + i * 900));
}
const flyCut = p => p.evaluate(() => {   // 看板每一列：標籤、機型要嘛完整、要嘛整個不放；登機門、狀態一定完整；地名放不下要有「…」
  const o = {n: 0, bad: [], tag: 0, tagOn: 0, m: 0, mOn: 0, dots: 0, h: new Set()}, box = e => e.getBoundingClientRect(), txt = e => { const g = document.createRange(); g.selectNodeContents(e); return box(g); };
  const bd = document.querySelector("#fly .board"); bd.classList.add("cvx");   // 跟網頁自己量高度一樣：畫面外的列也先排版，量到的才是真的
  for (const r of document.querySelectorAll("#fly .fr[data-id]:not([hidden])")) { if (!r.dataset.id || !r.offsetHeight) continue;
    const q = s => r.querySelector(s), fn = [...q(".fn").querySelectorAll(".c")].map(c => c.dataset.c).join("").trim(), tg = q(".ftag"), pl = q(".pl"), ln = q(".fl2"), flat = getComputedStyle(ln).display === "contents"; o.n++; o.h.add(Math.round(r.offsetHeight));
    if (tg.textContent) { o.tag++; const t = txt(tg), b = box(tg); if (t.top < b.bottom - 1) { o.tagOn++; if (t.right > b.right + .6 || (flat ? 0 : t.right > box(q(".st")).left)) o.bad.push(`${fn} 標籤「${tg.textContent}」只露出一部分`); } }
    const st = getComputedStyle(pl); if (pl.scrollWidth > pl.clientWidth + 1) { o.dots++; if (st.textOverflow !== "ellipsis" || st.overflowX === "visible" || !/block$/.test(st.display)) o.bad.push(`${fn} 地名「${pl.textContent}」切掉沒有「…」`); }   // 「…」只有一般排法才會出現，flex 排法會直接切掉半個字
    const z = box(r).width / r.offsetWidth, sr = txt(q(".st")).right - (box(r).right - parseFloat(getComputedStyle(r).paddingRight) * z); if (sr > .6) o.bad.push(`${fn} 狀態「${q(".st").textContent}」超出 ${sr.toFixed(1)}`);
    const g = q(".reg"), m = q(".m"), low = flat ? Infinity : box(ln).bottom - 1;
    if (g.scrollWidth > g.clientWidth + 1 || box(g).top >= low) o.bad.push(`${fn} 登機門「${g.textContent} ${g.dataset.bx}」`);
    o.m++; if (box(m).top < low) { o.mOn++; if (m.scrollWidth > m.clientWidth + 1) o.bad.push(`${fn} 機型「${m.textContent}」只露出一部分`); } }
  bd.classList.remove("cvx"); return {...o, h: [...o.h]}; });
async function boardFlow(o, phone, size){
  const {p} = o, tb = k => tap(p, `#fly [data-ftab="${k}"]`, phone); let gate = "";   // gate：下一次自動更新時，抵達第一班換成這個登機門
  let more = false;
  await p.route(/\/api\/flights(\?|$)/, r => { const q = new URL(r.request().url()).searchParams;
    const d = flyDay(); if (gate) Object.assign(d.arr[0], {gate, gate0: "C8"}); if (more) flyMore(d);
    return q.has("ap") ? r.fulfill({json: d}) : q.has("photo") || q.has("owner") ? r.fulfill({json: {ok: true}}) : q.has("trk") ? r.fulfill({json: {ok: false}}) : r.continue(); });
  await p.route(/\/api\/fly-logo/, r => r.fulfill({contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="30" height="20"><rect width="30" height="20" fill="#38c"/></svg>'}));
  await p.route(/open-meteo|bigdatacloud/, r => r.fulfill({json: {}}));   // 給了定位，首頁的天氣也會去問：不連外面
  await p.context().grantPermissions(["geolocation"]); await p.context().setGeolocation({latitude: 25.0777, longitude: 121.233});   // 「我在哪」用的假位置（機場裡）
  await p.reload(); await p.waitForSelector(".ovc", {timeout: 20000}); await settle(p);   // 天氣開頁時就問過一次定位：WebKit 記成拒絕，要重新整理才會用剛給的權限
  await tap(p, '[data-tab="tools"]', phone); await settle(p); await tap(p, ".tbx[data-fly]", phone);
  await p.waitForFunction(() => document.querySelectorAll("#fly .fr[data-id]:not([hidden])").length >= 7 && !document.querySelector("#fly .fsplash"), null, {timeout: 20000});
  if (phone) {   // 瀏覽器最上面那條：看板跟底色一樣，整頁雷達一律深色（跟網頁的深淺無關）
    const a = await barDiff(p); await p.evaluate(() => fradOpen()); await p.waitForTimeout(900); const b = await barDiff(p); await p.goBack(); await p.waitForTimeout(700); const c = await barDiff(p);
    ok("B01", "看板、整頁雷達：瀏覽器最上面那條跟畫面最上面同一個顏色", !a && !b && !c, `看板${a}、雷達${b}、回來${c}`);
  }
  for (const w of phone ? [390, 360] : [SIZEV[size].width]) {
    if (phone) await p.setViewportSize({width: w, height: 844});
    for (const [k, nm, n] of [["arr", "抵達", 7], ["dep", "出發", 4]]) {
      await tb(k); await p.waitForTimeout(1300);
      const c = await flyCut(p);
      ok("B01", `${w} 寬${nm}：標籤、地名、登機門、機型沒有只露一半的`, c.n === n && !c.bad.length, `${c.n} 列；${c.bad.join("、")}`);
      if (phone) ok("B01", `${w} 寬${nm}：每班一樣高（兩行）`, c.h.length === 1, c.h.join());
      const said = await p.evaluate(() => [...document.querySelectorAll("#fly .fr[data-id]:not([hidden])")].filter(r => r.dataset.id).map(r => [[...r.querySelectorAll(".fn .c")].map(c => c.dataset.c).join("").trim(), r.querySelector(".st").textContent, r.querySelector(".ftag").textContent]));
      ok("B01", `${w} 寬${nm}：改時間的班機狀態直接寫晚幾分，標籤不重複`, said.length === n && said.filter(x => /^晚 48 分$/.test(x[1])).length === 1 && said.every(x => x[1] !== "改時間" && !(/^晚/.test(x[1]) && /^晚/.test(x[2]))), JSON.stringify(said));
      if (!phone || w === 390) ok("B01", `${w} 寬${nm}：機型都看得到、標籤最多一個放不下`, c.mOn === c.m && c.tagOn >= c.tag - (phone ? 1 : 0) && c.tag > 0, JSON.stringify(c));
    }
    for (const [k, fn] of [["arr", "BR67"], ["arr", "VJ942"], ["dep", "CI5881"]]) {   // 點開：四格（登機門、轉盤／櫃檯、機型、註冊號）
      await tb(k); await p.waitForTimeout(900);
      const id = await p.evaluate(fn => { const x = [...FLYD.arr, ...FLYD.dep].find(y => y.fn === fn); return x.id; }, fn);
      await tap(p, `#fly .fr[data-id="${id}"]`, phone); await p.waitForTimeout(700);
      const c = await p.evaluate(() => { const v = [...document.querySelectorAll("#layer .veil:not(.closing)")].pop(), k = [...v.querySelectorAll(".bpk>div")], e = v.querySelector(".bpk").getBoundingClientRect();
        return {n: k.length, bad: k.filter(x => { const b = x.querySelector("b"); return b.scrollWidth > b.clientWidth + 1 || x.getBoundingClientRect().right > e.right + 1; }).map(x => x.textContent)}; });
      ok("B01", `${w} 寬點開 ${fn}：登機門、機型、註冊號都完整`, c.n >= 3 && !c.bad.length, `${c.n} 格；${c.bad.join("、")}`);
      await p.goBack(); await p.waitForTimeout(700);
    }
    {   // 改過登機門的班機：「登機門 B6／第二航廈・原本 C3」不能被旁邊的按鈕蓋住；按「我在哪」後字變長也一樣，而且地圖不能跳
      await tb("dep"); await p.waitForTimeout(900); await tap(p, '#fly .fr[data-id="t-dep-3"]', phone); await p.waitForSelector("#layer .fgm svg", {timeout: 8000}); await p.waitForTimeout(900);
      const gate = () => p.evaluate(() => { const h = document.querySelector("#layer .fgh"), l = h.querySelector(".lab"), rs = []; const w = document.createTreeWalker(l, NodeFilter.SHOW_TEXT); for (let n; n = w.nextNode();) { const g = document.createRange(); g.selectNodeContents(n); rs.push(g.getBoundingClientRect()); }
        const bs = [...h.querySelectorAll(".ubtn")].map(b => b.getBoundingClientRect()); return {hit: rs.some(r => bs.some(b => r.right > b.left + .5 && r.left < b.right && r.bottom > b.top && r.top < b.bottom)), out: bs.some(b => b.right > h.getBoundingClientRect().right + 1), map: Math.round(document.querySelector("#layer .fgm").getBoundingClientRect().top - h.getBoundingClientRect().top), t: h.querySelector("[data-fme] span").textContent}; });
      const a = await gate(); await tap(p, "#layer [data-fme]", phone); await p.waitForFunction(() => /關掉/.test(document.querySelector("#layer [data-fme] span").textContent), null, {timeout: 8000}).catch(() => {}); await p.waitForTimeout(500);
      const b = await gate();
      ok("B01", `${w} 寬登機門地圖：標題沒有被按鈕蓋住，按「我在哪」後也是、地圖不跳`, !a.hit && !a.out && !b.hit && !b.out && a.map === b.map && /關掉/.test(b.t), JSON.stringify([a, b]));
      await p.goBack(); await p.waitForTimeout(700);
    }
  }
  for (const [w, z] of phone ? [[320, 1], [360, 1.1]] : []) {   // 最窄的手機、大字：只看看板
    await p.setViewportSize({width: w, height: 844}); await p.evaluate(z => document.documentElement.style.setProperty("--zoom", z), z);
    for (const [k, nm, n] of [["arr", "抵達", 7], ["dep", "出發", 4]]) { await tb(k); await p.waitForTimeout(1300); const c = await flyCut(p);
      ok("B01", `${w} 寬${z > 1 ? "大字" : ""}${nm}：狀態、標籤、地名、登機門、機型沒有只露一半的，每班一樣高`, c.n === n && !c.bad.length && c.h.length === 1, `${c.n} 列、高 ${c.h.join()}；${c.bad.join("、")}`); }
    await p.evaluate(() => document.documentElement.style.setProperty("--zoom", 1));
  }
  if (phone) await p.setViewportSize(SIZEV.phone);
  {   // 自動更新時班機換了登機門：那一列只亮一下，高度不變、下面的列不往下跳
    await tb("arr"); await p.waitForTimeout(1300);
    const at = () => p.evaluate(() => [...document.querySelectorAll("#fly .fr[data-id]:not([hidden])")].filter(r => r.dataset.id).map(r => { const b = r.getBoundingClientRect(), z = r.parentNode.getBoundingClientRect(); return [Math.round((b.top - z.top) * 10) / 10, Math.round(b.height * 10) / 10]; }));
    const a = await at(); gate = "C9"; await p.waitForFunction(() => /C9/.test(document.querySelector('#fly .fr[data-id="t-arr-0"] .reg').textContent), null, {timeout: 45000}); await p.waitForTimeout(1200); const b = await at();
    ok("B01", "自動更新換了登機門：每一列的位置、高度都不變", a.length === 7 && JSON.stringify(a) === JSON.stringify(b), JSON.stringify([a.slice(0, 3), b.slice(0, 3)]));
  }
  if (!want("B02")) return;
  more = true; await p.evaluate(() => { FLYSLIM = {}; clearTimeout(FLYT); return flyLoad(); }); await p.waitForTimeout(1500);
  const see = () => p.evaluate(() => { const f = document.querySelector("#fly"), q = s => { const e = f.querySelector(s); return e && !e.hidden && e.offsetHeight ? e.textContent.trim() : ""; };
    return {fns: [...f.querySelectorAll(".frows>.fr")].filter(r => !r.hidden && r.dataset.id).map(r => [...r.querySelectorAll(".fn .c")].map(c => c.dataset.c).join("").trim()), ttl: q(".fhsel"), now: q(".fnow"), done: q(".fdone:not(.fmore)"), more: q(".fmore")}; });
  {   // 打開先看接下來的班機：剛到的收成一行、取消的還沒到時間照樣看得到、按「再看」往下加；自己選了時段才只看那個小時，按「回到現在」回來
    const a = await see(); await tap(p, "#fly [data-fmore]", phone); await p.waitForTimeout(900); const b = await see();
    ok("B02", "打開是接下來的班機：剛到的收起來，按「再看」往下加", a.ttl === "接下來" && !a.now && /^剛到 2 班/.test(a.done) && a.fns.length === 13 && a.fns[0] === "BR67" && a.fns.includes("ZZ900") && /再看 \d+ 班/.test(a.more) && b.fns.length > a.fns.length && a.fns.every((x, i) => b.fns[i] === x), JSON.stringify([a, b.fns.length]));
    const k = await p.evaluate(() => { const bs = [...document.querySelectorAll("#fly .fhb:not(:disabled)")]; return bs[bs.length - 1].dataset.fhr; });
    await p.locator(`#fly .fhb[data-fhr="${k}"]`).click(); await p.waitForTimeout(1200); const c = await see(); await tap(p, "#fly [data-fnow]", phone); await p.waitForTimeout(1200); const d = await see();
    ok("B02", "點長條只看那個小時，按「回到現在」回到接下來", /點/.test(c.ttl) && c.now === "回到現在" && c.fns.length > 0 && !c.fns.includes("BR67") && d.ttl === "接下來" && !d.now && d.fns.join() === a.fns.join(), JSON.stringify([k, c.ttl, c.fns, d.ttl, d.fns.length]));
  }
  for (const w of phone ? [390, 320] : size === "tab" ? [1180, 820] : [1440, 1280]) {   // 每一塊左右同一條線（差不到 1）；平板、電腦的塔台面板在清單旁邊、往下捲還在畫面裡
    await p.setViewportSize({width: w, height: SIZEV[size].height}); await p.waitForTimeout(700);
    const m = await p.evaluate(() => { const f = document.querySelector("#fly"), sc = f.querySelector(".fscroll"), B = s => { const b = f.querySelector(s).getBoundingClientRect(); return [b.left, b.right, b.top, b.bottom]; }, T = e => { const g = document.createRange(); g.selectNodeContents(e); return g.getBoundingClientRect(); };
      const rs = [...f.querySelectorAll(".frows>.fr")].filter(r => !r.hidden && r.dataset.id).slice(0, 6), rad = B(".radar"), bd = B(".board");
      const o = {外左: [B(".ftrow"), B(".fhrs"), bd].map(b => b[0]).concat(T(f.querySelector(".fhsel")).left), 外右: [B(".fhrs"), bd].map(b => b[1]), 內左: [B(".fdone")[0], B(".fmore")[0], ...rs.map(r => r.querySelector(".fal .alg").getBoundingClientRect().left)], 內右: [B(".fdone")[1], B(".fmore")[1], ...rs.map(r => T(r.querySelector(".st")).right)], 橫捲: sc.scrollWidth - sc.clientWidth, 旁邊: rad[0] >= bd[1] + 15, 上緣: rad[2] - B(".ftrow")[2]};
      const hd = f.querySelector(".fhead").getBoundingClientRect(), ck = f.querySelector(".fclock").getBoundingClientRect(); o.時鐘 = ck.top > hd.bottom - 4 || ck.left - B(".fhead .fnm .chv")[1] >= 8;   // 放得下就完整、放不下整個不放，不壓到機場名稱
      sc.scrollTop = 400; const r2 = B(".radar"); o.捲後 = [Math.round(r2[2]), Math.round(r2[3]), innerHeight]; sc.scrollTop = 0; return o; });
    const roll = y => p.evaluate(y => { const sc = document.querySelector("#fly .fscroll"); sc.scrollTop = y; return sc.scrollHeight; }, y), hop = [await roll(0)];
    for (let y = 300; y < hop[0]; y += 300) { await roll(y); await wait(50); } hop.push(await roll(0));
    ok("B02", `${w} 寬：往下捲到底，內容高度不變（還沒畫的列預留的高度對，不會跳）`, Math.abs(hop[0] - hop[1]) <= 1, hop.join(" → "));
    const flat = a => Math.max(...a) - Math.min(...a) < 1, side = w >= 720;
    ok("B02", `${w} 寬：分頁、圖、看板同一條線，標誌和「剛到」、狀態同一條線${side ? "，塔台面板在旁邊、捲動時留在畫面上" : ""}`, flat(m.外左) && flat(m.外右) && flat(m.內左) && flat(m.內右) && m.橫捲 <= 0 && m.時鐘 && (side ? m.旁邊 && Math.abs(m.上緣) < 1 && m.捲後[0] > -8 && m.捲後[0] < m.捲後[2] / 2 : !m.旁邊), JSON.stringify(m));
  }
  await p.setViewportSize(SIZEV[size]);
}

/* ═════════ 要小心的動作、連線出錯（只在 Chromium 跑一次，會改測試主機的資料） ═════════ */
/* 相簿看大圖（L01）：從格子長大、縮回格子要從格子的形狀開始、回到格子的形狀（照片範圍扣掉裁切），照片中途不變形，收完不殘留；
   注意：量的是瀏覽器算出來的位置，iPhone 實機上某一層沒跟著動這種問題抓不到（以前兩層的寫法就是這樣漏掉的）；
   一般照片牆、小方格（照片被裁成方的）各跑一次，再加長大到一半就關、換到下一張再關 */
async function albumFlow(br, engine, phone, url){
  cur = `${engine}・相簿・${phone ? "手機 390" : "電腦 1440"}`;
  console.log("\n" + cur);
  const opt = {viewport: phone ? {width: 390, height: 844} : {width: 1440, height: 900}, hasTouch: phone};
  if (phone && engine === "chromium") opt.isMobile = true;
  const ctx = await br.newContext(opt), p = await ctx.newPage(), errs = [];
  p.on("pageerror", e => errs.push(e.message));
  p.on("console", m => { if (m.type() === "error") errs.push(m.text()); });
  try {
    await p.goto(url); await p.waitForSelector(".wall .ph", {timeout: 30000}); await p.waitForTimeout(3000);   // 開場跑完
    const rec = () => p.evaluate(() => { window.__F = []; clearInterval(window.__R); window.__R = setInterval(() => {   // 每 8 毫秒量一次（跟 R04 一樣用計時器，不是畫面動畫）
      const lb = document.querySelector(".lb"), s = lb && lb.querySelector(".slide.cur"), z = s && s.firstChild;
      if (z && getComputedStyle(lb).visibility !== "hidden") {   // 看得到的那塊＝照片在畫面上的範圍扣掉 clip-path 裁掉的
        const r = z.getBoundingClientRect(), k = r.width / (z.offsetWidth || 1), cp = getComputedStyle(z).clipPath || "none";
        let v = [0, 0, 0, 0];
        if (cp.startsWith("inset(")) { const n = cp.slice(6).split("round")[0].match(/-?[\d.]+/g).map(Number); v = [n[0], n[1] ?? n[0], n[2] ?? n[0], n[3] ?? n[1] ?? n[0]]; }
        window.__F.push({c: [r.left + v[3] * k, r.top + v[0] * k, r.right - v[1] * k, r.bottom - v[2] * k], sq: Math.abs((r.width / r.height) / (z.offsetWidth / z.offsetHeight) - 1)}); }
      if (window.__F.length >= 300) clearInterval(window.__R); }, 8); });
    const got = () => p.evaluate(() => { clearInterval(window.__R); return window.__F; });
    const left = () => p.evaluate(() => { const z = document.querySelector(".lb .slide.cur .zw"), cp = z ? getComputedStyle(z).clipPath : "none";
      return {lb: document.querySelectorAll(".lb").length, clip: !!cp && cp !== "none" && !/^inset\(0(px)?( 0(px)?)*( round 0(px)?( 0(px)?)*)?\)$/.test(cp), gone: document.querySelectorAll(".gone").length, lbo: document.querySelectorAll(".lbo").length}; });
    const clean = s => !s.lb && !s.gone && !s.lbo;
    const box = async k => { const t = p.locator(".wall .ph").nth(k); await t.scrollIntoViewIfNeeded(); await p.waitForTimeout(700);
      return {t, r: await t.evaluate(e => { const r = e.getBoundingClientRect(), im = e.querySelector("img.hi") || e.querySelector("img"); return [r.left, r.top, r.right, r.bottom, im && im.naturalWidth ? im.naturalWidth / im.naturalHeight : 0]; })}; };
    const off = (c, r) => c ? Math.max(...c.map((v, k) => Math.abs(v - r[k]))) : 999;
    const go = async t => { if (phone) await t.tap(); else await t.click(); };
    for (const [m, zoom] of [["一般照片牆", 0], ["小方格（照片被裁過）", 1]]) {
      if (zoom) { await p.keyboard.press("-"); await p.waitForTimeout(900); }
      const {t, r} = await box(6);
      if (zoom && !(r[4] && Math.abs((r[2] - r[0]) / (r[3] - r[1]) / r[4] - 1) > .1)) skip("L01", `${m}：格子真的有裁`, "格子跟照片比例一樣");
      await rec(); await go(t); await p.waitForTimeout(1300);
      let F = await got();
      ok("L01", `${m}：長大的第一格就是格子的形狀`, F.length && off(F[0].c, r) <= 2, F.length ? off(F[0].c, r).toFixed(1) + " px" : "沒有大圖");
      ok("L01", `${m}：長大途中照片沒有變形`, F.length && Math.max(...F.map(f => f.sq)) <= .01, F.length ? (Math.max(...F.map(f => f.sq)) * 100).toFixed(2) + "%" : "");
      let s = await left();
      ok("L01", `${m}：長大完照片沒有裁切`, s.lb === 1 && !s.clip, JSON.stringify(s));
      await rec(); await p.keyboard.press("Escape"); await p.waitForTimeout(1100);
      F = await got(); s = await left();
      ok("L01", `${m}：縮回去最後一格是格子的形狀`, F.length && off(F[F.length - 1].c, r) <= 2.5, F.length ? off(F[F.length - 1].c, r).toFixed(1) + " px" : "沒有畫面");
      ok("L01", `${m}：縮回途中照片沒有變形`, F.length && Math.max(...F.map(f => f.sq)) <= .01, F.length ? (Math.max(...F.map(f => f.sq)) * 100).toFixed(2) + "%" : "");
      ok("L01", `${m}：收完沒有殘留（大圖、外框、空著的格子）`, clean(s), JSON.stringify(s));
    }
    const {t} = await box(6);
    await go(t); await p.waitForTimeout(120); await p.keyboard.press("Escape"); await p.waitForTimeout(1300);
    ok("L01", "長大到一半就關：收乾淨", clean(await left()), JSON.stringify(await left()));
    await go(t); await p.waitForTimeout(1300);
    if (!phone) {
      const zoom = await p.evaluate(async () => {
        const stage = document.querySelector(".lb .stage"), z = stage.querySelector(".cur .zw");
        const width = z.offsetWidth;
        let grew = false, scaled = false;
        for (const deltaY of [-200, 240]) {
          stage.dispatchEvent(new WheelEvent("wheel", {clientX:720, clientY:450, deltaY}));
          const start = performance.now();
          do {
            await new Promise(requestAnimationFrame);
            grew ||= z.offsetWidth > width;
            scaled ||= getComputedStyle(z).transform !== "none";
          } while (performance.now() - start < 700);
        }
        return {grew, scaled, reset:z.offsetWidth === width};
      });
      ok("L01", "滾輪縮放全程調整實際尺寸並回到原寬", zoom.grew && !zoom.scaled && zoom.reset, JSON.stringify(zoom));
    }
    const more = p.locator(".lb [data-more]");
    await go(more);
    ok("L01", "更多選單已展開", await more.getAttribute("aria-expanded") === "true");
    const tapAt = (x, y) => phone ? p.touchscreen.tap(x, y) : p.mouse.click(x, y);
    await tapAt(phone ? 195 : 720, phone ? 420 : 450); await p.waitForTimeout(600);
    ok("L01", "大圖選單開著點照片：只關選單，按鈕還在、照片還開著", await more.getAttribute("aria-expanded") === "false" && await p.locator(".lb:not(.bare)").count() === 1, await p.locator(".lb").getAttribute("class").catch(() => "大圖關了"));
    await go(more); await p.waitForTimeout(300);
    await p.keyboard.press("i"); await p.waitForTimeout(500);
    ok("L01", "直接開資訊會收起更多選單", await p.locator(".lb.info:not(.mo)").count() === 1 && !await p.locator(".lbm").isVisible());
    await p.keyboard.press("Escape"); await p.waitForTimeout(500);
    await go(more);
    await p.keyboard.press("ArrowRight"); await p.waitForTimeout(900);
    ok("L01", "換張後選單收起", await more.getAttribute("aria-expanded") === "false" && !await p.locator(".lbm").isVisible());
    const r7 = await p.locator(".wall .ph").nth(7).evaluate(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; });
    await rec(); await p.keyboard.press("Escape"); await p.waitForTimeout(1300);
    const F = await got(), s = await left();
    ok("L01", "換到下一張再關：縮回下一張的格子、收乾淨", F.length && off(F[F.length - 1].c, r7) <= 2.5 && clean(s), (F.length ? off(F[F.length - 1].c, r7).toFixed(1) + " px " : "") + JSON.stringify(s));
    {   // 照片牆的選單：往下捲再往回捲一點，上面那列才會出來
      await p.evaluate(() => { const e = document.querySelectorAll(".wall .ph")[3]; scrollTo(0, Math.max(innerHeight, e.getBoundingClientRect().top + scrollY - innerHeight * .3)); }); await p.waitForTimeout(500); await p.evaluate(() => scrollBy(0, -60)); await p.waitForTimeout(900);
      const mb = p.locator(".bar.on :is([data-bmore],[data-lang]):visible").first(), M = p.locator(".kmenu:not([inert])"), B = p.locator(".lb");
      const at = () => p.evaluate(() => { const r = [...document.querySelectorAll(".wall .ph")].map(e => e.getBoundingClientRect()).find(r => r.top > 90 && r.bottom < innerHeight - 10 && r.left < innerWidth * .4); return r && [r.left + r.width / 2, r.bottom - Math.min(60, r.height / 2)]; });
      if (!await mb.count() || !await at()) skip("L01", "照片牆選單開著點照片", await p.evaluate(() => `${document.querySelector(".bar").className}、捲到 ${Math.round(scrollY)}／${document.documentElement.scrollHeight}`));
      else {
        await go(mb); await p.waitForTimeout(500); const on = await M.count(); await tapAt(...await at()); await p.waitForTimeout(900);
        ok("L01", "照片牆選單開著點照片：只關選單，不會順便打開照片", on === 1 && !await M.count() && !await B.count(), `選單 ${on}→${await M.count()}、大圖 ${await B.count()}`);
        await tapAt(...await at()); await p.waitForTimeout(1300); ok("L01", "選單關掉後再點照片：照樣打開", await B.count() === 1); await p.keyboard.press("Escape"); await p.waitForTimeout(1200);
      }
    }
  } catch (e) { ok("L01", "流程跑完", false, e.message.split("\n")[0]); }
  ok("L01", "主控台沒有錯誤", !errs.length, errs.join(" | ").slice(0, 300));
  await ctx.close();
}

async function safetyFlow(br, url, own){
  if (want("S01")) {
    cur = "chromium・android・手機・S01";
    console.log("\n" + cur);
    const o = await open(br, "chromium", "phone", "light", url, {list: true}), {p, reqs} = o;
    await openInfo(p, "大阪", true);
    const rmReq = () => reqs.filter(r => /\/api\/peer\b/.test(r.url) && /"remove"/.test(r.body));
    await tap(p, ".scr:not(.gone) [data-rmhost]", true); await p.waitForTimeout(500);
    const btns = await p.$$eval("#layer .veil:not(.closing) .btns button", b => b.map(x => x.textContent.trim()));
    ok("S01", "移除主機的視窗有「取消」和「移除」", btns.includes("取消") && btns.includes("移除"), btns.join("、"));
    await tap(p, "#layer .veil [data-r='0']", true); await p.waitForTimeout(600);
    ok("S01", "按取消：視窗關掉、沒送出", (await look(p)).dialogs === 0 && rmReq().length === 0, String(rmReq().length));
    await tap(p, ".scr:not(.gone) [data-rmhost]", true); await p.waitForTimeout(500);
    await p.touchscreen.tap(195, 60); await p.waitForTimeout(600);
    ok("S01", "點旁邊：關掉、沒送出", (await look(p)).dialogs === 0 && rmReq().length === 0);
    await tap(p, ".scr:not(.gone) [data-rmhost]", true); await p.waitForTimeout(500);
    await p.goBack(); await p.waitForTimeout(600); let s = await look(p);
    ok("S01", "返回手勢：只關視窗、沒送出、還在主機資訊", s.dialogs === 0 && rmReq().length === 0 && s.title === "主機資訊", JSON.stringify(s));
    await tap(p, ".scr:not(.gone) [data-navback]", true); await settle(p);
    await openInfo(p, "東京", true);
    await tap(p, ".scr:not(.gone,.under) .qa[data-reboot]", true); await p.waitForTimeout(500);
    const rb = await p.$$eval("#layer .veil:not(.closing) .btns button", b => b.map(x => x.textContent.trim()));
    ok("S01", "重新開機的視窗也有「取消」", rb.includes("取消"), rb.join("、"));
    await tap(p, "#layer .veil [data-r='0']", true); await p.waitForTimeout(600);
    ok("S01", "重新開機按取消：沒送出", reqs.filter(r => /\/api\/reboot/.test(r.url)).length === 0);
    if (own) {
      await tap(p, ".scr:not(.gone) [data-navback]", true); await settle(p);
      await openInfo(p, "大阪", true);
      await tap(p, ".scr:not(.gone) [data-rmhost]", true); await p.waitForTimeout(500);
      const ok1 = p.locator("#layer .veil [data-r='1']");
      await ok1.tap(); await ok1.tap({force: true, timeout: 500}).catch(() => {});
      await p.waitForTimeout(2500); s = await look(p);
      const rq = rmReq();
      ok("S01", "按移除（連按兩下）：只送一次、送的是大阪", rq.length === 1 && /大阪/.test(rq[0] ? rq[0].body : ""), JSON.stringify(rq));
      ok("S01", "移除後自己回到主機分頁、大阪不見了", s.title === "哨站" && await p.locator(rowSel("大阪")).count() === 0, JSON.stringify(s));
    } else skip("S01", "真的移除一台", "用的是外面的哨兵，不改資料");
    ok("S01", "主控台沒有錯誤", !o.errs.length, o.errs.join(" | ").slice(0, 300));
    await o.ctx.close();
  }
  if (want("F03")) {
    cur = "chromium・desktop・電腦・F03";
    console.log("\n" + cur);
    const o = await open(br, "chromium", "desk", "light", url, {list: true}), {p} = o;
    await openInfo(p, "東京", false);
    await p.route("**/api/all*", r => r.fulfill({status: 502, body: "bad gateway"}));
    await p.waitForTimeout(21000);
    let st = await p.evaluate(() => ({lost: document.documentElement.classList.contains("lost"), t: (document.querySelector(".dcol .prof .pn") || {}).textContent}));
    ok("F03", "主機 502 超過 15 秒：標出連線中斷、畫面還在原本那台", st.lost && st.t === "東京測試主機", JSON.stringify(st));
    await p.unroute("**/api/all*"); await p.waitForTimeout(6500);
    st = await p.evaluate(() => ({lost: document.documentElement.classList.contains("lost"), t: (document.querySelector(".dcol .prof .pn") || {}).textContent}));
    ok("F03", "恢復後自己接回來、還在原本那台", !st.lost && st.t === "東京測試主機", JSON.stringify(st));
    await p.route("**/api/all*", r => r.abort("connectionrefused")); await p.waitForTimeout(4000);
    ok("F03", "斷線時沒有跳錯誤、畫面還在", await p.locator(".dcol .prof .pn").count() === 1);
    await p.unroute("**/api/all*");
    await p.route("**/api/all*", r => r.fulfill({status: 401, body: "{}"})); await p.waitForTimeout(7000);
    ok("F03", "登入過期（401）：換成登入畫面", await p.locator("#tok").count() === 1);
    await p.unroute("**/api/all*");
    ok("F03", "主控台沒有預期外的錯誤", !o.errs.filter(e => !/502|401|Failed to load resource|ERR_CONNECTION_REFUSED/.test(e)).length, o.errs.join(" | ").slice(0, 300));
    await o.ctx.close();
  }
}

(async () => {
  const fx = await fixture();
  const t0 = Date.now();
  try {
    for (const engine of ENGINES) {
      let br;
      try { br = await launch(engine); } catch(e) { cur = engine; skip("ALL", `${engine} 全部`, "瀏覽器打不開：" + e.message.split("\n")[0]); continue; }
      for (const size of SIZES) for (const theme of THEMES) {
        const phone = size === "phone";
        cur = `${engine}・${{phone: "手機 390", tab: "平板 1180", desk: "電腦 1440"}[size]}・${theme === "dark" ? "深色" : "淺色"}`;
        console.log("\n" + cur);
        const o = await open(br, engine, size, theme, fx.url);
        try {
          if (phone) await phoneFlow(o, engine, fx.url); else await deskFlow(o, engine, size, fx.url);
          if (theme === THEMES[0] && (want("R01") || want("R02") || want("R03") || want("R04") || want("R05") || want("R06") || want("R07"))) await refreshFlow(o, engine, phone);
          if (theme === THEMES[0] && (want("B01") || want("B02"))) await boardFlow(o, phone, size);
        } catch (e) { ok("RUN", "流程跑完", false, e.message.split("\n")[0]); }
        ok("RUN", "主控台沒有錯誤", !o.errs.length, o.errs.join(" | ").slice(0, 300));
        await o.ctx.close();
        if (theme === THEMES[0] && want("U06")) try { await slowFlow(br, engine, size, theme, fx.url); } catch (e) { ok("RUN", "流程跑完", false, e.message.split("\n")[0]); }
      }
      if (want("L01")) { if (fx.album) for (const size of SIZES.filter(x => x !== "tab")) await albumFlow(br, engine, size === "phone", fx.album); else { cur = engine; skip("L01", "相簿看大圖", "用的是外面的哨兵，沒有測試相簿"); } }
      await br.close();
    }
    if (want("S01") || want("F03")) {   // 會移除一台測試主機：放在所有引擎都跑完之後
      const br = await launch("chromium");
      try { await safetyFlow(br, fx.url, fx.own); } catch (e) { ok("RUN", "流程跑完", false, e.message.split("\n")[0]); }
      await br.close();
    }
  } finally { await fx.stop(); }
  const pass = results.filter(r => r.pass === true).length, fail = results.filter(r => r.pass === false), nr = results.filter(r => r.pass === null).length;
  console.log(`\n通過 ${pass}、失敗 ${fail.length}、沒跑 ${nr}（${Math.round((Date.now() - t0) / 1000)} 秒）`);
  for (const f of fail) console.log(`  ✗ [${f.ctx}] ${f.id} ${f.name}：${f.info}`);
  if (process.env.E2E_JSON) fs.writeFileSync(process.env.E2E_JSON, JSON.stringify(results, null, 1));
  process.exit(fail.length ? 1 : 0);
})();
