"use client";

import { GOLD_LIFT } from "@/lib/lift";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import type { User } from "@supabase/supabase-js";
import { PasswordResetSkeleton } from "@/components/common/PageSkeletons";
import { createClient } from "@/lib/supabase/client";
import { linkDidNotWork, madeByResetLink } from "@/lib/supabase/recovery";

export default function UpdatePasswordPage() {
  const router = useRouter();
  const [supabase] = useState(createClient);
  const [ready, setReady] = useState(false);
  const [verificationFailed, setVerificationFailed] = useState(false);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  // Whose password the form sets: the account the reset link was sent to, and no other that
  // happens to be signed in here.
  const accountRef = useRef<User | null>(null);
  const [address, setAddress] = useState("");

  useEffect(() => {
    function open(user: User) {
      accountRef.current = user;
      setAddress(user.email ?? "");
      setVerificationFailed(false);
      setReady(true);
    }
    function refuse() {
      accountRef.current = null;
      setReady(false);
      setVerificationFailed(true);
    }

    const { data: { subscription } } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "PASSWORD_RECOVERY" && session) open(session.user);
      else if (event === "INITIAL_SESSION") {
        // The link may have worked before this listener was there, or before a reload.
        if (session && !linkDidNotWork(window.location) && madeByResetLink(session.access_token)) open(session.user);
        else if (!accountRef.current) refuse();
      } else if (accountRef.current && session?.user.id !== accountRef.current.id) refuse();
    });

    const timeout = setTimeout(() => {
      if (!accountRef.current) setVerificationFailed(true);
    }, 5000);

    return () => {
      subscription.unsubscribe();
      clearTimeout(timeout);
    };
  }, [supabase]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }

    setLoading(true);
    try {
      // Another tab may have signed in to another account since.
      const { data: { session } } = await supabase.auth.getSession();
      if (!session || session.user.id !== accountRef.current?.id) {
        setReady(false);
        setVerificationFailed(true);
        return;
      }
      const { error: updateError } = await supabase.auth.updateUser({ password });

      if (updateError) {
        setError("We couldn't update your password. Please try again.");
        return;
      }

      setSuccess(true);
      setTimeout(() => router.replace("/search"), 1500);
    } catch {
      setError("We couldn't update your password. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  if (!ready && !verificationFailed) {
    return <PasswordResetSkeleton note="Verifying reset link…" />;
  }

  if (verificationFailed) {
    return (
      <div className="flex min-h-full items-center justify-center bg-brand-bg px-4">
        <div className="w-full max-w-sm rounded-xl border border-brand-muted/20 bg-brand-surface p-6 text-center">
          <h1 className="font-brand text-xl font-semibold text-brand-primary">This reset link can&apos;t be used</h1>
          <p className="mt-3 text-sm leading-6 text-brand-muted">It may have expired or already been used, or been opened in a different browser from the one you asked in. Request a new password reset email to continue.</p>
          <a href="/login" className={`mt-6 inline-block rounded-md bg-brand-accent px-4 py-2 text-sm font-semibold text-brand-bg ${GOLD_LIFT}`}>Go to sign in</a>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-full items-center justify-center bg-brand-bg px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <h1 className="font-brand text-3xl font-semibold text-brand-accent">
            TheoCorpus
          </h1>
          <p className="mt-2 text-sm text-brand-muted">Set your new password</p>
          {address && <p className="mt-1 break-words text-sm text-brand-primary">for {address}</p>}
        </div>

        <div className="rounded-xl border border-brand-surface bg-brand-surface p-6">
          {success ? (
            <p className="text-center text-sm text-brand-primary">
              Password updated. Redirecting…
            </p>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label htmlFor="password" className="block text-sm text-brand-muted mb-1">
                  New password
                </label>
                <input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  disabled={loading}
                  required
                  minLength={8}
                  className="w-full rounded-md border border-brand-surface bg-brand-bg px-3 py-2 text-brand-primary placeholder:text-brand-muted focus:border-brand-accent focus:outline-none"
                  placeholder="At least 8 characters"
                />
              </div>
              <div>
                <label htmlFor="confirm" className="block text-sm text-brand-muted mb-1">
                  Confirm password
                </label>
                <input
                  id="confirm"
                  type="password"
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                  disabled={loading}
                  required
                  className="w-full rounded-md border border-brand-surface bg-brand-bg px-3 py-2 text-brand-primary placeholder:text-brand-muted focus:border-brand-accent focus:outline-none"
                  placeholder="Repeat new password"
                />
              </div>
              {error && <p className="text-sm text-brand-danger">{error}</p>}
              <button
                type="submit"
                disabled={loading}
                className={`w-full rounded-md bg-brand-accent py-2 text-sm font-semibold text-brand-bg disabled:opacity-50 ${GOLD_LIFT}`}
              >
                {loading ? "Updating…" : "Update password"}
              </button>
              <p className="text-center text-sm text-brand-muted">
                <a href="/login" className="text-brand-accent hover:opacity-80">
                  Back to sign in
                </a>
              </p>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
