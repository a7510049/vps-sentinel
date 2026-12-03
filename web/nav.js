/* ═════════ 導覽：現在在哪一頁、瀏覽紀錄、浮在上面的選單和對話框 ═════════
   這個檔案只管「在哪裡」，畫面怎麼畫在 app.js。三種介面、手機和電腦寬度共用同一份位置：

   STK：一層一層，第一個是最底層（四個分頁：home 主機、tools 工具、all 紀錄、set 設定），後面是推進來的
        i:主機資訊、set:分類（設定裡的一頁）。主機不再是一頁：在主機分頁原地展開（app.js 的 EXP），
        要去某一台（h:主機）＝回到主機分頁、展開那台、捲過去（hostGo）。電腦寬度的欄也是從 STK 算出來（navDerive）：
        中間是最上面那個不是主機資訊的（分頁或設定裡的一頁），右邊是主機卡，打開主機資訊時換成那台的資訊。
   瀏覽紀錄：每一筆都存一整份位置（vs:1、nv:{s:STK, m:SEL}），上一頁、下一頁、重新整理都照那一筆還原，
        不再靠「第幾層」去猜。u＝這一筆底下連著幾筆是它的上一層（app 裡的返回鈕能不能直接交給瀏覽器退）。
   浮層（選單、對話框、Android 搜尋列）：打開時記一筆 ov:代號，上一頁先關最上面的；自己關掉時把那筆退掉。
        關掉的同一刻又打開別的（選單點了開對話框、跳到別頁），直接沿用那一筆，不會多一格也不會被退回去。
   瀏覽器的上一頁是非同步的：自己退的那一下還沒回來之前，後面要改紀錄的動作先排隊（hNow），不會互相踩到。 */
let STK = ["home"];                 // 現在的位置（見上面）
let SEL = "";                       // 舊版留下的（瀏覽紀錄裡的 m），現在只記最後打開資訊的那台
let MAIN = "", LEFT = "home";       // 電腦寬度：右邊打開資訊的那台主機（沒有就是空的，右邊是主機卡）、中間那一頁；由 STK 算出來
let NAVDIR = 0, NAVK = 0;           // 換畫面的方向（1 推進、-1 退回、0 原地換、2 換分頁）；現在這筆紀錄的編號
const isSetId = x => x === "set" || /^set:/.test(x);
const isHostId = x => /^i:./.test(x);   // 推進來的主機資訊（主機本身不再推進一層）
const navSnap = () => ({s: STK.slice(), m: SEL});
const stkSave = () => { sstore("vs-stk", JSON.stringify(STK)); sstore("vs-main", SEL); };

/* 整理成合理的樣子：不存在的主機拿掉、最底層是最後一個分頁、主機資訊只留最後一個；舊版的「主機」分頁（list）就是現在的主機分頁 */
function navNorm(a){
  a = (Array.isArray(a) ? a : []).map(x => String(x) === "list" ? "home" : String(x)).filter(x => ROOTS.includes(x) || isHostId(x) || /^set:\w+$/.test(x));
  if (LIST.length) a = a.filter(x => !isHostId(x) || LIST.some(s => keyOf(s) === x.slice(2)));
  a = a.filter((x, i) => !/^set:/.test(x) || (i > 0 && isSetId(a[i - 1])));
  let r = -1; a.forEach((x, i) => { if (ROOTS.includes(x)) r = i; });
  a = r < 0 ? ["home", ...a] : a.slice(r);
  a = a.filter((x, i) => !isHostId(x) || !a.slice(i + 1).some(isHostId));
  return a.filter((x, i) => x !== a[i - 1]);
}
/* 電腦寬度：中間、右邊照 STK 算；右邊是主機卡，打開主機資訊時是那台的資訊 */
function navDerive(){
  const hk = [...STK].reverse().find(isHostId);
  if (hk) SEL = hk.slice(2);
  MAIN = hk ? hk.slice(2) : "";
  LEFT = [...STK].reverse().find(x => !isHostId(x)) || "home";
}
/* 兩份位置一不一樣 */
const navSame = (a, b) => !!a && !!b && a.m === b.m && (a.s || []).join("\n") === (b.s || []).join("\n");
function navDirOf(a, b){
  if (a.length === 1 && b.length === 1 && a[0] !== b[0]) return 2;
  return b.length > a.length ? 1 : b.length < a.length ? -1 : 0;
}

