// What a reader sees while something is slow. Every page and every move between pages, with the
// page, its code or its data held back. node slow.mjs <url> [<url of today's site>]
//   [--hold 2500] [--only name|name] [--modes page,code,data] [--workers 10] [--out x.json]
// For each it prints when the first loading screen or the page itself came, and any time with
// neither; `!!` marks a wait of over half a second with nothing to show for it.
import { createRequire } from "node:module"; import { execSync } from "node:child_process"; import { writeFileSync } from "node:fs";
const { chromium } = createRequire(execSync("npm root -g").toString().trim() + "/x.js")("playwright");
const arg = (n, d) => { const i = process.argv.indexOf(`--${n}`); return i < 0 ? d : process.argv[i + 1]; };
const urls = process.argv.slice(2).filter((a) => /^https:/.test(a)), HOLD = Number(arg("hold", 2500)), ONLY = arg("only", "").split("|"), MODES = arg("modes", "page,code,data").split(",");
const plain = (url) => url.replace(/^https:\/\/localhost:(\d+)/, (_, port) => `http://localhost:${Number(port) + 2}`);
const CATENA = "6223b848-d680-53f9-b781-ecddad91aa39", SAVED = "/search?restore=10000000-0000-4000-8000-000000000005", Q = "/questions/why-do-i-need-to-pray-if-god-already-knows-what-i-need";
const session = await (await fetch("http://127.0.0.1:54399/session/heavy")).json();
const toc = await (await fetch(plain(`${urls[0]}/v1/documents/${CATENA}/toc`))).json(), c1 = encodeURIComponent(toc.chapters[3].chapter_key);
const map = await (await fetch(plain(`${urls[0]}/sitemaps/books.xml`))).text(), book = new URL(map.match(/<loc>([^<]*confessions[^<]*)/i)[1]).pathname;
const chapter = [...(await (await fetch(plain(urls[0] + book))).text()).matchAll(/href="(\/library\/[^"/]+\/[^"]+)"/g)][4][1];
const READER = `/reader/${CATENA}?chapter=${c1}`, GREADER = `/reader/guest/${CATENA}?chapter=${c1}`;
// [name, signed in, from (null: opened directly), what to press, where it leads]
const link = (href) => `a[href="${href}"]`, starts = (href) => `a[href^="${href}"]`, button = (t) => `button:${t}`;
const SIDE = ["/sources", "/history", "/bookmarks", "/discover", "/settings", "/feedback", "/about"];
const CASES = [
  ...["/", "/login", "/signup", "/privacy", Q, "/search/guest", "/guest/sources", "/guest/about", "/guest/about/sources", "/guest/feedback", book, chapter, GREADER, `/reader/guest/${CATENA}`, "/update-password", "/nope"].map((p) => [`open ${p}`, 0, null, null, p]),
  ...["/search", SAVED, ...SIDE, "/about/sources", READER, `/reader/${CATENA}`, Q, book, "/sources/nope"].map((p) => [`open ${p}`, 1, null, null, p]),
  ...SIDE.map((p) => [`search > ${p}`, 1, "/search", link(p), p]), ...SIDE.map((p) => [`history > ${p}`, 1, "/history", link(p), p]).filter((c) => c[4] !== "/history"),
  ["library > history", 1, "/sources", link("/history"), "/history"], ["library > new search", 1, "/sources", button("New Search"), "/search"],
  ["library > book", 1, "/sources", `main li ${starts("/reader/")}`, "/reader/"], ["history > saved search", 1, "/history", "[data-history-row] a", "/search"],
  ["history > question", 1, "/history", "[data-history-row] " + starts("/questions/"), "/questions/"], ["saved > reader", 1, "/bookmarks", `main ${starts("/reader/")}`, "/reader/"],
  ["saved search > reader", 1, SAVED, `button:Expand result >> main ${starts("/reader/")}`, "/reader/"], ["book > chapter", 1, `/reader/${CATENA}`, button("Chapter 3"), "/reader/"], ["chapter > next", 1, READER, button("Next"), "/reader/"],
  ["about > sources", 1, "/about", link("/about/sources"), "/about/sources"], ["reader > library", 1, READER, link("/sources"), "/sources"], ["question > search", 1, Q, `main ${link("/search")}`, "/search"],
  ["not found > search", 1, "/sources/nope", `main main ${link("/search")}`, "/search"], ["settings > sign out", 1, "/settings", button("Sign out"), "/login"],
  ["landing > question", 0, "/", link(Q), Q], ["landing > search", 0, "/", link("/search/guest"), "/search/guest"], ["landing > privacy", 0, "/", link("/privacy"), "/privacy"],
  ["question > guest search", 0, Q, `main ${link("/search/guest")}`, "/search/guest"], ["question > guest library", 0, Q, link("/guest/sources"), "/guest/sources"],
  ...["/guest/sources", "/guest/about", "/guest/feedback"].map((p) => [`guest search > ${p}`, 0, "/search/guest", link(p), p]), ["guest library > guest search", 0, "/guest/sources", button("New Search"), "/search/guest"],
  ["guest library > guest reader", 0, "/guest/sources", `main li ${starts("/reader/guest/")}`, "/reader/guest/"],
  ["public book > chapter", 0, book, `main ${starts(book + "/")}`, book], ["public chapter > next", 0, chapter, `main a:Next`, book], ["public book > guest library", 0, book, link("/guest/sources"), "/guest/sources"], ["public book > guest search", 0, book, button("New Search"), "/search/guest"],
  ["login > privacy", 0, "/login", link("/privacy"), "/privacy"], ["not found > guest search", 0, "/nope", link("/search"), "/login"], ["about > guest sources", 0, "/guest/about", link("/guest/about/sources"), "/guest/about/sources"],
  ["back: saved > history", 1, "/history", link("/bookmarks"), "/history", "back"], ["back: reader > library", 1, "/sources", `main li ${starts("/reader/")}`, "/sources", "back"], ["back: guest reader > guest library", 0, "/guest/sources", `main li ${starts("/reader/guest/")}`, "/guest/sources", "back"],
];
// Runs in the page: what is on screen, noted each time it changes.
function watcher() {
  const log = (window.__log = []); let last = "";
  const seen = (e) => { const r = e.getBoundingClientRect(); return r.width > 20 && r.height > 8 && r.bottom > 0 && r.top < innerHeight && getComputedStyle(e).visibility !== "hidden"; };
  const look = () => {
    if (!document.body) return;
    const main = [...document.querySelectorAll("[data-pending-page]")].find(seen) ?? document.querySelector("main") ?? document.body, cards = [...document.querySelectorAll(".animate-pulse")].filter(seen).length > 0;
    const frame = [...document.querySelectorAll("aside,header")].some(seen), text = main.innerText.replace(/\s+/g, " ").trim();
    const head = ([...main.querySelectorAll("h1,h2")].find(seen)?.innerText ?? "").slice(0, 24);
    const state = [location.pathname + location.search.slice(0, 30), cards ? "CARDS" : text.length < 25 ? "blank" : "page", frame ? "frame" : "-", head, cards ? 0 : Math.round(text.length / 400)];
    const key = JSON.stringify(state); if (key !== last) { last = key; log.push([Date.now(), ...state]); window.__note?.([Date.now(), ...state]); }
  };
  setInterval(look, 40); document.addEventListener("DOMContentLoaded", look);
}
async function run(browser, base, [name, who, from, press, to, then], mode) {
  const ctx = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1280, height: 850 } });
  try {
    if (who) { const v = ("base64-" + Buffer.from(JSON.stringify(session)).toString("base64url")).match(/.{1,3180}/g); await ctx.addCookies(v.map((value, i) => ({ name: v.length > 1 ? `sb-127-auth-token.${i}` : "sb-127-auth-token", value, url: base }))); }
    let hold = !from && mode !== "page"; const log = [], errors = [];
    const kind = (r) => { const p = new URL(r.url()).pathname; return /^\/v1\//.test(p) ? "data" : /\.js$/.test(p) ? "code" : r.resourceType() === "document" || r.headers().rsc || p.startsWith("/_next/data/") ? "page" : ""; };
    await ctx.route("**/*", async (route) => { const r = route.request(); if (/posthog\.com/.test(r.url())) return route.abort();
      // The page's own prefetches are held from the start: pressing before they are in is the slow case.
      if (kind(r) === mode && (hold || (from && mode === "page" && r.resourceType() !== "document"))) await new Promise((ok) => setTimeout(ok, HOLD));
      return route.continue().catch(() => {}); });
    await ctx.exposeFunction("__note", (s) => log.push(s)); await ctx.addInitScript(watcher);
    const page = await ctx.newPage(); await page.goto("about:blank"); page.on("pageerror", (e) => errors.push(String(e).slice(0, 120)));
    let t0 = Date.now();
    if (!from) await page.goto(base + to, { waitUntil: "commit" });
    else {
      await page.goto(base + from, { waitUntil: "load" });
      const find = ([sel, doIt]) => { let e; const on = (x) => x.getBoundingClientRect().width > 0;
        if (/^(button|main a):/.test(sel)) { const [tag, t] = sel.split(":"); e = [...document.querySelectorAll(tag)].find((x) => (x.innerText + (x.ariaLabel ?? "")).toLowerCase().includes(t.toLowerCase()) && on(x) && !x.disabled); }
        else e = [...document.querySelectorAll(sel)].find(on);
        if (!e || !Object.keys(e).some((k) => k.startsWith("__reactProps"))) return false; if (doIt) e.click(); return true; };
      await page.waitForFunction(() => !document.querySelector(".animate-pulse"), null, { timeout: 9000 }).catch(() => {});
      const steps = press.split(" >> ");
      for (const step of steps) { await page.waitForFunction(find, [step, false], { timeout: 9000 }); if (step !== steps.at(-1)) await page.evaluate(find, [step, true]); }
      await page.waitForTimeout(250);
      if (then !== "back") hold = true; t0 = Date.now(); await page.evaluate(find, [steps.at(-1), true]);
      if (then === "back") { await page.waitForFunction((f) => location.pathname !== f, from, { timeout: 9000 }); await page.waitForTimeout(1200); hold = true; log.length = 0; t0 = Date.now(); await page.evaluate(() => history.back()); }
    }
    await page.waitForTimeout(HOLD * (from ? 1.6 : 1.8) + 900);
    const states = log.filter((s) => s[0] >= t0 - 5).map(([t, ...s]) => [t - t0, ...s]), old = from ? log.filter((s) => s[0] < t0).at(-1)?.slice(1) : null;
    // The first sign of the move: loading cards, or a page that is not the one pressed on.
    const first = states.find((s) => s[2] === "CARDS" || (s[2] === "page" && (!old || s[1].split("?")[0] !== old[0].split("?")[0] || s[4] !== old[3])));
    let empty = 0; states.forEach((s, i) => { if (s[2] === "blank" && first && s[0] >= first[0]) empty += (states[i + 1]?.[0] ?? s[0]) - s[0]; });
    const cards = states.find((s) => s[2] === "CARDS"), done = [...states].reverse().find((s) => s[2] === "page");
    return { name, who, mode, first: first?.[0] ?? null, cards: cards?.[0] ?? null, empty, end: done ? `${done[4] || done[1]}` : states.at(-1)?.[2], states, errors };
  } catch (e) { return { name, who, mode, error: String(e).split("\n")[0].slice(0, 110) }; } finally { await ctx.close().catch(() => {}); }
}
const jobs = []; for (const mode of MODES) for (const c of CASES) if (c[2] || mode !== "page") if (ONLY.some((o) => c[0].includes(o))) for (const u of urls) jobs.push([u, c, mode]);
const out = {}, queue = [...jobs];
await Promise.all(Array.from({ length: Number(arg("workers", 12)) }, async () => { const b = await chromium.launch(), warm = await b.newPage(); await warm.goto(urls[0] + "/robots.txt").catch(() => {}); let j; while ((j = queue.shift())) { const r = await run(b, ...j); (out[`${j[2]} | ${j[1][1] ? "in " : "out"} | ${j[1][0]}`] ??= {})[j[0]] = r; } await b.close(); }));
const show = (r) => !r ? "" : r.error ? `ERR ${r.error}` : `first ${String(r.first ?? "never").padStart(5)}  cards ${String(r.cards ?? "-").padStart(5)}  empty ${String(r.empty).padStart(4)}${r.first === null || r.first > 500 || r.empty > 300 ? " !!" : "   "}`;
for (const [k, v] of Object.entries(out).sort()) console.log(k.slice(0, 62).padEnd(63), urls.map((u) => show(v[u]).padEnd(46)).join(" | "), [...new Set(urls.flatMap((u) => v[u]?.errors ?? []))].join(" ; "));
if (arg("out")) writeFileSync(arg("out"), JSON.stringify(out, null, 1));
