// @vitest-environment jsdom
// The real Supabase client, with only its network faked.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: () => {} }) }));
vi.mock("@/lib/supabase/client", async () => {
  const { createBrowserClient } = await import("@supabase/ssr");
  return { createClient: () => createBrowserClient("https://test.supabase.co", "anon-key", { isSingleton: false }) };
});

const { default: UpdatePasswordPage } = await import("./page");

const COOKIE = "sb-test-auth-token";
const now = Math.floor(Date.now() / 1000);
const b64 = (value: unknown) => Buffer.from(JSON.stringify(value)).toString("base64url");
function session(name: string, method = "password", at = now) {
  const token = [{ alg: "ES256", kid: "k" }, { sub: name, iat: now, exp: now + 3600, amr: [{ method, timestamp: at }] }].map(b64).join(".");
  return { access_token: `${token}.c2ln`, refresh_token: name, token_type: "bearer", expires_in: 3600, expires_at: now + 3600, user: { id: name, email: `${name}@example.test` } };
}
const keep = (value: unknown, name = COOKIE) => { document.cookie = `${name}=base64-${b64(value)}; path=/`; };
const form = () => screen.queryByLabelText("New password");
const refused = () => screen.findByText("This reset link can't be used");

let passwords: string[];
let exchange: () => Response;

beforeEach(() => {
  passwords = [];
  exchange = () => Response.json({ code: "flow_state_not_found", message: "no" }, { status: 404 });
  vi.stubGlobal("fetch", vi.fn(async (input: string, init: RequestInit) => {
    if (input.includes("grant_type=pkce")) return exchange();
    if (init.method === "PUT") {
      const token = new Headers(init.headers).get("authorization")!.split(".")[1];
      passwords.push(JSON.parse(atob(token)).sub);
      return Response.json(session("reader").user);
    }
    throw new TypeError("unexpected request");
  }));
});
afterEach(() => {
  cleanup();
  document.cookie.split("; ").forEach((pair) => { document.cookie = `${pair.split("=")[0]}=; Max-Age=0; path=/`; });
  vi.unstubAllGlobals();
});

/** The page opened at `address`. */
function open(address: string) {
  window.history.replaceState(null, "", address);
  render(<UpdatePasswordPage />);
}
function submit() {
  for (const label of ["New password", "Confirm password"]) fireEvent.change(screen.getByLabelText(label), { target: { value: "long enough" } });
  fireEvent.click(screen.getByRole("button", { name: "Update password" }));
}

it("sets the password of the account the link was sent to, and names it", async () => {
  keep(session("someone-else"));
  keep("verifier/recovery", `${COOKIE}-code-verifier`);
  exchange = () => Response.json(session("reader", "recovery"));
  open("/update-password?code=good");
  await screen.findByText("for reader@example.test");
  submit();
  await screen.findByText(/Password updated/);
  expect(passwords).toEqual(["reader"]);
});

it("still opens after a reload", async () => {
  keep(session("reader", "recovery"));
  open("/update-password");
  await screen.findByText("for reader@example.test");
});

it.each([
  ["a link Supabase refuses", "?code=used", true, "password"],
  ["a link asked for in another browser", "?code=elsewhere", false, "password"],
  ["a link that has expired", "?error=access_denied&error_code=otp_expired#error=access_denied", false, "password"],
  ["no link", "", false, "password"],
  ["a bad link, after a good one", "?code=used", true, "recovery"],
])("does not open for the account signed in here with %s", async (_, query, verifier, method) => {
  keep(session("reader", method));
  if (verifier) keep("verifier/recovery", `${COOKIE}-code-verifier`);
  open(`/update-password${query}`);
  await refused();
  expect(form()).toBeNull();
  // Nor is that account signed out.
  expect(document.cookie).toContain(`${COOKIE}=base64-`);
});

it("does not open for a session a reset link made long ago", async () => {
  keep(session("reader", "recovery", now - 2 * 3600));
  open("/update-password");
  await refused();
});

it("changes nothing once another account has signed in", async () => {
  keep(session("reader", "recovery"));
  open("/update-password");
  await waitFor(() => expect(form()).not.toBeNull());
  keep(session("someone-else"));
  submit();
  await refused();
  expect(passwords).toEqual([]);
});
