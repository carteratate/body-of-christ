const LINK_LIFE_S = 60 * 60;

/** Whether this session was made by a password reset link in the last hour or so. Supabase
 *  writes how and when each session was made into its tokens; both times are its own. */
export function madeByResetLink(accessToken: string): boolean {
  try {
    const { amr, iat } = JSON.parse(atob(accessToken.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))) as
      { amr?: { method: string; timestamp: number }[]; iat: number };
    return amr?.some(({ method, timestamp }) => method === "recovery" && iat - timestamp < LINK_LIFE_S) ?? false;
  } catch {
    return false;
  }
}

/** Whether the address still holds a link's code or its refusal. Supabase's client takes the
 *  code out once it has worked. */
export function linkDidNotWork({ search, hash }: Pick<Location, "search" | "hash">): boolean {
  return [search, hash].some((part) => {
    const params = new URLSearchParams(part.slice(1));
    return params.has("code") || params.has("error") || params.has("error_code");
  });
}
