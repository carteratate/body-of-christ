// HTTP/2 and TLS in front of `next start`, as Vercel serves it: over HTTP/1.1 the browser's
// six connections would queue requests that production sends together.
// usage: node front.mjs <listen port> <next port> <cert dir>
import http2 from "node:http2"; import http from "node:http"; import { readFileSync } from "node:fs";
const [port, target, dir] = process.argv.slice(2);
const agent = new http.Agent({ keepAlive: true, maxSockets: 64 });
http2.createSecureServer({ key: readFileSync(`${dir}/key.pem`), cert: readFileSync(`${dir}/cert.pem`), allowHTTP1: true }, (req, res) => {
  const headers = Object.fromEntries(Object.entries(req.headers).filter(([k]) => !k.startsWith(":")));
  headers.host = req.headers[":authority"] ?? req.headers.host; headers["x-forwarded-proto"] = "https";
  const up = http.request({ host: "127.0.0.1", port: target, path: req.url, method: req.method, headers, agent }, (r) => {
    const h = { ...r.headers }; for (const k of ["connection", "keep-alive", "transfer-encoding"]) delete h[k];
    res.writeHead(r.statusCode, h); r.pipe(res);
  });
  up.on("error", () => { try { res.writeHead(502); res.end(); } catch {} });
  res.on("close", () => up.destroy());
  req.pipe(up);
}).listen(Number(port), "0.0.0.0");
