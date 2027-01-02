import type { Session } from "@supabase/supabase-js";
import { expect, it } from "vitest";
import { mustDecideOnPassword } from "./password-question";

const EARLY = "2026-01-01T00:00:00.123456Z", LATE = "2026-01-01T00:00:01Z";
const token = (method: string) => `h.${Buffer.from(JSON.stringify({ iat: 1, amr: [{ method, timestamp: 1 }] })).toString("base64url")}.s`;
function session(ways: [string, string][], { method = "oauth", app = {} } = {}): Session {
  return { access_token: token(method), user: { app_metadata: app, identities: ways.map(([provider, created_at]) => ({ provider, created_at })) } } as unknown as Session;
}

it("asks only someone here through Google, about a password older than that", () => {
  expect(mustDecideOnPassword(session([["email", EARLY], ["google", LATE]]))).toBe(true);
  expect(mustDecideOnPassword(session([["google", LATE], ["email", EARLY]]))).toBe(true);

  expect(mustDecideOnPassword(session([["email", EARLY], ["google", LATE]], { method: "password" }))).toBe(false);
  expect(mustDecideOnPassword(session([["email", EARLY], ["google", LATE]], { app: { password_kept: true } }))).toBe(false);
  expect(mustDecideOnPassword(session([["google", EARLY], ["email", LATE]]))).toBe(false);
  expect(mustDecideOnPassword(session([["google", EARLY]]))).toBe(false);
  expect(mustDecideOnPassword(session([["email", EARLY]]))).toBe(false);
  expect(mustDecideOnPassword({ access_token: "x", user: { app_metadata: {} } } as unknown as Session)).toBe(false);
  expect(mustDecideOnPassword(null)).toBe(false);
});