/* ── 瀏覽紀錄：一次只做一件事 ── */
const HQ = {busy: 0, q: [], t: 0};
function hNow(fn){ if (HQ.busy) HQ.q.push(fn); else fn(); }
function hGo(n){ hNow(() => { HQ.busy = 1; clearTimeout(HQ.t); HQ.t = setTimeout(hFree, 900); history.go(n); }); }   // 900 毫秒還沒回來（沒有上一筆）：照樣放行
const hBack = () => hGo(-1);
function hFree(){ clearTimeout(HQ.t); HQ.busy = 0; while (!HQ.busy && HQ.q.length) HQ.q.shift()(); }
const hCur = () => history.state || {};
/* 這一筆的東西已經不在了（選單、對話框關掉了，機場起降關掉了）：沒辦法還原，經過時跳過 */
function deadEntry(st){
  if (!st) return false;
  if (st.ov && !OVS.some(o => o.t === st.ov)) return true;
  if (st.fly && !document.getElementById("fly")) return true;
  if (st.frad && !(typeof FRAD !== "undefined" && FRAD)) return true;
  return false;
}
/* 記一筆新的位置（推進一層）：最上面那筆是剛關掉的浮層就直接拿來用 */
function hPush(extra = {}){
  const st = hCur(), reuse = deadEntry(st);
  const base = reuse ? st : {...st, k: (st.k || 0) + 1, u: (st.u || 0) + 1};
  const e = {...base, vs: 1, nv: navSnap(), ...extra};
  delete e.ov; delete e.fly; delete e.frad; Object.assign(e, extra);
  NAVK = e.k || 0;
  try { reuse ? history.replaceState(e, "") : history.pushState(e, ""); } catch(err) {}
}
/* 改寫現在這一筆（原地換、換分頁） */
function hReplace(extra = {}){
  const st = hCur(), e = {...st, vs: 1, nv: navSnap(), k: st.k || 0, u: st.u || 0, ...extra};
  try { history.replaceState(e, ""); } catch(err) {}
}
/* 給機場起降用：記一筆（帶 fly、frad 這類標記），位置照舊 */
function hMark(extra){ hNow(() => hPush(extra)); }

/* ── 換位置 ── */
function navPaint(dir){
  navDerive();
  NAVDIR = dir; slideSel(() => { if (LIST.length) render(LIST); }); NAVDIR = 0;   // 分頁列（手機）、側欄（電腦）選到的那塊底左右滑過去：不管是點分頁、返回還是上一頁都一樣
}
/* 換到 a（how：push 推進一層、replace 原地換）；排在還沒回來的上一頁後面 */
function navTo(a, how, dir, extra){
  hNow(() => {
    if (deadEntry(hCur()) && how === "replace") { hBack(); return navTo(a, how, dir, extra); }   // 剛關掉的選單那筆先退掉，再改這一筆
    const b = navNorm(a), d = dir != null ? dir : navDirOf(STK, b);
    if (b.join("\n") === STK.join("\n") && how !== "force") return;
    STK = b; navDerive(); stkSave();
    how === "push" ? hPush() : hReplace(extra);
    navPaint(d);
  });
}
/* 往上退 n 層：紀錄裡底下就是上一層的，交給瀏覽器退（上一頁、下一頁才對得起來）；不是的話自己換 */
function navUp(n, target){
  hNow(() => {
    const st = hCur();
    if (deadEntry(st)) { hBack(); return navUp(n, target); }
    const u = st.u || 0;
    if (u >= n) return hGo(-n);
    if (u > 0) { hGo(-u); return hNow(() => navTo(target, "replace", -1)); }
    navTo(target, "replace", -1);
  });
}
/* 往哪裡去：home、tools、all、set、set:分類、h:主機（展開那台）、i:主機資訊 */
function navGo(id){
  closeMenu(); hideTip();
  if ($("#fly")) flyClose();
  if (id === "list") id = "home";
  if (id.startsWith("h:")) return hostGo(id.slice(2));
  if (ROOTS.includes(id)) return tabGo(id);
  if (DESK.matches) return deskGo(id);
  if (STK[STK.length - 1] === id) return;
  navTo([...STK, id], "push", 1);
}
/* 電腦寬度：設定裡的分類推進中間一層；主機資訊推進右邊一層（再點一次收回，換別台是原地換） */
function deskGo(id){
  navDerive();
  const top = STK[STK.length - 1], page = STK.filter(x => !isHostId(x));
  if (isSetId(id)) return top !== id && navTo([...page, id], "push", 1);
  if (top === id) return isHostId(id) ? navBack() : undefined;
  const push = !isHostId(top);
  navTo([...page, id], push ? "push" : "replace", push ? 1 : 0);
}
/* 去某一台（紀錄點一則、狀況那一行、主機資訊的返回）：回到主機卡那一欄、展開那台、捲過去
   手機：不在主機分頁就換過去；電腦寬度：右邊開著主機資訊就先收回 */
