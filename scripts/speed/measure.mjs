// Measures what a reader waits for. node measure.mjs --base https://localhost:4600 --out x.json
//   [--runs 5] [--device phone|laptop|both] [--only name|name] [--workers 3] [--guest-only]
// Playwright comes from the global install (NODE_PATH). PostHog is blocked, so visits are
// never counted. No scenario submits a search.
import { createRequire } from "node:module"; import { readFileSync, writeFileSync } from "node:fs"; import { execSync } from "node:child_process";
const require = createRequire(execSync("npm root -g").toString().trim() + "/x.js");
const { chromium } = require("playwright");
const arg = (n, d) => { const i = process.argv.indexOf(`--${n}`); return i < 0 ? d : (process.argv[i + 1]?.startsWith("--") ?? true) ? true : process.argv[i + 1]; };
const BASE = arg("base", "https://localhost:4600"), RUNS = Number(arg("runs", 5)), ONLY = String(arg("only", "")).split("|"), wanted = (name) => ONLY.some((part) => name.includes(part)), LIVE = arg("guest-only", false);
const SUMMA = "31b2bc0a-0b16-5002-822a-26d3215dd256", CATENA = "6223b848-d680-53f9-b781-ecddad91aa39";
const QUESTION = "/questions/why-do-i-need-to-pray-if-god-already-knows-what-i-need";
const DEVICES = {
  phone: { viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true, cpu: 4, latency: 100, mbps: 10 },
  laptop: { viewport: { width: 1440, height: 900 }, cpu: 1, latency: 30, mbps: 50 },
};
const T = (tag, re) => `text:${tag}:${re}`;            // an element whose text matches
// Pages: [name, who, path, what counts as the main content]
const PAGES = [
  ["landing", null, "/", "a[href^='/questions/']"],
  ["question", null, QUESTION, "button[aria-controls^='chunk-body-']"],
  ["guest-search", null, "/search/guest", "textarea"],
  ["guest-library", null, "/guest/sources", T("span", "^Summa Theologiae$")],
  ["guest-about", null, "/guest/about", T("h1", "About")],
  ["login", null, "/login", "input[type=email]"],
  ["privacy", null, "/privacy", "h1"],
  ["book", null, "@book", "h1,h2"],
  ["guest-reader-long", null, `/reader/guest/${CATENA}?chapter=@c1`, "[id^='anchor-']"],
  ["search", "heavy", "/search", "textarea"],
  ["library", "heavy", "/sources", T("span", "^Summa Theologiae$")],
  ["history", "heavy", "/history", "[data-history-row]"],
  ["saved", "heavy", "/bookmarks", "[data-testid='bookmark-card'],blockquote,.space-y-3 > *:not(.rounded)"],
  ["settings", "heavy", "/settings", "[role=switch]"],
  ["reader", "heavy", `/reader/${CATENA}?chapter=@c1`, "[id^='anchor-']"],
  ["reader-summa", "heavy", `/reader/${SUMMA}?chapter=@s1`, "[id^='anchor-']"],
  ["overview-summa", "heavy", `/reader/${SUMMA}`, T("h1", "Summa Theologiae")],
  ["saved-search", "heavy", "/search?restore=10000000-0000-4000-8000-000000000005", "button[aria-controls^='chunk-body-']"],
];
const json = async (path, token) => (await fetch(plain(path), { headers: token ? { authorization: `Bearer ${token}` } : {} })).json();
// The copy's plain port (stack.sh), so that Node need not trust the bench's own certificate.
const plain = (url) => url.replace(/^https:\/\/localhost:(\d+)/, (_, port) => `http://localhost:${Number(port) + 2}`);
const sess = LIVE ? {} : Object.fromEntries(await Promise.all(["heavy", "light"].map(async (u) => [u, await json(`http://127.0.0.1:54399/session/${u}`)])));
const toc1 = await json(`${BASE}/v1/documents/${CATENA}/toc`), toc2 = await json(`${BASE}/v1/documents/${SUMMA}/toc`);
const long = (toc) => encodeURIComponent(toc.chapters[Math.min(3, toc.chapters.length - 1)].chapter_key);
const sitemap = await (await fetch(plain(`${BASE}/sitemaps/books.xml`))).text();
const book = new URL((sitemap.match(/<loc>([^<]*confessions[^<]*)/i) ?? sitemap.match(/<loc>([^<]+)/))[1]).pathname;
const summaBook = new URL(sitemap.match(/<loc>([^<]*\/summa-theologiae-[^<]*)/)[1]).pathname;
const summa = [...(await (await fetch(plain(BASE + summaBook))).text()).matchAll(/href="(\/library\/[^"/]+\/[^"]+)"/g)][6][1];
const fix = (p) => (p === "@book" ? book : p === "@summa" ? summa : p.replace("@c1", long(toc1)).replace("@s1", long(toc2)));

