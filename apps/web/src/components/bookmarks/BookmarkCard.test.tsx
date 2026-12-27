// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BookmarkCard } from "./BookmarkCard";
import { navigations } from "@/test/next-link-mock";
import { hasReaderReturnMarker } from "@/lib/readerNavigation";
import { trackDocumentOpened } from "@/lib/analytics";

const mocks = vi.hoisted(() => ({ updateBookmarkNote: vi.fn() }));
vi.mock("next/link", () => import("@/test/next-link-mock"));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), prefetch: vi.fn() }) }));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  updateBookmarkNote: mocks.updateBookmarkNote,
}));
vi.mock("@/lib/analytics", () => ({
  trackDocumentOpened: vi.fn(),
}));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  navigations.length = 0;
  sessionStorage.clear();
});

const BOOKMARK = {
  id: "bookmark-1",
  chunk_id: "chunk-1",
  note: null,
  created_at: "2026-08-08T00:00:00Z",
  chunk: {
    content: "A saved passage",
    source: {
      collection: "catechism",
      document_title: "Catechism of the Catholic Church",
      author: null,
      reference: "CCC §1000",
      document_id: "11111111-1111-4111-8111-111111111111",
      anchor: "ccc-1000",
      chapter_key: "ccc-1000-1099",
    },
  },
};

function card(bookmark: unknown, props: Partial<React.ComponentProps<typeof BookmarkCard>> = {}) {
  return (
    <BookmarkCard
      bookmark={bookmark as React.ComponentProps<typeof BookmarkCard>["bookmark"]}
      token="token"
      onRemove={vi.fn().mockResolvedValue(undefined)}
      onNoteUpdated={vi.fn()}
      showToast={vi.fn()}
      {...props}
    />
  );
}

function renderCard(bookmark: unknown = BOOKMARK, props?: Partial<React.ComponentProps<typeof BookmarkCard>>) {
  return render(card(bookmark, props));
}