function hostGo(k){
  expSet(k, true);
  HOSTGO = k;
  if (DESK.matches) {
    navDerive();
    if (MAIN) return navBack("d");   // 右邊一直是主機卡（中間那欄不用換）
    return render(LIST);
  }
  if (STK.length === 1 && STK[0] === "home") return render(LIST);
  if (STK[0] === "home") return navUp(STK.length - 1, ["home"]);
  tabGo("home");
}
/* 返回鈕、Esc、往右滑：退一層
   夠寬時只退看得到「返回」的那一欄（col p：中間的設定頁；col d：右邊的主機資訊；沒給就是最上面那個）：
   要退的剛好在最上面交給瀏覽器退，不是的話原地拿掉那一層 */
function navBack(col){
  closeMenu(); hideTip();
  if (DESK.matches) {
    navDerive();
    const right = isHostId;
    const want = x => col === "d" ? right(x) : col === "p" ? /^set:/.test(x) : /^set:/.test(x) || right(x);
    let i = -1; STK.forEach((x, j) => { if (j && want(x)) i = j; });
    if (i < 1) return;
    if (i === STK.length - 1) return navUp(1, STK.slice(0, -1));
    // 兩欄都有返回時，關掉不在最上面的那一層後，瀏覽器底下的紀錄仍有那一層：之後的返回不能再交給瀏覽器退（平板寬度也一樣）
    return navTo(STK.filter((x, j) => j !== i), "replace", -1, {u:0});
  }
  if (STK.length > 1) navUp(1, STK.slice(0, -1));
}
/* 換分頁（手機下面的分頁列、電腦左邊的側欄）。離開「主機」分頁（home）記一筆（返回先回主機分頁，不會一下就離開網站），
   分頁之間互換只改那一筆；回到主機分頁＝退掉那一筆 */
function tabGo(id){
  closeMenu(); hideTip();
  if (STK.length === 1 && STK[0] === id) {   // 再點一次同一個分頁：捲回最上面（紀錄是最新的在最下面：捲到最下面）
    const sc = $("#app :is(.stage,.pcol)>.scr:not(.gone,.under) :is(.lscroll,.mscroll,.rscroll)");
    if (sc) sc.scrollTop = sc.classList.contains("tlb") ? sc.scrollHeight : 0;   // 直接跳過去，不慢慢捲
    return;
  }
  hNow(function go(){
    const st = hCur();
    if (deadEntry(st)) { hBack(); return hNow(go); }
    PINED = false;
    if (id === "home" && st.tb) return hGo(-Math.max(1, st.k | 0));   // 一次退回第一層（主機分頁）；只退一層的話，主機分頁選了主機、開了資訊再切走時會停在主機分頁
    if (SIDE() && id === "home" && STK[0] === "home" && STK.length > 1) return navUp(STK.length - 1, ["home"]);
    const was = STK;
    STK = navNorm([id]); navDerive(); stkSave();
    if (id !== "home" && !st.tb) hPush({tb:1}); else hReplace();
    navPaint(navDirOf(was, STK));
  });
}
/* 換了介面（iOS／Android／電腦）、寬窄互換、主機變少：位置整理一次，改寫現在這一筆 */
function navFix(){
  const b = navNorm(STK);
  navDerive();
  if (b.join("\n") !== STK.join("\n")) { STK = b; navDerive(); stkSave(); hNow(() => hReplace()); }
}

