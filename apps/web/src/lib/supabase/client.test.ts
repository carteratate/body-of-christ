// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createClient, leaveEndedSession } from "./client";

const COOKIE = "sb-test-auth-token";

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "https://test.supabase.co");
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "anon-key");
  vi.spyOn(console, "warn").mockImplementation(() => {});
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

/** What is left of an expired session after Supabase answers its renewal with `status`. */
async function afterRenewal(status: number) {
  const session = { access_token: "a.b.c", refresh_token: `r-${status}`, token_type: "bearer", expires_in: 3600, expires_at: Math.floor(Date.now() / 1000) - 10, user: { id: "u" } };
  document.cookie = `${COOKIE}=base64-${Buffer.from(JSON.stringify(session)).toString("base64url")}; path=/`;
  const asked = vi.fn(async () => Response.json({ code: "x", message: "x" }, { status }));
  vi.stubGlobal("fetch", asked);
  vi.useFakeTimers({ toFake: ["setTimeout"] });
  const events: string[] = [];
  const { auth } = createClient();
  auth.onAuthStateChange((event) => { events.push(event); });
  let answer: Awaited<ReturnType<typeof auth.getSession>> | undefined;
  void auth.getSession().then((value) => { answer = value; });
  while (!answer) await vi.advanceTimersByTimeAsync(1_000);
  await auth.stopAutoRefresh();
  return { kept: document.cookie.includes(`${COOKIE}=base64-`), signedOut: events.includes("SIGNED_OUT"), failed: answer.error !== null, asked: asked.mock.calls.length };
}

it("keeps a session Supabase is too busy to renew, and ends one it refuses", async () => {
  expect(await afterRenewal(429)).toMatchObject({ kept: true, signedOut: false, failed: true });
  expect(await afterRenewal(400)).toEqual({ kept: false, signedOut: true, failed: true, asked: 1 });
});

it("does not keep someone signing in waiting for the old session", async () => {
  window.history.replaceState(null, "", "/login");
  expect(await afterRenewal(429)).toMatchObject({ failed: true, asked: 1 });
  window.history.replaceState(null, "", "/");
});

it("leaves a session only when Supabase says it is over", async () => {
  for (const [status, kept] of [[400, false], [503, true], [200, true]] as const) {
    const session = { access_token: "a.b.c", refresh_token: `l-${status}`, token_type: "bearer", expires_in: 3600, expires_at: Math.floor(Date.now() / 1000) + 3000, user: { id: "u" } };
    document.cookie = `${COOKIE}=base64-${Buffer.from(JSON.stringify(session)).toString("base64url")}; path=/`;
    vi.stubGlobal("fetch", vi.fn(async () => Response.json(status === 200 ? session : { code: "session_not_found", message: "x" }, { status })));
    vi.useFakeTimers({ toFake: ["setTimeout"] });
    const client = createClient();
    let done = false;
    void leaveEndedSession(client).finally(() => { done = true; });
    while (!done) await vi.advanceTimersByTimeAsync(1_000);
    await client.auth.stopAutoRefresh();
    expect(document.cookie.includes(`${COOKIE}=base64-`)).toBe(kept);
  }
});
