// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { EXAMPLE_QUESTION_SLUG, questionPath } from "@/lib/questions";
import { LandingPage } from "./LandingPage";

vi.mock("next/link", () => import("@/test/next-link-mock"));

afterEach(cleanup);

describe("LandingPage actions", () => {
  it("links to the example, the visitor's own search and the privacy policy", () => {
    render(<LandingPage />);
    expect(screen.getByRole("link", { name: "Try an Example" }).getAttribute("href")).toBe(questionPath(EXAMPLE_QUESTION_SLUG));
    expect(screen.getByRole("link", { name: "Try your own search" }).getAttribute("href")).toBe("/search/guest");
    expect(screen.getByRole("link", { name: "Privacy Policy" }).getAttribute("href")).toBe("/privacy");
  });
});
