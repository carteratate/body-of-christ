import { readSessionToken } from "./session-methods";

const LINK_LIFE_S = 60 * 60;

/** Whether this session was made by a password reset link in the last hour or so. Supabase
 *  writes how and when each session was made into its tokens; both times are its own. */
export function madeByResetLink(accessToken: string): boolean {
  const token = readSessionToken(accessToken);
  return token?.amr?.some(({ method, timestamp }) => method === "recovery" && token.iat - timestamp < LINK_LIFE_S) ?? false;
}

/** Whether the address still holds a link's code or its refusal. Supabase's client takes the
 *  code out once it has worked. */
export function linkDidNotWork({ search, hash }: Pick<Location, "search" | "hash">): boolean {
  return [search, hash].some((part) => {
    const params = new URLSearchParams(part.slice(1));
    return params.has("code") || params.has("error") || params.has("error_code");
  });
}
