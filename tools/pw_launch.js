/* 開測試用的瀏覽器（開發用，ui_e2e.js、layout_audit.js 共用）
   瀏覽器沒裝（WebKit、Firefox 常見）或缺系統套件時，用同一版 Playwright 自己裝好再開一次；每種瀏覽器只裝一次。
   不想自動裝：PW_AUTO_INSTALL=0。裝到哪裡照 PLAYWRIGHT_BROWSERS_PATH（沒設就是 Playwright 預設的位置）。
   缺系統套件要 root（apt），不是 root 會照實報錯，不會自己加 sudo。 */
const path = require("path"), { spawnSync } = require("child_process");
const pw = require("playwright");
const CLI = path.join(path.dirname(require.resolve("playwright/package.json")), "cli.js");
const tried = new Set();

const DEPS = /missing dependencies|install-deps|Host system/i;

function run(args, okDeps) {
  console.log(`（自動安裝）playwright ${args.join(" ")}`);
  const r = spawnSync(process.execPath, [CLI, ...args], { stdio: ["ignore", "ignore", "pipe"], encoding: "utf8", timeout: 900000 });
  const err = (r.stderr || r.error || "").toString().trim();
  if (r.status === 0) return true;
  if (okDeps && DEPS.test(err)) return false;   // 瀏覽器下載好了，只是缺系統套件
  throw new Error(`playwright ${args.join(" ")} 失敗：${err.split("\n").filter(Boolean).slice(0, 2).join(" ")}`);
}

async function launch(engine, opts) {
  try { return await pw[engine].launch(opts); }
  catch (e) {
    const msg = e.message || "";
    const missing = /Executable doesn't exist|playwright install/i.test(msg) || DEPS.test(msg);
    if (!missing || process.env.PW_AUTO_INSTALL === "0" || tried.has(engine)) throw e;
    tried.add(engine);
    console.log(`${engine} 沒裝好，先裝再開（第一次要幾分鐘）`);
    let deps = !run(["install", engine], true);
    if (!deps) try { return await pw[engine].launch(opts); } catch (e2) { if (!DEPS.test(e2.message || "")) throw e2; deps = true; }
    run(["install-deps", engine]);
    return await pw[engine].launch(opts);
  }
}

module.exports = { launch };
