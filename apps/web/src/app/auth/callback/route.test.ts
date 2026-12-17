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

function callback(query: string) {
  return GET(new NextRequest(`http://localhost:3000/auth/callback?${query}`));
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

  it("leaves the signup method for analytics when it confirms a new account, and nothing else", async () => {
    const now = new Date().toISOString();
    exchangeCodeForSession.mockResolvedValue({ data: { user: { id: "u1", email: "a@b.c", email_confirmed_at: now, created_at: "2026-12-01T00:00:00Z" } }, error: null });
    const email = await callback("code=abc&next=/search");
    expect(email.cookies.get("tc_signup_completed")?.value).toBe("email");

    exchangeCodeForSession.mockResolvedValue({ data: { user: { id: "u2", created_at: now, email_confirmed_at: now } }, error: null });
    const google = await callback("code=abc&next=/search&flow=google");
    expect(google.cookies.get("tc_signup_completed")?.value).toBe("google");
  });

  it("does not count a returning account", async () => {
    exchangeCodeForSession.mockResolvedValue({ data: { user: { id: "u3", created_at: "2026-01-01T00:00:00Z", email_confirmed_at: "2026-01-01T00:00:00Z" } }, error: null });
    expect((await callback("code=abc&next=/search&flow=google")).cookies.get("tc_signup_completed")).toBeUndefined();
    expect((await callback("code=abc&next=/search")).cookies.get("tc_signup_completed")).toBeUndefined();
  });
});
