"use client";

import { GOLD_LIFT } from "@/lib/lift";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { warmAppShell } from "@/components/layout/LazyAppShell";
import { createClient } from "@/lib/supabase/client";
import { trackSignupCompleted } from "@/lib/analytics";
import { afterSignIn } from "@/lib/questions";
import { whenIdle } from "@/lib/whenIdle";

/** Where the visitor was going, from this page's `next`: read when needed, in the browser. */
function destination(): string {
  return afterSignIn(new URLSearchParams(window.location.search).get("next"));
}

/** Where the confirmation email and Google come back to. `/search` stays as Supabase's list
 *  of allowed addresses has always seen it; a question page's own query needs encoding. */
function callbackUrl(extra = ""): string {
  const next = destination();
  return `${window.location.origin}/auth/callback?next=${next === "/search" ? next : encodeURIComponent(next)}${extra}`;
}

type AuthMode = "sign-in" | "sign-up" | "forgot-password";

export function LoginForm({ initialMode = "sign-in" }: { initialMode?: "sign-in" | "sign-up" }) {
  const router = useRouter();
  const [supabase] = useState(createClient);
  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // The signed-in frame, so that it is here when signing in opens it.
  useEffect(() => whenIdle(warmAppShell, 1000, 300), []);

  useEffect(() => {
    const url = new URL(window.location.href);
    if (url.searchParams.get("error") === "auth") {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- the URL can only be read after hydration
      setError(
        "This confirmation link is invalid or has expired. Please sign up again or request a new link.",
      );
      url.searchParams.delete("error");
      window.history.replaceState(window.history.state, "", url);
    } else if (url.searchParams.get("error") === "oauth") {
      setError("Google sign-in didn't finish. Please try again.");
      url.searchParams.delete("error");
      window.history.replaceState(window.history.state, "", url);
    } else if (url.searchParams.get("reason") === "session-expired") {
      setMessage(
        "Your session expired. Sign in again to transfer the trial searches and saved passages kept in this browser.",
      );
      url.searchParams.delete("reason");
      window.history.replaceState(window.history.state, "", url);
    } else if (url.searchParams.get("reason") === "trial-other-account") {
      setMessage(
        "Sign in with the account that previously received this browser's trial searches and saved passages.",
      );
      url.searchParams.delete("reason");
      window.history.replaceState(window.history.state, "", url);
    }

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "PASSWORD_RECOVERY") {
        router.replace("/update-password");
      } else if (session) {
        router.replace(destination());
      }
    });
    // Back from Google can restore this page from the back-forward cache with
    // handleGoogle's loading state still set; unlock the form.
    function handlePageShow(event: PageTransitionEvent) {
      if (event.persisted) setLoading(false);
    }
    window.addEventListener("pageshow", handlePageShow);

    return () => {
      subscription.unsubscribe();
      window.removeEventListener("pageshow", handlePageShow);
    };
  }, [router, supabase]);

  function changeMode(nextMode: AuthMode) {
    if (loading) return;
    setMode(nextMode);
    setPassword("");
    setConfirmPassword("");
    setError(null);
    setMessage(null);
  }

  async function handleGoogle() {
    setError(null);
    setMessage(null);
    setLoading(true);
    try {
      // On success the browser leaves for Google, so loading stays set.
      const { error: oauthError } = await supabase.auth.signInWithOAuth({
        provider: "google",
        options: {
          redirectTo: callbackUrl("&flow=google"),
        },
      });
      if (oauthError) {
        setError("We couldn't start Google sign-in. Please try again.");
        setLoading(false);
      }
    } catch {
      setError("We couldn't reach the authentication service. Please try again.");
      setLoading(false);
    }
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);

    if (mode === "sign-up" && password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);

    try {
      if (mode === "sign-in") {
        const { error: signInError } = await supabase.auth.signInWithPassword({
          email,
          password,
        });
        if (signInError) setError("That email and password weren't recognized. Check them and try again.");
      } else if (mode === "sign-up") {
        const { data, error: signUpError } = await supabase.auth.signUp({
          email,
          password,
          options: {
            emailRedirectTo: callbackUrl(),
          },
        });
        if (signUpError) {
          setError("We couldn't create your account. Check your details and try again.");
        } else if (!data.session) {
          setMessage("Check your email to confirm your account.");
        } else {
          // Signed in at once (no confirmation step), so no callback will count it.
          trackSignupCompleted("email");
        }
      } else {
        const { error: resetError } = await supabase.auth.resetPasswordForEmail(
          email,
          {
            redirectTo: `${window.location.origin}/update-password`,
          },
        );
        if (resetError) {
          setError("We couldn't send the reset email. Check the address and try again.");
        } else {
          setMessage("Check your email for a password reset link.");
        }
      }
    } catch {
      setError("We couldn't reach the authentication service. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  const isSignUp = mode === "sign-up";
  const passwordMismatch =
    isSignUp && confirmPassword.length > 0 && password !== confirmPassword;

  return (
    <form onSubmit={handleSubmit} onFocus={warmAppShell} className="space-y-4">
      <h2 className="text-center text-lg font-semibold text-brand-primary">
        {mode === "sign-in"
          ? "Sign in"
          : mode === "sign-up"
            ? "Create an account"
            : "Reset your password"}
      </h2>

      {mode !== "forgot-password" && (
        <>
          <button
            type="button"
            onClick={handleGoogle}
            disabled={loading}
            className="flex w-full items-center justify-center gap-2 rounded-md border border-brand-muted/40 bg-brand-bg py-2 text-sm font-semibold text-brand-primary transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- static brand mark */}
            <img src="/google-g.svg" alt="" width={18} height={18} />
            Continue with Google
          </button>
          <div className="flex items-center gap-3 text-xs text-brand-muted">
            <span className="h-px flex-1 bg-brand-muted/30" />
            or use email
            <span className="h-px flex-1 bg-brand-muted/30" />
          </div>
        </>
      )}

      <div>
        <label htmlFor="email" className="mb-1 block text-sm text-brand-muted">
          Email
        </label>
        <input
          id="email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          disabled={loading}
          required
          className="w-full rounded-md border border-brand-surface bg-brand-bg px-3 py-2 text-brand-primary placeholder:text-brand-muted focus:border-brand-accent focus:outline-none"
          placeholder="you@example.com"
        />
      </div>

      {mode !== "forgot-password" && (
        <div>
          <label htmlFor="password" className="mb-1 block text-sm text-brand-muted">
            Password
          </label>
          <input
            id="password"
            type="password"
            autoComplete={isSignUp ? "new-password" : "current-password"}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            disabled={loading}
            required
            minLength={isSignUp ? 8 : undefined}
            className="w-full rounded-md border border-brand-surface bg-brand-bg px-3 py-2 text-brand-primary placeholder:text-brand-muted focus:border-brand-accent focus:outline-none"
            placeholder={isSignUp ? "At least 8 characters" : "Your password"}
          />
        </div>
      )}

      {isSignUp && (
        <div>
          <label
            htmlFor="confirm-password"
            className="mb-1 block text-sm text-brand-muted"
          >
            Confirm password
          </label>
          <input
            id="confirm-password"
            type="password"
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(event) => setConfirmPassword(event.target.value)}
            disabled={loading}
            required
            minLength={8}
            aria-invalid={passwordMismatch}
            aria-describedby={passwordMismatch ? "password-mismatch" : undefined}
            className="w-full rounded-md border border-brand-surface bg-brand-bg px-3 py-2 text-brand-primary placeholder:text-brand-muted focus:border-brand-accent focus:outline-none"
            placeholder="Type your password again"
          />
          {passwordMismatch && (
            <p id="password-mismatch" className="mt-1 text-sm text-brand-danger">
              Passwords do not match.
            </p>
          )}
        </div>
      )}

      {error && (
        <p role="alert" className="text-sm text-brand-danger">
          {error}
        </p>
      )}
      {message && (
        <p role="status" className="text-sm text-brand-primary">
          {message}
        </p>
      )}

      <button
        type="submit"
        disabled={loading || passwordMismatch}
        className={`w-full rounded-md bg-brand-accent py-2 text-sm font-semibold text-brand-bg disabled:opacity-50 ${GOLD_LIFT}`}
      >
        {loading
          ? "Please wait…"
          : mode === "sign-in"
            ? "Sign in"
            : mode === "sign-up"
              ? "Create account"
              : "Send reset link"}
      </button>

      <div className="space-y-2 text-center text-sm">
        {mode === "sign-in" && (
          <>
            <button
              type="button"
              onClick={() => changeMode("forgot-password")}
              disabled={loading}
              className="block w-full text-brand-accent hover:opacity-80 disabled:opacity-50"
            >
              Forgot your password?
            </button>
            <p className="text-brand-muted">
              Don&apos;t have an account?{" "}
              <button
                type="button"
                onClick={() => changeMode("sign-up")}
                disabled={loading}
                className="text-brand-accent hover:opacity-80 disabled:opacity-50"
              >
                Sign up
              </button>
            </p>
          </>
        )}
        {mode !== "sign-in" && (
          <button
            type="button"
            onClick={() => changeMode("sign-in")}
            disabled={loading}
            className="text-brand-accent hover:opacity-80 disabled:opacity-50"
          >
            Back to sign in
          </button>
        )}
      </div>
    </form>
  );
}
