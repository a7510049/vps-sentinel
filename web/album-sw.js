/* 相簿的照片是加密送來的：在看的人的瀏覽器裡解開，再交給網頁（直接抓網址、用下載工具拿到的是亂碼） */
const KEYS = new Map();                                       // "相簿代碼|鑰匙代號" → 解密鑰匙（Promise）
const GEN = new Map();                                        // 相簿代碼 → 清除世代（清除時遞增，防止進行中的抓取回寫）
const genOf = code => GEN.get(code) || 0;
const b64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
const ENC = new TextEncoder();

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

function keyOf(code, kid, fresh, gen){
  const id = code + "|" + kid;
  if (!fresh && KEYS.has(id)) return KEYS.get(id);
  const p = (async () => {
    try {
      const r = await fetch(`/a/${code}/k`, {credentials:"same-origin", cache:"no-store"});
      if (!r.ok) return null;
      const j = await r.json();
      if (!j || !j.k || genOf(code) !== gen) return null;
      const k = await crypto.subtle.importKey("raw", b64(j.k), "AES-GCM", false, ["decrypt"]).catch(() => null);
      if (!k || genOf(code) !== gen) return null;
      if (j.id !== kid) { KEYS.set(code + "|" + j.id, Promise.resolve(k)); return "old"; }
      return k;
    } catch (e) { return null; }
  })();
  KEYS.set(id, p);
  p.then(k => { if ((!k || k === "old" || genOf(code) !== gen) && KEYS.get(id) === p) KEYS.delete(id); });
  return p;
}

/* 解開過的照片在這裡留一份（只在記憶體，關掉就沒了）：同一張再用到（看大圖、換大小、捲回來）直接給，不用再下載、再解開；iPhone 不留的話看大圖會先糊一秒 */
const MEM = new Map(), MEMMAX = 96 * 1024 * 1024;
let memSz = 0;
function memPut(u, buf, type){
  if (buf.byteLength > 12 * 1024 * 1024) return;
  if (MEM.has(u)) { memSz -= MEM.get(u).buf.byteLength; MEM.delete(u); }
  MEM.set(u, {buf, type}); memSz += buf.byteLength;
  for (const [k, v] of MEM) { if (memSz <= MEMMAX) break; MEM.delete(k); memSz -= v.buf.byteLength; }
}
const memRes = h => new Response(h.buf, {status:200, headers:{"Content-Type":h.type, "Cache-Control":"no-store"}});
const rawRes = r => new Response(r.buf, {status:r.status, headers:r.type ? {"Content-Type":r.type, "Cache-Control":"no-store"} : {"Cache-Control":"no-store"}});
const INFLIGHT = new Map();

function cacheKey(u){
  const v = u.searchParams.get("v");
  return u.pathname + (v ? "?v=" + v : "");
}

const MIME_OK = /^image\/(jpeg|png|webp|gif|avif)$/;
async function fetchDec(req, code, ck, gen, again){
  const r = await fetch(again ? new Request(req, {cache:"reload"}) : req);
  const kid = r.headers.get("X-Alb-E");
  if (!kid || !r.ok) {
    const type = r.ok ? (r.headers.get("Content-Type") || "") : "";
    const buf = r.ok ? await r.arrayBuffer() : new ArrayBuffer(0);
    return {raw:{status:r.status, type, buf}};
  }
  const b = await r.arrayBuffer();
  if (b.byteLength < 28) return {raw:{status:502, type:"", buf:new ArrayBuffer(0)}};
  const iv = new Uint8Array(b, 0, 12), ct = new Uint8Array(b, 12), aad = ENC.encode(new URL(req.url).pathname);
  let keyErr = false;
  for (const fresh of [false, true]) {
    const k = await keyOf(code, kid, fresh, gen);
    if (!k) { keyErr = true; break; }
    if (k === "old") break;                                   // 鑰匙已輪換：跳出直接重抓一次新版密文
    try {
      const p = await crypto.subtle.decrypt({name:"AES-GCM", iv, additionalData:aad}, k, ct);
      if (genOf(code) !== gen) return {raw:{status:403, type:"", buf:new ArrayBuffer(0)}};
      const t = r.headers.get("X-Alb-T") || "";
      const h = {buf:p, type:MIME_OK.test(t) ? t : "image/jpeg"};
      memPut(ck, p, h.type);
      return {h};
    } catch (e) {}
  }
  if (again || keyErr || genOf(code) !== gen) return {raw:{status:502, type:"", buf:new ArrayBuffer(0)}};
  return fetchDec(req, code, ck, gen, true);                  // 存著的是舊鑰匙加密的：重拿一次
}

async function open(req, code, ck, clientId){
  if (clientId) {
    const cl = await self.clients.get(clientId);
    if (cl && cl.url) {
      const cu = new URL(cl.url);
      if (cu.origin !== self.location.origin || !(cu.pathname === "/a/" + code || cu.pathname.startsWith("/a/" + code + "/"))) {
        return new Response("", {status:403});
      }
    }
  }
  const hit = MEM.get(ck);
  if (hit) { MEM.delete(ck); MEM.set(ck, hit); return memRes(hit); }   // 最近用到的放最後，滿了先丟最久沒用的
  const gen = genOf(code);
  let p = INFLIGHT.get(ck);
  if (!p) {
    p = fetchDec(req, code, ck, gen, false).finally(() => { if (INFLIGHT.get(ck) === p) INFLIGHT.delete(ck); });
    INFLIGHT.set(ck, p);
  }
  const out = await p;
  if (genOf(code) !== gen) return new Response("", {status:403});
  return out.h ? memRes(out.h) : rawRes(out.raw);
}

self.addEventListener("message", e => {
  const d = e.data;
  if (!d || d.type !== "clear" || typeof d.code !== "string" || !/^[A-Za-z0-9]{10}$/.test(d.code)) return;
  if (e.source && e.source.url && new URL(e.source.url).origin !== self.location.origin) return;
  GEN.set(d.code, genOf(d.code) + 1);
  const pref = `/a/${d.code}/`;
  for (const [k, v] of MEM) { if (k.startsWith(pref)) { MEM.delete(k); memSz -= v.buf.byteLength; } }
  for (const k of [...INFLIGHT.keys()]) { if (k.startsWith(pref)) INFLIGHT.delete(k); }
  for (const k of [...KEYS.keys()]) { if (k.startsWith(d.code + "|")) KEYS.delete(k); }
});

self.addEventListener("fetch", e => {
  const q = e.request;
  if (q.method !== "GET" || q.destination !== "image") return;   // 只解開網頁上的 <img>：直接打開網址、「儲存圖片」、下載都照樣是亂碼
  const u = new URL(q.url);
  if (u.origin !== self.location.origin) return;
  const m = u.pathname.match(/^\/a\/([A-Za-z0-9]{10})\/i\/[0-9a-f]{12}\/[slqxady]$/);
  if (!m) return;
  e.respondWith(open(q, m[1], cacheKey(u), e.clientId));
});
