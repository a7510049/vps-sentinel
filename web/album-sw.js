/* 相簿的照片是加密送來的：在看的人的瀏覽器裡解開，再交給網頁（直接抓網址、用下載工具拿到的是亂碼） */
const KEYS = new Map();                                       // 相簿、權限版本與鑰匙代號 → 解密鑰匙（Promise）
const GEN = new Map();                                        // 清除時遞增，避免仍在下載的圖片回寫
const albumPath = scope => scope.split("|", 1)[0];
const genOf = scope => `${GEN.get(albumPath(scope)) || 0}:${GEN.get(scope) || 0}`;
const b64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
const ENC = new TextEncoder();

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

function keyOf(scope, kid, fresh, gen){
  const id = scope + "|" + kid;
  if (!fresh && KEYS.has(id)) return KEYS.get(id);
  const p = (async () => {
    try {
      const r = await fetch(`/a/${albumPath(scope)}/k`, {credentials:"same-origin", cache:"no-store"});
      if (!r.ok) return null;
      const j = await r.json();
      if (!j || !j.k || genOf(scope) !== gen) return null;
      const k = await crypto.subtle.importKey("raw", b64(j.k), "AES-GCM", false, ["decrypt"]).catch(() => null);
      if (!k || genOf(scope) !== gen) return null;
      if (j.id !== kid) { KEYS.set(scope + "|" + j.id, Promise.resolve(k)); return "old"; }
      return k;
    } catch (e) { return null; }
  })();
  KEYS.set(id, p);
  p.then(k => { if ((!k || k === "old" || genOf(scope) !== gen) && KEYS.get(id) === p) KEYS.delete(id); });
  return p;
}

/* 解開過的照片在這裡留一份（只在記憶體，關掉就沒了）：同一張再用到（看大圖、換大小、捲回來）直接給，不用再下載、再解開；iPhone 不留的話看大圖會先糊一秒 */
const MEM = new Map(), MEMMAX = 96 * 1024 * 1024;
const MEM_TTL = 10000;                                        // 資料留在記憶體最多用十秒，之後重新向主機確認權限
let memSz = 0;
function memPut(u, buf, type, gain){
  if (buf.byteLength > 12 * 1024 * 1024) return;
  if (MEM.has(u)) { memSz -= MEM.get(u).buf.byteLength; MEM.delete(u); }
  MEM.set(u, {buf, type, gain, until:performance.now() + MEM_TTL}); memSz += buf.byteLength;
  for (const [k, v] of MEM) { if (memSz <= MEMMAX) break; MEM.delete(k); memSz -= v.buf.byteLength; }
}
function imageResponse(r){
  const headers = {"Cache-Control":"no-store", "Content-Length":String(r.buf.byteLength)};
  if (r.type) headers["Content-Type"] = r.type;
  const body = r.gain === "alb_gain" ? new Blob([r.buf], {type:r.type}) : r.buf;
  return new Response(body, {status:r.status ?? 200, headers});
}
function jpegState(r){
  if (!r || r.status && r.status !== 200) return "";
  const b = new Uint8Array(r.buf), n = b.length;
  if (r.type !== "image/jpeg") return r.gain === "alb_gain" ? "type" : "";
  if (n < 4 || b[0] !== 255 || b[1] !== 216) return "header";
  return b[n - 2] === 255 && b[n - 1] === 217 ? "jpeg" : "tail";
}
const INFLIGHT = new Map();

