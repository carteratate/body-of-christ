// @vitest-environment jsdom

// Corpus cleanup 2.4d: the reader labels a passage that states a position its document
// rejects, and renders every other passage as before.

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { Passage } from "./Passage";
import type { ReaderPassage } from "@/lib/api";

afterEach(cleanup);

const LABEL = "Condemned proposition 31 (condemned by Leo X, Exsurge Domine)";
const TEXT = "In every good work the just man sins.";

function passage(overrides: Partial<ReaderPassage> = {}): ReaderPassage {
  return {
    id: "00000000-0000-0000-0000-000000000031",
    anchor: "exsurge-domine/31",
    chapter_key: "exsurge-domine",
    chapter_label: "Exsurge Domine",
    unit_label: LABEL,
    reference: "Pope Leo X — Exsurge Domine, §31",
    content: TEXT,
    voice: "rejected",
    ...overrides,
  };
}

describe("Passage", () => {
  it("sets a rejected passage off as a quotation under a caption, not an inline marker", () => {
    const { container } = render(<Passage passage={passage()} highlighted={false} />);
    const caption = screen.getByText(LABEL).closest("p")!;
    expect(caption.textContent).toBe(`${LABEL} · a position the document rejects`);
    const quoted = screen.getByText(TEXT).closest("[data-voice='rejected']")!;
    expect(caption.compareDocumentPosition(quoted) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(container.querySelector("sup")).toBeNull();
  });

  it("captions a condemned writer's document with its recorder (5.6a)", () => {
    const label = "Letter of Arius to Eusebius of Nicomedia";
    render(<Passage passage={passage({ voice: "condemned", unit_label: label })} highlighted={false}
                    recordedBy="Socrates Scholasticus" />);
    const caption = screen.getByText(label).closest("p")!;
    expect(caption.textContent).toBe(
      `${label} · by a writer the Church condemned; recorded by Socrates Scholasticus`);
    expect(screen.getByText(TEXT).closest("[data-voice='condemned']")).not.toBeNull();
  });

  it("anchors and highlights the passage a link lands on, with no voice caption", () => {
    const { container } = render(<Passage passage={passage({ voice: undefined })} highlighted />);
    const text = document.getElementById("anchor-exsurge-domine/31")!;
    expect(text.textContent).toBe(`${LABEL}${TEXT}`);
    expect(text.className).toContain("whitespace-pre-wrap");
    expect(text.style.background).not.toBe("");
    expect(container.querySelector("[data-voice]")).toBeNull();
  });
});

describe("Passage text labels (corpus cleanup 2.4f)", () => {
  const LATIN = "https://www.vatican.va/content/francesco/la/motu_proprio/documents/papa-francesco-motu-proprio_20150815_de-concordia-inter-codices.html";
  const plain = { unit_label: null, voice: undefined, content: "Only those marriages are valid…" };

  it("shows the unofficial-English line under the text, Latin linked", () => {
    render(<Passage passage={passage({ ...plain, text_status: "unofficial_english", official_latin_url: LATIN })} highlighted={false} />);
    const label = screen.getByTestId("text-label");
    expect(label.textContent).toMatch(/^Unofficial English translation \(L’Osservatore Romano\)\. The Latin text is official/);
    expect(screen.getByRole("link", { name: /The Latin text is official/ }).getAttribute("href")).toBe(LATIN);
    const text = screen.getByText(plain.content);
    expect(text.compareDocumentPosition(label) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("shows the scanned-edition label", () => {
    render(<Passage passage={passage({ ...plain, text_source: "ocr" })} highlighted={false} />);
    expect(screen.getByTestId("text-label").textContent).toBe("Text from a scanned edition");
  });

  it("adds nothing without the fields", () => {
    const { container } = render(<Passage passage={passage(plain)} highlighted={false} />);
    expect(screen.queryByTestId("text-label")).toBeNull();
    expect(container.querySelectorAll("p")).toHaveLength(1);
  });
});

describe("Passage inline label", () => {
  it("leaves the label off when the passage opens with it", () => {
    // 6,166 Summa passages open "I answer that, ..." or "On the contrary, ...", and 44
    // Catechism paragraphs with their own number (live corpus, 20 Nov 2026).
    const { container } = render(<Passage passage={passage({
      voice: undefined, unit_label: "I answer that",
      content: "I answer that, This sacrament was appropriately instituted at the supper.",
    })} highlighted={false} />);
    expect(container.querySelector("sup")).toBeNull();
  });

  it("keeps the label when the text does not say it", () => {
    const { container } = render(<Passage passage={passage({
      voice: undefined, unit_label: "Objection 1",
      content: "It would seem that the marriage act is not meritorious.",
    })} highlighted={false} />);
    expect(container.querySelector("sup")?.textContent).toBe("Objection 1");
  });
});

describe("Passage paragraphs", () => {
  // The card keeps a passage's paragraph breaks (`PassageText`); the reader collapsed them.
  const TWO_PARAGRAPHS = "SECTION 1 The Avoidance of War\n\nEven though recent wars have wrought physical and moral havoc…";

  it("keeps the paragraph breaks of an earlier wording, as the card does", () => {
    const older = passage({ id: "older", anchor: "can/295/history-1983", voice: undefined, unit_label: null, content: TWO_PARAGRAPHS });
    render(<Passage passage={passage({ voice: undefined })} highlighted={false} history={[older]} highlightAnchor={older.anchor} />);
    expect(document.getElementById("anchor-can/295/history-1983")!.className).toContain("whitespace-pre-wrap");
  });
});
