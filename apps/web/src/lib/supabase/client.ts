import { createBrowserClient } from "@supabase/ssr";
import { isAuthApiError } from "@supabase/supabase-js";

/**
 * `fetch` for Supabase's client, for which "too many requests" on a renewal is a server that is
 * busy, as it is in the middleware. auth-js tries again and keeps the session after a 503, but
 * ends it after a 429. On the sign-in pages the old session is about to be replaced, and a
 * sign-in would wait behind those further tries, so there it ends.
 */
export async function patientFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  // eslint-disable-next-line no-restricted-globals -- Supabase's own requests, not the API's
  const response = await fetch(input, init);
  const address = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
  if (response.status !== 429 || !address.includes("grant_type=refresh_token")) return response;
  if (["/login", "/signup"].includes(window.location.pathname)) return response;
  return new Response(response.body, { status: 503, headers: response.headers });
}

export function createClient() {
  return createBrowserClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    { global: { fetch: patientFetch } },
  );
}

/** Sign out here if Supabase says the session is over, as when another device removed the
 *  account's password: this browser's token can look good for an hour more. */
export async function leaveEndedSession({ auth }: ReturnType<typeof createClient>): Promise<void> {
  const { error } = await auth.refreshSession();
  if (isAuthApiError(error)) await auth.signOut({ scope: "local" });
}
