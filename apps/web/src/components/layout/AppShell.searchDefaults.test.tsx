// @vitest-environment jsdom

/** Search defaults across page visits: the real AppShell, search page and Settings over a
 *  scripted account server (a change queued when the page is left, issue 19-b1). */

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SearchPage } from "@/components/search/SearchPage";
import { SettingsPage } from "@/components/settings/SettingsPage";
import type { Preferences } from "@/lib/api";
import { deferred } from "@/test/deferred";
import { stubMatchMedia } from "@/test/match-media";
import { AppShell } from "./AppShell";

const START: Preferences = {
  default_collections: ["bible"],
  preferred_translation: "WEB-C",
  theme: "dark",
  result_card_style: "tint",
};

const server = vi.hoisted(() => ({
  stored: null as unknown as Preferences,
  /** Each PUT in order, waiting for the test to answer it. */
  puts: [] as { token: string; update: Partial<Preferences>; apply: () => void; answer: () => void; refuse: () => void }[],
}));
const auth = vi.hoisted(() => ({
  change: null as null | ((event: string, session: unknown) => void),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/search",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));
vi.mock("./Sidebar", () => ({ Sidebar: () => null }));
vi.mock("next/link", () => import("@/test/next-link-mock"));
vi.mock("./MobileTopBar", () => ({ MobileTopBar: () => null }));
vi.mock("./guestGate", () => ({ useGuestGate: () => null }));
vi.mock("@/lib/whenIdle", () => ({ whenIdle: () => () => {} }));
vi.mock("@/lib/supabase/client", () => ({
  createClient: () => ({
    auth: {
      getSession: async () => ({ data: { session: session("token-1", "user-1") }, error: null }),
      onAuthStateChange: (listener: typeof auth.change) => {
        auth.change = listener;
        return { data: { subscription: { unsubscribe: () => {} } } };
      },
    },
  }),
}));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  getSearchHistoryPage: async () => ({ searches: [], next_cursor: null }),
  getPreferences: async () => server.stored,
  updatePreferences: (token: string, update: Partial<Preferences>) => {
    const { promise, resolve, reject } = deferred<Preferences>();
    let snapshot: Preferences | null = null;
    // The API merges a PUT into the stored row and answers with the whole row.
    const apply = () => { snapshot = server.stored = { ...server.stored, ...update }; };
    server.puts.push({
      token, update, apply,
      answer: () => { if (!snapshot) apply(); resolve(snapshot!); },
      refuse: () => reject(new Error("refused")),
    });
    return promise;
  },
}));

function session(accessToken: string, id: string) {
  return { access_token: accessToken, user: { id } };
}

function App({ page }: { page: "search" | "settings" | "history" }) {
  return (
    <AppShell>
      {page === "search" ? <SearchPage /> : page === "settings" ? <SettingsPage /> : <p>History</p>}
    </AppShell>
  );
}

const pill = (name: string) => screen.getByRole("button", { name });
const toggle = (name: string) => fireEvent.click(pill(name));
const selected = () => ["Bible", "Catechism", "Church Fathers", "Summa Theologica"]
  .filter((name) => pill(name).getAttribute("aria-pressed") === "true");
/** Do something to a PUT and let its consequences settle. */
const put = (index: number, how: "answer" | "refuse" | "apply") => act(async () => {
  server.puts[index][how]();
  await new Promise((resolve) => setTimeout(resolve, 0));
});

async function openSearch() {
  const view = render(<App page="search" />);
  await screen.findByRole("button", { name: "Bible" });
  return { go: (page: "search" | "settings" | "history") => view.rerender(<App page={page} />), ...view };
}

