// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { SITE_DESCRIPTION } from "@/lib/site-description";
import { AboutPage } from "./AboutPage";

afterEach(cleanup);

describe("AboutPage", () => {
  it("opens with the shared site description the landing page uses", () => {
    render(<AboutPage />);
    expect(screen.getByText(SITE_DESCRIPTION)).toBeTruthy();
  });
});
