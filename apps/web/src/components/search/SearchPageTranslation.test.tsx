// @vitest-environment jsdom

import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppContext, type AppContextValue } from "@/components/layout/AppContext";
import type { Preferences } from "@/lib/api";
import { getGuestPreferenceDraft, saveGuestPreferenceDraft } from "@/lib/trial";
import { __forgetLiveTranslationsForTests } from "@/lib/useLiveTranslations";
import { SearchPage } from "./SearchPage";

const api = vi.hoisted(() => ({
  getBibleTranslations: vi.fn(), streamSearch: vi.fn(), streamGuestSearch: vi.fn(), getSearchResults: vi.fn(),
}));
const nav = vi.hoisted(() => ({ params: "", guest: false }));
const save = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(nav.params),
}));
vi.mock("@/components/layout/guestGate", () => ({
  useGuestGate: () => (nav.guest ? {
    searchCount: 0, requestSignup: vi.fn(), recordCompletedSearch: vi.fn(), requestedSearchKey: null, clearRequestedSearch: vi.fn(),
  } : null),
}));
vi.mock("./journey/SearchJourney", () => ({ SearchJourney: () => null }));
vi.mock("@/lib/supabase/client", () => ({ createClient: vi.fn() }));
vi.mock("@/lib/api", async (importOriginal) => ({ ...await importOriginal<typeof import("@/lib/api")>(), ...api }));

const page = (translation: string) => {
  const preferences: Preferences = {
    default_collections: ["bible"], preferred_translation: translation,
    default_quota: 5, last_standard_quota: 5, theme: "dark",
  };
  return (
    <AppContext.Provider value={{
      token: nav.guest ? null : "test-token", userId: nav.guest ? null : "test-user",
      preferences: nav.guest ? null : preferences, setPreferences: () => {},
      saveSearchDefault: save, searchDefaultPhase: null, searchKey: 0, searches: [],
      setActiveSearchId: () => {}, setPendingSearch: () => {}, clearPendingSearch: () => {}, refreshSearches: () => {},
    } as Partial<AppContextValue> as AppContextValue}>
      <SearchPage isGuest={nav.guest} />
    </AppContext.Provider>
  );
};
const open = async (translation: string) => {
  const view = render(page(translation));
  await act(async () => { await Promise.resolve(); });
  return view;
};
const search = (text: string) => {
  const box = screen.getByRole("textbox");
  fireEvent.change(box, { target: { value: text } });
  fireEvent.keyDown(box, { key: "Enter" });
};
const sent = (mock: typeof api.streamSearch) => mock.mock.calls.map((call) => call[2].translation);
const caret = () => screen.queryByRole("button", { name: "Choose the Bible translation" });
const choose = (name: string) => {
  fireEvent.click(caret()!);
  fireEvent.click(screen.getByRole("radio", { name }));
};

beforeEach(() => {
  __forgetLiveTranslationsForTests();
  api.getBibleTranslations.mockResolvedValue(["WEB-C", "DRA"]);
  api.streamSearch.mockResolvedValue(undefined);
  api.streamGuestSearch.mockResolvedValue(undefined);
  nav.params = "";
  nav.guest = false;
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  localStorage.clear();
  sessionStorage.clear();
});

describe("the chosen Bible in a search", () => {
  it("goes out as World English until the reader chooses, then as their choice, and is saved", async () => {
    await open("CPDV");
    choose("Douay-Rheims");
    expect(save).toHaveBeenCalledExactlyOnceWith(
      { default_collections: ["bible"], preferred_translation: "DRA" });
    search("the good shepherd");
    await waitFor(() => expect(sent(api.streamSearch)).toEqual(["DRA"]));
  });

  it("moves nobody to the Douay-Rheims by an old label", async () => {
    await open("douay-rheims");
    search("the good shepherd");
    await waitFor(() => expect(sent(api.streamSearch)).toEqual(["WEB-C"]));
    expect(save).not.toHaveBeenCalled();
  });

  it("falls back to World English, keeping the reader's choice, when the Douay-Rheims is not live", async () => {
    api.getBibleTranslations.mockResolvedValue(["WEB-C"]);
    await open("DRA");
    expect(caret()).toBeNull();
    search("the good shepherd");
    await waitFor(() => expect(sent(api.streamSearch)).toEqual(["WEB-C"]));
    expect(save).not.toHaveBeenCalled();
  });

  it("searches without the endpoint, with the pill as it was, and leaves the rest to the API", async () => {
    api.getBibleTranslations.mockRejectedValue(new Error("404"));
    await open("DRA");
    expect(caret()).toBeNull();
    search("the good shepherd");
    await waitFor(() => expect(sent(api.streamSearch)).toEqual(["DRA"]));
  });

  it("travels with a retry", async () => {
    api.streamSearch.mockImplementationOnce(async (_token, _query, _filters, callbacks) => {
      callbacks.onError("Network unavailable", "network_error", "connection");
    });
    await open("DRA");
    search("the good shepherd");
    fireEvent.click(await screen.findByRole("button", { name: "Retry search" }));
    await waitFor(() => expect(sent(api.streamSearch)).toEqual(["DRA", "DRA"]));
  });

  it("is kept in a guest's browser, for later searches and for sign-up", async () => {
    nav.guest = true;
    saveGuestPreferenceDraft({ default_collections: ["bible"], preferred_translation: "WEB-C" });
    const first = await open("WEB-C");
    choose("Douay-Rheims");
    expect(getGuestPreferenceDraft()?.preferred_translation).toBe("DRA");
    first.unmount();
    await open("WEB-C");
    search("the good shepherd");
    await waitFor(() => expect(sent(api.streamGuestSearch)).toEqual(["DRA"]));
  });
});
