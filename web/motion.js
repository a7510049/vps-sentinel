/* ═════════ 哨站動態（motion.js）═════════
   時間和曲線：IBM Carbon 的級距（110／150／240／400 毫秒；進場先快後慢、退場先慢後快）和錯開出場（每個差二十幾毫秒、總長不超過 500 毫秒；
   順序是標題→內容→圖表最後），時長照 NN/g 的建議（小回饋 100 上下、整塊 200～300、超過 500 就像在拖）。
   做法照 GSAP 技能：只動位置和透明度（交給顯示卡）、一組畫面用一個節拍編排先後、動到一半可以被打斷接續（數字從現在顯示的值接著滾）、
   看不到的不跑、網頁在背景不跑、系統設了減少動態或設定裡關掉動畫就直接換。
   不用任何外部程式庫：全部是瀏覽器內建的動畫介面和一個共用的畫面計時（GSAP 的授權和大小沒查，先不引進）。
   單一關鍵影格一定要寫 offset:0（不寫會被當成「終點」，條會從現在的長度縮到 0 再彈回來）。
   每 5 秒的自動更新只做三件輕的事：數字滾到新值、條和儀表滑到新長度、狀態變差或恢復時那一列亮一下；其他一律直接換，不閃。 */
const GM = (() => {
  const D = {fast:110, base:150, mid:240, slow:400};
  const C = {std:"cubic-bezier(.2,0,.38,.9)", enter:"cubic-bezier(0,0,.38,.9)", exit:"cubic-bezier(.2,0,1,.9)", xenter:"cubic-bezier(0,0,.3,1)"};
  const ok = () => canAnim() && !document.hidden;
  /* 看得到的才動：只看上下（推進時整層還在畫面外往旁邊滑，左右不能算） */
  const seen = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight + 24; };
  /* 會依序出現的最小單位：一列、一張卡、一個小標題；外框不動，裡面的東西各自出現 */
  const LEAF = ".crow,.li,.qa,.qk,.prof,.hsec,.lbl,.tile,.cc,.hlth,.ovc,.lban,.sumc,.hcard,.ev,.hbanner,.tgh,.calm,.foot,.selfrow,.hnote,.dseg,.fchips";
  const SKIP = ".tbar,.dock,.tabbar,.sidebar,[data-nogm]";
  const PN = /^(-?\d+(?:\.\d+)?)(%?)$/;

  /* ── 數字滾動：共用一個計時，同時最多 16 個；被打斷時從現在顯示的值接著滾 ── */
  const R = new Map();
  let raf = 0;
  const ease = p => 1 - Math.pow(1 - p, 3);
  function step(now){
    raf = 0;
    R.forEach((r, el) => {
      if (!el.isConnected) return R.delete(el);
      const p = (now - r.t0) / r.dur;
      if (p < 0) return;
      const q = Math.min(1, p);
      el._gv = r.from + (r.to - r.from) * ease(q);
      el.textContent = r.fmt(q >= 1 ? r.to : el._gv);
      if (q >= 1) R.delete(el);
    });
    if (R.size) raf = requestAnimationFrame(step);
  }
  const fmtOf = (d, suf) => v => v.toFixed(d) + suf;
  function set(el, to, d = 0, o = {}){
    const suf = o.suf || "", fmt = fmtOf(d, suf), run = R.get(el);
    if (run && run.to === to) return;
    const cur = o.from != null ? o.from : run ? el._gv : parseFloat(el.textContent);
    const tiny = Math.pow(10, -d) / 2;
    if (!isFinite(cur) || Math.abs(to - cur) < tiny || !ok() || (!run && R.size >= 16)) { R.delete(el); el._gv = to; el.textContent = fmt(to); return; }
    el._gv = cur;
    if (o.from != null) el.textContent = fmt(cur);
    R.set(el, {from:cur, to, fmt, t0:performance.now() + (o.delay || 0), dur:o.dur || D.slow});
    if (!raf) raf = requestAnimationFrame(step);
  }
  /* 自動更新時小數點以外的文字（「7%」）：新舊都是數字加同一個單位才滾；回傳 true 就是已經處理 */
  function text(el, nv){
    const a = PN.exec(el.textContent.trim()), b = PN.exec(String(nv).trim());
    if (!ok() || !a || !b || a[2] !== b[2]) return false;
    const d = (b[1].split(".")[1] || "").length;
    set(el, +b[1], d, {suf:b[2]});
    return true;
  }
  document.addEventListener("visibilitychange", () => { if (document.hidden) { R.forEach((r, el) => { el.textContent = r.fmt(r.to); el._gv = r.to; }); R.clear(); } });

  /* ── 一組畫面依序出現：標題先、內容一個接一個、圖表最後；回傳這一段全部結束的時間（毫秒），沒有可動的回傳 -1 ── */
  function targets(root){
    const out = [];
    const walk = el => {
      if (out.length >= 20 || el.nodeType !== 1 || el._leaving || el.hidden || el.matches(SKIP)) return;
      if (el.matches(LEAF)) { if (seen(el)) out.push(el); return; }
      for (const c of el.children) walk(c);
    };
    for (const c of root.children) walk(c);
    return out.slice(0, 20);
  }
  /* 一塊東西浮上來（淡入加上移 10px）：一組畫面依序出現、以及背景讀完資料後才冒出來的區塊（例如「2 項有新版」）都用這一個 */
  const lift = (el, delay = 0) => { if (ok() && el && el.animate) el.animate([{opacity:0, transform:"translateY(10px)"}, {opacity:1, transform:"none"}], {duration:D.mid, delay, easing:C.xenter, fill:"backwards", id:"ui"}); };
  function rise(root, delay = 0){
    if (!ok() || !root) return -1;
    root.querySelectorAll(".tlb").forEach(sc => { if (!sc._tl) sc.scrollTop = sc.scrollHeight; });   // 紀錄停在最新：先捲到最下面再挑要動的，不然動的是看不到的舊紀錄
    const els = targets(root), n = els.length;
    if (!n) return -1;
    const gap = Math.min(28, 320 / n);
    els.forEach((el, i) => lift(el, delay + i * gap));
    return delay + (n - 1) * gap + D.mid;
  }
  /* 數字從 0 滾到現在的值、條從 0 長出來、儀表指針轉過去、圖表由左往右畫出來（圖表最後，晚一點開始） */
  const all = (root, sel) => (root.matches && root.matches(sel) ? [root] : []).concat([...root.querySelectorAll(sel)]);
  function fill(root, delay = 0, chartAt = delay + 120){
    if (!ok() || !root) return;
    const dur = D.slow + 120;
    let n = 0;
    all(root, ".num[data-v]").forEach(e => { if (n < 16 && seen(e)) { n++; set(e, +e.dataset.v || 0, +e.dataset.d || 0, {from:0, delay, dur}); } });
    all(root, ".mbl .num").forEach(e => { const m = PN.exec(e.textContent.trim()); if (m && n < 16 && seen(e)) { n++; set(e, +m[1], 0, {from:0, suf:m[2], delay, dur}); } });
    all(root, ".mbt>i,.wv>i").forEach(e => { if (seen(e)) e.animate([{transform:"scaleX(0)", offset:0}], {duration:dur, delay, easing:C.xenter, fill:"backwards"}); });
    all(root, ".lgn").forEach(e => { if (seen(e)) e.animate([{transform:"rotate(-90deg)", offset:0}], {duration:dur, delay, easing:C.xenter, fill:"backwards"}); });
    all(root, ".lgv").forEach(e => { if (seen(e)) e.animate([{strokeDasharray:"0 100", offset:0}], {duration:dur, delay, easing:C.xenter, fill:"backwards"}); });
    draw(root, chartAt);
  }
  /* 圖表由左往右畫出來（第一次出現、切換 30分／24時／7天；每 5 秒的更新不畫） */
  function draw(root, delay = 0){
    if (!ok() || !root) return;
    let k = 0;
    all(root, "svg.chart").forEach(e => { if (seen(e)) e.animate([{clipPath:"inset(0 100% 0 0)"}, {clipPath:"inset(0 0 0 0)"}], {duration:D.slow + 120, delay:delay + (k++) * 80, easing:C.xenter, fill:"backwards"}); });
  }
  const enter = (root, delay = 0) => { const end = rise(root, delay); if (end < 0) return false; fill(root, delay + 60, Math.max(delay + 120, end - D.mid)); return true; };

  /* ── 狀態變差或恢復：那一列的底色亮一下就退 ── */
  function ping(el, lv){
    if (!ok() || !el || !el.animate || !seen(el)) return;
    const c = lv === "bad" ? "--bad" : lv === "warn" ? "--warn" : "--ok";
    el.animate([{backgroundColor:`color-mix(in srgb, var(${c}) 26%, transparent)`, offset:0}], {duration:700, easing:C.std});
  }

  /* ── 圖示的線條一筆一筆畫出來（成功打勾、提醒圖示） ── */
  function stroke(svg, delay = 0){
    if (!ok() || !svg) return;
    svg.querySelectorAll("path,circle,line,polyline").forEach((x, i) => {
      x.setAttribute("pathLength", "1");
      x.animate([{strokeDasharray:"1 1", strokeDashoffset:1}, {strokeDasharray:"1 1", strokeDashoffset:0}], {duration:D.mid + 80, delay:delay + i * 60, easing:C.xenter, fill:"backwards"});
    });
  }
  return {D, C, ok, rise, lift, fill, draw, enter, set, text, ping, stroke};
})();
