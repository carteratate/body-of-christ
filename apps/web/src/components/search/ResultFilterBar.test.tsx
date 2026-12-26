// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ResultFilterBar } from "./ResultFilterBar";

afterEach(cleanup);

describe("ResultFilterBar", () => {
  it("toggles a source's results", () => {
    const onToggleVisible = vi.fn();
    render(
      <ResultFilterBar
        submittedCollections={["bible", "catechism"]}
        visibleCollections={["bible", "catechism"]}
        onToggleVisible={onToggleVisible}
      />,
    );

    const bible = screen.getByRole("button", { name: "Bible" });
    fireEvent.click(bible);
    expect(onToggleVisible).toHaveBeenCalledWith("bible");
  });
});
