// A stand-in for Supabase Auth: one throwaway ES256 key, its JWKS, and sessions for the
// two synthetic accounts in seed.sql. Also a delay proxy in front of the test database.
import { createServer } from "node:http";
import net from "node:net";
import { generateKeyPairSync, sign, randomUUID } from "node:crypto";
const PORT = Number(process.env.AUTH_PORT ?? 54399);
const { publicKey, privateKey } = generateKeyPairSync("ec", { namedCurve: "P-256" });
const jwk = { ...publicKey.export({ format: "jwk" }), kid: "bench", alg: "ES256", use: "sig", key_ops: ["verify"] };
const b64 = (v) => Buffer.from(typeof v === "string" ? v : JSON.stringify(v)).toString("base64url");
export const USERS = { heavy: "00000000-0000-4000-8000-000000000001", light: "00000000-0000-4000-8000-000000000002" };
function session(name) {
  const id = USERS[name], now = Math.floor(Date.now() / 1000), exp = now + 12 * 3600, email = `${name}@example.test`;
  const head = `${b64({ alg: "ES256", typ: "JWT", kid: "bench" })}.${b64({ iss: `http://127.0.0.1:${PORT}/auth/v1`, sub: id, aud: "authenticated", exp, iat: now, email, role: "authenticated", session_id: randomUUID(), aal: "aal1", app_metadata: { provider: "email" }, user_metadata: {} })}`;
  const token = `${head}.${sign("sha256", Buffer.from(head), { key: privateKey, dsaEncoding: "ieee-p1363" }).toString("base64url")}`;
  return { access_token: token, token_type: "bearer", expires_in: 12 * 3600, expires_at: exp, refresh_token: "bench", user: { id, aud: "authenticated", role: "authenticated", email, app_metadata: {}, user_metadata: {}, identities: [], created_at: new Date(0).toISOString() } };
}
createServer((req, res) => {
  const send = (code, body) => { res.writeHead(code, { "content-type": "application/json", "access-control-allow-origin": "*", "access-control-allow-headers": "*" }); res.end(JSON.stringify(body)); };
  const url = new URL(req.url, "http://x");
  if (req.method === "OPTIONS") return send(200, {});
  if (url.pathname.endsWith("/jwks.json")) return send(200, { keys: [jwk] });
  if (url.pathname.startsWith("/session/")) return send(200, session(url.pathname.split("/")[2]));
  return send(404, { message: "bench" });
}).listen(PORT, "127.0.0.1");
// Production's API sits about 2 ms round trip from its database.
const half = Number(process.env.DB_DELAY_MS ?? 1);
net.createServer((c) => {
  const u = net.connect(Number(process.env.DB_PORT ?? 55432), "127.0.0.1");
  for (const s of [c, u]) { s.setNoDelay(true); s.on("error", () => { c.destroy(); u.destroy(); }); }
  const pipe = (a, b) => { a.on("data", (d) => setTimeout(() => b.write(d), half)); a.on("end", () => setTimeout(() => b.end(), half)); };
  pipe(c, u); pipe(u, c);
}).listen(Number(process.env.DB_PROXY_PORT ?? 55433), "127.0.0.1");
