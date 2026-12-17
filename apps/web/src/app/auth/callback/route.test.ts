import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

type CookieWriter = { setAll: (cookies: { name: string; value: string; options: object }[]) => void };

const mocks = vi.hoisted(() => ({
  exchangeCodeForSession: vi.fn(),
  cookies: null as CookieWriter | null,
}));
const exchangeCodeForSession = mocks.exchangeCodeForSession;

vi.mock("@supabase/ssr", () => ({
  createServerClient: (_url: string, _key: string, options: { cookies: CookieWriter }) => {
    mocks.cookies = options.cookies;
    return { auth: { exchangeCodeForSession } };
  },
}));

import { GET } from "./route";

function callback(query: string, cookie?: string) {
  return GET(new NextRequest(`http://localhost:3000/auth/callback?${query}`, cookie ? { headers: { cookie } } : undefined));
}

beforeEach(() => {
  exchangeCodeForSession.mockReset();
  exchangeCodeForSession.mockResolvedValue({ error: null });
});

describe("GET /auth/callback", () => {
  it("signs in and continues to next", async () => {
    const response = await callback("code=abc&next=/search&flow=google");
    expect(response.headers.get("location")).toBe("http://localhost:3000/search");
  });

  it("writes the session cookies onto the redirect", async () => {
    exchangeCodeForSession.mockImplementation(async () => {
      mocks.cookies?.setAll([{ name: "sb-test-auth-token", value: "session", options: { path: "/" } }]);
      return { error: null };
    });
    const response = await callback("code=abc&next=/search");
    expect(response.cookies.get("sb-test-auth-token")?.value).toBe("session");
  });

  it.each(["//evil.example", "@evil.example", "https://evil.example"])(
    "ignores a next of %s that would leave the site",
    async (next) => {
      const response = await callback(`code=abc&next=${encodeURIComponent(next)}`);
      expect(response.headers.get("location")).toBe("http://localhost:3000/search");
    },
  );

  it("reports an unfinished Google sign-in", async () => {
    const response = await callback("next=/search&flow=google&error=access_denied");
    expect(response.headers.get("location")).toBe("http://localhost:3000/login?error=oauth");
  });

  it("keeps the expired-link message for a failed email confirmation", async () => {
    const response = await callback("next=/search&error=access_denied&error_code=otp_expired");
    expect(response.headers.get("location")).toBe("http://localhost:3000/login?error=auth");
  });

  it("reports a failed code exchange from Google as a Google failure", async () => {
    exchangeCodeForSession.mockResolvedValue({ error: new Error("bad code") });
    const response = await callback("code=abc&next=/search&flow=google");
    expect(response.headers.get("location")).toBe("http://localhost:3000/login?error=oauth");
  });

  const at = (offsetMs: number) => new Date(Date.now() + offsetMs).toISOString();

  it("leaves the signup method for analytics on a new account's first sign-in, and nothing else", async () => {
    exchangeCodeForSession.mockResolvedValue({ data: { user: {
      id: "u1", created_at: "2026-12-01T00:00:00Z", email_confirmed_at: at(-3000), last_sign_in_at: at(-1000),
    } }, error: null });
    const email = await callback("code=abc&next=/search");
    expect(email.cookies.get("tc_signup_completed")?.value).toBe("email");

    exchangeCodeForSession.mockResolvedValue({ data: { user: {
      id: "u2", created_at: at(-2000), email_confirmed_at: at(-2000), last_sign_in_at: at(-1500),
    } }, error: null });
    const google = await callback("code=abc&next=/search&flow=google");
    expect(google.cookies.get("tc_signup_completed")?.value).toBe("google");
  });

  it("counts a signup once per account in this browser, even signing straight back in", async () => {
    exchangeCodeForSession.mockResolvedValue({ data: { user: {
      id: "u5", created_at: at(-2000), email_confirmed_at: at(-2000), last_sign_in_at: at(-1500),
    } }, error: null });
    const first = await callback("code=abc&next=/search&flow=google");
    const seen = first.cookies.get("tc_signup_seen")?.value;
    expect(first.cookies.get("tc_signup_completed")?.value).toBe("google");
    expect(seen).toMatch(/^[0-9a-f]{32}$/);
    expect(seen).not.toContain("u5");
    const again = await callback("code=abc&next=/search&flow=google", `tc_signup_seen=${seen}`);
    expect(again.cookies.get("tc_signup_completed")).toBeUndefined();
  });

  it("does not count a returning sign-in, even minutes after signing up", async () => {
    // Signed up with Google five minutes ago, signed out, signed back in now.
    exchangeCodeForSession.mockResolvedValue({ data: { user: {
      id: "u3", created_at: at(-5 * 60_000), email_confirmed_at: at(-5 * 60_000), last_sign_in_at: at(0),
    } }, error: null });
    expect((await callback("code=abc&next=/search&flow=google")).cookies.get("tc_signup_completed")).toBeUndefined();
    expect((await callback("code=abc&next=/search")).cookies.get("tc_signup_completed")).toBeUndefined();

    exchangeCodeForSession.mockResolvedValue({ data: { user: {
      id: "u4", created_at: "2026-01-01T00:00:00Z", email_confirmed_at: "2026-01-01T00:00:00Z", last_sign_in_at: at(0),
    } }, error: null });
    expect((await callback("code=abc&next=/search&flow=google")).cookies.get("tc_signup_completed")).toBeUndefined();
    expect((await callback("code=abc&next=/search")).cookies.get("tc_signup_completed")).toBeUndefined();
  });

  it("still signs in when the signup count fails", async () => {
    const digest = vi.spyOn(crypto.subtle, "digest").mockRejectedValue(new Error("no crypto"));
    exchangeCodeForSession.mockImplementation(async () => {
      mocks.cookies?.setAll([{ name: "sb-test-auth-token", value: "session", options: { path: "/" } }]);
      return { data: { user: { id: "u9", created_at: new Date().toISOString(), last_sign_in_at: new Date().toISOString() } }, error: null };
    });
    const response = await callback("code=abc&next=/search&flow=google");
    expect(response.headers.get("location")).toBe("http://localhost:3000/search");
    expect(response.cookies.get("sb-test-auth-token")?.value).toBe("session");
    expect(response.cookies.get("tc_signup_completed")).toBeUndefined();
    digest.mockRestore();
  });
});
