// @vitest-environment jsdom

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { GuestShell } from "./GuestShell";
import { useAppContext } from "./AppShell";
import type { SourceDocument } from "@/lib/api";

const state = vi.hoisted(() => ({
  pathname: "/search/guest",
  getPublicLibrary: vi.fn(),
}));

vi.mock("next/navigation", () => ({ usePathname: () => state.pathname, useRouter: () => ({ push: vi.fn(), prefetch: vi.fn() }) }));
vi.mock("./Sidebar", () => ({ Sidebar: () => null }));
vi.mock("./MobileTopBar", () => ({ MobileTopBar: () => null }));
vi.mock("@/components/common", () => ({ GuestSignupModal: () => null }));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  getPublicLibrary: state.getPublicLibrary,
}));

function Probe() {
  const { sources, sourcesReady, sourcesError } = useAppContext();
  return <p>{sourcesError ? "error" : sourcesReady ? `ready ${sources.map((s) => s.title).join(",")}` : "loading"}</p>;
}

beforeEach(() => {
  state.getPublicLibrary.mockReset();
  vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("GuestShell public Library", () => {
  it("does not load the catalogue outside the Library", async () => {
    state.pathname = "/search/guest";
    render(<GuestShell><Probe /></GuestShell>);
    expect(screen.getByText("ready")).toBeTruthy();
    await Promise.resolve();
    expect(state.getPublicLibrary).not.toHaveBeenCalled();
  });

  it("loads the public catalogue on the guest Library", async () => {
    state.pathname = "/guest/sources";
    state.getPublicLibrary.mockResolvedValue([{ id: "d1", title: "Rerum Novarum" }] as unknown as SourceDocument[]);
    render(<GuestShell><Probe /></GuestShell>);
    expect(screen.getByText("loading")).toBeTruthy();
    await screen.findByText("ready Rerum Novarum");
    expect(state.getPublicLibrary).toHaveBeenCalledTimes(1);
  });

  it("reports a failed load as an error the page can retry", async () => {
    state.pathname = "/guest/sources";
    state.getPublicLibrary.mockRejectedValue(new Error("offline"));
    render(<GuestShell><Probe /></GuestShell>);
    await waitFor(() => expect(screen.getByText("error")).toBeTruthy());
  });
});
