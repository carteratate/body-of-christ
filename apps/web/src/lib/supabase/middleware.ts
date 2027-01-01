import { combineChunks, createServerClient, stringFromBase64URL, type SetAllCookies } from "@supabase/ssr";
import { isAuthApiError, isAuthError, isAuthSessionMissingError } from "@supabase/supabase-js";
import { NextResponse } from "next/server";
import { SESSION_COOKIE_NAME } from "@/lib/session-cookie";

/**
 * What the middleware knows about the visitor. "unknown" means the session could
 * not be checked (Supabase Auth or the JWKS endpoint unreachable). It is not the
 * same as signed out: pages render no data on the server and the API checks
 * every request itself, so an unknown visitor is let through rather than sent to
 * /login. AppShell still sends a visitor with no session to /login client-side.
 */
export type AuthState = "signed-in" | "signed-out" | "unknown";

interface ClaimsResult {
  data: { claims: { sub?: unknown } } | null;
  error: unknown;
}

/**
 * Maps a `getClaims()` result to an auth state.
 *
 * Signed out only on a definite answer: no session, a token that fails
 * verification, or Supabase Auth rejecting the session (a 4xx other than 429,
 * e.g. a revoked or already-used refresh token). Anything else — a network
 * failure, a 5xx or 429 from the JWKS or token endpoint, an unparseable
 * response — says nothing about the session, so it is unknown.
 */
export function authStateFromClaims({ data, error }: ClaimsResult): AuthState {
  const sub = data?.claims?.sub;
  if (typeof sub === "string" && sub) return "signed-in";
  if (!error) return "signed-out";
  if (isAuthSessionMissingError(error)) return "signed-out";
  if (isAuthError(error) && error.name === "AuthInvalidJwtError") return "signed-out";
  if (isAuthApiError(error) && error.status >= 400 && error.status < 500 && error.status !== 429) return "signed-out";
  return "unknown";
}

type Cookies = { name: string; value: string }[];

/** auth-js renews a session with less than this left (its EXPIRY_MARGIN_MS). */
const RENEWED_BELOW_MS = 90_000;

/** The access token `getClaims()` would renew first, read as auth-js reads it; undefined when
 *  it would not ask Supabase for a new one. */
async function tokenToRenew(cookies: Cookies): Promise<unknown> {
  try {
    const stored = await combineChunks(SESSION_COOKIE_NAME, async (name) => cookies.find((cookie) => cookie.name === name)?.value);
    if (!stored) return undefined;
    const session = JSON.parse(stored.startsWith("base64-") ? stringFromBase64URL(stored.slice("base64-".length)) : stored);
    return session.expires_at && session.expires_at * 1000 - Date.now() < RENEWED_BELOW_MS ? session.access_token ?? null : undefined;
  } catch {
    return undefined;
  }
}

const client = (cookies: { getAll: () => Cookies; setAll: SetAllCookies }) =>
  createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!, { cookies });

/** Whether `token`, expired or not, was signed by this project. True when the keys to tell by
 *  cannot be had. */
async function isOurs(token: unknown): Promise<boolean> {
  try {
    const { alg, kid } = JSON.parse(stringFromBase64URL((token as string).split(".", 1)[0]));
    // The API takes no other kind (app/auth/verify.py), and auth-js would ask Supabase about one.
    if ((alg !== "ES256" && alg !== "RS256") || !kid) return false;
    // A client without the session: one with it renews it as soon as it is made.
    const { auth } = client({ getAll: () => [], setAll: () => {} });
    return authStateFromClaims(await auth.getClaims(token as string, { allowExpired: true })) !== "signed-out";
  } catch {
    return false;
  }
}

/**
 * Who the visitor is. A session that is due is renewed, and `write` puts the new cookies, or
 * the end of the session, where the browser and the page get them.
 *
 * Supabase is asked to renew only a session this project made. Any other is left as
 * "unknown": the page's own code finds out, as for every session that could not be checked.
 */
export async function checkSession(getAll: () => Cookies, write: SetAllCookies): Promise<AuthState> {
  const due = await tokenToRenew(getAll());
  if (due !== undefined && !await isOurs(due)) return "unknown";

  // auth-js also empties the cookies when Supabase only declined to answer just now.
  let end = async () => {};
  const supabase = client({
    getAll,
    async setAll(cookies, headers) {
      // A renewed session is written at once and whole: its old refresh token is spent.
      if (cookies.some(({ value }) => value !== "")) await write(cookies, headers);
      else end = async () => { await write(cookies, headers); };
    },
  });

  // Refresh the session, then verify the access token locally against the
  // project's cached JWKS: no Auth server call unless the token needs refreshing.
  // Making the client starts the refresh, so nothing may come between it and getClaims.
  let auth: AuthState;
  try {
    auth = authStateFromClaims(await supabase.auth.getClaims());
  } catch {
    auth = "unknown";
  }
  // Only a definite answer ends a session: otherwise the reader keeps it for the next request.
  if (auth !== "unknown") await end();
  return auth;
}

/**
 * `response`, carrying everything the session refresh wrote onto `from`:
 * rotated auth cookies and the no-store headers Supabase sends with them.
 * Without the cookies the browser keeps an already-used refresh token, and
 * its next request can sign the person out.
 */
export function withSession(response: NextResponse, from: NextResponse): NextResponse {
  from.cookies.getAll().forEach((cookie) => response.cookies.set(cookie));
  for (const name of ["Cache-Control", "Expires", "Pragma"]) {
    const value = from.headers.get(name);
    if (value !== null) response.headers.set(name, value);
  }
  return response;
}

export function redirectWithSession(url: URL, from: NextResponse): NextResponse {
  return withSession(NextResponse.redirect(url), from);
}