describe("BookmarkCard action descriptions", () => {
  it("uses themed descriptions rather than native title tooltips", async () => {
    renderCard();

    const expectedDescriptions = new Map([
      ["Open passage in context", "Open the passage in context to read the surrounding text."],
      ["Remove bookmark", "Remove this passage from Saved Passages."],
      ["Copy passage", "Copy"],
    ]);
    for (const [name, expected] of expectedDescriptions) {
      const action = screen.getByRole(name === "Open passage in context" ? "link" : "button", { name });
      const descriptionId = action.getAttribute("aria-describedby");
      expect(descriptionId).toBeTruthy();
      expect(action.getAttribute("title")).toBeNull();
      action.focus();
      expect((await screen.findByRole("tooltip")).textContent).toBe(expected);
      await userEvent.keyboard("{Escape}");
      await waitFor(() => expect(screen.queryByRole("tooltip")).toBeNull());
    }
    expect(screen.queryByRole("button", { name: "Query more like this" })).toBeNull();
  });

  it("shows an existing passage note immediately with a direct edit action", () => {
    renderCard({ ...BOOKMARK, note: "Use this when discussing the resurrection of the body." });

    expect(screen.getByText("Note")).toBeTruthy();
    expect(screen.getByText("Use this when discussing the resurrection of the body.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Edit" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Note" })).toBeNull();
  });

  it("adds a trimmed private note through the inline editor", async () => {
    mocks.updateBookmarkNote.mockResolvedValue({});
    const onNoteUpdated = vi.fn();
    const showToast = vi.fn();
    renderCard(BOOKMARK, { onNoteUpdated, showToast });

    await userEvent.click(screen.getByRole("button", { name: "Add a note" }));
    const editor = screen.getByRole("textbox", { name: "Your note" });
    await userEvent.type(editor, "  A useful connection.  ");
    expect(screen.getByText(/Private · 24 \/ 3,000/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Save note" }));

    await waitFor(() => expect(mocks.updateBookmarkNote).toHaveBeenCalledWith("token", "bookmark-1", "A useful connection."));
    expect(onNoteUpdated).toHaveBeenCalledWith("bookmark-1", "A useful connection.");
    expect(showToast).toHaveBeenCalledWith("Note saved");
  });

  it("borders the whole card in the collection color", () => {
    const { container } = renderCard();

    const card = container.firstElementChild as HTMLElement;
    expect(card.className).toContain("border-[3px]");
    expect(card.className).not.toContain("border-l-4");
    expect(card.style.borderColor).toBe("var(--color-collection-catechism)");
  });

  it("falls back to the accent border for an unknown collection", () => {
    const { container } = renderCard({
      ...BOOKMARK,
      chunk: {
        ...BOOKMARK.chunk,
        source: {
          ...BOOKMARK.chunk.source,
          collection: "not-a-collection", document_title: "Unknown source",
          reference: null, anchor: null, chapter_key: null,
        },
      },
    });

    expect((container.firstElementChild as HTMLElement).style.borderColor).toBe("var(--color-brand-accent)");
  });

  it("keeps the editor and draft available when saving fails", async () => {
    mocks.updateBookmarkNote.mockRejectedValue(new Error("failed"));
    const onNoteUpdated = vi.fn();
    const showToast = vi.fn();
    renderCard(BOOKMARK, { onNoteUpdated, showToast });

    await userEvent.click(screen.getByRole("button", { name: "Add a note" }));
    const editor = screen.getByRole("textbox", { name: "Your note" });
    await userEvent.type(editor, "Do not lose this draft");
    await userEvent.click(screen.getByRole("button", { name: "Save note" }));

    await waitFor(() => expect(showToast).toHaveBeenCalledWith("Couldn't save note. Try again.", "error"));
    expect(onNoteUpdated).not.toHaveBeenCalled();
    expect((screen.getByRole("textbox", { name: "Your note" }) as HTMLTextAreaElement).value).toBe("Do not lose this draft");
  });

  it("removes an existing note when an edited draft contains only whitespace", async () => {
    mocks.updateBookmarkNote.mockResolvedValue({});
    const onNoteUpdated = vi.fn();
    const showToast = vi.fn();
    renderCard({ ...BOOKMARK, note: "Remove this note" }, { onNoteUpdated, showToast });

    await userEvent.click(screen.getByRole("button", { name: "Edit" }));
    const editor = screen.getByRole("textbox", { name: "Your note" });
    await userEvent.clear(editor);
    await userEvent.type(editor, "   ");
    await userEvent.click(screen.getByRole("button", { name: "Save note" }));

    await waitFor(() => expect(mocks.updateBookmarkNote).toHaveBeenCalledWith("token", "bookmark-1", null));
    expect(onNoteUpdated).toHaveBeenCalledWith("bookmark-1", null);
    expect(showToast).toHaveBeenCalledWith("Note removed");
  });
});

describe("BookmarkCard open in context", () => {
  it("links to the reader with a stable href and marks a same-tab return", async () => {
    const { rerender } = renderCard();
    const link = screen.getByRole("link", { name: "Open passage in context" }) as HTMLAnchorElement;
    // The return key is made after mount (useReaderReturnKey), so wait for it.
    await waitFor(() => expect(link.getAttribute("href")).toContain("returnKey="));
    const href = link.getAttribute("href")!;
    expect(href).toMatch(/^\/reader\/11111111-1111-4111-8111-111111111111\?from=saved&returnKey=[0-9a-f-]{36}&anchor=ccc-1000$/);
    rerender(card(BOOKMARK));
    expect(screen.getByRole("link", { name: "Open passage in context" }).getAttribute("href")).toBe(href);
    expect(link.dataset.prefetch).toBe("false");

    const key = new URL(link.href).searchParams.get("returnKey");
    await userEvent.click(link);
    expect(navigations).toEqual([href]);
    expect(hasReaderReturnMarker(key, "saved")).toBe(true);
    expect(trackDocumentOpened).toHaveBeenCalledWith({ collection: "catechism", source: "saved" });
  });

  it("leaves a cmd-click to the browser without a return marker", () => {
    renderCard();
    const link = screen.getByRole("link", { name: "Open passage in context" }) as HTMLAnchorElement;
    const event = new MouseEvent("click", { bubbles: true, cancelable: true, metaKey: true });
    link.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(false);
    expect(navigations).toEqual([]);
    expect(hasReaderReturnMarker(new URL(link.href).searchParams.get("returnKey"), "saved")).toBe(false);
  });
});


describe("BookmarkCard excerpt-only documents (issue #265)", () => {
  it("links to the source instead of the reader", () => {
    const bookmark = {
      id: "bookmark-1", chunk_id: "chunk-1", note: null, created_at: "2026-10-16T00:00:00Z",
      chunk: {
        content: "A saved passage",
        source: {
          collection: "catechism", document_title: "Catechism of the Catholic Church", author: null,
          reference: "CCC §1000", document_id: "11111111-1111-4111-8111-111111111111",
          anchor: "ccc-1000", chapter_key: "ccc-1000-1099",
          reader_access: "excerpt" as const, source_url: "https://www.vatican.va/archive/ENG0015/_INDEX.HTM",
          source_credit: "Excerpts from the English translation of the Catechism of the Catholic Church",
        },
      },
    };
    renderCard(bookmark);

    expect(screen.queryByRole("link", { name: "Open passage in context" })).toBeNull();
    const link = screen.getByRole("link", { name: /Read the full text at the source/ });
    expect(link.getAttribute("href")).toBe("https://www.vatican.va/archive/ENG0015/_INDEX.HTM");
    expect(link.getAttribute("target")).toBe("_blank");
    expect(screen.getByText(/Excerpts from the English translation of the Catechism/)).toBeTruthy();
  });
});

describe("BookmarkCard footnotes (issue #279)", () => {
  const CONTENT = "The death penalty is inadmissible.";
  const CREDIT = "Excerpts from the English translation of the Catechism of the Catholic Church";

  function renderCatechism(footnotes: unknown) {
    const bookmark = {
      id: "bookmark-1", chunk_id: "chunk-1", note: null, created_at: "2026-10-28T00:00:00Z",
      chunk: {
        content: CONTENT,
        footnotes: footnotes as never,
        source: {
          collection: "catechism", document_title: "Catechism of the Catholic Church", author: null,
          reference: "CCC 2267", document_id: "11111111-1111-4111-8111-111111111111",
          anchor: "ccc/2267", chapter_key: null,
          reader_access: "excerpt" as const,
          source_url: "https://www.usccb.org/sites/default/files/flipbooks/catechism/index.html",
          source_credit: CREDIT,
        },
      },
    };
    renderCard(bookmark);
  }

  it("puts each marker at its offset and lists the notes", () => {
    renderCatechism([{ n: 68, text: "Francis, Address.", at: CONTENT.length }]);

    const passage = screen.getByText(/death penalty/).closest("p")!;
    expect(passage.querySelector("sup")?.textContent).toBe("68");
    expect(screen.getByText("68. Francis, Address.")).toBeTruthy();
  });

  it("ignores a note whose offset is outside the passage", () => {
    renderCatechism([{ n: 70, text: "Nowhere.", at: -2 }]);

    expect(screen.getByText(CONTENT).querySelector("sup")).toBeNull();
    expect(screen.queryByText("70. Nowhere.")).toBeNull();
  });

  it("copies the text, then its notes, then the credit", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    renderCatechism([{ n: 68, text: "Francis, Address.", at: CONTENT.length }]);
    await userEvent.click(screen.getByRole("button", { name: "Copy passage" }));

    const copied = writeText.mock.calls[0][0] as string;
    expect(copied.startsWith(`${CONTENT}⁶⁸ — CCC 2267`)).toBe(true);
    const notes = copied.indexOf("Notes:\n68. Francis, Address.");
    expect(notes).toBeGreaterThan(0);
    expect(copied.endsWith(CREDIT)).toBe(true);
  });
});

it("says the copy failed when the browser has no clipboard", async () => {
  const showToast = vi.fn();
  renderCard(BOOKMARK, { showToast });
  const button = screen.getByRole("button", { name: "Copy passage" });
  Object.defineProperty(navigator, "clipboard", { value: undefined, configurable: true, writable: true });
  fireEvent.click(button);
  await waitFor(() => expect(showToast).toHaveBeenCalledWith("Copy failed", "error"));
});

describe("BookmarkCard Summa role", () => {
  function renderSumma(content: string, unit_label: string) {
    renderCard({ ...BOOKMARK, chunk: { content, source: {
      ...BOOKMARK.chunk.source, collection: "summa", document_title: "Summa Theologiae",
      reference: "Summa Theologiae I, q. 2, a. 3", unit_label,
    } } });
  }

  it("names an objection above its text and in the copied citation", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    renderSumma("It would seem that God does not exist.", "Objection 1");

    expect(screen.getByText("Objection 1").className).toContain("text-brand-muted");
    await userEvent.click(screen.getByRole("button", { name: "Copy passage" }));
    expect(writeText.mock.calls[0][0]).toContain("Summa Theologiae I, q. 2, a. 3, Objection 1");
  });

  it("adds no caption to an answer that opens with its own name", () => {
    renderSumma("I answer that, the existence of God can be proved.", "I answer that");
    expect(screen.queryByText("I answer that")).toBeNull();
  });
});

describe("BookmarkCard corpus cleanup fields (2.4b)", () => {
  const source = {
    collection: "church-fathers",
    document_title: "Hortatory Address to the Greeks",
    author: "Pseudo-Justin",
    reference: "Justin Martyr — Hortatory Address to the Greeks, Chapter I",
    document_id: "11111111-1111-4111-8111-111111111111",
    anchor: "hortatory/1",
    chapter_key: "hortatory/1",
  };
  function renderBookmark(overrides: Record<string, unknown>, chunk: Record<string, unknown> = {}) {
    renderCard({
      id: "bookmark-1", chunk_id: "chunk-1", note: "My thoughts on this.", created_at: "2026-08-08T00:00:00Z",
      chunk: { content: "Wherefore, O Greeks…", source, ...chunk },
      ...overrides,
    });
  }

  it("shows the translation, notes and the credit under the text, the credit last", () => {
    renderBookmark({}, {
      source: { ...source, facts: { translation: "Translated by Marcus Dods", attribution_note: "Not by Justin Martyr.", source_credit: "Sourced via CCEL.org" } },
    });
    const lines = [...screen.getByTestId("passage-facts").querySelectorAll("p")].map((p) => p.textContent);
    expect(lines).toEqual(["Translated by Marcus Dods", "Not by Justin Martyr.", "Sourced via CCEL.org"]);
  });

  it("shows the 4.4 card in place of today's lines when the API sends one", () => {
    renderBookmark({}, {
      source: {
        ...source,
        facts: { translation: "Ante-Nicene Fathers (1885-1896)", source_credit: "Sourced via CCEL.org" },
        card: {
          cautions: [{ kind: "authorship", text: "Riedweg (1994) proposes Marcellus of Ancyra as the author." }],
          record: ["Ante-Nicene Fathers (1885–1896)"], notice: null,
        },
      },
    });
    expect(screen.queryByTestId("passage-facts")).toBeNull();
    expect(screen.getByTestId("card-cautions").textContent)
      .toBe("Read with careAuthorshipRiedweg (1994) proposes Marcellus of Ancyra as the author.");
    expect(screen.getByTestId("card-record").textContent).toBe("Ante-Nicene Fathers (1885–1896)");
    expect(screen.queryByText(/CCEL/)).toBeNull();
  });

  it("shows a removed passage's reason without its text, and keeps the note editable", async () => {
    renderBookmark({
      status: "removed",
      chunk: { content: "", source },
      tombstone: {
        entity: "passage", rule: "G", reason_code: "rule-g-editorial",
        public_reason: "This card was written by an editor of the source, not by the document's author.",
        retired_at: "2026-12-01T00:00:00Z", title: "Hortatory Address to the Greeks", author: "Pseudo-Justin",
      },
    });
    expect(screen.getByText("Removed from TheoCorpus")).toBeTruthy();
    expect(screen.getByText(/written by an editor of the source/)).toBeTruthy();
    expect(screen.queryByText("Wherefore, O Greeks…")).toBeNull();
    expect(screen.queryByRole("button", { name: "Copy passage" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Open passage in context" })).toBeNull();
    expect(screen.getByRole("button", { name: "Remove bookmark" })).toBeTruthy();
    expect(screen.getByText("My thoughts on this.")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Edit" }));
    expect((screen.getByLabelText("Your note") as HTMLTextAreaElement).value).toBe("My thoughts on this.");
  });

  it("names the corrected author, drops the stale one from the reference, and copies it", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    renderBookmark({}, { source: { ...source, facts: { certainty: "pseudonymous", date_display: "3rd century" } } });
    expect(screen.getByText("Pseudo-Justin · 3rd century")).toBeTruthy();
    expect(screen.getByText("pseudonymous")).toBeTruthy();
    expect(screen.getByText("Hortatory Address to the Greeks, Chapter I")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Copy passage" }));
    expect(writeText.mock.calls[0][0]).toContain("Hortatory Address to the Greeks, Chapter I (Pseudo-Justin)");
    expect(writeText.mock.calls[0][0]).not.toContain("Justin Martyr");
  });

  it("names a quoted Father on a Catena bookmark", () => {
    renderBookmark({}, {
      source: { ...source, collection: "medieval", author: "Thomas Aquinas", document_title: "Catena Aurea", reference: "Catena Aurea, Matthew 5", passage_author: "Chrysostom" },
    });
    expect(screen.getByText("Chrysostom, quoted in Thomas Aquinas's Catena Aurea")).toBeTruthy();
  });

  it("shows no attribution line and today's reference without facts", () => {
    renderBookmark({});
    expect(screen.getByText("Justin Martyr — Hortatory Address to the Greeks, Chapter I")).toBeTruthy();
    expect(screen.queryByText(/Pseudo-Justin/)).toBeNull();
  });

  it("marks a moved passage", () => {
    renderBookmark({ status: "moved", redirect: { kind: "renumbered", document_id: source.document_id, chunk_id: "new" } });
    expect(screen.getByText("This passage was renumbered in a corpus update.")).toBeTruthy();
    expect(screen.getByText("Wherefore, O Greeks…")).toBeTruthy();
  });
});

describe("BookmarkCard rejected voice (corpus cleanup 2.4d)", () => {
  const LABEL = "Caecilius, pagan objection; answered by Octavius";
  const TEXT = "All things in human affairs are doubtful, uncertain and unsettled.";

  function renderBookmark(source: Record<string, unknown> = {}) {
    return renderCard({
      id: "bookmark-voice",
      chunk_id: "chunk-voice",
      note: null,
      created_at: "2026-11-12T00:00:00Z",
      chunk: {
        content: TEXT,
        source: {
          collection: "church-fathers",
          document_title: "The Octavius",
          author: "Minucius Felix",
          reference: "The Octavius, Chapter V",
          document_id: "11111111-1111-4111-8111-111111111111",
          anchor: "octavius/5",
          chapter_key: "octavius-5",
          unit_label: LABEL,
          voice: "rejected",
          ...source,
        },
      },
    });
  }

  it("sets the text off as a quotation under a caption naming whose it is", () => {
    renderBookmark();
    const caption = screen.getByText(LABEL).closest("p")!;
    expect(caption.textContent).toBe(`${LABEL} · a position the document rejects`);
    expect(caption.className).toContain("text-brand-muted");
    const quoted = screen.getByText(TEXT).closest("[data-voice='rejected']")!;
    expect(quoted.className).toContain("italic");
    expect(caption.compareDocumentPosition(quoted) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("adds the label to the copied citation in brackets", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    renderBookmark();
    await userEvent.click(screen.getByRole("button", { name: "Copy passage" }));
    expect(writeText.mock.calls[0][0]).toBe(
      `${TEXT} — The Octavius, Chapter V [${LABEL}] (Church Fathers)`,
    );
  });

  it("copies a condemned writer's document with the caption's words (Carter, 10 Dec 2026)", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    renderBookmark({ voice: "condemned", unit_label: "Letter of Arius to Eusebius of Nicomedia",
                     author: "Socrates Scholasticus", document_title: "The Ecclesiastical History of Socrates Scholasticus",
                     reference: "Book I, Chapter VI" });
    expect(screen.getByText("Letter of Arius to Eusebius of Nicomedia").closest("p")!.textContent).toBe(
      "Letter of Arius to Eusebius of Nicomedia · by a writer the Church condemned; recorded by Socrates Scholasticus");
    await userEvent.click(screen.getByRole("button", { name: "Copy passage" }));
    expect(writeText.mock.calls[0][0]).toBe(
      `${TEXT} — Book I, Chapter VI [Letter of Arius to Eusebius of Nicomedia · by a writer the Church `
      + "condemned; recorded by Socrates Scholasticus] (Church Fathers)",
    );
  });

  it("adds no caption or quotation to a passage without a voice", () => {
    const { container } = renderBookmark({ voice: undefined });
    expect(screen.getByText(TEXT)).toBeTruthy();
    expect(screen.queryByText(LABEL)).toBeNull();
    expect(container.querySelector("[data-voice]")).toBeNull();
  });

});

describe("BookmarkCard text labels (corpus cleanup 2.4f)", () => {
  const LATIN = "https://www.vatican.va/content/francesco/la/motu_proprio/documents/papa-francesco-motu-proprio_20150815_de-concordia-inter-codices.html";

  function renderBookmark(source: Record<string, unknown>) {
    return renderCard({
      id: "bookmark-labels",
      chunk_id: "chunk-labels",
      note: null,
      created_at: "2026-11-12T00:00:00Z",
      chunk: {
        content: "Only those marriages are valid…",
        source: {
          collection: "canon-law",
          document_title: "Code of Canon Law",
          author: null,
          reference: "Can. 1108",
          document_id: "11111111-1111-4111-8111-111111111111",
          anchor: "can/1108",
          chapter_key: "book-4",
          facts: { source_credit: "© Libreria Editrice Vaticana" },
          ...source,
        },
      },
    });
  }

  it("shows the unofficial-English line, Latin linked, before the credit", () => {
    renderBookmark({ text_status: "unofficial_english", official_latin_url: LATIN });
    const lines = [...screen.getByTestId("passage-facts").querySelectorAll("p")].map((p) => p.textContent);
    expect(lines[0]).toMatch(/^Unofficial English translation \(L’Osservatore Romano\)\. The Latin text is official/);
    expect(lines.at(-1)).toBe("© Libreria Editrice Vaticana");
    expect(screen.getByRole("link", { name: /The Latin text is official/ }).getAttribute("href")).toBe(LATIN);
  });

  it("shows the scanned-edition label", () => {
    renderBookmark({ text_source: "ocr" });
    expect(screen.getByTestId("text-label").textContent).toBe("Text from a scanned edition");
  });

  it("shows no label for an unknown value", () => {
    renderBookmark({ text_source: "typed", text_status: "official" });
    expect(screen.queryByTestId("text-label")).toBeNull();
  });
});
