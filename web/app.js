const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function store(k, v){ try { if (v === undefined) return localStorage.getItem(k) || ""; v ? localStorage.setItem(k, v) : localStorage.removeItem(k); } catch(e){ return ""; } }
const KEY = "vps-sentinel-token";
/* 從主畫面打開（沒有網址列）：手機分頁列浮在下面；瀏覽器裡放上面（style.css 的 .full） */
if (navigator.standalone || matchMedia("(display-mode: standalone)").matches)
  document.documentElement.classList.add("full");
/* iPhone、iPad：點到不是按鈕的東西（例如標題列、IP）時，Safari 只在「上面有人在聽點擊」才送 click，
   掛在 document 上的不算（WebKit 實測：點主機標題列打不開主機資訊）。所以每個直接放在 body 下的區塊都掛一個空的 */
(function(){
  const nop = () => {}, tag = el => { if (el.nodeType === 1 && !el._tapOk) { el._tapOk = 1; el.addEventListener("click", nop); } };
  const go = () => { [...document.body.children].forEach(tag); new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(tag))).observe(document.body, {childList:true}); };
  document.body ? go() : addEventListener("DOMContentLoaded", go);
})();
/* 登入狀態：勾「30 天內不用再登入」存在這台裝置 30 天；沒勾的話關掉瀏覽器（或 App）就要重新登入 */
const DAY30 = 30 * 86400000;
function sstore(k, v){ try { if (v === undefined) return sessionStorage.getItem(k) || ""; v ? sessionStorage.setItem(k, v) : sessionStorage.removeItem(k); } catch(e){ return ""; } }
function getTok(){
  if (window._tok) return window._tok;
  const t = store(KEY);
  if (t) {
    const exp = +store(KEY + "-exp");
    if (!exp) store(KEY + "-exp", String(Date.now() + DAY30));      // 舊版存的：從現在開始算 30 天
    else if (exp < Date.now()) { store(KEY, ""); store(KEY + "-exp", ""); return sstore(KEY) === "1" ? "cookie" : sstore(KEY) || ""; }
    return t === "1" ? "cookie" : t;
  }
  const s = sstore(KEY);
  return s === "1" ? "cookie" : s || "";
}
function setTok(t, remember){
  if (remember === undefined) remember = !!store(KEY) || !sstore(KEY);   // 換密碼時：維持原本的記住方式和期限
  else store(KEY + "-exp", remember && t ? String(Date.now() + DAY30) : "");
  const mark = t ? (t === "cookie" || /^vss_/.test(t) ? "1" : "") : "";  // 真實登入鑰匙改由主機 HttpOnly Cookie 保存，瀏覽器儲存區只留登入旗標
  store(KEY, remember ? mark : ""); sstore(KEY, remember ? "" : mark);
  if (!t) store(KEY + "-exp", "");
  window._tok = t && !mark ? t : "";
}
/* 連不上主機時（例如主機正在重新啟動），瀏覽器給的錯誤是英文，換成看得懂的中文 */
/* 換密碼、關 PIN 碼這類動作：主機回「要先確認是你」時，先問 PIN 碼／手機金鑰／密碼，再帶著答案送一次 */
const api = async (path, opt) => {
  const go = o => fetch(path, o).catch(() => { throw new Error("連線失敗，請稍後再試"); });
  const r = await go(opt);
  if (r.status !== 403 || !opt || !opt.headers) return r;
  const d = await r.clone().json().catch(() => ({}));
  return d.recheck && await recheckAsk(a => go({...opt, headers:{...opt.headers, "X-Recheck": b64j(a)}})) || r;
};
const b64j = o => btoa(unescape(encodeURIComponent(JSON.stringify(o)))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
if (window._t0) { window._t0_keep = true; setTok(window._t0, true); window._t0 = ""; }   // 網址上的密碼已經在 index.html 最前面拿掉了

/* ═════════ 圖示 ═════════ */
/* 圖示：一律用共用圖示系統（web/icons.js 的 ICONS，Sentinel Icon Kit）。
   這裡只是「程式裡的短名字 → 圖示系統的名字」對照，程式各處照舊寫 I("cloud")；新增圖示先加到 icons.js 再到這裡對照 */
const PMAP = {
  cpu:"cpu", mem:"memory", disk:"storage", down:"arrow-down", up:"arrow-up", load:"activity", box:"container", info:"info", gauge:"gauge",
  net:"network", trend:"analytics", month:"calendar-chart", bell:"notification", layers:"layers", flag:"flag", alert:"alert-circle", gear:"settings",
  devices:"devices", logout:"logout", edit:"edit", more:"more", ext:"external", cloud:"cloud-drive", search:"search", key:"key", pin:"pin-code",
  archive:"backup-archive", finger:"fingerprint", sun:"sun", quote:"quote", plus:"plus", minus:"minus", trash:"delete", full:"fullscreen",
  share:"share", link:"link", chev:"chevron-down", back:"arrow-back", check:"check", home:"home", tools:"grid", log:"history", x:"close",
  warn:"alert", ok:"check-circle", chk:"check", bang:"exclaim", upd:"refresh-sync", shield:"shield-check", dl:"remote-download", upl:"upload",
  qr:"qr-code", plug:"plug", clock:"clock", lock:"lock", reset:"reset", radar:"radar", user:"user", ban:"ban", lockok:"lock-check", power:"power",
  loc:"locate", mpin:"map-pin", plane:"plane", tack:"pin", noad:"ad-block", anchor:"anchor", album:"photo-album", folder:"folder", chat:"chat", heart:"heart",
  look:"palette", music:"music", note:"encrypted-notes", off:"dot-offline", server:"servers", palette:"palette", copy:"copy", srv:"servers",
  moon:"moon", menu:"menu", filter:"filter", hostadd:"host-add", stop:"stop", play:"play", pause:"pause", prv:"user-private", phlk:"phone-lock"};
const P = Object.fromEntries(Object.entries(PMAP).map(([k, v]) => [k, ICONS[v]]));
const I = n => { if (!PMAP[n]) console.error("沒有這個圖示：" + n); return icon(PMAP[n]); };   // 名字打錯：主控台會報錯（ui_e2e 會抓到）

/* ═════════ 個人設定（存在這台裝置） ═════════ */
const DEF = {theme:"auto", accent:"blue", tone:"soft", motion:true, size:"m", refresh:5,
  show:{chart:true, net:true, items:true, info:true, flag:true, traffic:true, weather:true, quote:true}};
let PREF = (() => { try { const p = JSON.parse(store("vps-prefs") || "{}"); if (p.accent === "flag") p.accent = "rainbow";   /* 舊的「旗」換成彩虹 */ return {...DEF, ...p, show:{...DEF.show, ...(p.show||{})}}; } catch(e){ return JSON.parse(JSON.stringify(DEF)); } })();
const getP = k => k.split(".").reduce((o,x)=>o && o[x], PREF);
function setP(k, v){ const ks = k.split("."); let o = PREF; while (ks.length > 1) o = o[ks.shift()]; o[ks[0]] = v; store("vps-prefs", JSON.stringify(PREF)); }
const DARKQ = matchMedia("(prefers-color-scheme: dark)");
/* 只有一套介面（2026-12-03 使用者要求電腦手機一樣）：手機、平板、電腦長相和元件都相同，螢幕寬度（DESK）只決定幾欄；
   只有滑鼠才有的（指著變色、對話框右上的 ×）照 (hover:hover)／(pointer:fine) 自己出現。夠寬：左邊側欄＋兩欄；不夠寬：下面分頁列、一層一層 */
const SIDE = () => DESK.matches;
const ROOTS = ["home", "tools", "all", "set"];    // 四個分頁：主機、工具、紀錄、設定（2026-12-03 方案一：首頁和主機合成一個分頁）
function applyPrefs(){
  const h = document.documentElement, dark = PREF.theme === "dark" || (PREF.theme === "auto" && DARKQ.matches);
  h.dataset.mode = dark ? "dark" : "light"; h.dataset.accent = PREF.accent; h.dataset.tone = PREF.tone; h.dataset.motion = PREF.motion ? "on" : "off";
  h.style.setProperty("--zoom", {s:.92, m:1, l:1.1}[PREF.size] || 1);
  barTint();
}
/* 手機瀏覽器最上面那條的顏色：跟這一頁最上面一樣，交界才看不出接縫。換頁、換主題才重算（OKLCH 要先畫到 1 像素的小畫布上才拿得到 sRGB；標題列半透明，先畫底色再疊上去） */
let BARK = "";
function barTint(){
  const h = document.documentElement, b = document.querySelector("#frad") || document.querySelector("#fly") || document.querySelector("#app .scr:not(.gone,.under)>.tbar");
  const k = [h.dataset.mode, PREF.accent, PREF.tone, b && (b.id || b.className)].join("/"); if (k === BARK) return; BARK = k;
  let tc = h.dataset.mode === "dark" ? "#0b0d11" : "#f2f5f9";                       // 算不出來時的備用色
  try {
    const c = document.createElement("canvas").getContext("2d", {willReadFrequently:true});
    for (const e of [h, b]) if (e) { c.fillStyle = getComputedStyle(e).backgroundColor; c.fillRect(0, 0, 1, 1); }
    const d = c.getImageData(0, 0, 1, 1).data; if (d[3]) tc = "#" + [d[0], d[1], d[2]].map(v => v.toString(16).padStart(2, "0")).join("");
  } catch(e) {}
  document.querySelector('meta[name="theme-color"]').content = tc;
}
DARKQ.addEventListener("change", applyPrefs);
applyPrefs();

/* ═════════ 小工具 ═════════ */
const DESK = matchMedia("(min-width: 1024px)");
let LIST = [];
function size(b){ if(!b) return "0 B"; const u=["B","KB","MB","GB","TB"]; let i=0; while(b>=1024&&i<4){b/=1024;i++} return (b<10&&i?b.toFixed(1):Math.round(b))+" "+u[i]; }
const rate = b => size(b)+"/s";
function up(s){ const d=Math.floor(s/86400), h=Math.floor(s%86400/3600), m=Math.floor(s%3600/60);
  return d ? `${d} 天${h ? ` ${h} 小時` : ""}` : h ? `${h} 小時${m ? ` ${m} 分` : ""}` : `${m} 分鐘`; }   // 「15 天 0 小時」只寫「15 天」
const num = (v, d=0) => `<span class="num" data-v="${(+v).toFixed(d)}" data-d="${d}">${(+v).toFixed(d)}</span>`;
const keyOf = s => s.node || "@self";            // 這台自己用固定代號：改名後打開的頁面、選的主機都不會跑掉
const lvOf = s => ["ok","warn","bad"].includes(s.level) ? s.level : s.online ? "ok" : "bad";
const tier = p => p>=90 ? "b" : p>=75 ? "w" : "";
const STATE = {running:"執行中",exited:"已停止",restarting:"重啟中",paused:"暫停",created:"未啟動",dead:"故障",
  active:"執行中",inactive:"未執行",failed:"失敗",activating:"啟動中",unknown:"未知"};
let REGION; try { REGION = new Intl.DisplayNames(["zh-TW"], {type:"region"}); } catch(e) {}
const FLAGFAIL = {};
function flag(cc){
  if (!/^[A-Z]{2}$/.test(cc||"")) return "";
  const emo = String.fromCodePoint(...[...cc].map(c=>127397+c.charCodeAt(0)));
  if (FLAGFAIL[cc]) return `<span class="emoji">${emo}</span>`;
  return `<img class="flag" src="/flag/${cc.toLowerCase()}.png" alt="${emo}" title="${esc(regionOf(cc))}" data-cc="${cc}" decoding="async">`;  /* 外層 .fw 會留著，發光不會跑掉 */
}
/* 國旗抓不到：換成表情符號（網頁只跑登記過的程式，標籤上不能直接寫程式） */
document.addEventListener("error", e => {
  const im = e.target;
  if (!(im instanceof HTMLImageElement) || !im.classList.contains("flag") || !im.dataset.cc) return;
  FLAGFAIL[im.dataset.cc] = 1;
  im.outerHTML = `<span class="emoji">${esc(im.alt)}</span>`;
}, true);
const regionOf = cc => { try { return REGION && /^[A-Z]{2}$/.test(cc) ? REGION.of(cc) : cc; } catch(e) { return cc; } };   // 國家代碼打錯也不會讓整頁打不開
/* 地點：名稱裡已經有的國家、城市不再寫一次（「香港」不會寫成「香港／香港」，「日本」下面只寫「東京」） */
const place = s => { if (!s.geo) return ""; const n = String(s.name || "");
  return [s.geo.cc ? regionOf(s.geo.cc) : "", s.geo.city].filter(x => x && !(n && (n.includes(x) || x.includes(n)))).filter((x, i, a) => a.indexOf(x) === i).join(" "); };
function when(t){ const d=new Date(t*1000), now=new Date();
  const hm=d.toLocaleTimeString("zh-TW",{hour:"2-digit",minute:"2-digit",hour12:false});
  return d.toDateString()===now.toDateString() ? `今天 ${hm}` : `${d.getMonth()+1}/${d.getDate()} ${hm}`; }
/* 「3 分鐘前」「昨天 19:42」這種好讀的時間 */
function ago(t){
  const d = Date.now()/1000 - t, dt = new Date(t*1000), now = new Date();
  const hm = dt.toLocaleTimeString("zh-TW",{hour:"2-digit",minute:"2-digit",hour12:false});
  if (d < 45) return "剛剛";
  if (d < 3570) return `${Math.max(1, Math.round(d/60))} 分鐘前`;
  if (d < 3600) return "1 小時前";
  if (d < 6*3600) return `${Math.floor(d/3600)} 小時前`;
  if (dt.toDateString() === now.toDateString()) return `今天 ${hm}`;
  const y = new Date(now); y.setDate(now.getDate()-1);
  if (dt.toDateString() === y.toDateString()) return `昨天 ${hm}`;
  return `${dt.getMonth()+1}/${dt.getDate()} ${hm}`;
}
const seen = s => s.last_seen ? `最後連上：${ago(s.last_seen)}` : "";
function avatar(s){
  const f = PREF.show.flag && s.geo ? flag(s.geo.cc) : "";
  const lv = lvOf(s), tip = {ok:"", warn:"需要留意", bad:"出問題了"}[lv];
  const inner = f ? `<span class="fw">${f}</span>` : `<span class="fw round"><span class="letter">${esc([...(s.name||"?")][0])}</span></span>`;
  return `<div class="avatar ${lv}" title="${tip}">${inner}</div>`;
}
const safeUrl = u => /^https?:\/\/[^\s"'<>]+$/i.test(u || "") ? u : "";
const linksOf = s => (s.links || (s.panel ? [{name:"管理後台", url:s.panel}] : []))
  .map(x => x.fixed && s.cloud ? {...x, url: cloudHref(s.cloud), sso: keyOf(s)} : x).filter(x => safeUrl(x.url));   // 雲端硬碟：點了用一次性登入票打開
/* 雲端硬碟：每次打開都要先驗證 PIN 碼、手機金鑰或密碼，過了主機才給一次性登入票（用表單送出，不放在網址上） */
const cloudHref = c => c.url;
const ssoAttr = s => s.cloud ? ` data-sso="${esc(keyOf(s))}"` : "";
function cloudSubmit(t, target){
  const f = document.createElement("form"), i = document.createElement("input");
  Object.assign(f, {method: "post", action: t.login, target, rel: "noopener noreferrer", hidden: true});
  Object.assign(i, {type: "hidden", name: "t", value: t.ticket});
  f.append(i); document.body.append(f); f.submit(); f.remove();
}
async function openCloud(s, here){
  if (!s || !s.cloud) return;
  const has = await pkCall("/api/passkey-login", {action:"has"}).catch(() => ({}));
  const t = await pinAsk({title: "打開雲端硬碟", sub: s.name, icon: "cloud", pin: !!has.pin, passkey: PK_OK && !!has.has,
    send: c => pkCall("/api/cloud-open", {...c, node: s.node || ""}, 1)});
  if (!t || !t.ticket || !safeUrl(t.login)) return;
  if (here) return cloudSubmit(t, "_self");
  const w = window.open("", "vscloud");                 // 驗證完馬上開新分頁；被瀏覽器擋下來就給一顆按鈕再按一次
  if (w) return cloudSubmit(t, "vscloud");
  modal({icon: ICO.cloud[1], cls: "cloud", title: "雲端硬碟", text: "驗證好了", ok: "打開"}).then(go => { if (go) cloudSubmit(t, "_blank"); });
}
document.addEventListener("click", e => {
  const a = e.target.closest && e.target.closest("a[data-sso]");
  if (!a || e.button !== 0) return;
  e.preventDefault();
  onceClick(a, () => openCloud(LIST.find(x => keyOf(x) === a.dataset.sso)));
}, true);
const linkSt = x => x.up === false ? x.err || "連不上" : x.up ? `${x.ms} 毫秒` : x.err ? "確認中…" : "還沒檢查";
/* 連結的訊號格：越快格數越多，打不開是一格紅的 */
const linkSig = x => { const n = x.up === false ? 1 : x.up ? (x.ms < 200 ? 3 : x.ms < 600 ? 2 : 1) : 0, c = x.up === false ? "bad" : x.up ? "ok" : "";
  return `<span class="sig ${c}" title="${x.up === false ? "打不開" : x.up ? "正常" : ""}">${[0, 1, 2].map(i => `<i${i < n ? ' class="on"' : ""}></i>`).join("")}</span>`; };
/* 主機名稱旁的「⋯」：編輯、重新開機、移除（雲端硬碟、下載、連結都在「工具」） */
/* 處理器、記憶體、主要磁碟的百分比下面的大數字已經有了，提示只寫發生什麼事 */
function noDup(s, p){
  const d0 = disk0(s);
  return p.replace(/^處理器持續偏高 \d+(\.\d+)?%$/, "處理器持續偏高").replace(/^記憶體 \d+(\.\d+)?%$/, "記憶體快用完了")
    .replace(/^磁碟 (\S+) 剩下不多（\d+(\.\d+)?%）$/, (m, path) => d0 && d0.path === path ? "磁碟快滿了" : m);
}
/* 處理器、記憶體、主要磁碟的問題：主機頁上那一格已經變紅，紅條就不再寫一次 */
function tileKey(s, p){
  p = String(p); if (/^處理器持續偏高 /.test(p)) return "cpu"; if (/^記憶體 \d/.test(p)) return "mem";
  const m = p.match(/^磁碟 (\S+) 剩下不多/), d0 = disk0(s); return m && d0 && d0.path === m[1] ? "disk" : "";
}
const tileProb = s => Object.fromEntries((s.problems || []).map(p => [tileKey(s, p), 1]).filter(x => x[0]));
/* 狀況改成小膠囊：圖示＋名稱，壞掉的加紅叉（完整的句子放在 title，滑鼠指著、讀屏都看得到）；認不得的照原句 */
const ALX = `<i class="alx">${I("x")}</i>`, ALB = `<i class="alx">${I("bang")}</i>`;
const ALC = [
  [/^處理器持續偏高/, "cpu", () => "偏高"], [/^記憶體/, "mem", () => "快用完"],
  [/^磁碟 (\S+) 剩下不多（(\d+)/, "disk", m => `${m[1]} ${m[2]}%`], [/^磁碟快滿了$/, "disk", () => "快滿"],
  [/^容器 (.+) 停止$/, "box", m => esc(m[1]) + ALX], [/^容器 (.+) 不健康$/, "box", m => esc(m[1]) + ALB],
  [/^服務 (.+) 沒在執行$/, "gear", m => esc(m[1]) + ALX], [/^「(.+)」打不開$/, "link", m => esc(m[1]) + ALX],
  [/^「(.+)」的安全憑證過期了$/, "key", m => esc(m[1]) + ALX], [/^「(.+)」的安全憑證 (\d+) 天後到期$/, "key", m => `${esc(m[1])} <b>${m[2]} 天</b>`],
  [/^本月流量已經用完$/, "month", () => "用完" + ALX], [/^本月流量已用 (\d+)%$/, "month", m => `<b>${m[1]}%</b>`], [/^本月流量預計會超過/, "month", () => "會超過"],
  [/^需要重新開機$/, "power", () => "要重開"], [/^雲端硬碟快滿了（(\d+)/, "cloud", m => `<b>${m[1]}%</b>`],
  [/^IPv6 連不出去$/, "net", () => "IPv6" + ALX], [/^IPv6 位址不見了$/, "net", () => "IPv6 不見"],
  [/^(\d+) 個安全更新$/, "shield", m => `<b>${m[1]}</b>`], [/^(\d+) 天沒有成功備份$/, "archive", m => `<b>${m[1]} 天</b>`], [/^備份還沒成功過$/, "archive", () => "沒成功過"],
  [/^SSH 允許空密碼登入$/, "key", () => "SSH 空密碼" + ALX], [/^root 能用密碼登入 SSH$/, "key", () => "root 密碼" + ALX],
  [/^SSH 能用密碼登入$/, "key", () => "SSH 密碼"],
  [/^AdGuard Home 停了$/, "noad", () => "AdGuard" + ALX], [/Oracle|太閒/, "cpu", () => "太閒"]];
function alChip(p, cls, key){
  for (const [re, ic, f] of ALC) { const m = p.match(re); if (m) return `<span class="alert ${cls}" data-key="${key}" title="${esc(p)}">${I(ic)}<span>${f(m)}</span></span>`; }
  return `<span class="alert ${cls} long" data-key="${key}">${I(cls === "bad" ? "warn" : "alert")}<span>${esc(p)}</span></span>`;
}
function alerts(s, inTile, skip){
  const k = t => esc(String(t).replace(/^\d+\s*|\s*[（(]?\d+(\.\d+)?\s*%[）)]?$/g, ""));   // 只拿掉會變的數字，名稱裡的數字要留（app-1、app-2 是兩件事）
  const al = (s.problems||[]).filter(p => !(inTile && tileKey(s, p)) && String(p) !== skip).map(p => noDup(s, String(p))).map(p => alChip(p, "bad", "b:" + k(p)))
    .concat((s.notices||[]).filter(p => String(p) !== skip).map(p => alChip(String(p), "warn", "w:" + k(p))));   // skip：主機卡標題列已經寫了的那一件，不再放一顆膠囊
  return al.length ? `<div class="alerts" data-key="al" data-keyed>${al.join("")}</div>` : "";
}
function itemsOf(s){
  const items = [];
  (s.containers||[]).forEach(c=>{
    const st = /unhealthy/.test(c.status) ? "bad" : c.state==="running" ? "ok"
      : (c.state==="created" || c.state==="paused" || /Exited \(0\)/.test(c.status)) ? "off" : "bad";
    const g = c.project || "", short = g && c.name.startsWith(g + "-") ? c.name.slice(g.length + 1) : c.name;
    items.push({n:c.name, sn:short, g, st, s:STATE[c.state]||c.state, t:"容器"});
  });
  const rank = {bad:0, ok:1, off:2};
  items.sort((a, b) => (a.g === b.g ? 0 : !a.g ? 1 : !b.g ? -1 : a.g.localeCompare(b.g)) || rank[a.st] - rank[b.st] || a.sn.localeCompare(b.sn));
  (s.services||[]).forEach(v=>items.push({n:v.name, sn:v.name, g:"系統服務", st:v.state==="active"?"ok":"bad", s:STATE[v.state]||v.state, t:"服務"}));
  return items;
}
/* 版本、更新數量：小標籤（打勾＝已經是最新） */
const VOK = t => `<span class="vbs"><span class="vbd ok">${I("chk")}${t}</span></span>`;
/* 程式跟 GitHub 同步到哪一次（沒有版本號了，2026-12-04 使用者要求）：寫那次提交的日期時間；舊版主機還有版本號就照寫；short：側欄只寫日期 */
const revTxt = (x, short) => { const r = x && x.rev;
  if (r && r.t) { const d = new Date(r.t * 1000), md = `${d.getMonth() + 1}/${d.getDate()}`; return short ? `${md} 同步` : `同步到 ${md} ${hm(r.t)}`; }
  return x && x.version ? `版本 ${x.version}` : ""; };
function updateInfo(s){   // 一行講完：有幾個可以裝（安全性的橘色）・上次什麼時候更新
  const n = s.updates ? s.updates.total : 0, u = s.update, sec = s.updates ? s.updates.security : 0;
  if (u && u.running) return n ? `正在安裝 ${n} 個更新…` : `正在檢查更新…`;
  const out = [];
  if (s.updates) out.push(n ? `${n} 個可安裝${sec ? `，<span class="warn">${sec} 個是安全性更新</span>` : ""}` : "最新");
  if (u && u.last) out.push(u.last.ok ? `${when(u.last.time)} 更新過` : `<span class="bad">上次更新失敗</span>・${when(u.last.time)}`);
  return out.join("・");
}
/* 按鈕永遠是同一個樣子（只在進行中變淡、不能按），進度和結果都寫在左邊的說明文字 */
function updateBtn(s){
  const u = s.update, n = s.updates ? s.updates.total : 0;
  if (!u || !u.supported) return "";
  return `<button class="ubtn sm" data-update="${esc(s.node||"")}" data-label="${esc(s.name)}" data-n="${n}" ${u.running ? "disabled" : ""}>${I("upd").replace("<svg","<svg style=\"width:15px;height:15px\"")}檢查更新</button>`;
}
/* ═════════ 心情小語：問候下面一句，依時段挑；同一天同一時段固定同一句，自動更新時不會一直換 ═════════ */
const QUOTES = {
  night: ["夜深了，主機幫你顧著", "累了就先睡吧，明天再說", "今天辛苦了", "把煩惱留給明天的自己", "安靜的夜，適合好好休息",
    "星星都睡了，你也早點睡", "別熬太晚，身體最重要", "今天到這裡就很好了", "關上螢幕，讓眼睛休息一下", "好夢，明天見",
    "深夜的你，也值得被溫柔對待", "睡飽了，什麼都會順一點"],
  morning: ["新的一天，慢慢來就好", "先喝杯水，再開始今天", "今天也會是不錯的一天", "早晨的陽光是免費的", "深呼吸，出發吧",
    "給自己一個微笑再出門", "一步一步來，不用急", "今天的你，比昨天多懂一點", "吃個早餐，好好開始", "願今天事事順心",
    "早起的你很棒", "今天也要對自己好一點", "晴天雨天，都是好日子", "從一件小事開始就好"],
  noon: ["記得吃午餐", "休息一下，下午更有精神", "吃飽了再繼續", "伸個懶腰，轉轉脖子", "中午了，讓腦袋放空幾分鐘",
    "好好吃一頓，是對自己好", "喝點水，別只喝咖啡", "上午辛苦了", "曬曬太陽，充個電", "慢慢吃，不趕時間"],
  afternoon: ["下午茶時間到了", "累了就起來走一走", "再撐一下，快下班了", "來點甜的，心情會好", "眼睛酸了就看看遠方",
    "事情做不完也沒關係", "一杯咖啡，一點好心情", "今天已經過了一大半，你做得很好", "別忘了喝水", "放慢一點，效率反而更好",
    "給自己一點小獎勵", "窗外的天空看了嗎"],
  evening: ["今天辛苦了", "下班了，好好放鬆", "吃頓好的，犒賞自己", "把今天放下，晚上是你的", "跟喜歡的人說說話吧",
    "洗個熱水澡，舒服一下", "今天的不順，就留在今天", "聽首喜歡的歌", "晚上就別想工作了", "慢慢來，明天還有機會",
    "好好休息，才走得更遠", "今晚早點睡吧", "謝謝今天努力的自己", "晚風很舒服，出去走走也不錯"],
};
function quoteOf(h){
  const k = h < 5 ? "night" : h < 11 ? "morning" : h < 14 ? "noon" : h < 18 ? "afternoon" : "evening", L = QUOTES[k];
  const d = new Date(), seed = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}-${k}`;
  let x = 0; for (const c of seed) x = (x * 31 + c.charCodeAt(0)) >>> 0;
  return L[x % L.length];
}

/* ═════════ 天氣：問候旁邊顯示目前位置的天氣和小提醒 ═════════ */
// 位置用瀏覽器定位（只取到小數點後 2 位，約 1 公里）；天氣問 Open-Meteo、縣市名稱問 BigDataCloud 的反查地名，都是免費、不用帳號，同一個位置的縣市只問一次。
// 前景每分鐘確認位置；座標沒變時，天氣每 30 分鐘更新。
const WXK = "vps-wx";
let WX = null, wxTimer = 0, wxRunId = 0;
const wxMem = () => { try { return JSON.parse(store(WXK) || "{}"); } catch(e) { return {}; } };
const WXV = 4;                                   // 舊版縣市可能和座標對不上，重新查一次
(() => { const m = wxMem(); if (m.data && m.data.v === WXV && Date.now() - m.dt < 3 * 3600e3) WX = m.data; })();
function wxWord(c, day){
  const W = [[0, day ? "☀️" : "🌙", "晴朗"], [1, day ? "🌤️" : "🌙", "大致晴朗"], [2, "⛅", "多雲"], [3, "☁️", "陰天"], [48, "🌫️", "有霧"],
    [57, "🌦️", "毛毛雨"], [61, "🌧️", "小雨"], [63, "🌧️", "下雨"], [67, "🌧️", "大雨"], [77, "🌨️", "下雪"],
    [81, "🌦️", "陣雨"], [82, "⛈️", "大陣雨"], [86, "🌨️", "陣雪"], [99, "⛈️", "雷雨"]];
  return W.find(([n]) => c <= n) || W[W.length - 1];
}
function wxTip(d){
  const c = d.current, code = c.weather_code, feel = c.apparent_temperature;
  if (code >= 95) return "外面在打雷，盡量待在室內";
  if ((code >= 51 && code <= 67) || (code >= 80 && code <= 82)) return "外面在下雨，出門記得帶傘";
  if ((code >= 71 && code <= 77) || code >= 85) return "外面在下雪，路面小心";
  const now = d.hourly.time.indexOf(c.time.slice(0, 14) + "00"), from = Math.max(0, now);
  const rain = d.hourly.precipitation_probability.slice(from + 1, from + 10).findIndex(p => p >= 50);
  if (rain >= 0) {
    const h = (+d.hourly.time[from + 1 + rain].slice(11, 13));
    const when = h < 5 ? "半夜" : h < 11 ? "早上" : h < 14 ? "中午" : h < 17 ? "下午" : h < 19 ? "傍晚" : "晚上";
    return `${when}可能下雨，出門帶把傘`;
  }
  if (feel >= 33) return "很熱，記得多喝水";
  if (c.is_day && Math.max(...d.hourly.uv_index.slice(from, from + 4)) >= 8) return "紫外線很強，注意防曬";
  if (feel <= 5) return "很冷，注意保暖";
  if (feel <= 12) return "有點涼，多穿一件";
  const hi = Math.round(d.daily.temperature_2m_max[0]), lo = Math.round(d.daily.temperature_2m_min[0]);
  if (hi - lo >= 10) return "早晚溫差大，帶件外套";
  return `今天 ${lo}–${hi}°，適合出門`;              // 沒有要特別注意的：至少給今天的溫度範圍
}
/* 縣市：用同一組座標（小數點後 2 位）問免費的反查地名服務，取第一層行政區（台灣是縣市、日本是都道府縣、美國是州）；查不到就不顯示 */
async function wxPlace(lat, lon){
  try {
    const r = await fetch(`https://api.bigdatacloud.net/data/reverse-geocode-client?latitude=${lat}&longitude=${lon}&localityLanguage=zh-Hant`, {signal: AbortSignal.timeout ? AbortSignal.timeout(8000) : undefined});
    if (!r.ok) return "";
    const d = await r.json();
    return String(d.principalSubdivision || d.city || d.countryName || "").slice(0, 24);
  } catch(e) { return ""; }
}
function wxRun(){
  clearTimeout(wxTimer);
  const id = ++wxRunId;
  if (!PREF.show.weather || !navigator.geolocation || document.hidden || !getTok()) return;
  wxTimer = setTimeout(wxRun, 60e3);
  const m = wxMem();
  if (m.deny && Date.now() - m.deny < 3 * 86400e3) return;     // 剛拒絕定位：3 天內不再問
  const isCurrent = () => id === wxRunId && !document.hidden && getTok();
  navigator.geolocation.getCurrentPosition(async p => {
    if (!isCurrent()) return;
    const lat = +p.coords.latitude.toFixed(2), lon = +p.coords.longitude.toFixed(2);
    const cached = m.lat === lat && m.lon === lon && m.data?.v === WXV;
    if (cached && Date.now() - m.dt < 30 * 60e3) return;
    if (!cached && WX) {
      WX = null;
      if (LIST.length) render(LIST);
    }
    if (!cached) store(WXK, "");
    try {
      const q = `latitude=${lat}&longitude=${lon}&current=temperature_2m,apparent_temperature,weather_code,is_day`
        + `&hourly=precipitation_probability,uv_index&daily=temperature_2m_max,temperature_2m_min&timezone=auto&forecast_days=2`;
      const r = await fetch("https://api.open-meteo.com/v1/forecast?" + q, {signal: AbortSignal.timeout ? AbortSignal.timeout(8000) : undefined});
      if (!r.ok) return;
      const d = await r.json(), c = d.current, [, icon, word] = wxWord(c.weather_code, c.is_day);
      if (!isCurrent()) return;
      const place = (cached && m.place) || await wxPlace(lat, lon);
      if (!isCurrent()) return;
      WX = {icon, word, t: Math.round(c.temperature_2m), tip: wxTip(d), place, v: WXV};
      store(WXK, JSON.stringify({lat, lon, place, data: WX, dt: Date.now()}));
      if (LIST.length) render(LIST);
    } catch(e) {}
  }, e => {
    if (!isCurrent() || e.code !== 1) return;
    store(WXK, JSON.stringify({deny: Date.now()}));
    WX = null;
    if (LIST.length) render(LIST);
  }, {timeout: 15000, maximumAge: 0});
}

/* ═════════ 曲線圖 ═════════ */
function pathOf(vals, W, H, max, xs){
  if (!vals || vals.length < 2) return null;
  const n = vals.length, y = v => H - Math.max(0, Math.min(v/max, 1)) * (H-4) - 2, x = i => xs ? xs[i] : i/(n-1)*W;
  const d = vals.map((v,i)=>`${i?"L":"M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return {line:d, area:`${d} L${W},${H} L${x(0).toFixed(1)},${H} Z`};
}
/* 換算成固定點數：點多就每段取平均（保留尖峰的一半高度），點少就線性補 */
function resample(v, n){
  if (!v || v.length < 2) return v;
  if (v.length === n) return v;
  const out = new Array(n);
  if (v.length > n) {
    const step = v.length / n;
    for (let i = 0; i < n; i++) {
      const a = Math.floor(i * step), b = Math.max(a + 1, Math.floor((i + 1) * step));
      let sum = 0, mx = -Infinity;
      for (let j = a; j < b; j++) { sum += v[j]; if (v[j] > mx) mx = v[j]; }
      out[i] = (sum / (b - a) + mx) / 2;
    }
  } else {
    for (let i = 0; i < n; i++) {
      const p = i * (v.length - 1) / (n - 1), a = Math.floor(p), f = p - a;
      out[i] = v[a] + ((v[a + 1] ?? v[a]) - v[a]) * f;
    }
  }
  return out;
}
/* 刻度用的整齊數字：1、2、5、10… */
function niceMax(v, bin){
  if (bin) { const u = Math.pow(1024, Math.max(0, Math.floor(Math.log(v) / Math.log(1024)))); return niceMax(v / u) * u; }
  const e = Math.pow(10, Math.floor(Math.log10(v))), f = v / e;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * e;
}
const CHD = {};                       // 每張曲線圖的原始資料（滑鼠移上去顯示數值用）
/* 30 分鐘的曲線固定 2N 個點（前 N 個是已經滑出左邊的舊資料）；24 小時、7 天固定 N 個點。
   30 分鐘的照時間放（新資料進來直接換成新的位置，不播動畫） */
function chart(id, series, o={}){
  const N = o.n || 180, raw = series, W = 600, H = o.h || 170, prev = CHD[id], t = o.t || [];
  const live = o.rg === "30m" && t.length >= 2;
  let xs = null;
  if (live) {
    const k = Math.min(N, t.length, ...series.map(s => (s.data || []).length)), tw = t.slice(-k), s1 = tw[0], span = (tw[k - 1] - s1) || 1;
    const old = prev && prev.rg === "30m" && prev.pre ? prev : null;
    // 已經滑出左邊的舊資料（上一次的左邊＋上一次畫面裡、這次切掉的），滑動時左邊才不會空一塊
    const ot = old ? old.pre.t.concat(old.t) : [], idx = ot.map((x, i) => x < s1 ? i : -1).filter(i => i >= 0).slice(-N);
    const pre = {t: idx.map(i => ot[i]), v: series.map((s, j) => { const ov = old ? old.pre.v[j].concat(old.ser[j] ? old.ser[j].data : []) : []; return idx.map(i => +ov[i] || 0); })};
    const pad = (a, n) => a.length >= n ? a.slice(-n) : Array(n - a.length).fill(a[0]).concat(a);
    const X = tt => (tt - s1) / span * W;
    xs = pad(pre.t.length ? pre.t.map(X) : [0], N).concat(pad(tw.map(X), N));
    series = series.map((s, j) => { const w = (s.data || []).slice(-k);
      return {...s, data: pad(pre.t.length ? pre.v[j] : [w[0]], N).concat(pad(w, N))}; });
    o._s = {s1, span, pre};
  } else series = series.map(s => ({...s, data: resample(s.data, N)}));   // 24 小時、7 天：N 個點鋪滿整張圖（以前前面多墊 N 個一樣的點，左半邊變成一條直線）
  const all = series.flatMap(s => (s.data || []).slice(-N));
  if (all.length < 4) return `<div class="wait" style="height:${H}px">收集資料中…</div>`;
  const max = o.max || (o.grid ? niceMax(Math.max(1, ...all) * 1.1, o.bin) : Math.max(1, ...all) * 1.2);
  if (o.t) CHD[id] = {t: o.t, ser: raw, fmt: o.fmt || (v => v), rg: o.rg, max, ...(o._s || {})};
  const yax = o.grid && o.fmt ? `<div class="yax">${[.25,.5,.75].map(f=>`<span style="top:${f*100}%">${o.fmt(max*(1-f))}</span>`).join("")}</div>` : "";
  let g = "";
  if (o.grid) for (const f of [.25,.5,.75]) g += `<line class="gl" x1="0" x2="${W}" y1="${(H*f).toFixed(1)}" y2="${(H*f).toFixed(1)}"/>`;
  const defs = series.map((s,i)=>`<linearGradient id="${id}${i}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:${s.color};stop-opacity:${o.fade??.16}"/><stop offset="1" style="stop-color:${s.color};stop-opacity:0"/></linearGradient>`).join("");
  const body = series.map((s,i)=>{ const p = pathOf(s.data, W, H, max, xs); if (!p) return "";
    return `<path d="${p.area}" fill="url(#${id}${i})"/><path d="${p.line}" fill="none" style="stroke:${s.color}" stroke-width="${o.sw||2.1}" vector-effect="non-scaling-stroke" stroke-linecap="round" stroke-linejoin="round"/>`; }).join("");
  return `<svg class="chart" ${o.t?`data-cid="${id}"`:""} viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" style="height:${H}px"><defs>${defs}</defs>${g}${body}</svg>${yax}`;
}
let RANGE = ["30m","24h","7d"].includes(store("vps-range")) ? store("vps-range") : "30m";
const HCACHE = {}, SHOWN = {};
function rangeSeg(){
  return `<span class="rng" data-slide style="--k:${["30m","24h","7d"].indexOf(RANGE)}">${[["30m","30分"],["24h","24時"],["7d","7天"]].map(([v,l])=>`<button class="${RANGE===v?"on":""}" data-range="${v}">${l}</button>`).join("")}</span>`;
}
/* 取得要畫的歷史：30 分鐘用即時資料；24 小時／7 天另外抓，快取 1 分鐘 */
function histFor(s){
  const h = histRaw(s);
  if (h && !h.err) SHOWN[keyOf(s)] = h;
  return h || SHOWN[keyOf(s)] || null;      // 新資料還沒到：先留著原本的曲線，到了再直接變形過去
}
function histRaw(s){
  if (RANGE === "30m") return s.hist;
  const k = keyOf(s) + "|" + RANGE, c = HCACHE[k];
  if (!c || Date.now() - c.at > 60000) {
    if (!c || !c.loading) {
      HCACHE[k] = {...(c || {}), loading: true, at: c ? c.at : 0};
      fetch(`/api/history?range=${RANGE}&node=${encodeURIComponent(s.node || "")}`, {headers:{"X-Token":getTok()}, signal: AbortSignal.timeout ? AbortSignal.timeout(20000) : undefined})
        .then(r => r.ok ? r.json() : r.json().then(d => Promise.reject(d.error || "讀取失敗")))
        .then(d => { HCACHE[k] = {at: Date.now(), data: d}; whenIdle(); })
        .catch(err => { HCACHE[k] = {at: Date.now(), err: typeof err === "string" ? err : "暫時讀不到，稍後自動重試"}; whenIdle(); });
    }
  }
  return c && c.data ? c.data : (c && c.err ? {err: c.err} : null);
}
function chartOr(h, id, series, o){
  if (!h) return `<div class="wait" style="height:${o.h||170}px">讀取中…</div>`;
  if (h.err) return `<div class="wait" style="height:${o.h||170}px">${esc(h.err)}</div>`;
  if (RANGE !== "30m" && (!h.t || h.t.length < 2)) return `<div class="wait" style="height:${o.h||170}px">${RANGE==="24h"?"約 10 分鐘":"約 1 小時"}後出現</div>`;
  return chart(id, series(h), {...o, t: h.t, rg: RANGE});
}
const cid = (s, k) => "g" + Math.abs([...keyOf(s)].reduce((a,c)=>(a*31+c.charCodeAt(0))|0, 7)) + k;
const COL = {cpu:"var(--c-cpu)", mem:"var(--c-mem)", rx:"var(--c-rx)", tx:"var(--c-tx)"};
/* 概念 → [顏色樣式, 圖示] */
const ICO = {cpu:["cpu","cpu"], mem:["mem","mem"], disk:["disk","disk"], load:["load","gauge"], down:["down","down"], up:["up","up"],
  net:["net","net"], trend:["trend","trend"], month:["month","month"], box:["box","box"], bell:["bell","bell"], info:["info","info"],
  flag:["flag","flag"], keep:["keep","anchor"], key:["key","key"], finger:["finger","finger"], pin:["pin","pin"], link:["link","link"], archive:["archive","archive"], sun:["sun","sun"], quote:["quote","quote"], dl:["dl","dl"], cloud:["cloud","cloud"], fly:["fly","plane"], devices:["devices","devices"], safe:["safe","lockok"], sky:["sky","radar"], note:["note","note"], dnsf:["dnsf","noad"], album:["album","album"], intg:["intg","plug"], acct:["acct","user"], look:["look","look"], maint:["maint","srv"]};
const IC = (k, cls="sm") => `<span class="ico ${cls} ${ICO[k][0]}">${I(ICO[k][1])}</span>`;

/* ═════════ 共用的小元件 ═════════ */
/* 標誌：Google 純色圓角方塊＋簡潔盾牌 */
const LOGOSVG = id => `<svg viewBox="0 0 512 512" aria-hidden="true"><defs><mask id="lm${id}"><rect width="512" height="512" fill="#fff"/><path d="M204 258l36 36 72-76" fill="none" stroke="#000" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"/></mask></defs><rect width="512" height="512" rx="136" style="fill:var(--p)"/><path d="M256 108 371 150c9 3 15 12 15 22v72c0 84-52 140-122 168-5 2-11 2-16 0-70-28-122-84-122-168v-72c0-10 6-19 15-22Z" style="fill:var(--on-p)" mask="url(#lm${id})" transform="translate(256 262) scale(.86) translate(-256 -258)"/></svg>`;
const BRAND = LOGOSVG("br");
const CHEV = I("chev").replace("<svg", '<svg class="chev"'), EXT = I("ext").replace("<svg", '<svg class="ext"');
/* 進度條：Google Material 3 圓角直條（靜止不蠕動，數值變了平順滑動） */
const wave = (pct, t = tier(pct)) => { const p = Math.max(0, Math.min(100, +pct || 0)); return `<div class="wv ${t}" style="--v:${p.toFixed(1)}%;--k:${Math.max(.02, p / 100).toFixed(3)}"><i></i></div>`; };
/* 下拉重新整理用的 Material 3 幾何形狀（只在真的正在更新時轉動） */
const blobSh = (k, a) => `polygon(${Array.from({length:96}, (_, i) => { const t = i / 96 * 2 * Math.PI, r = 50 * (1 - a * (1 - Math.cos(k * t)) / 2);
  return `${(50 + r * Math.sin(t)).toFixed(2)}% ${(50 - r * Math.cos(t)).toFixed(2)}%`; }).join(",")})`;
/* 圖示的線條加上 pathLength，才能做「一筆畫出來」的動畫 */
const drawable = svg => svg.replace(/<(path|circle)/g, '<$1 pathLength="1"');
const disk0 = s => (s.disks || []).find(x => x.path === "/") || (s.disks || [])[0] || {pct:0, used:0, total:0};
const LOADW = lr => lr < .7 ? ["輕鬆", ""] : lr < 1 ? ["有點忙", "w"] : lr < 2 ? ["忙碌", "w"] : ["超載", "b"];
const WORD = {bad:"異常", warn:"注意", ok:"恢復", info:"通知"};

const hello = () => { const d = new Date(), h = d.getHours();
  return {hi: h < 5 ? "夜深了" : h < 11 ? "早安" : h < 14 ? "午安" : h < 18 ? "下午好" : "晚安",
    date: `${d.getMonth() + 1} 月 ${d.getDate()} 日　週${"日一二三四五六"[d.getDay()]}`, quote: PREF.show.quote ? quoteOf(h) : ""}; };
/* 一句話說完現在的狀況 */
function issuesOf(list){
  const out = [];
  for (const s of list) {
    if (!s.online) { out.push({s, t:""}); continue; }
    (s.problems || []).forEach(t => out.push({s, t}));
    (s.notices || []).forEach(t => out.push({s, t}));
  }
  return out;
}
let lastStatusTime = "", resumingStatus = false;
let LOST = false, LOST0 = 0;                  // 這個網頁連不上主機：從什麼時候開始
function headline(list){
  if (LOST) return "連不上主機";
  const is = issuesOf(list), hosts = new Set(is.map(x => keyOf(x.s)));
  if (!is.length) return "";   // 沒事不寫字（使用者要求：不要「運作正常」這種多餘的狀態字）
  if (is.length === 1) return is[0].t ? `${is[0].s.name}・${is[0].t}` : `${is[0].s.name} 連不上`;
  if (hosts.size === 1) return `${is[0].s.name} 有 ${is.length} 件事要留意`;
  return `${hosts.size} 台主機要留意`;
}
/* ═════════ 事件 ═════════ */
/* 同一件事反覆發生：只留最新一筆，標上次數 */
function mergeEv(ev){
  const m = new Map();
  for (const e of ev) { const k = e.kind + ":" + e.text, x = m.get(k); x ? x.n++ : m.set(k, {...e, n:1}); }
  return [...m.values()];
}
/* 所有主機的事件合在一起，新的在上面 */
const allEvents = list => list.flatMap(s => mergeEv(s.events || []).map(e => ({...e, h: s.name, k: keyOf(s)}))).sort((a, b) => b.t - a.t);
/* 好幾台在 10 分鐘內發生同一件事：合成一筆「日本等 5 台」，不用一台一筆往下滑 */
function groupEv(ev){
  const out = [], open = new Map();
  for (const e of ev) {                          // 新的在前面
    const k = e.kind + ":" + e.text, g = open.get(k);
    if (g && g.t0 - e.t <= 600 && !g.ks.includes(e.k)) { g.hs.push(e.h); g.ks.push(e.k); g.t0 = e.t; continue; }
    const x = {...e, hs:[e.h], ks:[e.k], t0:e.t}; open.set(k, x); out.push(x);
  }
  return out.map(x => x.hs.length > 1 ? {...x, k:"*" + Math.round(x.t0), n:1} : x);
}
const hm = t => new Date(t * 1000).toLocaleTimeString("zh-TW", {hour:"2-digit", minute:"2-digit", hour12:false});
const EVOPEN = new Set();                   // 好幾台合成一筆的事件：點開列出是哪幾台（記住哪幾筆是打開的，自動更新不會收起來）
/* 「開始系統更新」後面緊接著同一台的「系統更新完成」：只留完成那則（沒完成的還是留著） */
const dropStart = ev => ev.filter(e => !/^開始系統更新/.test(e.text) || !ev.some(f => f.k === e.k && /^系統更新完成/.test(f.text) && f.n === e.n && Math.abs(f.t - e.t) <= 1800));
const evMany = e => e.hs && e.hs.length > 1;
/* 好幾台同一件事：疊在一起的國旗（沒有國旗用名字第一個字）＋台數，點了列出是哪幾台 */
const hsMini = n => { const s = LIST.find(x => x.name === n), f = PREF.show.flag && s && s.geo ? flag(s.geo.cc) : "";
  return f ? `<span class="hsa">${f}</span>` : `<span class="hsa l">${esc([...(n || "?")][0])}</span>`; };
const evWho = e => evMany(e) ? `<button class="eh stk" data-evx="${esc(e.k)}" aria-expanded="${EVOPEN.has(e.k)}" title="${esc(e.hs.join("、"))}" aria-label="${esc(e.hs[0])}等 ${e.hs.length} 台"><span class="hst">${e.hs.slice(0, 3).map(hsMini).join("")}</span><b class="num">${e.hs.length}</b><i>▾</i></button>` : `<span class="eh">${esc(e.h)}</span>`;
/* 事件前面的圖示：照內容挑（登入鑰匙、重新開機電源…），顏色是狀態（紅異常、橘注意、綠恢復、主題色通知） */
const EVI = [[/登入|PIN|金鑰|密碼/, "key"], [/重新開機|開機|重開/, "power"], [/備份|還原/, "archive"], [/更新|新版/, "upd"], [/憑證|https|TLS/i, "shield"],
  [/記憶體/, "mem"], [/磁碟|硬碟/, "disk"], [/處理器|負載/, "cpu"], [/流量/, "month"], [/下載/, "dl"], [/Telegram|通知/, "bell"], [/連不上|連線|離線|上線|網路|IPv/, "net"], [/容器|Docker/i, "box"], [/服務/, "layers"]];
/* 圖示已經說是容器、服務，字就不再寫一次（「容器 n8n 停止」→「n8n 停止」） */
const evTx = e => esc(String(e.text).replace(/(^|：)(容器|服務) /g, "$1"));
const evIco = e => { const m = EVI.find(([r]) => r.test(e.text)); return `<span class="evi ${e.kind}">${I(m ? m[1] : {bad:"warn", warn:"alert", ok:"ok"}[e.kind] || "info")}</span>`; };
const evRow = (e, many, tf = ago) => `<div class="ev${many && evMany(e) && EVOPEN.has(e.k) ? " open" : ""}" data-key="${esc(e.k)}|${e.kind}:${esc(e.text)}">${evIco(e)}<div class="et"><div>${many ? evWho(e) : ""}${evTx(e)}${e.n > 1 ? `<small class="lx num">×${e.n}</small>` : ""}</div>${many && evMany(e) ? `<div class="ehs"><div><div>${esc(e.hs.join("、"))}</div></div></div>` : ""}<div class="sub">${tf(e.t)}</div></div></div>`;
/* 電腦紀錄表的一列：時間、主機、圖示、事件（好幾台合成一筆的照樣點開看是哪幾台） */
const evRowD = (e, many) => `<div class="ev lr${many && evMany(e) && EVOPEN.has(e.k) ? " open" : ""}" data-key="${esc(e.k)}|${e.kind}:${esc(e.text)}"><span class="lt num">${hm(e.t)}</span>${many ? `<span class="lh">${evWho(e)}</span>` : ""}${evIco(e)}<div class="et"><div>${evTx(e)}${e.n > 1 ? `<small class="lx num">×${e.n}</small>` : ""}</div>${many && evMany(e) ? `<div class="ehs"><div><div>${esc(e.hs.join("、"))}</div></div></div>` : ""}</div></div>`;
const evList = (ev, many) => ev.length ? `<div class="evs" data-key="evs" data-keyed>${ev.map(e => evRow(e, many)).join("")}</div>` : `<div class="calm" data-key="calm">目前沒有事件</div>`;
const dayOf = t => { const d = new Date(t * 1000), n = new Date(), y = new Date(n); y.setDate(n.getDate() - 1);
  return d.toDateString() === n.toDateString() ? "今天" : d.toDateString() === y.toDateString() ? "昨天" : `${d.getMonth() + 1} 月 ${d.getDate()} 日`; };

/* 連不上：最後連上的時間＋一條時間條（綠的是還連得上、紅斜線是斷掉之後；範圍照斷了多久換 30 分／6 小時／24 小時） */
function offBox(s){
  const d = s.last_seen ? Date.now()/1000 - s.last_seen : 1e9, span = d < 1800 ? [1800, "30 分鐘前"] : d < 21600 ? [21600, "6 小時前"] : [86400, "24 小時前"];
  const g = Math.max(0, Math.min(1, 1 - d / span[0])).toFixed(3), err = s.error && s.error !== "連不上" ? `<div class="sub">${esc(s.error)}</div>` : "";
  return `<div class="offline" data-key="off">${I("off")}<div class="ofm"><b>${s.last_seen ? esc(ago(s.last_seen)) : "連不上"}</b>`
    + `<div class="otl" style="--g:${g}"><i></i></div><div class="otx"><span>${span[1]}</span><span>現在</span></div>${err}${peerBtn(s)}</div></div>`;
}

const osShort = o => String(o || "").replace(/(\d+\.\d+)\.\d+/, "$1").replace(/\s*LTS$/, "");   // Ubuntu 24.04.5 LTS → Ubuntu 24.04（完整的放在提示）
const subOf = s => s.online ? `<span title="${esc(s.os || "")}・核心版本 ${esc(s.kernel)}">${esc([place(s), osShort(s.os)].filter(Boolean).join("・"))}</span>・<span class="hup" title="開機多久">${I("power")}${up(s.uptime)}</span>`
  : esc(place(s) || "");   // 連不上寫在下面的時間條，這裡不再寫「離線」
/* 負載的半圓儀表：指針從左（輕鬆）轉到右（超載，每核 2 以上） */
const lgauge = v => `<svg class="lgg" viewBox="0 0 64 36" aria-hidden="true"><path class="lgb" d="M6 32a26 26 0 0 1 52 0" pathLength="100"/><path class="lgv" d="M6 32a26 26 0 0 1 52 0" pathLength="100" style="stroke-dasharray:${v.toFixed(1)} 100"/><g class="lgn" style="transform:rotate(${(v * 1.8 - 90).toFixed(1)}deg)"><path d="M32 32V12"/><circle cx="32" cy="32" r="3.5"/></g></svg>`;
/* 四格：處理器、記憶體、磁碟、負載 */
function tiles(s){
  const d0 = disk0(s), l = +s.load[0] || 0, lr = l / (s.cores || 1), [lw, lt] = LOADW(lr), tp = tileProb(s);
  const of = (a, b) => `${size(a)} / ${size(b)}`;
  const t = (k, label, val, pct, sub, tt = tp[k] ? "b" : tier(pct)) => `<div class="tile ${tt}" data-key="t:${k}"><div class="th">${IC(k)}${label}</div><div class="tv">${val}</div>${wave(pct, tt)}<div class="ts">${sub}</div></div>`;
  return `<div class="tiles" data-key="tiles">${t("cpu", "處理器", `${num(s.cpu)}<small>%</small>`, s.cpu, `${s.cores} 核`)}`
    + t("mem", "記憶體", `${num(s.mem.pct)}<small>%</small>`, s.mem.pct, of(s.mem.used, s.mem.total))
    + t("disk", "磁碟", `${num(d0.pct)}<small>%</small>`, d0.pct, of(d0.used, d0.total))
    + t("load", "負載", `${lgauge(Math.min(100, lr / 2 * 100))}<span class="wd">${lw}</span>`, Math.min(100, lr / 2 * 100), `${l.toFixed(2)}／${s.cores} 核`, lt) + `</div>`;
}
/* IPv6：沒有 IPv6 的主機不顯示 */
function v6line(s, shown){
  const v = s.ipv6;
  if (!v) return "";
  if (!v.addr) return `<span class="v6 warn">IPv6 位址不見了</span>`;
  const st = v.ok === false ? ALX : `<i class="ld${v.ok ? " ok" : ""}"></i>`;   // 正常只放綠點，連不出去是紅叉
  return shown ? `<span class="v6 a" data-copy="${esc(v.addr)}" title="點一下複製">${esc(v.addr)}</span>`
    : `<span class="v6 ${v.ok === false ? "warn" : ""}" title="${v.ok === false ? "IPv6 連不出去" : v.ok ? "IPv6 正常" : "IPv6 檢查中"}">IPv6 ${st}</span>`;
}
/* 電信商名稱跟主機名稱同一家（例如「Oracle Corporation」和「Oracle Cloud」）就不再顯示一次 */
const ORGW = new Set("cloud corporation corp inc ltd llc limited company group network networks technology technologies hosting host server servers data services the".split(" "));
const sameOrg = (org, name) => { const w = t => (String(t || "").toLowerCase().match(/[a-z]{3,}|[^\x00-\x7f]{2,}/g) || []).filter(x => !ORGW.has(x)), n = new Set(w(name));
  return w(org).some(x => n.has(x)); };
const IPSHOW = {};                    // 哪幾台的 IP 目前是顯示狀態（到期自動再遮起來）
/* 流量條：波浪是已用，斜線一路畫到預估月底會用到哪，直線是今天走到這個週期的哪裡；右邊是幾天後重置 */
function tBar(t){
  const rst = `<span class="trs" title="${t.reset_day} 號重置">${I("upd")}<b class="num">${t.days_left}</b> 天</span>`;
  if (!t.limit) return `<div class="tsm"><span>${t.projected ? `預估月底 ${size(t.projected)}` : ""}</span>${rst}</div>`;
  const pj = t.projected ? Math.min(100, t.projected / t.limit * 100) : 0, td = t.cycle_days ? Math.max(0, Math.min(100, (1 - t.days_left / t.cycle_days) * 100)) : 0, pt = tier(pj);
  return `<div class="trb" style="--v:${Math.min(100, +t.pct || 0).toFixed(1)}%;--pj:${pj.toFixed(1)}%;--td:${td.toFixed(1)}%">${wave(t.pct)}${pj > t.pct ? `<i class="tpj ${pt}"></i>` : ""}<i class="ttd"></i></div>`
    + `<div class="tlg"><span><i class="lw ${tier(t.pct)}"></i>已用</span>${pj > t.pct ? `<span title="預估月底 ${size(t.projected)}"><i class="lp ${pt}"></i>月底</span>` : ""}<span><i class="ltk"></i>今天</span>${rst}</div>`;
}
/* 本月流量：點了開流量設定 */
function trafficCard(s){
  const t = s.traffic; if (!t || !PREF.show.traffic) return "";
  return `<button class="cc trf" data-key="tf" data-traffic="${esc(s.node || "")}" data-label="${esc(s.name)}" title="流量設定"><div class="trow">${IC("month")}<span>本月流量</span><span class="tbig">${size(t.used)}${t.limit ? `<small>／ ${size(t.limit)}</small>` : ""}</span></div>
    ${tBar(t)}${tDays(t)}</button>`;
}
/* 這個週期每天用了多少：一天一根，今天是主題色，還沒到的日子只留底線 */
function tDays(t){
  const d = t.daily || [], n = Math.max(d.length, t.cycle_days || 0);
  if (d.length < 2 || !n) return "";
  const v = x => ({out: x.tx, in: x.rx, max: Math.max(x.rx, x.tx)})[t.count] ?? x.rx + x.tx, mx = Math.max(1, ...d.map(v));
  const bars = Array.from({length: n}, (_, i) => { const x = d[i];
    return x ? `<i class="${i === d.length - 1 ? "td" : ""}" style="--h:${Math.max(2, v(x) / mx * 100).toFixed(1)}%" title="${esc(x.d)}・${size(v(x))}"></i>` : `<i class="fu"></i>`; }).join("");
  return `<div class="tdays" data-key="tdays">${bars}</div><div class="tdx" data-key="tdx"><span>${esc(d[0].d)}</span><span>${t.days_left} 天後重置</span></div>`;
}
/* 磁碟讀寫、負載與連線：兩張小曲線（負載和連線各自照自己的最大值畫，提示框寫原本的數字） */
const lastOf = a => a && a.length ? +a[a.length - 1] || 0 : 0;
function ioCards(s, hs, ph){
  const H = ph ? 96 : 110, c = s.conns, avg = s.conns_avg;
  const cw = c == null || avg == null ? "" : (c > avg * 2 && c - avg > 20) ? "比平常多很多" : (avg > 10 && c < avg * .3) ? "比平常少很多" : "";
  const io = `<div class="cc" data-key="io"><div class="cch"><span class="ct2">磁碟讀寫</span><span class="lg sp"><i style="background:${COL.rx}"></i>讀<b class="num" data-x>${rate(lastOf(hs.rd))}</b></span><span class="lg"><i style="background:${COL.tx}"></i>寫<b class="num" data-x>${rate(lastOf(hs.wr))}</b></span></div>
    <div class="cbox">${chartOr(hs, cid(s, ph ? "r" : "c"), x => [{data:x.rd, color:COL.rx, name:"讀"}, {data:x.wr, color:COL.tx, name:"寫"}], {grid:1, bin:1, fmt:rate, h:H})}</div></div>`;
  const sc = (a, m) => (a || []).map(v => (+v || 0) / m * 100);
  const ld = `<div class="cc" data-key="ld"><div class="cch"><span class="ct2">負載與連線</span><span class="lg sp"><i style="background:${COL.cpu}"></i>負載<b class="num" data-x>${(+s.load[0] || 0).toFixed(2)}</b></span><span class="lg"><i style="background:${COL.mem}"></i>連線<b class="num" data-x>${c == null ? "—" : Number(c).toLocaleString("zh-TW")}</b>${cw ? `<em class="${cw.includes("多") ? "warn" : ""}">${cw}</em>` : ""}</span></div>
    <div class="cbox">${chartOr(hs, cid(s, ph ? "l" : "d"), x => { const lm = Math.max(s.cores || 1, ...(x.ld || [0])) * 1.15, cm = Math.max(10, ...(x.cn || [0])) * 1.15;
      return [{data:sc(x.ld, lm), raw:x.ld, f:v => (+v).toFixed(2), color:COL.cpu, name:"負載"}, {data:sc(x.cn, cm), raw:x.cn, f:v => Math.round(v) + " 條", color:COL.mem, name:"連線"}]; }, {max:100, grid:1, h:H})}</div></div>`;
  return io + ld;
}
/* 最吃資源的程式：前 5 名（同名的加在一起），長條是處理器 */
function topCard(s){
  const t = s.top; if (!PREF.show.info || !t || !t.length) return "";
  const mx = Math.max(5, ...t.map(x => x.c));
  return `<div class="cc tops" data-key="pr"><div class="cch"><span class="ct2">最吃資源的程式</span></div><div class="prl" data-key="prs">${t.map((x, i) =>   // 照名次原地換字（常常換人：以前整列消失、跳位、空一格才淡出來）
    `<div class="pr" data-key="p${i}"><b>${esc(x.n)}</b><span class="pbar"><i style="--k:${Math.min(1, x.c / mx).toFixed(3)}"></i></span><span class="num" title="處理器">${x.c < 10 ? (+x.c).toFixed(1) : Math.round(x.c)}%</span><span class="num" title="記憶體">${size(x.m)}</span></div>`).join("")}</div></div>`;
}
/* 這台主機的規格：處理器型號、記憶體、核心版本、IP（霧化，點一下顯示）、IPv6、主機商、其他磁碟 */
function specCard(s){
  if (!PREF.show.info) return "";
  const k = keyOf(s), shown = IPSHOW[k] > Date.now(), ip = s.geo && s.geo.ip, org = s.geo && s.geo.org, r = [];
  r.push(["處理器", `${esc(s.cpum || "")}${s.cpum ? "・" : ""}${s.cores} 核`]);
  r.push(["記憶體", `${size(s.mem.total)}${s.mem.swap_total ? `<small>虛擬 ${size(s.mem.swap_total)}・${num(s.mem.swap_pct)}%</small>` : ""}`]);
  if (s.kernel) r.push(["核心版本", esc(s.kernel)]);
  if (ip) r.push(["IP", `<b class="ipb ${shown ? "on" : ""}" tabindex="0" role="button" ${shown ? `data-copy="${esc(ip)}" title="點一下複製（15 秒後會自動遮起來）"` : `data-reveal="${esc(k)}" title="點一下顯示"`}>${esc(ip)}</b>`]);
  if (s.ipv6) r.push(["IPv6", `<span data-xw>${v6line(s, shown)}</span>`]);
  if (org && !sameOrg(org, s.name)) r.push(["主機商", esc(org)]);
  (s.disks || []).slice(1).forEach(d => r.push([`磁碟 ${esc(d.path)}`, `<b class="num ${tier(d.pct)}">${num(d.pct)}%</b><small>${size(d.used)} / ${size(d.total)}</small>`]));
  return `<div class="cc spec" data-key="sp"><div class="cch"><span class="ct2">這台主機</span></div><dl class="spl" data-key="spl">${r.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join("")}</dl></div>`;
}
/* 容器與服務：一個一個小膠囊，有分組（docker compose 專案、系統服務）就加小標題 */
const boxSummary = items => { const bad = items.filter(x => x.st === "bad").length;
  return bad ? `<span class="bxn" title="${bad} 個異常">${ALX}<b class="num">${bad}</b></span>` : `<span class="bxn ok" title="全部正常">${I("chk")}<b class="num">${items.filter(x => x.st === "ok").length}</b></span>`; };
function itemsCard(s){
  if (!PREF.show.items) return "";
  const items = itemsOf(s); if (!items.length) return "";
  const groups = [...new Set(items.map(x => x.g))], head = groups.length > 1 || groups[0];
  let c = "";
  for (const g of groups) {
    const gi = items.filter(x => x.g === g);
    if (head && c) c += `<i class="gbr" data-key="br:${esc(g)}"></i>`;
    if (head) c += `<span class="grp" data-key="grp:${esc(g)}" title="${g ? esc(g) : "容器"}">${I(g === "系統服務" ? "gear" : "box")}${g && g !== "系統服務" ? `<span>${esc(g)}</span>` : ""}</span>`;   // 圖示說是容器還是服務，docker compose 專案才寫名字
    c += gi.map(x => `<span class="chip${x.st === "bad" ? " bad" : ""}" data-key="${x.t}:${esc(x.n)}" title="${x.t}：${esc(x.n)}・${esc(x.s)}">${x.st === "bad" ? ALX : `<span class="dot ${x.st}"></span>`}<span>${esc(x.sn || x.n)}</span></span>`).join("");
  }
  return `<div class="cc" data-key="ib"><div class="cch"><span class="ct2">${IC("box")}容器與服務</span><span class="sum">${boxSummary(items)}</span></div><div class="chips" data-key="chips" data-keyed>${c}</div></div>`;
}
/* 常用連結（工具分頁）：每個連結多久打得開 */
const linkRow = (x, sub) => `<a class="li" data-key="lk:${esc(x.url)}" href="${esc(x.url)}"${x.sso ? ` data-sso="${esc(x.sso)}"` : ""} target="_blank" rel="noopener noreferrer"><span class="lk">${linkSig(x)}</span><span class="lab">${esc(x.name)}<small>${sub}</small></span>${EXT}</a>`;
const CNT = {both:"上傳＋下載", out:"只算上傳", in:"只算下載", max:"取較大的"};
async function trafficModal(node, label){
  const s = LIST.find(x => (x.node || "") === node), t = s && s.traffic;
  if (!t) return;
  let mode = t.count;
  const days = Array.from({length:28}, (_, i) => `<option value="${i+1}" ${t.reset_day===i+1?"selected":""}>每月 ${i+1} 號</option>`).join("");
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog">${IC("month","big")}<h3>「${esc(label)}」流量設定</h3>
    <div class="form">
      <label>每月流量上限（GB）<input class="field" type="number" inputmode="decimal" min="0" step="any" value="${t.limit ? +(t.limit/1073741824).toFixed(3) : ""}" placeholder="不限就留空"></label>
      <label>每月幾號重置<select class="field">${days}</select></label>
      <label>怎麼計算<div class="seg" data-slide>${Object.entries(CNT).map(([k,l])=>`<button type="button" class="${mode===k?"on":""}" data-m="${k}">${l}</button>`).join("")}</div>
        <small>不確定就選「上傳＋下載」</small></label>
    </div>
    <div class="btns"><button class="ubtn" data-r="1">儲存</button></div></div>`;
  $("#layer").appendChild(v);
  v.querySelectorAll(".seg").forEach(sg => sg.querySelectorAll("button").forEach(b => b.onclick = () => {
    mode = b.dataset.m; slideSel(() => sg.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b))); }));
  const ok = await new Promise(res => {
    const done = r => { if (v._d) return; v._d = 1; const val = r ? {limit_gb: +(v.querySelector("input").value || 0), reset_day: +v.querySelector("select").value, count: mode} : null;
      veilBye(v, () => res(val)); };
    v._esc = () => done(0);
    v.addEventListener("click", e => { if (e.target === v) return done(0); const b = e.target.closest("[data-r]"); if (b) done(+b.dataset.r); });
    v.querySelector("input").addEventListener("keydown", e => { if (e.key === "Enter") done(1); });
  });
  if (!ok) return;
  try {
    const r = await fetch("/api/traffic?node=" + encodeURIComponent(node), {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify(ok)});
    const d = await r.json().catch(() => ({}));
    (r.ok && d.ok) ? toast("流量設定已儲存") : toast(d.message || d.error || (r.status === 404 ? "那台主機還沒更新到新版" : "儲存失敗"), "bad");
  } catch(e) { toast("連線失敗，請稍後再試", "bad"); }
  tick();
}

/* ═════════ 版面：Telegram 式的空間組織 ═════════
   電腦：左欄是主機清單（像聊天清單）、中間是選到的那一個（全部主機＝總覽與紀錄；一台主機＝即時數字和圖表）、
         右欄是那台的主機資訊（規格、工具、維護，像聊天的個人資料面板）；設定從左上角選單打開，蓋在左欄上面一層。
   手機：一層一層推進去（清單 → 主機 → 主機資訊），返回鍵、往右滑都會退一層。 */
let TAB = "home", TABDIR = 0;                     // 舊的分頁代號：留給還在用的地方（一律是首頁）
let QF = "";                                      // 清單篩選（有狀況的）
const scrHtml = (id, html, cls = "") => `<section class="scr${cls ? " " + cls : ""}" data-scr data-key="s:${esc(id)}">${html}</section>`;
const isBad = s => !s.online || lvOf(s) !== "ok" || (s.problems || []).length > 0 || (s.notices || []).length > 0;
const issueN = s => s.online ? (s.problems || []).length + (s.notices || []).length : 1;
let NAVSWT = 0;
navBoot();
/* 往右滑返回時底下那層往左退多少、多暗：跟 Android 一樣底下不動、不變暗 */
const UNDX = () => 0, UNDO = () => 1;
/* 每一層捲到哪：退回來、換回這個分頁、電腦換回這台時照原本的位置（推進新的一層從最上面開始） */
const SCRY = new Map();
const scrBox = sc => sc && sc.querySelector(":scope>:is(.lscroll,.mscroll,.rscroll)");
function scrKeep(sc){ const c = scrBox(sc); if (c && sc.dataset.key) SCRY.set(sc.dataset.key + "|" + (c.dataset.seg || ""), c.scrollTop); }
function scrBack(sc){ const c = scrBox(sc), y = c && SCRY.get(sc.dataset.key + "|" + (c.dataset.seg || "")); if (y != null) { c.scrollTop = y; if (c._tl) tlAway(c); } }   // 0 也算（紀錄停在最上面時返回不能跳到最下面）
/* 往右滑放手後，剩下的距離滑出去：手指甩得越快滑得越快（放手當下就開始，scrSwap 換上上一層時接著用同一個，不重來） */
const swipeDur = (el, sx) => NAVVEL > 0 ? Math.round(Math.max(T.fast, Math.min(T.mid, (el.offsetWidth - sx) / NAVVEL))) : T.mid;
function swipeOut(el, sx){ return el._out = el.animate([{transform:`translateX(${sx}px)`}, {transform:"translateX(100%)"}], {duration:swipeDur(el, sx), easing:DEC, fill:"forwards", id:"ui"}); }
function scrSwap(a, b){
  scrKeep(a);
  const dir = NAVDIR, sx = dir < 0 ? NAVSWIPE : 0; NAVSWIPE = 0; clearTimeout(NAVSWT);
  if (dir !== 1) requestAnimationFrame(() => { if (b.isConnected) scrBack(b); });
  const st = a.parentNode, u0 = st && st.querySelector(":scope>.scr.under"), uf = u0 && {transform:u0.style.transform, opacity:u0.style.opacity};   // 手指拖到哪：真的上一層從那裡接著滑，不跳回去
  if (st) st.querySelectorAll(":scope>.scr.under,:scope>.scr.returning").forEach(u => u.remove());   // 移除手勢預覽和還沒退完的舊畫面
  /* 一般換頁／分頁：立即替換舊層（不殘留 DOM、不阻塞點擊），新進層套 Sentinel Motion v2 單次 preset；手指往右滑返回則從放手位置接續滑完 */
  if (!canAnim() || !a.isConnected || !(dir < 0 && sx > 0)) {
    a.replaceWith(b);
    if (canAnim()) {
      const tab = dir !== 1 && dir !== -1, target = tab && b.classList.contains("root") ? (b.querySelector(":scope > :is(.lscroll,.mscroll,.rscroll)") || b) : b;
      smOnce(target, dir === 1 ? "sm-page-push" : dir === -1 ? "sm-page-pop" : "sm-tab-in", dir === 1 ? 220 : dir === -1 ? 150 : 110);
    }
    return;
  }
  if (a._out && a._out.playState !== "idle") {   // 放手時已經開始滑出去：不把它拿下來再放回去（會從頭滑），上一層放在它底下，滑完再拿掉
    st.insertBefore(b, a); a.classList.add("returning", "gone"); a._leaving = 1; a.style.pointerEvents = "none";
    const out = a._out, bye = () => { if (a.isConnected) a.remove(); };
    if (out.playState === "finished") bye(); else { out.onfinish = bye; out.oncancel = bye; setTimeout(bye, T.mid + 400); }
    return;
  }
  a.replaceWith(b);
  if (st.classList.contains("stage")) a.classList.add("returning");   // 手機返回：滑出的畫面留在上一頁上方
  a._leaving = 1; a.style.pointerEvents = "none"; a.classList.add("gone");
  b.parentNode.insertBefore(a, b.nextSibling);
  const o = {duration:swipeDur(a, sx), easing:DEC, id:"ui"};
  swipeOut(a, sx);
  /* 留下來的那一層不能 fill（會一直蓋過手指拖曳時寫的 transform，往右滑就滑不動） */
  const ua = b.animate([uf || {transform:`translateX(-${UNDX()}%)`, opacity:UNDO()}, {transform:"none", opacity:1}], o);
  const bye = () => { if (a.isConnected) a.remove(); };
  ua.onfinish = bye; ua.oncancel = bye;
  setTimeout(bye, T.mid + 400);   // 背景分頁動畫不跑：時間到一定拿掉，不留一層看不見的畫面
}
/* ── 整體 ──
   手機寬度：一層一層疊（stage），最底層下面是分頁列（主機・工具・紀錄・設定）
   夠寬（1024 以上）：中間一欄是現在的分頁（或設定裡的一頁）、右邊一欄是選到的那台主機；
   電腦介面左邊多一條側欄代替分頁列（只顯示圖示），iOS、Android 的分頁列放在中間那欄下面 */
function shell(list, time){ return DESK.matches ? deskShell(list, time) : phoneShell(list, time); }
function deskShell(list, time){
  const desktop = SIDE(), s = MAIN ? list.find(x => keyOf(x) === MAIN) : null;
  const side = desktop ? sideBar(list, STK[0]) : "", tb = desktop ? "" : tabBar(list, STK[0]);
  const page = scrHtml(LEFT, pageBody(LEFT, list, time));
  const det = s ? scrHtml("i:" + MAIN, infoScreen(s)) : scrHtml("hosts", hostsPane(list));   // 右邊一直是主機卡；打開主機資訊時換成那台的資訊
  return `<div class="dash d app2${side ? " side" : ""}" data-key="d">${side}<aside class="pcol${tb ? " tabs" : ""}" data-key="pcol">${page}${tb}</aside><main class="dcol" data-key="dcol">${det}</main></div>`;
}
function phoneShell(list, time){
  const id = STK[STK.length - 1], root = STK.length === 1;
  return `<div class="dash m app2" data-key="m"><div class="stage" data-key="stage">${scrHtml(id, phoneBody(id, list, time) + (root ? tabBar(list, id) : ""), root ? "root" : "")}</div></div>`;
}
function pageBody(id, list, time){ return id === "tools" ? toolsScreen(list) : id === "all" ? allScreen(list, time) : isSetId(id) ? setScreen(list, id) : homeScreen(list, DESK.matches); }
function phoneBody(id, list, time){
  const s = isHostId(id) && list.find(x => keyOf(x) === id.slice(2));
  return !isHostId(id) ? pageBody(id, list, time) : s ? infoScreen(s) : homeScreen(list);
}
/* 四個分頁：主機（有狀況的台數）、工具、紀錄、設定 */
const NAVS = [["home", "srv", "主機"], ["tools", "tools", "工具"], ["all", "log", "紀錄"], ["set", "gear", "設定"]];
function navBadge(list){ const n = list.filter(isBad).length; return n ? [n, LOST || list.some(s => !s.online || lvOf(s) === "bad") ? "bad" : "warn"] : [0, ""]; }
/* iOS、Android 下面的分頁列
   iOS：TabBarNode（49 高、毛玻璃、圖示上字在下 10 號字）；Android：Material 導覽列（選到的圖示後面一塊膠囊底） */
function tabBar(list, cur){
  const [n, lv] = navBadge(list);
  const nu = upCount(list);
  const it = ([id, ic, l]) => { const b = id === "home" && n ? `<b class="cbg ${lv}" data-x>${n}</b>` : id === "set" && nu ? `<b class="cbg up" data-x>${nu}</b>` : "";
    return `<button class="tbi${cur === id ? " on" : ""}" data-tab="${id}" data-key="t:${id}" aria-label="${l}${!b ? "" : id === "set" ? `，${nu} 台有新版` : `，${n} 台主機有狀況`}"${cur === id ? ' aria-current="page"' : ""}><span class="tbg">${I(ic)}${b}</span><span class="tbn">${l}</span></button>`; };
  return `<nav class="tabbar" data-slide data-key="tabbar" aria-label="分頁">${NAVS.map(it).join("")}</nav>`;   // 手機：選到的那塊底左右滑過去，跟其他單選一樣
}
/* 三欄電腦版：側欄跟手機的分頁列一樣四個 */
function sideBar(list, cur){
  const me = list.find(x => !x.node), dark = document.documentElement.dataset.mode === "dark";
  const [n, lv] = navBadge(list), nu = upCount(list);
  const it = ([id, ic, l]) => { const b = id === "home" && n ? `<b class="cbg ${lv}" data-x>${n}</b>` : id === "set" && nu ? `<b class="cbg up" data-x>${nu}</b>` : "";
    return `<button class="sbi${cur === id ? " on" : ""}" data-tab="${id}" data-key="sb:${id}" title="${l}" aria-label="${l}${!b ? "" : id === "set" ? `，${nu} 台有新版` : `，${n} 台主機有狀況`}"${cur === id ? ' aria-current="page"' : ""}>${I(ic)}<span>${l}</span>${b}</button>`; };
  return `<nav class="sbar" data-key="sbar" aria-label="分頁"><div class="sbh"><span class="cav brand">${BRAND}</span><span class="sbt"><small>SENTINEL</small><b>哨站</b></span></div>`
    + `<div class="sbl" data-slide data-key="sbl">${NAVS.map(it).join("")}</div>`
    + `<div class="sbf" data-key="sbf"><button class="sbi" data-qtheme data-key="sb:th" title="${dark ? "淺色模式" : "深色模式"}">${I(dark ? "sun" : "moon")}<span>${dark ? "淺色模式" : "深色模式"}</span></button>`
    + `<button class="sbi" data-refresh data-key="sb:rf" title="重新整理">${I("upd")}<span>重新整理</span></button>${revTxt(me, 1) ? `<small class="sbv" title="${esc(revTxt(me))}">${esc(revTxt(me, 1))}</small>` : ""}</div></nav>`;
}
/* 每一層上面的標題列：Android（ActionBar）：← 、頭像、標題靠左、右邊圖示；電腦（tdesktop）：跟 Android 一樣靠左，沒有返回 */
/* 返回鈕：手機每一層都有；夠寬時只有中間推進來的設定頁（col p）、右邊推進來的主機資訊（col d）有，按了只退那一欄 */
function backBtn(col, label = "返回"){
  if (STK.length < 2 || (DESK.matches && !col)) return "";
  const c = DESK.matches ? `="${col}"` : "";
  return `<button class="iconbtn" data-navback${c} title="${label}" aria-label="${label}">${I("back")}</button>`;
}
function topbar(o){
  const lead = o.lead != null ? o.lead : backBtn(), av = o.av || "";
  const tt = `<div class="tbt"${o.attr || ""}><b data-x>${o.title}</b>${o.sub != null ? `<small data-x>${o.sub}</small>` : ""}</div>`;
  return `<header class="tbar${o.cls ? " " + o.cls : ""}" data-key="tbar"><span class="tbl">${lead}${av}</span>${tt}<span class="tba">${o.acts || ""}</span></header>`;
}
/* 圓形頭像：國旗或名字第一個字，右下角一個狀態點（Telegram 的上線小綠點） */
function cav(s, big, nofl){
  const f = !big && !nofl && PREF.show.flag && s.geo ? flag(s.geo.cc) : "", lv = s.online ? lvOf(s) : "bad";   // 大頭像不放國旗（國旗圖只有 80 寬，放大會糊），國旗改放在地點前面
  const h = [...String(s.name || "?")].reduce((a, c) => a + c.codePointAt(0), 0) % 7;
  return `<span class="cav${big ? " big" : ""}${f ? " fl" : ` pk${h}`}">${f || `<i>${esc([...(s.name || "?")][0])}</i>`}<u class="cdot ${lv}"></u></span>`;
}
/* ── 主機列（主機卡最上面那一列，點了原地展開）：頭像、名字、下載速度、處理器／記憶體／磁碟三條；連不上的數字一律「—」 ── */
const byOrder = list => { const at = s => { const i = ORDER.indexOf(keyOf(s)); return i < 0 ? 1e9 : i; }; return [...list].sort((a, b) => at(a) - at(b)); };   // 照設定的順序，不跟著告警跳動（免得點到別台）
const mbar = (k, l, v) => {
  const ok = v != null && isFinite(+v), p = ok ? Math.max(0, Math.min(100, +v)) : 0, t = ok ? tier(p) : "na";
  return `<span class="mb${t ? " " + t : ""}" data-key="m:${k}"><span class="mbl"><span>${l}</span><span class="num" data-x>${ok ? Math.round(p) + "%" : "—"}</span></span><span class="mbt" role="progressbar" aria-label="${l}" aria-valuemin="0" aria-valuemax="100"${ok ? ` aria-valuenow="${Math.round(p)}"` : ""}><i style="transform:scaleX(${(p / 100).toFixed(3)})"></i></span></span>`;
};
const mbars = s => `<span class="mbs" data-key="mbs">${mbar("c", "處理器", s.online ? s.cpu : null)}${mbar("m", "記憶體", s.online && s.mem ? s.mem.pct : null)}${mbar("d", "磁碟", s.online ? disk0(s).pct : null)}</span>`;
function hostRow(s, open){
  const k = keyOf(s), lv = s.online ? lvOf(s) : "bad", iss = s.online ? [...(s.problems || []), ...(s.notices || [])] : [];
  const line = !s.online ? `<span class="cst bad" data-x>連不上${s.last_seen ? `・${esc(ago(s.last_seen))}` : ""}</span>`
    : iss.length ? `<span class="cst ${lv}" data-x>${esc(noDup(s, String(iss[0])))}</span>` : "";
  const meta = `<span class="cmt num" title="下載" data-x>${s.online && s.net ? `${I("down")}${rate(s.net.rx)}` : "—"}</span>`;
  const bg = iss.length ? `<b class="cbg ${lv}">${iss.length}</b>` : !s.online ? `<b class="cbg bad">${I("off")}</b>` : "";
  return `<button class="crow hrw" data-exp="${esc(k)}" data-key="r:${esc(k)}" aria-expanded="${open}">${cav(s)}<span class="cbd"><span class="ct1"><b>${esc(s.name)}</b>${meta}</span>`
    + `${line || bg ? `<span class="ct2">${line}${bg}</span>` : ""}${mbars(s)}</span><span class="hxc">${I("chev")}</span></button>`;
}
/* 主機卡展開哪幾台：沒動過照預設（電腦寬度三台以內全部展開；手機只有一台、或連不上的展開），動過就記在這個分頁（vs-exp） */
let EXP = (() => { try { const v = JSON.parse(sstore("vs-exp") || "null"); return Array.isArray(v) ? new Set(v.map(String)) : null; } catch(e) { return null; } })();
let HOSTGO = "";                                     // 剛從別處點了某一台（hostGo）：畫好後捲到那台
const expDef = (s, list) => DESK.matches ? list.length <= 3 : list.length === 1 || !s.online;
const expOn = (s, list) => EXP ? EXP.has(keyOf(s)) : expDef(s, list);
function expSet(k, on){
  if (!EXP) EXP = new Set(LIST.filter(s => expDef(s, LIST)).map(keyOf));
  if (k === "*") EXP = new Set(on ? LIST.map(keyOf) : []); else if (on) EXP.add(k); else EXP.delete(k);
  sstore("vs-exp", JSON.stringify([...EXP]));
}
/* 展開的內容：快捷鍵（主機資訊、紀錄、編輯、重開機）、要留意的事、四格數字、圖表、流量；連不上的是多久前＋時間條 */
function hostPanel(s){
  const k = esc(keyOf(s)), node = esc(s.node || ""), name = esc(s.name);
  const b = (attr, ic, l, cls = "") => `<button class="hxb${cls}" ${attr}>${I(ic)}<span>${l}</span></button>`;
  const acts = b(`data-go="i:${k}"`, "info", "主機資訊") + b(`data-logall="${k}"`, "log", "紀錄")
    + (s.online ? b(`data-rename="${node}" data-name="${name}"`, "edit", "編輯") + b(`data-reboot="${node}" data-name="${name}"`, "power", "重新開機", " warn") : "");
  return `<div class="hxa" data-key="hxa">${acts}</div>` + (s.online ? alerts(s, 1, String([...(s.problems || []), ...(s.notices || [])][0] ?? "")) + tiles(s) + hostMain(s) : offBox(s));
}
function hostCard(s, list){
  const k = esc(keyOf(s)), open = expOn(s, list);
  return `<div class="hbx${open ? " open" : ""}" data-key="hb:${k}">${hostRow(s, open)}${open ? `<div class="hxp" data-key="hxp">${hostPanel(s)}</div>` : ""}</div>`;
}
/* 全部主機：標題（全部展開／收起）、有狀況的篩選（5 台以上）、一台一張卡 */
function expAllBtn(list){ return list.length > 1 ? `<button class="hsb" data-expall data-key="xa">${list.every(s => expOn(s, list)) ? "全部收起" : "全部展開"}</button>` : ""; }
function hostCards(list){
  const sev = s => !s.online || lvOf(s) === "bad" ? "bad" : isBad(s) ? "warn" : "";   // 紅：連不上或異常；橘：要注意
  const many = list.length > 5, nb = list.filter(s => sev(s) === "bad").length, nw = list.filter(s => sev(s) === "warn").length;
  if (QF && (!many || !list.some(s => sev(s) === QF))) QF = "";   // 主機變少、那一種都好了：篩選自己拿掉
  const rows = byOrder(list).filter(s => !QF || sev(s) === QF);
  /* 有狀況的主機：5 台以下不放（每台旁邊的數字就夠了）；多的時候一排小膠囊「🔴 1 異常」「🟠 2 要注意」，點了只看那幾台、再點一次回到全部 */
  const chip = (k, emo, n, l) => n ? `<button class="lfc ${k}${QF === k ? " on" : ""}" data-qf="${QF === k ? "" : k}" data-key="qf:${k}" aria-pressed="${QF === k}">${emo}<b class="num">${n}</b><span>${l}</span></button>` : "";
  const tabs = many && (nb || nw) ? `<div class="lfcs" data-key="lfcs">${chip("bad", "🔴", nb, "異常")}${chip("warn", "🟠", nw, "要注意")}</div>` : "";
  const head = DESK.matches ? "" : `<div class="hsec" data-key="hs:all"><h2>全部主機・${list.length}</h2><span class="hsx">${expAllBtn(list)}</span></div>`;   // 夠寬時右欄的標題列已經寫「主機　幾台在線」，全部收起、新增也在那裡（hostsPane）
  return head + tabs + `<div class="clist hcl" data-key="cl" data-keyed>${rows.map(s => hostCard(s, list)).join("") || `<p class="hnote" data-key="none">還沒有主機</p>`}</div>`;
}
/* 狀況摘要：先講最嚴重的（連不上＞異常＞要注意＞全部在線），其他的寫在下面一行；這個網頁連不上主機時寫資料停在幾點 */
function healthInfo(list){
  const n = list.length, on = list.filter(s => s.online).length, is = issuesOf(list).filter(x => x.t), off = n - on;
  const lv = LOST || off || list.some(s => s.online && lvOf(s) === "bad") ? "bad" : is.length ? "warn" : "ok";
  const nb = list.filter(s => s.online && lvOf(s) === "bad").length, nw = list.filter(s => s.online && lvOf(s) !== "bad" && isBad(s)).length;   // 異常（紅）、要注意（橘）的台數；連不上的另外算
  const t = LOST ? "連不上主機" : off ? `${off} 台連不上` : nb ? `${nb} 台異常` : nw ? `${nw} 台要注意` : n > 1 ? "全部在線" : "在線";
  const more = (off ? nb + nw : nb ? nw : 0);
  const sub = [more && `另有 ${more} 台要留意`, lastStatusTime && `上次更新 ${lastStatusTime}`,
    resumingStatus && "正在連線…"].filter(Boolean).join("・");
  const first = !LOST && (list.find(s => !s.online) || (is[0] || {}).s);
  const go = first ? ` data-go="h:${esc(keyOf(first))}" role="button" tabindex="0"` : "";
  return {n, on, lv, t, sub, go, first};
}
/* 總覽卡（主機分頁最上面）：問候和天氣、連線狀態（有事點了到那台）、三個重點數字（數字最大、下面一行對照）、心情小語；顏色只拿來表示狀態 */
function homeCard(list){
  const {n, on, lv, t, sub, go, first} = healthInfo(list), up = list.filter(s => s.online);
  const rx = up.reduce((a, s) => a + (s.net.rx || 0), 0), tx = up.reduce((a, s) => a + (s.net.tx || 0), 0);
  const tr = list.filter(s => s.traffic), used = tr.reduce((a, s) => a + (s.traffic.used || 0), 0), pj = tr.reduce((a, s) => a + (s.traffic.projected || 0), 0);
  const ua = upAvg(list.flatMap(s => (s.up30 || []).filter(x => x != null))), hi = hello();
  const wx = PREF.show.weather && WX ? WX : null;
  const sz = b => size(/^\d{4}/.test(size(b)) ? b * 1.025 : b);   // 1000～1023 KB 寫成 1.0 MB：四位數放不下
  const tile = (k, ic, lab, v, foot) => `<div class="ovk${k}" data-key="ok:${k}"><small>${I(ic)}${lab}</small><b class="num" data-x>${String(v).replace(/^([\d.]+)(\s*)(\D.*)$/, "$1<em>$2$3</em>")}</b><em data-x>${foot}</em></div>`;   // 單位小一號：網速三位數也放得下、不壓到隔壁格
  return `<section class="ovc ${lv}" data-key="ovc">`
    + `<div class="ovh"><span class="ovg"><b data-x>${hi.hi}</b><small data-x>${hi.date}</small></span>`
    + (wx ? `<span class="ovwx" data-key="ovwx"><i aria-hidden="true">${wx.icon}</i><b class="num" data-x>${wx.t}°</b></span>` : "") + `</div>`
    + (wx ? `<p class="ovtip" data-key="ovtip" data-x>${wx.place ? `<span class="ovpl">${I("mpin")}${esc(wx.place)}</span>・` : ""}${esc(wx.word)}${wx.tip ? `・${esc(wx.tip)}` : ""}</p>` : "")
    + `<div class="ovs" data-key="ovs"${go}><i class="hld"></i><span class="hlt"><b data-x>${t}</b>${sub ? `<small data-x>${esc(sub)}</small>` : ""}</span>`
    + `<span class="hlr"><b class="num" data-x>${LOST ? "—" : on}<em>／${n}</em></b><small>台在線</small></span>${first ? CHEV : ""}</div>`
    + `<div class="ovkk">${tile("d", "down", "下載", sz(rx) + "/s", `<span class="num" title="上傳">${I("up")}${sz(tx)}/s</span>`)}${tr.length ? tile("m", "month", "本月流量", sz(used), pj ? `預估 ${sz(pj)}` : "　") : ""}${ua != null ? tile("u", "trend", "可用率", upPct(ua), "近 30 天") : ""}</div>`
    + (hi.quote ? `<p class="ovq" data-key="ovq" data-x>${esc(hi.quote)}</p>` : "") + `</section>`;
}
const tgBan = list => list.some(x => !x.node && x.tg_off) ? `<button class="lban" data-tg data-key="ban:tg">${I("bell")}<span><b>Telegram 通知還沒設定</b><small>出事不會通知你</small></span>${CHEV}</button>` : "";
/* ── 工具（服務）：選到那台主機的雲端硬碟、遠端下載、每日備份、AdGuard、加密筆記、相簿分享，再加上機場起降
   工具分頁兩欄大方塊（2026-12-04 使用者要求：大格子直接看到正在運作的內容，不要常用工具）：
   上面圖示＋狀態膠囊（st＝［字, 顏色］；每日備份 st 是 null，問完主機才填）、中間名字＋一句現況、最下面一條即時資訊（容量條、下載進度、最近 7 天備份） ── */
function svcs(me){
  const out = [], it = (id, ic, t, attrs, desc, st, foot = "", tag = "button") => out.push({id, ic:ic.split(":")[0], cls:ic.split(":").pop(), t, attrs, desc, st, foot, tag});   // ic：「圖示:顏色」（顏色只寫一個就跟圖示同名）
  const hint = t => `<span class="thint" data-x>${t}</span>`;
  if (me && me.online) {
    const node = esc(me.node || ""), name = esc(me.name), c = me.cloud && safeUrl(cloudHref(me.cloud)) ? me.cloud : null;
    if (c) {
      const pct = c.total ? Math.round(c.pct) : null;
      it("cloud", "cloud", "雲端硬碟", `href="${esc(cloudHref(c))}"${ssoAttr(me)} target="_blank" rel="noopener noreferrer"`, c.total ? `${size(c.used)} / ${size(c.total)}` : "加密儲存空間",
        pct == null ? ["", ""] : [`${pct}%`, pct >= 90 ? "bad" : pct >= 75 ? "warn" : ""], pct == null ? "" : wave(pct), "a");
      const d = me.dl || {}, cur = d.cur, dl = dlTileState(me);
      it("dl", "dl", "遠端下載", `data-dl="${node}" data-name="${name}"`, cur ? esc(cur.n) : dl.sub, dl.st,
        cur ? (cur.pct != null ? wave(cur.pct, "") : hint(rate(cur.bps || 0))) : hint(d.wait ? `排隊 ${d.wait} 個` : dl.foot));   // 正在下載：檔名、進度條（不知道多大就寫速度）
    }
    it("bk", "archive", "每日備份", `data-bk="${node}" data-label="${name}"`, `<span class="tdesc bkst" data-n="${node}" data-keep data-ld>讀取中…</span>`, null,
      `<span class="bkdots" data-keep>${"<i></i>".repeat(7)}</span>${hint("最近 7 天")}`);
    if (me.adblock) { const a = me.adblock;
      it("ab", "noad:dnsf", "AdGuard Home", `data-ab="${node}" data-name="${name}"`, a.err ? "點進檢查連線與防火牆" : a.on ? (a.pct != null ? `擋掉 ${a.pct}% 的查詢` : "加密 DNS 擋廣告") : "啟用專屬擋廣告 DNS", abSt(a),
        a.on && a.pct != null ? wave(a.pct, "") : hint(a.on ? "DoT / DoH 加密連線" : "一鍵安裝設定")); }
    it("nt", "note", "加密筆記", `data-notes="${node}" data-name="${name}"`, me.notes ? "Joplin 同步已開啟" : "Joplin 端對端加密同步", me.notes ? ["", ""] : ["未開啟", ""]);
    if (c) { const pend = me.albums_pend || 0, n = me.albums || 0;
      it("alm", "album", "相簿分享", `data-album="${node}" data-name="${name}"`, n ? `${n} 本分享中` : pend ? "朋友放了照片等你確認" : "加密照片牆與影片分享",
        pend ? [`${pend} 張待確認`, "act"] : ["", ""]); }   // 膠囊只放要你處理的（待確認），說明寫現況，兩邊不寫同一件事
  }
  it("fly", "plane:fly", "機場起降", "data-fly", FLYS.name ? `${esc(FLYS.name)}・看板與雷達` : "即時看板與塔台雷達", ["", ""]);
  return out;
}
const svBadge = x => !x.st ? `<span class="tbadge bkbdg" data-n="${x.attrs.match(/data-bk="([^"]*)"/)[1]}" data-keep data-ld></span>` : tBadge(x.st[0], x.st[1]);
const svTile = x => `<${x.tag} class="tbx" ${x.attrs} data-key="tb:${x.id}"><span class="ttop"><span class="svi ${x.cls}">${I(x.ic)}</span><span class="trgt">${svBadge(x)}<span class="tgo${x.tag === "a" ? "" : " nx"}">${x.tag === "a" ? EXT : CHEV}</span></span></span>`
  + `<span class="tmeta"><b>${x.t}</b>${/^<span/.test(x.desc) ? x.desc : `<small class="tdesc" data-x>${x.desc}</small>`}</span><span class="tfoot">${x.foot}</span></${x.tag}>`;
/* ── 主機分頁（2026-12-03 方案一：首頁和主機合成一個分頁）：總覽卡（問候、天氣、連線、重點數字、心情小語）、Telegram 橫幅，
   手機下面接全部主機（點了原地展開）；電腦寬度主機卡在右邊那欄，這裡改放近期紀錄、近 30 天上線 ── */
function homeScreen(list, desk = false){
  const head = desk ? topbar({lead:"", title:"哨站", cls:"pagebar"}) : `<header class="tbar hhd" data-key="tbar"><div class="hbr"><small>SENTINEL</small><b>哨站</b></div></header>`;   // 夠寬時跟旁邊、跟其他頁同一種標題列
  const body = homeCard(list) + tgBan(list) + (desk ? deskRecent(list) + deskUptime(list) : hostCards(list));
  return head + `<div class="lscroll hscr" data-key="hs">${body}</div>`
    + (!desk ? `<button class="fab" data-addhost data-key="fab" title="新增主機" aria-label="新增主機">${I("plus")}</button>` : "");
}
/* 電腦寬度右邊那欄：全部主機的卡（標題列寫幾台在線，右邊全部收起／展開、新增主機；手機的新增是右下的圓鈕） */
function hostsPane(list){
  const {on, n} = healthInfo(list), add = `<button class="iconbtn" data-addhost title="新增主機" aria-label="新增主機">${I("plus")}</button>`;
  return topbar({lead:"", title:"主機", sub:LOST ? "資料未更新" : `${on}／${n} 台在線`, cls:"pagebar", acts:expAllBtn(list) + add})
    + `<div class="mscroll host-monitor hosts-pane" data-key="ms"><div class="mwrap" data-key="mw">${hostCards(list)}</div></div>`;
}
/* ── 工具分頁：常用工具（最多 4 個）、其他工具 ── */
/* 工具分頁看哪一台（TOOLH，記在這台瀏覽器 vs-toolh；那台移除了就回主要主機） */
const toolHost = list => list.find(x => keyOf(x) === TOOLH) || list.find(x => !x.node);
function toolsScreen(list){
  const me = toolHost(list), sv = svcs(me);
  const chips = list.length > 1 ? `<div class="fchipbar" data-key="tch">${byOrder(list).map(x => `<button class="lfc${x === me ? " on" : ""}" data-toolh="${esc(keyOf(x))}" data-key="th:${esc(keyOf(x))}" aria-pressed="${x === me}">${esc(x.name)}${x.online ? "" : `<small>連不上</small>`}</button>`).join("")}</div>` : "";   // 選哪一台的工具（主機資訊裡不再列一次）
  const head = topbar({lead:"", title:"工具", cls:"lhd pagebar"}) + chips;
  const off = me && !me.online ? `<p class="hnote" data-key="toff">${esc(me.name)} 連不上，只剩機場起降</p>` : "";
  return head + `<div class="lscroll" data-key="ls:${esc(me ? keyOf(me) : "")}">${off}<div class="tgrid" data-key="tg" data-keyed>${sv.map(svTile).join("")}</div></div>`;   // 換一台整塊換（每日備份的狀態是問完主機才填的，不能留著上一台的）
}
/* 電腦寬度的主機分頁：最近 5 則紀錄、每台近 30 天上線 */
function deskRecent(list){
  const recent = dropStart(allEvents(list)).slice(0, 5).map(e => {
    const date = new Date(e.t * 1000), stamp = Number.isFinite(date.getTime()) ? date.toISOString() : "";
    return `<li class="desk-event" data-key="ev:${esc(e.k)}:${e.kind}:${esc(e.text)}"><span aria-hidden="true">${evEmo(e)}</span>
      <span><b title="${esc(e.h)}">${esc(e.h)}</b><span>${evTx(e)}</span></span><time class="num" datetime="${stamp}" data-x>${when(e.t)}</time></li>`;
  }).join("");
  return `<div class="hsec" data-key="hs:rec"><h2>近期紀錄</h2><button class="hsb" data-logall="" data-key="all">查看全部</button></div>`
    + `<ul class="desk-recent" data-key="events" data-keyed>${recent || '<li class="desk-empty" data-key="empty">目前沒有紀錄</li>'}</ul>`;
}
function deskUptime(list){
  const rows = byOrder(list).map(s => `<div class="desk-up" data-key="up:${esc(keyOf(s))}"><b>${esc(s.name)}</b>${desktopUptime(s)}</div>`).join("");
  return `<div class="hsec" data-key="hs:up"><h2>近 30 天上線</h2></div><div class="desk-ups" data-key="ups" data-keyed>${rows}</div>`;
}
function desktopUptime(s){
  const days = s.up30 || [];
  const bars = Array.from({length:30}, (_, i) => {
    const v = days[i], day = i === 29 ? "最新一天" : `往前 ${29 - i} 天`;
    const value = v == null ? "沒有資料" : upPct(v);
    const lv = v == null ? "" : v >= 99.995 ? "ok" : v >= 95 ? "warn" : "bad";
    return `<i class="${lv}" title="${day}・${value}"></i>`;
  }).join("");
  return `<span class="desk-up-row" data-key="uptime"><small>近 30 天上線率</small><span class="desk-up-days" aria-hidden="true">${bars}</span><span class="num" data-x>${upPct(upAvg(days))}</span></span>`;
}
const tsShort = t => { const d = new Date(t * 1000), n = new Date(); return d.toDateString() === n.toDateString() ? hm(t) : `${d.getMonth() + 1}/${d.getDate()}`; };
/* ── 中間：全部主機（重點數字＋所有主機的紀錄，像一個群組的訊息） ── */
function allScreen(list, time, desktop = false){
  const fl = LOGH;   // 右上角只挑「哪一台」；種類用下面那排切換鈕
  const acts = LIST.length < 2 ? "" : COARSE.matches   // 手機：用系統自己的選擇器（iPhone 的選項清單、安卓的對話框）；電腦照舊用網頁選單
    ? `<label class="iconbtn natsel${fl ? " act" : ""}" title="篩選紀錄">${I("filter")}<select data-logsel data-keep aria-label="篩選紀錄"></select></label>`
    : `<button class="iconbtn${fl ? " act" : ""}" data-logmenu title="篩選紀錄">${I("filter")}</button>`;
  const lead = desktop ? `<button class="iconbtn" data-tab="home" title="返回總覽" aria-label="返回總覽">${I("back")}</button>` : "";
  const head = topbar({lead, title:"紀錄", acts, cls:"pagebar"});
  const is = issuesOf(list), lv = LOST || list.some(s => !s.online || lvOf(s) === "bad") ? "bad" : is.length ? "warn" : "ok";
  const pin = !desktop && is.length ? `<button class="pinb ${lv}" data-go="h:${esc(keyOf(is[0].s))}" data-key="pin"><i></i><span><b>${esc(LOST || is.length > 1 ? headline(list) : is[0].t ? "1 件事要留意" : "1 台主機連不上")}</b><small>${esc(is[0].t ? `${is[0].s.name}・${is[0].t}` : `${is[0].s.name} 連不上`)}${is.length > 1 ? `　還有 ${is.length - 1} 件` : ""}</small></span>${CHEV}</button>` : "";
  const ev0 = allEvents(list).filter(e => !LOGH || e.k === LOGH).filter(LOGK[LOGF] || LOGK[""]), ev = dropStart(LOGH ? ev0 : groupEv(ev0)).slice().reverse();   // 跟 Telegram 聊天一樣舊的在上、最新的在最下面
  const host = LOGH ? `<button class="fpill" data-logclear data-key="fh">${esc((list.find(x => keyOf(x) === LOGH) || {}).name || "")}${I("x")}</button>` : "";
  const chip = `<div class="fchipbar" data-key="fcb">${Object.keys(LOGL).map(k => `<button class="lfc${LOGF === k ? " on" : ""}" data-logf="${k}" data-key="lf:${k || "all"}" aria-pressed="${LOGF === k}">${LOGL[k]}</button>`).join("")}${host}</div>`;   // 篩選一直放在上面，不用打開選單才知道有哪些
  const status = LOST && !pin ? `<div class="log-status" data-key="log-status" role="status">連線中斷，重試中…</div>` : "";
  return head + chip + pin + status + `<div class="mscroll tlb" data-key="ms"><div class="mwrap" data-key="mw">${timeline(ev, list.length > 1)}</div>`
    + `<button class="tldn" data-tlend data-key="tldn" aria-label="跳到最新" tabindex="-1">${I("down")}</button></div>`;   // 黏在捲動區右下角（不會壓到分頁列）
}
/* 紀錄篩選的系統選擇器：選項跟網頁選單一樣（種類、哪一台）；選擇器打開時不動它 */
const COARSE = matchMedia("(pointer:coarse)");
function logSelSync(){
  document.querySelectorAll("#app select[data-logsel]").forEach(sel => {
    if (sel === document.activeElement) return;
    const o = (v, l) => `<option value="${esc(v)}">${esc(l)}</option>`;
    const html = o("h:", "全部主機") + LIST.map(x => o("h:" + keyOf(x), x.name)).join("");
    if (sel._h !== html) { sel._h = html; sel.innerHTML = html; }
    sel.value = "h:" + LOGH;
    if (!sel._on) { sel._on = 1; sel.addEventListener("change", () => { const v = sel.value; LOGH = v.slice(2); sel.blur(); render(LIST); }); }
  });
}
/* 紀錄捲動：第一次打開停在最下面（最新的）；本來就在最下面的，新的進來跟著到底；不在最下面時右下角出現「↓」 */
function tlStick(prev){
  for (const [sc, bot] of prev) if (sc.isConnected && bot) sc.scrollTop = sc.scrollHeight;
  document.querySelectorAll("#app .mscroll.tlb").forEach(sc => {
    if (!sc._tl) { sc._tl = 1; sc.scrollTop = sc.scrollHeight; sc.addEventListener("scroll", () => tlAway(sc), {passive:true}); }
    tlAway(sc);
  });
}
function tlAway(sc){ const s = sc.closest("[data-scr]"); if (s) s.classList.toggle("tlup", sc.scrollHeight - sc.scrollTop - sc.clientHeight > 160); }
/* 紀錄：照日期分段，每一筆是一個泡泡（哪一台說的、說了什麼、幾點） */
function timeline(ev, many){
  if (!ev.length) return `<div class="svc" data-key="none"><span>目前沒有事件</span></div>`;
  let h = "", day = "";   // 一天一組：日期只黏在自己那組上面，捲到隔天就被頂走，不會兩個疊在一起；代號用日期（過了午夜「今天」變「昨天」只換字）
  const who = e => evMany(e) ? "*" + e.k : e.k, sameAs = (a, b) => !!a && !!b && who(a) === who(b) && dayOf(a.t) === dayOf(b.t);
  ev.forEach((e, i) => {
    const d = new Date(e.t * 1000).toDateString();
    if (d !== day) { h += `${day ? "</section>" : ""}<section class="tlday" data-key="g:${d}" data-keyed><div class="svc day" data-key="d"><span>${dayOf(e.t)}</span></div>`; day = d; }
    h += evBubble(e, many, !sameAs(ev[i - 1], e), !sameAs(e, ev[i + 1]));   // 同一台連著說的：名字只寫第一則、頭像和尾巴只在最後一則（Telegram 的訊息分組）
  });
  return `<div class="tl" data-key="tl" data-keyed>${h}</section></div>`;
}
/* 每一則前面的表情符號：跟 Telegram 通知同一套（sentinel.py 的 ev_line），代替以前的圓形小圖示 */
function evEmo(e){
  const t = String(e.text || ""), k = e.kind;
  if (/^(系統更新完成|已恢復：|下載好了：)/.test(t)) return "✅";
  if (/^(系統更新失敗|重新開機失敗|下載失敗：)/.test(t) || (/^哨兵更新/.test(t) && /失敗/.test(t))) return "❌";
  if (/自動續期/.test(t)) return k === "ok" ? "✅" : "❌";
  if (/^主機重新開機了|^從網頁重新開機/.test(t)) return "🔄";
  if (/^相簿上傳：/.test(t)) return "📥";
  if (/^相簿截圖：/.test(t)) return "🔒";
  if (/^安全檢查：/.test(t)) return "🔐";
  if (k === "info" && /登入了主機|SSH 登入/.test(t)) return "🔑";
  if (k === "info" && /配對|監看/.test(t)) return "🔗";
  if (k === "info" && /密碼|手機金鑰|PIN/.test(t)) return "🔐";
  return {bad:"🔴", warn:"🟠", ok:"✅"}[k] || "ℹ️";
}
function evBubble(e, many, top = true, bot = true){
  const s = many && !evMany(e) && LIST.find(x => keyOf(x) === e.k);
  const av = !many ? "" : !bot ? `<span class="eba"></span>` : evMany(e) ? `<span class="cav ic num"><i>${e.hs.length}</i></span>` : s ? cav(s) : `<span class="cav pk5"><i>${esc([...(e.h || "?")][0])}</i></span>`;   // 好幾台同一件事：頭像是台數
  const go = many && s ? ` data-go="h:${esc(e.k)}" role="button" tabindex="0" aria-label="${esc(s.name)}：${esc(e.text)}"` : "";   // 點了到那台主機
  const hot = e.kind === "bad" || e.kind === "warn";   // 要注意的（異常、注意）：表情符號改成泡泡下面一顆小膠囊（像 Telegram 的心情回應），一眼看得出來
  const meta = `<span class="ebm num">${e.n > 1 && !hot ? `×${e.n} ` : ""}<time>${hm(e.t)}</time></span>`;   // 時間跟在最後一行右下角（Telegram 的寫法）
  const hs = many ? (evMany(e) ? e.hs : [e.h]) : [];
  const chip = hot ? `<div class="erw"><span class="erx ${e.kind}" title="${e.kind === "bad" ? "異常" : "注意"}">${evEmo(e)}${e.n > 1 ? `<b class="num">${e.n}</b>` : ""}${hs.length ? `<span class="hst">${hs.slice(0, 3).map(hsMini).join("")}</span>` : ""}</span>${meta}</div>` : "";
  return `<div class="ev eb ${e.kind}${top ? " top" : ""}${bot ? " bot" : ""}${go ? " go" : ""}${many && evMany(e) && EVOPEN.has(e.k) ? " open" : ""}" data-key="${esc(e.k)}|${e.kind}:${esc(e.text)}"${go}>${av}<div class="ebb">${many && top ? `<div class="ebn">${evWho(e)}</div>` : ""}
    <div class="ebt">${hot ? evTx(e) : `<span class="emo" aria-hidden="true">${evEmo(e)}</span> ${evTx(e)}<span class="ebs" aria-hidden="true">${e.n > 1 ? `×${e.n} ` : ""}${hm(e.t)}</span>${meta}`}</div>${chip}${many && evMany(e) ? `<div class="ehs"><div><div>${esc(e.hs.join("、"))}</div></div></div>` : ""}</div></div>`;
}
/* 紀錄的篩選選單：看哪一種、看哪一台 */
function logMenu(btn){
  closeMenu();
  const it = (a, v, on, l) => `<button ${a}="${esc(v)}"${on ? ` class="on"` : ""}>${on ? I("check") : `<span class="ckh"></span>`}<span>${l}</span></button>`;
  const m = document.createElement("div"); m.className = "lmenu hmenu hlist";
  m.innerHTML = it("data-logh", "", !LOGH, "全部主機") + LIST.map(x => it("data-logh", keyOf(x), LOGH === keyOf(x), esc(x.name))).join("");
  document.body.appendChild(m);
  placeMenu(m, btn, r => r.right - m.offsetWidth);
  menuIn(m); window._menu = m; window._menu._by = btn; histMark(m);
  setTimeout(() => m.addEventListener("click", () => closeMenu()), 0);
}
/* ── 中間：一台主機：名字、狀態、要留意的事、四格即時數字、圖表、流量（這台的紀錄在「紀錄」那頁用 ⋯ 選單篩出來，不在這裡重複） ── */
function hostMain(s){
  const ph = !DESK.matches, hs = PREF.show.chart ? histFor(s) : null;
  const cpCard = PREF.show.chart ? `<div class="cc" data-key="cp"><div class="cch"><span class="lg"><i style="background:${COL.cpu}"></i>處理器</span><span class="lg"><i style="background:${COL.mem}"></i>記憶體</span>${rangeSeg()}</div>
    <div class="cbox">${chartOr(hs, cid(s, ph ? "m" : "a"), x => [{data:x.cpu, color:COL.cpu, name:"處理器"}, {data:x.mem, color:COL.mem, name:"記憶體"}], {max:100, grid:1, fmt:v => Math.round(v) + "%", h: ph ? 130 : 160})}</div></div>` : "";
  const npCard = PREF.show.net ? `<div class="cc" data-key="np"><div class="nets"><div class="nt">${IC("down")}<div class="nv" title="下載">${rate(s.net.rx)}</div></div><div class="nt">${IC("up")}<div class="nv" title="上傳">${rate(s.net.tx)}</div></div></div>
    ${hs ? `<div class="cbox wide">${chartOr(hs, cid(s, ph ? "n" : "b"), x => [{data:x.rx, color:COL.rx, name:"下載"}, {data:x.tx, color:COL.tx, name:"上傳"}], {grid:1, bin:1, fmt:rate, h: ph ? 104 : 120})}</div>` : ""}</div>` : "";
  const ioCard = PREF.show.chart && hs && !hs.err && hs.rd ? ioCards(s, hs, ph) : "";
  return `<div class="cgrid" data-key="cg">${cpCard}${npCard}${ioCard}</div>` + trafficCard(s);
}
/* ── 右欄：主機資訊（像 Telegram 的個人資料：大頭像、快捷鍵、一段一段的資訊與工具） ── */
function infoScreen(s){
  const k = esc(keyOf(s)), node = esc(s.node || ""), name = esc(s.name), D = DESK.matches;
  const head = topbar({lead:backBtn("d"), title:"主機資訊"});
  const st = !s.online ? `連不上${s.last_seen ? `・${esc(ago(s.last_seen))}` : ""}` : lvOf(s) === "ok" && !issueN(s) ? "" : `${issueN(s)} 件事要留意`;   // 沒事不寫字
  const c = s.online && s.cloud && safeUrl(cloudHref(s.cloud)) ? s.cloud : null;
  const qa = [`<button class="qa" data-logall="${k}">${I("log")}<span>紀錄</span></button>`,   // 工具都在工具分頁（上面選這台），這裡不重複
    s.online ? `<button class="qa" data-rename="${node}" data-name="${name}">${I("edit")}<span>編輯</span></button>` : "",
    s.online ? `<button class="qa warn" data-reboot="${node}" data-name="${name}">${I("power")}<span>重新開機</span></button>` : ""].join("");
  const pl = place(s), fl = PREF.show.flag && s.geo ? flag(s.geo.cc) : "";
  const prof = `<div class="prof" data-key="prof">${cav(s, true)}<b class="pn">${name}</b>${pl ? `<span class="pl">${fl}${esc(pl)}</span>` : ""}<small class="ps ${s.online ? lvOf(s) : "bad"}" data-x>${st}</small>${qa ? `<div class="qas">${qa}</div>` : ""}</div>`;
  if (!s.online) return head + `<div class="rscroll host-info" data-key="rs">${prof}${s.node ? `<div class="group" data-key="g-x">${peerRow(s)}${rmRow(s)}</div>` : ""}</div>`;
  const sec = (key, title, body, btn = "") => body ? `<div class="lbl" data-key="l${key}">${title}${btn}</div>${body}` : "";
  const L = linksOf(s).filter(x => !x.fixed);
  return head + `<div class="rscroll host-info" data-key="rs">${prof}`
    + specCard(s) + itemsCard(s) + topCard(s)
    + sec("k", "常用連結", L.length ? `<div class="group" data-key="g-lk">${L.map(x => linkRow(x, esc(linkSt(x)))).join("")}</div>` : "", `<button type="button" data-rename="${node}" data-name="${name}">編輯</button>`)
    + (s.node ? `<div class="group gx" data-key="g-x">${rmRow(s)}</div>` : "") + `</div>`;
}
const rmRow = s => `<button class="li danger" data-rmhost="${esc(s.node)}" data-name="${esc(s.name)}"><span class="ico bad">${I("trash")}</span><span class="lab">移除主機</span></button>`;
const peerRow = s => `<button class="li" data-peeredit="${esc(s.node)}">${IC("link", "")}<span class="lab">更改連線網址<small>${esc(s.error && s.error !== "連不上" ? s.error : "對方的網址或連接埠換了")}</small></span>${CHEV}</button>`;
/* 設定列：右邊是勾或數字（設好了），沒設好寫字 */
const setRow = (attr, ic, l, st) => {
  const c = STCACHE[st], v = c ? (!c.b ? "" : c.b === true ? "✓" : String(c.b)) : "", bh = c && c.b === true ? I("check") : v;
  return `<button class="li" ${attr}>${IC(ic, "")}<span class="lab">${l}<small class="${st}${c && c.on ? " on" : ""}" data-keep data-ld>${c ? esc(c.t) : "讀取中…"}</small></span><span class="stb${c && typeof c.b === "number" ? " n" : ""}" data-keep${c && c.b ? ` data-v="${esc(v)}"` : " hidden"}>${bh}</span>${CHEV}</button>`;
};
/* 有新版的主機幾台（設定分頁、「主機維護」那一列的數字） */
/* 幾台有新版：讀過狀態就照讀到的（更新中不算），還沒讀就先看 /api/all 給的 self_has */
const upCount = list => list.filter(x => { if (!x.online) return false; const d = SELFST[keyOf(x)];
  return d ? !!((d.has && !d.running) || (d.cloud && d.cloud.has && !d.cloud.running)) : !!x.self_has; }).length;
/* 讀到新狀態後數字變了才重畫（設定分頁、主機維護那列的數字） */
const upRecount = n => { if (upCount(LIST) !== n) render(LIST); };
/* 設定 → 主機維護：上面「N 項有新版・全部更新」，好幾台時一排主機名稱選一台（跟工具分頁一樣），下面是那台的版本、安全、密碼 */
let MNTH = store("vs-mnth") || "";
const maintHost = list => list.find(x => keyOf(x) === MNTH && x.online) || list.find(x => !x.node && x.online) || list.find(x => x.online);
function maintPage(list){
  const on = list.filter(x => x.online), s = maintHost(list);
  const chips = on.length > 1 ? `<div class="fchipbar" data-key="mch">${byOrder(on).map(x => `<button class="lfc${x === s ? " on" : ""}" data-mnth="${esc(keyOf(x))}" data-key="mh:${esc(keyOf(x))}" aria-pressed="${x === s}">${esc(x.name)}</button>`).join("")}</div>` : "";
  if (!s) return `<div class="rscroll settings-scroll" data-key="ss"><p class="hnote" data-key="moff">主機都連不上</p></div>`;
  const node = esc(s.node || ""), name = esc(s.name);
  const rows = `<div class="group" data-key="g-h:${esc(keyOf(s))}" data-keyed>${selfRowHtml(s)}${sysRow(s)}${secRow(s)}`
    + `<button class="li" data-key="pw" data-newtok="${node}" data-label="${name}">${IC("key", "")}<span class="lab">換一組新密碼<small>舊密碼會立刻失效</small></span>${CHEV}</button>`
    + (s.keep ? `<label class="li" data-key="keep">${IC("keep", "")}<span class="lab">Oracle 防回收${keepLine(s.keep)}</span><input type="checkbox" class="tog" data-keepalive="${node}" aria-label="Oracle 防回收" ${s.keep.on ? "checked" : ""}></label>` : "")
    + (s.node ? "" : setRow(`data-key="pair" data-pair`, "link", "配對暗號", "pairst")) + `</div>`;
  return chips + `<div class="rscroll settings-scroll" data-key="ss:${esc(keyOf(s))}"><div class="selfsum" data-key="selfsum" data-keep data-ld>${selfSumHtml()}</div>`
    + `<div class="lbl" data-key="lm">維護<button data-selfcheck>檢查新版</button></div>${rows}</div>`;
}
/* ── 設定：首頁是分類（通知與整合、帳號與安全、外觀），點進去才是細項；登出自己一段放最下面
   電腦介面蓋在中間一層、iOS／Android 是分頁（電腦寬度在左欄）、手機電腦介面推進來一層 ── */
const SETP = {int:["通知與整合", "intg"], sec:["帳號與安全", "acct"], host:["主機維護", "maint"], look:["外觀", "look"]};
function setScreen(list, id = "set"){
  const on = list.filter(s => s.online), self = on.some(s => !s.node), me = list.find(x => !x.node);
  const sub = id.startsWith("set:") ? id.slice(4) : "", page = SETP[sub];
  const chips = sub === "host" && on.length > 1;   // 主機維護上面有選主機那排：標題列不浮在內容上（跟工具分頁一樣），不然那排會被蓋住
  const head = topbar({lead:sub ? backBtn("p") : "", title:page ? page[0] : "設定", cls:page && !chips ? "" : "pagebar"});
  const pk = PK_OK && self, sky = self && !SHARE;
  if (sub === "int") return head + `<div class="rscroll settings-scroll" data-key="ss">`
    + `<div class="group" data-key="g-tg">${setRow("data-tg", "bell", "Telegram 通知", "tgst")}</div>`
    + (sky ? `<div class="lbl" data-key="lsky">機場起降</div><div class="group" data-key="g-sky">${setRow("data-sky", "sky", "OpenSky 帳號", "skyst")}</div>` : "") + `</div>`;
  if (sub === "sec") return head + `<div class="rscroll settings-scroll" data-key="ss">`
    + (pk || self ? `<div class="group" data-key="g-sec">${pk ? setRow("data-pk", "finger", "手機金鑰登入", "pkst") : ""}${self ? setRow("data-pin", "pin", "PIN 碼登入", "pinst") + setRow("data-sess", "devices", "登入的裝置", "sessst") : ""}</div>` : `<div class="lnone" data-key="none">這台連不上，等一下再來</div>`) + `</div>`;
  if (sub === "host") return head + maintPage(list);
  if (sub === "look") {
    const accMap = Object.fromEntries([...ACCENTS, ["rainbow", "彩色"]]);
    const sw = ACCENTS.map(([v, l]) => `<button class="${PREF.accent === v ? "on" : ""}" data-pref="accent" data-val="${v}" data-accent="${v}" title="${l}" aria-label="${l}">${I("check")}</button>`).join("")
      + `<button class="rbsw${PREF.accent === "rainbow" ? " on" : ""}" data-pref="accent" data-val="rainbow" title="彩色" aria-label="彩色">${I("check")}</button>`;
    const thp = `<div class="li col thpw" data-key="thp"><div class="thp" aria-hidden="true"><div class="thp-top"><span class="thp-av"></span><span class="thp-nm"><b></b><s></s></span><u>正常</u></div>
      <div class="thp-bars"><i style="--v:.62"></i><i style="--v:.38"></i><i style="--v:.8"></i></div></div>
      <div class="thp-roles" aria-hidden="true"><span class="r-p">主色</span><span class="r-pc">容器</span><span class="r-tc">配角</span><span class="r-ok">正常</span><span class="r-warn">注意</span><span class="r-bad">異常</span></div></div>`;
    return head + `<div class="rscroll settings-scroll" data-key="ss"><div class="group" data-key="g-look">${thp}
      <div class="li col"><span class="lab">主題</span>${lkPick("theme", [["auto", "自動"], ["light", "淺色"], ["dark", "深色"]], v => v === "auto" ? `<span class="lkh">${lkMini("light")}${lkMini("dark")}</span>` : lkMini(v))}</div>
      <div class="li col"><span class="lab sw-head"><span>主題色</span><span class="sw-val"><i></i>${esc(accMap[PREF.accent] || "藍")}</span></span><div class="sww"><div class="sw" data-slide>${sw}</div></div></div>
      <div class="li col"><span class="lab">配色風格</span>${lkPick("tone", [["soft", "柔和"], ["vivid", "鮮明"], ["calm", "素雅"]], v => lkMini(document.documentElement.dataset.mode || "light", v))}</div>
      <div class="li col"><span class="lab">文字大小</span>${lkPick("size", [["s", "小"], ["m", "中"], ["l", "大"]], v => `<i class="lkz ${v}">字</i>`)}</div>
      <label class="li"><span class="lab">動畫</span>${tog("motion", "動畫")}</label>
      <button class="li" data-shows><span class="lab">要顯示的內容<small class="showst">${showSum()}</small></span>${CHEV}</button></div>
      <div class="lbl" data-key="lrst"></div><div class="group" data-key="g-rst"><button class="li" data-reset><span class="ico info">${I("reset")}</span><span class="lab">恢復預設值</span></button></div></div>`;
  }
  const prof = `<div class="prof" data-key="prof"><span class="cav big brand">${BRAND}</span><b class="pn">哨站</b><small class="ps">${revTxt(me) ? `${esc(revTxt(me))}・` : ""}${list.length} 台主機</small></div>`;
  const tgOff = list.some(x => !x.node && x.tg_off), nUp = upCount(list);
  const cat = (k, small, badge = "") => `<button class="li" data-go="set:${k}" data-key="c:${k}">${IC(SETP[k][1], "")}<span class="lab">${SETP[k][0]}<small>${small}</small></span>${badge}${CHEV}</button>`;
  const THN = {light:"淺色", dark:"深色"};
  const cats = cat("int", tgOff ? "Telegram 還沒設定" : sky ? "Telegram・OpenSky" : "Telegram", tgOff ? `<span class="stb n warn" aria-label="還沒設定">!</span>` : "")
    + (pk || self ? cat("sec", [pk && "手機金鑰", self && "PIN 碼", self && "登入的裝置"].filter(Boolean).join("・")) : "")
    + (on.length ? cat("host", nUp ? `${nUp} 台有新版` : "哨站・系統・安全檢查", nUp ? `<span class="stb n">${nUp}</span>` : "") : "")
    + cat("look", `${PREF.theme === "auto" ? "跟著系統" : THN[PREF.theme]}`);
  const out = `<div class="group" data-key="g-out"><button class="li danger" data-logout><span class="ico bad">${I("logout")}</span><span class="lab">登出</span></button></div>`;
  return head + `<div class="rscroll settings-scroll" data-key="ss">${prof}<div class="group" data-key="g-cat">${cats}</div><div class="lbl" data-key="lo"></div>${out}</div>`;
}
let NAVSWIPE = 0;
let NAVVEL = 0;                                     // 往右滑放開時手指滑多快（px／毫秒）：剩下的距離照這個速度滑完
/* 手機：往右滑退回上一層（畫面跟著手指走，放開超過三成或甩得夠快就退回）
   手指按下時什麼都不做；確定是往右滑才把上一層畫在底下（以前每點一下都偷偷多畫一整層、而且沒拿掉，
   越點越多，往右滑時拖到的是看不見的那層，iPhone 上像是手勢沒反應、安卓一直重畫） */
(function(){
  let x0 = 0, y0 = 0, t0 = 0, top = null, under = null, lock = 0, on = false, pts = [];   // pts：最近幾下手指的位置和時間（放開時算「最後那一下」多快，不是整段平均）
  /* iPhone、iPad：按下去那一刻才掛的 touchmove 擋不住捲動（Safari 在按下時就決定了），往右滑時底下會跟著上下捲；所以一開始就掛在 #app 上 */
  const IOSW = /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
  const off = () => { if (!IOSW) removeEventListener("touchmove", mv); removeEventListener("touchend", end); removeEventListener("touchcancel", end); on = false; };
  const drop = () => { if (under) under.remove(); under = null; top = null; lock = 0; };
  const mv = e => {
    if (!top || e.touches.length > 1 || !top.isConnected) { drop(); return off(); }
    const t = e.touches[0], dx = (t.clientX - x0) / ZM(), dy = (t.clientY - y0) / ZM();
    if (!lock) {
      if (Math.hypot(dx, dy) < 10) return;
      if (!(dx > 0 && dx > Math.abs(dy) * 1.5)) { drop(); return off(); }
      lock = 1;
      const st = top.parentNode;
      under = document.createElement("section"); const ur = STK.length === 2; under.className = "scr under" + (ur ? " root" : ""); under._leaving = 1;   // 底下那一層（真的上一層），跟著手指出來；是分頁那層時連分頁列一起畫
      under.innerHTML = phoneBody(STK[STK.length - 2], LIST, "") + (ur ? tabBar(LIST, STK[0]) : ""); under.style.transform = `translateX(-${UNDX()}%)`; under.style.opacity = UNDO(); st.insertBefore(under, top);
      top.getAnimations().forEach(a => a.cancel());   // 剛推進來的動畫還在：讓手指接手
    }
    if (e.cancelable) e.preventDefault();
    const w = top.offsetWidth, x = Math.max(0, dx), now = performance.now();
    pts.push([now, dx]); while (pts.length > 2 && now - pts[0][0] > 100) pts.shift();
    top.style.transform = `translateX(${x}px)`;
    under.style.transform = `translateX(${(x / w - 1) * UNDX()}%)`; under.style.opacity = UNDO() + (1 - UNDO()) * x / w;
  };
  const end = e => {
    off(); if (!top || !lock) return drop();
    const t = e.changedTouches && e.changedTouches[0], now = performance.now(), dx = t ? Math.max(0, (t.clientX - x0) / ZM()) : 0, w = top.offsetWidth, el = top;
    /* 放手前最後 0.1 秒滑多快（px／毫秒）：慢慢拖再一甩也算；拖過三成又往回拉，就不退 */
    const L = pts[pts.length - 1], p0 = L && pts.find(q => L[0] - q[0] <= 100);   // 最後一次移動之前 0.1 秒內的第一筆；放手前停住超過 0.08 秒就當作沒在甩
    const v = !L ? dx / Math.max(1, now - t0) : now - L[0] > 80 ? 0 : L[0] - p0[0] > 8 ? (L[1] - p0[1]) / (L[0] - p0[0]) : dx / Math.max(1, now - t0);
    pts = [];
    if (e.type === "touchend" && (v > .5 || dx > w * .3 && v > -.2)) {
      top = null; under = null; lock = 0;   // 底下那層留著，等真的上一層換上來（scrSwap 會拿掉），中間不會閃一下空白
      NAVSWIPE = dx; NAVVEL = Math.max(v, 0);
      /* 放手就接著滑出去，不等瀏覽器的返回（iPhone 上要等一下，這段時間畫面停在手指放開的地方，像卡住） */
      if (canAnim()) swipeOut(el, dx);
      navBack();
      clearTimeout(NAVSWT); NAVSWT = setTimeout(() => { if (el.isConnected && !el.classList.contains("gone")) { if (el._out) { el._out.cancel(); el._out = null; } el.style.transform = ""; NAVSWIPE = 0; document.querySelectorAll(".stage>.scr.under").forEach(u => u.remove()); } }, T.long * 2);   // 保險：真的沒退成功才放回原位（scrSwap 換上時會取消）
      return;
    }
    const u = under; top = null; under = null; lock = 0;
    el.style.transform = "";
    if (canAnim()) {
      const rs = getComputedStyle(document.documentElement), d = parseFloat(rs.getPropertyValue("--sm-moderate-01")) || T.fast, ez = rs.getPropertyValue("--sm-standard").trim() || STD;
      el.animate([{transform:`translateX(${dx}px)`}, {transform:"none"}], {duration:d, easing:ez});
      u.animate([{transform:u.style.transform, opacity:u.style.opacity}, {transform:`translateX(-${UNDX()}%)`, opacity:UNDO()}], {duration:d, easing:ez}).onfinish = () => u.remove();
    } else u.remove();
  };
  addEventListener("touchstart", e => {
    if (DESK.matches || STK.length < 2 || e.touches.length > 1 || $("#fly") || window._menu || document.querySelector("#layer .veil")) return;
    const t = e.touches[0];
    if (t.clientX < 16 || e.target.closest("input,textarea,canvas,[data-noswipe],.hpick,.sw")) return;
    const st = $("#app .stage"), cur = st && st.querySelector(":scope>.scr:not(.gone,.under)"); if (!cur) return;
    if (under) under.remove();
    x0 = t.clientX; y0 = t.clientY; t0 = performance.now(); lock = 0; top = cur; under = null; pts = [];
    if (!on) { on = true; if (!IOSW) addEventListener("touchmove", mv, {passive:false}); addEventListener("touchend", end, {passive:true}); addEventListener("touchcancel", end, {passive:true}); }
  }, {passive:true});
  if (IOSW) { const app = $("#app"); if (app) app.addEventListener("touchmove", e => { if (on) mv(e); }, {passive:false}); }
})();

/* 電腦版一次並排幾台（保留給視窗大小改變時判斷要不要重畫） */
const deskCols = () => 1;
const cardMode = () => false;
/* 30 天上線紀錄計算 */
const upAvg = a => { const v = (a || []).filter(x => x != null); return v.length ? v.reduce((x, y) => x + y, 0) / v.length : null; };
const upPct = v => v == null ? "—" : v >= 99.995 ? "100%" : (Math.floor(v * 100) / 100).toFixed(2) + "%";

let TOOLH = store("vs-toolh") || "", ORDER = [];   // TOOLH：工具分頁看哪一台
const tBadge = (text, cls = "") => text ? `<span class="tbadge${cls ? " " + cls : ""}" data-x>${text}</span>` : "";
function dlTileState(s){
  const d = s.dl || {};
  const run = (d.run || 0) + (d.wait || 0), bad = d.bad || 0;
  if (run) return {st: [`進行中 ${run}`, "act"], sub: bad ? `另有 ${bad} 筆失敗` : "正在存到雲端硬碟", foot: "查看進度與佇列"};
  if (bad) return {st: [`失敗 ${bad}`, "bad"], sub: "有下載沒成功", foot: "重試或清除"};
  return {st: ["", ""], sub: "檔案直連・影音網站", foot: "存到雲端硬碟「下載」"};   // 沒事不放膠囊
}

/* 單選指示器滑動（data-slide）：全站（底部分頁列、側欄、時間範圍、分段選單、外觀／主題色）統一走 Sentinel Motion v2（220ms --sm-standard）；機場起降維持原參數。途中再按可從當下位置無縫轉向 */
function slideSel(change){
  const z = ZM(), was = canAnim() ? [...document.querySelectorAll("[data-slide]")].map(b => {
    if (!b.offsetWidth || !b.offsetHeight) return null;
    const g = b.querySelector(":scope>.slide"), on = selOf(b);
    return [b, b.dataset.key, g ? g._now : on && boxIn(b, on, z)];
  }).filter(Boolean) : [];
  change();
  was.forEach(([b0, k, from]) => {
    const alive = e => e.isConnected && !(e.closest("[data-scr]") || {})._leaving;   // 換畫面時找新畫面裡同一個 data-key 的容器（例如手機底部分頁列）
    const b = alive(b0) ? b0 : k && [...document.querySelectorAll(`[data-slide][data-key="${CSS.escape(k)}"]`)].find(alive), on = b && selOf(b);
    if (!from || !on || !b.offsetWidth) return;
    const old = b.querySelector(":scope>.slide"); if (old) { old._stop = 1; old.remove(); }
    const to0 = boxIn(b, on, z);
    if (Math.abs(to0.x - from.x) < 1 && Math.abs(to0.y - from.y) < 1) { if (old) b.classList.remove("sliding"); return; }   // 停在原地：換回它自己的底色
    const g = document.createElement("i"); g.className = "slide"; g._leaving = 1; b.prepend(g); b.classList.add("sliding");   // _leaving：重畫時不要把它當成內容
    const rs = getComputedStyle(document.documentElement), fly = FLYA(b);
    const dur = fly ? T.mid : (parseFloat(rs.getPropertyValue("--sm-moderate-02")) || 220);
    const ez = fly ? EASE : (rs.getPropertyValue("--sm-standard").trim() || STD);
    const t0 = performance.now(), lerp = (a, c, p) => a + (c - a) * p;
    g.animate([{opacity:1}, {opacity:1}], {duration:dur, id:"ui"});              // 滑完之前，自動更新先等一下
    const done = () => {
      if (g._stop) return;
      g._stop = 1;
      b.classList.remove("sliding");
      g.remove();                                                                // 同幀切換：不疊雙層氣泡也不留空白幀
    };
    const tr = c => `translate(${c.x}px,${c.y}px)`;
    if (Math.abs(to0.w - from.w) < 1 && Math.abs(to0.h - from.h) < 1 && to0.r.every((r, i) => Math.abs(r - from.r[i]) < 1)) {
      // 大小一樣（分頁列、側欄、等寬分段）：先就位再交給 GPU 滑動，不閃到原點也不抖動
      Object.assign(g.style, {width:to0.w + "px", height:to0.h + "px", borderRadius:to0.r.map(r => r + "px").join(" "), transform:tr(from)});
      const a = g.animate([{transform:tr(from)}, {transform:tr(to0)}], {duration:dur, easing:ez, fill:"forwards"});
      a.onfinish = a.oncancel = done;
      setTimeout(done, dur + 80);                                                // 保底（R05）：動畫取消或背景停頓也不殘留
      Object.defineProperty(g, "_now", {get(){ const m = new DOMMatrix(getComputedStyle(g).transform); return {x:m.e, y:m.f, w:to0.w, h:to0.h, r:to0.r}; }});
      return;
    }
    const step = now => {
      if (g._stop || !g.isConnected) return;
      const p = Math.min(1, (now - t0) / dur), e = 1 - (1 - p) ** 4, on2 = selOf(b);   // 跟 EASE 差不多的減速
      if (!on2 || !b.isConnected) return g.remove();
      const to = boxIn(b, on2, z), c = {x:lerp(from.x, to.x, e), y:lerp(from.y, to.y, e), w:lerp(from.w, to.w, e), h:lerp(from.h, to.h, e), r:from.r.map((r, i) => Math.max(0, lerp(r, to.r[i], e)))};
      g._now = c;
      Object.assign(g.style, {transform:tr(c), width:c.w + "px", height:c.h + "px", borderRadius:c.r.map(r => r + "px").join(" ")});
      if (p < 1) return requestAnimationFrame(step);
      done();
    };
    step(t0);
  });
}
/* 選到的那一個；data-slide="選擇器" 這種是底色在它裡面的那一塊 */
const selOf = b => { const on = b.querySelector(":scope>.on"); return on && b.dataset.slide ? on.querySelector(b.dataset.slide) : on; };
/* 元素在容器裡的位置（使用次像素精度座標，避免交接時產生 1px 跳動） */
function boxIn(b, el, z){
  const R = b.getBoundingClientRect(), r = el.getBoundingClientRect(), cs = getComputedStyle(el), w = r.width / z, h = r.height / z;
  const rad = ["borderTopLeftRadius", "borderTopRightRadius", "borderBottomRightRadius", "borderBottomLeftRadius"].map(k => Math.min(parseFloat(cs[k]) || 0, w / 2, h / 2));
  return {x:(r.left - R.left) / z - b.clientLeft + b.scrollLeft, y:(r.top - R.top) / z - b.clientTop + b.scrollTop, w, h, r:rad};
}
/* 紀錄：所有主機的事件，依日期分組 */
let LOGF = "", LOGH = "";
const LOGK = {"": () => true, bad: e => e.kind === "bad" || e.kind === "warn", login: e => /登入|金鑰|SSH/.test(e.text), upd: e => /更新|新版/.test(e.text), other: e => e.kind === "ok" || e.kind === "info"};
const LOGL = {"": "全部", bad: "有狀況", login: "登入", upd: "更新", other: "恢復與通知"};
/* 主題色：照色相排一圈（色票本身用 style.css 的 [data-accent] 算出預覽） */
const ACCENTS = [["red", "紅"], ["orange", "橘"], ["amber", "琥珀"], ["lime", "萊姆"], ["green", "綠"], ["teal", "青綠"],
  ["cyan", "天藍"], ["blue", "藍"], ["indigo", "靛藍"], ["purple", "紫"], ["pink", "粉紅"]];
/* 設定：上面是通知與登入、主機，外觀在最後（電腦放右邊欄）；下面「主機」好幾台時跟工具一樣一排主機名稱選一台，只顯示那台的 */
const SHOWS = [["trend", "歷史曲線圖", "chart"], ["net", "網路速度", "net"], ["box", "容器與服務", "items"], ["info", "連線數與 IP", "info"],
  ["flag", "國旗", "flag"], ["month", "每月流量", "traffic"], ["sun", "天氣", "weather", "用這台裝置的位置"], ["quote", "心情小語", "quote"]];
const showSum = () => { const n = SHOWS.filter(x => PREF.show[x[2]]).length; return n === SHOWS.length ? "全部顯示" : n ? `顯示 ${n} 項` : "全部隱藏"; };
const seg = (k, opts) => `<div class="seg" data-slide>${opts.map(([v, l]) => `<button class="${String(getP(k)) === String(v) ? "on" : ""}" data-pref="${k}" data-val="${v}">${l}</button>`).join("")}</div>`;
/* 外觀的選項用小預覽圖代替字：主題是迷你畫面、配色風格用那個風格算出來的顏色、文字大小是三種大小的「字」 */
const lkMini = (m, tone) => `<i class="lkp" data-mode="${m}"${tone ? ` data-tone="${tone}"` : ""}><b></b><s></s><u></u></i>`;
const lkPick = (k, opts, pic, cls = "") => `<div class="lks${cls ? " " + cls : ""}" data-slide=".lkf">${opts.map(([v, l]) => `<button class="lkb${String(getP(k)) === String(v) ? " on" : ""}" data-pref="${k}" data-val="${v}" aria-label="${l}"><span class="lkf">${pic(v)}<i class="lkc">${I("check")}</i></span><small>${l}</small></button>`).join("")}</div>`;
const tog = (k, l) => `<input type="checkbox" class="tog" data-pref="${k}" aria-label="${l}" ${getP(k) ? "checked" : ""}>`;
let SETC = store("vs-setc") || "";
const STCACHE = {}, RAWCACHE = {}, TOOLCACHE = {};   // 設定頁與工具彈窗狀態快取：點開即時顯示，背景再靜默更新
function selfSumHtml(){
  const hosts = LIST.filter(x => x.online && SELFST[keyOf(x)]);
  const pend = hosts.reduce((n, h) => { const d = SELFST[keyOf(h)]; return n + (d.has && !d.running ? 1 : 0) + (d.cloud && d.cloud.has && !d.cloud.running ? 1 : 0); }, 0);
  return pend > 1 ? `<span>${pend} 項有新版</span><button class="ubtn sm" data-selfup="*">全部更新</button>` : "";
}
/* 安全檢查：存著的資料、網頁連線、雲端硬碟、備份、SSH 各自有沒有保護好 */
/* 安全檢查：上面是自動做好的（只看），下面是可以自己開關的（SSH、封鎖、自動更新），最下面放 SSH 金鑰 */
const SECI = [["seal", "lock", "密碼和資料", "兩層加密", "還沒加密"], ["web", "net", "網頁連線", "TLS 1.3", "沒加密"],
  ["cloud", "cloud", "雲端硬碟", "整顆加密", "還沒加密"], ["backup", "archive", "每日備份", "加密", "沒開"]];
const SECO = [["sshpw", "key", "SSH 只能用金鑰登入", "關掉密碼登入"], ["sshroot", "user", "root 不能用密碼登入", "只能用金鑰"],
  ["guard", "ban", "錯太多次封鎖", "10 分鐘錯 5 次封 1 小時"], ["autoupd", "layers", "自動安裝安全更新", "不會自己重新開機"]];
const secBad = s => [...SECI, ...SECO].filter(([k]) => s.sec && s.sec[k] === false).length;
const secRow = s => !s.sec ? "" : `<button class="li" data-key="sec" data-secchk="${esc(keyOf(s))}">${IC("safe", "")}<span class="lab">安全檢查${secBad(s) ? `<small class="warn">${secBad(s)} 項要注意</small>` : ""}</span>${secBad(s) ? "" : `<span class="stb" data-v="✓">${I("check")}</span>`}${CHEV}</button>`;
function secModal(k){
  const s = LIST.find(x => keyOf(x) === k); if (!s || !s.sec) return;
  const node = s.node || "", q = node ? `?node=${encodeURIComponent(node)}` : "";
  let D = {sec: s.sec, keys: null, users: [], me: "", keyok: false, bans: 0}, user = "";
  const v = document.createElement("div"); v.className = "veil";
  const head = () => { const n = [...SECI, ...SECO].filter(([x]) => D.sec[x] === false).length; return `<h3>${n ? `${n} 項要注意` : "全部保護好了"}</h3>`; };
  const sub = (key, d) => key === "guard" && D.sec.guard && D.bans ? `封鎖中 ${D.bans} 個` : key === "sshpw" && !D.sec.sshpw && D.keys && !D.keyok ? "先放一把金鑰" : d;
  const opts = () => SECO.filter(([x]) => D.sec[x] != null).map(([key, ic, name, d]) =>
    `<label class="pkrow secrow" data-key="so:${key}">${I(ic)}<span>${name}<small>${sub(key, d)}</small></span><input type="checkbox" class="tog" data-sec="${key}" aria-label="${name}"${D.sec[key] ? " checked" : ""}></label>`).join("");
  const keys = () => D.keys == null ? `<div class="pkrow secrow">${I("key")}<span>讀取中…</span></div>`
    : D.keys.length ? D.keys.map(x => `<div class="pkrow secrow">${I("key")}<span>${esc(x.name || x.type)}<small>${esc(x.user)}・${esc(x.type)}・${esc(x.fp.slice(7, 15))}</small></span></div>`).join("")
    : `<div class="pkrow secrow">${I("key")}<span>還沒有金鑰</span></div>`;
  const users = () => D.users.length > 1 ? `<div class="hpick secu">${D.users.map(u => `<button type="button" class="fchip${u === user ? " on" : ""}" data-secu="${esc(u)}">${esc(u)}</button>`).join("")}</div>` : "";
  v.innerHTML = `<div class="dialog pkd secd">${IC("safe", "big")}<div class="sech">${head()}</div><p>${esc(s.name)}</p>
    <div class="form"><div class="pklist">${SECI.filter(([x]) => D.sec[x] != null).map(([key, ic, name, good, bad]) => { const ok = D.sec[key];
      return `<div class="pkrow secrow">${I(ic)}<span>${name}<small>${ok ? good : bad}</small></span><span class="seck ${ok ? "ok" : "warn"}">${I(ok ? "check" : "warn")}</span></div>`; }).join("")}</div>
      <div class="lbl">SSH 和更新</div><div class="pklist seco">${opts()}</div>
      <div class="lbl">SSH 金鑰<button type="button" data-secadd>${I("plus")}加金鑰</button></div><div class="pklist seckeys">${keys()}</div>
      <div class="dlck seknew" hidden><span class="secus"></span><textarea class="field pfield" rows="3" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="貼上 .pub 檔的內容"></textarea>
        <div class="dlnew"><button type="button" class="ubtn sm ghost" data-secgen>幫我做一組</button><button type="button" class="ubtn sm" data-seckey>加進去</button></div></div>
      <div class="msg"></div></div></div>`;
  $("#layer").appendChild(v);
  const msg = v.querySelector(".msg"), box = v.querySelector(".seknew");
  const paint = () => { swapHTML(v.querySelector(".sech"), head()); v.querySelector(".seco").innerHTML = opts(); v.querySelector(".seckeys").innerHTML = keys(); v.querySelector(".secus").innerHTML = users(); };
  const call = async body => {
    const r = await api("/api/sec" + q, {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify(body)});
    const x = await r.json().catch(() => ({}));
    if (r.status === 404) throw new Error("這台還沒更新到新版，先更新再試");
    if (x.sec) { D = x; s.sec = x.sec; if (!user) user = x.me || x.users[0] || ""; paint(); }
    if (!r.ok || x.ok === false) throw new Error(x.message || x.error || "失敗了，請再試一次");
    return x;
  };
  call({action:"info"}).catch(e => sayTo(msg, e.message));
  const done = () => { if (v._d) return; v._d = 1; veilBye(v); };
  v._esc = done;
  v.addEventListener("change", async e => {
    const t = e.target; if (!t.dataset.sec) return;
    const key = t.dataset.sec, on = t.checked;
    if (key === "sshpw" && on && !D.keyok) { t.checked = false; reveal(box, true); return sayTo(msg, "先放一把金鑰，不然關掉後就進不來了"); }
    if (key === "sshpw" && on && !await modal({icon:"key", cls:"warn", title:"關掉 SSH 密碼登入？", text:"之後只能用金鑰登入，已經連著的不會斷。", ok:"關掉"})) { t.checked = false; return; }
    t.disabled = true; sayTo(msg, "");
    try { await call({action: on ? "fix" : "undo", item: key}); toast(on ? "好了" : "已改回"); }
    catch (x) { t.checked = !on; sayTo(msg, x.message); }
    t.disabled = false;
  });
  v.addEventListener("click", async e => {
    if (e.target === v) return done();
    const t = e.target;
    if (t.closest("[data-secadd]")) { reveal(box, box.hidden || box._hiding); return; }
    const u = t.closest("[data-secu]"); if (u) { user = u.dataset.secu; v.querySelector(".secus").innerHTML = users(); return; }
    const b = t.closest("[data-seckey],[data-secgen]"); if (!b) return;
    const gen = b.matches("[data-secgen]"), ta = box.querySelector("textarea");
    if (!gen && !ta.value.trim()) return ta.focus();
    b.disabled = true; sayTo(msg, "");
    try {
      const x = await call(gen ? {action:"gen", user} : {action:"key", user, key: ta.value.trim()});
      if (gen && x.priv) {                          // 私密金鑰只給這一次：存成檔案
        const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([x.priv], {type:"application/octet-stream"}));
        a.download = `${s.name}-${user}.key`.replace(/[\\/:*?"<>|\s]+/g, "-"); document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 4000);
      }
      ta.value = ""; reveal(box, false);
      sayTo(msg, gen ? "金鑰已下載，只給這一次，請收好" : x.message || "加好了");
    } catch (x) { sayTo(msg, x.message); }
    b.disabled = false;
  });
}
/* 加密筆記：Joplin 用 WebDAV 同步到這台（筆記在手機上先加密，主機只存亂碼） */
function notesModal(node, name){
  const q = node ? `?node=${encodeURIComponent(node)}` : "", ck = "nt:" + (node || "");
  let D = TOOLCACHE[ck] || null, pw = "", ek = "", busy = false;
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog tdlg ntd"><div class="thead">${IC("note", "")}<div class="thead-t"><h3>加密筆記</h3><p>${esc(name)}</p></div><span class="tbadge ntbdg"></span></div>
    <div class="form"><div class="ntb">${tLoad()}</div><div class="msg"></div></div><div class="tfootbar"></div></div>`;
  const body = v.querySelector(".ntb"), msg = v.querySelector(".msg"), bdg = v.querySelector(".ntbdg"), foot = v.querySelector(".tfootbar");
  const url = () => (D.base || location.origin.replace(/^http:/, "https:")) + D.path;   // 只收 https
  const row = (k, label, val, secret = false) => `<div class="ntrow"><span class="ntk">${label}</span><code${secret ? ' class="ipb" data-ntshow role="button" tabindex="0" title="點一下顯示"' : ""}>${esc(val)}</code><button type="button" class="ubtn sm ghost copybtn" data-ntcp="${k}">${I("copy")}複製</button></div>`;
  const draw = init => {
    bdg.textContent = D.on ? "" : "未開啟";   // 開著不放膠囊（DESIGN 10-1）
    bdg.className = "tbadge ntbdg";
    const locked = !pw || !ek;
    const sw = tSwitch("note", "同步筆記", D.on ? "暫停後 Joplin 會連不上，筆記還留著" : "在手機和電腦用 Joplin 同步", "data-nttog", D.on, busy);   // 開關固定在最上面
    const h = sw + (!D.on
      ? `<div class="tcard ntonb"><ul class="ntpts"><li>${I("lock")}<span>先在你的裝置加密，主機只存亂碼</span></li><li>${I("archive")}<span>每日備份會一起備份</span></li><li>${I("devices")}<span>iPhone、安卓、Mac、Windows 都能用</span></li></ul></div>`
      : `<div class="ntstats">
          <div><b class="num">${D.files || 0}</b><small>檔案數</small></div>
          <div><b class="num">${D.files ? size(D.size) : "0 B"}</b><small>佔用空間</small></div>
          <div><b>${D.last ? ago(D.last) : "尚未"}</b><small>最近同步</small></div>
        </div>
        <div class="tcard">
          <div class="tcardh"><span>Joplin 要填的資料</span>${locked ? `<button type="button" class="linkish" data-ntshow>顯示密碼</button>` : ""}</div>
          <div class="ntlist">${row("網址", "網址", url())}${row("帳號", "帳號", D.user)}${row("密碼", "同步密碼", pw || "•".repeat(20), !pw)}${row("加密", "加密密碼", ek || "•".repeat(20), !ek)}</div>
        </div>
        <div class="tcard">
          <div class="tcardh"><span>在 Joplin App 設定</span></div>
          <ol class="ntsteps"><li><span><b>啟用加密</b>：到「加密」填入上面的「加密密碼」（先做這步）</span></li><li><span><b>設定同步</b>：到「同步」選 WebDAV，填入網址、帳號、同步密碼</span></li>${D.self_signed ? "<li><span><b>略過憑證</b>：同步進階選項勾選「忽略 TLS 憑證錯誤」</span></li>" : ""}</ol>
        </div>`);
    const fh = D.on ? `<button type="button" class="ubtn ghost warn" data-nt="new">換同步密碼</button><button type="button" class="ubtn ghost bad ntwipe" data-nt="wipe">${I("trash")}清除全部</button>` : "";
    const ft = () => putHTML(foot, fh);
    if (init) { ft(); putHTML(body, h); } else swapHTML(body, h, false, ft);
  };
  if (D) draw(true);
  mountLate(v, ck, hostOf(node).notes ? 760 : 290);
  const call = async b => {
    const r = await api("/api/notes" + q, {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify(b)});
    const x = await r.json().catch(() => ({}));
    if (r.status === 404) throw new Error("這台還沒更新到新版，先更新再試");
    if (!r.ok || x.ok === false) throw new Error(x.message || x.error || "失敗了，請再試一次");
    return x;
  };
  const run = async b => {
    if (busy) return null; busy = true; sayTo(msg, "");
    try { const x = await call(b); D = x; TOOLCACHE[ck] = {...x, pw:"", ek:""}; if (x.pw) pw = x.pw; if (x.ek) ek = x.ek; if (b.action === "off") pw = ek = ""; draw(); return x; }
    catch (e) { sayTo(msg, e.message); return null; }
    finally { busy = false; }
  };
  run({action:"info"});
  return new Promise(res => {
    const done = () => { if (v._d) return; v._d = 1; veilBye(v, res); };
    v._esc = done;
    v.addEventListener("click", async e => {
      if (e.target === v) return done();
      const t = e.target;
      if (t.closest("[data-ntshow]")) return run({action:"show"});
      const cp = t.closest("[data-ntcp]");
      if (cp) {
        const k = cp.dataset.ntcp;
        if ((k === "密碼" && !pw || k === "加密" && !ek) && !await run({action:"show"})) return;
        const txt = k === "網址" ? url() : k === "帳號" ? D.user : k === "加密" ? ek : pw;
        if (!await copyText(txt, k === "網址" || k === "帳號" ? k : k + "密碼")) { const r = document.createRange(); r.selectNodeContents(cp.parentNode.querySelector("code")); getSelection().removeAllRanges(); getSelection().addRange(r); }
        return;
      }
      const b = t.closest("[data-nt]"); if (!b) return;
      const act = b.dataset.nt;
      if (act === "new" && !await modal({icon:"key", cls:"warn", title:"換一組密碼？", text:"舊密碼會立刻失效，每台 Joplin 都要重填。", ok:"換密碼"})) return;
      if (act === "wipe" && !await modal({icon:"trash", cls:"bad", title:"清除所有筆記？", text:"主機上的筆記全部刪掉、密碼都換新，救不回來；手機上的不動。", ok:"清除"})) return;
      const x = await run({action: act});
      if (x) toast(x.message || "好了");
    });
    v.addEventListener("change", async e => {   // 同步筆記的開關：關掉要確認（橘色，DESIGN 10-1）
      const t = e.target; if (!t.matches("[data-nttog]")) return;
      if (!t.checked && !await modal({icon:"note", cls:"warn", title:"暫停加密筆記？", text:"Joplin 會連不上，筆記還留在主機上。", ok:"暫停"})) { t.checked = true; return; }
      const x = await run({action: t.checked ? "on" : "off"});
      if (!x) { t.checked = !t.checked; return; }
      if (!t.checked) toast(x.message || "暫停了");
    });
  });
}
/* 相簿分享：雲端硬碟選一個資料夾，做成照片牆連結給朋友（誰能看、下載、浮水印、挑照片都能改，隨時收回） */
const ALMT = [[86400, "1 天"], [604800, "7 天"], [2592000, "30 天"], [0, "不限"]];
const ALMD = [[1, "1 台"], [3, "3 台"], [0, "不限"]];
const ALMDL = [[0, "不給"], [1, "壓縮圖"], [2, "原圖"]];
const ALMUP = [[0, "不開放"], [1, "要我確認"], [2, "直接放上去"]];
const ALMUQ = [[1, "1 GB"], [5, "5 GB"], [20, "20 GB"]];
const almGB = n => n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${Math.max(n ? 1 : 0, Math.round(n / 1e6))} MB`;
const almLeft = a => !a.exp ? "不會過期" : (s => s <= 0 ? "已過期" : s > 172800 ? `${Math.round(s / 86400)} 天後失效` : s > 3600 ? `${Math.round(s / 3600)} 小時後失效` : "快失效了")(a.exp - Date.now() / 1000);
const almAgo = t => { const s = Date.now() / 1000 - t; return s < 120 ? "剛剛" : s < 3600 ? `${Math.round(s / 60)} 分鐘前` : s < 86400 ? `${Math.round(s / 3600)} 小時前` : `${Math.round(s / 86400)} 天前`; };
function albumModal(node, name){
  const q = node ? `?node=${encodeURIComponent(node)}` : "", ck = "alm:" + (node || "");
  let D = TOOLCACHE[ck] || null, view = "list", cur = null, dir = "", F = null, busy = false, PK = null, DV = null, TK = null, tab = "basic";
  const defaults = {secs:86400, private:true, loc:false, dl:0, dev:0, talk:true, shy:true, snap:true, up:0, uq:1, pv0:{dl:2, loc:true, shy:true, snap:false}};
  const ALMPV = {dl:0, loc:false, shy:true, snap:true};     // 私人分享改成最強的這幾項（跟主機 ALB_PV 一樣）
  const o = {...defaults};
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog tdlg wide almd"><div class="thead almhead">${IC("album", "")}<div class="thead-t"><h3>相簿分享</h3><p>${esc(name)}</p></div></div>
    <div class="form"><div class="almb">${tLoad()}</div><div class="msg"></div></div></div>`;
  const head = v.querySelector(".almhead"), body = v.querySelector(".almb"), msg = v.querySelector(".msg");
  const base = () => (D && D.base) || location.origin;
  const link = a => `${base()}/a/${a.code}`;
  const qurl = s => typeof s === "string" && /^[A-Za-z0-9+/=]+$/.test(s) ? `data:image/${s.startsWith("UklGR") ? "webp" : "jpeg"};base64,${s}` : "";
  const thumbUrl = (srcObj, id, ver) => node
    ? `/api/album-thumb?node=${encodeURIComponent(node)}&code=${encodeURIComponent(srcObj.code)}&i=${encodeURIComponent(id)}&v=${encodeURIComponent(ver ?? "")}&own=${encodeURIComponent(srcObj.own || "")}`
    : `${srcObj.base || base()}/a/${encodeURIComponent(srcObj.code)}/i/${encodeURIComponent(id)}/s?v=${encodeURIComponent(ver ?? "")}&own=${encodeURIComponent(srcObj.own || "")}`;
  const call = async b => {
    const r = await api("/api/album" + q, {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify(b)});
    const x = await r.json().catch(() => ({}));
    if (r.status === 404) throw new Error("這台還沒更新到新版，先更新再試");
    if (!r.ok || x.ok === false) throw new Error(x.message || x.error || "失敗了，請再試一次");
    return x;
  };
  const run = async b => {
    if (busy) return null; busy = true; sayTo(msg, "");
    try { const x = await call(b); if (x.list) { D = x; TOOLCACHE[ck] = x; } return x; }
    catch (e) { sayTo(msg, e.message); return null; }
    finally { busy = false; }
  };
  const tg = (k, on, l, ic) => `<label class="almrw">${I(ic)}<span>${l}</span><input type="checkbox" class="tog" data-almo="${k}" aria-label="${l}"${on ? " checked" : ""}></label>`;
  const sg = (k, list, val) => `<div class="seg" data-slide data-alms="${k}">${list.map(([s, l]) => `<button type="button" class="${val === s ? "on" : ""}" data-v="${s}">${l}</button>`).join("")}</div>`;
  const srow = (ic, l, k, list, val, side = "", extra = "") => `<div class="almrw col"${extra}><div class="almrh">${I(ic)}<span>${l}</span><small class="alms" data-side="${k}">${side}</small></div>${sg(k, list, val)}</div>`;
  const cover = a => a.cv ? `<img alt="" src="${esc(a.cv)}">` : `<i class="almph">${I("album")}</i>`;
  /* 私人分享的密碼：主機產生，霧化、點一下顯示（跟備份的解開密碼同一個樣子） */
  const pwBox = a => `<div class="almrw col"><div class="almrh">${I("lock")}<span>存取密碼</span><small class="alms">主機產生</small></div>
          ${a.pwt ? `<div class="codebox bkkeybox"><code class="bkkey" data-almpwv tabindex="0" role="button" title="點一下顯示">${esc(a.pwt)}</code><button type="button" class="ubtn sm ghost copybtn" data-alm="pwcp">${I("copy")}複製</button></div>`
            : `<small class="alms">這本是舊的，看不到密碼；換一組就看得到</small>`}
          <div class="almin end">${a.pwt ? `<button type="button" class="ubtn sm ghost" data-alm="pwboth">網址和密碼一起複製</button>` : ""}<button type="button" class="ubtn sm" data-alm="pwnew">換一組</button></div></div>`;
  const chipsHTML = a => `${a.pw ? `<span>${I("lock")}有密碼</span>` : ""}${a.dev ? `<span>${I("devices")}限 ${a.dev} 台</span>` : ""}${a.wm ? `<span>${I("edit")}浮水印</span>` : ""}<span>${I("dl")}${["不可下載", "壓縮圖", "原圖"][a.dl]}</span>`;
  const meta = a => `${[a.n - (a.nv || 0) ? `${a.n - (a.nv || 0)} 張` : "", a.nv ? `${a.nv} 段影片` : ""].filter(Boolean).join("・")}${a.all > a.n ? `（共 ${a.all}）` : ""}・${a.pp ? `處理中 ${a.pp[0]}／${a.pp[1]}` : a.vp ? `影片處理中 ${a.vp[0]}／${a.vp[1]}` : almLeft(a)}`;   // 主機還在做：先顯示做到哪
  const dlSide = (d, loc) => ["朋友只能看", "可下載壓縮版", loc ? "跟雲端硬碟裡一樣" : "關閉定位時只提供壓縮版"][d];
  const upSide = u => ["", "你確認了才出現", "朋友放了馬上出現"][u] || "";
  const curA = () => D && D.list.find(x => x.id === cur);
  const paintHead = () => {
    const a = curA();
    if (view === "list") {
      const n = D && D.list ? D.list.length : 0;
      const pend = D && D.list ? D.list.reduce((t, a) => t + (a.npend || 0), 0) : 0;   // 右邊膠囊只放要你處理的（DESIGN 10-1）；新增相簿在最下面
      const nreq = D && D.list ? D.list.reduce((t, a) => t + (a.nreq || 0), 0) : 0;
      head.innerHTML = `${IC("album", "")}<div class="thead-t"><h3>相簿分享</h3><p>${esc(name)}${D ? `・${n ? `${n} 本分享中` : "還沒分享"}` : ""}</p></div>${pend || nreq ? tBadge([pend ? `${pend} 張待確認` : "", nreq ? `${nreq} 台等放行` : ""].filter(Boolean).join("・"), "act") : ""}`;
      return;
    }
    const cfg = {
      pick: ["list", "選擇資料夾", "步驟 1／2・從雲端硬碟挑選"],
      opts: ["pick", "建立相簿設定", "步驟 2／2・設定誰能看與權限"],
      one: ["list", a ? a.name : "相簿設定", a ? meta(a) : name],
      photos: ["back", "挑照片", a ? a.name : ""],
      pend: ["back", "朋友放的照片", a ? a.name : ""],
      devs: ["back", "看過的裝置", a ? a.name : ""],
      talk: ["back", "留言與愛心", a ? a.name : ""],
    }[view] || ["list", "相簿分享", name];
    head.innerHTML = `<button type="button" class="iconbtn almback" data-alm="${cfg[0]}" title="返回">${I("back")}</button><div class="thead-t"><h3>${esc(cfg[1])}</h3><p>${esc(cfg[2])}</p></div>`;
  };
  const oneTabBody = (a, k) => k === "basic"
    ? `<div class="almsec"><h4>名稱與介紹</h4>
        <div class="almrw col"><div class="almrh">${I("edit")}<span>相簿名稱</span></div><input class="field" data-almk="name" maxlength="20" value="${esc(a.name)}"></div>
        <div class="almrw col"><div class="almrh">${I("quote")}<span>封面介紹</span><small class="alms">選填・最多 80 字</small></div><textarea class="field" data-almk="intro" rows="2" maxlength="80" placeholder="寫幾句話，放在封面下面">${esc(a.intro || "")}</textarea>
          <div class="almin end"><button type="button" class="ubtn sm" data-alm="meta">儲存文字</button></div></div></div>
      <div class="almsec"><h4>誰能看</h4>${tg("private", a.private, "私人分享", "prv")}${srow("clock", "能看多久", "secs", ALMT, -1, almLeft(a))}${srow("devices", "幾台裝置", "dev", ALMD, a.dev, a.dev ? `${a.ndev} 台在看` : "不限")}
        ${a.private ? pwBox(a) : `<div class="almrw col"><div class="almrh">${I("lock")}<span>存取密碼</span><small class="alms">${a.pw ? "已設定" : "沒有"}</small></div>
          <div class="almin"><input class="field" data-almk="pw" type="password" maxlength="64" autocomplete="new-password" placeholder="${a.pw ? "輸入新密碼更換" : "不設密碼"}"><button type="button" class="ubtn sm" data-alm="pw">${a.pw ? "更換" : "設定"}</button>${a.pw ? `<button type="button" class="ubtn sm ghost" data-alm="nopw">拿掉</button>` : ""}</div></div>`}</div>`
    : `<div class="almsec"><h4>下載與協作</h4>${srow("dl", "允許下載", "dl", a.private ? ALMDL.slice(0, 2) : ALMDL, a.dl, dlSide(a.dl, a.loc))}${srow("upl", "朋友放照片", "up", ALMUP, a.up || 0, upSide(a.up || 0))}${srow("disk", "朋友最多放", "uq", ALMUQ, a.uq || 1, `已放 ${almGB(a.uused || 0)}`, a.up ? ' data-almuq' : ' data-almuq hidden')}${tg("talk", a.talk, "朋友可以按愛心、留言", "chat")}</div>
      <div class="almsec"><h4>隱私與呈現</h4>${tg("loc", a.loc, "顯示拍攝地點和地圖", "mpin")}${tg("shy", a.shy !== false, "離開畫面、截圖時照片變糊", "shield")}${tg("snap", a.snap, "按截圖鍵就鎖住那台裝置", "phlk")}
        <div class="almrw">${I("music")}<span>幻燈片配樂</span><small class="alms">${a.mu ? esc(a.mu) : "放一首歌進資料夾就有"}</small></div>
        <div class="almrw col"><div class="almrh">${I("edit")}<span>浮水印</span><small class="alms">${a.wm ? (a.wmok ? "印在照片上" : "只蓋在畫面上") : "沒有"}</small></div>
          <div class="almin"><input class="field" data-almk="wm" maxlength="24" value="${esc(a.wm)}" placeholder="例如 © 你的名字"><button type="button" class="ubtn sm" data-alm="wm">${a.wm ? "更換" : "加上"}</button>${a.wm ? `<button type="button" class="ubtn sm ghost" data-alm="nowm">拿掉</button>` : ""}</div></div></div>`;
  const mobShare = () => typeof navigator.share === "function" && matchMedia("(pointer:coarse)").matches;
  const pane = {
    list: () => { const ms = mobShare(), lbl = ms ? "分享連結" : "複製連結", ic = I(ms ? "share" : "copy"); return D.list.length
      ? `<div class="almgrid">${D.list.map(a => `<div class="almcard" data-almid="${esc(a.id)}" role="button" tabindex="0"><span class="almcv">${cover(a)}</span>
          <button type="button" class="almcpy" data-almcp="${esc(a.id)}" title="${lbl}" aria-label="${lbl}">${ic}</button>
          <span class="almcap"><b>${esc(a.name)}</b><small>${meta(a)}</small></span>${a.pw || a.dev || a.npend || a.nreq ? `<span class="almbdg${a.npend || a.nreq ? " pend" : ""}">${a.npend ? `${I("upl")}<em>${a.npend}</em>` : ""}${a.nreq ? `${I("bell")}<em>${a.nreq}</em>` : ""}${a.pw ? I("lock") : ""}${a.dev ? `<em>${a.ndev}／${a.dev}</em>` : ""}</span>` : ""}</div>`).join("")}</div>`
      : tNone("還沒有分享的相簿；選一個雲端硬碟的資料夾就能分享"); },
    pick: () => `<div class="almcrumb"><button type="button" data-almdir="">雲端硬碟</button>${dir ? dir.split("/").map((p, i, a) => `<span>/</span><button type="button" data-almdir="${esc(a.slice(0, i + 1).join("/"))}">${esc(p)}</button>`).join("") : ""}</div>
      <div class="pklist almdirs">${F.subs.length ? F.subs.map(x => `<button type="button" class="pkrow" data-almdir="${esc((dir ? dir + "/" : "") + x.name)}">${I("folder")}<span><b>${esc(x.name)}</b><small>${x.n ? `${x.n} 張照片` : "沒有照片"}</small></span>${CHEV}</button>`).join("")
        : `<div class="pkrow"><span><small>沒有其他子資料夾</small></span></div>`}</div>
      <div class="tfootbar"><button type="button" class="ubtn" data-alm="use"${F.n ? "" : " disabled"}>${F.n ? `用這個資料夾（${F.n} 張）` : "這個資料夾裡沒有照片"}</button></div>`,
    opts: () => `<div class="almsec"><h4>相簿資訊</h4><div class="almrw col"><div class="almrh">${I("edit")}<span>相簿名稱</span></div><input class="field" data-almk="name" maxlength="20" value="${esc(dir.split("/").pop() || "相簿")}"></div></div>
      <div class="almsec"><h4>誰能看</h4>${tg("private", o.private, "私人分享", "prv")}${srow("clock", "能看多久", "secs", ALMT, o.secs)}${srow("devices", "幾台裝置", "dev", ALMD, o.dev)}
        <div class="almrw col" data-almpwrow><div class="almrh">${I("lock")}<span>存取密碼</span>${o.private ? `<small class="alms">建立後主機產生 16 位</small>` : ""}</div><input class="field" data-almk="pw" type="password" maxlength="64" autocomplete="new-password" placeholder="留空表示不設密碼"${o.private ? " hidden" : ""}></div></div>
      <div class="almsec"><h4>能做什麼</h4>${srow("dl", "允許下載", "dl", o.private ? ALMDL.slice(0, 2) : ALMDL, o.dl, dlSide(o.dl, o.loc))}${srow("upl", "朋友放照片", "up", ALMUP, o.up, upSide(o.up))}${srow("disk", "朋友最多放", "uq", ALMUQ, o.uq, "一個人最多四分之一", o.up ? ' data-almuq' : ' data-almuq hidden')}${tg("loc", o.loc, "顯示拍攝地點和地圖", "mpin")}${tg("talk", o.talk, "朋友可以按愛心、留言", "chat")}${tg("shy", o.shy, "離開畫面、截圖時照片變糊", "shield")}${tg("snap", o.snap, "按截圖鍵就鎖住那台裝置", "phlk")}</div>
      <div class="tfootbar"><button type="button" class="ubtn" data-alm="make">建立分享連結</button></div>`,
    one: () => { const a = curA(); if (!a) return pane.list();
      const ms = mobShare();
      return `<div class="almhero2"><span class="almcv">${cover(a)}</span><div class="almhinfo">
          <div class="codebox almurl"><code data-alm="cp" title="點一下複製連結">${esc(link(a))}</code><button type="button" class="ubtn sm ghost copybtn" data-alm="copy">${I(ms ? "share" : "copy")}${ms ? "分享" : "複製"}</button></div>
          <div class="almchips">${chipsHTML(a)}</div>
        </div></div>
      ${a.nreq ? `<button type="button" class="almnew hot" data-alm="devs">${I("devices")}<span>想看的裝置</span><small>${a.nreq} 台等你放行</small>${CHEV}</button>` : ""}
      ${a.nup ? `<button type="button" class="almnew${a.npend ? " hot" : ""}" data-alm="pend">${I("upl")}<span>朋友放的照片</span><small>${a.npend ? `${a.npend} 個等你確認` : `共 ${a.nup} 個`}</small>${CHEV}</button>` : ""}
      <div class="almacts"><a href="${esc(link(a))}" target="_blank" rel="noopener noreferrer">${EXT}<span>打開看看</span><small>預覽相簿</small></a>
        <button type="button" data-alm="photos">${I("album")}<span>挑照片</span><small class="num">${a.n}／${a.all - (a.npend || 0)}</small></button>
        <button type="button" data-alm="devs">${I("devices")}<span>看過的裝置</span><small class="num">${a.nlock ? `${I("lock")}${a.nlock}・` : ""}${a.ndev}${a.dev ? `／${a.dev}` : ""}</small></button>
        <button type="button" data-alm="talk">${I("chat")}<span>留言</span><small class="num">${a.ncm}${a.nlk ? `・♥ ${a.nlk}` : ""}</small></button></div>
      <button type="button" class="almnew" data-alm="demo">${I("play")}<span>範例預覽</span><small>假資料、功能全開</small>${CHEV}</button>
      <div class="seg almtab" data-slide><button type="button" class="${tab === "basic" ? "on" : ""}" data-almtab="basic">基本與權限</button><button type="button" class="${tab === "more" ? "on" : ""}" data-almtab="more">互動與保護</button></div>
      <div class="almtbody swgrid">
        <div class="swpane${tab === "basic" ? "" : " off"}" data-sw="basic"${tab === "basic" ? "" : ' aria-hidden="true"'}>${oneTabBody(a, "basic")}</div>
        <div class="swpane${tab === "more" ? "" : " off"}" data-sw="more"${tab === "more" ? "" : ' aria-hidden="true"'}>${oneTabBody(a, "more")}</div>
      </div>
      <div class="tfootbar almfoot"><button type="button" class="ubtn sm ghost bad ntwipe" data-alm="del">${I("trash")}收回分享連結</button></div>`; },
    photos: () => { const n = PK.photos.filter(p => !p.hid).length;
      if (!PK.photos.length) return tNone("資料夾裡沒有照片；放進雲端硬碟的資料夾就會出現");
      return `<div class="almpkh"><b>已選 <span class="num">${n}</span>／${PK.photos.length} 張</b><button type="button" class="ubtn sm ghost" data-alm="pkall">${n === PK.photos.length ? "取消全選" : "全選"}</button></div>
      <div class="almpk">${PK.photos.map(p => `<button type="button" class="${p.hid ? "off" : ""}" data-almp="${esc(p.i)}" aria-pressed="${!p.hid}">${qurl(p.q) ? `<img class="lq" alt="" src="${qurl(p.q)}">` : ""}<img alt="" loading="lazy" src="${esc(thumbUrl(PK, p.i, p.v))}"><i>${I("ok")}</i>${p.vd ? `<em class="num">${Math.floor(p.vd / 60)}:${String(Math.round(p.vd % 60)).padStart(2, "0")}</em>` : ""}</button>`).join("")}</div>
      <div class="tfootbar"><button type="button" class="ubtn" data-alm="pksave"${n ? "" : " disabled"}>${n ? "儲存挑選結果" : "至少留一張"}</button></div>`; },
    devs: () => { const R = DV.reqs || [], B = DV.bans || [], L = DV.devs,
        row = (d, sub, btns, short) => { const i2 = short ? [(d.i || {}).os, (d.i || {}).br].filter(Boolean).join("・") : almDv(d)[1];   // 請求那列有兩個按鈕：只寫系統・瀏覽器
          return `<div class="pkrow almdv">${almIcon(d)}<span><b>${esc(almDv(d)[0])}</b>${i2 ? `<small>${esc(i2)}</small>` : ""}<small>${sub}</small></span>${btns}</div>`; };
      if (!R.length && !L.length && !B.length) return tNone("還沒有人打開；朋友打開連結後會列在這裡");
      return `${R.length ? `<div class="almpkh"><b>${R.length} 台等你放行</b></div>
      <div class="pklist">${R.map(d => row(d, `${almAgo(d.t)}請求`, `<button type="button" class="ubtn sm ghost" data-almdeny="${esc(d.h)}">不要</button><button type="button" class="ubtn sm" data-almallow="${esc(d.h)}">放行</button>`, 1)).join("")}</div>` : ""}
      ${L.length || DV.dev ? `<div class="almpkh"><b>${DV.dev ? `限 ${DV.dev} 台・已用 ${L.length} 台${L.length > DV.dev ? `（多放行 ${L.length - DV.dev} 台）` : ""}` : `${L.length} 台裝置看過`}</b></div>` : ""}
      ${L.length ? `<div class="pklist">${L.map(d => row(d, d.lk ? `${almAgo(d.lk)}按了截圖，鎖住了` : d.t ? `${almAgo(d.t)}・看了 ${d.c} 次${d.ok ? "・你放行的" : ""}` : "你放行的・還沒打開",
        `${d.lk ? `<button type="button" class="ubtn sm" data-almunlk="${esc(d.h)}">解除</button>` : ""}<button type="button" class="ubtn sm ghost bad" data-almkick="${esc(d.h)}">踢掉</button>`)).join("")}</div>` : ""}
      ${B.length ? `<div class="almpkh"><b>踢掉的 ${B.length} 台</b></div>
      <div class="pklist">${B.map(d => row(d, d.t ? `${almAgo(d.t)}踢掉` : "踢掉了", `<button type="button" class="ubtn sm ghost" data-almunban="${esc(d.h)}">恢復</button>`)).join("")}</div>` : ""}`; }
  };
  const pkImg = p => `${qurl(p.q) ? `<img class="lq" alt="" src="${qurl(p.q)}">` : ""}<img alt="" loading="lazy" src="${esc(thumbUrl(PK, p.i, p.v))}"><i>${I("ok")}</i>`;
  pane.pend = () => { const L = PK.pend, n = L.filter(p => p.sel).length, np = L.filter(p => p.sel && p.pend).length, who = [...new Set(L.map(p => p.u))];
    return `<div class="almpkh"><b>已選 <span class="num">${n}</span>／${L.length}</b><button type="button" class="ubtn sm ghost" data-alm="pdall">${n === L.length ? "取消全選" : "全選"}</button></div>
      <div class="almups">${who.map(w => { const G = L.filter(p => p.u === w), k = G.filter(p => p.sel).length;
        return `<div class="almwho"><div class="almpkh"><b>${esc(w)}<small class="num">${G.length}</small></b><button type="button" class="ubtn sm ghost" data-almw="${esc(w)}">${k === G.length ? "不選" : "選這個人全部"}</button></div>
        <div class="almpk">${G.map(p => `<button type="button" class="${p.sel ? "" : "off"}" data-almq="${p.i}" aria-pressed="${!!p.sel}">${pkImg(p)}${p.pend ? `<em class="ub">等你確認</em>` : ""}</button>`).join("")}</div></div>`; }).join("")}</div>
      <div class="tfootbar almq"><button type="button" class="ubtn sm ghost bad ntwipe" data-alm="noup"${n ? "" : " disabled"}>${I("trash")}刪掉</button>${L.some(p => p.pend) ? `<button type="button" class="ubtn" data-alm="okup"${np ? "" : " disabled"}>放上去</button>` : ""}</div>`; };
  pane.talk = () => { const im = (i, ver) => esc(thumbUrl(TK, i, ver));
    return `${TK.likes.length ? `<div class="almpkh"><b>最多愛心</b></div><div class="almlk">${TK.likes.map(l => `<span><img alt="" loading="lazy" src="${im(l.i, l.v)}"><em class="num">${I("heart")}${l.n}</em></span>`).join("")}</div>` : ""}
      <div class="almpkh"><b>${TK.c.length ? `${TK.c.length} 則留言` : "還沒有人留言"}</b></div>
      ${TK.c.length ? `<div class="pklist almtk">${TK.c.map(c => `<div class="pkrow">${c.gb ? `<span class="almgb">${I("chat")}</span>` : `<img alt="" loading="lazy" src="${im(c.i, c.v)}">`}<span><b>${esc(c.n)}<small>${almAgo(c.t)}</small></b><small>${esc(c.s)}</small></span><button type="button" class="ubtn sm ghost bad" data-almtk="${esc(c.i)}|${esc(c.id)}" aria-label="刪掉">${I("trash")}</button></div>`).join("")}</div>`
        : tNone("還沒有人留言")}`; };
  /* 視窗裡的每一層記一筆瀏覽紀錄（nav.js 的 histMark）：手機返回鍵、Esc、← 都只退一層，到最上層才關視窗（DESIGN 10-1） */
  const DEPTH = {list:0, pick:1, one:1, opts:2, photos:2, pend:2, devs:2, talk:2}, MK = [];
  const upLevel = () => { const b = head.querySelector(".almback"); if (b) b.click(); };
  const levelSync = () => {
    const d = v._d ? 0 : DEPTH[view] || 0;
    while (MK.length > d) histDrop(MK.pop());
    while (MK.length < d) { const m = {}; MK.push(m); histMark(m, () => { const i = MK.indexOf(m); if (i >= 0) MK.splice(i); if (!v._d) upLevel(); }); }
  };
  let lastView = view;
  const listFoot = () => D && D.cloud ? `<div class="tfootbar"><button type="button" class="ubtn" data-alm="new">${I("plus")}新增相簿</button></div>` : "";
  const draw = init => { if (view === "one" && !curA()) view = "list"; paintHead(); const h = pane[view]() + (view === "list" ? listFoot() : ""), diffView = view !== lastView; lastView = view; if (init) putHTML(body, h); else swapHTML(body, h, diffView); levelSync(); };
  const share = async a => {
    const url = link(a);
    if (mobShare()) {
      const data = {title:a.name || "相簿分享", url};
      if (!navigator.canShare || navigator.canShare(data)) {
        try { await navigator.share(data); return; }
        catch (e) { if (e && e.name === "AbortError") return; }
      }
    }
    await copyText(url, "連結");
  };
  const goDir = async d => { const x = await run({action:"folders", dir:d}); if (x) { F = x; dir = x.dir; view = "pick"; draw(); } };
  const side = (k, t) => { const s = v.querySelector(`[data-side="${k}"]`); if (s) s.textContent = t; };
  if (D && D.cloud) draw(true);
  { const n = hostOf(node).albums || 0, c = innerWidth < 600 ? 2 : 3; mountLate(v, ck, n ? 170 + (c < 3 ? 202 : 248) * Math.ceil(n / c) : 200); }   // 一排手機兩本、寬螢幕三本
  const pgLoop = () => setTimeout(async () => {             // 清單上有相簿還在處理：8 秒看一次，只換那一行字（不重畫）
    if (v._d) return;
    if (view === "list" && !busy && D && D.list && D.list.some(a => a.pp || a.vp)) {
      const x = await call({action:"list"}).catch(() => null);
      if (x && x.list && !v._d && view === "list") {
        D = x; TOOLCACHE[ck] = x;
        const cards = [...body.querySelectorAll("[data-almid]")];
        if (cards.length !== D.list.length || cards.some((c, k) => c.dataset.almid !== D.list[k].id)) draw();
        else D.list.forEach((a, k) => { const sm = cards[k].querySelector(".almcap small"); if (sm && sm.textContent !== meta(a)) sm.textContent = meta(a); });
      }
    }
    pgLoop();
  }, 8000);
  pgLoop();
  call({action:"list"}).then(x => {
    if (!x || v._d) return;
    if (x.list) { D = x; TOOLCACHE[ck] = x; }
    if (!x.cloud) { paintHead(); swapHTML(body, tNone("這台沒有雲端硬碟")); return; }
    if (view === "list") draw();
  }).catch(e => { if (!v._d && !D) sayTo(msg, e.message); });
  return new Promise(res => {
    const done = () => { if (v._d) return; v._d = 1; levelSync(); veilBye(v, res); };
    v._esc = () => MK.length ? upLevel() : done();   // Esc、返回鍵：先退一層
    v.addEventListener("click", e => { if (e.target.closest(".dx")) { e.stopImmediatePropagation(); done(); } }, true);   // 右上的 × 是整個關掉
    v.addEventListener("keydown", e => {
      if ((e.key === "Enter" || e.key === " ") && e.target.matches("[data-almid]")) {
        e.preventDefault(); cur = e.target.dataset.almid; view = "one"; tab = "basic"; draw();
      }
    });
    v.addEventListener("change", async e => {
      const t = e.target.closest("[data-almo]"); if (!t) return;
      const k = t.dataset.almo;
      if (view === "opts") {
        o[k] = t.checked;
        if (k === "loc") side("dl", dlSide(o.dl, o.loc));
        if (k === "private") {                       // 打開：記下原本的、改成最強；關掉：被改掉的改回去（打開期間自己改過的照留）
          if (o.private) { o.pv0 = {dl:o.dl, loc:o.loc, shy:o.shy, snap:o.snap}; Object.assign(o, ALMPV); }
          else { for (const [kk, f] of Object.entries(ALMPV)) if (o.pv0 && o[kk] === f) o[kk] = o.pv0[kk]; o.pv0 = null; }
          for (const kk of ["loc", "shy", "snap"]) { const c = v.querySelector(`[data-almo="${kk}"]`); if (c) c.checked = o[kk]; }
          const pr = v.querySelector("[data-almpwrow]"), pw = pr.querySelector("input"), hs = pr.querySelector(".almrh");
          pw.hidden = o.private; if (o.private) pw.value = "";
          hs.querySelector(".alms")?.remove(); if (o.private) hs.insertAdjacentHTML("beforeend", `<small class="alms">建立後主機產生 16 位</small>`);
          const seg = v.querySelector('[data-alms="dl"]');
          seg.outerHTML = sg("dl", o.private ? ALMDL.slice(0, 2) : ALMDL, o.dl);
          side("dl", dlSide(o.dl, o.loc));
        }
        return;
      }
      const edit = {action:"edit", id:cur, [k]:t.checked};
      if (k === "private" && t.checked && !D.private_supported) { t.checked = false; return sayTo(msg, "請先更新這台主機，才能開啟私人分享"); }
      const x = await run(edit);
      if (!x) t.checked = !t.checked;
      else {
        if (k === "private") { toast(t.checked ? "已開啟私人分享，密碼在下面" : "已關閉私人分享，設定改回原本的"); return draw(); }
        if (k === "loc") side("dl", dlSide(curA().dl, t.checked));
        toast({talk:["朋友可以按愛心、留言", "關掉了，之前的留言還留著"], loc:["朋友看得到地點", "地點藏起來了，下載只提供壓縮版"],
          shy:["離開畫面、截圖時照片會變糊", "照片不會變糊了"], snap:["按截圖鍵就鎖住那台裝置", "按截圖鍵不會鎖住了"]}[k]?.[t.checked ? 0 : 1] || "改好了");
      }
    });
    v.addEventListener("click", async e => {
      if (e.target === v) return done();
      const t = e.target;
      const tb = t.closest("[data-almtab]");
      if (tb) {
        if (tb.dataset.almtab === tab) return;
        const sd = tb.dataset.almtab === "more" ? 1 : -1;
        tab = tb.dataset.almtab;
        slideSel(() => v.querySelectorAll("[data-almtab]").forEach(x => x.classList.toggle("on", x === tb)));
        slidePane(v.querySelector(".almtbody"), tab, sd);
        return;
      }
      const sb = t.closest("[data-alms] button");
      if (sb) {
        if (busy) return;
        const k = sb.parentNode.dataset.alms, val = +sb.dataset.v;
        if (k !== "secs" && sb.classList.contains("on")) return;
        const prev = sb.parentNode.querySelector("button.on"), prevSide = (v.querySelector(`[data-side="${k}"]`) || {}).textContent || "";
        const uq = k === "up" ? v.querySelector("[data-almuq]") : null, prevUq = uq ? !uq.hidden : false;
        slideSel(() => sb.parentNode.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === sb)));
        if (k === "dl") side("dl", dlSide(val, view === "opts" ? o.loc : curA().loc));
        if (k === "up") { side("up", upSide(val)); if (uq) reveal(uq, val > 0); }
        if (view === "opts") { o[k] = val; return; }
        const x = await run({action:"edit", id:cur, [k]:val});
        if (!x) {
          slideSel(() => sb.parentNode.querySelectorAll("button").forEach(b0 => b0.classList.toggle("on", b0 === prev)));
          if (k === "dl" || k === "up") side(k, prevSide);
          if (uq) reveal(uq, prevUq);
          return;
        }
        const a = curA();
        if (k === "secs") { toast(val ? `從現在起 ${sb.textContent}` : "不會過期了"); if (a) { side("secs", almLeft(a)); const sp = head.querySelector(".thead-t p"); if (sp) txt(sp, meta(a)); } }
        if (k === "dev") { toast(val ? `只給 ${val} 台裝置看` : "幾台裝置都能看"); if (a) { side("dev", val ? `${a.ndev} 台在看` : "不限"); const ch = v.querySelector(".almchips"); if (ch) ch.innerHTML = chipsHTML(a); } }
        if (k === "dl") { toast(["朋友不能下載了", "只能下載壓縮圖", "可以下載原圖"][val]); if (a) { const ch = v.querySelector(".almchips"); if (ch) ch.innerHTML = chipsHTML(a); } }
        if (k === "up") { toast(["朋友不能放照片了", "朋友放的要你確認", "朋友放的馬上出現"][val]); if (a && val === 2 && a.npend) { const nw = v.querySelector(".almnew"); if (nw) { nw.classList.remove("hot"); const sm = nw.querySelector("small"); if (sm) txt(sm, `共 ${a.nup} 個`); } } }
        if (k === "uq") toast(`朋友最多放 ${val} GB`);
        return;
      }
      const cpy = t.closest("[data-almcp]");
      if (cpy) { const a = D && D.list.find(x => x.id === cpy.dataset.almcp); if (a) share(a); return; }
      const row = t.closest("[data-almid]");
      if (row) { cur = row.dataset.almid; view = "one"; tab = "basic"; return draw(); }
      const dd = t.closest("[data-almdir]");
      if (dd) return goDir(dd.dataset.almdir);
      const pp = t.closest("[data-almp]");
      if (pp) { const p = PK.photos.find(x => x.i === pp.dataset.almp); p.hid = !p.hid; pp.classList.toggle("off", p.hid); pp.setAttribute("aria-pressed", String(!p.hid));
        const n = PK.photos.filter(x => !x.hid).length, h = v.querySelector(".almpkh .num"); if (h) h.textContent = n;
        const sv = v.querySelector('[data-alm="pksave"]'); if (sv) { sv.disabled = !n; sv.textContent = n ? "儲存挑選結果" : "至少留一張"; }
        const al = v.querySelector('[data-alm="pkall"]'); if (al) al.textContent = n === PK.photos.length ? "取消全選" : "全選";
        return; }
      const pq = t.closest("[data-almq]");
      if (pq) { const p = PK.pend.find(x => x.i === pq.dataset.almq); p.sel = !p.sel; pq.classList.toggle("off", !p.sel); pq.setAttribute("aria-pressed", String(p.sel));
        return almPendSync(); }
      const pw = t.closest("[data-almw]");
      if (pw) { const G = PK.pend.filter(x => x.u === pw.dataset.almw), all = G.every(x => x.sel);
        G.forEach(x => { x.sel = !all; const b = v.querySelector(`[data-almq="${x.i}"]`); if (b) { b.classList.toggle("off", !x.sel); b.setAttribute("aria-pressed", String(x.sel)); } });
        return almPendSync(); }
      function almPendSync(){
        const L = PK.pend, n = L.filter(x => x.sel).length, h = v.querySelector(".almpkh .num"); if (h) h.textContent = n;
        const ok = v.querySelector('[data-alm="okup"]'); if (ok) ok.disabled = !L.some(x => x.sel && x.pend);
        const no = v.querySelector('[data-alm="noup"]'); if (no) no.disabled = !n;
        const al = v.querySelector('[data-alm="pdall"]'); if (al) al.textContent = n === L.length ? "取消全選" : "全選";
        v.querySelectorAll("[data-almw]").forEach(b => { const G = L.filter(x => x.u === b.dataset.almw); b.textContent = G.every(x => x.sel) ? "不選" : "選這個人全部"; });
      }
      const tk = t.closest("[data-almtk]");
      if (tk) {
        if (!await modal({icon:"trash", cls:"bad", title:"刪掉這則留言？", text:"朋友那邊也會看不到。", ok:"刪掉"})) return;
        const [i, cid] = tk.dataset.almtk.split("|"), x = await run({action:"talkdel", id:cur, i, cid});
        if (x) { TK = x; draw(); toast("刪掉了"); }
        return;
      }
      const ul = t.closest("[data-almunlk]");
      if (ul) {
        if (await run({action:"edit", id:cur, unlock:ul.dataset.almunlk})) { const x = await run({action:"devs", id:cur}); if (x) { DV = x; draw(); toast("解除了"); } }
        return;
      }
      const dvAct = async (body, msg) => { if (await run({action:"edit", id:cur, ...body})) { const x = await run({action:"devs", id:cur}); if (x) { DV = x; draw(); toast(msg); } } };
      const aw = t.closest("[data-almallow],[data-almdeny],[data-almunban]");
      if (aw) {
        if (aw.dataset.almallow) return dvAct({allow:aw.dataset.almallow}, "放行了，朋友那邊會自己打開");
        if (aw.dataset.almdeny) return dvAct({deny:aw.dataset.almdeny}, "不放行，這台一天內不能再請求");
        return dvAct({unban:aw.dataset.almunban}, "恢復了，再打開時會佔一個名額");
      }
      const kk = t.closest("[data-almkick]");
      if (kk) {
        if (!await modal({icon:"ban", cls:"bad", title:"踢掉這台裝置？", text:"這台裝置之後打不開這本相簿，可以再恢復。", ok:"踢掉"})) return;
        if (await run({action:"edit", id:cur, kick:kk.dataset.almkick})) { const x = await run({action:"devs", id:cur}); if (x) { DV = x; draw(); toast("踢掉了"); } }
        return;
      }
      const pv = t.closest("[data-almpwv]");
      if (pv) { pv.classList.toggle("on"); return; }
      const b = t.closest("[data-alm]"); if (!b) return;
      const act = b.dataset.alm, a = curA();
      if (act === "list") { view = "list"; return draw(); }
      if (act === "back") { if (view === "talk" || view === "devs" || view === "pend") await run({action:"list"}); view = "one"; return draw(); }
      if (act === "new") { Object.assign(o, defaults); return goDir(""); }
      if (act === "pick") return goDir(dir.split("/").slice(0, -1).join("/"));
      if (act === "use") { view = "opts"; return draw(); }
      if (act === "make") {
        const nm = v.querySelector('[data-almk="name"]').value.trim(), pw = v.querySelector('[data-almk="pw"]').value;
        if (o.private && !D.private_supported) return sayTo(msg, "請先更新這台主機，才能開啟私人分享");
        if (!o.private && pw && pw.length < 4) return sayTo(msg, "密碼要 4 個字以上");
        if (busy) return;
        // 點擊當下先預約剪貼簿寫入，等確認與建立完成再填入連結（跨非同步驗證與掃描才不會被瀏覽器擋下）
        let resUrl, rejUrl, preCopy = null;
        if (navigator.clipboard?.write && typeof ClipboardItem === "function") {
          const blobP = new Promise((res, rej) => { resUrl = res; rejUrl = rej; });
          blobP.catch(() => {});
          preCopy = navigator.clipboard.write([new ClipboardItem({"text/plain": blobP})]).then(() => true, () => false);
        }
        const abortCopy = () => { if (rejUrl) { rejUrl(new Error("cancel")); resUrl = rejUrl = null; } };
        const bt = b.innerHTML; b.disabled = true;
        if (!await run({action:"precheck"})) { abortCopy(); if (b.isConnected) b.disabled = false; return; }   // 先確認是你：確認視窗馬上關，不跟著等建立
        b.innerHTML = `<span class="spin"></span>建立中…`;   // 照片多時要讀幾秒：先讓人知道按到了
        const {pv0, ...oo} = o, x = await run({action:"add", dir, name:nm, ...(o.private ? {} : {pw}), ...oo});
        if (!x) { abortCopy(); if (b.isConnected) { b.disabled = false; b.innerHTML = bt; } return; }
        cur = x.id; view = "one"; tab = "basic"; draw();
        const na = curA();
        if (na) {
          const url = link(na);
          let ok = false;
          if (resUrl) { resUrl(new Blob([url], {type:"text/plain"})); resUrl = rejUrl = null; ok = await preCopy; }
          if (!ok) ok = await copyRaw(url);
          toast(ok ? (na.private ? "已建立相簿，複製了連結，密碼在下面" : "已建立相簿，並複製連結") : (mobShare() ? "已建立相簿，點上方按鈕即可分享或複製" : "已建立相簿，點一下複製按鈕即可複製"));
        } else { abortCopy(); }
        return;
      }
      if (!a) return;
      if (act === "pwcp") return copyText(a.pwt || "", "密碼");
      if (act === "pwboth") return copyText(`${link(a)}\n密碼：${a.pwt || ""}`, "網址和密碼");
      if (act === "pwnew") {
        if (!await modal({icon:"key", cls:"warn", title:"換一組密碼？", text:"舊密碼會立刻失效，正在看的朋友要輸入新的。", ok:"換一組"})) return;
        if (await run({action:"edit", id:cur, pwnew:true})) { toast("換好了，舊密碼立刻失效"); draw(); }
        return;
      }
      if (act === "cp") return copyText(link(a), "連結");
      if (act === "copy") return share(a);
      if (act === "photos" || act === "pend") { const x = await run({action:"photos", id:cur}); if (!x) return;
        PK = {...x, photos:x.photos.filter(p => !p.u), pend:x.photos.filter(p => p.u).map(p => ({...p, sel:!!p.pend}))};
        view = act === "pend" && PK.pend.length ? "pend" : "photos"; return draw(); }
      if (act === "pdall") { const all = PK.pend.every(p => p.sel); PK.pend.forEach(p => { p.sel = !all; }); return draw(); }
      if (act === "okup" || act === "noup") {
        const ids = PK.pend.filter(p => p.sel && (act === "noup" || p.pend)).map(p => p.i); if (!ids.length) return;
        if (act === "noup" && !await modal({icon:"trash", cls:"bad", title:`刪掉這 ${ids.length} 個？`, text:"會從雲端硬碟刪掉，救不回來。", ok:"刪掉"})) return;
        if (!await run({action:"edit", id:cur, [act]:ids})) return;
        toast(act === "okup" ? "放上去了" : "刪掉了");
        await run({action:"list"});
        PK.pend = act === "noup" ? PK.pend.filter(p => !ids.includes(p.i)) : PK.pend.map(p => ids.includes(p.i) ? {...p, pend:false, sel:false} : p);
        view = PK.pend.length ? "pend" : "one"; return draw(); }
      if (act === "devs") { const x = await run({action:"devs", id:cur}); if (x) { DV = x; view = "devs"; draw(); } return; }
      if (act === "demo") { const w = window.open("", "_blank"); if (w) w.opener = null;   // 先開分頁（等主機回來再開，Safari 會擋）；範例連結 10 分鐘內用一次
        const x = await run({action:"demo", id:cur}), u = x && x.url ? base() + x.url : "";
        if (u && w) w.location.href = u; else if (u) location.href = u; else if (w) w.close(); return; }
      if (act === "talk") { const x = await run({action:"talk", id:cur}); if (x) { TK = x; view = "talk"; draw(); } return; }
      if (act === "pkall") {
        const all = PK.photos.every(p => !p.hid);
        PK.photos.forEach(p => { p.hid = all; });
        v.querySelectorAll("[data-almp]").forEach(btn => { btn.classList.toggle("off", all); btn.setAttribute("aria-pressed", String(!all)); });
        const n = all ? 0 : PK.photos.length, h = v.querySelector(".almpkh .num"); if (h) h.textContent = n;
        const sv = v.querySelector('[data-alm="pksave"]'); if (sv) { sv.disabled = !n; sv.textContent = n ? "儲存挑選結果" : "至少留一張"; }
        b.textContent = all ? "全選" : "取消全選";
        return;
      }
      if (act === "pksave") { if (await run({action:"edit", id:cur, hide:PK.photos.filter(p => p.hid).map(p => p.i)})) { toast("存好了"); view = "one"; draw(); } return; }
      if (act === "pw" || act === "nopw") {
        const pw = act === "pw" ? v.querySelector('[data-almk="pw"]').value : "";
        if (act === "pw" && pw.length < 4) return sayTo(msg, "密碼要 4 個字以上");
        if (await run({action:"edit", id:cur, pw})) { toast(pw ? "密碼換好了，舊的立刻失效" : "拿掉密碼了"); draw(); }
        return;
      }
      if (act === "meta") {
        const nm = v.querySelector('[data-almk="name"]').value.trim(), intro = v.querySelector('[data-almk="intro"]').value.trim();
        if (!nm) return sayTo(msg, "相簿名稱不能留空");
        if (await run({action:"edit", id:cur, name:nm, intro})) { toast("已儲存"); paintHead(); }
        return;
      }
      if (act === "wm" || act === "nowm") {
        const wm = act === "wm" ? v.querySelector('[data-almk="wm"]').value.trim() : "";
        if (act === "wm" && !wm) return sayTo(msg, "先輸入浮水印的字");
        if (await run({action:"edit", id:cur, wm})) { toast(wm ? "浮水印加好了，照片重新做好要一點時間" : "拿掉浮水印了"); draw(); }
        return;
      }
      if (act === "del") {
        if (!await modal({icon:"trash", cls:"bad", title:`收回「${a.name}」？`, text:"連結會立刻打不開，雲端硬碟裡的照片不動。", ok:"收回"})) return;
        if (await run({action:"del", id:cur})) { toast("收回了"); view = "list"; draw(); }
      }
    });
  });
}
/* 擋廣告 DNS（AdGuard Home）：手機的 DNS 設成這台，只開加密的 DoH／DoT */
const abSt = a => a.job ? ["設定中", "act"] : a.err ? ["有狀況", "bad"] : a.on ? (a.paused ? ["暫停中", "act"] : ["", ""]) : ["未開啟", ""];   // 開著就不放膠囊（擋掉多少寫在說明、下面那條）；暫停過濾是要知道的
/* AdGuard Home 自己的管理頁：跟雲端硬碟一樣先驗證是你，再用一次性登入票進去（不用記它的帳號密碼） */
async function openAgh(node, name){
  const has = await pkCall("/api/passkey-login", {action:"has"}).catch(() => ({}));
  const t = await pinAsk({title: "打開 AdGuard Home", sub: name, icon: "dnsf", pin: !!has.pin, passkey: PK_OK && !!has.has,
    send: c => pkCall("/api/adguard-open", {...c, node: node || ""}, 1)});
  if (!t || !t.ticket || !safeUrl(t.login)) return;
  if (window.open("", "vsagh")) return cloudSubmit(t, "vsagh");
  modal({icon: "noad", cls: "dnsf", title: "AdGuard Home", text: "驗證好了", ok: "打開"}).then(go => { if (go) cloudSubmit(t, "_blank"); });
}
/* QR 碼（位元組模式、M 級，版本 1～10）：回傳模組矩陣；給電腦顯示讓 iPhone 掃 */
function qrMat(text, fm){
  const by = [...new TextEncoder().encode(text)];
  const T = [[26,10,1,16,0,0],[44,16,1,28,0,0],[70,26,1,44,0,0],[100,18,2,32,0,0],[134,24,2,43,0,0],[172,16,4,27,0,0],[196,18,4,31,0,0],[242,22,2,38,2,39],[292,22,3,36,2,37],[346,26,4,43,1,44]];
  let v = 0; for (; v < 10; v++) { const t = T[v], dc = t[2] * t[3] + t[4] * t[5]; if (4 + (v < 9 ? 8 : 16) + 8 * by.length <= dc * 8) break; }
  if (v >= 10) return null;
  const [, ec, n1, d1, n2, d2] = T[v], dc = n1 * d1 + n2 * d2, V = v + 1, N = 17 + 4 * V;
  const bits = []; const put = (x, l) => { for (let i = l - 1; i >= 0; i--) bits.push(x >> i & 1); };
  put(4, 4); put(by.length, V < 10 ? 8 : 16); by.forEach(b => put(b, 8)); put(0, Math.min(4, dc * 8 - bits.length));
  while (bits.length % 8) bits.push(0);
  const data = []; for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(""), 2));
  for (let p = 0; data.length < dc; p ^= 1) data.push(p ? 17 : 236);
  const ex = [], lg = []; for (let i = 0, x = 1; i < 255; i++) { ex[i] = x; lg[x] = i; x = x << 1 ^ (x & 128 ? 0x11d : 0); }
  const mul = (a, b) => a && b ? ex[(lg[a] + lg[b]) % 255] : 0;
  let g = [1]; for (let i = 0; i < ec; i++) { const h = g.concat(0); for (let j = 0; j < g.length; j++) h[j + 1] ^= mul(g[j], ex[i]); g = h; }
  const blk = [], ecb = []; let o = 0;
  for (let b = 0; b < n1 + n2; b++) { const L = b < n1 ? d1 : d2, d = data.slice(o, o += L), r = d.concat(Array(ec).fill(0));
    for (let i = 0; i < L; i++) { const c = r[i]; if (c) for (let j = 1; j < g.length; j++) r[i + j] ^= mul(g[j], c); }
    blk.push(d); ecb.push(r.slice(L)); }
  const cw = []; for (let i = 0; i < Math.max(d1, d2); i++) blk.forEach(d => i < d.length && cw.push(d[i]));
  for (let i = 0; i < ec; i++) ecb.forEach(e => cw.push(e[i]));
  const M = Array.from({length:N}, () => Array(N).fill(0)), F = Array.from({length:N}, () => Array(N).fill(0));
  const set = (r, c, x) => { M[r][c] = x ? 1 : 0; F[r][c] = 1; };
  const finder = (r, c) => { for (let i = -1; i < 8; i++) for (let j = -1; j < 8; j++) { const y = r + i, x = c + j; if (y < 0 || x < 0 || y >= N || x >= N) continue;
    set(y, x, i >= 0 && i <= 6 && j >= 0 && j <= 6 && (i == 0 || i == 6 || j == 0 || j == 6 || (i >= 2 && i <= 4 && j >= 2 && j <= 4))); } };
  finder(0, 0); finder(0, N - 7); finder(N - 7, 0);
  for (let i = 8; i < N - 8; i++) { set(6, i, i % 2 == 0); set(i, 6, i % 2 == 0); }
  const AP = [[], [18], [22], [26], [30], [34], [22, 38], [24, 42], [26, 46], [28, 50]][v], ap = AP.length ? [6, ...AP] : [];
  ap.forEach(r => ap.forEach(c => { if (r < 9 && (c < 9 || c > N - 9) || r > N - 9 && c < 9) return; for (let i = -2; i <= 2; i++) for (let j = -2; j <= 2; j++) set(r + i, c + j, Math.max(Math.abs(i), Math.abs(j)) != 1); }));
  const bch = (x, gp, gl) => { let r = x << gl - 1; const d = l => 31 - Math.clz32(l); while (d(r) >= d(gp)) r ^= gp << d(r) - d(gp); return x << gl - 1 | r; };
  const fmt = m => { const f = bch(m, 0x537, 11) ^ 0x5412;
    for (let i = 0; i < 15; i++) { const b = f >> i & 1;
      if (i < 6) set(i, 8, b); else if (i < 8) set(i + 1, 8, b); else set(N - 15 + i, 8, b);
      if (i < 8) set(8, N - 1 - i, b); else if (i < 9) set(8, 15 - i - 1 + 1, b); else set(8, 15 - i - 1, b); }
    set(N - 8, 8, 1); };
  fmt(0);
  if (V >= 7) { const vb = bch(V, 0x1f25, 13); for (let i = 0; i < 18; i++) { const b = vb >> i & 1; set(Math.floor(i / 3), N - 11 + i % 3, b); set(N - 11 + i % 3, Math.floor(i / 3), b); } }
  const pos = []; for (let c = N - 1, up = 1; c > 0; c -= 2, up ^= 1) { if (c == 6) c--; for (let k = 0; k < N; k++) { const r = up ? N - 1 - k : k; for (let j = 0; j < 2; j++) if (!F[r][c - j]) pos.push([r, c - j]); } }
  const MK = [(r, c) => (r + c) % 2 == 0, r => r % 2 == 0, (r, c) => c % 3 == 0, (r, c) => (r + c) % 3 == 0, (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2 == 0,
    (r, c) => r * c % 2 + r * c % 3 == 0, (r, c) => (r * c % 2 + r * c % 3) % 2 == 0, (r, c) => ((r + c) % 2 + r * c % 3) % 2 == 0];
  const draw = m => { pos.forEach(([r, c], i) => { M[r][c] = ((cw[i >> 3] >> (7 - (i & 7)) & 1) ^ (MK[m](r, c) ? 1 : 0)); }); fmt(m); };
  const score = () => { let s = 0, dk = 0;
    for (let a = 0; a < 2; a++) for (let i = 0; i < N; i++) { let run = 1; const at = j => a ? M[j][i] : M[i][j]; let line = "";
      for (let j = 0; j < N; j++) { line += at(j); if (j && at(j) == at(j - 1)) { run++; if (run == 5) s += 3; else if (run > 5) s++; } else run = 1; }
      s += 40 * ((line.match(/(?=1011101(0000))|(?=(0000)1011101)/g) || []).length); }
    for (let r = 0; r < N - 1; r++) for (let c = 0; c < N - 1; c++) { const x = M[r][c]; if (x == M[r][c + 1] && x == M[r + 1][c] && x == M[r + 1][c + 1]) s += 3; }
    M.forEach(r => r.forEach(x => dk += x)); return s + 10 * Math.floor(Math.abs(dk * 20 / (N * N) - 10)); };
  let best = fm == null ? 0 : fm, bs = 1e9;
  if (fm == null) for (let m = 0; m < 8; m++) { draw(m); const s = score(); if (s < bs) { bs = s; best = m; } }
  draw(best);
  return M;
}
const qrSvg = t => { const M = qrMat(t); if (!M) return ""; const n = M.length; let d = "";
  M.forEach((r, y) => r.forEach((x, c) => { if (x) d += `M${c + 4} ${y + 4}h1v1h-1z`; }));
  return `<svg class="qrc" viewBox="0 0 ${n + 8} ${n + 8}" shape-rendering="crispEdges" role="img" aria-label="QR 碼"><rect width="100%" height="100%" fill="#fff"/><path d="${d}" fill="#000"/></svg>`; };
function abModal(node, name){
  const q = node ? `?node=${encodeURIComponent(node)}` : "", ck = "ab:" + (node || "");
  const ios = /iPhone|iPad/.test(navigator.userAgent) || navigator.maxTouchPoints > 1 && /Macintosh/.test(navigator.userAgent);
  let D = TOOLCACHE[ck] || null, busy = false, os = ios || /Macintosh/.test(navigator.userAgent) ? "ios" : "and", tm = 0, last = "", lastAlert = "", mt = "stat", lt = "top", qrk = "", me = "";
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog tdlg ntd abd"><div class="thead">${IC("dnsf", "")}<div class="thead-t"><h3>AdGuard Home</h3><p>${esc(name)}</p></div><span class="tbadge abbdg"></span></div>
    <div class="form"><div class="ntb">${tLoad()}</div><div class="msg"></div></div><div class="tfootbar"></div></div>`;
  const body = v.querySelector(".ntb"), msg = v.querySelector(".msg"), bdg = v.querySelector(".abbdg"), foot = v.querySelector(".tfootbar");
  const num = n => n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e4 ? Math.round(n / 1e3) + "K" : String(n);
  const alRow = (d, n, t, src) => { const ok = (D.allow || []).includes(d);
    return `<div${ok ? ' class="alok"' : ""}><span class="abdm"><span>${esc(d)}</span>${src ? `<small class="absrc">${esc(src)}</small>` : ""}</span>${n == null ? "" : `<b>${num(n)}</b>`}${t ? `<small>${t}</small>` : ""}<button type="button" class="ubtn sm ghost" data-abal="${esc(d)}" data-on="${ok ? 0 : 1}">${ok ? "恢復擋" : "放行"}</button></div>`; };
  const abls = (x, k) => {
    if (k === "allow") {
      const al = D.allow || [];
      return `<div class="abadd"><input class="field" data-abdom type="text" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="要放行的網址"><button type="button" class="ubtn sm" data-abadd>放行</button></div>
        ${al.length ? `<div class="abtop">${al.map(d => alRow(d)).join("")}</div>` : tNone("還沒有放行的網址")}`;
    }
    const r = k === "top" ? (x.top || []).map(([d, n]) => alRow(d, n)) : (x.recent || []).map(([d, t, src]) => alRow(d, null, ago(t), src));
    return r.length ? `<div class="abtop">${r.join("")}</div>` : tNone("還沒有紀錄");
  };
  const barsHTML = x => {
    const hrs = x.hrs || [], mx = Math.max(1, ...(hrs.length ? hrs : [0]));
    return hrs.length ? `<div class="tcardh"><span>最近 24 小時攔截</span><small class="num">${x.ms != null ? `平均 ${x.ms} 毫秒・` : ""}最高 ${num(mx)}／時</small></div>
      <div class="abh">${hrs.map((n, i) => { const back = hrs.length - 1 - i; const lbl = back ? `${back} 小時前` : "這一小時";
        return `<i style="--h:${Math.max(5, Math.round(n * 100 / mx))}%" title="${lbl}：攔截 ${n} 次"></i>`; }).join("")}</div>
      <div class="abhaxis"><span>24 小時前</span><span>12 小時前</span><span>現在</span></div>` : "";
  };
  const stats = x => {
    if (!x) return tLoad();
    const aln = (D.allow || []).length, bh = barsHTML(x);
    return `<div class="abn"><div><b class="num">${num(x.q)}</b><small>總查詢</small></div><div><b class="num">${num(x.b)}</b><small>已擋掉</small></div><div><b class="num">${x.pct}%</b><small>攔截率</small></div></div>
      ${bh ? `<div class="tcard abhrbox">${bh}</div>` : ""}
      <div class="seg abtab" data-slide><button type="button" class="${lt === "top" ? "on" : ""}" data-ablt="top">最常擋的</button><button type="button" class="${lt === "new" ? "on" : ""}" data-ablt="new">最近擋的</button><button type="button" class="${lt === "allow" ? "on" : ""}" data-ablt="allow">已放行${aln ? ` (${aln})` : ""}</button></div>
      <div class="abls swgrid">${["top", "new", "allow"].map(k => `<div class="swpane${lt === k ? "" : " off"}" data-sw="${k}"${lt === k ? "" : ' aria-hidden="true"'}>${abls(x, k)}</div>`).join("")}</div>`;
  };
  const steps = k => k === "ios" ? (ios
    ? `<button type="button" class="ubtn ghost" data-abp>${I("dl")}安裝加密 DNS 描述檔</button><ol class="ntsteps"><li><span>點「允許」下載描述檔</span></li><li><span>打開「設定」→「已下載描述檔」→ 安裝</span></li></ol>`
    : qrk ? `<div class="abqr">${qrSvg(location.origin + "/dns.mobileconfig?k=" + encodeURIComponent(qrk))}</div><ol class="ntsteps"><li><span>用 iPhone 相機掃描上方 QR 碼並允許下載</span></li><li><span>打開「設定」→「已下載描述檔」→ 安裝</span></li></ol>`
    : `<button type="button" class="ubtn ghost" data-abqr>${I("qr")}產生 iPhone 掃描用 QR 碼</button><ol class="ntsteps"><li><span>點擊按鈕產生一次性描述檔 QR 碼</span></li><li><span>用 iPhone 相機掃描後到「設定」安裝</span></li></ol>`)
    : `<div class="codebox ntr"><span class="ntk">主機</span><code>${esc(D.dot)}</code><button type="button" class="ubtn sm ghost copybtn" data-abcp>${I("copy")}複製</button></div>
      <ol class="ntsteps"><li><span>${phr("打開「設定」→「網路和網際網路」→「私人 DNS」")}</span></li><li><span>選擇「私人 DNS 供應商主機名稱」並貼上主機名稱</span></li></ol>`;
  const wifi = k => tNone(phr("飯店或公共 Wi-Fi 跳不出登入頁時，" + (k === "ios" ? "到「設定」→「一般」→裝置管理，把 DNS 先改成「自動」" : "先暫時關掉「私人 DNS」")));
  const pane = k => steps(k) + wifi(k);
  const meHTML = () => me === "y" ? `${I("ok")}<span>這台裝置正在用</span>` : `${I("info")}<span>${me === "n" ? "這台裝置還沒在用" : me === "?" ? "查不出這台裝置有沒有在用" : "正在確認這台裝置有沒有在用…"}</span>`;
  const connSt = () => D.down || D.pub || D.ext ? "bad" : D.ext === "" || me === "y" ? "ok" : "";   // 這台裝置正在用，當然連得到
  const connHTML = () => ({bad: I("warn") + "手機連不上", ok: I("ok") + "手機連得到"})[connSt()] || I("info") + "還沒確認";
  const setupTab = () => `<div class="tcard">
      <div class="tcardh"><span>手機怎麼設定</span><span class="abconn ${connSt()}">${connHTML()}</span></div>
      <div class="ntst abme${me === "y" ? " ok" : ""}">${meHTML()}</div>
      <div class="seg abos" data-slide><button type="button" class="${os === "ios" ? "on" : ""}" data-abos="ios">iPhone / iPad</button><button type="button" class="${os === "and" ? "on" : ""}" data-abos="and">Android</button></div>
      <div class="abst swgrid">${["ios", "and"].map(k => `<div class="swpane${os === k ? "" : " off"}" data-sw="${k}"${os === k ? "" : ' aria-hidden="true"'}>${pane(k)}</div>`).join("")}</div>
      ${D.ext === "" || D.ext ? "" : tNone(phr(`手機連不上的話，到主機商的防火牆打開 TCP ${D.port}`))}
    </div>`;
  const pMin = () => Math.max(1, Math.ceil((D.paused || 0) / 60));
  const alertOf = () => D.down ? `<div class="bkerr">${I("warn")}<span>服務停了，正在自動重新啟動</span></div>`
    : D.pub ? `<div class="bkerr">${I("warn")}<span>手機連不上：${esc(D.pub)}</span></div>`
    : D.ext ? `<div class="bkerr">${I("warn")}<span>從「${esc(D.ext_by)}」連不到：請到主機商防火牆打開 TCP ${D.port}</span></div>`
    : D.paused ? `<div class="abpban">${I("warn")}<span>已暫停擋廣告（約剩 ${pMin()} 分鐘，DNS 仍正常解析）</span><button type="button" class="ubtn sm ghost" data-ab="resume">立即恢復</button></div>` : "";
  const view = () => {
    const err = D.on && (D.down || D.pub || D.ext);
    bdg.textContent = D.job ? "設定中" : err ? "有狀況" : D.on ? (D.paused ? "暫停中" : "") : "未開啟";   // 正常不放膠囊（DESIGN 10-1）
    bdg.className = "tbadge abbdg" + (D.job || (D.on && D.paused) ? " act" : err ? " bad" : "");
    const sw = tSwitch("noad", "擋廣告", D.job ? `${esc(D.job)}…` : D.on ? "關掉後設好的手機會查不到網址" : D.cert ? "幫手機擋廣告、惡意和追蹤網址" : "這台還沒有網域憑證，開不了", "data-abtog", D.on || !!D.job, !!D.job || (!D.on && !D.cert));   // 開關固定在最上面
    if (D.job) return sw;
    if (!D.on) return sw + `<div class="tcard ntonb"><ul class="ntpts"><li>${I("shield")}<span>自動套用中文和惡意網址的過濾清單</span></li><li>${I("lock")}<span>只開加密的 DNS，不開一般的</span></li><li>${I("devices")}<span>iPhone、安卓都能設定</span></li></ul></div>`;
    return `${sw}${alertOf()}
      <div class="seg abmain" data-slide><button type="button" class="${mt === "stat" ? "on" : ""}" data-abmt="stat">狀態</button><button type="button" class="${mt === "setup" ? "on" : ""}" data-abmt="setup">設定</button></div>
      <div class="abbody swgrid">
        <div class="swpane${mt === "stat" ? "" : " off"}" data-sw="stat"${mt === "stat" ? "" : ' aria-hidden="true"'}>${stats(D.stats)}</div>
        <div class="swpane${mt === "setup" ? "" : " off"}" data-sw="setup"${mt === "setup" ? "" : ' aria-hidden="true"'}>${setupTab()}</div>
      </div>`;
  };
  const footHTML = () => D.on && !D.job
    ? `<button type="button" class="ubtn ghost" data-abweb>打開管理頁${EXT}</button><button type="button" class="ubtn ghost" data-ab="${D.paused ? "resume" : "pause"}">${D.paused ? "恢復過濾" : "暫停 10 分"}</button>`
    : "";
  const draw = init => {
    const al = alertOf(), h = view(), fh = footHTML(), ft = () => putHTML(foot, fh);
    if (init || !body.querySelector(":scope>.abjob")) ft();
    if (h === last && !init) return;
    last = h;
    if (init) { lastAlert = al; putHTML(body, h); return; }
    // 運作中局部更新：保留所有 .swgrid 分頁結構與當前滑動狀態，只更新變動的數字與清單，零重繪零閃爍
    if (D.on && !D.job && body.querySelector(".abmain") && al === lastAlert) {
      const conn = body.querySelector(".abconn");
      if (conn) { conn.className = "abconn " + connSt(); putHTML(conn, connHTML()); }
      const stp = body.querySelector('.abbody > [data-sw="stat"]');
      if (stp && D.stats) {
        if (!stp.querySelector(".abls")) { putHTML(stp, stats(D.stats)); return; }
        const abn = stp.querySelector(".abn"), nh = `<div><b class="num">${num(D.stats.q)}</b><small>總查詢</small></div><div><b class="num">${num(D.stats.b)}</b><small>已擋掉</small></div><div><b class="num">${D.stats.pct}%</b><small>攔截率</small></div>`;
        if (abn) putHTML(abn, nh);
        const hb = stp.querySelector(".abhrbox"), bh = barsHTML(D.stats);
        if (hb && bh) putHTML(hb, bh);
        const aln = (D.allow || []).length, alb = stp.querySelector('[data-ablt="allow"]');
        if (alb) txt(alb, `已放行${aln ? ` (${aln})` : ""}`);
        ["top", "new", "allow"].forEach(k => {
          const p = stp.querySelector(`.abls > [data-sw="${k}"]`);
          if (!p || (k === "allow" && document.activeElement === p.querySelector("[data-abdom]"))) return;
          putHTML(p, abls(D.stats, k));
        });
      }
      return;
    }
    lastAlert = al;
    swapHTML(body, h, false, ft);
  };
  if (D) draw(true);
  mountLate(v, ck, (hostOf(node).adblock || {}).on ? 790 : 290);
  const call = async b => {
    const r = await api("/api/adblock" + q, {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify(b)});
    const x = await r.json().catch(() => ({}));
    if (r.status === 404) throw new Error("這台還沒更新到新版，先更新再試");
    if (!r.ok || x.ok === false) throw new Error(x.message || x.error || "失敗了，請再試一次");
    return x;
  };
  const run = async b => {
    if (busy) return null; busy = true;
    try { const x = await call(b); D = x; TOOLCACHE[ck] = x; sayTo(msg, x.err || ""); if (!v._d) draw(); return x; }
    catch (e) { sayTo(msg, e.message); return null; }
    finally { busy = false; clearTimeout(tm); if (D && !v._d) tm = setTimeout(() => run({action:"info"}), D.job ? 1500 : 30000); }
  };
  /* 這台裝置有沒有在用：載一張「亂碼.網域」的圖（查完就好，打不開沒關係），主機的 DNS 紀錄裡找得到這個名字就是有 */
  let meT = 0;
  const seen = async () => {
    if (!D || !D.on || D.job || D.down || !D.dot) return;
    const n = ++meT, id = Array.from(crypto.getRandomValues(new Uint8Array(12)), x => "abcdefghijklmnopqrstuvwxyz0123456789"[x % 36]).join("");
    const put = r => { me = r; const el = v.querySelector(".abme"); if (el) { el.className = "ntst abme" + (r === "y" ? " ok" : ""); putHTML(el, meHTML()); }
      const c = v.querySelector(".abconn"); if (c) { c.className = "abconn " + connSt(); putHTML(c, connHTML()); } };
    new Image().src = `https://${id}.${D.dot}/x`;
    let r = "?";
    for (const ms of [800, 2500]) {
      await sleep(ms); if (v._d || n !== meT) return;
      try { const x = await call({action:"seen", id}); r = x.seen === true ? "y" : x.seen === false ? "n" : "?"; } catch { r = "?"; }
      if (r === "y") break;
    }
    if (!v._d && n === meT) put(r);
  };
  const back = () => { if (!document.hidden && mt === "setup") seen(); };   // 去「設定」改好再回來：重新確認
  document.addEventListener("visibilitychange", back);
  const addDom = async () => {
    const inp = v.querySelector("[data-abdom]"); if (!inp) return;
    const dom = inp.value.trim(); if (!dom) return inp.focus();
    const x = await run({action:"allow", domain:dom});
    if (x) {
      if (x.message) toast(x.message);
      const p = v.querySelector('.abls > [data-sw="allow"]');
      if (p && D && D.stats) p.innerHTML = abls(D.stats, "allow");
    }
  };
  run({action:"info"});
  return new Promise(res => {
    const done = () => { if (v._d) return; v._d = 1; clearTimeout(tm); document.removeEventListener("visibilitychange", back); veilBye(v, res); };
    v._esc = done;
    v.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.matches("[data-abdom]")) { e.preventDefault(); addDom(); } });
    const LTO = ["top", "new", "allow"];
    v.addEventListener("click", async e => {
      if (e.target === v) return done();
      const t = e.target;
      const m = t.closest("[data-abmt]");
      if (m) { if (m.dataset.abmt === mt) return; const sd = m.dataset.abmt === "setup" ? 1 : -1; mt = m.dataset.abmt;
        slideSel(() => v.querySelectorAll("[data-abmt]").forEach(x => x.classList.toggle("on", x === m)));
        slidePane(v.querySelector(".abbody"), mt, sd); if (mt === "setup") seen(); return; }
      const o = t.closest("[data-abos]");
      if (o) { if (o.dataset.abos === os) return; const sd = o.dataset.abos === "and" ? 1 : -1; os = o.dataset.abos;
        slideSel(() => v.querySelectorAll("[data-abos]").forEach(x => x.classList.toggle("on", x === o)));
        slidePane(v.querySelector(".abst"), os, sd); return; }
      if (t.closest("[data-abcp]")) {
        if (!await copyText(D.dot, "主機名稱")) { const r = document.createRange(); r.selectNodeContents(v.querySelector('.abst [data-sw="and"] code')); getSelection().removeAllRanges(); getSelection().addRange(r); }
        return;
      }
      if (t.closest("[data-abweb]")) return openAgh(node, name);
      if (t.closest("[data-abadd]")) return addDom();
      const lb = t.closest("[data-ablt]");
      if (lb) { if (lb.dataset.ablt === lt) return; const sd = Math.sign(LTO.indexOf(lb.dataset.ablt) - LTO.indexOf(lt)) || 1; lt = lb.dataset.ablt;
        slideSel(() => v.querySelectorAll("[data-ablt]").forEach(x => x.classList.toggle("on", x === lb)));
        slidePane(v.querySelector(".abls"), lt, sd); return; }
      const pq = t.closest("[data-abp],[data-abqr]");
      if (pq) {
        try {
          const r = await api("/api/adblock-profile", {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify({url:D.doh, name})});
          const x = await r.json().catch(() => ({}));
          if (!r.ok || !x.k) throw new Error(x.message || "失敗了，請再試一次");
          if (pq.dataset.abqr == null) { location.href = "/dns.mobileconfig?k=" + encodeURIComponent(x.k); return; }
          qrk = x.k; const ip = v.querySelector('.abst > [data-sw="ios"]'); if (ip) swapHTML(ip, pane("ios"), true);
          setTimeout(() => { if (qrk === x.k) { qrk = ""; const ip2 = !v._d && v.querySelector('.abst > [data-sw="ios"]'); if (ip2) swapHTML(ip2, pane("ios"), true); } }, 540000);
        } catch (x) { sayTo(msg, x.message); }
        return;
      }
      const al = t.closest("[data-abal]");
      if (al) { const x = await run({action: al.dataset.on === "1" ? "allow" : "unallow", domain: al.dataset.abal}); if (x && x.message) toast(x.message); return; }
      const b = t.closest("[data-ab]"); if (!b) return;   // 暫停 10 分／恢復過濾（開和關是上面的開關）
      const x = await run({action: b.dataset.ab});
      if (x && x.message) toast(x.message);
    });
    v.addEventListener("change", async e => {   // 擋廣告的開關：關掉要確認（橘色，DESIGN 10-1）
      const t = e.target; if (!t.matches("[data-abtog]")) return;
      if (!t.checked && !await modal({icon:"noad", cls:"warn", title:"關閉擋廣告？", text:"設好的手機會查不到網址，要先改回來。", ok:"關閉"})) { t.checked = true; return; }
      const x = await run({action: t.checked ? "on" : "off"});
      if (!x) { t.checked = !t.checked; return; }
      if (!t.checked) toast("已關閉");
    });
  });
}
/* 系統更新（作業系統的套件）：跟哨兵、雲端硬碟的版本放在一起 */
const sysRow = s => s.update && s.update.supported ? `<div class="li" data-key="sys"><span class="ico sys">${I("layers")}</span><span class="lab">系統<small data-x>${updateInfo(s) || "還沒檢查"}</small></span>${updateBtn(s)}</div>` : "";
/* 要顯示的內容、畫面更新頻率：收在一個視窗裡（手機從下面滑上來） */
function showsModal(){
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog showsd"><h3>要顯示的內容</h3>
    <div class="form"><div class="group">${SHOWS.map(([ic, l, k, sm]) => `<label class="li">${IC(ic, "")}<span class="lab">${l}${sm ? `<small>${sm}</small>` : ""}</span>${tog("show." + k, l)}</label>`).join("")}</div>
      <div class="group"><div class="li col"><span class="lab">畫面更新頻率</span>${seg("refresh", [[3, "3 秒"], [5, "5 秒"], [10, "10 秒"], [30, "30 秒"]])}</div></div></div>
    </div>`;
  $("#layer").appendChild(v);
  const done = () => { if (v._d) return; v._d = 1; veilBye(v); };
  v._esc = done;
  v.addEventListener("change", e => { const t = e.target; if (!t.dataset.pref) return; setP(t.dataset.pref, t.checked); setTimeout(() => changed(t.dataset.pref), canAnim() ? 160 : 0); });
  v.addEventListener("click", e => {
    if (e.target === v || e.target.closest("[data-r]")) return done();
    const b = e.target.closest("[data-val]"); if (!b) return;
    setP(b.dataset.pref, +b.dataset.val); slideSel(() => b.parentNode.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b))); changed(b.dataset.pref);
  });
}

/* ═════════ 只更新有變動的地方 ═════════ */
/* 資料更新（每 5 秒一次的數字、曲線）一律直接換成新的，不播動畫（Motion Guard：即時監控、圖表輪詢、數字更新 0ms） */
/* 共用動畫規則（Telegram 網頁版的時間與曲線，跟 CSS 的 --t-*、--ease 一致；彈簧只給被推動的東西） */
const T = {fast:150, mid:300, slow:450, long:650, spf:290, sp:420, sps:580};
/* 文字大小是用 zoom 放大縮小的：量到的位置是螢幕上的，要除回去才能拿來定位 */
const ZM = () => parseFloat(getComputedStyle(document.body).zoom) || 1;
const EASE = "cubic-bezier(.25,1,.5,1)", DEC = "cubic-bezier(.33,1,.68,1)", STD = "cubic-bezier(.4,0,.2,1)", EXIT = "cubic-bezier(.42,0,1,1)", LIN = CSS.supports("transition-timing-function", "linear(0,1)");
/* 物理彈簧（Material 3 Expressive 勁度與阻尼精算，滑順自然落點）：時間用 T.spf／T.sp／T.sps */
const SPRING_F = LIN ? "linear(0,.015 2.4%,.0848 6%,.2136 10.4%,.3818 15.4%,.5611 20.8%,.7257 26.6%,.8582 32.8%,.9514 39.2%,1.0072 46%,1.0329 53%,1.0383 60.3%,1.0325 67.8%,1.0226 75.6%,1.013 83.5%,1.0057 91.7%,1)" : "cubic-bezier(.34,1.25,.64,1)",
      SPRING = LIN ? "linear(0,.0169 2.4%,.0936 6%,.2299 10.4%,.4006 15.4%,.5751 20.8%,.729 26.6%,.8486 32.8%,.931 39.2%,.9806 46%,1.0055 53%,1.0144 60.3%,1.0145 67.8%,1.0111 75.6%,1.007 83.5%,1.0037 91.7%,1)" : "cubic-bezier(.25,1.08,.55,1)";
const RMQ = matchMedia("(prefers-reduced-motion: reduce)"), canAnim = () => PREF.motion && !RMQ.matches;   // 同一個查詢留著用（每次新建很慢，動畫前都會問）
/* Sentinel Motion v2 統一入口：單次進場（結束後自動清掉，避免定時更新重播）與對話框退場（對齊 --sm-moderate-01 150ms，絕不依賴 animationend 才移除） */
function smOnce(el, cls, ms = 220){
  if (!el || !canAnim()) return;
  if (el._smEnd) el._smEnd();
  el.classList.remove("sm-fade-in", "sm-fade-out", "sm-page-push", "sm-page-pop", "sm-tab-in", "sm-reveal-in");
  void el.offsetWidth;
  el.classList.add(cls);
  const end = e => {
    if (e && e.target !== el) return;
    clearTimeout(el._smt); el.removeEventListener("animationend", end); el._smEnd = null;
    el.classList.remove(cls);
  };
  el._smEnd = () => end();
  el.addEventListener("animationend", end);
  el._smt = setTimeout(end, ms + 40);
}
function veilBye(v, after){
  v.classList.add("closing");
  const go = () => { v.remove(); if (after) after(); };
  if (!canAnim()) return go();
  setTimeout(go, 170);
}
/* 主畫面的裝飾動畫 2026-12-03 拿掉了（使用者同意，等新版面再設計）；下面這些共用的小動畫只有機場起降（整頁、雷達、選機場視窗）還在用 */
const FLYA = el => !!(el && el.closest && el.closest(".flyv,.frad,.fpick"));
/* 讓元素平順地離開：先淡出、收起高度，再移除 */
const BLOCK = ".alert,.alerts,.ev,.day,.calm,.empty,.foot,.offline,.fcs,.cc,.grp,.lbl,.group,.tiles,.mrows,.cfoot";
const gapOf = el => parseFloat(getComputedStyle(el).rowGap) || 0;
/* 前後有沒有「真正留著」的鄰居，決定要收哪一邊的間距 */
function gapSide(n){
  // 依實際排列（包含正在離開的）決定收哪一邊的間距：同時有進有出時，總間距才會剛好對上，不會跳
  return n.previousElementSibling ? "marginTop" : n.nextElementSibling ? "marginBottom" : null;
}
/* 消失：先淡出，再把空間（含間距）收起來 */
function leaveBlock(n){
  const h = n.offsetHeight, cs = getComputedStyle(n), side = gapSide(n), g = side ? gapOf(n.parentElement) : 0;
  const box = {paddingTop:cs.paddingTop, paddingBottom:cs.paddingBottom, marginTop:cs.marginTop, marginBottom:cs.marginBottom};
  const zero = {paddingTop:"0px", paddingBottom:"0px", marginTop:"0px", marginBottom:"0px"};
  if (side) { box[side] = (parseFloat(box[side]) || 0) + "px"; zero[side] = -g + "px"; }  // 連同和鄰居之間的間距一起收
  n.style.overflow = "hidden"; n.style.pointerEvents = "none"; n.style.animation = "none";
  const dur = Math.min(720, 380 + h * .45);
  n.animate([
    {height:h+"px", opacity:1, ...box, easing:EXIT},
    {height:h+"px", opacity:0, ...box, offset:.35, easing:EASE},
    {height:"0px", opacity:0, ...zero}],
    {duration:dur, easing:"linear", fill:"forwards", id:"ui"}).onfinish = () => n.remove();
}
/* 出現：先把空間撐開，再淡入 */
function enterBlock(el, delay){
  const h = el.offsetHeight, cs = getComputedStyle(el), side = gapSide(el), g = side ? gapOf(el.parentElement) : 0;
  const box = {paddingTop:cs.paddingTop, paddingBottom:cs.paddingBottom, marginTop:cs.marginTop, marginBottom:cs.marginBottom};
  const zero = {paddingTop:"0px", paddingBottom:"0px", marginTop:"0px", marginBottom:"0px"};
  if (side) zero[side] = -g + "px";
  el.style.overflow = "hidden";
  el.getAnimations().forEach(x => { if (x.animationName) x.finish(); });   // 原本的進場動畫直接跳到結尾，之後也不會再重播
  const dur = Math.min(820, 460 + h * .45);
  el.animate([
    {height:"0px", opacity:0, ...zero, easing:EASE},
    {height:h+"px", opacity:0, ...box, offset:.5, easing:EASE},
    {height:h+"px", opacity:1, ...box}],
    {duration:dur, delay, easing:"linear", fill:"backwards", id:"ui"}).onfinish = () => { el.style.overflow = ""; };
}
function leave(n){
  if (n.nodeType !== 1 || !canAnim() || !n.isConnected || !FLYA(n) || !n.matches(BLOCK)) return n.remove();
  if (n._leaving) return;
  n._leaving = 1;
  leaveBlock(n);
}
function morph(a, b){
  if (a.nodeType === 1 && b.nodeType === 1 && a.hasAttribute("data-scr") && b.hasAttribute("data-scr") && a.getAttribute("data-key") !== b.getAttribute("data-key")) return scrSwap(a, b);
  if (a.nodeType===1 && b.nodeType===1 && (a.hasAttribute("data-sw") && b.hasAttribute("data-sw") && a.getAttribute("data-key") !== b.getAttribute("data-key")
      || a.nodeName !== b.nodeName && (a.classList.contains("wait") || b.classList.contains("wait")))) return a.replaceWith(b);   // 換內容區塊（總覽 ↔ 單台、換設定分類）、曲線圖「讀取中」↔ 圖：直接換
  if (a.nodeType!==b.nodeType || a.nodeName!==b.nodeName ||
      (a.nodeType===1 && (a.getAttribute("data-key")||"")!==(b.getAttribute("data-key")||""))) { a.replaceWith(b); return; }
  if (a.nodeType===3 || a.nodeType===8){ if (a.nodeValue!==b.nodeValue) a.nodeValue=b.nodeValue; return; }
  if (a.nodeType!==1) return;
  if (!a._xing && a.isEqualNode(b)) return;                  // 整塊都沒變（圖示、標題…）：直接跳過，不用一個一個比
  /* 按鈕字、小膠囊、會變的字（網速、開機幾分鐘、IPv6 狀態）：直接換（以前會淡出淡入、伸縮寬度，安卓上看起來一直在閃） */
  patch(a, b);
}
/* 同一層有重複的代號（例如兩個連結同名）：後面的加上 #2、#3，不然每次更新都會多出一列 */
function dedupKeys(p){
  const seen = new Map();
  for (const c of p.children) { if (c._leaving || !c.hasAttribute("data-key")) continue;
    const k = c.getAttribute("data-key").replace(/#\d+$/, ""), n = (seen.get(k) || 0) + 1; seen.set(k, n);
    const v = n > 1 ? `${k}#${n}` : k; if (c.getAttribute("data-key") !== v) c.setAttribute("data-key", v); }   // 沒變就不寫（寫了瀏覽器會重算樣式）
}
function keyedPatch(a, b, attrs){
  dedupKeys(a); dedupKeys(b);
  const old = new Map();
  [...a.children].forEach(c => { if (!c._leaving) old.set(c.getAttribute("data-key") || "", c); });
  if (attrs) attrs();
  const want = new Set([...b.children].map(c => c.getAttribute("data-key") || ""));
  let prev = null;
  // 找下一個「真正要留下的」元素：跳過空白、正在離開的、等一下要移除的
  const nextReal = n => { while (n && (n.nodeType !== 1 || n._leaving || !want.has(n.getAttribute("data-key") || ""))) n = n.nextSibling; return n; };
  [...b.children].forEach(nb => {   // 新增、拿掉、換順序都直接到位（2026-12-03 拿掉進出場和移位動畫）
    const k = nb.getAttribute("data-key") || "";
    let el = old.get(k);
    if (el) { old.delete(k); morph(el, nb); el = el.isConnected ? el : nb; }
    else el = nb;
    const ref = nextReal(prev ? prev.nextSibling : a.firstChild);
    if (el !== ref) a.insertBefore(el, ref || null);
    prev = el;
  });
  old.forEach(c => leave(c));
}
/* 按鈕、開關、列按下去只改顏色：套用核准類別 sm-feedback（Motion Guard：70 毫秒、只動顏色與邊框，design-system/motion.presets.css）。
   統一在這裡加（畫面上新出現的元素），各個畫面的樣板不用各寫一份；新的按鈕種類加進 FBSEL，不要再寫自己的 transition */
const FBSEL = ".ubtn,.iconbtn,.icbtn,.dx,.crow,.qa,.lfc,.tog,.trf,.hmenu button,.remember input,.almcpy,.almnew,.almacts>*,.li,.fchip,.tbx,.sbi,.ltb,.fab,.tbi,.hxb,.hsb,.dlyth,.seg button,.rng button,.tgd .chats button,.lbl:not(.form .lbl) button,.fpill,.ev button.eh,.frbtn,.fnow";
const fbMark = root => {
  if (!root || (root.nodeType !== 1 && root.nodeType !== 11)) return;
  if (root.nodeType === 1 && root.matches(FBSEL)) root.classList.add("sm-feedback");
  root.querySelectorAll(FBSEL).forEach(e => e.classList.add("sm-feedback"));
};
new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(fbMark))).observe(document.documentElement, {childList:true, subtree:true});
const LIVECLS = ["prs", "hid", "sliding", "slid", "stuck", "sm-feedback"];   // 捲動收起、按壓、滑動中的即時狀態：定時更新時保留，不中斷特效
function patch(a, b){
  if (a.hasAttribute("data-keep")) return;     /* 由程式自己控制的元素（例如滑動光圈），不要被重畫蓋掉 */
  const attrs = () => {
    const keep = LIVECLS.filter(c => a.classList.contains(c));
    for (const at of [...a.attributes]) if (!b.hasAttribute(at.name)) a.removeAttribute(at.name);
    for (const at of [...b.attributes]) if (a.getAttribute(at.name)!==at.value){
      if (at.name==="data-v") a.textContent = (parseFloat(at.value) || 0).toFixed(+b.getAttribute("data-d") || 0);   // 每 5 秒的數字：直接換成新值
      if (at.name==="class" && keep.length) {
        const val = keep.reduce((s, c) => s.split(/\s+/).includes(c) ? s : s + " " + c, at.value);
        if (a.getAttribute("class") !== val) a.setAttribute("class", val);
        continue;
      }
      a.setAttribute(at.name, at.value);
    }
    if (keep.length && !b.hasAttribute("class")) a.classList.add(...keep);
  };
  if (a.hasAttribute("data-keyed")) return keyedPatch(a, b, attrs);
  attrs();
  if (a.hasAttribute("data-v")) return;
  const ac=[...a.childNodes].filter(n=>!n._leaving), bc=[...b.childNodes];
  bc.forEach((n,i)=>{ if (ac[i]) morph(ac[i], n); else a.appendChild(n); });
  for (let i=bc.length;i<ac.length;i++) leave(ac[i]);
}
function paint(html){
  const tpl = document.createElement("template"); tpl.innerHTML = html.trim();
  fbMark(tpl.content);                         // 新的那份也先標好，跟畫面上的一樣，沒變的元素才會被整塊跳過
  const cur = $("#app .dash");
  if (cur) morph(cur, tpl.content.firstElementChild); else { $("#app").innerHTML = ""; $("#app").appendChild(tpl.content.firstElementChild); }
}
/* 毛玻璃標題列：內容的起點要留出標題列的高度（量標題列、放在那一層的 --tbh；標題列變高變矮時跟著改） */
const TBO = typeof ResizeObserver === "function" ? new ResizeObserver(es => es.forEach(e => tbhSet(e.target))) : null;
function tbhSet(b){ const s = b.parentElement; if (s) s.style.setProperty("--tbh", b.offsetHeight + "px"); }
function tbhSync(){ document.querySelectorAll("#app .scr>.tbar:not(.pagebar)").forEach(b => { tbhSet(b); if (TBO && !b._tbo) { b._tbo = 1; TBO.observe(b); } }); }
const LVRANK = {bad:0, warn:1, ok:2};
/* 其他主機傳來的資料：會直接放進畫面的數字一律轉成數字，免得被塞進網頁程式碼 */
function tidy(s){
  const n = v => +v || 0;
  if (s.cores != null) s.cores = n(s.cores);
  if (s.updates) { s.updates.total = n(s.updates.total); s.updates.security = n(s.updates.security); }
  const t = s.traffic;
  if (t) { t.reset_day = n(t.reset_day); t.days_left = n(t.days_left); t.start = String(t.start || "").replace(/[^\d-]/g, ""); t.end = String(t.end || "").replace(/[^\d-]/g, "");
    (t.daily || []).forEach(d => { d.d = String(d.d || "").replace(/[^\d\/-]/g, ""); }); }
  if (!["ok","warn","bad"].includes(s.level)) s.level = s.online ? "ok" : "bad";
  if (s.keep) { s.keep.p95 = s.keep.p95 == null ? null : n(s.keep.p95); s.keep.days = n(s.keep.days); }
  (s.events || []).forEach(e => { if (!["bad","warn","ok","info"].includes(e.kind)) e.kind = "info"; });
  return s;
}
function render(list){
  const previous = new Map(LIST.map(s => [keyOf(s), s]));
  // 更新剛完成：跳通知
  for (const s of list) {
    const old = previous.get(keyOf(s));
    if (old && old.update && old.update.running && s.update && !s.update.running) {
      const ok = s.update.last && s.update.last.ok, k = s.update.last && s.update.last.n;
      const msg = !ok ? `「${s.name}」更新失敗，可以再試一次` : k ? `「${s.name}」更新完成，裝好 ${k} 個更新 ✨` : k === 0 ? `「${s.name}」檢查完成，已經是最新的 ✨` : `「${s.name}」更新完成 ✨`;
      setTimeout(() => toast(msg, ok ? "ok" : "bad"), 400);
    }
  }
  // 有紅色（異常）或橘色（注意）告警的主機排在最前面；同一級的照原本順序
  if (list !== LIST) ORDER = list.map(keyOf);  // 原本的順序（工具的主機列不跟著告警重排，免得按到別台）；換分頁重畫時 LIST 已經排過，不能拿來當原本的順序
  list = [...list].map(tidy).sort((a, b) => LVRANK[lvOf(a)] - LVRANK[lvOf(b)]);
  LIST = list;
  const alv = LOST || list.some(s => !s.online || lvOf(s) === "bad") ? "bad" : list.some(s => lvOf(s) === "warn") || issuesOf(list).length ? "warn" : "ok";
  document.documentElement.dataset.alert = alv;
  navFix();                                       // 主機被移除了：那一層拿掉
  const tl0 = [...document.querySelectorAll("#app .mscroll.tlb")].map(sc => [sc, sc.scrollHeight - sc.scrollTop - sc.clientHeight < 48]);   // 紀錄停在最新的：新的來了照樣停在最下面
  paint(shell(list, lastStatusTime));
  tbhSync(); barTint();
  tlStick(tl0); logSelSync();
  if (TIPX) drawTip(...TIPX);
  loadStatus();
  if (HOSTGO) hostScroll();
}
/* 捲到剛點的那台（主機卡最上面對齊標題列下緣） */
function hostScroll(){
  const k = HOSTGO; HOSTGO = "";
  const el = [...document.querySelectorAll("#app .hbx")].find(x => x.dataset.key === "hb:" + k && !x.closest(".gone,.under"));
  const sc = el && el.closest(".lscroll,.mscroll"); if (!sc) return;
  const pad = parseFloat(getComputedStyle(sc).paddingTop) || 0;   // 標題列蓋在捲動區上面時，捲動區上面留的空就是標題列的高
  sc.scrollTop += (el.getBoundingClientRect().top - sc.getBoundingClientRect().top) / ZM() - pad - 8;
}
DESK.addEventListener("change", () => { applyPrefs(); closeMenu(); navFix(); if (LIST.length) render(LIST); });   // 寬窄互換：同一份位置換一種排法
/* 電腦版一次並排幾台：螢幕夠寬才放三台 */
let WIDE = 0;
addEventListener("resize", () => { const w = deskCols(); if (w !== WIDE) { WIDE = w; if (DESK.matches && LIST.length) render(LIST); } }, {passive:true});

/* ═════════ 對話框、通知 ═════════ */
/* 確認視窗：問句（標題是「？」結尾）和要小心的動作一定有「取消」；要小心的動作焦點先放在「取消」，按 Enter 不會誤按 */
function modal({icon, cls="box", title, text, input, ok="確定", cancel}){
  if (cancel === undefined) cancel = cls === "bad" || cls === "warn" || /？$/.test(title) ? "取消" : "";
  return new Promise(res => {
    const v = document.createElement("div"); v.className = "veil";
    v.innerHTML = `<div class="dialog dlga">${icon?`<div class="ico big ${cls}">${I(icon)}</div>`:""}<h3>${esc(title)}</h3>${text?`<p>${esc(text)}</p>`:""}
      ${input!==undefined?`<input class="field" maxlength="40" value="${esc(input)}">`:""}
      <div class="btns">${cancel ? `<button type="button" class="ubtn ghost" data-r="0">${esc(cancel)}</button>` : ""}<button type="button" class="ubtn ${cls === "bad" || cls === "warn" ? cls : ""}" data-r="1">${ok}</button></div></div>`;
    $("#layer").appendChild(v);
    const inp = v.querySelector("input");
    const done = r => { if (v._d) return; v._d = 1; const val = r ? (inp ? inp.value : true) : null;
      veilBye(v, () => res(val)); };
    v._esc = () => done(0);
    if (inp) { setTimeout(()=>{ inp.focus(); inp.select(); }, 60); inp.addEventListener("keydown", e => { if (e.key==="Enter") done(1); if (e.key==="Escape") done(0); }); }
    v.addEventListener("click", e => { if (e.target === v) return done(0); const b = e.target.closest("[data-r]"); if (b) done(+b.dataset.r); });
  });
}
/* 滑鼠移到曲線上：顯示那個時間點的數值 */
let TIPX = null;
function tipEls(){
  let t = $("#ctip");
  if (!t) { t = document.createElement("div"); t.id = "ctip"; t.className = ""; document.body.appendChild(t);
    const l = document.createElement("div"); l.id = "cline"; document.body.appendChild(l); }
  return [t, $("#cline")];
}
function hideTip(){ TIPX = null; const t = $("#ctip"); if (t) { t.classList.remove("show"); $("#cline").classList.remove("show"); } }
function drawTip(x, y){
  const el = document.elementFromPoint(x, y), box = el && el.closest && el.closest(".cbox");
  const svg = box && box.querySelector("svg.chart[data-cid]"), d = svg && CHD[svg.dataset.cid];
  if (!d || !d.ser[0] || !d.ser[0].data || d.ser[0].data.length < 2) return hideTip();
  TIPX = [x, y];
  const z = ZM(), b = svg.getBoundingClientRect(), r = {left:b.left/z, top:b.top/z, width:b.width/z, height:b.height/z}, f = Math.max(0, Math.min(1, (x/z - r.left) / r.width));
  const n = d.ser[0].data.length, i = Math.round(f * (n - 1)), t = d.t && d.t[i];
  const dt = t ? new Date(t * 1000) : null, hm = dt ? dt.toLocaleTimeString("zh-TW", {hour:"2-digit", minute:"2-digit", hour12:false}) : "";
  const when = !dt ? "" : RANGE === "7d" ? `${dt.getMonth()+1}/${dt.getDate()} ${hm}` : hm;
  const [tip, line] = tipEls();
  tip.innerHTML = `<div class="tt">${when}</div>` + d.ser.map(s => `<div class="tr2"><i style="background:${s.color}"></i>${esc(s.name||"")}<b class="num">${(s.f || d.fmt)((s.raw || s.data)[i] ?? 0)}</b></div>`).join("");
  const lx = r.left + f * r.width;
  line.style.cssText = `left:${lx}px;top:${r.top}px;height:${r.height}px`;
  const w = tip.offsetWidth || 150, left = lx + 14 + w > innerWidth / z - 8 ? lx - 14 - w : lx + 14;
  tip.style.left = left + "px"; tip.style.top = (r.top + 6) + "px";
  tip.classList.add("show"); line.classList.add("show");
}
document.addEventListener("pointermove", e => {
  if (e.pointerType !== "mouse") return;
  if (e.target.closest && e.target.closest(".cbox")) drawTip(e.clientX, e.clientY); else if (TIPX) hideTip();
}, {passive:true});
addEventListener("scroll", () => { if (TIPX) hideTip(); }, {passive:true});
document.addEventListener("pointerleave", hideTip);
/* 一次只放一則（跟 Telegram 安卓一樣）：新的來時舊的照原本的方式收掉再出新的，不會疊起來把舊的往上推（使用者回報會跳） */
let TOASTQ = null;
function toastOut(t){
  clearTimeout(t._t);
  if (!canAnim()) return t.remove();
  t.classList.remove("sm-toast-in"); void t.offsetWidth;
  t.classList.add("out", "sm-toast-out");
  setTimeout(()=>t.remove(), 130);
}
function toastPut(msg, type){
  const t = document.createElement("div"); t.className = `toast ${type}` + (canAnim() ? " sm-toast-in" : "");
  t.innerHTML = `${I(type==="ok"?"ok":"warn")}<span>${esc(msg)}</span>`;
  $("#toasts").appendChild(t);
  t._t = setTimeout(()=>toastOut(t), 2600);
}
function toast(msg, type="ok"){
  if (TOASTQ) { TOASTQ = [msg, type]; return; }                // 舊的正在收：收完只放最新這則
  const cur = [...$("#toasts").children].filter(t => !t.classList.contains("out"));
  if (!cur.length || !canAnim()) { cur.forEach(t => { clearTimeout(t._t); t.remove(); }); return toastPut(msg, type); }
  TOASTQ = [msg, type];
  cur.forEach(toastOut);
  setTimeout(()=>{ const [m, ty] = TOASTQ; TOASTQ = null; toastPut(m, ty); }, 140);
}
/* 工具視窗共用（DESIGN.md 第 10-1 節）：沒東西、讀取中、服務開關列、複製 */
const tNone = t => `<div class="ntst">${I("info")}<span>${t}</span></div>`;
const phr = t => (t.match(t.includes("，") ? /[^，]+，?/g : /[^→]+→?/g) || [t]).map(x => `<span class="nbk">${x}</span>`).join("");   // 換行只換在逗號後面（沒有逗號就換在箭頭後面），不會把詞切成兩半
const tLoad = (t = "讀取中…") => `<div class="abjob"><span class="spin"></span><span>${t}</span></div>`;
const tSwitch = (ic, t, sub, attrs, on, off = false) => `<div class="tcard bksch"><label class="bkon"><span class="bkat">${I(ic)}<span><b>${t}</b><small>${sub}</small></span></span><input type="checkbox" class="tog" ${attrs}${on ? " checked" : ""}${off ? " disabled" : ""}></label></div>`;
async function copyRaw(txt){
  if (navigator.clipboard?.writeText) {
    try { await navigator.clipboard.writeText(txt); return true; } catch (_) {}
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = txt;
    ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;pointer-events:none;font-size:16px";
    document.body.appendChild(ta);
    ta.focus({preventScroll:true});
    ta.select();
    ta.setSelectionRange(0, txt.length);
    const ok = document.execCommand("copy");
    ta.remove();
    return !!ok;
  } catch (_) { return false; }
}
async function copyText(txt, what){
  if (await copyRaw(txt)) { toast(`已複製${what}`); return true; }
  toast("複製不了，請長按自己選取", "bad"); return false;
}

/* ═════════ 分頁、主機整頁 ═════════ */
/* 舊的分頁代號（別的地方還會用到）：紀錄＝全部主機、設定＝設定層、工具＝這台的主機資訊 */
function setTab(k){
  const me = LIST.find(x => !x.node) || LIST[0];
  navGo(k === "log" ? "all" : k === "set" ? "set" : k === "tools" ? "tools" : "home");
}
let TABID = 0;
/* 工具、設定頁上「讀取中…」的狀態：換到那一頁時讀一次（之後自動更新不會蓋掉） */
const view = () => $("#app .dash");
function loadStatus(){
  const r = view(); if (!r || !r.querySelector("[data-ld]")) return;
  r.querySelectorAll("[data-ld]").forEach(x => x.removeAttribute("data-ld"));
  tgStatus(r); selfStatus(r); pkStatus(r); pinStatus(r); sessStatus(r); pairStatus(r); bkStatus(r); skyStatus(r);
}
let DET = "", DETX = false, DETP = false, OPENR = null;   // 舊的主機整頁：已經改成一層一層的畫面，留著給機場起降判斷
const showBack = () => document.documentElement.classList.remove("dhid");
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && !document.querySelector("#layer .veil") && !window._menu && !$("#fly") && !(e.target.matches && e.target.matches("input,textarea"))) navBack();
});
/* 改了設定：馬上套用 */
function changed(k){
  const run = () => { applyPrefs(); if (LIST.length) render(LIST); };
  if (k === "size") run();
  else if (k === "theme") {                      // 深淺模式：只有真的換了深淺才整頁淡入（避免同色切「自動」也閃一下）
    const next = (PREF.theme === "dark" || (PREF.theme === "auto" && DARKQ.matches)) ? "dark" : "light";
    if (document.documentElement.dataset.mode !== next) { run(); smOnce($("#app"), "sm-fade-in", 110); }
  }
  else if (k === "accent" || k === "tone") {   // 主題色／配色風格：只改屬性與選取態，免整頁 diff 與重查狀態
    applyPrefs();
    document.querySelectorAll(`#app [data-pref="${k}"]`).forEach(b => b.classList.toggle("on", b.dataset.val === String(PREF[k])));
    if (k === "accent") {
      const sv = document.querySelector("#app .sw-val"), lb = ACCENTS.find(x => x[0] === PREF.accent)?.[1] || (PREF.accent === "rainbow" ? "彩色" : "藍");
      if (sv) sv.innerHTML = `<i></i>${esc(lb)}`;
    }
  }
  else run();
  if (k === "refresh") restart();
  if (k === "show.weather") { if (PREF.show.weather) store(WXK, JSON.stringify({...wxMem(), deny: 0})); wxRun(); }
}
document.addEventListener("change", e => {
  const t = e.target; if (!t.closest || t.closest("#layer")) return;
  if (t.dataset.keepalive !== undefined) return keepSet(t);
  if (t.classList.contains("tog") && t.dataset.pref) { setP(t.dataset.pref, t.checked); setTimeout(() => changed(t.dataset.pref), canAnim() ? 160 : 0); }   // 等開關滑完（--sm-moderate-01 150ms）再重畫
});
/* 其他主機連不上：可以直接在網頁上改它的連線網址（例如網域、連接埠換了） */
const peerBtn = s => s.node ? `<button class="ubtn ghost sm peerfix" data-peeredit="${esc(s.node)}">${I("edit")}更改連線網址</button>` : "";
function peerModal(s){
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog"><div class="ico big theme">${I("off")}</div><h3>更改「${esc(s.name)}」的連線網址</h3>
    <p>網域或連接埠換了時用</p>
    <div class="form">
      <label>網址<input class="field" data-k="url" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://網域:9443 或 http://IP:8787" value="${esc(s.peer_url || "")}">
        </label>
      <label>密碼<input class="field" data-k="token" autocomplete="off" spellcheck="false" placeholder="沒變就留空">
        <small>那台換過密碼才要填</small></label>
      <div class="msg"></div>
    </div>
    <div class="btns"><button class="ubtn" data-save>測試並儲存</button></div></div>`;
  $("#layer").appendChild(v);
  const q = k => v.querySelector(`[data-k="${k}"]`), msg = v.querySelector(".msg"), sb = v.querySelector("[data-save]");
  let force = false, busy = false;
  const done = () => { if (v._d) return; v._d = 1; veilBye(v); };
  v._esc = done;
  q("url").addEventListener("input", () => { force = false; sb.textContent = "測試並儲存"; });
  v.addEventListener("click", async e => {
    if (e.target === v || e.target.closest("[data-r]")) return done();
    if (!e.target.closest("[data-save]") || busy) return;
    busy = true; sb.disabled = true; sb.innerHTML = `<span class="spin"></span>測試中…`; msg.className = "msg"; msg.textContent = "";
    try {
      const r = await fetch("/api/peer", {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"},
        body: JSON.stringify({name: s.node, url: q("url").value.trim(), token: q("token").value.trim(), force})});
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.ok) { toast(d.message); done(); tick(); }
      else { msg.className = "msg bad"; msg.textContent = (d.message || "儲存失敗") + (d.test_failed ? "。網址沒錯的話可按「仍然儲存」。" : "");
        if (d.test_failed) force = true; }
    } catch(err) { msg.className = "msg bad"; msg.textContent = "連線失敗，請稍後再試"; }
    busy = false; sb.disabled = false; sb.textContent = force ? "仍然儲存" : "測試並儲存";
  });
  setTimeout(() => q("url").focus(), 60);
}
/* 編輯主機：名稱＋管理後台網址 */
function hostModal(name, links){
  return new Promise(res => {
    const v = document.createElement("div"); v.className = "veil";
    const row = (x = {name:"", url:""}) => `<div class="lrow"><input class="field ln" maxlength="30" placeholder="名稱，例如 3x-ui" value="${esc(x.name)}"><input class="field lu" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://你的網域:2053/路徑/" value="${esc(x.url)}"><button type="button" class="iconbtn" data-del title="刪掉這個連結">${I("x")}</button></div>`;
    v.innerHTML = `<div class="dialog hostd"><div class="ico big theme">${I("edit")}</div><h3>編輯主機</h3>
      <div class="form">
        <label>名稱<input class="field" data-k="name" maxlength="40" value="${esc(name)}"></label>
        <div class="lbl">常用連結
          <small>例如 3x-ui 後台、n8n，會放在「工具」</small>
          <div class="lrows">${(links.length ? links : [{name:"", url:""}]).map(row).join("")}</div>
          <button type="button" class="ubtn ghost addl" data-add>＋ 新增連結</button></div>
      </div>
      <div class="btns"><button class="ubtn" data-r="1">儲存</button></div></div>`;
    $("#layer").appendChild(v);
    const box = v.querySelector(".lrows");
    const rows = () => [...box.children].filter(r => !r._leaving);
    const sync = () => reveal(v.querySelector("[data-add]"), rows().length < 6);
    const done = ok => { if (v._d) return; v._d = 1; const val = ok ? {name: v.querySelector('[data-k="name"]').value.trim(),
        links: rows().map(r => ({name: r.querySelector(".ln").value.trim(), url: r.querySelector(".lu").value.trim()})).filter(x => x.url)} : null;
      veilBye(v, () => res(val)); };
    v._esc = () => done(0);
    setTimeout(() => v.querySelector('[data-k="name"]').focus(), 60);
    v.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.matches("input")) done(1); });
    v.addEventListener("click", e => {
      if (e.target === v) return done(0);
      const b = e.target.closest("[data-r]"); if (b) return done(+b.dataset.r);
      if (e.target.closest("[data-add]")) { box.insertAdjacentHTML("beforeend", row()); const r = box.lastElementChild;
        r.querySelector(".ln").focus({preventScroll:true}); return sync(); }
      const d = e.target.closest("[data-del]");
      if (d) { const r = d.closest(".lrow");
        if (rows().length === 1) { r.querySelectorAll("input").forEach(i => i.value = ""); return; }
        r.remove(); sync(); }
    });
    sync();
  });
}
/* 有好幾個常用連結：出現小選單 */
/* 選單放在按鈕下面；下面放不下就改放上面 */
function placeMenu(m, btn, x){
  const z = ZM(), b = btn.getBoundingClientRect(), r = {left:b.left/z, right:b.right/z, top:b.top/z, bottom:b.bottom/z, width:b.width/z};
  const vw = innerWidth / z, vh = innerHeight / z, w = m.offsetWidth, h = m.offsetHeight;
  m.style.left = Math.max(8, Math.min(vw - w - 8, x(r))) + "px";
  const above = r.bottom + 8 + h > vh - 8 && r.top - 8 - h > 8;
  m.style.top = (above ? r.top - 8 - h : r.bottom + 8) + "px";
  m.style.transformOrigin = (above ? "bottom " : "top ") + (r.left + r.width / 2 - parseFloat(m.style.left)) + "px";
}
/* 紀錄（手機）：選只看哪一台主機 */
function logHostMenu(btn){
  closeMenu();
  const it = (k, l) => `<button data-logh="${esc(k)}"${LOGH === k ? ` class="on"` : ""}>${LOGH === k ? I("check") : `<span class="ckh"></span>`}<span>${l}</span></button>`;
  const m = document.createElement("div"); m.className = "lmenu hmenu hlist";
  m.innerHTML = it("", "全部主機") + LIST.map(x => it(keyOf(x), esc(x.name))).join("");
  document.body.appendChild(m);
  placeMenu(m, btn, r => r.right - m.offsetWidth);
  menuIn(m);
  window._menu = m; histMark(m);
  setTimeout(() => m.addEventListener("click", () => closeMenu()), 0);
}
function closeMenu(){
  const m = window._menu; if (!m) return; window._menu = null;
  histDrop(m);                                   // 開始關就把它那筆退掉（同一刻打開別的會直接沿用）
  if (m._by && m.contains(document.activeElement) && m._by.isConnected) try { m._by.focus({preventScroll:true}); } catch(e) {}
  if (!canAnim()) return m.remove();
  m.classList.remove("sm-menu-in"); void m.offsetWidth;
  m.classList.add("sm-menu-out");
  setTimeout(() => m.remove(), 130);             // 對齊 --sm-fast-02 (110ms) + 緩衝，不依賴 animationend
}
/* 選單打開：Sentinel Motion v2（沿 placeMenu 設好的 transform-origin，150ms 減速微縮放淡入） */
function menuIn(m){ if (canAnim()) m.classList.add("sm-menu-in"); }
addEventListener("scroll", e => { if (!(window._menu && e.target instanceof Node && window._menu.contains(e.target))) closeMenu(); }, {passive:true, capture:true});   // 選單自己裡面捲動不關
addEventListener("keydown", e => { if (e.key === "Escape") closeMenu(); });
/* ═════════ 更新哨兵本身 ═════════ */
async function selfCall(node, action, more){
  const r = await api("/api/self?node=" + encodeURIComponent(node), {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify({action, ...more})});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.message || d.error || (r.status === 404 ? "這台還是舊版，請先手動更新一次" : "讀取失敗"));
  return d;
}
const SELFST = {};
let SELFT = 0;
/* 每台的版本都讀一次（算「全部更新」要用）；換選別台時直接用剛讀到的，不用再等 */
/* mode：true＝去檢查有沒有新版；"fresh"＝重新讀一次；不給＝一分鐘內讀過就直接用 */
let SELFCHK = false;   // 按了「檢查新版」、還在問的時候
/* 有一台（或它的雲端硬碟）還在更新：存的狀態不算數，設定列還在畫面上就每 4 秒再問一次，好了自己停（不然更新完還一直轉圈） */
const selfBusy = () => LIST.some(h => { const d = h.online && SELFST[keyOf(h)]; return !!d && (!!d.running || !!(d.cloud && d.cloud.running)); });
let SELFPOLL = 0;
function selfPoll(){
  clearTimeout(SELFPOLL);
  if (selfBusy()) SELFPOLL = setTimeout(() => { if (document.hidden) return selfPoll();   // 網頁在背景先不問
    const b = view(); if (b && b.querySelector("[data-selfrow]")) selfStatus(b, "fresh"); }, 4000);
}
async function selfStatus(root, mode){
  if (!root.querySelector("[data-selfrow]")) return;
  const hosts = LIST.filter(x => x.online);
  if (mode || selfBusy() || Date.now() - SELFT > 60000 || hosts.some(h => !SELFST[keyOf(h)])) {
    const res = await Promise.all(hosts.map(h => selfCall(h.node || "", mode === true ? "check" : "status").then(d => [h, d]).catch(e => [h, {err: e.message, old: true}])));
    const n = upCount(LIST);
    res.forEach(([h, d]) => SELFST[keyOf(h)] = d); SELFT = Date.now();
    upRecount(n);
  }
  selfPaint(root); selfPoll();
}
/* 讀到的狀態換上去（字一樣就不動）：主畫面直接換，機場起降新字淡入 */
function txt(el, t){
  if (el.textContent === t) return;
  el.textContent = t;
  if (canAnim() && el.isConnected && FLYA(el)) el.animate([{opacity:0}, {opacity:1}], {duration:T.mid, easing:EASE, id:"ui"});
}
/* 記錄寫入前的原始 HTML 再比對，避免 fbMark 自動加上 sm-feedback 後，背景重整被誤判內容有變而整塊重畫閃爍 */
function putHTML(el, html){
  if (!el) return false;
  if (el._rawHtml === html) return false;
  el._rawHtml = html;
  el.innerHTML = html;
  return true;
}
/* 整塊內容換掉：只在空→有、讀取中→內容、或明確切頁（anim=true）且對話框非進場中時套 sm-tab-in，避免開啟工具或背景重整時閃爍 */
function swapHTML(el, html, anim = false, also){
  if (el._swT) { clearTimeout(el._swT); el._swT = 0; }
  const veil = el.closest(".veil");
  const hold = canAnim() && veil && veil._spinUntil && el.querySelector(".abjob") ? veil._spinUntil - performance.now() : 0;
  if (hold > 16) {
    veil._spinUntil = 0;
    el._swT = setTimeout(() => { el._swT = 0; if (el.isConnected) swapHTML(el, html, anim, also); }, hold);
    return;
  }
  if (also) also();                                          // 跟內容同一刻換的（視窗最下面的按鈕）：不會「讀取中」時按鈕先冒出來
  if (el._rawHtml === html || el.innerHTML === html) { el._rawHtml = html; return; }
  if (!canAnim() || !el.isConnected) { el._rawHtml = html; el.innerHTML = html; return; }
  if (veil && veil._spinUntil) veil._spinUntil = 0;
  if (!FLYA(el)) {
    const wasEmpty = !el.innerHTML.trim(), wasSpin = !!el.querySelector(".abjob");
    const opening = !!(veil && veil._openAt && performance.now() - veil._openAt < 260);
    el._rawHtml = html; el.innerHTML = html;
    if (html.trim() && !opening && (wasEmpty || wasSpin || anim)) smOnce(el, "sm-tab-in", 110);
    return;
  }
  const h0 = el.offsetHeight, olds = [...el.children]; el._rawHtml = html; el.innerHTML = html;
  if (!html.trim()) return;
  if (!h0) return enterBlock(el, 0);
  const h1 = el.offsetHeight, o = {duration:T.mid, easing:EASE, id:"ui"};
  // 只有真的變了的那一行淡入；包在同一個外框裡的，往裡面一層比
  const fade = (was, now) => { const same = new Set(was.map(c => c.outerHTML));
    now.forEach((c, i) => { if (same.has(c.outerHTML)) return; const p = was[i];
      if (p && p.tagName === c.tagName && p.className === c.className && p.children.length && c.children.length) return fade([...p.children], [...c.children]);
      c.animate([{opacity:0, transform:"translateY(4px)"}, {opacity:1, transform:"none"}], o); }); };
  fade(olds, [...el.children]);
  if (Math.abs(h1 - h0) > 1) el.animate([{height:h0 + "px", overflow:"hidden"}, {height:h1 + "px", overflow:"hidden"}], o);
}
/* 工具視窗：資料很快就讀到的話，一次帶著內容開出來；讀得慢才先開「讀取中」，一旦顯示至少留 260ms 等進場完再換內容。
   「讀取中」先留好高度，內容換上來視窗才不會突然長高：上次打開多高記在這個瀏覽器（vs-dlh），沒記過、開關或本數變了、寬度不一樣就用估的 h0。
   k：哪個視窗哪台主機；h0：照現在的狀態（開著沒、幾本相簿）估多高；then：開出來後要做的事 */
function mountLate(v, k, h0, then, ms = 250){
  const dlg = v.firstElementChild, sp = v.querySelector(".abjob"), sig = () => `${h0}/${dlg.offsetWidth}`;
  const mem = () => { try { return JSON.parse(store("vs-dlh")) || {}; } catch(e){ return {}; } };
  const put = () => { if (v.isConnected || v._d) return; $("#layer").appendChild(v); if (then) then(); };
  const keep = () => { if (!v.isConnected) return; const m = mem(), now = [sig(), dlg.offsetHeight]; if (String(m[k]) !== String(now)) { m[k] = now; store("vs-dlh", JSON.stringify(m)); } };
  if (!sp) { put(); return keep(); }
  let t = 0;
  const bad = () => !!v.querySelector(".msg").textContent;   // 讀不到、寫了原因：不留空的高度
  const mo = new MutationObserver(() => { if (v.contains(sp)) { if (bad()) dlg.style.minHeight = ""; return; } mo.disconnect(); clearTimeout(t); dlg.style.minHeight = ""; put(); keep(); });
  mo.observe(v, {childList:true, subtree:true});
  const wait = () => { put(); const o = mem()[k]; if (!bad()) dlg.style.minHeight = `min(${o && o[0] === sig() ? o[1] : h0}px,100%)`; if (canAnim()) v._spinUntil = performance.now() + 260; };
  if (canAnim()) t = setTimeout(wait, ms); else wait();
}
const hostOf = node => LIST.find(x => (x.node || "") === (node || "")) || {};
/* 彈窗分頁切換（每日備份、擋廣告、相簿詳細設定）：隱藏分頁 display:none 讓視窗高度自適應目前分頁，切頁套用 sm-tab-in */
function slidePane(wrap, nextKey){
  if (!wrap) return;
  const panes = [...wrap.children].filter(c => c.dataset.sw !== undefined), next = panes.find(c => c.dataset.sw === nextKey);
  if (!next) return;
  const diff = wrap._cur !== undefined && wrap._cur !== nextKey;
  wrap._cur = nextKey;
  panes.forEach(p => { const off = p !== next; p.classList.toggle("off", off); p.setAttribute("aria-hidden", off ? "true" : "false"); });
  if (diff) smOnce(next, "sm-tab-in", 110);
}
/* 顯示／收起一塊（取代直接改 hidden）：主畫面走 Sentinel Motion v2 展開 sm-reveal-in、收起 sm-fade-out；對話框剛開時靜默顯示避免雙重閃爍 */
function reveal(el, on){
  if (!el) return;
  if (on === (!el.hidden && !el._hiding)) return;
  clearTimeout(el._ht); el._ht = 0; el.classList.remove("sm-fade-out");
  el.getAnimations().forEach(a => a.cancel()); el._hiding = false; el.style.overflow = "";
  if (!canAnim() || !el.isConnected) { el.hidden = !on; return; }
  if (!FLYA(el)) {
    const veil = el.closest(".veil"), opening = !!(veil && veil._openAt && performance.now() - veil._openAt < 260);
    if (on) { el.hidden = false; if (!opening) smOnce(el, "sm-reveal-in", 220); return; }
    if (opening || el.matches("button,a") || !el.offsetHeight) { el.hidden = true; return; }
    el._hiding = true; el.classList.add("sm-fade-out");
    el._ht = setTimeout(() => { el._ht = 0; if (el._hiding) { el.hidden = true; el._hiding = false; el.classList.remove("sm-fade-out"); } }, 115);
    return;
  }
  if (on) { el.hidden = false; return enterBlock(el, 0); }
  el._hiding = true; el.style.overflow = "hidden";
  el.animate([{height:el.offsetHeight + "px", opacity:1, easing:EXIT}, {height:el.offsetHeight + "px", opacity:0, offset:.35, easing:EASE},
    {height:"0px", opacity:0, paddingTop:"0px", paddingBottom:"0px", marginTop:"0px", marginBottom:"0px"}], {duration:T.mid, easing:"linear", id:"ui"})
    .finished.then(() => { if (el._hiding) { el.hidden = true; el._hiding = false; } el.style.overflow = ""; }, () => {});
}
/* 視窗裡的提示字：新的字淡入，清空時同步清掉 _rawHtml 快取 */
function sayTo(msg, t){ t ? swapHTML(msg, `<span>${esc(t)}</span>`) : (msg._rawHtml = "", msg.textContent = ""); }
/* 哨站、雲端硬碟：跟其他設定列一樣的共用列（標題＋一行小字，按鈕在右邊）；data-sig 是內容的指紋，背景讀完只換有變的那列 */
const sigOf = t => { let h = 5381; for (let i = 0; i < t.length; i++) h = (h * 33 ^ t.charCodeAt(i)) >>> 0; return h.toString(36); };
function selfRowHtml(h){
  const d = h && SELFST[keyOf(h)], node = esc((h && h.node) || "");
  const row = (k, ic, title, sub, btn = "", more = "") => { const in_ = `${ic}<span class="lab">${title}<small>${sub}</small>${more}</span>${btn}`;
    return `<div class="li" data-key="${k}" data-selfrow="${node}" data-sig="${sigOf(in_)}">${in_}</div>`; };
  const sIc = `<span class="ico theme">${I("upd")}</span>`, upBtn = (a) => `<button class="ubtn sm" ${a}="${node}">更新</button>`;
  if (!d) return row("self", sIc, "哨站", "讀取中…");
  const spin = t => `<span class="spin"></span>${t}`;
  const st = d.running ? spin("更新中…") : SELFCHK ? spin("檢查中…") : d.old || d.supported === false ? `<span class="warn">${esc(d.err)}</span>`
    : d.has ? `<span class="new">有新版可以更新</span>` : d.err ? esc(d.err) : esc(revTxt(d) || "");
  const ch = d.has && d.changes && d.changes.length ? `<ul class="chg">${d.changes.slice(0, 5).map(c => `<li>${esc(c.split("\n")[0])}</li>`).join("")}</ul>` : "";
  let out = row("self", sIc, "哨站", st, d.has && !d.running ? upBtn("data-selfup") : "", ch);
  const c = d.cloud;
  if (c) {
    const lock = c.enc && c.enc.on ? `<span class="vlk" title="已加密">${I("lock")}</span>` : "";   // 整顆加密：小鎖頭
    const cst = c.running ? spin("更新中…") : c.has ? `<span class="new">官方有新版可以更新</span>` : c.err ? `<span class="warn">${esc(c.err)}</span>` : esc(c.version || (c.has === false ? "最新" : "還沒檢查"));
    out += row("cloud", IC("cloud", ""), "雲端硬碟", cst + lock, c.has && !c.running ? upBtn("data-cloudup") : "");
  }
  return out;
}
function selfPaint(root){
  const sum = root.querySelector(".selfsum"); if (sum) swapHTML(sum, selfSumHtml());   // 「2 項有新版」是背景讀完才冒出來的
  const first = root.querySelector("[data-selfrow]"); if (!first) return;
  const h = LIST.find(x => (x.node || "") === first.dataset.selfrow);
  if (!h || !SELFST[keyOf(h)]) return;
  const tmp = document.createElement("div"); tmp.innerHTML = selfRowHtml(h);
  const olds = [...root.querySelectorAll("[data-selfrow]")], news = [...tmp.children];
  if (olds.length === news.length && olds.every((o, i) => o.dataset.sig === news[i].dataset.sig)) return;   // 沒變就不動
  first.before(...news); olds.forEach(o => o.remove());
}
/* 背景預先讀取設定頁狀態：第一次滑到設定或點開設定視窗時已就緒，不慢半拍、整頁不跳動 */
function prewarmSet(){
  if (window._pw || SHARE || !getTok() || !LIST.length) return;
  window._pw = 1;
  const on = LIST.filter(x => x.online), self = on.some(x => !x.node);
  if (on.length && on.some(h => !SELFST[keyOf(h)])) {
    Promise.all(on.map(h => selfCall(h.node || "", "status").then(d => [h, d]).catch(e => [h, {err:e.message, old:true}]))).then(res => {
      const n = upCount(LIST);
      res.forEach(([h, d]) => SELFST[keyOf(h)] = d); SELFT = Date.now();
      upRecount(n);
      const r = view(); if (r && r.querySelector("[data-selfrow]")) selfPaint(r);
    });
  }
  tgCall({action:"status"}).then(d => { RAWCACHE.tg = d; STCACHE.tgst = {t: d.on ? "" : d.has_token ? "還沒選要傳到哪裡" : "還沒設定", b: !!d.on, on: !!d.on}; }, () => {});
  if (self) {
    if (PK_OK) pkCall("/api/passkey", {action:"list"}, 1).then(d => { RAWCACHE.pk = d; const n = d.keys && d.keys.length; STCACHE.pkst = {t: n ? "" : "還沒登記", b: n || false, on: !!n}; }, () => {});
    pinCall({action:"status"}).then(d => { RAWCACHE.pin = d; const ok = !!(d.on && !d.locked); STCACHE.pinst = {t: !d.on ? "還沒設定" : d.locked ? `輸錯太多次，暫停中（還有 ${Math.ceil(d.locked / 60)} 分鐘）` : "", b: ok, on: ok}; }, () => {});
    sessCall({action:"list"}).then(d => { RAWCACHE.sess = d; STCACHE.sessst = {t: "", b: (d.list || []).length || 1, on: false}; }, () => {});
    pairCall({action:"status"}).then(d => { RAWCACHE.pair = d; const n = (d.keys || []).length; STCACHE.pairst = {t: n ? "" : "還沒配對", b: n || false, on: n > 0}; }, () => {});
    skyCall({action:"status"}).then(d => { RAWCACHE.sky = d; STCACHE.skyst = {t: skyLine(d), b: false, on: !!d.on && !d.err}; }, () => {});
  }
}
/* jobs：[{node, kind:"self"|"cloud"}]；不給就是「全部更新」。順序（先一台別的、確定好了再其他台、這台最後）由這台主機負責跑完，
   網頁只顯示（upall_：網頁關掉、手機鎖屏也會繼續，全部有結果主機記一筆事件、傳一則 Telegram） */
async function selfUpdate(root, jobs){
  if (!jobs) { jobs = [];
    for (const h of LIST.filter(x => x.online)) { const d = SELFST[keyOf(h)], node = h.node || ""; if (!d) continue;   // 只看現在連得上的主機
      if (d.has && !d.running) jobs.push({node, kind:"self"});
      if (d.cloud && d.cloud.has && !d.cloud.running) jobs.push({node, kind:"cloud"}); } }
  const onlyCloud = jobs.every(j => j.kind === "cloud");
  const ok = await modal({icon:"upd", cls:"theme", title: onlyCloud ? "更新雲端硬碟？" : "開始更新？",
    text: onlyCloud ? "約 1 分鐘，期間暫時打不開，檔案都會保留。"
      : "約 1 分鐘，設定和檔案都會保留。", ok:"開始更新"});
  if (!ok) return;
  let d;
  try { d = await selfCall("", "run", {jobs}); }
  catch(e) { return toast(e.message, "bad"); }
  UPW.id = d.run.id; UPW.rows = []; upwTake(d.run); upvOpen();
  setTimeout(() => selfStatus(root, "fresh"), 1500);
}
/* 主機那邊的更新流程（run）：記下 id，畫在進度視窗；重新載入後接著盯 */
const UPW = (() => { let o = {}; try { o = JSON.parse(sstore("vs-upw") || "{}"); } catch(e) {}
  return {id: o.id || "", last: o.last || "", rows: Array.isArray(o.rows) ? o.rows : [], show: !!o.show, timer: 0}; })();
function upwSave(){ const {id, last, rows, show} = UPW;   // last：剛結束、結果還開在視窗上的那次（換新版重新載入後照樣顯示）
  sstore("vs-upw", id || rows.length || show ? JSON.stringify({id, last, rows, show}) : ""); }
function upwPanel(){ const b = view(); if (b && b.querySelector("[data-selfrow]")) selfStatus(b, "fresh"); }
function upwTake(run){
  (run.jobs || []).forEach(j => { const r = UPW.rows.find(x => x.k === upk(j));
    if (!r || r.st !== j.st || (r.msg || "") !== (j.msg || "")) upvSet(j, j.st, j.msg || ""); });
}
/* 全部有結果了：進度視窗開著就看視窗，關著跳一則 */
function upwDone(run){
  UPW.id = ""; UPW.last = run.id; SELFT = 0;                          // 存的版本狀態作廢：等一下換到設定就重讀
  if (!UPV) { toast(run.said || "更新好了", run.jobs.some(j => j.st !== "done") ? "bad" : "ok"); UPW.rows = []; UPW.show = false; }
  upwSave(); upwPanel(); tick();                                      // 設定面板的版本號、齒輪上的紅點馬上跟著變
}
function upwReload(msg){
  if (window._reloading) return; window._reloading = true;
  clearTimeout(UPW.timer); clearTimeout(timer);
  UPW.rows.filter(r => r.k === "|self").forEach(r => upvSet(r, "done"));
  upwSave(); if (msg) sstore("vs-upmsg", msg);
  if (UPV) return setTimeout(() => location.reload(), T.long);       // 視窗開著：先畫「好了」，整頁淡出再重新載入
  toast("哨站已更新到新版，重新載入中…");
  setTimeout(() => location.reload(), 1400);
}
function upwRun(){
  clearTimeout(UPW.timer);
  if (!UPW.id || window._reloading) return;
  UPW.timer = setTimeout(upwStep, UPV ? 1500 : 3000);                  // 進度視窗開著：問勤一點，步驟才跟得上
}
async function upwStep(){
  let d;
  try { d = await selfCall("", "status"); }
  catch(e) {                                                            // 這台正在重新啟動，連不上是正常的
    UPW.rows.filter(r => r.k === "|self" && ["dl", "inst"].includes(r.st)).forEach(r => upvSet(r, "boot"));
    return upwRun(); }
  if (window._reloading) return;
  const run = d.run;
  if (!run || run.id !== UPW.id) { UPW.id = ""; if (!UPV) UPW.rows = []; upwSave(); return; }
  upwTake(run);
  if (!run.active) return upwDone(run);
  upwRun();
}
/* 打開網頁時：主機那邊還在更新就把進度視窗打開（關掉網頁再打開會接著顯示）；這個分頁剛看著的更新結束了就顯示結果 */
async function upwResume(){
  let run = null;
  try { run = (await selfCall("", "status")).run; } catch(e) {}
  const mine = run && (run.id === UPW.id || run.id === UPW.last), um = sstore("vs-upmsg");
  sstore("vs-upmsg", "");
  if (run && (run.active || (mine && UPW.show))) {
    UPW.id = run.id; upwTake(run); upvOpen();
    if (!run.active) UPW.id = "";
    upwSave(); return upwRun();
  }
  UPW.id = UPW.last = ""; UPW.rows = []; UPW.show = false; upwSave();
  if (mine) toast(run.said || um || "更新好了", run.jobs.some(j => j.st !== "done") ? "bad" : "ok");   // 這個分頁看著的更新剛結束
  else if (um) toast(um);                                                    // 剛重新載入：說一聲換好了
}
/* ═════════ 更新進度視窗：每一項一條波浪進度條，哨兵另外標出走到哪一步 ═════════ */
const UPST = ["wait", "dl", "inst", "boot", "done"];
/* 每一步的進度條範圍（%）和慢慢往前走的快慢（毫秒）：沒有真的百分比，只在這一步的範圍裡越走越慢，不會停住也不會跳 */
const UPRG = {self:{wait:[0, 0, 1], dl:[4, 26, 5000], inst:[26, 66, 14000], boot:[66, 93, 9000]}, cloud:{dl:[4, 90, 25000]}};
const UPLB = {wait:"等第一台好", dl:"下載新版", inst:"安裝中", boot:"重新啟動", done:"好了", fail:"沒更新成功", skip:"先不更新"};
const UPSTEP = [["dl", "下載"], ["inst", "安裝"], ["boot", "重新啟動"], ["done", "完成"]];
const upk = j => (j.node || "") + "|" + j.kind;
let UPV = null;
function upvPct(r){
  if (r.st === "done" || r.st === "fail") return 100;
  const g = (UPRG[r.kind] || UPRG.self)[r.st] || [r.p || 0, r.p || 0, 1], lo = Math.max(g[0], r.p0 || 0);
  return lo + (g[1] - lo) * (1 - Math.exp(-(Date.now() - r.t) / g[2]));
}
function upvSet(j, st, msg){
  const k = j.k || upk(j); let r = UPW.rows.find(x => x.k === k);
  if (!r) { const h = LIST.find(x => (x.node || "") === (j.node || "")) || {};
    UPW.rows.push(r = {k, name: (j.kind === "cloud" ? h.name : j.name) || h.name || "主機", kind: j.kind, st: "", t: Date.now(), p0: 0}); }
  if (r.st !== st) { r.p0 = r.st ? upvPct(r) : 0; if (st === "fail") r.prev = r.st; r.st = st; r.t = Date.now(); }
  if (msg !== undefined) r.msg = msg;
  upwSave(); upvPaint();
}
function upvOpen(){
  UPW.show = true; upwSave();
  if (UPV) return upvPaint();
  const v = UPV = document.createElement("div"); v.className = "veil upv";
  v.innerHTML = `<div class="dialog upd run"><div class="uorb" aria-hidden="true"><i class="ur"></i><i class="ub"></i><i class="uc"></i>
      <span class="ug a">${I("upd")}</span><span class="ug b">${I("chk")}</span><span class="ug c">${I("bang")}</span></div>
    <h3 aria-live="polite">更新中</h3><p class="ups"></p><div class="uplist"></div>
    <div class="btns"><button class="ubtn ghost" data-r>在背景更新</button></div></div>`;
  $("#layer").appendChild(v);
  v._esc = upvClose;
  v.addEventListener("click", e => { if (e.target === v || e.target.closest("[data-r]")) upvClose(); });
  upvPaint(); v._t = setInterval(upvPaint, 600);
  upwRun();
}
function upvClose(){
  const v = UPV; if (!v || window._reloading) return;
  UPV = null; clearInterval(v._t); veilBye(v);
  UPW.show = false; if (!UPW.id) { UPW.rows = []; UPW.last = ""; }
  upwSave(); upwRun();
}
function upvPaint(){
  const v = UPV; if (!v) return;
  const dlg = v.querySelector(".dialog"), list = v.querySelector(".uplist"), rows = UPW.rows;
  const live = rows.some(r => !["done", "fail", "skip"].includes(r.st));
  const fails = rows.filter(r => r.st === "fail").length;
  const mode = live ? "run" : fails ? "bad" : "ok";
  if (!dlg.classList.contains(mode)) { dlg.classList.remove("run", "ok", "bad"); dlg.classList.add(mode); }
  txt(v.querySelector("h3"), {run:"更新中", ok:"更新完成", bad: fails < rows.length ? "有些沒更新成功" : "更新失敗"}[mode]);
  const p = v.querySelector(".ups"), say = window._reloading ? "換上新版中…" : live ? "可以關掉網頁，更新會繼續" : "";
  if (p.textContent !== say) sayTo(p, say);
  const btn = v.querySelector("[data-r]");
  txt(btn, live ? "在背景更新" : "好"); btn.disabled = !!window._reloading;
  const keys = rows.map(r => r.k).join(",");
  if (list.dataset.keys !== keys) { list.dataset.keys = keys;
    swapHTML(list, rows.map(r => `<div class="upj" data-k="${esc(r.k)}"><div class="upt"><b>${esc(r.name)}</b><small>${r.kind === "cloud" ? "雲端硬碟" : "哨站"}</small><span class="upn"></span></div>
      ${wave(0, "")}${r.kind === "self" ? `<div class="upsteps">${UPSTEP.map(([k, l]) => `<span data-s="${k}">${l}</span>`).join("")}</div>` : ""}<div class="upm" hidden></div></div>`).join("")); }
  rows.forEach(r => {
    const el = list.querySelector(`[data-k="${CSS.escape(r.k)}"]`); if (!el) return;
    el.className = "upj s-" + r.st;
    txt(el.querySelector(".upn"), UPLB[r.st] || "");
    const p = upvPct(r), w = el.querySelector(".wv");
    w.style.setProperty("--v", p.toFixed(1) + "%");
    w.style.setProperty("--k", (r.st === "wait" ? 0 : Math.max(.02, Math.min(1, p / 100))).toFixed(3));
    w.classList.toggle("b", r.st === "fail");
    const bad = r.st === "fail", at = UPST.indexOf(bad ? r.prev : r.st);      // 失敗：停在出事的那一步，那一步標紅
    el.querySelectorAll(".upsteps span").forEach(s => { const i = UPST.indexOf(s.dataset.s);
      s.classList.toggle("on", at >= 0 && (i < at || r.st === "done")); s.classList.toggle("cur", i === at && !bad && r.st !== "done"); s.classList.toggle("x", i === at && bad); });
    const m = el.querySelector(".upm"); if (r.msg) txt(m, r.msg); reveal(m, !!r.msg);
  });
}
/* ═════════ Telegram 通知設定 ═════════ */
async function tgCall(body){
  const r = await api("/api/telegram", {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify(body)});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.message || d.error || (r.status === 404 ? "這台主機還沒更新到新版" : "發生錯誤"));
  return d;
}
async function tgStatus(root){
  const el = root.querySelector(".tgst"); if (!el) return;
  try { const d = await tgCall({action:"status"}); RAWCACHE.tg = d;
    stSet(el, d.on ? "" : d.has_token ? "還沒選要傳到哪裡" : "還沒設定", !!d.on);
    el.classList.toggle("on", !!d.on);
  } catch(e) { txt(el, e.message); }
}
async function tgModal(){
  const st = RAWCACHE.tg || {};
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog tgd">${IC("bell","big")}<h3>Telegram 通知</h3>
    <p>主機有狀況時傳訊息給你</p>
    <div class="form">
      <label>① 機器人密碼<input class="field" data-k="token" autocomplete="off" spellcheck="false" placeholder="${st.has_token ? "已經設定過，不用改就留空" : "123456789:AAH…"}">
        <small>找 <b>@BotFather</b> 傳 <b>/newbot</b>，最後給你的那串就是</small></label>
      <div class="lbl">② 要傳到哪裡
        <small>先傳一句話給機器人（或在有它的群組講話），再按「自動尋找」</small>
        <button type="button" class="ubtn ghost find" data-find>${I("search")}自動尋找</button>
        <div class="chats"></div>
        <input class="field" data-k="chat" inputmode="text" autocomplete="off" placeholder="可以留空，會自動找" value="${esc(st.chat || "")}"></div>
      <div class="lbl">③ 通知保留多久
        <small>時間到自動刪掉，最多 2 天</small>
        <div class="seg keep" data-slide>${[[0,"不刪除"],[1,"1 小時"],[6,"6 小時"],[24,"1 天"],[47,"2 天"]].map(([h,l])=>`<button type="button" data-keep="${h}" class="${(+st.keep||0)===h?"on":""}">${l}</button>`).join("")}</div></div>
      <div class="msg" aria-live="polite"></div>
    </div>
    <div class="btns three"><button class="ubtn ghost" data-test>測試</button><button class="ubtn" data-save>儲存</button></div>
    <button class="linkbtn" data-off${st.on ? "" : " hidden"}>關閉 Telegram 通知</button></div>`;
  $("#layer").appendChild(v);
  const q = k => v.querySelector(`[data-k="${k}"]`), msg = v.querySelector(".msg");
  const say = (t, cls) => { sayTo(msg, t); msg.className = "msg " + (cls || ""); };
  const vals = () => ({token: q("token").value.trim(), chat: q("chat").value.trim(), keep: +((v.querySelector("[data-keep].on") || {}).dataset || {keep:0}).keep});
  let busy = false, dirty = false;
  tgCall({action:"status"}).then(d => {
    RAWCACHE.tg = d; if (v._d) return;
    q("token").placeholder = d.has_token ? "已經設定過，不用改就留空" : "123456789:AAH…";
    if (!dirty) {
      if (!q("chat").value && d.chat) q("chat").value = d.chat;
      v.querySelectorAll("[data-keep]").forEach(x => x.classList.toggle("on", +x.dataset.keep === (+d.keep || 0)));
    }
    const ob = v.querySelector("[data-off]"); if (ob) ob.hidden = !d.on;
  }, () => {});
  const run = async (btn, label, fn) => {
    if (busy) return; busy = true; const old = btn.innerHTML;
    btn.disabled = true; btn.innerHTML = `<span class="spin"></span>${label}`; say("");
    try { await fn(); } catch(e) { say(e.message, "bad"); }
    btn.disabled = false; btn.innerHTML = old; busy = false;
  };
  return new Promise(res => {
    const done = () => { if (v._d) return; v._d = 1; veilBye(v, res); };
    v._esc = done;
    v.addEventListener("click", e => {
      const t = e.target;
      if (t === v || t.closest("[data-r]")) return done();
      const f = t.closest("[data-find]");
      if (f) return run(f, "尋找中…", async () => {
        const d = await tgCall({action:"find", token: vals().token});
        const box = v.querySelector(".chats");
        swapHTML(box, d.chats.map(c => `<button type="button" data-chat="${esc(c.id)}">${esc(c.name)}</button>`).join(""));
        if (d.chats.length === 1) { q("chat").value = d.chats[0].id; box.firstChild.classList.add("on"); }
        say(d.chats.length > 1 ? `找到 ${d.chats.length} 個聊天，點一下要傳去哪裡` : `會傳到「${d.chats[0].name}」`, "ok");
      });
      const kp = t.closest("[data-keep]");
      if (kp) { dirty = true; slideSel(() => v.querySelectorAll("[data-keep]").forEach(x => x.classList.toggle("on", x === kp))); return; }
      const c = t.closest("[data-chat]");
      if (c) { dirty = true; q("chat").value = c.dataset.chat; v.querySelectorAll("[data-chat]").forEach(x => x.classList.toggle("on", x === c)); return say(""); }
      const tb = t.closest("[data-test]");
      if (tb) return run(tb, "傳送中…", async () => { const d = await tgCall({action:"test", ...vals()}); if (d.chat) q("chat").value = d.chat; say(d.message, "ok"); });
      const sb = t.closest("[data-save]");
      if (sb) return run(sb, "儲存中…", async () => { const d = await tgCall({action:"save", ...vals()}); toast(d.message); done(); });
      const ob = t.closest("[data-off]");
      if (ob) return run(ob, "關閉中…", async () => { const d = await tgCall({action:"save", off:true}); toast(d.message); done(); });
    });
    q("chat").addEventListener("input", () => { dirty = true; v.querySelectorAll("[data-chat]").forEach(x => x.classList.remove("on")); });
  });
}
/* ═════════ OpenSky 帳號（機場起降：高雄、台中的飛機靠它補） ═════════ */
async function skyCall(body){
  const r = await api("/api/opensky", {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify(body)});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.message || d.error || (r.status === 404 ? "這台主機還沒更新到新版" : "發生錯誤"));
  return d;
}
const skyLine = d => d.on ? d.err ? d.err : d.out ? `今天的次數用完了，${flyHM(d.out * 1000)} 恢復` : d.left != null ? `已設定・今天還能查 ${d.left.toLocaleString()} 次` : "已設定"
  : d.out ? `今天的次數用完了，${flyHM(d.out * 1000)} 恢復` : "還沒設定";
async function skyStatus(root){
  const el = root.querySelector(".skyst"); if (!el) return;
  try { const d = await skyCall({action:"status"}), s = skyLine(d), on = !!d.on && !d.err;
    RAWCACHE.sky = d; STCACHE.skyst = {t: s, b: false, on}; txt(el, s); el.classList.toggle("on", on); }
  catch(e) { txt(el, e.message); }
}
async function skyModal(){
  const st = RAWCACHE.sky || {};
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog skyd">${IC("sky","big")}<h3>OpenSky 帳號</h3>
    <p>填了每天可以查 4000 次（沒填 400 次）</p>
    <div class="form">
      <button type="button" class="ubtn ghost find" data-file>${I("archive")}選帳號檔（credentials.json）</button>
      <input type="file" accept=".json,application/json" hidden>
      <label>client_id<input class="field" data-k="id" autocomplete="off" spellcheck="false" value="${esc(st.id || "")}"></label>
      <label>client_secret<input class="field" data-k="secret" type="password" autocomplete="off" spellcheck="false" placeholder="${st.on ? "已經設定過" : ""}"></label>
      <div class="msg" aria-live="polite"></div>
    </div>
    <div class="btns"><button class="ubtn" data-save>儲存</button></div>
    <button class="linkbtn" data-off${st.on ? "" : " hidden"}>移除帳號</button></div>`;
  $("#layer").appendChild(v);
  const q = k => v.querySelector(`[data-k="${k}"]`), msg = v.querySelector(".msg"), file = v.querySelector("input[type=file]");
  skyCall({action:"status"}).then(d => {
    RAWCACHE.sky = d; if (v._d) return;
    if (!q("id").value && d.id) q("id").value = d.id;
    q("secret").placeholder = d.on ? "已經設定過" : "";
    const ob = v.querySelector("[data-off]"); if (ob) ob.hidden = !d.on;
  }, () => {});
  const say = (t, cls) => { sayTo(msg, t); msg.className = "msg " + (cls || ""); };
  const fill = text => {                     // 貼上或選了整個帳號檔：自動拆成兩格
    try { const j = JSON.parse(text); if (j && (j.clientId || j.client_id)) { q("id").value = j.clientId || j.client_id; q("secret").value = j.clientSecret || j.client_secret || ""; say(""); return true; } } catch(e) {}
    return false;
  };
  q("id").addEventListener("paste", e => { const t = (e.clipboardData || {}).getData ? e.clipboardData.getData("text") : ""; if (fill(t)) e.preventDefault(); });
  file.addEventListener("change", async () => { const f = file.files[0]; if (!f) return; if (!fill(await f.text())) say("這不是 OpenSky 的帳號檔", "bad"); file.value = ""; });
  let busy = false;
  const run = async (btn, label, fn) => {
    if (busy) return; busy = true; const old = btn.innerHTML;
    btn.disabled = true; btn.innerHTML = `<span class="spin"></span>${label}`; say("");
    try { await fn(); } catch(e) { say(e.message, "bad"); }
    btn.disabled = false; btn.innerHTML = old; busy = false;
  };
  return new Promise(res => {
    const done = () => { if (v._d) return; v._d = 1; veilBye(v, res); };
    v._esc = done;
    v.addEventListener("click", e => {
      const t = e.target;
      if (t === v || t.closest("[data-r]")) return done();
      if (t.closest("[data-file]")) return file.click();
      const sb = t.closest("[data-save]");
      if (sb) return run(sb, "登入中…", async () => {
        if (st.on && !q("secret").value.trim() && q("id").value.trim() === st.id) return done();
        await skyCall({action:"save", id:q("id").value.trim(), secret:q("secret").value.trim()}); toast("OpenSky 帳號已設定"); done();
      });
      const ob = t.closest("[data-off]");
      if (ob) return run(ob, "移除中…", async () => { await skyCall({action:"off"}); toast("已移除 OpenSky 帳號"); done(); });
    });
  });
}
/* 換密碼：換好後顯示新密碼給你複製，這台裝置會自動改用新密碼 */
async function newToken(node, label){
  const ok = await modal({icon:"key", cls:"warn", title:`換掉「${label}」的密碼？`,
    text:"其他裝置都會登出，要用新密碼重新登入。", ok:"換新密碼"});
  if (!ok) return;
  let d = {};
  try {
    const r = await api("/api/token?node=" + encodeURIComponent(node), {method:"POST", headers:{"X-Token":getTok()}});
    d = await r.json().catch(() => ({}));
    if (r.status === 404) return toast("那台主機還沒更新到新版，先更新再換密碼", "bad");
    if (!r.ok || !d.ok || !d.token) return toast(d.message || "換密碼失敗", "bad");
  } catch(e) { return toast("連線失敗，請稍後再試", "bad"); }
  if (!node) {
    setTok(d.sess || d.token);
    if (LIST.some(x => !x.node && x.cloud))          // 這台裝置的雲端硬碟通行證也換新
      fetch("/api/cloud-login", {method:"POST", headers:{"X-Token":getTok()}}).catch(() => {});
  }
  const cp = await modal({icon:"ok", cls:"theme", title:"已換成新密碼", input:d.token, ok:"複製密碼",
    text: node ? "這邊已記住新密碼。直接打開那台時，用新密碼登入。"
               : "請記下新密碼，其他裝置要用它重新登入。"});
  if (cp) {
    try { await navigator.clipboard.writeText(d.token); toast("已複製新密碼"); }
    catch(e) { toast("沒辦法自動複製，請手動選取密碼複製", "bad"); }
  }
}
function restart(){ clearTimeout(timer); timer = setTimeout(tick, (PREF.refresh || 5) * 1000); }
addEventListener("keydown", e => { if (e.key === "Escape") { const v = [...document.querySelectorAll("#layer .veil")].pop(); if (v && v._esc) v._esc(); } });
/* 對話框：點旁邊、Esc 都會關；右上角一個 ×（.nox 不放：選一個就關的清單、機場班機細節這種沒有標題列、× 只會壓到內容的）；要小心的動作（刪除、重開機、換密碼）另外有「取消」鈕。
   打開時記一筆瀏覽紀錄（nav.js 的 histMark），返回手勢先關最上面的視窗，不會整頁退出；
   鍵盤：焦點放進視窗、Tab 只在視窗裡面轉、關掉後回到打開它的那顆按鈕。 */
const FINEP = matchMedia("(pointer:fine)");
const FOCUSABLE = "button:not([disabled]),[href],input:not([disabled]):not([type=hidden]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex='-1'])";
let DLGID = 0;
/* 最後是不是用實體鍵盤在操作（Tab、Esc、方向鍵，或在按鈕上按 Enter／空白鍵）：手機鍵盤打字不算（2026-12-04：打過字再用返回關掉，
   下一個視窗外框會冒出藍框、後面那一列也會）。手指、滑鼠一按下就不算。只有用鍵盤時才把焦點放進按鈕、關掉後放回原本那顆 */
let KBD = false;
addEventListener("keydown", e => { if (/^(Tab|Escape|Arrow)/.test(e.key) || /^(Enter| )$/.test(e.key) && !e.target.closest("input,textarea,select,[contenteditable]")) KBD = true; }, true);
addEventListener("pointerdown", () => { KBD = false; }, true);
function dlgIn(v){
  const d = v.querySelector(".dialog"); if (!d) return;
  v._openAt = performance.now();
  v._ret = document.activeElement && document.activeElement !== document.body ? document.activeElement : null;
  d.setAttribute("role", v.classList.contains("dlga") || d.classList.contains("dlga") ? "alertdialog" : "dialog"); d.setAttribute("aria-modal", "true");
  const h = d.querySelector("h3"); if (h) { h.id = h.id || "dlgt" + (++DLGID); d.setAttribute("aria-labelledby", h.id); }
  if (!d.hasAttribute("tabindex")) d.tabIndex = -1;
  if (!d.classList.contains("nox") && (FINEP.matches || !d.classList.contains("dlga")) && !v.classList.contains("upv") && !v.classList.contains("stay") && !d.querySelector(".dx")) {
    d.insertAdjacentHTML("afterbegin", `<button type="button" class="dx" aria-label="關閉">${I("x")}</button>`);
    d.firstChild.addEventListener("click", e => { e.stopPropagation(); if (v._esc) v._esc(); });
  }
  if (!v.classList.contains("stay")) histMark(v);   // 一定要先做完的（例如換掉臨時 PIN 碼）不記，返回也關不掉
  requestAnimationFrame(() => {                   // 自己會把焦點放到輸入框的（例如改名字）不搶
    if (!v.isConnected || d.contains(document.activeElement)) return;
    const f = d.querySelector("[data-autofocus]") || (KBD && d.querySelector(".ubtn.bad,.ubtn.warn") && d.querySelector("[data-r='0']")) || d;
    try { f.focus({preventScroll:true}); } catch(e) {}
  });
}
function dlgOut(v){
  histDrop(v);
  const r = v._ret; v._ret = null;
  if (r && KBD && r.isConnected && (!document.activeElement || document.activeElement === document.body || !document.activeElement.isConnected || v.contains(document.activeElement)))
    setTimeout(() => { if (r.isConnected && !document.querySelector("#layer .veil:not(.closing)")) try { r.focus({preventScroll:true}); } catch(e) {} }, 0);
}
new MutationObserver(ms => { for (const m of ms) {
  if (m.type === "attributes") { const v = m.target; if (v.parentNode && v.parentNode.id === "layer" && v.classList.contains("veil") && v.classList.contains("closing")) dlgOut(v); continue; }
  for (const v of m.addedNodes) if (v.classList && v.classList.contains("veil")) dlgIn(v);
  for (const v of m.removedNodes) if (v.classList && v.classList.contains("veil")) dlgOut(v);
} }).observe($("#layer"), {childList:true, attributes:true, attributeFilter:["class"], subtree:true});
/* Tab 只在最上面的視窗裡轉 */
document.addEventListener("keydown", e => {
  if (e.key !== "Tab") return;
  const v = [...document.querySelectorAll("#layer .veil:not(.closing)")].pop(), d = v && v.querySelector(".dialog"); if (!d) return;
  const f = [...d.querySelectorAll(FOCUSABLE)].filter(x => x.offsetParent !== null || x === document.activeElement);
  if (!f.length) { e.preventDefault(); return d.focus(); }
  const i = f.indexOf(document.activeElement);
  if (e.shiftKey && i <= 0) { e.preventDefault(); f[f.length - 1].focus(); }
  else if (!e.shiftKey && (i === f.length - 1 || i < 0)) { e.preventDefault(); f[0].focus(); }
});

/* ═════════ 手機金鑰登入：用指紋、臉部辨識代替輸入密碼（要用 https 網址打開才能用） ═════════ */
const PK_OK = !!(window.PublicKeyCredential && window.isSecureContext && navigator.credentials);
const ub = s => Uint8Array.from(atob(String(s).replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
const bu = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const isPhone = () => /iPhone|iPad|Android/.test(navigator.userAgent);
async function pkCall(path, body, auth){
  const r = await api(path, {method:"POST", headers:{...(auth ? {"X-Token":getTok()} : {}), "Content-Type":"application/json"}, body:JSON.stringify(body)});
  const d = await r.json().catch(() => ({}));
  if (r.status === 404) throw new Error("主機還沒更新到新版，先更新再試");
  return d;
}
const pkErr = e => e && e.name === "InvalidStateError" ? `這${isPhone() ? "支手機" : "台裝置"}已經登記過了`
  : e && e.name === "NotAllowedError" ? "已取消，或等太久了" : e && e.name === "SecurityError" ? "網址不符，請用平常的網域網址打開哨站"
  : e && (e.name === "NotSupportedError" || e.name === "ConstraintError") ? `這${isPhone() ? "支手機" : "台裝置"}不支援手機金鑰，可以改用 PIN 碼`
  : e instanceof DOMException ? "沒有完成，請再試一次"                // 瀏覽器其他的錯誤訊息都是英文，不直接顯示
  : (e && e.message) || "失敗了，請再試一次";
/* 裝置的詳細型號：Chrome、Edge 可以問到手機型號、Windows／macOS 版本（Safari 問不到 iPhone 型號，只寫 iOS 幾） */
let DEVH = {};
const DEVP = (async () => { try { DEVH = (await Promise.race([navigator.userAgentData.getHighEntropyValues(["model", "platformVersion"]), new Promise(r => setTimeout(r, T.long))])) || {}; } catch(e) {} })();
function devOs(){
  const u = navigator.userAgent;
  return /iPhone|iPad/.test(u) || (/Mac/.test(u) && navigator.maxTouchPoints > 1) ? "ios" : /Android/.test(u) ? "android"
    : /Mac/.test(u) ? "mac" : /Windows/.test(u) ? "win" : /Linux|CrOS/.test(u) ? "linux" : "";
}
/* 相簿「看過的裝置」：名字寫型號（朋友那頁送來的 i.m），下面一行系統・瀏覽器・螢幕 */
function almDv(d){
  const i = d.i || {}, [n0, b0] = String(d.n || "").split("・"), m = devModel(i.m) || n0 || "裝置";
  return [d.nm ? `${d.nm}・${m}` : m, [i.os, i.br || b0, i.sc].filter(Boolean).join("・")];
}
function almIcon(d){                       // 看過的裝置照系統放圖示（iPhone、iPad、Mac 蘋果，安卓、Windows 各自的）
  const i = d.i || {}, o = String(i.os || ""), n = `${i.m || ""} ${d.n || ""}`;
  const os = /^iOS|iPadOS/.test(o) || /iPhone|iPad/.test(n) ? "ios" : /^macOS/.test(o) || /Mac/.test(n) ? "mac" : /^Android/.test(o) || /Android|SM-|Pixel/.test(n) ? "android" : /^Windows/.test(o) || /Windows/.test(n) ? "win" : "";
  return devIcon({os, dev:""});
}
function devModel(m){                       // 型號代碼換成看得懂的名字（三星 S、Z 系列換成第幾代）
  m = String(m || "").replace(/\s*Build\/.*$/, "").trim();
  if (!m || m === "K") return "";
  if (/^iPhone\b/.test(m)) return "iPhone";                  // 以前照螢幕大小猜的「iPhone 14 Pro Max～16 Plus」不準，一律只寫 iPhone
  let g;
  if ((g = /^SM-S9(\d)(\d)/.exec(m))) return `Samsung Galaxy S${22 + +g[1]}${{6:"+", 7:" Edge", 8:" Ultra"}[g[2]] || ""}`;
  if ((g = /^SM-F9(\d)/.exec(m))) return `Samsung Galaxy Z Fold${+g[1] + 1}`;
  if ((g = /^SM-F7(\d)/.exec(m))) return `Samsung Galaxy Z Flip${+g[1] + 2}`;
  if (/^SM-/.test(m)) return "Samsung Galaxy " + m.slice(3);
  if (/^Pixel/.test(m)) return "Google " + m;
  if (/^CPH\d/.test(m)) return "OPPO " + m;
  if (/^RMX\d/.test(m)) return "realme " + m;
  if (/^V2\d{3}/.test(m)) return "vivo " + m;
  if (/^XQ-/.test(m)) return "Sony Xperia " + m.slice(3);
  if (/^moto/i.test(m)) return "Motorola " + m.replace(/^motorola\s*/i, "");
  return m;
}
/* iOS 幾：iOS 26 起系統版本固定寫 18_6，Safari 看 Version/ 那個數字；其他 App、瀏覽器只有凍住的 18_6 就不寫（寫了會錯） */
function iosVer(u){
  const sv = +((/Version\/(\d+)/.exec(u) || [])[1] || 0), v = /OS (\d+)[_.](\d+)/.exec(u);
  if (sv >= 26) return String(sv);
  if (!v) return "";
  if (+v[1] === 18 && +v[2] >= 6 && sv !== 18) return "";
  return +v[1] >= 18 ? v[1] : `${v[1]}.${v[2]}`;
}
function devName(){
  const u = navigator.userAgent, os = devOs(), pf = (navigator.userAgentData || {}).platform || "";
  const ver = (os === "mac" && pf === "macOS") || (os === "win" && pf === "Windows") ? parseInt(DEVH.platformVersion || "", 10) : 0;   // 只信系統對得上的版本
  if (os === "ios") { const v = iosVer(u); return (/iPhone/.test(u) ? "iPhone" : "iPad") + (v ? `（iOS ${v}）` : ""); }
  if (os === "android") return devModel(DEVH.model) || devModel((/Android [\d.]+; ([^;)]+)/.exec(u) || [])[1]) || "Android 手機";
  if (os === "mac") return ver >= 11 ? `Mac（macOS ${ver}）` : "Mac";   // 10 是凍住的假數字
  if (os === "win") return ver ? `Windows ${ver >= 13 ? 11 : 10} 電腦` : "Windows 電腦";
  return os === "linux" ? (/CrOS/.test(u) ? "Chromebook" : "Linux 電腦") : "我的裝置";
}
/* 瀏覽器：照順序比對（App 裡打開的、各家手機內建的先，Chrome／Safari 最後） */
const BRW = [[/Line\//, "LINE"], [/Instagram/, "Instagram"], [/FBAN|FB_IAB/, "Facebook"], [/MicroMessenger/, "微信"], [/Barcelona/, "Threads"],
  [/musical_ly|BytedanceWebview|aweme/i, "抖音／TikTok"], [/Telegram/i, "Telegram"], [/ GSA\/(\d+)/, "Google App"], [/Edg(?:A|iOS)?\/(\d+)/, "Edge"],
  [/(?:OPR|OPT|OPX)\/(\d+)/, "Opera"], [/Vivaldi\/(\d+)/, "Vivaldi"], [/YaBrowser\/(\d+)/, "Yandex"], [/(?:DuckDuckGo|Ddg)\/(\d+)/, "DuckDuckGo"],
  [/SamsungBrowser\/(\d+)/, "三星瀏覽器"], [/HuaweiBrowser\/(\d+)/, "華為瀏覽器"], [/MiuiBrowser\/(\d+)/, "小米瀏覽器"], [/HeyTapBrowser\/(\d+)/, "OPPO 瀏覽器"],
  [/VivoBrowser\/(\d+)/, "vivo 瀏覽器"], [/UCBrowser\/(\d+)/, "UC 瀏覽器"], [/QQBrowser\/(\d+)/, "QQ 瀏覽器"], [/(?:Firefox|FxiOS)\/(\d+)/, "Firefox"]];
function brwOf(u, ud){                       // 回 [名字, 版本]；Brave、Edge、Opera 的辨識字可能跟 Chrome 一樣，再看 userAgentData
  for (const [re, n] of BRW) { const m = re.exec(u); if (m) return [n, m[1] || ""]; }
  const b = ((ud || {}).brands || []).find(x => /Edge|Opera|Brave|Vivaldi/.test(x.brand));
  if (b) return [b.brand.replace("Microsoft ", ""), b.version || ""];
  if (navigator.brave) return ["Brave", ""];
  const c = /(?:CriOS|Chrome)\/(\d+)/.exec(u); if (c) return ["Chrome", c[1]];
  return /Safari/.test(u) ? ["Safari", ""] : ["", ""];
}
/* 登入的裝置清單上的名字：裝置＋瀏覽器 */
function devLabel(){
  const b = brwOf(navigator.userAgent, navigator.userAgentData)[0];
  return devName() + (b ? "・" + b : "");
}
/* 廠商圖示：蘋果、安卓、Windows（舊的登入沒有記系統，照名字猜） */
const DEVI = {
  ios:'<path d="M16.4 12.7c0-2.5 2-3.7 2.1-3.8-1.2-1.7-3-1.9-3.6-2-1.5-.2-3 .9-3.8.9s-2-.9-3.3-.8c-1.7 0-3.3 1-4.2 2.5-1.8 3.1-.5 7.7 1.3 10.2.9 1.2 1.9 2.6 3.2 2.6 1.3-.1 1.8-.8 3.3-.8s2 .8 3.3.8c1.4 0 2.3-1.3 3.1-2.5 1-1.4 1.4-2.8 1.4-2.9 0 0-2.8-1.1-2.8-4.2zM14 5.2c.7-.8 1.2-2 1-3.2-1 .1-2.2.7-2.9 1.5-.6.7-1.2 1.9-1.1 3 1.1.1 2.3-.5 3-1.3z"/>',
  android:'<path fill-rule="evenodd" d="M3.5 18a8.5 8.5 0 0 1 17 0zM8.6 13.2a1.1 1.1 0 1 0 0 2.2 1.1 1.1 0 0 0 0-2.2zm6.8 0a1.1 1.1 0 1 0 0 2.2 1.1 1.1 0 0 0 0-2.2z"/><path d="M7.4 10.6 5.6 7.6m11 3 1.8-3" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
  win:'<path d="M3 5.6 10.4 4.6v6.9H3zM11.6 4.4 21 3v8.5h-9.4zM3 12.7h7.4v6.9L3 18.6zM11.6 12.7H21V21l-9.4-1.3z"/>'};
DEVI.mac = DEVI.ios;
function devRow(x){                         // 名字只放裝置，系統版本、瀏覽器、多久前用過放下面那行
  const [n, b] = String(x.dev).split("・"), m = /^(.*?)（(.+)）$/.exec(n);
  return `${esc(m ? m[1] : n)}<small>${[m && m[2], b, x.me ? "" : ago(x.seen)].filter(Boolean).map(esc).join("・")}</small>`;
}
function devIcon(x){
  const os = x.os || (/iPhone|iPad/.test(x.dev) ? "ios" : /Mac/.test(x.dev) ? "mac" : /Windows/.test(x.dev) ? "win" : /Android|Samsung|Google|OPPO|realme|vivo|Sony|Motorola/.test(x.dev) ? "android" : "");
  return `<i class="dvi ${os || "etc"}" aria-hidden="true">${DEVI[os] ? `<svg viewBox="0 0 24 24" fill="currentColor">${DEVI[os]}</svg>` : I("devices")}</i>`;
}
async function pkRegister(name){
  const b = await pkCall("/api/passkey", {action:"begin"}, 1);
  if (!b.ok) throw new Error(b.message || "沒辦法開始登記");
  const c = await navigator.credentials.create({publicKey:{
    challenge:ub(b.challenge), rp:{id:b.rp, name:"哨站"},
    user:{id:ub(b.user), name:`哨站（${b.name}）`, displayName:`哨站（${b.name}）`},
    pubKeyCredParams:[{type:"public-key", alg:-7}, {type:"public-key", alg:-257}], timeout:120000, attestation:"none",
    authenticatorSelection:{residentKey:"required", requireResidentKey:true, userVerification:"required"},
    excludeCredentials:(b.exclude || []).map(id => ({type:"public-key", id:ub(id)}))}});
  const d = await pkCall("/api/passkey", {action:"finish", name, clientDataJSON:bu(c.response.clientDataJSON),
    attestationObject:bu(c.response.attestationObject)}, 1);
  if (!d.ok) throw new Error(d.message || "登記失敗");
  return d;
}
async function pkLogin(){
  const b = await pkCall("/api/passkey-login", {action:"begin"});
  if (!b.challenge) throw new Error("主機還沒更新到新版");
  const c = await navigator.credentials.get({publicKey:{challenge:ub(b.challenge), rpId:b.rp, timeout:120000, userVerification:"required"}});
  const d = await pkCall("/api/passkey-login", {action:"finish", id:bu(c.rawId), clientDataJSON:bu(c.response.clientDataJSON),
    authenticatorData:bu(c.response.authenticatorData), signature:bu(c.response.signature), keep:REM, dev:devLabel(), os:devOs()});
  if (!d.ok || !d.token) throw new Error(d.message || "登入失敗");
  return d.token;
}
async function pkStatus(root){
  const el = root.querySelector(".pkst"); if (!el) return;
  try { const d = await pkCall("/api/passkey", {action:"list"}, 1); RAWCACHE.pk = d;
    stSet(el, d.keys && d.keys.length ? "" : "還沒登記", d.keys && d.keys.length);
    el.classList.toggle("on", !!(d.keys && d.keys.length));
  } catch(e) { txt(el, e.message); }
}
async function pkModal(){
  const v = document.createElement("div"); v.className = "veil";
  const me = isPhone() ? "這支手機" : "這台裝置";
  v.innerHTML = `<div class="dialog pkd">${IC("finger","big")}<h3>手機金鑰登入</h3>
    <p>用指紋或臉部辨識登入</p>
    <div class="form"><div class="pklist"></div>
      <label class="pkadd">幫${me}取個名字<input class="field" data-k="name" maxlength="20" value="${esc(devName())}">
        <small>最多 5 支，換密碼也照樣能用</small></label>
      <div class="msg"></div></div>
    <div class="btns"><button class="ubtn" data-add>登記${me}</button></div></div>`;
  const list = v.querySelector(".pklist"), msg = v.querySelector(".msg"), add = v.querySelector("[data-add]"), lab = v.querySelector(".pkadd");
  const day = t => { const d = new Date(t * 1000); return `${d.getMonth()+1}/${d.getDate()}`; };
  let keys = (RAWCACHE.pk && RAWCACHE.pk.keys) || [], max = (RAWCACHE.pk && RAWCACHE.pk.max) || 5, busy = false;
  const draw = init => {
    const h = keys.map(k => `<div class="pkrow"><span>${esc(k.name)}<small>${day(k.added)} 登記${k.used ? `・${day(k.used)} 用過` : "・還沒用過"}</small></span>
      <button type="button" class="iconbtn" data-del="${esc(k.id)}" data-name="${esc(k.name)}" title="刪掉這支">${I("x")}</button></div>`).join("");
    if (init) putHTML(list, h); else swapHTML(list, h);
    const full = keys.length >= max;
    lab.style.display = full ? "none" : "";
    add.disabled = full; add.textContent = full ? `已經登記滿 ${max} 支` : `登記${me}`;
  };
  if (RAWCACHE.pk) draw(true);
  $("#layer").appendChild(v);
  pkCall("/api/passkey", {action:"list"}, 1).then(d => { RAWCACHE.pk = d; if (v._d) return; keys = d.keys || []; max = d.max || 5; draw(); }, e => { if (!v._d) { msg.className = "msg bad"; msg.textContent = e.message; } });
  return new Promise(res => {
    const done = () => { if (v._d) return; v._d = 1; veilBye(v, res); };
    v._esc = done;
    v.addEventListener("click", async e => {
      if (e.target === v || e.target.closest("[data-r]")) return done();
      if (busy) return;
      const del = e.target.closest("[data-del]");
      if (del) {
        if (!await modal({icon:"finger", cls:"bad", title:`刪掉「${del.dataset.name}」？`, text:"刪掉之後，它就不能再用指紋或臉部辨識登入哨站。", ok:"刪除"})) return;
        busy = true;
        const d = await pkCall("/api/passkey", {action:"delete", id:del.dataset.del}, 1).catch(err => ({message:err.message}));
        busy = false;
        if (d.ok) { RAWCACHE.pk = d; keys = d.keys || []; draw(); toast(d.message); } else toast(d.message || "刪除失敗", "bad");
        return;
      }
      if (!e.target.closest("[data-add]")) return;
      busy = true; add.disabled = true; add.innerHTML = `<span class="spin"></span>請在${me}上確認…`; msg.className = "msg"; msg.textContent = "";
      try {
        const d = await pkRegister(v.querySelector('[data-k="name"]').value.trim());
        RAWCACHE.pk = d; keys = d.keys || []; store("vps-pk", "1"); toast(d.message);
      } catch(err) { msg.className = "msg bad"; msg.textContent = pkErr(err); }
      busy = false; draw();
    });
  });
}

/* 設定列表的狀態：設好了只在右邊放一個勾或數字，還沒設好（要你動手）才寫字 */
function stSet(el, t, b){
  const k = [...el.classList].find(c => /st$/.test(c));
  if (k) STCACHE[k] = {t, b: b || false, on: !!b};
  const li = el.closest(".li"); txt(el, t);
  let g = li && li.querySelector(".stb");
  if (!g) return;
  // 記住上次放的是什麼（瀏覽器存的勾勾圖形寫法跟 I("check") 不一樣，比 innerHTML 永遠不同，切換主機時勾勾會重播一次）
  const v = !b ? "" : b === true ? "✓" : String(b), h = b === true ? I("check") : v;
  if (g.dataset.v !== v) { g.dataset.v = v; g.innerHTML = h; g.className = "stb" + (typeof b === "number" ? " n" : ""); }
  g.hidden = !b;
}
/* ═════════ 登入的裝置：每台裝置登入後拿到自己的鑰匙，可以單獨登出一台 ═════════ */
const sessCall = body => pkCall("/api/sessions", body, 1);
async function sessStatus(root){
  const el = root.querySelector(".sessst"); if (!el) return;
  try { const d = await sessCall({action:"list"}); RAWCACHE.sess = d; stSet(el, "", (d.list || []).length || 1); }
  catch(e) { txt(el, e.message); }
}
async function sessModal(){
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog pkd">${IC("devices","big")}<h3>登入的裝置</h3>
    <div class="form"><div class="pklist"></div><div class="msg"></div></div>
    </div>`;
  const list = v.querySelector(".pklist"), msg = v.querySelector(".msg");
  let rows = (RAWCACHE.sess && RAWCACHE.sess.list) || [], busy = false;
  const draw = init => {
    const h = rows.map(x => `<div class="pkrow dvrow">${devIcon(x)}<span>${devRow(x)}</span>
      ${x.me ? `<span class="dvme">這台</span>` : `<button type="button" class="iconbtn" data-del="${esc(x.id)}" data-name="${esc(x.dev)}" title="登出這台">${I("x")}</button>`}</div>`).join("");
    if (init) putHTML(list, h); else swapHTML(list, h);
  };
  if (RAWCACHE.sess) draw(true);
  $("#layer").appendChild(v);
  sessCall({action:"list", dev:devLabel(), os:devOs()}).then(d => { RAWCACHE.sess = d; if (v._d) return; rows = d.list || []; draw(); }, e => { if (!v._d) { msg.className = "msg bad"; msg.textContent = e.message; } });
  return new Promise(res => {
    const done = () => { if (v._d) return; v._d = 1; veilBye(v, res); };
    v._esc = done;
    v.addEventListener("click", async e => {
      if (e.target === v || e.target.closest("[data-r]")) return done();
      const del = e.target.closest("[data-del]");
      if (!del || busy) return;
      if (!await modal({icon:"logout", cls:"bad", title:`登出「${del.dataset.name}」？`, text:"那台要重新登入才能再用。", ok:"登出"})) return;
      busy = true;
      const d = await sessCall({action:"del", id:del.dataset.del}).catch(err => ({message:err.message}));
      busy = false;
      if (d.ok) { RAWCACHE.sess = d; rows = d.list || []; draw(); toast(`已登出「${del.dataset.name}」`); } else toast(d.message || "登出失敗", "bad");
    });
  });
}

/* 要驗證是你本人：打亂的 PIN 碼鍵盤（主要），旁邊可以改用手機金鑰或密碼
   send(憑證) 送去主機：PIN 碼是 {pin:{nonce, proof}}、手機金鑰是簽好的資料、密碼是 {pw}；回傳主機的回覆（ok 才關），取消回傳 null */
function pinAsk({title, sub = "", icon = "pin", pin = true, passkey = false, pw = true, begin, send}){
  begin = begin || (() => pkCall("/api/pin-login", {action:"begin"}));
  return new Promise(res => {
    const v = document.createElement("div"); v.className = "veil";
    const alt = [passkey && !pin ? `<button class="linkish" data-ppk>用手機金鑰</button>` : "", pw && pin ? `<button class="linkish" data-ppw>改用密碼</button>` : ""].join("");   // 有數字鍵盤時手機金鑰是鍵盤左下那顆
    v.innerHTML = `<div class="dialog pindlg2">${IC(icon, "big")}<h3>${esc(title)}</h3>${sub ? `<p>${esc(sub)}</p>` : ""}
      <div class="ppbox"${pin ? "" : " hidden"}></div>
      <div class="form ppw"${pin ? " hidden" : ""}><input class="field" type="password" placeholder="存取密碼" autocomplete="current-password"></div>
      <div class="msg"></div>${alt ? `<div class="pplinks">${alt}</div>` : ""}
      <div class="btns"><button class="ubtn" data-ppgo>確定</button></div></div>`;
    $("#layer").appendChild(v);
    const msg = v.querySelector(".msg"), box = v.querySelector(".ppbox"), pwf = v.querySelector(".ppw"), inp = pwf.querySelector("input"), okb = v.querySelector("[data-ppgo]");
    let out = null, busy = false, pwMode = !pin;
    const done = () => { if (v._d) return; v._d = 1; veilBye(v, () => res(out)); };
    v._esc = done;
    const say = t => { msg.className = "msg bad"; sayTo(msg, t); };
    const tryIt = async (mk, onBad) => {
      if (busy) return; busy = true; pad && pad.busy(true); okb.disabled = true; sayTo(msg, "");
      let d;
      try { d = await send(await mk()); } catch(e) { d = {message: e.name === "NotAllowedError" || e.name === "AbortError" ? "" : e.message}; }
      busy = false; pad && pad.busy(false); if (pwMode) okb.disabled = false;
      if (d && d.ok) { out = d; return done(); }
      if (d && d.message) say(d.message);
      onBad && onBad();
    };
    const usePk = () => tryIt(async () => {
      const b = await pkCall("/api/passkey-login", {action:"begin"});
      const c = await navigator.credentials.get({publicKey:{challenge:ub(b.challenge), rpId:b.rp, timeout:120000, userVerification:"required"}});
      return {id:bu(c.rawId), clientDataJSON:bu(c.response.clientDataJSON), authenticatorData:bu(c.response.authenticatorData), signature:bu(c.response.signature)};
    });
    const pad = pin ? pinPad(box, {okBtn: okb, left: passkey ? {html: I("finger"), label: "用手機金鑰", on: usePk} : null,
      ok: p => tryIt(() => pinProof(p, begin).then(x => ({pin: x})), () => pad.again())}) : null;
    if (!pin) setTimeout(() => inp.focus(), 60);
    const pwGo = () => { const x = inp.value.trim(); if (!x) return inp.focus(); tryIt(async () => ({pw: x}), () => inp.select()); };
    inp.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); pwGo(); } });
    v.addEventListener("click", e => {
      if (e.target === v || e.target.closest("[data-r]")) return done();
      if (e.target.closest("[data-ppgo]") && pwMode) return pwGo();
      if (e.target.closest("[data-ppw]")) { pwMode = true; okb.disabled = false; reveal(box, false); e.target.closest(".pplinks").remove(); reveal(pwf, true); return setTimeout(() => inp.focus(), 60); }
      if (e.target.closest("[data-ppk]")) return usePk();
    });
  });
}
/* 再確認一次是你：有 PIN 碼用鍵盤，有手機金鑰可以用金鑰，不然打密碼；確認過 5 分鐘內不用再問 */
async function recheckAsk(go){
  const has = await pkCall("/api/passkey-login", {action:"has"}).catch(() => ({}));
  const out = await pinAsk({title: "先確認是你", sub: has.pin ? "輸入現在的 PIN 碼" : "", icon: "key", pin: !!has.pin, passkey: PK_OK && !!has.has,
    send: async a => {
      const r = await go(a);
      if (r.status === 403) { const d = await r.clone().json().catch(() => ({})); if (d.recheck) return {message: d.message}; }
      return {ok: true, r};
    }});
  return out && out.r;
}
/* ═════════ PIN 碼登入：4～8 位數字，同一來源連續輸錯 5 次會暫停 15 分鐘 ═════════ */
const pinCall = body => pkCall("/api/pin", body, 1);
async function pinStatus(root){
  const el = root.querySelector(".pinst"); if (!el) return;
  try { const d = await pinCall({action:"status"});
    RAWCACHE.pin = d;
    stSet(el, !d.on ? "還沒設定" : d.locked ? `輸錯太多次，暫停中（還有 ${Math.ceil(d.locked / 60)} 分鐘）` : "", !!(d.on && !d.locked));
    el.classList.toggle("on", !!d.on && !d.locked);
  } catch(e) { txt(el, e.message); }
}
/* force：還在用安裝時給的臨時 PIN 碼，換好才能用（關不掉、沒有「關閉 PIN 碼」） */
function pinModal(force){
  const st = RAWCACHE.pin || {};
  const v = document.createElement("div"); v.className = "veil" + (force ? " stay" : "");
  v.innerHTML = `<div class="dialog pindlg2">${IC("pin","big")}<h3>${force ? "換掉臨時 PIN 碼" : st.on ? "換一組 PIN 碼" : "設定 PIN 碼"}</h3>
    <p data-t>輸入 4～8 位數字</p><div class="ppbox"></div><div class="msg"></div>
    <div class="btns">${!force ? `<button class="ubtn ghost" data-off${st.on ? "" : " hidden"}>關閉 PIN 碼</button>` : ""}<button class="ubtn" data-ppgo>確定</button></div></div>`;
  $("#layer").appendChild(v);
  const msg = v.querySelector(".msg"), tip = v.querySelector("[data-t]");
  pinCall({action:"status"}).then(d => {
    RAWCACHE.pin = d;
    if (v._d || force) return;
    txt(v.querySelector("h3"), d.on ? "換一組 PIN 碼" : "設定 PIN 碼");
    const ob = v.querySelector("[data-off]"); if (ob) ob.hidden = !d.on;
  }, () => {});
  return new Promise(res => {
    let busy = false, first = "";
    const done = () => { if (v._d) return; v._d = 1; veilBye(v, res); };
    if (!force) v._esc = done;
    const bad = t => { msg.className = "msg bad"; sayTo(msg, t); };
    const pad = pinPad(v.querySelector(".ppbox"), {okBtn: v.querySelector("[data-ppgo]"), ok: async p => {      // 先輸入一次，鍵盤重新打亂再輸入一次；PIN 碼在這裡算好雜湊才送出
      if (!first) {
        if (pinWeak(p)) { bad("這組太好猜了，換一組吧"); return pad.again(); }
        first = p; sayTo(msg, ""); txt(tip, "再輸入一次"); return pad.again();
      }
      if (p !== first) { first = ""; txt(tip, "輸入 4～8 位數字"); bad("兩次輸入的不一樣，請重新輸入"); return pad.again(); }
      busy = true; pad.busy(true);
      const d = await pinMake(p).then(x => pinCall({action:"set", pin:x})).catch(e => ({message:e.message}));
      busy = false; pad.busy(false);
      if (d.ok) { RAWCACHE.pin = {on:true, locked:0}; toast(d.message); done(); } else { first = ""; txt(tip, "輸入 4～8 位數字"); bad(d.message || "設定失敗"); pad.again(); }
    }});
    v.addEventListener("click", async e => {
      if (!force && (e.target === v || e.target.closest("[data-r]"))) return done();
      if (busy) return;
      if (e.target.closest("[data-off]")) {
        busy = true;
        const d = await pinCall({action:"off"}).catch(err => ({message:err.message}));
        busy = false;
        if (d.ok) { RAWCACHE.pin = {on:false, locked:0}; toast(d.message); done(); } else bad(d.message || "關閉失敗");
      }
    });
  });
}

/* ═════════ 配對暗號：新主機產生暗號，主要主機貼上就加進來（暗號用一次就失效，每台各有自己的連線鑰匙） ═════════ */
const pairCall = body => pkCall("/api/pair-admin", body, 1);
const pairDay = t => { const d = new Date(t * 1000); return `${d.getMonth()+1}/${d.getDate()}`; };
async function pairStatus(root){
  const el = root.querySelector(".pairst"); if (!el) return;
  try { const d = await pairCall({action:"status"}), n = (d.keys || []).length;
    RAWCACHE.pair = d;
    stSet(el, n ? "" : "還沒配對", n);
    el.classList.toggle("on", n > 0);
  } catch(e) { txt(el, e.message); }
}
function pairModal(){
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog pkd pairdlg">${IC("link","big")}<h3>配對暗號</h3>
    <p>在主要主機按「新增主機」，貼上暗號</p>
    <div class="form"><div class="pklist"></div><div class="pcode"></div><div class="msg"></div></div>
    <div class="btns"><button class="ubtn" data-gen>產生暗號</button></div></div>`;
  $("#layer").appendChild(v);
  const list = v.querySelector(".pklist"), box = v.querySelector(".pcode"), msg = v.querySelector(".msg"), gen = v.querySelector("[data-gen]");
  let keys = (RAWCACHE.pair && RAWCACHE.pair.keys) ? [...RAWCACHE.pair.keys] : [], code = "", busy = false;
  const draw = init => {
    const lh = keys.map(k => `<div class="pkrow"><span>${esc(k.name)}<small>${pairDay(k.t)} 配對${k.seen ? `・${ago(k.seen).replace(/\d$/, "$& ")}連過` : ""}</small></span>
      <button type="button" class="iconbtn" data-del="${esc(k.id)}" data-name="${esc(k.name)}" title="解除配對">${I("x")}</button></div>`).join("");
    const bh = code ? `<div class="codebox" data-x><code>${esc(code)}</code><button type="button" class="ubtn sm" data-cp>複製</button></div>
      <small>24 小時內有效，用一次就失效</small>` : "";
    if (init) { putHTML(list, lh); putHTML(box, bh); } else { swapHTML(list, lh); swapHTML(box, bh); }
    gen.textContent = code ? "重新產生" : "產生暗號";
  };
  if (keys.length) draw(true);
  // 暗號貼到主要主機、配對好了：這台改成被監看，重新載入換成被監看的那一頁
  let watch = 0;
  const check = async () => {
    const d = await pairCall({action:"status"}).catch(() => null);
    if (!d || v._d) return;
    RAWCACHE.pair = d;
    const n = (d.keys || []).find(k => !keys.some(x => x.id === k.id));
    if (!n) return;
    clearInterval(watch); toast(`已和「${n.name}」配對好了`);
    if (LIST.length > 1) { keys = d.keys; code = ""; return draw(); }   // 這台自己也在看別台：不會被監看，留在這裡
    setTimeout(() => location.reload(), 1400);
  };
  return new Promise(res => {
    const done = () => { if (v._d) return; v._d = 1; clearInterval(watch); veilBye(v, res); };
    v._esc = done;
    pairCall({action:"status"}).then(d => {
      RAWCACHE.pair = d;
      if (v._d) return;
      keys = d.keys || []; draw();
    }, e => { if (!v._d) { msg.className = "msg bad"; msg.textContent = e.message; } });
    v.addEventListener("click", async e => {
      if (e.target === v || e.target.closest("[data-r]")) return done();
      if (busy) return;
      if (e.target.closest("[data-cp]")) {
        try { await navigator.clipboard.writeText(code); toast("已複製暗號"); }
        catch(err) { const r = document.createRange(); r.selectNodeContents(box.querySelector("code")); getSelection().removeAllRanges(); getSelection().addRange(r);
          toast("請手動複製選取的暗號", "bad"); }
        return;
      }
      const del = e.target.closest("[data-del]");
      if (del) {
        if (!await modal({icon:"link", cls:"bad", title:`解除「${del.dataset.name}」的配對？`, text:"那台就看不到這台了。", ok:"解除"})) return;
        busy = true;
        const d = await pairCall({action:"revoke", id:del.dataset.del}).catch(err => ({message:err.message}));
        busy = false;
        if (d.ok) { keys = d.keys || []; RAWCACHE.pair = {keys}; draw(); toast(d.message); } else toast(d.message || "解除失敗", "bad");
        return;
      }
      if (!e.target.closest("[data-gen]")) return;
      busy = true; gen.disabled = true; msg.className = "msg"; msg.textContent = "";
      const d = await pairCall({action:"code", url: location.origin + location.pathname.replace(/\/(index\.html)?$/, "")}).catch(err => ({message:err.message}));
      busy = false; gen.disabled = false;
      if (d.ok) { code = d.code; draw(); clearInterval(watch); watch = setInterval(check, 3000); }
      else { msg.className = "msg bad"; msg.textContent = d.message || "產生失敗"; }
    });
  });
}
async function rmHost(node, name){
  if (!await modal({icon:"trash", cls:"bad", title:`移除「${name}」？`, text:"會同時解除配對，要加回來得重新配對。", ok:"移除"})) return;
  const d = await pkCall("/api/peer", {action:"remove", name:node}, 1).catch(err => ({message:err.message}));
  if (!d.ok) return toast(d.message || "移除失敗", "bad");
  toast(`已移除「${name}」`);
  return tick();
}
/* 重新開機：先傳驗證碼到 Telegram，輸入對了才重開（沒設定 Telegram 就輸入那台的密碼或 PIN 碼） */
function rebootModal(node, name){
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog"><div class="ico big warn">${I("power")}</div><h3>重新開機「${esc(name)}」？</h3>
    <p data-t>要先確認是你本人</p>
    <div class="form" hidden><input class="field" data-k="code" autocomplete="one-time-code" autocapitalize="off" spellcheck="false"><div class="msg"></div></div>
    <div class="btns"><button type="button" class="ubtn ghost" data-r="0">取消</button><button class="ubtn warn" data-go>繼續</button></div></div>`;
  $("#layer").appendChild(v);
  const form = v.querySelector(".form"), inp = v.querySelector("input"), msg = v.querySelector(".msg"), go = v.querySelector("[data-go]"), txt = v.querySelector("[data-t]");
  const call = body => pkCall("/api/reboot" + (node ? "?node=" + encodeURIComponent(node) : ""), body, 1).catch(err => ({message:err.message}));
  let busy = false, asked = false;
  const done = () => { if (v._d) return; v._d = 1; veilBye(v); };
  v._esc = done;
  const wait = t => { busy = true; go.disabled = true; go.innerHTML = `<span class="spin"></span>${t}`; msg.className = "msg"; msg.textContent = ""; };
  const say = (t, bad) => { msg.className = "msg" + (bad ? " bad" : ""); sayTo(msg, t); };
  const ask = async () => {
    wait("傳送中…");
    const d = await call({action:"ask"});
    busy = false; go.disabled = false; go.textContent = asked ? "重新開機" : "繼續";
    if (!d.ok) { reveal(form, true); return say(d.message || "傳送失敗", 1); }
    asked = true; go.textContent = "重新開機"; reveal(form, true);
    if (d.mode === "pw") { txt.innerHTML = `沒設定 Telegram，請輸入這台的密碼 <a href="#" data-rpin>用 PIN 碼</a>`; inp.type = "password"; inp.placeholder = "密碼"; }
    else { txt.innerHTML = `請輸入 Telegram 收到的驗證碼 <a href="#" data-again>重傳</a>`; inp.inputMode = "numeric"; inp.maxLength = 6; inp.placeholder = "6 位數驗證碼"; say(d.message); }
    inp.value = ""; setTimeout(() => inp.focus(), 60);
  };
  const nq = node ? "?node=" + encodeURIComponent(node) : "";
  const begin = () => pkCall("/api/pin" + nq, {action:"begin"}, 1);
  const boot = async () => {
    let code = inp.value.trim();
    if (!code) return inp.focus();
    wait("重新開機中…");
    if (inp.type === "password" && /^\d{4,8}$/.test(code)) code = await pinProof(code, begin).catch(e => ({err: e.message}));   // 打的是 PIN 碼：一樣不原樣送出
    const d = code.err ? {message: code.err} : await call({action:"go", code});
    busy = false; go.disabled = false; go.textContent = "重新開機";
    if (d.ok) { toast(`「${name}」正在重新開機`); done(); } else { say(d.message || "沒有成功", 1); inp.select(); }
  };
  inp.addEventListener("input", () => { if (inp.inputMode === "numeric") inp.value = inp.value.replace(/\D/g, ""); });
  inp.addEventListener("keydown", e => { if (e.key === "Enter" && !busy) { e.preventDefault(); boot(); } });
  v.addEventListener("click", e => {
    if (e.target === v || e.target.closest("[data-r]")) return done();
    if (e.target.closest("[data-again]")) { e.preventDefault(); if (!busy) ask(); return; }
    if (e.target.closest("[data-rpin]")) {          // 用 PIN 碼：打亂的數字鍵盤，對了就直接重新開機
      e.preventDefault();
      return pinAsk({title: `重新開機「${name}」`, pw: false, begin, send: c => call({action:"go", code:c.pin})})
        .then(d => { if (d) { toast(`「${name}」正在重新開機`); done(); } });
    }
    if (e.target.closest("[data-go]") && !busy) asked ? boot() : ask();
  });
}
/* 遠端下載：貼上連結，主機直接下載到它的雲端硬碟「下載」資料夾；開著時每秒更新進度（只改有變的地方，不整塊重畫） */
/* 遠端下載清單：照副檔名放圖示（影片、音樂、圖片、壓縮檔、文件、其他） */
const DLK = {video:ICONS["file-video"], audio:ICONS.music, image:ICONS.photo, zip:ICONS["file-zip"], doc:ICONS["file-doc"], file:ICONS.file};   // 遠端下載清單的檔案種類（共用圖示系統）
const dlKind = (n, a) => { const e = ((String(n).split(/[?#]/)[0].match(/\.([a-z0-9]{1,5})$/i) || [])[1] || "").toLowerCase();
  return a || /^(mp3|m4a|flac|wav|aac|ogg|opus)$/.test(e) || /soundcloud/i.test(n) ? "audio"
    : /^(mp4|mkv|webm|mov|avi|m4v|ts|flv)$/.test(e) || /youtu|bilibili|xiaohongshu|xhslink|douyin|tiktok|instagram|threads|kuaishou|weibo/i.test(n) ? "video"
    : /^(jpe?g|png|gif|webp|heic|avif|bmp)$/.test(e) || /pinterest|pin\.it/i.test(n) ? "image"
    : /^(zip|rar|7z|gz|tgz|xz|bz2|tar|iso|dmg|apk|deb)$/.test(e) ? "zip" : /^(pdf|docx?|xlsx?|pptx?|txt|epub|csv)$/.test(e) ? "doc" : "file"; };
function dlModal(node, name){
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog tdlg dld"><div class="thead">${IC("dl", "")}<div class="thead-t"><h3>遠端下載</h3><p>${esc(name)}・存到雲端硬碟「下載」<span class="dlroom"></span></p></div><span class="tbadge dlbdg"></span></div>
    <div class="form"><div class="dlnew"><input class="field" data-k="url" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="貼上檔案網址或影音分享文字"><button class="ubtn sm" data-go>下載</button></div>
      <label class="dlopt"><span>只抓聲音（MP3）</span><input type="checkbox" class="tog" data-dlaud aria-label="只抓聲音"></label>
      <div class="msg"></div>
      <div class="dlbar" hidden><span class="dlsum"></span><button type="button" class="linkish" data-dlclean hidden>清除已完成</button></div>
      <div class="dllist">${tLoad()}</div>
      <div class="dlnone" hidden>${tNone("還沒有下載；檔案網址或 YouTube、B 站、小紅書、抖音、IG、TikTok 的分享文字都可以貼")}</div>
      <div class="tcard dlyt" hidden><button type="button" class="dlyth" data-yt>${I("key")}<span class="dlytl"><b>影音網站登入資料</b><small class="dlyts"></small></span>${CHEV}</button>
        <div class="dlck" hidden><textarea class="field pfield" rows="3" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="貼上 cookies.txt 的內容"></textarea>
          <small>被網站擋住時才會用到；建議使用備用帳號；不同網站可分開貼上</small>
          <div class="dlnew"><button type="button" class="ubtn sm ghost" data-ckdel>清除</button><button type="button" class="ubtn sm" data-cksave>儲存</button></div></div></div></div>
    </div>`;
  const inp = v.querySelector("input[data-k=url]"), aud = v.querySelector("[data-dlaud]"), msg = v.querySelector(".msg"), go = v.querySelector("[data-go]"), list = v.querySelector(".dllist"), room = v.querySelector(".dlroom"), bdg = v.querySelector(".dlbdg");
  const bar = v.querySelector(".dlbar"), sum = v.querySelector(".dlsum"), clean = v.querySelector("[data-dlclean]"), empty = v.querySelector(".dlnone");
  const call = body => pkCall("/api/download" + (node ? "?node=" + encodeURIComponent(node) : ""), body, 1).catch(err => ({message:err.message}));
  const say = (t, bad) => { msg.className = "msg" + (bad ? " bad" : ""); sayTo(msg, t); };
  const left = s => s < 60 ? `${Math.max(1, Math.round(s))} 秒` : s < 3600 ? `${Math.round(s / 60)} 分鐘` : `${(s / 3600).toFixed(1)} 小時`;
  const stOf = j => j.st === "wait" ? j.err || "排隊中"
    : j.st === "ok" ? (j.n_all ? `下載完成・共 ${j.n_all} 個・${size(j.total)}` : `下載完成・${size(j.total)}`)
    : j.st === "bad" ? j.err || "沒有成功"
    : j.n_all ? `${j.n_ok || 0}/${j.n_all} 張${j.bps ? `・${rate(j.bps)}` : ""}`
    : j.total ? `${Math.floor(j.done / j.total * 100)}%${j.bps ? `・${rate(j.bps)}・剩 ${left((j.total - j.done) / j.bps)}` : `・共 ${size(j.total)}`}`
    : `${size(j.done)}${j.bps ? `・${rate(j.bps)}` : ""}`;
  let timer = 0, busy = false, lastList = [];
  const ck = "dl:" + (node || "");
  const draw = d => {
    if (!d || !Array.isArray(d.list)) return;
    TOOLCACHE[ck] = d;
    lastList = d.list;
    const sp = list.querySelector(".abjob"); if (sp) sp.remove();
    if (!d.cloud) { inp.disabled = go.disabled = true; say("這台沒有雲端硬碟", 1); }
    room.textContent = d.cloud ? `・可用 ${size(d.room)}` : "";   // 可用空間寫在標題第二行；右邊膠囊只放進行中、失敗（DESIGN 10-1）
    const yt = d.yt || {}, ys = v.querySelector(".dlyt");
    reveal(ys, !!(yt.tool || yt.parser));
    ys.querySelector(".dlyts").textContent = `${yt.cookies ? "已設定" : "未設定"}${yt.parser ? "・解析器已開" : ""}${yt.warp ? "・WARP 已開" : ""}`;
    const nRun = d.list.filter(j => j.st === "run" || j.st === "wait").length;
    const nOk = d.list.filter(j => j.st === "ok").length;
    const nBad = d.list.filter(j => j.st === "bad").length;
    bar.hidden = !d.list.length;
    empty.hidden = !d.cloud || !!d.list.length;
    if (d.list.length) {
      sum.textContent = [nRun ? `進行中 ${nRun}` : "", nOk ? `已完成 ${nOk}` : "", nBad ? `失敗 ${nBad}` : ""].filter(Boolean).join("・");
      clean.hidden = !nOk;
    }
    const [bt, bc] = nRun ? [`進行中 ${nRun}`, "act"] : nBad ? [`失敗 ${nBad}`, "bad"] : ["", ""];
    bdg.textContent = bt; bdg.className = "tbadge dlbdg" + (bc ? " " + bc : "");
    const seen = new Set();
    d.list.forEach((j, i) => {
      seen.add(j.id);
      let r = list.querySelector(`[data-id="${CSS.escape(j.id)}"]`);
      if (!r) {
        r = document.createElement("div"); r.className = "dlrow"; r.dataset.id = j.id;
        r.innerHTML = `<i class="dlk"></i><span><b></b><small></small><div class="track"><div class="fill"></div></div></span>
          <button type="button" class="iconbtn" data-retry title="重新下載">${I("upd")}</button><button type="button" class="iconbtn" data-del>${I("x")}</button>`;
        r._new = 1;
      }
      const now = [...list.children].filter(x => !x._leaving);
      if (now[i] !== r) list.insertBefore(r, now[i] || null);
      r._new = 0;
      const set = (el, t) => { if (el.textContent !== t) el.textContent = t; };
      set(r.querySelector("b"), j.name || j.label || "檔案");
      const fk = j.n_all ? "image" : dlKind(j.name || j.url || "", j.audio), ki = r.querySelector(".dlk");
      if (ki.dataset.k !== fk) { ki.dataset.k = fk; ki.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${DLK[fk]}</svg>`; }
      r.querySelector("b").title = j.url || "";
      set(r.querySelector("small"), stOf(j));
      r.className = "dlrow " + j.st;
      const tr = r.querySelector(".track"), run = j.st === "run" || j.st === "wait", indet = run && (j.st === "wait" || (!j.total && !j.n_all));
      tr.classList.toggle("indet", indet);
      reveal(tr, run);
      if (run) {
        const pct = j.n_all ? Math.max(2, (j.n_ok || 0) / j.n_all * 100) : j.total ? Math.max(2, j.done / j.total * 100) : 35;
        const fl = r.querySelector(".fill");
        if (indet) fl.style.removeProperty("--k"); else fl.style.setProperty("--k", (pct / 100).toFixed(4));
      }
      const rb = r.querySelector("[data-retry]");
      rb.hidden = j.st !== "bad";
      r.querySelector("[data-del]").title = run ? "取消下載" : "從清單拿掉（檔案不會刪）";
    });
    [...list.children].forEach(r => { if (!seen.has(r.dataset.id)) r.remove(); });
    clearTimeout(timer);
    if (!v._d) timer = setTimeout(load, d.list.some(j => j.st === "run" || j.st === "wait") ? 1000 : 5000);
    if (sp && v.isConnected) smOnce(d.list.length ? list : empty, "sm-tab-in", 110);
  };
  const load = async () => { const d = await call({action:"list"}), hold = (v._spinUntil || 0) - performance.now(); if (hold > 16) await new Promise(r => setTimeout(r, hold)); if (!v._d) { if (d.list) draw(d); else { say(d.message || d.error || "讀取失敗", 1); timer = setTimeout(load, 5000); } } };
  return new Promise(res => {
    const done = () => { if (v._d) return; v._d = 1; clearTimeout(timer); veilBye(v, res); };
    v._esc = done;
    const add = async () => {
      const url = inp.value.trim();
      if (!url) return inp.focus();
      busy = true; go.disabled = true; say("");
      const d = await call({action:"add", url, audio: !!aud.checked});
      busy = false; go.disabled = false;
      if (d.ok) { inp.value = ""; } else say(d.message || "沒有成功", 1);
      draw(d);
    };
    inp.addEventListener("keydown", e => { if (e.key === "Enter" && !busy) { e.preventDefault(); add(); } });
    v.addEventListener("click", async e => {
      if (e.target === v || e.target.closest("[data-r]")) return done();
      if (e.target.closest("[data-go]") && !busy) return add();
      if (e.target.closest("[data-dlclean]") && !busy) {
        const oks = lastList.filter(j => j.st === "ok"); if (!oks.length) return;
        busy = true; clean.disabled = true;
        let last = null;
        for (const j of oks) last = await call({action:"stop", id:j.id});
        busy = false; clean.disabled = false;
        if (last && last.list) draw(last);
        toast("已清除完成的紀錄");
        return;
      }
      if (e.target.closest("[data-yt]")) {
        e.preventDefault();
        const ck = v.querySelector(".dlck"), on = ck.hidden || ck._hiding;
        v.querySelector(".dlyt").classList.toggle("open", on);
        reveal(ck, on);
        if (on) ck.querySelector("textarea").focus({preventScroll:true});
        return;
      }
      const cs = e.target.closest("[data-cksave],[data-ckdel]");
      if (cs) {
        const ta = v.querySelector(".dlck textarea"), text = cs.matches("[data-ckdel]") ? "" : ta.value.trim();
        if (!text && cs.matches("[data-cksave]")) return ta.focus();
        const d = await call({action:"cookies", text});
        if (d.ok) { say(""); toast(d.message || "存好了"); } else say(d.message || "沒有成功", 1);   // 成功跳通知、出錯寫在視窗裡
        if (d.ok) { ta.value = ""; v.querySelector(".dlyt").classList.remove("open"); reveal(v.querySelector(".dlck"), false); }
        return draw(d);
      }
      const row = e.target.closest(".dlrow"), del = e.target.closest("[data-del]"), re = e.target.closest("[data-retry]");
      if (!row || !(del || re)) return;
      const d = await call({action: re ? "retry" : "stop", id: row.dataset.id});
      if (!d.ok) say(d.message || "沒有成功", 1);
      draw(d);
    });
    if (TOOLCACHE[ck]) draw(TOOLCACHE[ck]);
    mountLate(v, ck, 310, () => { if (!matchMedia("(hover:none)").matches) setTimeout(() => inp.focus(), 60); });   // 手機不自動跳出鍵盤
    load();
  });
}
async function addHostModal(){
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog">${IC("link","big")}<h3>新增主機</h3>
    <p>貼上新主機的配對暗號</p>
    <div class="form"><textarea class="field pfield" data-k="code" rows="3" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="VS-…"></textarea>
      <small>裝好時會顯示，或到它的「設定 → 主機維護 → 配對暗號」</small><div class="msg"></div></div>
    <div class="btns"><button class="ubtn" data-go>連接</button></div></div>`;
  $("#layer").appendChild(v);
  const inp = v.querySelector("textarea"), msg = v.querySelector(".msg"), go = v.querySelector("[data-go]");
  let busy = false;
  const done = () => { if (v._d) return; v._d = 1; veilBye(v); };
  v._esc = done;
  const send = async () => {
    const code = inp.value.trim();
    if (!code) return inp.focus();
    busy = true; go.disabled = true; go.innerHTML = `<span class="spin"></span>連接中…`; msg.className = "msg"; msg.textContent = "";
    const d = await pkCall("/api/peer", {action:"add", code}, 1).catch(err => ({message:err.message}));
    busy = false; go.disabled = false; go.textContent = "連接";
    if (d.ok) { toast(d.message); done(); tick(); } else { msg.className = "msg bad"; msg.textContent = d.message || "連接失敗"; }
  };
  inp.addEventListener("keydown", e => { if (e.key === "Enter" && !busy) { e.preventDefault(); send(); } });
  v.addEventListener("click", e => {
    if (e.target === v || e.target.closest("[data-r]")) return done();
    if (e.target.closest("[data-go]") && !busy) send();
  });
  setTimeout(() => inp.focus(), 60);
}

/* ═════════ Oracle 防回收：免費主機太閒會被收回，每天固定時段把處理器補到門檻以上 ═════════ */
function keepLine(k){
  if (!k.on) return `<small>已關閉</small>`;
  if (k.p95 == null) return `<small>收集資料中</small>`;
  const low = k.p95 < 20 && k.days >= 2;
  const dd = Math.min(7, Math.max(1, Math.ceil(k.days)));   // 長條 0～50%，直線是 20% 的門檻
  return `<small class="kpst${low ? " bad" : ""}" title="${dd} 天處理器 ${k.p95}%・門檻 20%"><span class="kpb" style="--k:${Math.min(1, k.p95 / 50).toFixed(3)}"><i></i><u></u></span><b class="num">${Math.round(k.p95)}%</b>${k.now ? `<span class="vbd kpon">${I("cpu")}補量中${k.until ? `・到 ${hm(k.until)}` : ""}</span>` : ""}</small>`;   // 正在補處理器：不會動的小標籤（轉圈看起來像卡住）
}
async function keepSet(t){
  const node = t.dataset.keepalive;
  try {
    const r = await api("/api/keepalive" + (node ? `?node=${encodeURIComponent(node)}` : ""), {method:"POST",
      headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify({on:t.checked})});
    const x = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(r.status === 404 ? "主機還沒更新到新版，先更新再試" : x.message || x.error || "失敗了，請再試一次");
    const s = LIST.find(h => (h.node || "") === node);
    if (s && s.keep) s.keep.on = t.checked;
    const sm = t.closest(".li").querySelector(".lab small");
    if (s && s.keep && sm) sm.outerHTML = keepLine(s.keep);
    toast(x.message);
  } catch(err) { t.checked = !t.checked; toast(err.message, "bad"); }
}

/* ═════════ 每日備份：本機一份、Telegram 一份（有密碼）、其他主機的雲端硬碟一份 ═════════ */
const bkQ = node => node ? `?node=${encodeURIComponent(node)}` : "";
async function bkGet(node){
  const r = await api("/api/backup" + bkQ(node), {headers:{"X-Token":getTok()}});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(r.status === 404 ? "主機還沒更新到新版，先更新再試" : d.error || "讀取失敗");
  TOOLCACHE["bk:" + (node || "")] = d;
  return d;
}
const bkSize = n => n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;
function bkLine(d){
  const L = d.last;
  const me = (d.copies || []).find(c => c.me);
  return !d.on ? ["已關閉", ""] : d.running ? ["備份中…", ""]
    : !L && me ? [`上次備份：${ago(me.t)}（${bkSize(me.size)}）`, "on"] : !L ? [`還沒備份過`, ""]
    : L.ok ? [`上次備份：${ago(L.t)}（${bkSize(L.size)}）`, "on"] : [`上次備份有問題（${ago(L.t)}）`, "bad"];
}
async function bkStatus(root){
  const ns = new Set([...root.querySelectorAll(".bkst,.bkbdg")].map(e => e.dataset.n || ""));   // 同一台只問一次：清單那一列、常用工具的格子一起填
  await Promise.all([...ns].map(async n => {
    let d = null, err = null;
    try { d = await bkGet(n); } catch(e) { err = e; }
    const at = sel => [...root.querySelectorAll(sel)].filter(e => (e.dataset.n || "") === n);
    at(".bkst").forEach(el => {
      const tb = el.closest(".tbx"), cr = el.closest(".crow") ? "cst " : "";
      if (err) { txt(el, err.message); el.className = (tb ? "tdesc " : "") + cr + "bkst"; return; }
      const [t, c] = bkLine(d);
      txt(el, tb ? t.replace(/^上次備份：/, "").replace(/（.*）$/, "") : t);
      el.className = (tb ? "tdesc " : "") + cr + "bkst " + c;
      bkDots((el.closest(".tbx,.li,.crow") || el.parentNode).querySelector(".bkdots"), d);
    });
    at(".bkbdg").forEach(bdg => {
      const L = d && d.last;
      const [bt, bc] = err ? ["", ""] : !d.on ? ["已關閉", ""] : d.running ? ["備份中", "act"] : L && !L.ok ? ["有問題", "bad"] : ["", ""];   // 正常就不放膠囊（還沒備份過、上次幾點寫在說明，最近 7 天在下面）
      txt(bdg, bt); bdg.className = "tbadge bkbdg" + (bc ? " " + bc : "");
    });
  }));
}
/* 最近 7 天每天一個點：有備份綠色、最後一次失敗紅色、沒有灰色（最右邊是今天） */
function bkDots(box, d){
  if (!box) return;
  const me = (d.copies || []).find(c => c.me), ts = (me && me.ts) || [], L = d.last, day = t => new Date(t * 1000).toDateString();
  const has = new Set(ts.map(day)), bad = L && !L.ok ? day(L.t) : "";
  [...box.children].forEach((i, n) => {
    const k = new Date(Date.now() - (6 - n) * 864e5).toDateString(), c = k === bad && !has.has(k) ? "bad" : has.has(k) ? "ok" : "";
    if (i.className !== c) i.className = c;
    i.title = new Date(Date.now() - (6 - n) * 864e5).toLocaleDateString("zh-TW", {month:"numeric", day:"numeric"});
  });
}
function bkCalHTML(d){
  const me = (d.copies || []).find(c => c.me), ts = (me && me.ts) || [], L = d.last, day = t => new Date(t * 1000).toDateString();
  const has = new Set(ts.map(day)), bad = L && !L.ok ? day(L.t) : "";
  return `<div class="bkcal">${Array.from({length:7}, (_, n) => {
    const dt = new Date(Date.now() - (6 - n) * 864e5), k = dt.toDateString();
    const c = k === bad && !has.has(k) ? "bad" : has.has(k) ? "ok" : "";
    const lb = n === 6 ? "今天" : `<span class="bkm">${dt.getMonth() + 1}/</span>${dt.getDate()}`;   // 手機一格放不下月份，只寫幾號
    return `<div class="bkday ${c}"><i></i><small class="num">${lb}</small></div>`;
  }).join("")}</div>`;
}
function bkSummaryHTML(d){
  const L = d.last;
  let h = `<div class="tcardh"><span>最近一次備份</span><small class="num">${L ? `${esc(when(L.t))}${L.size ? `・${bkSize(L.size)}` : ""}` : d.on ? "還沒備份過" : "已關閉"}</small></div>`;
  h += bkCalHTML(d);
  if (L) {
    if (L.msg) h += `<div class="bkerr">${I("warn")}<span>${esc(L.msg)}</span></div>`;
    const to = L.to || [];
    if (to.length) {
      const dest = [];
      for (const x of to) {
        const tg = /Telegram/.test(x.where), nm = (/「(.+?)」/.exec(x.where) || [])[1];
        const k = tg ? "tg" : nm ? "p:" + nm : "me";
        let g = dest.find(y => y.k === k);
        if (!g) dest.push(g = {k, ic: tg ? "bell" : nm ? "net" : "disk", name: tg ? "Telegram" : nm || "這台", ok: true, wh: []});
        if (!x.ok) g.ok = false;
        if (x.where) g.wh.push(x.where);
      }
      h += `<div class="bkto">${dest.map(x => `<span class="${x.ok ? "ok" : "bad"}" title="${esc(x.wh.join("；"))}">${I(x.ic)}<em>${esc(x.name)}</em><i>${I(x.ok ? "chk" : "x")}</i></span>`).join("")}</div>`;
    }
    to.filter(x => !x.ok).forEach(x => { h += `<div class="bkerr">${I("warn")}<span><b>${esc(x.where)}沒有成功</b>${x.msg ? `<small>${esc(x.msg)}</small>` : ""}</span></div>`; });
    if (L.items && L.items.length) h += `<div class="bktags">${L.items.map(x => `<span>${esc(x)}</span>`).join("")}</div>`;
    if (L.big && L.big.length) h += `<div class="ntst">${I("info")}<span>太大略過：${esc(L.big.map(p => p.split("/").pop()).join("、"))}</span></div>`;
  }
  if (!d.tg) h += `<div class="ntst">${I("info")}<span>開啟 Telegram 通知會自動多備份一份</span></div>`;
  return h;
}
/* 這台存著哪些主機的備份（每台主機都存著每一台的） */
const bkCopies = d => (d.copies || []).map(c => `<div class="bkcp">${I("archive")}<span class="bkcpi"><b>${esc(c.name)}${c.me ? "（這台）" : ""}</b><small>最新：${esc(when(c.t))}・${bkSize(c.size)}</small></span><span class="tbadge num">${+c.count || 0} 份</span></div>`).join("");
function bkModal(node, label){
  const ck = "bk:" + (node || "");
  let d = TOOLCACHE[ck] ? {...TOOLCACHE[ck]} : null, tab = "stat", watching = false, bkKeyVal = "";
  const v = document.createElement("div"); v.className = "veil";
  const bdgOf = x => !x ? ["", ""] : !x.on ? ["已關閉", ""] : x.running ? ["備份中", "act"] : x.last && !x.last.ok ? ["有問題", "bad"] : ["", ""];   // 正常不放膠囊（DESIGN 10-1）
  const [bt, bc] = bdgOf(d);
  const cpHtml = x => bkCopies(x) || tNone("還沒有備份檔");
  const paneBody = x => tSwitch("clock", "每日自動備份", `每天 <span class="num bkhr">${String(+x.hour || 0).padStart(2, "0")}:00</span>`, "", x.on)   // 開關固定在最上面、分頁上面（DESIGN 10-1）
    + `<div class="seg bktab" data-slide><button type="button" class="${tab === "stat" ? "on" : ""}" data-bktab="stat">狀態</button><button type="button" class="${tab === "set" ? "on" : ""}" data-bktab="set">設定</button></div>
      <div class="bkpw swgrid">
      <div class="bkpane swpane${tab === "stat" ? "" : " off"}" data-bkpane="stat" data-sw="stat"${tab === "stat" ? "" : ' aria-hidden="true"'}>
        <div class="tcard bksum">${bkSummaryHTML(x)}</div>
      </div>
      <div class="bkpane swpane${tab === "set" ? "" : " off"}" data-bkpane="set" data-sw="set"${tab === "set" ? "" : ' aria-hidden="true"'}>
        <div class="tcard">
          <div class="tcardh"><span class="bkwh">${x.where === "雲端硬碟" ? `雲端硬碟「${esc(x.folder)}」` : "本機已存份數"}</span><button type="button" class="linkish" data-restore>怎麼還原？</button></div>
          <div class="bkcopies">${cpHtml(x)}</div>
        </div>
        <div class="tcard bkkeyblk">
          <div class="tcardh"><span>解開密碼（所有主機共用）</span><button type="button" class="linkish" data-chg>更換密碼</button></div>
          <div class="codebox bkkeybox"><code class="bkkey" tabindex="0" role="button" title="點一下顯示">${esc(bkKeyVal || "••••••••••••••••••••")}</code><button type="button" class="ubtn sm ghost" data-bkshow>顯示</button><button type="button" class="ubtn sm ghost copybtn" data-bkcp>${I("copy")}複製</button></div>
          <small>還原備份時必須輸入這組密碼，請另外妥善保存</small>
          <span class="bknew" hidden><input class="field" type="password" maxlength="128" autocomplete="new-password" placeholder="輸入新密碼（至少 8 個字）"><button type="button" class="ubtn sm" data-setkey>儲存</button><button type="button" class="ubtn sm ghost" data-chgno>取消</button></span>
        </div>
        ${x.tg ? `<div class="tcard bksch"><label class="bkon"><span class="bkat">${I("bell")}<span><b>Telegram 附帶解開密碼</b><small>開啟會在私人對話附上這份的打碼密碼</small></span></span><input type="checkbox" class="tog" data-bktgpw ${x.tg_pw ? "checked" : ""}></label></div>` : ""}
      </div>
      </div>`;
  v.innerHTML = `<div class="dialog tdlg bkdlg">
    <div class="thead">${IC("archive", "")}<div class="thead-t"><h3>每日備份</h3><p>${esc(label)}</p></div><span class="tbadge bkmst${bc ? " " + bc : ""}">${bt}</span></div>
    <div class="form">
      <div class="bkmbody">${d ? paneBody(d) : tLoad()}</div>
      <div class="msg"></div>
    </div>
    <div class="tfootbar"><button type="button" class="ubtn ghost" data-dl${d ? "" : " disabled"}>${I("dl")}下載最新</button><button type="button" class="ubtn" data-run${d ? "" : " disabled"}>立即備份</button></div></div>`;
  mountLate(v, ck, 440);
  const mbody = v.querySelector(".bkmbody"), msg = v.querySelector(".msg"), runb = v.querySelector("[data-run]"), dlb = v.querySelector("[data-dl]"), mst = v.querySelector(".bkmst");
  const say = (t, c = "") => { msg.className = "msg " + c; sayTo(msg, t); };
  const syncBdg = () => { const [t, c] = bdgOf(d); mst.textContent = t; mst.className = "tbadge bkmst" + (c ? " " + c : ""); };
  const post = async (body, here) => {           // here：送給目前開著的這台（換密碼由它負責通知其他台）
    const r = await api("/api/backup" + (here ? "" : bkQ(node)), {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify(body)});
    const x = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(x.message || x.error || "失敗了，請再試一次");
    return x;
  };
  const busy = (b, t) => { b.disabled = !!t; b.innerHTML = t ? `<span class="spin"></span>${t}` : b._t; };
  v.querySelectorAll(".tfootbar button").forEach(b => b._t = b.innerHTML);
  let lastSum = d ? bkSummaryHTML(d) : "", lastCp = d ? cpHtml(d) : "";
  const syncData = x => {
    d = x; syncBdg();
    if (!v.querySelector(".bkpw")) {
      lastSum = bkSummaryHTML(d); lastCp = cpHtml(d);
      swapHTML(mbody, paneBody(d));
      dlb.disabled = false; runb.disabled = false;
      return;
    }
    const sh = bkSummaryHTML(d), sumBox = v.querySelector(".bksum");
    if (sumBox && sh !== lastSum) { lastSum = sh; sumBox.innerHTML = sh; }
    const ch = cpHtml(d), cpBox = v.querySelector(".bkcopies");
    if (cpBox && ch !== lastCp) { lastCp = ch; cpBox.innerHTML = ch; }
    const tog = v.querySelector(".bkmbody>.bksch .tog"); if (tog) tog.checked = !!d.on;
    const tgp = v.querySelector("[data-bktgpw]"); if (tgp) tgp.checked = !!d.tg_pw;
    const hr = v.querySelector(".bkhr"); if (hr) txt(hr, `${String(+d.hour || 0).padStart(2, "0")}:00`);
    const wh = v.querySelector(".bkwh"); if (wh) txt(wh, d.where === "雲端硬碟" ? `雲端硬碟「${d.folder}」` : "本機已存份數");
  };
  return new Promise(res => {
    let live = true;
    const done = () => { if (v._d) return; v._d = 1; live = false; veilBye(v, res); };
    v._esc = done;
    const watch = async () => {                    // 備份中：每 1.5 秒看一次，好了就更新上面的清單
      if (watching || !d) return; watching = true;
      d.running = true; syncBdg(); busy(runb, "備份中…");
      while (live) {
        await new Promise(r => setTimeout(r, 1500));
        if (!live) break;
        try { d = await bkGet(node); } catch(e) { continue; }
        if (!d.running) break;
      }
      watching = false;
      if (!live) return;
      busy(runb); syncData(d);
      d.last && d.last.ok ? (say(""), toast("備份好了")) : say("有地方沒備份成功，看上面的說明", "bad");   // 成功跳通知、出錯寫在視窗裡（DESIGN 10-1）
    };
    if (d && d.running) watch();
    bkGet(node).then(fresh => {
      if (!live) return;
      syncData(fresh);
      if (fresh.running) watch();
    }, err => {
      if (!live) return;
      if (!d) { done(); toast(err.message, "bad"); }
    });
    v.addEventListener("change", async e => {
      const t = e.target; if (!t.classList.contains("tog") || !d) return;
      if (t.hasAttribute("data-bktgpw")) {
        try { const x = await post({action:"tg_pw", on:t.checked}, true); d.tg_pw = t.checked; TOOLCACHE[ck] = d; toast(x.message); }
        catch(err) { t.checked = !t.checked; say(err.message, "bad"); }
        return;
      }
      try { const x = await post({action:"set", on:t.checked}); d.on = t.checked; TOOLCACHE[ck] = d; syncBdg(); toast(x.message); }
      catch(err) { t.checked = !t.checked; say(err.message, "bad"); }
    });
    v.addEventListener("click", async e => {
      if (e.target === v || e.target.closest("[data-r]")) return done();
      const bt2 = e.target.closest("[data-bktab]");
      if (bt2) {
        if (bt2.dataset.bktab === tab) return;
        const sd = bt2.dataset.bktab === "set" ? 1 : -1;
        tab = bt2.dataset.bktab;
        slideSel(() => v.querySelectorAll("[data-bktab]").forEach(x => x.classList.toggle("on", x === bt2)));
        slidePane(v.querySelector(".bkpw"), tab, sd);
        return;
      }
      if (!d) return;
      if (e.target.closest("[data-restore]")) {     // 還原說明蓋在上面時，先把這個視窗藏起來
        const box = v.querySelector(".dialog"); box.style.visibility = "hidden";
        await bkRestore(); box.style.visibility = "";
        return;
      }
      if (e.target.closest("[data-chg]")) {
        const box = v.querySelector(".bknew"); reveal(box, true); reveal(e.target.closest("[data-chg]"), false);
        return box.querySelector("input").focus();
      }
      if (e.target.closest("[data-chgno]")) {
        reveal(v.querySelector(".bknew"), false); reveal(v.querySelector("[data-chg]"), true);
        return;
      }
      const sk = e.target.closest("[data-setkey]");
      if (sk && !sk.disabled) {
        const inp = v.querySelector(".bknew input"), key = inp.value;
        if (key.length < 8) return say("密碼至少要 8 個字", "bad");
        if (!await modal({icon:"key", cls:"warn", title:"換成新的解開密碼？", text:"所有主機一起換。舊備份仍要用舊密碼，請留著。", ok:"換"})) return;
        busy(sk, "儲存中…");
        try {
          const x = await post({action:"key", key, sync:true}, true); bkKeyVal = key;
          const kb = v.querySelector(".bkkey"), sb = v.querySelector("[data-bkshow]");
          kb.textContent = key; kb.classList.add("on"); if (sb) sb.textContent = "隱藏";
          inp.value = ""; reveal(v.querySelector(".bknew"), false); reveal(v.querySelector("[data-chg]"), true); say(x.message, "ok");
        } catch(err) { say(err.message, "bad"); }
        busy(sk);
        return;
      }
      const loadKey = async () => {
        if (bkKeyVal) return bkKeyVal;
        const x = await post({action:"show_key"}, true);
        bkKeyVal = x.key || "";
        return bkKeyVal;
      };
      if (e.target.closest("[data-bkshow]") || e.target.closest(".bkkey")) {
        const kb = v.querySelector(".bkkey"), sb = v.querySelector("[data-bkshow]");
        if (kb.classList.contains("on")) { kb.classList.remove("on"); if (sb) sb.textContent = "顯示"; return; }
        try {
          const k = await loadKey(); if (!live || !k) return;
          kb.textContent = k; kb.classList.add("on"); if (sb) sb.textContent = "隱藏";
        } catch(err) { say(err.message, "bad"); }
        return;
      }
      const copyKey = e.target.closest("[data-bkcp]");
      if (copyKey) {
        if (copyKey.disabled) return;
        copyKey.disabled = true;
        try {
          const clip = navigator.clipboard;
          if (!bkKeyVal && clip?.write && typeof ClipboardItem === "function") {
            // 點擊當下先啟動剪貼簿寫入，密碼等主機驗證完成才交給 WebKit。
            const content = loadKey().then(key => {
              if (!live || !key) throw new Error("未取得密碼");
              return new Blob([key], {type:"text/plain"});
            });
            const write = async () => clip.write([new ClipboardItem({"text/plain":content})]);
            await Promise.all([content, write()]);
          } else {
            const key = bkKeyVal || await loadKey();
            if (!live || !key) return;
            await clip.writeText(key);
          }
          if (live) toast("已複製解開密碼");
        } catch(err) {
          if (live) toast(bkKeyVal && err.name === "NotAllowedError" ? "請再按一次複製，或點顯示後手動選取" : "複製不了，請點顯示後手動選取", "bad");
        } finally { copyKey.disabled = false; }
        return;
      }
      if (e.target.closest("[data-run]") && !runb.disabled) {
        say("");
        try { await post({action:"run"}); watch(); } catch(err) { say(err.message, "bad"); }
        return;
      }
      const dl = e.target.closest("[data-dl]");
      if (dl && !dl.disabled) {
        busy(dl, "準備中…"); say("");
        try {
          const r = await api("/api/backup-file" + bkQ(node), {headers:{"X-Token":getTok()}});
          if (!r.ok) { const x = await r.json().catch(() => ({})); throw new Error(x.error || "下載失敗"); }
          const name = decodeURIComponent(r.headers.get("X-Backup-Name") || "backup.vsbk");
          const a = document.createElement("a"); a.href = URL.createObjectURL(await r.blob()); a.download = name;
          document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
          say(`已下載 ${name}`, "ok");
        } catch(err) { say(err.message, "bad"); }
        busy(dl);
      }
    });
  });
}

/* 還原：在這台上執行一行指令挑一份放回去；整台搬到新主機時，產生一個 24 小時內有效的下載連結，貼一段指令就好。
   連結一律由目前連線的這台產生（它存著每一台的備份） */
const BK_REPO = "https://github.com/a7510049/vps-sentinel.git";
function bkRestore(){
  const cached = TOOLCACHE["bk:"];
  const here = "sudo python3 ~/vps-sentinel/sentinel.py --restore";
  const hostsCard = hosts => hosts.length ? `<div class="tcard"><div class="tcardh"><span>整台搬遷到新主機</span></div>
    <small>網域先指向新主機，選一台產生 24 小時內有效的搬遷指令：</small>
    <div class="bkhosts">${hosts.map(h => `<button type="button" class="fchip" data-link="${esc(h.name)}">${esc(h.name)}</button>`).join("")}</div>
    <div class="codebox bkcmdbox" data-newcmd hidden><code class="bkcmd"></code><button type="button" class="ubtn sm ghost copybtn" data-bkcmd="">${I("copy")}複製</button></div></div>` : "";
  const v = document.createElement("div"); v.className = "veil";
  v.innerHTML = `<div class="dialog tdlg bkdlg">
    <div class="thead">${IC("archive", "")}<div class="thead-t"><h3>還原備份</h3><p>還原前原本的檔案會先自動另存一份</p></div></div>
    <div class="form">
      <div class="tcard"><div class="tcardh"><span>原地還原到前幾天</span></div>
        <small>在原本那台主機的終端機執行：</small>
        <div class="codebox bkcmdbox"><code class="bkcmd">${esc(here)}</code><button type="button" class="ubtn sm ghost copybtn" data-bkcmd="${esc(here)}">${I("copy")}複製</button></div></div>
      <div class="bkrhosts">${cached ? hostsCard(cached.copies || []) : ""}</div>
      <div class="msg"></div></div></div>`;
  $("#layer").appendChild(v);
  const msg = v.querySelector(".msg"), hbox = v.querySelector(".bkrhosts");
  const say = (t, c = "") => { msg.className = "msg " + c; sayTo(msg, t); };
  let lastH = cached ? (cached.copies || []).map(h => h.name).join("\n") : "";
  bkGet("").then(d => {
    if (v._d) return;
    const names = (d.copies || []).map(h => h.name).join("\n");
    if (names !== lastH) { lastH = names; swapHTML(hbox, hostsCard(d.copies || [])); }
  }, err => { if (!v._d && !cached) say(err.message, "bad"); });
  return new Promise(res => {
    const done = () => { if (v._d) return; v._d = 1; veilBye(v, res); };
    v._esc = done;
    v.addEventListener("click", async e => {
      if (e.target === v || e.target.closest("[data-r]")) return done();
      const cp = e.target.closest("[data-bkcmd]");
      if (cp && cp.dataset.bkcmd) {
        await copyText(cp.dataset.bkcmd, "指令");
        return;
      }
      const b = e.target.closest("[data-link]");
      if (!b || b.disabled) return;
      b.disabled = true; say("");
      try {
        const r = await api("/api/backup", {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"},
                                            body:JSON.stringify({action:"link", host:b.dataset.link})});
        const x = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(x.message || "產生失敗，請再試一次");
        const url = `${location.origin}/api/backup-dl?${x.q}`;
        const cmd = `sudo apt-get install -y -qq git; git clone ${BK_REPO} ~/vps-sentinel; sudo python3 ~/vps-sentinel/sentinel.py --restore '${url}'`;
        const box = v.querySelector("[data-newcmd]");
        txt(box.querySelector("code"), cmd); box.querySelector("[data-bkcmd]").dataset.bkcmd = cmd; reveal(box, true);
        v.querySelectorAll("[data-link]").forEach(x => x.classList.toggle("on", x === b));
        say(`已產生「${b.dataset.link}」的搬遷指令（24 小時內有效）`, "ok");
      } catch(err) { say(err.message, "bad"); }
      b.disabled = false;
    });
  });
}

/* ═════════ 登入 ═════════ */
const LOGO = LOGOSVG("lg").replace("<svg", '<svg class="logo"');
function login(msg){
  $("#app").innerHTML = `<div class="login">${LOGO}<h1>哨站</h1>
    <input id="tok" class="field" type="password" placeholder="存取密碼" autocomplete="current-password">
    <label class="remember"><input type="checkbox" id="rem" ${REM ? "checked" : ""}><span>30 天內不用再登入</span></label>
    <div class="err">${msg||""}</div><button class="ubtn" data-login>進入</button>${PIN_ON ? pinBtn : ""}${PK_OK && store("vps-pk") ? pkBtn : ""}</div>`;
  smOnce($("#app .login"), "sm-tab-in", 110);
  $("#tok").addEventListener("keydown",e=>{ if(e.key==="Enter") doLogin(); });
  $("#rem").addEventListener("change", e => { REM = e.target.checked; });
  pkCall("/api/passkey-login", {action:"has"}).then(d => {   // 問主機有沒有設定 PIN 碼、有沒有登記手機金鑰，有才顯示
    const box = $("#app .login");
    if (!box) return;
    PIN_ON = !!d.pin;
    const add = h => { box.insertAdjacentHTML("beforeend", h); smOnce(box.lastElementChild, "sm-tab-in", 110); };
    if (PIN_ON && !box.querySelector("[data-pinlogin]")) add(pinBtn);
    if (PK_OK && d.has && !box.querySelector("[data-pklogin]")) add(pkBtn);
    if (d.temp && !window._tmpAsk) { window._tmpAsk = 1; pinLoginClick(); }   // 剛裝好：直接打開 PIN 碼鍵盤
  }).catch(() => {});
  fetch("/api/restore", {cache:"no-store"}).then(r => r.json()).then(d => {   // 剛裝好、正在等待還原：多一個入口
    const box = $("#app .login");
    if (d.active && box && !box.querySelector("[data-rsw]")) { box.insertAdjacentHTML("beforeend", `<button class="linkish rswgo" data-rsw>從備份還原</button>`); smOnce(box.lastElementChild, "sm-tab-in", 110); }
  }).catch(() => {});
}

/* ═════════ 從備份還原（安裝時選了「從備份還原」）═════════
   網址上的 ?restore=代碼 是安裝完成時終端機給的一次性代碼；有代碼才能上傳備份檔、開始還原 */
const RSW = {code: sessionStorage.getItem("vs-rsw") || "", poll: 0, down: 0};
function rswApi(path, opt = {}){
  return fetch(path, {...opt, cache:"no-store", headers:{...(opt.headers || {}), "X-Restore-Code": RSW.code}});
}
async function restoreScreen(){
  clearTimeout(timer);
  $("#app").innerHTML = `<div class="login rsw">${LOGO}<h1>從備份還原</h1>
    <p>上傳備份檔，主機就會回到備份時的樣子</p><div class="rswbody"></div></div>`;
  smOnce($("#app .login"), "sm-tab-in", 110);
  endSplash(true);
  rswShow();
}
async function rswShow(){
  const body = $("#app .rswbody");
  if (!body) return;
  let d;
  try {
    const r = await rswApi("/api/restore");
    d = await r.json();
    if (r.status === 401 || !RSW.code) return rswCodeForm(body, RSW.code ? (/太多次/.test(d.error || "") ? d.error : "還原代碼不對") : "");
    RSW.down = 0;
  } catch(e) {                                   // 還原時哨兵會重新啟動：連不上一下是正常的
    RSW.down++;
    return rswRunning(body, null);
  }
  if (!d.active) return rswEnd(body, null, "目前沒有等待中的還原。要還原請在主機執行：sudo bash install.sh --restore");
  if (d.stage === "wait") return rswForm(body);
  if (d.stage === "running" || (d.progress && !d.progress.done)) return rswRunning(body, d.progress);
  return rswEnd(body, d.progress);
}
function rswCodeForm(body, err){
  body.innerHTML = `<input class="field" id="rswcode" placeholder="還原代碼（安裝完成時終端機上顯示的）" autocomplete="off" value="${esc(RSW.code)}">
    <div class="err">${esc(err)}</div><button class="ubtn" data-rswcode>下一步</button>`;
  const go = () => { RSW.code = $("#rswcode").value.trim().toUpperCase(); sessionStorage.setItem("vs-rsw", RSW.code); rswShow(); };
  body.querySelector("[data-rswcode]").onclick = go;
  $("#rswcode").addEventListener("keydown", e => { if (e.key === "Enter") go(); });
}
function rswForm(body){
  body.innerHTML = `<label class="ubtn ghost rswfile"><input type="file" accept=".vsbk" multiple hidden>${IC("archive")}<span class="rswname">選擇備份檔（.vsbk）</span></label>
    <input class="field" id="rswpw" type="password" placeholder="解開密碼" autocomplete="off">
    <small class="rswtip">備份檔在 Telegram（分段的全部一起選）或另一台的雲端硬碟「哨兵備份」裡；密碼用總密碼或 Telegram 附的都行</small>
    <div class="err"></div><button class="ubtn" data-rswgo>開始還原</button>`;
  const inp = body.querySelector("input[type=file]"), err = body.querySelector(".err"), go = body.querySelector("[data-rswgo]");
  const lab = body.querySelector(".rswname");
  inp.onchange = () => {
    const fs = [...inp.files], b = rswJoin(fs);
    lab.textContent = !fs.length ? "選擇備份檔（.vsbk）" : fs.length > 1 ? `${fs.length} 段（${bkSize(b.size || 0)}）` : `${fs[0].name}（${bkSize(fs[0].size)}）`;
    err.textContent = b.err || "";
  };
  go.onclick = async () => {
    const b = rswJoin([...inp.files]), f = b.blob, pw = $("#rswpw").value;
    if (b.err) return err.textContent = b.err;
    if (!f) return err.textContent = "請先選擇備份檔";
    if (!pw) return err.textContent = "請輸入解開密碼";
    go.disabled = true; err.textContent = "";
    try {
      await new Promise((res, rej) => {          // 用 XHR 才看得到上傳進度
        const x = new XMLHttpRequest();
        x.open("POST", "/api/restore-upload"); x.setRequestHeader("X-Restore-Code", RSW.code);
        x.upload.onprogress = e => { if (e.lengthComputable) go.innerHTML = `<span class="spin"></span>上傳中 ${Math.round(e.loaded / e.total * 100)}%`; };
        x.onload = () => { let j = {}; try { j = JSON.parse(x.responseText); } catch(_) {} x.status === 200 ? res() : rej(new Error(j.message || j.error || "上傳失敗")); };
        x.onerror = () => rej(new Error("上傳失敗，請確認網路後再試一次"));
        x.send(f);
      });
      go.innerHTML = `<span class="spin"></span>檢查密碼…`;
      const r = await rswApi("/api/restore-run", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({pw})});
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.message || j.error || "沒辦法開始還原");
      rswShow();
    } catch(e) { err.textContent = e.message; go.disabled = false; go.textContent = "開始還原"; }
  };
}
/* Telegram 上超過 50 MB 的備份分成「…第1／3段.vsbk」好幾個檔：全部一起選，照順序接回一個檔再上傳 */
function rswJoin(fs){
  if (!fs.length) return {};
  const ps = fs.map(f => [f, /^(.*) 第(\d+)／(\d+)段\.vsbk$/.exec(f.name)]);
  if (fs.length === 1 && !ps[0][1]) return {blob: fs[0], size: fs[0].size};
  if (ps.some(p => !p[1])) return {err: "一次選一份備份"};
  const [, base, , n] = ps[0][1];
  if (ps.some(p => p[1][1] !== base || p[1][3] !== n)) return {err: "一次選一份備份"};
  const got = new Map(ps.map(p => [+p[1][2], p[0]]));
  const miss = Array.from({length: +n}, (_, i) => i + 1).filter(i => !got.has(i));
  if (miss.length) return {err: `還少第 ${miss.join("、")} 段，${n} 段要一起選`};
  const blob = new Blob(Array.from({length: +n}, (_, i) => got.get(i + 1)));
  return {blob, size: blob.size};
}
function rswLog(pg){
  return (pg && pg.log || []).filter(l => !/測試，不執行/.test(l)).slice(-10).map(l => `<li>${esc(l.trim())}</li>`).join("");
}
function rswRunning(body, pg){
  const after = pg && pg.after;
  const note = RSW.down > 40 && after ? `還原後網址換成 <a href="${esc(after)}">${esc(after)}</a>，請改用這個網址登入`
             : RSW.down ? "哨站正在重新啟動，等一下就好…" : "請不要關掉這個頁面";
  body.innerHTML = `<div class="rswnow"><span class="spin"></span>還原中${pg && pg.name ? `：${esc(pg.name)}` : ""}</div>
    <ul class="bkrows rswlog">${rswLog(pg) || "<li>準備中…</li>"}</ul><small class="rswtip">${note}</small>`;
  clearTimeout(RSW.poll); RSW.poll = setTimeout(rswShow, 1500);
}
function rswEnd(body, pg, msg){
  clearTimeout(RSW.poll);
  if (!pg) { swapHTML(body, `<small class="rswtip">${esc(msg)}</small><button class="ubtn" data-rswdone>前往登入</button>`, true); }
  else {
    const res = (pg.result || []).map(x => `<li class="${x.ok ? "ok" : "bad"}">${I(x.ok ? "ok" : "warn")}<span>${esc(x.label)}${x.ok ? "" : " 沒有跑起來"}</span></li>`).join("");
    swapHTML(body, `<div class="rswnow ${pg.ok ? "ok" : "bad"}">${pg.error ? "沒有還原成功" : pg.ok ? "還原完成" : "還原完成，但有地方沒跑起來"}</div>
      ${pg.error ? `<small class="rswtip">${esc(pg.error)}</small>` : `<ul class="bkrows">${res || "<li>（這份備份裡沒有需要啟動的服務）</li>"}</ul>`}
      <small class="rswtip">${pg.error ? "可以在主機上執行 sudo bash install.sh --restore 重新產生代碼再試一次" : "登入時用原本那台的密碼、PIN 碼或手機金鑰"}</small>
      <button class="ubtn" data-rswdone>前往登入</button>`, true);
  }
  body.querySelector("[data-rswdone]").onclick = () => {
    sessionStorage.removeItem("vs-rsw"); RSW.code = ""; setTok("");
    if (pg && pg.after && !location.href.startsWith(pg.after)) location.href = pg.after;
    else login();
  };
}
let REM = true, PIN_ON = false;
/* 輸入 4～8 位數字、主機又有設定 PIN 碼：當成 PIN 碼（一樣不原樣送出）；其他都當成存取密碼 */
async function doLogin(){
  const v = $("#tok").value.trim();
  const pin = PIN_ON && /^\d{4,8}$/.test(v);
  const b = $("#app [data-login]"); b.disabled = true;
  let d = {};
  try { const r = await fetch(pin ? "/api/pin-login" : "/api/login", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({[pin ? "pin" : "pw"]: pin ? await pinProof(v, () => pkCall("/api/pin-login", {action:"begin"})) : v, keep:REM, dev:devLabel(), os:devOs()})});
    d = await r.json().catch(() => ({})); }
  catch(e) { d = {message:"連線失敗，請稍後再試"}; }
  if (d.ok && d.token) { setTok(d.token, REM); return tick(); }
  login(d.message || (pin ? "PIN 碼不對" : "密碼不對，再試一次"));
}
const pkBtn = `<button class="ubtn ghost pkbtn" data-pklogin>${I("finger")}用手機金鑰登入</button>`;
const pinBtn = `<button class="ubtn ghost pkbtn" data-pinlogin>${I("pin")}用 PIN 碼登入</button>`;
async function pinLoginClick(){
  const d = await pinAsk({title: "PIN 碼登入", pw: false,
    send: async c => { const r = await api("/api/pin-login", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({...c, keep:REM, dev:devLabel(), os:devOs()})});
      return r.json().catch(() => ({})); }});
  if (d && d.token) { setTok(d.token, REM); tick(); }
}
async function pkLoginClick(b){
  const err = $("#app .login .err");
  b.disabled = true; err.textContent = "";
  try { setTok(await pkLogin(), REM); store("vps-pk", "1"); return tick(); }
  catch(e) { if (e.name !== "NotAllowedError" && e.name !== "AbortError") err.textContent = pkErr(e); }
  b.disabled = false;
}

/* ═════════ 點擊 ═════════ */
/* 同一顆按鈕上一次按的還沒做完（例如還在等主機回應、視窗還沒打開）再按就不理它；視窗或選單一出現、做完、或 10 秒後放開（使用者要求：不能按兩次開兩個） */
const ONCE = new WeakSet();
function onceClick(el, run){
  if (!el) return run();
  if (ONCE.has(el)) return;
  ONCE.add(el);
  let done = 0;
  const L = $("#layer"), mo = new MutationObserver(() => free()), tm = setTimeout(() => free(), 10000);
  const free = () => { if (done) return; done = 1; ONCE.delete(el); mo.disconnect(); clearTimeout(tm); };
  if (L) mo.observe(L, {childList:true});
  let r;
  try { r = run(); } catch(e) { free(); throw e; }
  return r && typeof r.then === "function" ? r.finally(free) : (free(), r);
}
const ONCE_SEL = "button,a,[role=button],[data-open],[data-dsel]";
document.addEventListener("click", e => {
  if (!e.target.closest || e.target.closest("#layer") || e.target.closest("#fly")) return;
  return onceClick(e.target.closest(ONCE_SEL), () => pageClick(e));
});
async function pageClick(e){
  if (e.target.closest("#layer") || e.target.closest("#fly")) return;
  if (e.target.closest("[data-fly]")) return flyEnter(e.target.closest("[data-fly]"));
  const t = e.target;
  if (t.closest("[data-login]")) return doLogin();
  if (t.closest("[data-pklogin]")) return pkLoginClick(t.closest("[data-pklogin]"));
  if (t.closest("[data-pinlogin]")) return pinLoginClick();
  if (t.closest("[data-rsw]")) return restoreScreen();
  const tb = t.closest("[data-tab]");
  if (tb) { if ($("#fly") && !tb.closest("#fly")) flyClose(); return ROOTS.includes(tb.dataset.tab) ? tabGo(tb.dataset.tab) : setTab(tb.dataset.tab); }   // iOS、Android 的分頁列（機場起降開著時先關掉）
  if (t.closest("[data-settings]")) return navGo("set");
  if (t.closest("[data-back],[data-navback]")) { const nb = t.closest("[data-navback]"); return navBack(nb && nb.dataset.navback); }
  if (t.closest("[data-logmenu]")) { const b = t.closest("[data-logmenu]"); if (window._menu && window._menu._by === b) return closeMenu(); return logMenu(b); }
  if (t.closest("[data-logclear]")) { LOGH = ""; render(LIST); smOnce($("#app .scr:not(.gone,.under) .mscroll.tlb .mwrap"), "sm-tab-in", 110); return; }   // 主機的小標籤：只拿掉「哪一台」，種類留著（種類用上面那排切換）
  const la = t.closest("[data-logall]");
  if (la) {
    LOGH = la.dataset.logall; LOGF = "";
    if (SIDE() && STK[0] === "all" && STK.length > 1) { closeMenu(); return navUp(STK.length - 1, ["all"]); }
    return navGo("all");
  }
  const qf = t.closest("[data-qf]");
  if (qf) { if (QF !== qf.dataset.qf) { QF = qf.dataset.qf; slideSel(() => render(LIST)); smOnce($("#app .scr:not(.gone,.under) .hcl"), "sm-tab-in", 110); } return; }
  if (t.closest("[data-tlend]")) { const sc = $("#app .scr:not(.gone) .mscroll.tlb"); if (sc) sc.scrollTo({top: sc.scrollHeight, behavior: canAnim() ? "smooth" : "auto"}); return; }
  const hx = t.closest("[data-exp]");
  if (hx) {
    const k = hx.dataset.exp, x = LIST.find(s => keyOf(s) === k);
    if (x) {
      const box = [...document.querySelectorAll("#app .scr:not(.gone,.under) .hbx")].find(e => e.dataset.key === "hb:" + k);
      if (EXPHIDE.has(k)) {
        clearTimeout(EXPHIDE.get(k)); EXPHIDE.delete(k);
        if (box) { box.classList.add("open"); smOnce(box.querySelector(":scope>.hxp"), "sm-reveal-in", 220); }
        return;
      }
      const open = !expOn(x, LIST);
      if (!open && canAnim() && box && box.classList.contains("open")) {
        const hxp = box.querySelector(":scope>.hxp");
        box.classList.remove("open");
        if (hxp) hxp.classList.add("sm-fade-out");
        EXPHIDE.set(k, setTimeout(() => { EXPHIDE.delete(k); expSet(k, false); render(LIST); }, 115));
        return;
      }
      expSet(k, open); render(LIST);
      if (open) { const c = [...document.querySelectorAll("#app .scr:not(.gone,.under) .hbx.open")].find(e => e.dataset.key === "hb:" + k); smOnce(c && c.querySelector(":scope>.hxp"), "sm-reveal-in", 220); }
    }
    return;
  }   // 主機卡：原地展開、收起（收起同步轉回箭頭並播 sm-fade-out，115ms 後移除面板，途中再按可中斷）
  if (t.closest("[data-expall]")) {
    if (EXPHIDE.has("*")) {
      clearTimeout(EXPHIDE.get("*")); EXPHIDE.delete("*");
      document.querySelectorAll("#app .scr:not(.gone,.under) .hbx").forEach(c => { const hxp = c.querySelector(":scope>.hxp"); if (hxp) { c.classList.add("open"); smOnce(hxp, "sm-reveal-in", 220); } });
      return;
    }
    EXPHIDE.forEach(tm => clearTimeout(tm)); EXPHIDE.clear();
    const open = !LIST.every(s => expOn(s, LIST)), was = new Set(LIST.filter(s => expOn(s, LIST)).map(keyOf));
    const cards = [...document.querySelectorAll("#app .scr:not(.gone,.under) .hbx.open")];
    if (!open && canAnim() && cards.length) {
      cards.forEach(c => { c.classList.remove("open"); const hxp = c.querySelector(":scope>.hxp"); if (hxp) hxp.classList.add("sm-fade-out"); });
      EXPHIDE.set("*", setTimeout(() => { EXPHIDE.delete("*"); expSet("*", false); render(LIST); }, 115));
      return;
    }
    expSet("*", open); render(LIST);
    if (open) document.querySelectorAll("#app .scr:not(.gone,.under) .hbx.open").forEach(c => { if (!was.has((c.dataset.key || "").slice(3))) smOnce(c.querySelector(":scope>.hxp"), "sm-reveal-in", 220); });
    return;
  }
  const gt = t.closest("[data-go]");
  if (gt) {
    return navGo(gt.dataset.go);
  }
  if (t.closest("[data-addhost]")) return addHostModal();
  const rg = t.closest("[data-range]");
  if (rg) { if (RANGE !== rg.dataset.range) { RANGE = rg.dataset.range; store("vps-range", RANGE); slideSel(() => render(LIST)); } return; }
  const tf = t.closest("[data-traffic]");
  if (tf) return trafficModal(tf.dataset.traffic, tf.dataset.label);
  if (t.closest("[data-refresh]")) return refreshNow(t.closest("[data-refresh]"));
  if (t.closest("[data-qtheme]")) {
    const next = document.documentElement.dataset.mode === "dark" ? "light" : "dark", cb = t.closest("[data-qtheme]").querySelector(".tog");
    if (cb) cb.checked = next === "dark";
    setP("theme", next); return changed("theme");
  }
  if (t.closest("[data-logout]")) {
    if (await modal({icon:"logout", cls:"theme", title:"要登出嗎？", text:"", ok:"登出"})) { sessCall({action:"out"}).catch(() => {}); setTok(""); LIST = []; for (const k in STCACHE) delete STCACHE[k]; for (const k in RAWCACHE) delete RAWCACHE[k]; for (const k in TOOLCACHE) delete TOOLCACHE[k]; window._pw = 0; clearTimeout(timer); DET = ""; showBack(); document.documentElement.classList.remove("lock"); login(); }
    return;
  }
  const mh = t.closest("[data-mnth]");
  if (mh) { if (MNTH !== mh.dataset.mnth) { MNTH = mh.dataset.mnth; store("vs-mnth", MNTH); render(LIST); smOnce($("#app .scr:not(.gone,.under) .settings-scroll"), "sm-tab-in", 110); const r = view(); if (r) { selfStatus(r); pairStatus(r); } } return; }
  const th = t.closest("[data-toolh]");
  if (th) { if (TOOLH !== th.dataset.toolh) { TOOLH = th.dataset.toolh; store("vs-toolh", TOOLH); slideSel(() => render(LIST)); smOnce($("#app .scr:not(.gone,.under) .tgrid"), "sm-tab-in", 110); } return; }
  const scg = t.closest("[data-setc]");
  if (scg) { if (SETC !== scg.dataset.setc) { SETC = scg.dataset.setc; store("vs-setc", SETC); slideSel(() => render(LIST)); } return; }
  const lf = t.closest("[data-logf]");
  if (lf) { if (LOGF !== lf.dataset.logf) { LOGF = lf.dataset.logf; render(LIST); smOnce($("#app .scr:not(.gone,.under) .mscroll.tlb .mwrap"), "sm-tab-in", 110); } return; }
  const ex = t.closest("[data-evx]");
  if (ex) { const k = ex.dataset.evx, on = !EVOPEN.has(k); on ? EVOPEN.add(k) : EVOPEN.delete(k);
    document.querySelectorAll("[data-evx]").forEach(b => { if (b.dataset.evx === k) { b.closest(".ev").classList.toggle("open", on); b.setAttribute("aria-expanded", on); } }); return; }
  const lhm = t.closest("[data-loghm]");
  if (lhm) return logHostMenu(lhm);
  const lh = t.closest("[data-logh]");
  if (lh) { if (LOGH !== lh.dataset.logh) { LOGH = lh.dataset.logh; render(LIST); smOnce($("#app .scr:not(.gone,.under) .mscroll.tlb .mwrap"), "sm-tab-in", 110); } return; }

  const pe = t.closest("[data-peeredit]");
  if (pe) { const s = LIST.find(x => (x.node || "") === pe.dataset.peeredit); return s && peerModal(s); }
  if (window._menu && !t.closest(".lmenu")) closeMenu();
  const dl = t.closest("[data-dl]");
  if (dl) return dlModal(dl.dataset.dl, dl.dataset.name).then(() => tick());
  const ab = t.closest("[data-ab]");
  if (ab && !ab.closest(".veil")) return abModal(ab.dataset.ab, ab.dataset.name).then(() => tick());
  const alm = t.closest("[data-album]");
  if (alm) return albumModal(alm.dataset.album, alm.dataset.name).then(() => tick());
  const nb = t.closest("[data-notes]");
  if (nb) return notesModal(nb.dataset.notes, nb.dataset.name).then(() => tick());
  const rb = t.closest("[data-reboot]");
  if (rb) return rebootModal(rb.dataset.reboot, rb.dataset.name);
  const rm = t.closest("[data-rmhost]");
  if (rm) return rmHost(rm.dataset.rmhost, rm.dataset.name);
  const rn = t.closest("[data-rename]");
  if (rn) {
    const old = rn.dataset.name, node = rn.dataset.rename, hs = LIST.find(x => (x.node || "") === node);
    const oldl = hs ? linksOf(hs).filter(x => !x.fixed) : [];
    const r0 = await hostModal(old, oldl);
    if (!r0) return;
    const post = (path, body) => fetch(path + "?node=" + encodeURIComponent(node), {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify(body)})
      .then(async r => { const d = await r.json().catch(()=>({})); if (!(r.ok && d.ok)) throw new Error(d.message || d.error || (r.status === 404 ? "那台主機還沒更新到新版" : "儲存失敗")); return d; });
    try {
      const msgs = [];
      if (r0.name && r0.name !== old) { await post("/api/rename", {name:r0.name}); msgs.push(`已改名為「${r0.name}」`); }
      if (JSON.stringify(r0.links) !== JSON.stringify(oldl.map(x => ({name:x.name, url:x.url})))) msgs.push((await post("/api/links", {links:r0.links})).message);
      if (msgs.length) toast(msgs.join("，"));
    } catch(err) { toast(err.message === "Failed to fetch" ? "連線失敗，請稍後再試" : err.message, "bad"); }
    return tick();
  }
  const rv = t.closest("[data-reveal]");
  if (rv) {
    const k = rv.dataset.reveal;
    IPSHOW[k] = Date.now() + 15000; setTimeout(() => { if (IPSHOW[k] <= Date.now()) { delete IPSHOW[k]; if (LIST.length && getTok()) render(LIST); } }, 15100);   // 15 秒後自動再遮起來
    return render(LIST);
  }
  const cp = t.closest("[data-copy]");
  if (cp) {
    const txt = cp.dataset.copy;
    try { await navigator.clipboard.writeText(txt); }
    catch(e) { const ta = document.createElement("textarea"); ta.value = txt; ta.style.cssText = "position:fixed;opacity:0";
      document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); } catch(_) {} ta.remove(); }
    return toast(`已複製 ${txt}`);
  }
  const ub = t.closest("[data-update]");
  if (ub) {
    const node = ub.dataset.update, label = ub.dataset.label, n = +ub.dataset.n;
    const ok = await modal({icon:"upd", cls:"theme", title: n ? `更新「${label}」？` : `檢查「${label}」的更新？`,
      text: n ? `約 1～5 分鐘，部分服務可能短暫重啟。` : "重新檢查，有更新就裝好。", ok: n ? "開始更新" : "檢查"});
    if (!ok) return;
    ub.disabled = true;
    try {
      const r = await fetch("/api/update?node="+encodeURIComponent(node), {method:"POST", headers:{"X-Token":getTok()}});
      const d = await r.json().catch(()=>({}));
      if (!(r.ok && d.ok)) toast(d.message || d.error || "無法開始更新", "bad");
    } catch(err) { toast("連線失敗，請稍後再試", "bad"); }
    return tick();
  }
  // 設定頁
  if (t.closest("[data-tg]")) return tgModal().then(() => tgStatus(view()));
  if (t.closest("[data-sky]")) return skyModal().then(() => skyStatus(view()));
  if (t.closest("[data-pk]")) return pkModal().then(() => pkStatus(view()));
  if (t.closest("[data-pin]")) return pinModal().then(() => pinStatus(view()));
  if (t.closest("[data-sess]")) return sessModal().then(() => sessStatus(view()));
  if (t.closest("[data-shows]")) return showsModal();
  if (t.closest("[data-pair]")) return pairModal().then(() => pairStatus(view()));
  const bk = t.closest("[data-bk]");
  if (bk) return bkModal(bk.dataset.bk, bk.dataset.label).then(() => bkStatus(view()));
  const nt = t.closest("[data-newtok]");
  if (nt) return newToken(nt.dataset.newtok, nt.dataset.label);
  const sc = t.closest("[data-selfcheck]");
  if (sc) { sc.disabled = true; SELFCHK = true; selfPaint(view()); return selfStatus(view(), true).finally(() => { sc.disabled = false; SELFCHK = false; selfPaint(view()); }); }   // 按鈕的字不變（使用者要求），狀態寫在下面
  const su = t.closest("[data-selfup]");
  if (su) return selfUpdate(view(), su.dataset.selfup === "*" ? null : [{node: su.dataset.selfup, kind:"self"}]);
  const sk = t.closest("[data-secchk]");
  if (sk) return secModal(sk.dataset.secchk);
  const cu = t.closest("[data-cloudup]");
  if (cu) return selfUpdate(view(), [{node: cu.dataset.cloudup, kind:"cloud"}]);
  const pv = t.closest("[data-val]");
  if (pv) {
    const raw = pv.dataset.val, k = pv.dataset.pref;
    if (String(getP(k)) === raw) return;
    setP(k, /^\d+$/.test(raw) ? +raw : raw);
    const grp = pv.closest("[data-slide]");   // 主題、配色風格、文字大小、主題色：選到的框（圈）滑過去，跟其他單選一樣
    if (grp) slideSel(() => grp.querySelectorAll("[data-val]").forEach(x => x.classList.toggle("on", x === pv)));
    return changed(k);
  }
  if (t.closest("[data-reset]")) {
    if (!await modal({icon:"reset", cls:"warn", title:"恢復預設值？", text:"外觀和顯示的內容換回原本的樣子，登入和通知不動。", ok:"恢復"})) return;
    PREF = JSON.parse(JSON.stringify(DEF)); store("vps-prefs", JSON.stringify(PREF));
    applyPrefs(); if (LIST.length) render(LIST);
    restart(); return toast("已恢復預設值");
  }
  if (t.closest("[data-dhome]")) return navGo("home");
}

/* ═════════ 機場起降：畫面程式在 web/fly.js，用到才下載（首頁打開比較快） ═════════ */
const FLYK = "vs-fly";                                    // 記住選的機場和分頁
const FLYS = (() => { try { return {ap:"", tab:"arr", ...JSON.parse(store(FLYK) || "{}")}; } catch(e) { return {ap:"", tab:"arr"}; } })();
const FLYFMT = {};                                         // 每個時區的時間格式只建一次（每次都建很慢）
const flyHM = (t, tz) => { const k = tz || "";
  if (!FLYFMT[k]) { try { FLYFMT[k] = new Intl.DateTimeFormat("zh-TW", {hour:"2-digit", minute:"2-digit", hourCycle:"h23", timeZone: tz || undefined}); } catch(e) { FLYFMT[k] = new Intl.DateTimeFormat("zh-TW", {hour:"2-digit", minute:"2-digit", hourCycle:"h23"}); } }
  return FLYFMT[k].format(t); };
const SHARE = (m => m ? "fs_" + m[1] : location.pathname === "/fly" ? new URLSearchParams(location.hash.slice(1)).get("s") || "" : "")(location.pathname.match(/^\/s\/([A-Za-z0-9]{8})$/));   // /s/八碼；以前的 /fly#s=…照樣能用
const FLYV = "/*@flyv*/";                                 // fly.js 的版本：換版本瀏覽器才重拿
let FLYLIB = null;
function flyLib(){
  return FLYLIB || (FLYLIB = new Promise((ok, no) => {
    const s = document.createElement("script"); s.src = "/fly.js?v=" + FLYV;
    s.onload = ok; s.onerror = () => { FLYLIB = null; s.remove(); no(); };   // 載入失敗：下次再試
    document.head.appendChild(s);
  }));
}
function flyEnter(btn){ return typeof flyOpen === "function" ? flyOpen(btn) : flyLib().then(() => flyOpen(btn), () => toast("機場起降打不開，請再試一次", "bad")); }
/* ═════════ 定時抓資料 ═════════ */
let timer;
const sleep = ms => new Promise(r => setTimeout(r, ms));
let BOOTED = false, REFRESHING = false, SPLASH_AT = 0;
const SPLASH_DELAY = 200, SPLASH_HOLD = 300, SPLASH_FADE = 140;
const splashT = setTimeout(() => {
  if (BOOTED) return;
  const sp = $("#splash"); if (!sp) return;
  SPLASH_AT = performance.now();
  sp.classList.add("show");
  const inn = sp.querySelector(".sp-in");
  if (inn && canAnim()) inn.classList.add("sm-fade-in");
}, SPLASH_DELAY);
function splashMsg(t){ const m = document.querySelector(".sp-msg"); if (m && m.textContent !== t) m.innerHTML = `<span>${esc(t)}</span>`; }
function endSplash(fade){
  if (BOOTED) return; BOOTED = true;
  clearTimeout(splashT);
  const sp = $("#splash"); document.documentElement.classList.remove("booting");
  if (!sp) return;
  if (!fade || !canAnim()) { sp.remove(); return; }
  void sp.offsetWidth;
  sp.classList.add("sm-fade-out");
  setTimeout(() => sp.remove(), SPLASH_FADE);
}
/* 背景讀到的資料（24 小時／7 天的曲線）：等畫面空下來再換上去 */
async function whenIdle(){ await settle(); if (LIST.length) render(LIST); }
/* 等介面動畫（收起、展開、移位）播完再更新畫面，最多等 0.9 秒，避免兩邊搶著動 */
const EXPHIDE = new Map();
const SMIN = new Set(["sm-page-push", "sm-page-pop", "sm-tab-in", "sm-reveal-in", "sm-fade-out"]);   // Sentinel Motion v2 進行中的換頁／展開／收起動畫
function uiBusy(){ return document.getAnimations().some(a => (a.id === "ui" || SMIN.has(a.animationName)) && a.playState === "running"); }
/* 手指還在畫面上、或頁面還在滑：新資料先等一下，滑停了才換上去，捲動時不會卡一下 */
let SCRT = 0, TOUCH = 0;
document.addEventListener("scroll", () => { SCRT = performance.now(); }, {passive:true, capture:true});
addEventListener("touchstart", () => { TOUCH = 1; }, {passive:true});
addEventListener("touchend", e => { if (!e.touches.length) TOUCH = 0; }, {passive:true});
addEventListener("touchcancel", () => { TOUCH = 0; }, {passive:true});
const scrolling = () => TOUCH || performance.now() - SCRT < 200;
async function settle(){
  const t0 = performance.now();
  for (;;) {
    const w = performance.now() - t0;
    if (!(uiBusy() && w < 900) && !(scrolling() && w < 4000)) break;
    await sleep(60);
  }
  await new Promise(r => requestAnimationFrame(r));       // 對齊下一格畫面再改
}
/* 30 分鐘的圖表資料：主機只傳上次之後的新點，這邊接起來（每台每次只多一兩筆，不用整段重傳） */
const HIST = {};
function histJoin(list){
  const seen = new Set();
  for (const s of list) {
    const k = keyOf(s), h = s.hist, o = HIST[k];
    seen.add(k);
    if (!h || !Array.isArray(h.t)) { if (o) s.hist = o; continue; }
    let m = h;
    if (h.part && o) {
      const last = o.t[o.t.length - 1] || 0, add = h.t.map((t, i) => t > last ? i : -1).filter(i => i >= 0);
      m = {};
      for (const f of Object.keys(o)) m[f] = o[f].concat(add.map(i => (h[f] || [])[i]));
      const end = m.t[m.t.length - 1] || 0, cut = m.t.findIndex(t => t >= end - 1800);
      if (cut > 0) for (const f of Object.keys(m)) m[f] = m[f].slice(cut);
      if (!add.length) m = o;                       // 沒有新的：用同一份，畫面就知道不用重畫
    } else if (h.part) { delete HIST[k]; s.hist = null; continue; }   // 這邊沒有前面的（不該發生）：下次整段要
    else { m = {}; for (const f of Object.keys(h)) if (f !== "part") m[f] = h[f]; }
    HIST[k] = m; s.hist = m;
  }
  for (const k in HIST) if (!seen.has(k)) delete HIST[k];
}
let TICKID = 0;
/* 舊版存著的存取密碼、舊版 localStorage 登入鑰匙、或一鍵登入網址：一律換成主機 HttpOnly Cookie，瀏覽器儲存區不再留鑰匙 */
async function upgradeTok(){
  let r;
  const cur = getTok(), keep = !!(window._t0_keep || store(KEY));
  window._t0_keep = false;
  if (/^vss_/.test(cur)) {
    try { r = await fetch("/api/session-cookie", {method:"POST", headers:{"X-Token":cur, "Content-Type":"application/json"}, cache:"no-store", body:"{}"}); }
    catch(e) { return true; }
    if (r.status === 401) { setTok(""); login("請重新登入"); endSplash(true); return false; }
    if (r.ok) setTok("cookie", keep);
    return true;
  }
  await DEVP;
  try { r = await fetch("/api/login", {method:"POST", headers:{"Content-Type":"application/json"}, cache:"no-store",
    body:JSON.stringify({pw:cur, keep, dev:devLabel(), os:devOs()})}); }
  catch(e) { return true; }                                     // 連不上：照舊用，等一下 tick 自己會處理
  if (r.status === 401) { setTok(""); login("密碼不對，再試一次"); endSplash(true); return false; }
  const d = await r.json().catch(() => ({}));
  if (d.ok && d.token) setTok("cookie", keep);
  return true;
}
async function tick(){
  clearTimeout(timer);
  const id = ++TICKID;                          // 同時有好幾個在讀：只用最新的那一次，舊的結果不畫
  const rq = new URLSearchParams(location.search).get("restore");
  if (rq) { RSW.code = rq.trim().toUpperCase(); sessionStorage.setItem("vs-rsw", RSW.code); history.replaceState(null, "", location.pathname); }
  if (RSW.code) return restoreScreen();
  if (!getTok()) { login(); endSplash(true); return; }
  if (getTok() !== "cookie" && !await upgradeTok()) return;
  if (document.hidden && LIST.length) return true;   // 已經切到背景：不抓也不畫，回來時馬上更新
  try {
    if (!BOOTED) splashMsg("讀取主機狀態…");
    const since = Object.fromEntries(Object.entries(HIST).map(([k, h]) => [k, h.t[h.t.length - 1]]).filter(x => x[1]));
    const r = await fetch("/api/all" + (Object.keys(since).length ? "?since=" + encodeURIComponent(JSON.stringify(since)) : ""), {headers:{"X-Token":getTok()}, cache:"no-store", signal: AbortSignal.timeout ? AbortSignal.timeout(20000) : undefined});   // 網路卡住最多等 20 秒，不會一直轉
    if (id !== TICKID || !getTok()) return true;
    if (r.status === 401) { const was = getTok(); setTok(""); LIST = []; for (const k in HIST) delete HIST[k]; login(was === "cookie" || /^vss_/.test(was) ? "請重新登入" : "密碼不對，再試一次"); endSplash(true); return; }
    if (r.status === 403 && (await r.clone().json().catch(() => ({}))).mustpin) {   // 還在用臨時 PIN 碼：先換掉
      endSplash(); if (window._mustPin) return true;
      window._mustPin = 1; await pinModal(true); window._mustPin = 0; return tick();
    }
    if (!r.ok) throw new Error("讀取主機狀態失敗");
    const data = await r.json();
    const receivedAt = new Date();
    if (id !== TICKID || !getTok()) return true;
    LOST0 = 0; if (LOST) { LOST = false; document.documentElement.classList.remove("lost"); }   // 又連上了：數字恢復、標題照實際狀況
    histJoin(data);
    const me = data.find(x => !x.node);
    if (new URLSearchParams(location.search).get("go") === "cloud" && me && me.cloud && !window._goCloud) {   // 直接打開雲端硬碟的網址：驗證好了就送回去
      window._goCloud = true;
      history.replaceState(null, "", location.pathname + location.hash);
      setTimeout(() => openCloud(me, true), 900);
    }
    const tz = -new Date().getTimezoneOffset();
    if (me && "bk_tz" in me && me.bk_tz !== tz && !window._tzSent) {   // 備份檔名上的時間跟這支手機／電腦一樣（所有主機一起用）
      window._tzSent = true;
      fetch("/api/backup", {method:"POST", headers:{"X-Token":getTok(), "Content-Type":"application/json"}, body:JSON.stringify({action:"tz", tz})}).catch(() => {});
    }
    if (me && me.build) {
      if (!window._build) {
        window._build = me.build;
      } else if (me.build !== window._build) upwReload("哨站已更新 ✨");   // 這台的哨兵剛更新好：重新載入換上新畫面
    }
    const firstBoot = !BOOTED;
    if (LIST.length) await settle();
    if (id !== TICKID || !getTok()) return true;  // 等的時候登出了，或已經有更新的一次
    if (document.hidden && BOOTED) return true;    // 抓到一半切到背景：先不畫（資料留到回來那次一起畫）
    lastStatusTime = receivedAt.toLocaleTimeString("zh-TW", {hour12:false});
    resumingStatus = false;
    render(data);
    if (firstBoot) {
      if (SPLASH_AT) {                             // 轉圈已經露臉：至少停 0.3 秒再淡出，不閃一下就滅
        const left = SPLASH_HOLD - (performance.now() - SPLASH_AT);
        if (left > 0) await sleep(left);
      }
      endSplash(true);
      if (getTok()) {
        if ((me && me.upall) || UPW.id || UPW.rows.length || sstore("vs-upmsg")) setTimeout(upwResume, 600);   // 主機那邊還在更新：進度視窗接著開
        setTimeout(wxRun, 1200);                   // 畫面出來後再問位置、抓天氣，不拖慢開啟
      }
    }
    if (!window._pw && getTok()) setTimeout(prewarmSet, 450);   // 畫面穩定後背景預先抓好設定頁狀態，切過去不跳一下
  } catch(e) {
    if (id !== TICKID) return false;
    if (resumingStatus) { resumingStatus = false; if (LIST.length) render(LIST); }
    if (!BOOTED) splashMsg("連線不上，正在重試…");
    const m = document.querySelector(".meta"); if (m && !LOST) m.innerHTML = `<span class="live off"></span>連線中斷，重試中…`;
    if (!LOST0) LOST0 = Date.now();
    if (!LOST && LIST.length && Date.now() - LOST0 > 15000) {   // 連不上超過 15 秒：標題改「連不上主機」、畫面上的數字變淡（都是舊的）
      LOST = true; document.documentElement.classList.add("lost"); render(LIST);
    }
    if (!(document.hidden && LIST.length)) timer = setTimeout(tick, 3000);
    return false;
  }
  if (document.hidden && LIST.length) return true;   // 看不到（切到別的分頁、App 在背景）：先不更新，回來馬上更新
  const busy = LIST.some(s => s.update && s.update.running);   // 更新中就看得勤一點
  timer = setTimeout(tick, busy ? 2000 : (PREF.refresh || 5) * 1000);
  return true;
}
/* 載入中的形狀（Material 3 的載入圖形）：一邊轉一邊在幾種圓潤形狀之間彈性變形；
   停下來時從當下的角度繼續往前轉到定位、形狀平順變回去，不會一下子跳回原樣 */
const LDSH = [blobSh(4, .2), blobSh(6, .3), blobSh(12, .18), blobSh(5, .24)];
const angOf = el => { const m = new DOMMatrix(getComputedStyle(el).transform); return (Math.atan2(m.b, m.a) * 180 / Math.PI + 360) % 360; };
function loader(el, a0 = 0){
  if (!canAnim() || !el) return () => {};
  const rest = el.style.clipPath || getComputedStyle(el).clipPath, seq = [rest, ...LDSH], n = seq.length;
  const k = seq.map((c, i) => ({clipPath: c, transform: `rotate(${a0 + i * 144}deg)`, easing: SPRING}));
  k.push({clipPath: rest, transform: `rotate(${a0 + n * 144}deg)`});
  const an = el.animate(k, {duration: T.mid * 1.2 * n, iterations: Infinity});
  return (to = el.style.clipPath || rest) => {
    const cp = getComputedStyle(el).clipPath, ang = angOf(el);
    let end = ang - ((ang - a0) % 360 + 360) % 360 + 360; if (end - ang < 60) end += 360;   // 往前轉到跟原本一樣的角度
    an.cancel(); el.style.clipPath = to;
    return el.animate([{clipPath: cp, transform: `rotate(${ang}deg)`}, {clipPath: to, transform: `rotate(${end}deg)`}],
      {duration: T.sp, easing: SPRING}).finished.catch(() => {});
  };
}
/* 按鈕在載入中的樣子；回傳「停下來」 */
function busy(btn){
  if (!canAnim()) return () => {};
  if (btn.classList.contains("blob")) {
    const bf = btn.querySelector(".bf"), g0 = btn.querySelector(".bg"), stop = loader(bf);
    const hide = g0.animate([{opacity: 1, transform: "none"}, {opacity: 0, transform: "scale(.4)"}], {duration: T.fast, easing: EASE, fill: "forwards"});
    return () => { stop(); hide.cancel(); };
  }
  const svg = btn.querySelector("svg");
  if (!svg) return () => {};
  const an = svg.animate([{transform: "rotate(0)"}, {transform: "rotate(-360deg)"}], {duration: T.long, iterations: Infinity, easing: EASE});   // 轉圈箭頭本來就是逆時針，往逆時針轉才是箭頭指的方向
  return () => { const ang = angOf(svg) - 360; an.cancel(); svg.animate([{transform: `rotate(${ang}deg)`}, {transform: "rotate(-360deg)"}], {duration: T.sp, easing: SPRING}); };
}
/* 手動重新整理（按鈕或下拉） */
async function refreshNow(btn){
  if (REFRESHING) return; REFRESHING = true;
  const stop = btn ? busy(btn) : () => {};
  try { const [ok] = await Promise.all([tick(), sleep(T.long)]); return ok; }
  finally { REFRESHING = false; stop(); }   // 出錯也一定要停下來，不然之後都不能再重新整理
}
/* 搜尋主機：打字就篩選左邊的清單 */
/* 手指按下去：按到的那一顆換成按下的顏色（.prs），放開或開始捲動就換回來（2026-12-03 拿掉擴散的水波紋，只留顏色）。
   等 60 毫秒確定不是要捲動才換；滑鼠用樣式表的 :hover、:active */
(function(){
  const SEL = ".crow,.tbi,.hcard,.li:not(div),.fapc,.ubtn,.iconbtn,.icbtn,.hmenu button,.addhost,.trf,.chats button,.sw button,.rh,.rb,.backbtn,.tbx,.side-icbtn,.tb,.dsb,.lft .fchip,.lbl button";
  addEventListener("pointerdown", e => {
    if (e.button || e.pointerType === "mouse") return;
    const el = e.target.closest(SEL);
    if (!el || el.disabled || el.closest(".pane")) return;
    const pid = e.pointerId, x0 = e.clientX, y0 = e.clientY;
    let done = false;
    const t = setTimeout(() => { if (!done) el.classList.add("prs"); }, 60);
    const end = ev => {
      if (ev.pointerId !== pid || done) return;
      if (ev.type === "pointermove" && Math.hypot(ev.clientX - x0, ev.clientY - y0) <= 8) return;
      done = true; clearTimeout(t); el.classList.remove("prs");
      removeEventListener("pointerup", end); removeEventListener("pointercancel", end); removeEventListener("pointermove", end);
    };
    addEventListener("pointerup", end); addEventListener("pointercancel", end); addEventListener("pointermove", end, {passive:true});
  }, {passive:true});
})();
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && !SHARE && !RSW.code && !window._mustPin && getTok()) {
    if (LIST.length) { resumingStatus = true; render(LIST); }
    tick();                              // 登入、還原畫面不要重畫（打到一半的密碼、選好的檔案會不見）
    wxRun();
  }
});
SHARE ? flyLib().then(() => shareBoot(), () => setTimeout(() => location.reload(), 3000)) : tick();
/* 不是按鈕但點得動的（IP、備份密碼、還原指令）：用鍵盤選到後按 Enter 或空白鍵也行 */
document.addEventListener("keydown", e => {
  const t = e.target;
  if ((e.key === "Enter" || e.key === " ") && t.matches && t.matches('[role="button"]:not(button)')) { e.preventDefault(); t.click(); }
});
