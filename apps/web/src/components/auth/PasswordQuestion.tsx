"use client";

import { useState } from "react";
import { decideOnPassword, WrongPasswordError } from "@/lib/api";
import { GOLD_LIFT } from "@/lib/lift";
import { createClient } from "@/lib/supabase/client";

const WRONG = "That isn't this account's password. Try again, or remove it.";

/** Shown once, in place of the site, to someone signing in with Google to an account that
 *  already had a password: it may be somebody else's (lib/supabase/password-question.ts). */
export function PasswordQuestion({ email, onAnswered, onSignOut }: {
  email: string;
  onAnswered: () => Promise<void>;
  onSignOut: () => void;
}) {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState<"keep" | "remove" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function decide(action: "keep" | "remove") {
    setError(null);
    setBusy(action);
    try {
      // Renewed first if this page has been open, or the laptop asleep, past its token's life.
      const { data } = await createClient().auth.getSession();
      await decideOnPassword(data.session?.access_token ?? "", action === "keep" ? { action, password } : { action });
      await onAnswered();
    } catch (caught) {
      setError(caught instanceof WrongPasswordError
        ? WRONG
        : "We couldn't save your answer. Please try again.");
      setBusy(null);
    }
  }

  return (
    <div className="flex min-h-full items-center justify-center bg-brand-bg px-4 py-8">
      <main className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <p className="font-brand text-3xl font-semibold text-brand-accent">TheoCorpus</p>
          <p className="mt-2 break-words text-sm text-brand-muted">{email}</p>
        </div>
        <div className="rounded-xl bg-brand-surface p-6">
          <h1 className="font-brand text-xl font-semibold text-brand-primary">This account already has a password</h1>
          <p className="mt-2 text-sm leading-6 text-brand-muted">Enter it to keep it, or remove it and sign in with Google.</p>
          <form className="mt-5" onSubmit={(event) => { event.preventDefault(); void decide("keep"); }}>
            <input type="email" name="email" autoComplete="username" value={email} readOnly hidden />
            <label htmlFor="account-password" className="mb-1 block text-sm text-brand-muted">Password</label>
            <input
              id="account-password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              disabled={busy !== null}
              required
              aria-invalid={error === WRONG}
              aria-describedby={error === WRONG ? "password-question-error" : undefined}
              className="w-full rounded-md border border-brand-surface bg-brand-bg px-3 py-2 text-brand-primary placeholder:text-brand-muted focus:border-brand-accent focus:outline-none"
            />
            <button type="submit" disabled={busy !== null}
              className={`mt-3 w-full rounded-md bg-brand-accent py-2 text-sm font-semibold text-brand-bg disabled:opacity-50 ${GOLD_LIFT}`}>
              {busy === "keep" ? "Checking…" : "Keep it"}
            </button>
          </form>
          {error && <p id="password-question-error" role="alert" className="mt-3 text-sm text-brand-danger">{error}</p>}
          <div className="my-5 flex items-center gap-3 text-xs text-brand-muted" aria-hidden="true">
            <span className="h-px flex-1 bg-brand-muted/20" />or<span className="h-px flex-1 bg-brand-muted/20" />
          </div>
          <button type="button" disabled={busy !== null} onClick={() => { void decide("remove"); }}
            className="w-full rounded-md border border-brand-muted/40 py-2 text-sm font-semibold text-brand-primary hover:border-brand-accent disabled:opacity-50">
            {busy === "remove" ? "Removing…" : "Remove the password"}
          </button>
          <p className="mt-3 text-xs leading-5 text-brand-muted">
            Remove it if you didn&apos;t set it or don&apos;t remember it. Your searches, notes and saved passages stay, and every other device is signed out.
          </p>
        </div>
        <p className="mt-6 text-center text-sm">
          <button type="button" onClick={onSignOut} className="text-brand-accent hover:opacity-80">Sign out</button>
        </p>
      </main>
    </div>
  );
}
