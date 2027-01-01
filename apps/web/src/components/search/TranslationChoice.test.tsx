// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { CollectionToggles } from "./CollectionToggles";

function Harness({ live = true, collections = ["bible"], locked = false }: {
  live?: boolean; collections?: string[]; locked?: boolean;
}) {
  const [translation, setTranslation] = useState("WEB-C");
  return (
    <CollectionToggles
      activeCollections={collections}
      onToggle={() => {}}
      onScopeEvent={() => {}}
      scopesLocked={locked}
      translation={translation}
      onChooseTranslation={live ? setTranslation : undefined}
    />
  );
}

const caret = () => screen.getByRole("button", { name: "Choose the Bible translation" });
const radio = (name: string) => screen.getByRole("radio", { name });
const chosen = () => screen.getAllByRole("radio")
  .filter((r) => r.getAttribute("aria-checked") === "true").map((r) => r.textContent);

describe("Bible translation choice", () => {
  afterEach(cleanup);

  it("leaves the Bible pill a plain button while there is one translation", () => {
    render(<Harness live={false} />);
    const pill = screen.getByRole("button", { name: "Bible", pressed: true });
    const plain = screen.getByRole("button", { name: "Church Fathers" });
    expect(screen.queryByRole("button", { name: /translation/ })).toBeNull();
    expect(pill.className).toContain("rounded-full px-3 py-1");
    expect(plain).not.toBeNull();
  });

  it("offers the caret only while the Bible is searched", () => {
    render(<Harness collections={["summa"]} />);
    expect(screen.queryByRole("button", { name: "Choose the Bible translation" })).toBeNull();
  });

  it("is one single choice, World English first, with nothing else to press", () => {
    render(<Harness />);
    fireEvent.click(caret());
    const dialog = screen.getByRole("dialog", { name: "Search within Bible" });
    expect(screen.getByRole("radiogroup", { name: "Translation" })).toBeTruthy();
    expect(screen.getAllByRole("radio").map((r) => r.textContent)).toEqual(["World English Bible", "Douay-Rheims"]);
    expect(chosen()).toEqual(["World English Bible"]);
    expect([...dialog.querySelectorAll("button")].map((b) => b.getAttribute("aria-label") ?? b.textContent))
      .toEqual(["Close", "World English Bible", "Douay-Rheims"]);

    fireEvent.click(radio("Douay-Rheims"));
    expect(chosen()).toEqual(["Douay-Rheims"]);
    // Pressing the chosen one again does not clear it.
    fireEvent.click(radio("Douay-Rheims"));
    expect(chosen()).toEqual(["Douay-Rheims"]);
  });

  it("works by keyboard: one Tab stop, arrows move the choice and wrap, Escape returns to the caret", () => {
    render(<Harness />);
    fireEvent.click(caret());
    expect(document.activeElement).toBe(radio("World English Bible"));
    fireEvent.keyDown(document.activeElement!, { key: "ArrowDown" });
    expect(document.activeElement).toBe(radio("Douay-Rheims"));
    expect(chosen()).toEqual(["Douay-Rheims"]);
    expect(screen.getAllByRole("radio").map((r) => r.tabIndex)).toEqual([-1, 0]);
    fireEvent.keyDown(document.activeElement!, { key: "ArrowRight" });
    expect(chosen()).toEqual(["World English Bible"]);
    fireEvent.keyDown(document.activeElement!, { key: "ArrowUp" });
    expect(chosen()).toEqual(["Douay-Rheims"]);

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(caret());
    fireEvent.click(caret());
    expect(document.activeElement).toBe(radio("Douay-Rheims"));
  });

  it("closes and locks while a search runs", () => {
    const { rerender } = render(<Harness />);
    fireEvent.click(caret());
    rerender(<Harness locked />);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect((caret() as HTMLButtonElement).disabled).toBe(true);
  });
});
