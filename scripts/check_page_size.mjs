// Fails when a page of the built site has grown slow to open: run after `next build`.
//
//   node scripts/check_page_size.mjs
//
// Two things made the pages quick, and both are easy to undo without noticing: how much
// JavaScript a page needs before it works, and that it is made at build instead of for each
// visitor. Neither depends on how busy the machine is, so the same code always gets the same
// answer. scripts/speed measures real times.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { gzipSync } from "node:zlib";

const next = new URL("../apps/web/.next/", import.meta.url);
const text = (path) => readFileSync(new URL(path, next), "utf8");

// Kilobytes of compressed JavaScript, about a tenth above what each page needed on 1 January
// 2027. Raise one only for something readers get in return, and say so in the pull request.
const LIMITS = {
  "/": 200, "/login": 240, "/privacy": 195, "/search/guest": 225, "/guest/sources": 210, "/guest/about": 195,
  "/signup": 240, "/guest/feedback": 200, "/about": 235, "/feedback": 240, "/discover": 240, "/search": 270, "/history": 240, "/bookmarks": 245, "/sources": 250, "/settings": 240,
};
// Pages a server draws for each visitor: only their size is checked. Code
// that a page asks for once it has started is not counted, here or above, except the signed-in
// frame: nothing on those pages shows before it.
const SERVED_LIMITS = {
  "/reader/[docId]": 255, "/reader/guest/[docId]": 215, "/questions/[slug]": 205, "/questions/[slug]/signed-in": 245,
};
const BOOK_LIMITS = { "/library/[book]": 155, "/library/[book]/[...chapter]": 160 };

const sizes = new Map();
function kilobytes(files) {
  let sum = 0;
  for (const file of new Set(files)) {
    if (!sizes.has(file)) sizes.set(file, gzipSync(readFileSync(new URL(file, next))).length);
    sum += sizes.get(file);
  }
  return Math.round(sum / 1024);
}

const problems = [];
// components/layout/LazyAppShell.ts imports the signed-in frame. Its files are in the list that
// the import became, found by words only AppShell.tsx has.
const IN_FRAME = ["/about", "/feedback", "/discover", "/search", "/history", "/bookmarks", "/sources", "/settings", "/reader/[docId]", "/questions/[slug]/signed-in"];
const chunks = readdirSync(new URL("static/chunks/", next)).filter((name) => name.endsWith(".js")).map((name) => `static/chunks/${name}`);
const shells = chunks.filter((path) => text(path).includes("Session check timed out")), [shell] = shells;
if (shells.length > 1) problems.push("The signed-in frame was built twice, so what the sign-in page fetches ahead is not what the frame uses. Import AppShell in one place (LazyAppShell.ts), in a build folder that started empty.");
const lists = chunks.flatMap((path) => text(path).match(/\[(?:"static\/chunks\/[^"]+\.js",?)+\]/g) ?? []);
const frame = JSON.parse(lists.find((list) => shell && list.includes(shell)) ?? "[]");
if (frame.length === 0) problems.push("Found no signed-in frame (LazyAppShell.ts) among the scripts; if it loads another way now, change this check.");
function check(page, files, limit) {
  const size = kilobytes(IN_FRAME.includes(page) ? [...files, ...frame] : files);
  console.log(`${String(size).padStart(4)} KB of ${limit}  ${page}`);
  if (size > limit) problems.push(`${page} needs ${size} KB of JavaScript; its limit is ${limit}. See what an import pulled in, and load what the page does not show at once with a dynamic import(). If a package update did it, or readers get something for it, raise the limit in scripts/check_page_size.mjs and say why.`);
}

for (const [page, limit] of Object.entries(LIMITS)) {
  const file = `server/app/${page === "/" ? "index" : page.slice(1)}.html`;
  if (!existsSync(new URL(file, next))) {
    problems.push(`${page} is no longer made at build, so each visitor waits for a server. Something it draws reads the request: cookies(), headers(), searchParams, connection() or an uncached fetch.`);
    continue;
  }
  const scripts = [...text(file).matchAll(/<(?:script|link)\b[^>]*?(?:src|href)="\/_next\/(static\/chunks\/[^"?]+\.js)[^>]*>/g)]
    .filter(([tag]) => !/\bnomodule\b/i.test(tag)).map(([, path]) => path);
  if (scripts.length === 0) problems.push(`${page}: found no scripts in ${file}; Next may write them another way now, and this check needs to follow.`);
  const named = frame.filter((path) => scripts.includes(path)).length;
  if (IN_FRAME.includes(page) && named < frame.length) problems.push(`${page} does not name the signed-in frame's scripts in its HTML, so they load only after the page's own code has run. Keep the import() inside dynamic() in LazyAppShell.ts.`);
  if (!IN_FRAME.includes(page) && scripts.includes(shell)) problems.push(`${page} downloads the signed-in frame, which it does not show.`);
  check(page, scripts, limit);
}
for (const [page, limit] of Object.entries(SERVED_LIMITS)) {
  // What the page and the layouts around it load, as Next lists it for the server.
  const file = `server/app${page}/page_client-reference-manifest.js`;
  if (!existsSync(new URL(file, next))) { problems.push(`${page}: found no ${file}; if the page moved, change this check.`); continue; }
  const sandbox = { globalThis: {} };
  runInNewContext(text(file), sandbox);
  const [{ entryJSFiles }] = Object.values(sandbox.globalThis.__RSC_MANIFEST);
  const own = Object.entries(entryJSFiles).filter(([entry]) => /\/(layout|page)$/.test(entry)).flatMap(([, files]) => files);
  check(page, [...JSON.parse(text(`server/app${page}/page/build-manifest.json`)).rootMainFiles, ...own], limit);
}
const { pages } = JSON.parse(text("build-manifest.json"));
for (const [page, limit] of Object.entries(BOOK_LIMITS)) {
  if (!pages[page]) { problems.push(`${page} is not in the build; if the page moved, change this check.`); continue; }
  check(page, [...pages["/_app"], ...pages[page]].filter((path) => path.endsWith(".js")), limit);
}

for (const problem of problems) console.log(`\n${problem}`);
process.exitCode = problems.length ? 1 : 0;
