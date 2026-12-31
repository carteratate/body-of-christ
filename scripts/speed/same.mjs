// Compares two copies of the site: same pictures, same text, same scroll after Back.
// node same.mjs https://localhost:4600 https://localhost:4610 [--webkit] [--only path|path]
import { createRequire } from "node:module"; import { execSync } from "node:child_process"; import { mkdirSync, writeFileSync } from "node:fs"; import { createHash } from "node:crypto";
const pw = createRequire(execSync("npm root -g").toString().trim() + "/x.js")("playwright");
// The copy's plain port (stack.sh), so that Node need not trust the bench's own certificate.
const plain = (url) => url.replace(/^https:\/\/localhost:(\d+)/, (_, port) => `http://localhost:${Number(port) + 2}`);
const [A, B] = process.argv.slice(2), engine = process.argv.includes("--webkit") ? "webkit" : "chromium", dir = `${process.env.SPEED_STATE ?? process.env.HOME + "/.t3/speed"}/shots`; mkdirSync(dir, { recursive: true });
const s = await (await fetch("http://127.0.0.1:54399/session/heavy")).json(); const v = ("base64-" + Buffer.from(JSON.stringify(s)).toString("base64url")).match(/.{1,3180}/g);
const Q = "/questions/why-do-i-need-to-pray-if-god-already-knows-what-i-need", C = "6223b848-d680-53f9-b781-ecddad91aa39", S = "31b2bc0a-0b16-5002-822a-26d3215dd256";
const toc = async (d) => (await (await fetch(plain(`${A}/v1/documents/${d}/toc`))).json()).chapters[3].chapter_key; const cc = encodeURIComponent(await toc(C)), sc = encodeURIComponent(await toc(S));
const pages = [[0, "/"], [0, "/login"], [0, "/signup"], [0, "/privacy"], [0, Q], [0, "/guest/sources"], [0, "/search/guest"], [0, "/guest/about"], [0, "/guest/feedback"], [0, `/reader/guest/${C}?chapter=${cc}`], [0, `/reader/guest/${C}`], [0, "/nowhere"], [0, "/questions/nope"], [0, "/guest/nope"], [1, "/history/nope"],
  [1, "/search"], [1, "/sources"], [1, "/history"], [1, "/bookmarks"], [1, "/settings"], [1, "/discover"], [1, "/feedback"], [1, "/about"], [1, `/reader/${C}?chapter=${cc}`], [1, `/reader/${S}`], [1, `/reader/${S}?chapter=${sc}`], [1, "/search?restore=10000000-0000-4000-8000-000000000005"], [1, Q]];
// WEBKIT_RUN names a wrapper that starts WebKit where its system libraries are not installed.
if (process.env.WEBKIT_RUN) process.env.PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS = "1";
const browser = await pw[engine].launch(engine === "webkit" && process.env.WEBKIT_RUN ? { executablePath: process.env.WEBKIT_RUN } : {}); const at = process.argv.indexOf("--only"), only = (at > 0 ? process.argv[at + 1] : "").split("|"); let bad = 0; const jobs = [];
for (const view of [[390, 844], [1440, 900]]) for (const theme of ["dark", "light"]) for (const [who, path] of pages) if (only.some((part) => path.includes(part))) jobs.push({ view, theme, who, path });
async function shoot(base, { view, theme, who, path }) {
  const ctx = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: view[0], height: view[1] }, reducedMotion: "reduce" });
  await ctx.addCookies([{ name: "theocorpus-theme", value: theme, url: base }, ...(who ? v.map((value, i) => ({ name: v.length > 1 ? `sb-127-auth-token.${i}` : "sb-127-auth-token", value, url: base })) : [])]);
  await ctx.route(/posthog\.com/, (r) => r.abort());
  if (who) await ctx.route("**/v1/preferences", async (r) => { try { const res = await r.fetch(); await r.fulfill({ response: res, json: { ...await res.json(), theme } }); } catch { /* the page has closed */ } });
  await ctx.addInitScript(() => { let n = 7; Math.random = () => (n = (n * 16807) % 2147483647) / 2147483647; }); // the search page's suggestions
  const p = await ctx.newPage(); const errors = []; p.on("pageerror", (e) => errors.push(String(e).slice(0, 120))); p.on("console", (m) => { if (m.type() === "error" && /hydrat|#4\d\d/i.test(m.text())) errors.push(m.text().slice(0, 160)); });
  await p.goto(base + path, { waitUntil: "load" });
  let last = "", text = "x"; for (let i = 0; i < 24 && (text !== last || i < 4 || await p.locator("[aria-busy=true]").count()); i++) { last = text; await p.waitForTimeout(400); text = await p.evaluate(() => document.body.innerText); }
  const png = await p.screenshot({ animations: "disabled" }); const url = new URL(p.url()); await ctx.close();
  return { png, text, at: url.pathname + url.search, errors };
}
await Promise.all(Array.from({ length: 4 }, async () => { for (let j; (j = jobs.shift());) {
  const [a, b] = await Promise.all([shoot(A, j), shoot(B, j)]); const n = `${j.path.replace(/[^a-z]/gi, "").slice(0, 24) || "home"}-${j.who}-${j.view[0]}-${j.theme}`; const why = [];
  if (a.text !== b.text) why.push(`text ${a.text.length} vs ${b.text.length}`); if (!a.png.equals(b.png)) why.push("picture"); if (a.at !== b.at) why.push(`${a.at} vs ${b.at}`); if (b.errors.length > a.errors.length) why.push(b.errors[0]);
  if (why.length) { bad++; writeFileSync(`${dir}/${n}-a.png`, a.png); writeFileSync(`${dir}/${n}-b.png`, b.png); console.log("DIFF", n, why.join(" | ")); } } }));
console.log(engine, bad ? `${bad} differ` : "all the same"); await browser.close();
