// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell, useAppContext } from "./AppShell";
import { GuestClaimHttpError, type SearchHistoryPage } from "@/lib/api";
import { stubMatchMedia } from "@/test/match-media";

const state = vi.hoisted(() => ({
  getSession: vi.fn(),
  claimGuestSession: vi.fn(),
  getSearchHistoryPage: vi.fn(),
  guestToken: null as string | null,
}));

vi.mock("next/navigation", () => ({ usePathname: () => "/history" }));
vi.mock("next/dynamic", () => ({ default: () => () => null }));
vi.mock("./MobileTopBar", () => ({ MobileTopBar: () => null }));
vi.mock("@/components/common/PageSkeletons", () => ({ DestinationPageSkeleton: () => null }));
vi.mock("@/lib/whenIdle", () => ({ whenIdle: () => {} }));
vi.mock("@/lib/analytics", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/analytics")>(),
  trackGuestClaim: vi.fn(),
}));
vi.mock("@/lib/trial", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/trial")>(),
  peekGuestSessionToken: () => state.guestToken,
}));
vi.mock("@/lib/supabase/client", () => ({
  createClient: () => ({
    auth: {
      getSession: state.getSession,
      onAuthStateChange: () => ({ data: { subscription: { unsubscribe: () => {} } } }),
    },
  }),
}));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  claimGuestSession: state.claimGuestSession,
  getSearchHistoryPage: state.getSearchHistoryPage,
  getPreferences: vi.fn().mockRejectedValue(new Error("not needed here")),
}));

function session(accessToken: string | null) {
  return {
    data: { session: accessToken ? { access_token: accessToken, user: { id: "user-1" } } : null },
    error: null,
  };
}

function historyPage(...ids: string[]): SearchHistoryPage {
  return { searches: ids.map((id) => ({ id })), next_cursor: null } as unknown as SearchHistoryPage;
}

let context: ReturnType<typeof useAppContext>;
function Probe() {
  context = useAppContext();
  return <p>{`history: ${context.searches.map((search) => search.id).join(",")}`}</p>;
}

beforeEach(() => {
  state.guestToken = null;
  state.getSession.mockReset().mockResolvedValue(session("token-1"));
  state.claimGuestSession.mockReset();
  state.getSearchHistoryPage.mockReset().mockResolvedValue(historyPage());
  stubMatchMedia(false);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("a guest claim the API refuses", () => {
  beforeEach(() => {
    state.guestToken = "guest-token";
    state.claimGuestSession.mockRejectedValue(new GuestClaimHttpError(401, "expired"));
  });

  it("asks for a new sign-in when the session still holds the refused token", async () => {
    render(<AppShell><Probe /></AppShell>);
    await screen.findByRole("button", { name: "Sign in again" });
    expect(state.claimGuestSession).toHaveBeenCalledTimes(1);
  });

  it("retries once with a refreshed token, then asks for a new sign-in", async () => {
    state.getSession.mockResolvedValue(session("token-2")).mockResolvedValueOnce(session("token-1"));
    render(<AppShell><Probe /></AppShell>);
    await screen.findByRole("button", { name: "Sign in again" });
    expect(state.claimGuestSession.mock.calls.map(([token]) => token)).toEqual(["token-1", "token-2"]);
  });

  it("offers a retry, not a sign-in, when a still newer token arrived after the one retry", async () => {
    state.getSession.mockResolvedValue(session("token-3"))
      .mockResolvedValueOnce(session("token-1")).mockResolvedValueOnce(session("token-2"));
    render(<AppShell><Probe /></AppShell>);
    await screen.findByRole("button", { name: "Retry transfer" });
    expect(state.claimGuestSession).toHaveBeenCalledTimes(2);
  });
});

