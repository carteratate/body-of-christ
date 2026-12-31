// @vitest-environment jsdom

import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LoginForm } from "./LoginForm";
import { deferred } from "@/test/deferred";

const mocks = vi.hoisted(() => ({
  replace: vi.fn(),
  signInWithPassword: vi.fn(),
  signUp: vi.fn(),
  resetPasswordForEmail: vi.fn(),
  signInWithOAuth: vi.fn(),
  unsubscribe: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
}));

vi.mock("@/lib/supabase/client", () => ({
  createClient: () => ({
    auth: {
      onAuthStateChange: vi.fn(() => ({
        data: { subscription: { unsubscribe: mocks.unsubscribe } },
      })),
      signInWithPassword: mocks.signInWithPassword,
      signUp: mocks.signUp,
      resetPasswordForEmail: mocks.resetPasswordForEmail,
      signInWithOAuth: mocks.signInWithOAuth,
    },
  }),
}));

async function openSignUp() {
  await userEvent.click(screen.getByRole("button", { name: "Sign up" }));
}

beforeEach(() => {
  window.history.replaceState({}, "", "/login");
  mocks.replace.mockReset();
  mocks.signInWithPassword.mockReset();
  mocks.signUp.mockReset();
  mocks.resetPasswordForEmail.mockReset();
  mocks.signInWithOAuth.mockReset();
  mocks.signInWithOAuth.mockResolvedValue({ data: {}, error: null });
  mocks.unsubscribe.mockReset();
  mocks.signInWithPassword.mockResolvedValue({ error: null });
  mocks.signUp.mockResolvedValue({ data: { session: null }, error: null });
  mocks.resetPasswordForEmail.mockResolvedValue({ error: null });
});

afterEach(() => {
  cleanup();
});

