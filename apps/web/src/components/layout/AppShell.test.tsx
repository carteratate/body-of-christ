// @vitest-environment jsdom

import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "./AppShell";
import { hasSession } from "./useHasSession";
import { useAppContext } from "./AppContext";
import { ApiStatusError, GuestClaimHttpError, type SearchHistoryPage } from "@/lib/api";
import { keepLibraryFilter, readLibraryFilter } from "@/lib/library-filter";
import { stubMatchMedia } from "@/test/match-media";

const state = vi.hoisted(() => ({
  getSession: vi.fn(),
  leaveEndedSession: vi.fn(async () => {}),
  claimGuestSession: vi.fn(),
  getSearchHistoryPage: vi.fn(),
  getPreferences: vi.fn(),
  getSources: vi.fn(),
  getBookmarkIds: vi.fn(),
  prefetch: vi.fn(),
  authChange: (() => {}) as (event: string, session: unknown) => void,
  guestToken: null as string | null,
  pathname: "/history",
}));

const router = { prefetch: vi.fn() };
vi.mock("next/navigation", () => ({ usePathname: () => state.pathname, useRouter: () => router }));
vi.mock("./Sidebar", () => ({ Sidebar: () => null }));
vi.mock("./MobileTopBar", () => ({ MobileTopBar: () => null }));
vi.mock("@/components/common/PageSkeletons", () => ({ DestinationPageSkeleton: () => <p>skeleton</p>, PasswordResetSkeleton: () => null }));
vi.mock("@/lib/whenIdle", () => ({ whenIdle: (run: () => void) => { run(); return () => {}; } }));
vi.mock("@/lib/analytics", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/analytics")>(),
  trackGuestClaim: vi.fn(),
}));
vi.mock("@/lib/trial", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/trial")>(),
  peekGuestSessionToken: () => state.guestToken,
}));
vi.mock("@/lib/supabase/client", () => ({
  leaveEndedSession: state.leaveEndedSession,
  createClient: () => ({
    auth: {
      getSession: state.getSession,
      onAuthStateChange: (listener: (event: string, session: unknown) => void) => {
        state.authChange = listener;
        return { data: { subscription: { unsubscribe: () => {} } } };
      },
    },
  }),
}));
vi.mock("@/lib/saved-search-cache", () => ({ prefetchSavedSearchResults: state.prefetch }));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  claimGuestSession: state.claimGuestSession,
  getSearchHistoryPage: state.getSearchHistoryPage,
  getPreferences: state.getPreferences,
  getSources: state.getSources,
  getBookmarkIds: state.getBookmarkIds,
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

function Probe() {
  const { searches, searchHistoryLoadedAt, refreshSearches, removeSearch } = useAppContext();
  return (
    <>
      <p>{`${searchHistoryLoadedAt ? "loaded" : "stale"}: ${searches.map((search) => search.id).join(",")}`}</p>
      <button onClick={refreshSearches}>Refresh</button>
      <button onClick={() => removeSearch("doomed")}>Delete</button>
    </>
  );
}

