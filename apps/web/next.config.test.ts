import { afterEach, describe, expect, it, vi } from "vitest";

afterEach(() => { vi.unstubAllEnvs(); vi.resetModules(); });

/** What every answer carries. */
async function everyAnswer(): Promise<Map<string, string>> {
  const { default: nextConfig } = await import("./next.config");
  const [all] = await nextConfig.headers!();
  expect(all.source).toBe("/(.*)");
  return new Map(all.headers.map(({ key, value }) => [key, value]));
}

async function policy(): Promise<Record<string, string[]>> {
  const csp = (await everyAnswer()).get("Content-Security-Policy")!;
  return Object.fromEntries(csp.split("; ").map((directive) => {
    const [name, ...sources] = directive.split(" ");
    return [name, sources];
  }));
}

describe("Content-Security-Policy", () => {
  it("allows PostHog's US hosts, which PostHogProvider sends to by default", async () => {
    expect((await policy())["connect-src"]).toEqual(expect.arrayContaining(["https://us.i.posthog.com", "https://us-assets.i.posthog.com"]));
  });

  it("runs this site's scripts only, and leaves nothing it does not name open", async () => {
    vi.stubEnv("VERCEL_ENV", "production");
    expect(await policy()).toMatchObject({
      "default-src": ["'self'"], "script-src": ["'self'", "'unsafe-inline'"], "object-src": ["'none'"],
      "base-uri": ["'none'"], "form-action": ["'self'"], "frame-ancestors": ["'none'"],
    });
  });

  it("lets Vercel's toolbar work on a preview", async () => {
    vi.stubEnv("VERCEL_ENV", "preview");
    const { "script-src": scripts, "frame-src": frames } = await policy();
    expect(scripts).toContain("https://vercel.live");
    expect(frames).toContain("https://vercel.live");
  });
});

it("tells browsers what the site does not use, and leaves the clipboard alone", async () => {
  const headers = await everyAnswer();
  expect(headers.get("X-Content-Type-Options")).toBe("nosniff");
  expect(headers.get("Referrer-Policy")).toBe("strict-origin-when-cross-origin");
  expect(headers.get("Permissions-Policy")).toContain("camera=()");
  expect(headers.get("Permissions-Policy")).not.toContain("clipboard");
});