const MIME_OK = /^image\/(jpeg|png|webp|gif|avif)$/;
async function fetchDec(req, scope, ck, gen, again){
  const r = await fetch(new Request(req, {cache:"no-store"}));
  const kid = r.headers.get("X-Alb-E");
  const gain = r.headers.get("Server-Timing");
  if (!kid || !r.ok) {
    const type = r.ok ? (r.headers.get("Content-Type") || "") : "";
    const buf = r.ok ? await r.arrayBuffer() : new ArrayBuffer(0);
    return {raw:{status:r.status, type, buf, gain}};
  }
  const b = await r.arrayBuffer();
  if (b.byteLength < 28) return {raw:{status:502, type:"", buf:new ArrayBuffer(0)}};
  const iv = new Uint8Array(b, 0, 12), ct = new Uint8Array(b, 12), aad = ENC.encode(new URL(req.url).pathname);
  let keyErr = false;
  for (const fresh of [false, true]) {
    const k = await keyOf(scope, kid, fresh, gen);
    if (!k) { keyErr = true; break; }
    if (k === "old") break;                                   // 鑰匙已輪換：跳出直接重抓一次新版密文
    try {
      const p = await crypto.subtle.decrypt({name:"AES-GCM", iv, additionalData:aad}, k, ct);
      if (genOf(scope) !== gen) return {raw:{status:403, type:"", buf:new ArrayBuffer(0)}};
      const t = r.headers.get("X-Alb-T") || "";
      const h = {buf:p, type:MIME_OK.test(t) ? t : "image/jpeg", gain};
      memPut(ck, p, h.type, gain);
      return {h};
    } catch (e) {}
  }
  if (again || keyErr || genOf(scope) !== gen) return {raw:{status:502, type:"", buf:new ArrayBuffer(0)}};
  return fetchDec(req, scope, ck, gen, true);                 // 鑰匙剛輪換：重拿一次
}

async function open(req, scope, ck, clientId){
  const base = "/a/" + albumPath(scope);
  let cl;
  if (clientId) {
    cl = await self.clients.get(clientId);
    if (cl && cl.url) {
      const cu = new URL(cl.url);
      if (cu.origin !== self.location.origin || cu.pathname !== base) {
        return new Response("", {status:403});
      }
    }
  }
  const report = (r, status = 200) => {
    const gain = r?.gain;
    if (cl && /\/[lx]$/.test(new URL(req.url).pathname)) {
      try { cl.postMessage({type:"album-image-status", url:req.url, status, jpeg:jpegState(r)}); } catch (_) {}
    }
    if (cl && (gain === "alb_gain" || gain === "alb_sdr")) {
      try { cl.postMessage({type:"album-gain", url:req.url, gain:gain === "alb_gain"}); } catch (_) {}
    }
  };
  const hit = MEM.get(ck);
  if (hit) {
    MEM.delete(ck);
    if (hit.until > performance.now()) { MEM.set(ck, hit); report(hit); return imageResponse(hit); }
    memSz -= hit.buf.byteLength;
  }
  const gen = genOf(scope);
  let p = INFLIGHT.get(ck);
  if (!p) {
    p = fetchDec(req, scope, ck, gen, false).finally(() => { if (INFLIGHT.get(ck) === p) INFLIGHT.delete(ck); });
    INFLIGHT.set(ck, p);
  }
  let out;
  try { out = await p; }
  catch (err) { report(null, 0); throw err; }
  if (genOf(scope) !== gen) return new Response("", {status:403});
  report(out.h || out.raw, out.raw?.status);
  return imageResponse(out.h || out.raw);
}

self.addEventListener("message", e => {
  const d = e.data;
  if (!d || d.type !== "clear" || typeof d.code !== "string" || !/^[A-Za-z0-9]{10}$/.test(d.code)) return;
  if (e.source && e.source.url && new URL(e.source.url).origin !== self.location.origin) return;
  const album = d.code + (d.preview ? "/preview" : "");
  const scope = d.revision ? `${album}|${d.revision}` : album;
  GEN.set(scope, (GEN.get(scope) || 0) + 1);
  const pref = `/a/${album}/i/`;
  const matches = k => k.startsWith(pref) && (!d.revision || new URL(k, self.location.origin).searchParams.get("access") === d.revision);
  for (const [k, v] of MEM) { if (matches(k)) { MEM.delete(k); memSz -= v.buf.byteLength; } }
  for (const k of [...INFLIGHT.keys()]) { if (matches(k)) INFLIGHT.delete(k); }
  for (const k of [...KEYS.keys()]) { if (k.startsWith(scope + "|")) KEYS.delete(k); }
});

self.addEventListener("fetch", e => {
  const q = e.request;
  if (q.method !== "GET" || q.destination !== "image") return;   // 只解開網頁上的 <img>：直接打開網址、「儲存圖片」、下載都照樣是亂碼
  const u = new URL(q.url);
  if (u.origin !== self.location.origin) return;
  const m = u.pathname.match(/^\/a\/([A-Za-z0-9]{10}(?:\/preview)?)\/i\/[0-9a-f]{12}\/[slqxady]$/);
  if (!m) return;
  e.respondWith(open(q, `${m[1]}|${u.searchParams.get("access") || ""}`, u.pathname + u.search, e.clientId));
});
