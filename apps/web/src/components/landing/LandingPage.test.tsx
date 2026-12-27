// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LandingPage } from "./LandingPage";

vi.mock("next/link", () => import("@/test/next-link-mock"));

afterEach(cleanup);

describe("LandingPage actions", () => {
  it("leads with the example, then the visitor's own search, and keeps the privacy link", () => {
    render(<LandingPage />);
    const links = screen.getAllByRole("link");
    const names = links.map((link) => link.textContent?.trim());
    expect(names).toEqual(["Try an Example", "Try your own search", "Privacy Policy"]);
    expect(screen.getByRole("link", { name: "Try an Example" }).getAttribute("href")).toBe("/guest/example");
    expect(screen.getByRole("link", { name: "Try your own search" }).getAttribute("href")).toBe("/search/guest");
    expect(screen.getByRole("link", { name: "Privacy Policy" }).getAttribute("href")).toBe("/privacy");
    expect(screen.queryByText("Get Started")).toBeNull();
  });
});
