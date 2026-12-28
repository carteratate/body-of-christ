// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BottomBar } from "./BottomBar";

function renderBar(activeCollections: string[], preferenceSaveStatus: "saved" | "failed" | null = null) {
  return render(
    <BottomBar
      activeCollections={activeCollections}
      onToggleCollection={vi.fn()}
      preferenceSaveStatus={preferenceSaveStatus}
      searchValue=""
      onSearchChange={vi.fn()}
      onSearch={vi.fn()}
      loading={false}
      isSearchActive={false}
      submittedCollections={[]}
      visibleCollections={[]}
      onToggleVisible={vi.fn()}
    />,
  );
}

describe("BottomBar layout", () => {
  afterEach(cleanup);

  it("on phones, shows only a failed save and reads the others out", () => {
    renderBar(["bible"], "saved");
    expect(screen.getByRole("status").textContent).toBe("Default saved");
    expect(screen.getByRole("status").className).toContain("max-md:sr-only");
    cleanup();
    renderBar(["bible"], "failed");
    expect(screen.getByRole("status").textContent).toBe("Default not saved");
    expect(screen.getByRole("status").className).not.toContain("sr-only");
  });
});