beforeEach(() => {
  server.stored = START;
  server.puts = [];
  document.documentElement.removeAttribute("data-theme");
  stubMatchMedia(false);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("search defaults across page visits", () => {
  it("saves in order when the page is left with one save in flight and one queued", async () => {
    const { go } = await openSearch();
    toggle("Catechism");
    toggle("Church Fathers");
    go("history");
    go("search");
    expect(selected()).toEqual(["Bible", "Catechism", "Church Fathers"]);
    toggle("Summa Theologica");

    expect(server.puts).toHaveLength(1);
    await put(0, "answer");
    expect(server.puts).toHaveLength(2);
    await put(1, "answer");
    await put(2, "answer");
    expect(server.puts).toHaveLength(3);
    expect(server.stored.default_collections).toEqual(["bible", "catechism", "church-fathers", "summa"]);

    go("history");
    go("search");
    expect(selected()).toEqual(["Bible", "Catechism", "Church Fathers", "Summa Theologica"]);
  });

  it("finishes a queued save for a reader who only leaves", async () => {
    const { go } = await openSearch();
    toggle("Catechism");
    toggle("Church Fathers");
    go("history");
    await put(0, "answer");
    await put(1, "answer");
    expect(server.stored.default_collections).toEqual(["bible", "catechism", "church-fathers"]);
  });

  it("keeps a theme and card style chosen while a collection save was in flight", async () => {
    const { go } = await openSearch();
    toggle("Catechism");
    await put(0, "apply"); // stored with the old theme; its answer is still on the way
    go("settings");
    fireEvent.click(screen.getByRole("switch", { name: "Toggle light/dark mode" }));
    await put(1, "answer");
    fireEvent.click(screen.getByRole("switch", { name: "Toggle plain result cards" }));
    await put(2, "answer");
    await put(0, "answer");

    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
    expect(document.cookie).toContain("light");
    expect(screen.getByText("Plain")).toBeTruthy();
    expect(server.stored).toEqual({
      ...START, default_collections: ["bible", "catechism"], theme: "light", result_card_style: "plain",
    });
  });

  it("keeps the latest theme when an earlier theme save answers late", async () => {
    const { go } = await openSearch();
    const themeSwitch = () => screen.getByRole("switch", { name: "Toggle light/dark mode" });
    go("settings");
    fireEvent.click(themeSwitch());
    go("history");
    go("settings");
    fireEvent.click(themeSwitch());
    await put(1, "answer");
    await put(0, "answer");
    expect(document.documentElement.getAttribute("data-theme")).not.toBe("light");
    expect(document.cookie).not.toContain("light");
  });

  it("keeps a queued collection change when a Settings save answers with the old collections", async () => {
    const { go } = await openSearch();
    toggle("Catechism");
    toggle("Church Fathers");
    go("settings");
    fireEvent.click(screen.getByRole("switch", { name: "Toggle light/dark mode" }));
    expect(server.puts[1].update).toEqual({ theme: "light" });
    await put(1, "answer");
    go("search");
    expect(selected()).toEqual(["Bible", "Catechism", "Church Fathers"]);
  });

  it("still says a default was not saved to a reader who was away when it failed", async () => {
    const { go } = await openSearch();
    toggle("Catechism");
    go("history");
    await put(0, "refuse");
    await put(1, "refuse"); // the one retry
    go("search");
    expect(server.puts).toHaveLength(2);
    expect(server.stored).toEqual(START);
    expect(selected()).toEqual(["Bible", "Catechism"]);
    expect(screen.getByText("Default not saved")).toBeTruthy();

    toggle("Church Fathers");
    await put(2, "answer");
    expect(screen.queryByText("Default not saved")).toBeNull();
    expect(server.stored.default_collections).toEqual(["bible", "catechism", "church-fathers"]);
  });

  it("sends a waiting save with the token as it is by then", async () => {
    await openSearch();
    toggle("Catechism");
    toggle("Church Fathers");
    act(() => auth.change!("TOKEN_REFRESHED", session("token-2", "user-1")));
    await put(0, "answer");
    expect(server.puts.map((sent) => sent.token)).toEqual(["token-1", "token-2"]);
  });

  it.each([
    ["sign-out", "SIGNED_OUT", null, "answer"],
    ["sign-out, the save failing", "SIGNED_OUT", null, "refuse"],
    ["another account", "SIGNED_IN", session("token-b", "user-2"), "answer"],
  ] as const)("stops at %s: nothing more is sent and the late answer changes nothing", async (_name, event, next, how) => {
    const replace = vi.fn();
    vi.stubGlobal("location", { pathname: "/search", search: "", href: "http://localhost/search", replace });
    const { go } = await openSearch();
    toggle("Catechism");
    toggle("Church Fathers");
    act(() => auth.change!(event, next));
    expect(replace).toHaveBeenCalledOnce();

    await put(0, how);
    expect(server.puts).toHaveLength(1);
    expect(screen.queryByText(/Default/)).toBeNull();
    // The preferences were cleared with the account, so the page is back on the built-in ones.
    go("history");
    go("search");
    expect(selected()).toEqual(["Bible", "Catechism", "Church Fathers", "Summa Theologica"]);
  });
});
