import { useCallback, useEffect, useLayoutEffect, useRef, useState, type Dispatch, type SetStateAction } from "react";
import { updatePreferences, type Preferences, type SearchPreferenceDraft } from "./api";
import { createPreferenceWriter, type PreferenceWriter } from "./preference-writer";

export type SearchDefaultPhase = "pending" | "saving" | "saved" | "failed" | null;

/**
 * The signed-in account's search defaults, saved as the reader changes them. AppShell
 * holds this, not the search page, so one writer keeps every save in order however often
 * the page is left and reopened.
 *
 * `save` puts the choice in the preferences at once, which is what a reopened search page
 * starts from. The server's answer is never merged back: it is a snapshot of the whole
 * account from when that save ran, and would undo a theme or card style chosen since.
 * After a failed save the choice stays, and so does the "failed" phase that says so.
 */
export function useSearchDefaults(
  token: string | null,
  setPreferences: Dispatch<SetStateAction<Preferences | null>>,
) {
  const [status, setStatus] = useState<{ phase: SearchDefaultPhase; revision: number }>(
    { phase: null, revision: 0 },
  );
  const writerRef = useRef<PreferenceWriter | null>(null);
  // Read when a save is sent: Supabase may rotate the token while one waits. A layout
  // effect, so that a click on a page just shown never finds it unset.
  const tokenRef = useRef(token);
  useLayoutEffect(() => { tokenRef.current = token; }, [token]);

  useEffect(() => {
    if (status.phase !== "pending" && status.phase !== "saved") return;
    const delay = status.phase === "pending" ? 350 : 1500;
    const timeout = setTimeout(() => {
      setStatus((current) => ({
        ...current,
        phase: current.phase === "pending" ? "saving" : current.phase === "saved" ? null : current.phase,
      }));
    }, delay);
    return () => clearTimeout(timeout);
  }, [status]);

  const save = useCallback((defaults: SearchPreferenceDraft) => {
    setPreferences((current) => current && { ...current, ...defaults });
    setStatus((current) => ({ phase: "pending", revision: current.revision + 1 }));
    writerRef.current ??= createPreferenceWriter({
      write: (value) => tokenRef.current
        ? updatePreferences(tokenRef.current, value)
        : Promise.reject(new Error("Authentication unavailable")),
      onSaved: () => setStatus((current) => ({ ...current, phase: "saved" })),
      onFailure: () => setStatus((current) => ({ ...current, phase: "failed" })),
    });
    writerRef.current.save(defaults);
  }, [setPreferences]);

  /** End the account's writer: nothing waiting is sent, and a late answer is ignored. */
  const stop = useCallback(() => {
    writerRef.current?.dispose();
    writerRef.current = null;
    setStatus((current) => ({ ...current, phase: null }));
  }, []);
  useEffect(() => stop, [stop]);

  return { phase: status.phase, save, stop };
}
