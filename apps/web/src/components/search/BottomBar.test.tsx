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

  it("has no Sources label, and centres the pills on phones", () => {
    renderBar(["bible"]);
    expect(screen.queryByText(/sources:/i)).toBeNull();
    const pills = screen.getByRole("button", { name: "Bible" }).parentElement!;
    expect(pills.className).toContain("max-md:justify-center");
  });

  it("offers no number of passages: the site picks it", () => {
    renderBar(["bible"]);
    expect(screen.queryByText(/per source/i)).toBeNull();
    for (const n of ["3", "4", "5", "10"]) expect(screen.queryByRole("button", { name: new RegExp(`^${n}\\b`) })).toBeNull();
  });

  it("on phones only, draws the top edge's rule between the pills and the search box", () => {
    const { container } = renderBar(["bible"]);
    const rules = [...container.querySelectorAll('[aria-hidden="true"]')]
      .filter((element) => element.classList.contains("-mx-4"));
    expect(rules).toHaveLength(1);
    expect(rules[0].classList).toContain("md:hidden");
  });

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
