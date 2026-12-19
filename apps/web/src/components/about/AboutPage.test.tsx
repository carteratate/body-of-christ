// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { SITE_DESCRIPTION } from "@/lib/site-description";
import { AboutPage } from "./AboutPage";

afterEach(cleanup);

describe("AboutPage", () => {
  it("names no author or claim the corpus does not support", () => {
    const { container } = render(<AboutPage />);
    const text = container.textContent ?? "";
    for (const absent of [
      "Origen",
      "Chrysostom",
      "Bonaventure",
      "Hildegard",
      "Scotus",
      "counsels",
      "8th centuries",
      "canonists",
      "post-synodal",
    ]) {
      expect(text.toLowerCase()).not.toContain(absent.toLowerCase());
    }
  });

  it("opens with the shared site description the landing page uses", () => {
    render(<AboutPage />);
    expect(screen.getByText(SITE_DESCRIPTION)).toBeTruthy();
  });

  it("names the authors the corpus holds", () => {
    const { container } = render(<AboutPage />);
    const text = container.textContent ?? "";
    for (const present of [
      "Irenaeus",
      "Bernard of Clairvaux",
      "Thomas à Kempis",
    ]) {
      expect(text).toContain(present);
    }
  });

  it.each([false, true])("names the Catechism collection's three documents (guest: %s)", (isGuest) => {
    const { container } = render(<AboutPage isGuest={isGuest} />);
    const text = container.textContent ?? "";
    for (const present of [
      "Catechism of the Catholic Church (CCC)",
      "Compendium of the Catechism of the Catholic Church (2005)",
      "Catechism of the Council of Trent (1566)",
      "McHugh and Charles J. Callan's 1923 translation",
    ]) {
      expect(text).toContain(present);
    }
  });

  it("lists the Fathers without Boethius, who stays in the collection", () => {
    const { container } = render(<AboutPage />);
    expect(container.textContent).toContain(
      "Writings of the early Church Fathers from roughly the 1st through 6th centuries, including Clement of Rome, Ignatius of Antioch, Justin Martyr, Irenaeus, Cyprian, Athanasius and Augustine. The Fathers interpreted Scripture, defended the faith against heresies, and laid the theological foundations the Church still stands on. Essential for understanding how Christian doctrine developed in its earliest centuries.",
    );
    expect(container.textContent).not.toContain("Boethius");
  });
});