describe("LoginForm", () => {
  it("starts Google sign-in through the auth callback", async () => {
    render(<LoginForm />);

    await userEvent.click(screen.getByRole("button", { name: "Continue with Google" }));

    expect(mocks.signInWithOAuth).toHaveBeenCalledWith({
      provider: "google",
      options: { redirectTo: `${window.location.origin}/auth/callback?next=/search&flow=google` },
    });
    expect(
      (screen.getByRole("button", { name: "Continue with Google" }) as HTMLButtonElement).disabled,
    ).toBe(true);
  });

  it("carries the question page and the passage to save through Google and the confirmation email", async () => {
    const next = "/questions/why-pray?save=e6ecda70-a4c6-536b-8c72-c0da877b6cb0";
    window.history.replaceState({}, "", `/signup?next=${encodeURIComponent(next)}`);
    render(<LoginForm initialMode="sign-up" />);
    await userEvent.type(screen.getByLabelText("Email"), "a@b.co");
    await userEvent.type(screen.getByLabelText("Password"), "long enough");
    await userEvent.type(screen.getByLabelText("Confirm password"), "long enough");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    const callback = `${window.location.origin}/auth/callback?next=${encodeURIComponent(next)}`;
    expect(mocks.signUp).toHaveBeenCalledWith(expect.objectContaining({ options: { emailRedirectTo: callback } }));

    await userEvent.click(screen.getByRole("button", { name: "Continue with Google" }));
    expect(mocks.signInWithOAuth).toHaveBeenCalledWith({ provider: "google", options: { redirectTo: `${callback}&flow=google` } });
  });

  it("re-enables the form when Google sign-in cannot start", async () => {
    mocks.signInWithOAuth.mockResolvedValue({ data: {}, error: new Error("provider disabled") });
    render(<LoginForm />);

    await userEvent.click(screen.getByRole("button", { name: "Continue with Google" }));

    expect((await screen.findByRole("alert")).textContent).toContain("couldn't start Google sign-in");
    expect(
      (screen.getByRole("button", { name: "Continue with Google" }) as HTMLButtonElement).disabled,
    ).toBe(false);
  });

  it("recovers when Google sign-in throws", async () => {
    mocks.signInWithOAuth.mockRejectedValue(new Error("network down"));
    render(<LoginForm />);

    await userEvent.click(screen.getByRole("button", { name: "Continue with Google" }));

    expect((await screen.findByRole("alert")).textContent).toContain("couldn't reach the authentication service");
    expect(
      (screen.getByRole("button", { name: "Continue with Google" }) as HTMLButtonElement).disabled,
    ).toBe(false);
  });

  it("unlocks the form when Back restores the page from the back-forward cache", async () => {
    mocks.signInWithOAuth.mockReturnValue(new Promise(() => {}));
    render(<LoginForm />);
    const google = screen.getByRole("button", { name: "Continue with Google" }) as HTMLButtonElement;

    await userEvent.click(google);
    expect(google.disabled).toBe(true);

    act(() => {
      window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
    });
    expect(google.disabled).toBe(false);
  });

  it("explains an unfinished Google sign-in without blaming an email link", () => {
    window.history.replaceState({}, "", "/login?error=oauth");
    render(<LoginForm />);

    expect(screen.getByRole("alert").textContent).toContain("Google sign-in didn't finish");
    expect(window.location.search).toBe("");
  });

  it("blocks signup and explains when the passwords do not match", async () => {
    render(<LoginForm />);
    await openSignUp();

    await userEvent.type(screen.getByLabelText("Email"), "reader@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "long-enough");
    await userEvent.type(screen.getByLabelText("Confirm password"), "different");

    expect(screen.getByText("Passwords do not match.")).toBeTruthy();
    expect(
      (screen.getByRole("button", { name: "Create account" }) as HTMLButtonElement)
        .disabled,
    ).toBe(true);
    expect(mocks.signUp).not.toHaveBeenCalled();
  });

  it("does not impose the signup minimum on an existing user's login", async () => {
    render(<LoginForm />);

    const passwordInput = screen.getByLabelText("Password") as HTMLInputElement;
    expect(passwordInput.minLength).toBe(-1);

    await userEvent.type(screen.getByLabelText("Email"), "reader@example.com");
    await userEvent.type(passwordInput, "short7");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(mocks.signInWithPassword).toHaveBeenCalledWith({
        email: "reader@example.com",
        password: "short7",
      });
    });
  });

  it("shows a callback failure once and removes it from the URL", () => {
    window.history.replaceState({}, "", "/login?error=auth");

    render(<LoginForm />);

    expect(
      screen.getByText(
        "This confirmation link is invalid or has expired. Please sign up again or request a new link.",
      ),
    ).toBeTruthy();
    expect(window.location.pathname).toBe("/login");
    expect(window.location.search).toBe("");
  });

  it("explains how to recover trial activity after switching accounts", () => {
    window.history.replaceState({}, "", "/login?reason=trial-other-account");

    render(<LoginForm />);

    expect(
      screen.getByText(
        "Sign in with the account that previously received this browser's trial searches and saved passages.",
      ),
    ).toBeTruthy();
    expect(window.location.search).toBe("");
  });

  it("recovers from a thrown authentication error", async () => {
    mocks.signInWithPassword.mockRejectedValue(new Error("network unavailable"));
    render(<LoginForm />);

    await userEvent.type(screen.getByLabelText("Email"), "reader@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(
      await screen.findByText(
        "We couldn't reach the authentication service. Please try again.",
      ),
    ).toBeTruthy();
    expect((screen.getByRole("button", { name: "Sign in" }) as HTMLButtonElement).disabled).toBe(
      false,
    );
  });

  it("locks inputs and mode controls while a request is active", async () => {
    const pending = deferred<{ error: null }>();
    mocks.signInWithPassword.mockReturnValue(pending.promise);
    render(<LoginForm />);

    await userEvent.type(screen.getByLabelText("Email"), "reader@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect((screen.getByLabelText("Email") as HTMLInputElement).disabled).toBe(true);
    expect((screen.getByLabelText("Password") as HTMLInputElement).disabled).toBe(true);
    expect(
      (screen.getByRole("button", { name: "Forgot your password?" }) as HTMLButtonElement)
        .disabled,
    ).toBe(true);
    expect((screen.getByRole("button", { name: "Sign up" }) as HTMLButtonElement).disabled).toBe(
      true,
    );

    pending.resolve({ error: null });
    await waitFor(() => {
      expect((screen.getByLabelText("Email") as HTMLInputElement).disabled).toBe(false);
    });
  });
});
