/** The cookie Supabase's client keeps this project's session in, whole or in numbered parts. */
export const SESSION_COOKIE_NAME = `sb-${new URL(process.env.NEXT_PUBLIC_SUPABASE_URL || "http://localhost").hostname.split(".")[0]}-auth-token`;

/** Supabase's session cookie, whole or in numbered parts; not the one an unfinished
 *  sign-in leaves (`…-auth-token-code-verifier`). */
const SESSION_COOKIE = /^sb-.*-auth-token(?:\.\d+)?$/;

export function isSessionCookie(name: string): boolean {
  return SESSION_COOKIE.test(name);
}