beforeEach(() => {
  state.guestToken = null;
  state.pathname = "/history";
  state.getPreferences.mockReset().mockRejectedValue(new Error("not needed here"));
  state.getSources.mockReset().mockResolvedValue([]);
  state.getBookmarkIds.mockReset().mockResolvedValue({});
  state.getSession.mockReset().mockResolvedValue(session("token-1"));
  state.leaveEndedSession.mockClear();
  state.claimGuestSession.mockReset();
  state.getSearchHistoryPage.mockReset().mockResolvedValue(historyPage());
  state.prefetch.mockReset();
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

it("keeps a reader whose session could not be renewed, and lets go of one who signed out", async () => {
  document.cookie = "sb-test-auth-token=held; path=/";
  window.history.replaceState(null, "", "/questions/why-pray");
  state.getSession.mockResolvedValue({ data: { session: null }, error: new Error("busy") });
  render(<AppShell><Probe /></AppShell>);
  await screen.findByRole("button", { name: /try again/i });
  act(() => state.authChange("INITIAL_SESSION", null));
  expect(hasSession()).toBe(true);
  act(() => state.authChange("SIGNED_OUT", null));
  expect(hasSession()).toBe(false);
  document.cookie = "sb-test-auth-token=; Max-Age=0; path=/";
  window.history.replaceState(null, "", "/");
});

it("forgets what was typed in the Library when the reader signs out or another signs in", async () => {
  for (const next of [null, { access_token: "token-2", user: { id: "user-2" } }]) {
    keepLibraryFilter(false, { query: "on prayer", collection: "all" });
    render(<AppShell><Probe /></AppShell>);
    await screen.findByText(/^loaded/);
    expect(readLibraryFilter(false)?.query).toBe("on prayer");
    act(() => state.authChange(next ? "SIGNED_IN" : "SIGNED_OUT", next));
    expect(readLibraryFilter(false)).toBeNull();
    cleanup();
  }
});

it("forgets another account's Library search when its session ended without a sign-out", async () => {
  const open = async (id: string) => {
    state.getSession.mockResolvedValue({ data: { session: { access_token: id, user: { id } } } });
    render(<AppShell><Probe /></AppShell>);
    await screen.findByText(/^loaded/);
    cleanup();
  };
  await open("user-1");
  keepLibraryFilter(false, { query: "on prayer", collection: "all" });
  await open("user-1");
  expect(readLibraryFilter(false)?.query).toBe("on prayer");
  await open("user-2");
  expect(readLibraryFilter(false)).toBeNull();
});

describe("search history", () => {
  it("keeps a reload that a deletion overtakes, without the deleted search", async () => {
    state.getSearchHistoryPage.mockResolvedValueOnce(historyPage("old", "doomed"));
    render(<AppShell><Probe /></AppShell>);
    await screen.findByText("loaded: old,doomed");

    let answer!: (page: SearchHistoryPage) => void;
    state.getSearchHistoryPage.mockReturnValueOnce(new Promise((resolve) => { answer = resolve; }));
    fireEvent.click(screen.getByText("Refresh"));
    fireEvent.click(screen.getByText("Delete"));
    expect(screen.getByText("stale: old")).toBeTruthy();
    await act(async () => answer(historyPage("new", "old", "doomed")));

    expect(screen.getByText("loaded: new,old")).toBeTruthy();
  });
});

describe("what a page waits for", () => {
  const pages = (pathname: string) => {
    state.pathname = pathname;
    return render(<AppShell><Probe /></AppShell>);
  };

  it.each(["/reader/a", "/bookmarks", "/sources", "/settings", "/about", "/questions/why-pray"])(
    "%s shows once the session is settled", async (pathname) => {
      state.getPreferences.mockReturnValue(new Promise(() => {}));
      state.getSearchHistoryPage.mockReturnValue(new Promise(() => {}));
      pages(pathname);
      await screen.findByText(/^stale:/);
    });

  it.each(["/search", "/history"])("%s waits for the account's defaults and history", async (pathname) => {
    let answer!: (page: SearchHistoryPage) => void;
    state.getSearchHistoryPage.mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    pages(pathname);
    await vi.waitFor(() => expect(state.getPreferences).toHaveBeenCalled());
    await act(async () => {});
    expect(screen.getByText("skeleton")).toBeTruthy();
    await act(async () => answer(historyPage("one")));
    expect(screen.getByText("loaded: one")).toBeTruthy();
  });

  it("waits for a guest's trial activity to move, on every page", async () => {
    state.guestToken = "guest-token";
    state.claimGuestSession.mockReturnValue(new Promise(() => {}));
    pages("/reader/a");
    await vi.waitFor(() => expect(state.claimGuestSession).toHaveBeenCalled());
    await act(async () => {});
    expect(screen.getByText("skeleton")).toBeTruthy();
  });

  it("asks for a saved search early, and lets go of a stalled one before its page tries again", async () => {
    const id = "10000000-0000-4000-8000-000000000005";
    window.history.replaceState(null, "", `/search?restore=${id}`);
    const timers = vi.spyOn(window, "setTimeout");
    pages("/search");
    await waitFor(() => expect(state.prefetch).toHaveBeenCalledWith("token-1", id, expect.any(AbortSignal)));
    await screen.findByText(/^loaded:/);
    const signal = state.prefetch.mock.calls[0][2] as AbortSignal;
    expect(signal.aborted).toBe(false);
    timers.mock.calls.filter(([, delay]) => delay === 5000).forEach(([run]) => (run as () => void)());
    expect(signal.aborted).toBe(true);
    timers.mockRestore();
    window.history.replaceState(null, "", "/");
  });

  it("shows nothing when another account has signed in meanwhile", async () => {
    state.pathname = "/bookmarks";
    let answer!: (value: unknown) => void;
    state.getSession.mockResolvedValueOnce(session("token-1")).mockReturnValueOnce(new Promise((resolve) => { answer = resolve; }));
    render(<AppShell><Probe /></AppShell>);
    await waitFor(() => expect(state.getSession).toHaveBeenCalledTimes(2));
    act(() => state.authChange("SIGNED_IN", { access_token: "token-b", user: { id: "user-b" } }));
    await act(async () => answer({ data: { session: { access_token: "token-b", user: { id: "user-b" } } }, error: null }));
    expect(screen.getByText("skeleton")).toBeTruthy();
    expect(state.getPreferences).not.toHaveBeenCalled();
  });

  it("loads the Library's list once: ahead, when the browser is idle, or for the Library itself", async () => {
    const view = pages("/settings");
    await vi.waitFor(() => expect(state.getBookmarkIds).toHaveBeenCalled());
    await vi.waitFor(() => expect(state.getSources).toHaveBeenCalledTimes(1));
    state.pathname = "/sources";
    view.rerender(<AppShell><Probe /></AppShell>);
    await act(async () => {});
    expect(state.getSources).toHaveBeenCalledTimes(1);
  });
});

describe("an account whose password came before its owner", () => {
  const undecided = (app_metadata = {}) => ({ data: { session: {
    access_token: `h.${btoa(JSON.stringify({ iat: 1, amr: [{ method: "oauth", timestamp: 1 }] }))}.s`,
    user: { id: "user-1", email: "anna@example.test", app_metadata, identities: [
      { provider: "email", created_at: "2026-01-01T00:00:00Z" }, { provider: "google", created_at: "2026-02-01T00:00:00Z" }] },
  } }, error: null });

  it("asks before it loads the account or moves anything into it", async () => {
    state.guestToken = "guest-token";
    state.getSession.mockResolvedValue(undecided());
    render(<AppShell><Probe /></AppShell>);
    await screen.findByRole("heading", { name: "This account already has a password" });
    expect(screen.queryByText(/^(loaded|stale)/)).toBeNull();
    expect(state.claimGuestSession).not.toHaveBeenCalled();
    expect(state.getPreferences).not.toHaveBeenCalled();
  });

  it("does not ask again when it was answered elsewhere since this browser last looked", async () => {
    state.getSession.mockResolvedValue(undecided({ password_kept: true })).mockResolvedValueOnce(undecided());
    render(<AppShell><Probe /></AppShell>);
    await screen.findByText(/^loaded/);
    expect(state.leaveEndedSession).toHaveBeenCalledOnce();
  });
});

it("looks whether the session is over when the API refuses it, and only then", async () => {
  for (const [status, times] of [[503, 0], [401, 1]]) {
    state.getPreferences.mockRejectedValue(new ApiStatusError(status));
    render(<AppShell><Probe /></AppShell>);
    await screen.findByText(/^loaded/);
    expect(state.leaveEndedSession).toHaveBeenCalledTimes(times);
    cleanup();
  }
});
