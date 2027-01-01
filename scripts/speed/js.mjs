// The scripts a page's HTML asks for, gzipped: node js.mjs <checkout> <base> [path ...]
import { readFileSync } from "node:fs"; import { gzipSync } from "node:zlib";
// The copy's plain port (stack.sh), so that Node need not trust the bench's own certificate.
const plain = (url) => url.replace(/^https:\/\/localhost:(\d+)/, (_, port) => `http://localhost:${Number(port) + 2}`);
const [dir, base, ...paths] = process.argv.slice(2);
for (const path of paths) {
  const html = await (await fetch(plain(base + path))).text();
  const noModule = new Set([...html.matchAll(/<script[^>]*src="([^"]+)"[^>]*nomodule/gi)].map((m) => m[1].split("?")[0]));
  const files = [...new Set([...html.matchAll(/<(?:script|link)[^>]*(?:src|href)="(\/_next\/static\/chunks\/[^"?]+\.js)/g)].map((m) => m[1]))].filter((f) => !noModule.has(f));
  const sized = files.map((f) => [gzipSync(readFileSync(`${dir}/apps/web/.next${f.slice(6)}`)).length, f.split("/").pop()]).sort((a, b) => b[0] - a[0]);
  console.log(path, Math.round(sized.reduce((sum, [n]) => sum + n, 0) / 1024), "KB", sized.map(([n, f]) => `${f.slice(0, 6)}:${(n / 1024).toFixed(1)}`).join(" "));
}
