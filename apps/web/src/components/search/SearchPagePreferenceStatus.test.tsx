// @vitest-environment jsdom

import { StrictMode, useState } from "react";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppContext, type AppContextValue } from "@/components/layout/AppShell";
import type { Preferences } from "@/lib/api";
import { useSearchDefaults } from "@/lib/useSearchDefaults";
import { SearchPage as SearchPageAlone } from "./SearchPage";

const apiMocks = vi.hoisted(() => ({ updatePreferences: vi.fn() }));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/components/layout/guestGate", () => ({ useGuestGate: () => null }));

vi.mock("@/lib/supabase/client", () => ({ createClient: vi.fn() }));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  updatePreferences: apiMocks.updatePreferences,
}));

const PREFERENCES: Preferences = {
  default_collections: ["bible"],
  preferred_translation: "CPDV",
  default_quota: 5,
  last_standard_quota: 5,
  theme: "dark",
};

/** The page with the save AppShell gives it. */
function SearchPage({ loaded = true }: { loaded?: boolean }) {
  const [preferences, setPreferences] = useState<Preferences | null>(loaded ? PREFERENCES : null);
  const { phase, save } = useSearchDefaults("test-token", setPreferences);
  return (
    <AppContext.Provider value={{
      token: "test-token",
      userId: "test-user",
      preferences,
      setPreferences,
      saveSearchDefault: save,
      searchDefaultPhase: phase,
      searchKey: 0,
      searches: [],
      setActiveSearchId: () => {},
      setPendingSearch: () => {},
      clearPendingSearch: () => {},
      refreshSearches: () => {},
    } as Partial<AppContextValue> as AppContextValue}>
      <SearchPageAlone />
    </AppContext.Provider>
  );
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("search default save status", () => {
  it("does not save or announce defaults just because the page opened", async () => {
    apiMocks.updatePreferences.mockImplementation(async (_token, value) => ({ ...value, theme: "dark" }));
    render(<StrictMode><SearchPage /></StrictMode>);

    await act(async () => { await Promise.resolve(); });

    expect(apiMocks.updatePreferences).not.toHaveBeenCalled();
    expect(screen.queryByText("Default saved")).toBeNull();
  });

  it("leaves the account's defaults alone when they never loaded", async () => {
    render(<SearchPage loaded={false} />);

    expect(screen.getByRole("button", { name: "Catechism" }).getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(screen.getByRole("button", { name: "Catechism" }));
    await act(async () => { await Promise.resolve(); });

    // The choice still applies to this search.
    expect(screen.getByRole("button", { name: "Catechism" }).getAttribute("aria-pressed")).toBe("false");
    expect(apiMocks.updatePreferences).not.toHaveBeenCalled();
  });

  it("waits before showing a saving status, then confirms the default", async () => {
    let finishSave!: () => void;
    apiMocks.updatePreferences.mockImplementation((_token, value) => new Promise((resolve) => {
      finishSave = () => resolve({ ...value, theme: "dark" });
    }));
    render(<SearchPage />);

    fireEvent.click(screen.getByRole("button", { name: "Catechism" }));

    expect(screen.queryByText("Saving default…")).toBeNull();
    expect(await screen.findByText("Saving default…")).toBeTruthy();
    await act(async () => finishSave());
    expect(await screen.findByText("Default saved")).toBeTruthy();
  });

  it("briefly confirms a saved default beside the pills", async () => {
    apiMocks.updatePreferences.mockImplementation(async (_token, value) => ({ ...value, theme: "dark" }));
    render(<SearchPage />);

    fireEvent.click(screen.getByRole("button", { name: "Catechism" }));

    expect(await screen.findByText("Default saved")).toBeTruthy();
    await waitFor(() => expect(screen.queryByText("Default saved")).toBeNull(), { timeout: 2500 });
  });

  it("shows a failed default save after the pills without a popup or retry prompt", async () => {
    apiMocks.updatePreferences.mockRejectedValue(new Error("Preferences request failed"));
    render(<SearchPage />);

    fireEvent.click(screen.getByRole("button", { name: "Catechism" }));

    const status = await screen.findByText("Default not saved");
    const pill = screen.getByRole("button", { name: "Catechism" });
    expect(pill.compareDocumentPosition(status) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.queryByText(/retry/i)).toBeNull();
  });
});
