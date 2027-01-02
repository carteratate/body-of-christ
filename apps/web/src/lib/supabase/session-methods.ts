/** How a session was made, from Supabase's own token: each way in, and when. */
export interface SessionMethod { method: string; timestamp: number }

export function readSessionToken(accessToken: string): { amr?: SessionMethod[]; iat: number } | null {
  try {
    return JSON.parse(atob(accessToken.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
  } catch {
    return null;
  }
}
