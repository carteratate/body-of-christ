import type { Session } from "@supabase/supabase-js";
import { readSessionToken } from "./session-methods";

/** Whether the owner of this account's address, here through Google, has yet to say if the
 *  password the account already had is theirs: nobody confirmed the address when it was set. */
export function mustDecideOnPassword(session: Session | null): boolean {
  if (!session?.user.identities || session.user.app_metadata.password_kept) return false;
  const since = (provider: string) =>
    Date.parse(session.user.identities?.find((identity) => identity.provider === provider)?.created_at ?? "");
  return since("email") < since("google")
    && (readSessionToken(session.access_token)?.amr?.some(({ method }) => method === "oauth") ?? false);
}
