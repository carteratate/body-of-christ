/** Supabase's session cookie, whole or in numbered parts; not the one an unfinished
 *  sign-in leaves (`…-auth-token-code-verifier`). */
const SESSION_COOKIE = /^sb-.*-auth-token(?:\.\d+)?$/;

export function isSessionCookie(name: string): boolean {
  return SESSION_COOKIE.test(name);
}
