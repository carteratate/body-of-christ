// @vitest-environment jsdom

import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { refuseSession } from "./useHasSession";
import { AuthenticatedRouteShell } from "./AuthenticatedRouteShell";

const state = vi.hoisted(() => ({ pathname: "/search", mounts: 0 }));

vi.mock("next/navigation", () => ({
  usePathname: () => state.pathname,
}));

vi.mock("./AppShell", async () => {
  const React = await vi.importActual<typeof import("react")>("react");
  return {
    AppShell: ({ children }: { children: React.ReactNode }) => {
      React.useEffect(() => {
        state.mounts += 1;
      }, []);
      return <div data-testid="authenticated-shell">{children}</div>;
    },
  };
});

vi.mock("./GuestShell", () => ({
  GuestShell: ({ children }: { children: React.ReactNode }) => <div data-testid="guest-shell">{children}</div>,
}));

beforeEach(() => {
  state.pathname = "/search";
  state.mounts = 0;
});

afterEach(cleanup);

describe("AuthenticatedRouteShell", () => {
  it("keeps one AppShell mounted across authenticated navigation", async () => {
    const view = render(<AuthenticatedRouteShell><div>Search page</div></AuthenticatedRouteShell>);
    expect(await screen.findByTestId("authenticated-shell")).toBeTruthy();
    expect(state.mounts).toBe(1);

    state.pathname = "/sources";
    view.rerender(<AuthenticatedRouteShell><div>Library page</div></AuthenticatedRouteShell>);

    expect(screen.getByText("Library page")).toBeTruthy();
    expect(state.mounts).toBe(1);
  });

  it("wraps guest routes separately and leaves public routes unwrapped", () => {
    state.pathname = "/search/guest";
    const view = render(<AuthenticatedRouteShell><div>Guest page</div></AuthenticatedRouteShell>);
    expect(screen.queryByTestId("authenticated-shell")).toBeNull();
    expect(screen.getByTestId("guest-shell")).toBeTruthy();

    state.pathname = "/login";
    view.rerender(<AuthenticatedRouteShell><div>Login page</div></AuthenticatedRouteShell>);
    expect(screen.queryByTestId("authenticated-shell")).toBeNull();
    expect(screen.queryByTestId("guest-shell")).toBeNull();
  });

  it("draws a question page in the visitor's own frame, and a guest's once the session is refused", async () => {
    state.pathname = "/questions/why-pray";
    const view = render(<AuthenticatedRouteShell><div>Question</div></AuthenticatedRouteShell>);
    expect(screen.getByTestId("guest-shell")).toBeTruthy();
    // What an unfinished sign-in leaves is no session.
    document.cookie = "sb-test-auth-token-code-verifier=x; path=/";
    view.rerender(<AuthenticatedRouteShell><div>Question</div></AuthenticatedRouteShell>);
    expect(screen.getByTestId("guest-shell")).toBeTruthy();
    document.cookie = "sb-test-auth-token.0=x; path=/";
    view.rerender(<AuthenticatedRouteShell><div>Question</div></AuthenticatedRouteShell>);
    expect(await screen.findByTestId("authenticated-shell")).toBeTruthy();
    act(refuseSession);
    expect(screen.getByTestId("guest-shell")).toBeTruthy();
    document.cookie = "sb-test-auth-token.0=; path=/; max-age=0";
  });

  it("wraps public guest information pages in the guest shell", () => {
    state.pathname = "/guest/about";
    const view = render(<AuthenticatedRouteShell><div>About</div></AuthenticatedRouteShell>);
    expect(screen.getByTestId("guest-shell")).toBeTruthy();

    state.pathname = "/guest/feedback";
    view.rerender(<AuthenticatedRouteShell><div>Feedback</div></AuthenticatedRouteShell>);
    expect(screen.getByTestId("guest-shell")).toBeTruthy();
  });
});