function init() {
  const m = (window.__m = { tasks: [], cls: 0, lcp: 0, inp: 0, seen: {} });
  const po = (type, fn, o = {}) => { try { new PerformanceObserver((l) => l.getEntries().forEach(fn)).observe({ type, buffered: true, ...o }); } catch {} };
  po("longtask", (e) => m.tasks.push([e.startTime, e.duration])); po("largest-contentful-paint", (e) => { m.lcp = e.startTime; });
  po("layout-shift", (e) => { if (!e.hadRecentInput) m.cls += e.value; }); po("event", (e) => { if (e.interactionId) m.inp = Math.max(m.inp, e.duration); }, { durationThreshold: 16 });
  window.__find = (sel) => {
    const ok = (e) => { const over = document.querySelector("[data-page-cover]"); if ((over && !over.contains(e)) || e.closest("[aria-busy=true]:not(button)")) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
    if (sel.startsWith("text:")) { const [, tag, ...re] = sel.split(":"); const rx = new RegExp(re.join(":")); return [...document.querySelectorAll(tag)].find((e) => rx.test(e.textContent) && ok(e)); }
    return [...document.querySelectorAll(sel)].find(ok);
  };
  // Resolves with the time of the first frame that shows `sel`. It looks when the page changes
  // rather than on every frame: asking for frames makes the browser draw them, which on a page
  // of thousands of rows took most of the time being measured.
  window.__when = (sel, from = 0) => new Promise((res) => {
    let done = false, asked = false;
    const look = () => { asked = false; if (done || !window.__find(sel)) return; done = true; watch.disconnect(); clearInterval(timer);
      requestAnimationFrame(() => { const c = new MessageChannel(); c.port1.onmessage = () => res(performance.now() - from); c.port2.postMessage(0); }); };
    const soon = () => { if (!asked) { asked = true; queueMicrotask(look); } };
    const watch = new MutationObserver(soon); watch.observe(document, { subtree: true, childList: true, attributes: true, attributeFilter: ["aria-busy", "data-theme", "class"] });
    const timer = setInterval(look, 100); look();
  });
}
async function open(browser, device, who) {
  const { cpu, latency, mbps, ...opts } = DEVICES[device];
  const ctx = await browser.newContext({ ...opts, ignoreHTTPSErrors: true });
  if (who) {
    const v = "base64-" + Buffer.from(JSON.stringify(sess[who])).toString("base64url"), parts = v.match(/.{1,3180}/g), name = "sb-127-auth-token";
    await ctx.addCookies(parts.map((value, i) => ({ name: parts.length > 1 ? `${name}.${i}` : name, value, url: BASE })));
  }
  await ctx.addInitScript(init);
  const page = await ctx.newPage(); const cdp = await ctx.newCDPSession(page);
  const net = { js: 0, bytes: 0, n: 0, api: [] }; const reqs = new Map();
  await cdp.send("Network.enable"); await cdp.send("Network.setBlockedURLs", { urls: ["*posthog.com*"] });
  await cdp.send("Network.emulateNetworkConditions", { offline: false, latency, downloadThroughput: mbps * 125000, uploadThroughput: mbps * 62500 });
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: cpu });
  cdp.on("Network.responseReceived", (e) => reqs.set(e.requestId, e));
  cdp.on("Network.loadingFinished", (e) => { const r = reqs.get(e.requestId); if (!r) return; net.n++; net.bytes += e.encodedDataLength; if (/\.js/.test(r.response.url)) net.js += e.encodedDataLength; if (/\/v1\//.test(r.response.url)) net.api.push([new URL(r.response.url).pathname, Math.round(e.encodedDataLength / 1024)]); });
  page.on("pageerror", (e) => { page.errors = [...(page.errors ?? []), String(e).slice(0, 200)]; });
  return { ctx, page, net };
}
const ready = (page, sel, from = 0) => page.evaluate(([s, f]) => window.__when(s, f), [sel, from]);
async function visit(page, net, path, sel) {
  Object.assign(net, { js: 0, bytes: 0, n: 0, api: [] });
  await page.goto(BASE + path, { waitUntil: "commit" });
  const main = await ready(page, sel); await page.waitForTimeout(2000); // work put off until the page is idle counts too
  const m = await page.evaluate(() => ({ lcp: __m.lcp, cls: __m.cls, long: Math.max(0, ...__m.tasks.map((t) => t[1])), tbt: __m.tasks.reduce((s, t) => s + Math.max(0, t[1] - 50), 0), dom: document.querySelectorAll("*").length, ttfb: performance.getEntriesByType("navigation")[0].responseStart, js0: performance.getEntriesByType("resource").filter((r) => /\.js/.test(r.name) && r.startTime < performance.getEntriesByType("navigation")[0].loadEventEnd).reduce((s, r) => s + r.encodedBodySize, 0) / 1024 }));
  return { main, ...m, js: net.js / 1024, kb: net.bytes / 1024, reqs: net.n, api: net.api.map((a) => a.join(" ")).join(", ") };
}
// Moves within the site: time from the tap to the first frame showing the target.
async function tap(page, target, sel, { wait = 0, mark } = {}) {
  if (mark) await page.evaluate(mark);
  await page.evaluate((w) => { __m.inp = 0; __m.tasks = []; window.__t = 0; document.addEventListener(w, () => { window.__t ||= performance.now(); }, { capture: true, once: true }); }, "pointerdown");
  const box = await target.elementHandle(); await box.scrollIntoViewIfNeeded(); await box.click();
  const t = await page.evaluate((s) => window.__when(s, window.__t), sel); await page.waitForTimeout(150 + wait);
  return { main: t, ...(await page.evaluate(() => ({ inp: __m.inp, long: Math.max(0, ...__m.tasks.map((x) => x[1])) }))) };
}
const nav = async (page, device, label) => { if (device === "phone") { await page.getByRole("button", { name: /menu|navigation/i }).first().click(); await page.waitForTimeout(350); } return page.locator("aside a", { hasText: label }).first(); };
const MOVES = [
  ["go search→library", "heavy", "/search", "textarea", async (p, d) => tap(p, await nav(p, d, "Library"), T("span", "^Summa Theologiae$"))],
  ["go library→history", "heavy", "/sources", T("span", "^Summa Theologiae$"), async (p, d) => tap(p, await nav(p, d, "Search History"), "[data-history-row]")],
  ["browse library, then history", "heavy", "/sources", T("span", "^Summa Theologiae$"), async (p, d) => { await p.waitForTimeout(6000); return tap(p, await nav(p, d, "Search History"), "[data-history-row]"); }],
  ["go history→saved", "heavy", "/history", "[data-history-row]", async (p, d) => tap(p, await nav(p, d, "Saved Passages"), "[data-testid='bookmark-card'],blockquote,.space-y-3 > *:not(.rounded)")],
  ["open saved search", "heavy", "/history", "[data-history-row]", async (p) => tap(p, p.locator("[data-history-row] a").nth(3), "button[aria-controls^='chunk-body-']")],
  ["open book from library, then back", "heavy", "/sources", T("span", "^Summa Theologiae$"), async (p) => {
    const a = await tap(p, p.locator("main li a", { hasText: "Catena Aurea: Gospel of Matthew" }).first(), T("h1,h2", "Catena Aurea"));
    const b = await tap(p, p.locator("main button:visible", { hasText: /back/i }).first(), T("span", "^Summa Theologiae$")); return { main: a.main, back: b.main, inp: Math.max(a.inp, b.inp), long: Math.max(a.long, b.long) }; }],
  ["next chapter", "heavy", `/reader/${CATENA}?chapter=@c1`, "[id^='anchor-']", async (p) => { await p.waitForTimeout(1200);
    return tap(p, p.getByRole("button", { name: /next/i }).or(p.getByRole("link", { name: /next/i })).first(), "[id^='anchor-']:not([data-old])", { mark: () => document.querySelectorAll("[id^='anchor-']").forEach((e) => e.setAttribute("data-old", "1")) }); }],
  ["filter library", "heavy", "/sources", T("span", "^Summa Theologiae$"), async (p) => {
    const f = p.getByRole("searchbox").or(p.locator("input[placeholder^='Search titles']")).first(); await f.click(); await p.evaluate(() => { __m.inp = 0; __m.tasks = []; });
    await f.pressSequentially("augustine", { delay: 60 }); await p.waitForTimeout(700);
    return p.evaluate(() => ({ main: __m.inp, inp: __m.inp, long: Math.max(0, ...__m.tasks.map((x) => x[1])) })); }],
  ["type in long history", "heavy", "/history", "[data-history-row]", async (p) => { for (let i = 0; i < 4; i++) { const n = await p.locator("[data-history-row]").count(); await p.getByRole("button", { name: "Load older searches" }).click(); await p.waitForFunction((m) => document.querySelectorAll("[data-history-row]").length > m, n); }
    await p.getByRole("searchbox").click(); await p.evaluate(() => { __m.inp = 0; __m.tasks = []; }); await p.keyboard.type("gra", { delay: 70 });
    return p.evaluate(() => ({ main: __m.inp, inp: __m.inp, long: Math.max(0, ...__m.tasks.map((x) => x[1])) })); }],
  ["public next chapter", null, "@summa", "[id^='anchor-']", async (p) => { await p.waitForTimeout(Number(arg("settle", 2500)));
    return tap(p, p.getByRole("link", { name: /^next/i }).first(), "[id^='anchor-']:not([data-old])", { mark: () => document.querySelectorAll("[id^='anchor-']").forEach((e) => e.setAttribute("data-old", "1")) }); }],
  ["switch theme", "heavy", "/settings", "[role=switch]", async (p) => { const cur = await p.evaluate(() => document.documentElement.getAttribute("data-theme"));
    return tap(p, p.getByRole("switch", { name: /light/ }), `html[data-theme='${cur === "light" ? "dark" : "light"}'] body`); }],
];
const jobs = [];
for (const d of arg("device", "both") === "both" ? ["phone", "laptop"] : [arg("device")]) for (let run = 0; run < RUNS; run++) {
  for (const [name, who, path, sel] of PAGES) if (wanted(name) && !(LIVE && who)) jobs.push({ d, run, name, go: async (b) => {
    const { ctx, page, net } = await open(b, d, who);
    try { const first = await visit(page, net, fix(path), sel); const again = await visit(page, net, fix(path), sel); return { first, again, errors: page.errors }; } finally { await ctx.close(); } } });
  for (const [name, who, path, sel, fn] of MOVES) if (wanted(name) && !LIVE) jobs.push({ d, run, name, go: async (b) => {
    const { ctx, page, net } = await open(b, d, who);
    try { await visit(page, net, fix(path), sel); return { first: await fn(page, d), errors: page.errors }; } finally { await ctx.close(); } } });
}
const out = {}, fails = {}; const queue = [...jobs]; const load0 = readFileSync("/proc/loadavg", "utf8").trim();
await Promise.all(Array.from({ length: Number(arg("workers", 4)) }, async () => {
  const browser = await chromium.launch(); let job;
  while ((job = queue.shift())) {
    const key = `${job.d} | ${job.name}`; let timer;
    try { const r = await Promise.race([job.go(browser), new Promise((_, no) => { timer = setTimeout(() => no(new Error("timed out after 25 s")), 25000); })]);
      for (const kind of ["first", "again"]) if (r[kind]) (out[`${key}${kind === "again" ? " (repeat)" : ""}`] ??= []).push(r[kind]); if (r.errors) (fails[key] ??= []).push(...r.errors);
    } catch (e) { (fails[key] ??= []).push(String(e).split("\n")[0].slice(0, 160)); } finally { clearTimeout(timer); }
  }
  await browser.close();
}));
const med = (a) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor((s.length - 1) / 2)]; };
const rows = Object.entries(out).sort().map(([k, r]) => { const num = Object.keys(r[0]).filter((x) => typeof r[0][x] === "number"); const o = Object.fromEntries(num.map((x) => [x, Math.round(med(r.map((y) => y[x])) * (x === "cls" ? 1000 : 1)) / (x === "cls" ? 1000 : 1)])); return { k, n: r.length, lo: Math.round(Math.min(...r.map((y) => y.main))), hi: Math.round(Math.max(...r.map((y) => y.main))), ...o, api: r[0].api }; });
writeFileSync(arg("out", "/dev/null"), JSON.stringify({ base: BASE, runs: RUNS, at: new Date().toISOString(), load: load0, rows, raw: out, fails }, null, 1));
const col = ["n", "main", "lo", "hi", "lcp", "tbt", "long", "inp", "cls", "js0", "js", "kb", "reqs", "dom", "back"];
console.log("".padEnd(48) + col.map((c) => c.padStart(6)).join("")); for (const r of rows) console.log(r.k.padEnd(48) + col.map((c) => String(r[c] ?? "").padStart(6)).join(""));
if (arg("api", false)) for (const r of rows) if (r.api) console.log(r.k, "::", r.api); if (Object.keys(fails).length) console.log("FAILS", JSON.stringify(fails, null, 1));