/* ── 上一頁、下一頁 ── */
addEventListener("popstate", () => {
  const ours = HQ.busy, st = history.state;
  if (ours) { clearTimeout(HQ.t); HQ.busy = 0; }
  if (!st || !st.vs) { hReplace({k:NAVK}); return hFree(); }   // 不是這裡記的（網址的 #）：改成現在的位置
  const back = (st.k || 0) <= NAVK;
  NAVK = st.k || 0;
  ovSync(st.ov || 0);
  const dead = deadEntry(st);
  if (st.nv && !navSame(st.nv, navSnap())) {
    const b = navNorm(st.nv.s), was = STK;
    SEL = st.nv.m || SEL; STK = b; navDerive(); stkSave();
    navPaint(navDirOf(was, b));
  }
  if (dead) { HQ.busy = 1; HQ.t = setTimeout(hFree, 900); return back ? history.back() : history.forward(); }   // 關掉的浮層那一筆：照原本的方向跳過去
  hFree();
});
/* 打開網頁：照這一筆紀錄（重新整理）或暫存（同一個分頁再打開）還原；沒有紀錄的話一層一層補上，返回才退得回去 */
function navBoot(){
  const st = history.state;
  let s;
  try { s = st && st.vs && st.nv ? st.nv.s : JSON.parse(sstore("vs-stk") || "null"); } catch(e) {}
  SEL = (st && st.vs && st.nv && st.nv.m) || sstore("vs-main") || "";
  STK = navNorm(s || ["home"]); navDerive(); stkSave();
  if (st && st.vs) { NAVK = st.k || 0; if (st.ov || st.fly || st.frad) hReplace({ov:0, fly:0, frad:0}); return; }   // 重新整理：浮層、機場起降不會還在
  const all = STK, root = all[0] !== "home" ? ["home", all[0]] : [all[0]];
  try {
    STK = [root[0]]; history.replaceState({...(st || {}), vs:1, nv:navSnap(), k:0, u:0}, "");
    let k = 0;
    if (root.length > 1) { STK = [root[1]]; history.pushState({vs:1, nv:navSnap(), k:++k, u:1, tb:1}, ""); }
    for (let i = 1; i < all.length; i++) { STK = all.slice(0, i + 1); history.pushState({vs:1, nv:navSnap(), k:++k, u:(history.state.u || 0) + 1, tb:history.state.tb || 0}, ""); }
    NAVK = k;
  } catch(e) {}
  STK = all;
}

/* ── 浮層：選單、對話框、Android 搜尋列 ── */
const OVS = [];                      // 開著的：{t 代號, el, close}
let OVT = Date.now();                // 代號一直往上加（重新整理前的舊代號一定比較小）
/* 打開時記一筆（close：被上一頁關掉時怎麼關；沒給的話選單用 closeMenu、對話框用它自己的 _esc） */
function histMark(el, close){
  if (!el || el._ovt) return;
  const o = {t: ++OVT, el, close: close || (() => { if (el === window._menu) closeMenu(); else if (el._esc) el._esc(); })};
  el._ovt = o.t; OVS.push(o);
  hNow(() => {
    if (!OVS.includes(o)) return;                 // 還沒輪到就已經關了
    const st = hCur();
    if (deadEntry(st) && st.ov) { try { history.replaceState({...st, ov:o.t}, ""); } catch(e) {} return; }   // 剛關掉的那個（例如選單點了開對話框）：沿用那一筆
    const e = {...st, vs:1, nv:navSnap(), k:(st.k || 0) + 1, u:(st.u || 0) + 1, ov:o.t};
    NAVK = e.k;
    try { history.pushState(e, ""); } catch(err) {}
  });
}
/* 自己關掉（點旁邊、×、Esc、點了選項）：把它那一筆退掉；同一刻又打開別的或換頁的話，那邊會直接沿用 */
function histDrop(el){
  const i = OVS.findIndex(o => o.el === el); if (i < 0) return;
  const o = OVS[i]; OVS.splice(i, 1);
  if (o.pop) return;                              // 是上一頁關的：紀錄已經退了
  setTimeout(() => hNow(() => { const st = hCur(); if (st.ov === o.t) hBack(); }), 0);
}
/* 上一頁到了某一筆：比它晚打開的浮層全部關掉（最上面的先關） */
function ovSync(at){
  for (const o of OVS.slice().reverse()) if (o.t > at) { o.pop = 1; const i = OVS.indexOf(o); if (i >= 0) OVS.splice(i, 1); try { o.close(); } catch(e) {} }
}
const ovOpen = () => OVS.length > 0;
