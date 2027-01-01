// @vitest-environment jsdom

import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SourcesPage } from "./SourcesPage";
import { navigations } from "@/test/next-link-mock";
import { hasReaderReturnMarker } from "@/lib/readerNavigation";
import type { SourceDocument } from "@/lib/api";
import { peekGuestSessionTag } from "@/lib/trial";

const state = vi.hoisted(() => ({
  token: "user-a",
  listReadingProgress: vi.fn(),
  getToc: vi.fn(),
  sources: [] as SourceDocument[],
  guestGate: null as null | { requestSignup: ReturnType<typeof vi.fn> },
}));

vi.mock("next/link", () => import("@/test/next-link-mock"));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), prefetch: vi.fn() }) }));
vi.mock("@/components/layout/AppContext", () => ({
  useAppContext: () => ({
    token: state.token,
    sources: state.sources,
    sourcesLoading: false,
    sourcesReady: true,
    sourcesError: false,
    reloadSources: vi.fn(),
  }),
}));
vi.mock("@/components/layout/guestGate", () => ({ useGuestGate: () => state.guestGate }));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  listReadingProgress: state.listReadingProgress,
  getToc: state.getToc,
}));

beforeEach(() => {
  state.token = "user-a";
  state.listReadingProgress.mockReset();
  state.sources = [];
  state.guestGate = null;
});

afterEach(() => {
  cleanup();
  navigations.length = 0;
  sessionStorage.clear();
  localStorage.clear();
});

describe("SourcesPage Continue Reading", () => {
  it("clears a prior user's error after the new user's request succeeds", async () => {
    state.listReadingProgress.mockImplementation(async (token: string) => {
      if (token === "user-a") throw new Error("offline");
      return Array.from({ length: 5 }, (_, index) => ({
        document_id: `doc-b-${index}`,
        chapter_key: `chapter-b-${index}`,
        chapter_label: `Chapter B ${index}`,
        anchor: null,
        updated_at: `2026-08-0${index + 1}T12:00:00Z`,
        collection: "bible",
        document_title: `User B document ${index}`,
        author: null,
      }));
    });

    const view = render(<SourcesPage />);
    await screen.findByText("Your recent reading places couldn't be loaded.");

    state.token = "user-b";
    view.rerender(<SourcesPage />);

    await screen.findByText("User B document 0");
    expect(screen.getAllByRole("link", { name: /User B document/ })).toHaveLength(2);
    expect(screen.queryByText("User B document 2")).toBeNull();
    expect(screen.queryByText("Your recent reading places couldn't be loaded.")).toBeNull();
    await waitFor(() => expect(state.listReadingProgress).toHaveBeenCalledWith("user-b", 6, expect.any(AbortSignal)));
  });
});

describe("SourcesPage Continue Reading, show more", () => {
  function places(count: number) {
    return Array.from({ length: count }, (_, index) => ({
      document_id: `doc-${index}`,
      chapter_key: `chapter-${index}`,
      chapter_label: `Chapter ${index}`,
      anchor: null,
      // Most recent first, as the API orders them.
      updated_at: `2026-08-0${9 - index}T12:00:00Z`,
      collection: "bible",
      document_title: `Place ${index}`,
      author: null,
    }));
  }
  const shownPlaces = () => screen.queryAllByRole("link", { name: /Place \d/ }).map((a) => a.textContent?.match(/Place \d/)?.[0]);

  it("shows the 2 most recent places at first, expands to the rest, and collapses again", async () => {
    state.listReadingProgress.mockResolvedValue(places(6));
    render(<SourcesPage />);

    await screen.findByText("Place 0");
    expect(state.listReadingProgress).toHaveBeenCalledWith("user-a", 6, expect.any(AbortSignal));
    expect(shownPlaces()).toEqual(["Place 0", "Place 1"]);
    const toggle = screen.getByRole("button", { name: "Show more" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    const list = document.getElementById(toggle.getAttribute("aria-controls")!);
    expect(list?.contains(screen.getByRole("link", { name: /Place 0/ }))).toBe(true);

    fireEvent.click(toggle);
    expect(shownPlaces()).toEqual(["Place 0", "Place 1", "Place 2", "Place 3", "Place 4", "Place 5"]);
    expect(toggle.textContent).toBe("Show less");
    expect(toggle.getAttribute("aria-expanded")).toBe("true");

    fireEvent.click(toggle);
    expect(shownPlaces()).toEqual(["Place 0", "Place 1"]);
    expect(toggle.textContent).toBe("Show more");
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
  });

  it.each([1, 2])("shows no button with %i place(s)", async (count) => {
    state.listReadingProgress.mockResolvedValue(places(count));
    render(<SourcesPage />);

    await screen.findByText("Place 0");
    expect(shownPlaces()).toHaveLength(count);
    expect(screen.queryByRole("button", { name: /Show (more|less)/ })).toBeNull();
  });
});

describe("SourcesPage reader links", () => {
  it("links rows and Continue Reading to the reader with one stable return key", async () => {
    state.sources = [
      { id: "doc-1", title: "Summa Theologiae", author: "Thomas Aquinas", year: 1274, collection: "summa", translation: null, chunk_count: 10, metadata: {} },
    ] as unknown as SourceDocument[];
    state.listReadingProgress.mockResolvedValue([{
      document_id: "doc-2", chapter_key: "chapter-9", chapter_label: "Chapter 9", anchor: null,
      updated_at: "2026-08-01T12:00:00Z", collection: "catechism", document_title: "Catechism", author: null,
    }]);
    render(<SourcesPage />);

    const resume = await screen.findByRole("link", { name: /Catechism/ });
    const row = screen.getByRole("link", { name: /Summa Theologiae/ });
    const key = new URL((row as HTMLAnchorElement).href).searchParams.get("returnKey");
    expect(key).toMatch(/^[0-9a-f-]{36}$/);
    expect(row.getAttribute("href")).toBe(`/reader/doc-1?from=library&returnKey=${key}`);
    expect(resume.getAttribute("href")).toBe(`/reader/doc-2?from=library&returnKey=${key}&chapter=chapter-9`);
    // Rows prefetch on intent, never on sight.
    expect(row.dataset.prefetch).toBe("false");
    expect(resume.dataset.prefetch).toBe("false");

    resume.click();
    expect(navigations).toEqual([`/reader/doc-2?from=library&returnKey=${key}&chapter=chapter-9`]);
    expect(hasReaderReturnMarker(key, "library")).toBe(true);
  });
});


describe("SourcesPage excerpt-only documents (issue #265)", () => {
  it("lists them, linking to the source instead of the reader", async () => {
    state.sources = [
      { id: "doc-1", title: "Libertas", author: "Pope Leo XIII", year: 1888, collection: "papal", translation: null, chunk_count: 40, metadata: {},
        reader_access: "excerpt", source_url: "https://www.papalencyclicals.net/leo13/l13liber.htm" },
      { id: "doc-2", title: "Rerum Novarum", author: "Pope Leo XIII", year: 1891, collection: "papal", translation: null, chunk_count: 50, metadata: {},
        reader_access: "full" },
    ] as unknown as SourceDocument[];
    state.listReadingProgress.mockResolvedValue([]);
    render(<SourcesPage />);

    const blocked = await screen.findByRole("link", { name: /Libertas/ });
    expect(blocked.getAttribute("href")).toBe("https://www.papalencyclicals.net/leo13/l13liber.htm");
    expect(blocked.getAttribute("target")).toBe("_blank");
    expect(screen.getByRole("link", { name: /Rerum Novarum/ }).getAttribute("href")).toMatch(/^\/reader\/doc-2\?/);
  });
});

describe("SourcesPage excerpt-only overview notes (4.4)", () => {
  it("shows an excerpt-only document's own notes on its row, and no full document's", async () => {
    state.sources = [
      { id: "code", title: "Code of Canon Law", author: null, year: 1983, collection: "church-law", translation: null, chunk_count: 1793, metadata: {},
        reader_access: "excerpt", source_url: "https://www.vatican.va/cic_index_en.html",
        overview_notes: [{ kind: "incomplete", text: "Six canons are not shown: their current text has no English translation." }] },
      { id: "doc-2", title: "Rerum Novarum", author: "Pope Leo XIII", year: 1891, collection: "papal", translation: null, chunk_count: 50, metadata: {},
        reader_access: "full", overview_notes: [{ kind: null, text: "A full document's note." }] },
    ] as unknown as SourceDocument[];
    state.listReadingProgress.mockResolvedValue([]);
    render(<SourcesPage />);

    const code = await screen.findByRole("link", { name: /Code of Canon Law/ });
    expect(code.textContent).toContain("Incomplete");
    expect(code.textContent).toContain("Six canons are not shown");
    expect(screen.queryByText("A full document's note.")).toBeNull();
  });
});

describe("SourcesPage Collection drop-down (issue #392)", () => {
  const VAT2 = ["Sacrosanctum Concilium", "Inter Mirifica", "Lumen Gentium"];
  function doc(id: string, collection: string, title: string, extra: Partial<SourceDocument> = {}) {
    return { id, title, author: null, year: null, collection, translation: null, chunk_count: 10, metadata: {}, ...extra } as unknown as SourceDocument;
  }
  const SOURCES = [
    doc("nicaea", "councils", "Council of Nicaea", { year: 325, metadata: { council_number: 1 } }),
    doc("trent", "councils", "Council of Trent", { year: 1545, metadata: { council_number: 19 } }),
    ...VAT2.map((title, i) => doc(`v2-${i}`, "councils", title, { year: 1963 + i, metadata: { council: "Second Vatican Council" } })),
    doc("gen", "bible", "Genesis", { translation: "DRA" }),
    doc("exo", "bible", "Exodus", { translation: "DRA" }),
    doc("summa", "summa", "Summa Theologiae", { author: "Thomas Aquinas", year: 1274 }),
    doc("rn", "papal", "Rerum Novarum", { author: "Pope Leo XIII", year: 1891 }),
  ];

  beforeEach(() => {
    state.sources = SOURCES;
    state.listReadingProgress.mockResolvedValue([]);
  });

  async function choose(collection: string) {
    render(<SourcesPage />);
    const select = await screen.findByRole("combobox");
    fireEvent.change(select, { target: { value: collection } });
  }

  it("shows the Councils section with Vatican II as one collapsed row", async () => {
    await choose("councils");

    expect(screen.getByText("3 councils · 50 passages")).toBeTruthy();
    const vat2 = screen.getByRole("button", { name: /Second Vatican Council/ });
    expect(vat2.textContent).toContain("1963–1965 · 3 documents");
    for (const title of VAT2) expect(screen.queryByText(title)).toBeNull();
    // Councils in date order, with Vatican II in its place among them.
    const rows = screen.getAllByRole("listitem").map((li) => li.textContent ?? "");
    expect(rows.map((t) => t.split(/#|\d{4}/)[0].trim().replace(/[▸▾].*/, "").trim()))
      .toEqual(["Council of Nicaea", "Council of Trent", "Second Vatican Council"]);
    expect(screen.queryByText("Genesis")).toBeNull();
    expect(screen.queryByText("Summa Theologiae")).toBeNull();
    expect(screen.queryByText("Continue Reading")).toBeNull();

    fireEvent.click(vat2);
    for (const title of VAT2) expect(screen.getByRole("link", { name: title })).toBeTruthy();
  });

  it("shows the Bible section with its book grid", async () => {
    await choose("bible");

    expect(screen.getByText("1 translation · 20 passages")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /2 books · DRA/ }));
    expect(screen.getAllByRole("link").map((a) => a.textContent)).toEqual(["Genesis", "Exodus"]);
    expect(screen.queryByText("Council of Nicaea")).toBeNull();
  });

  it("lists two Bibles, World English first, and names each book's own in a search", async () => {
    state.sources = [
      ...SOURCES, doc("w-gen", "bible", "Genesis", { translation: "WEB-C" }), doc("w-exo", "bible", "Exodus", { translation: "WEB-C" }),
    ];
    await choose("bible");
    expect(screen.getByText("2 translations · 40 passages")).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /2 books/ }).map((b) => b.textContent)).toEqual([
      expect.stringContaining("World English Bible, Catholic Edition"),
      expect.stringContaining("Douay-Rheims Bible (Challoner revision)")]);
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Genesis 1" } });
    const rows = await screen.findAllByRole("link", { name: /Genesis/ });
    expect(rows.map((a) => a.textContent)).toEqual([
      expect.stringContaining("World English Bible"), expect.stringContaining("Douay-Rheims")]);
  });

  it("shows a generic collection's section with its bubble and counts, and nothing else", async () => {
    await choose("papal");

    expect(screen.getByText("1 document · 10 passages")).toBeTruthy();
    expect(screen.getByRole("link", { name: /Rerum Novarum/ })).toBeTruthy();
    expect(screen.getAllByRole("link")).toHaveLength(1);
  });

  it("lists a collection's documents in the API's order", async () => {
    state.sources = [
      doc("code", "church-law", "Code of Canon Law", { year: 1983 }),
      doc("us", "papal", "Unam Sanctam", { author: "Pope Boniface VIII", year: 1302 }),
      doc("rn", "papal", "Rerum Novarum", { author: "Pope Leo XIII", year: 1891 }),
      doc("ls", "papal", "Laudato Si'", { author: "Pope Francis", year: 2015 }),
      doc("ag", "papal", "Amoris Laetitia", { author: "Pope Francis", year: 2016 }),
    ];
    render(<SourcesPage />);
    const section = (await screen.findByText("4 documents · 40 passages")).closest("section")!;
    expect([...section.querySelectorAll("a")].map((a) => a.textContent?.match(/Unam Sanctam|Rerum Novarum|Laudato Si'|Amoris Laetitia/)?.[0]))
      .toEqual(["Unam Sanctam", "Rerum Novarum", "Laudato Si'", "Amoris Laetitia"]);
  });

  it("renders the same section as the full page, and returns to it on All collections", async () => {
    render(<SourcesPage />);
    const select = await screen.findByRole("combobox");
    const fullCouncils = screen.getByText("3 councils · 50 passages").closest("section")!.outerHTML;

    fireEvent.change(select, { target: { value: "councils" } });
    expect(screen.getByText("3 councils · 50 passages").closest("section")!.outerHTML).toBe(fullCouncils);

    fireEvent.change(select, { target: { value: "all" } });
    expect(screen.getByText("1 translation · 20 passages")).toBeTruthy();
    expect(screen.getByText("Summa Theologiae")).toBeTruthy();
  });

  it("keeps the text search's flat list, limited to the chosen collection", async () => {
    // "Vatican II" reads the council field; the chosen collection still limits the list.
    await choose("councils");
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "vatican ii" } });

    expect(screen.getByText("3 documents")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Second Vatican Council/ })).toBeNull();
    expect(screen.queryByText(/councils ·/)).toBeNull();
    expect(screen.getAllByRole("link").map((a) => a.textContent?.split(/\d/)[0].trim()))
      .toEqual(VAT2);

    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "rerum novarum" } });
    expect(screen.getByText(/No documents match .rerum novarum. in Councils\./)).toBeTruthy();
  });

  it("ranks the best match first and forgives spelling", async () => {
    render(<SourcesPage />);
    const search = await screen.findByRole("searchbox");
    fireEvent.change(search, { target: { value: "aquinas summa" } });
    expect(screen.getAllByRole("link").map((a) => a.textContent)).toEqual([expect.stringContaining("Summa Theologiae")]);
    fireEvent.change(search, { target: { value: "luman gentium" } });
    expect(screen.getAllByRole("link").map((a) => a.textContent?.split(/\d/)[0].trim())).toEqual(["Lumen Gentium"]);
  });

  it("clears the search with its button or Escape", async () => {
    render(<SourcesPage />);
    const search = await screen.findByRole("searchbox");
    expect(screen.queryByRole("button", { name: "Clear search" })).toBeNull();
    fireEvent.change(search, { target: { value: "trent" } });
    fireEvent.click(screen.getByRole("button", { name: "Clear search" }));
    expect((search as HTMLInputElement).value).toBe("");
    expect(document.activeElement).toBe(search);
    fireEvent.change(search, { target: { value: "trent" } });
    fireEvent.keyDown(search, { key: "Escape" });
    expect((search as HTMLInputElement).value).toBe("");
  });

  it("keeps the search and collection for the tab, as on returning from a document", async () => {
    const first = render(<SourcesPage />);
    fireEvent.change(await screen.findByRole("combobox"), { target: { value: "councils" } });
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "trent" } });
    first.unmount();

    render(<SourcesPage />);
    expect(((await screen.findByRole("searchbox")) as HTMLInputElement).value).toBe("trent");
    expect((screen.getByRole("combobox") as HTMLSelectElement).value).toBe("councils");
    expect(screen.getAllByRole("link").map((a) => a.textContent?.split(/\d/)[0].trim())).toEqual(["Council of Trent"]);
  });
});

describe("SourcesPage held texts (corpus cleanup 4.3)", () => {
  it("says how many texts each row's document has read online, and still opens the reader", async () => {
    state.sources = [
      { id: "constance", title: "Council of Constance", author: null, year: 1414, collection: "councils", translation: null,
        chunk_count: 13, metadata: { council_number: 16 }, held_count: 17 },
      { id: "trent", title: "Council of Trent", author: null, year: 1545, collection: "councils", translation: null,
        chunk_count: 400, metadata: { council_number: 19 } },
      { id: "levate", title: "Levate", author: "Pope Pius IX", year: 1867, collection: "papal", translation: "Unofficial",
        chunk_count: 2, metadata: {}, held_count: 1 },
      { id: "rn", title: "Rerum Novarum", author: "Pope Leo XIII", year: 1891, collection: "papal", translation: null,
        chunk_count: 50, metadata: {}, held_count: 0 },
    ] as unknown as SourceDocument[];
    state.listReadingProgress.mockResolvedValue([]);
    render(<SourcesPage />);

    const constance = await screen.findByRole("link", { name: /Council of Constance/ });
    expect(constance.textContent).toContain("#16 · 1414· 17 texts read online");
    expect(constance.textContent).toContain("13 passages");
    expect(constance.getAttribute("href")).toMatch(/^\/reader\/constance\?/);
    const levate = screen.getByRole("link", { name: /Levate/ });
    expect(levate.textContent).toContain("· Unofficial· 1 text read online");
    expect(levate.getAttribute("href")).toMatch(/^\/reader\/levate\?/);
    expect(screen.getAllByTestId("held-count")).toHaveLength(2);
  });
});


describe("SourcesPage for a guest (pre-outreach sprint, workstream 2)", () => {
  const library = [
    { id: "doc-found", title: "Rerum Novarum", author: "Pope Leo XIII", year: 1891, collection: "papal", translation: null, chunk_count: 50, metadata: {}, reader_access: "full" },
    { id: "doc-other", title: "Quadragesimo Anno", author: "Pope Pius XI", year: 1931, collection: "papal", translation: null, chunk_count: 60, metadata: {}, reader_access: "full" },
    { id: "doc-excerpt", title: "Libertas", author: "Pope Leo XIII", year: 1888, collection: "papal", translation: null, chunk_count: 40, metadata: {},
      reader_access: "excerpt", source_url: "https://www.vatican.va/libertas.html" },
  ] as unknown as SourceDocument[];

  beforeEach(() => localStorage.setItem("tc_guest_session", "guest-session-token-with-at-least-32-chars"));

  function saveGuestResults(documentIds: string[]) {
    sessionStorage.setItem("theocorpus-guest-current-results", JSON.stringify({
      session: peekGuestSessionTag(), key: "current", startedAt: Date.now(), savedAt: Date.now(), query: "just wage", searchId: null, collections: ["papal"], translation: "vatican",
      quota: 3, visibleCollections: ["papal"], outcome: "success", collectionOutcomes: {},
      passages: documentIds.map((id, i) => ({ chunk_id: `c${i}`, content: "", score: 1, source: { collection: "papal", document_id: id, document_title: "", author: null } })),
    }));
  }

  it("opens the documents the guest's search found in the guest reader, and asks to sign up for the rest", async () => {
    state.token = null as unknown as string;
    state.sources = library;
    state.guestGate = { requestSignup: vi.fn() };
    saveGuestResults(["doc-found"]);
    render(<SourcesPage isGuest />);

    const found = await screen.findByRole("link", { name: /Rerum Novarum/ });
    expect(found.getAttribute("href")).toMatch(/^\/reader\/guest\/doc-found\?from=library&/);

    const other = screen.getByRole("button", { name: /Quadragesimo Anno/ });
    fireEvent.click(other);
    expect(state.guestGate.requestSignup).toHaveBeenCalledWith("library");

    // An excerpt-only document still links to its source, for anyone.
    expect(screen.getByRole("link", { name: /Libertas/ }).getAttribute("href")).toBe("https://www.vatican.va/libertas.html");
  });

  it("never opens on the signed-in Library's saved search", async () => {
    sessionStorage.setItem("theocorpus-library-search", JSON.stringify({ query: "augustine", collection: "all" }));
    state.token = null as unknown as string;
    state.sources = library;
    state.guestGate = { requestSignup: vi.fn() };
    render(<SourcesPage isGuest />);

    await screen.findByRole("button", { name: /Rerum Novarum/ });
    expect((screen.getByRole("searchbox") as HTMLInputElement).value).toBe("");
    sessionStorage.clear();
  });

  it("opens the documents of every guest search kept in this browser, and of one completed in another tab", async () => {
    state.token = null as unknown as string;
    state.sources = library;
    state.guestGate = { requestSignup: vi.fn() };
    saveGuestResults(["doc-found"]);
    const kept = (key: string, documentId: string) => JSON.stringify({
      session: peekGuestSessionTag(), key, startedAt: Date.now() - 60_000, savedAt: Date.now() - 60_000,
      query: key, searchId: null, collections: ["papal"], translation: "vatican",
      quota: 3, visibleCollections: ["papal"], outcome: "success", collectionOutcomes: {},
      passages: [{ chunk_id: `c-${key}`, content: "", score: 1, source: { collection: "papal", document_id: documentId, document_title: "", author: null } }],
    });
    localStorage.setItem("theocorpus-guest-search:earlier", kept("earlier", "doc-other"));
    render(<SourcesPage isGuest />);
    expect((await screen.findByRole("link", { name: /Rerum Novarum/ })).getAttribute("href"))
      .toMatch(/^\/reader\/guest\/doc-found\?/);
    expect(screen.getByRole("link", { name: /Quadragesimo Anno/ }).getAttribute("href"))
      .toMatch(/^\/reader\/guest\/doc-other\?/);

    // Another tab completes a search: its storage event unlocks that search's documents.
    const other = { ...library[1], id: "doc-third", title: "Mater et Magistra" } as SourceDocument;
    state.sources = [...library, other];
    cleanup();
    render(<SourcesPage isGuest />);
    expect(await screen.findByRole("button", { name: /Mater et Magistra/ })).toBeTruthy();
    localStorage.setItem("theocorpus-guest-search:third", kept("third", "doc-third"));
    act(() => { window.dispatchEvent(new StorageEvent("storage", { key: "theocorpus-guest-search:third" })); });
    expect((await screen.findByRole("link", { name: /Mater et Magistra/ })).getAttribute("href"))
      .toMatch(/^\/reader\/guest\/doc-third\?/);
  });

  it("shows no Continue Reading and asks for no reading places without an account", async () => {
    state.token = null as unknown as string;
    state.sources = library;
    state.guestGate = { requestSignup: vi.fn() };
    render(<SourcesPage isGuest />);

    await screen.findByRole("button", { name: /Rerum Novarum/ });
    expect(screen.queryByText("Continue Reading")).toBeNull();
    expect(state.listReadingProgress).not.toHaveBeenCalled();
  });

  it("opens public-domain full-text documents for a guest; others still ask to sign up", async () => {
    state.token = null as unknown as string;
    state.sources = library.map((d) => (/Rerum Novarum/.test(d.title) ? { ...d, open_to_guests: true } : d));
    state.guestGate = { requestSignup: vi.fn() };
    render(<SourcesPage isGuest />);

    const open = await screen.findByRole("link", { name: /Rerum Novarum/ });
    expect(open.getAttribute("href")).toContain("/reader/guest/");
    // A full-text document not marked open (e.g. not public domain) still asks to sign up.
    fireEvent.click(screen.getByRole("button", { name: /Quadragesimo Anno/ }));
    expect(state.guestGate.requestSignup).toHaveBeenCalledWith("library");
  });
});

describe("SourcesPage rows a phone may skip", () => {
  it("waits for each new set of rows, and each new width, to be drawn", async () => {
    state.listReadingProgress.mockResolvedValue([]);
    state.sources = ["Confessions", "City of God"].map((title, index) => ({
      id: `doc-${index}`, title, author: "Augustine", year: 400, collection: "papal", translation: null, chunk_count: 10, metadata: {},
    })) as unknown as SourceDocument[];
    const { container } = render(<SourcesPage />);
    const rows = () => container.querySelector<HTMLElement>("[data-rows]")!.dataset.rows;
    await waitFor(() => expect(rows()).toBe("settled"));

    fireEvent.change(screen.getByLabelText("Search the Library"), { target: { value: "city" } });
    expect(screen.queryByText("Confessions")).toBeNull();
    expect(rows()).toBe("");
    await waitFor(() => expect(rows()).toBe("settled"));

    act(() => { window.innerWidth += 100; window.dispatchEvent(new Event("resize")); });
    expect(rows()).toBe("");
    await waitFor(() => expect(rows()).toBe("settled"));
  });
});

describe("SourcesPage rows in view", () => {
  it("leaves them out of the rows a phone may skip", async () => {
    state.listReadingProgress.mockResolvedValue([]);
    state.sources = ["Confessions", "City of God"].map((title, index) => ({
      id: `doc-${index}`, title, author: "Augustine", year: 400, collection: "papal", translation: null, chunk_count: 10, metadata: {},
    })) as unknown as SourceDocument[];
    const place = vi.spyOn(HTMLLIElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLLIElement) {
      const top = this.textContent?.includes("Confessions") ? 100 : 5 * window.innerHeight;
      return new DOMRect(0, top, 300, 64);
    });
    try {
      const { container } = render(<SourcesPage />);
      await waitFor(() => expect(container.querySelector("[data-rows=settled]")).not.toBeNull());
      const near = (title: string) => screen.getByText(title).closest("li")!.hasAttribute("data-near");
      expect([near("Confessions"), near("City of God")]).toEqual([true, false]);
    } finally {
      place.mockRestore();
    }
  });
});

describe("SourcesPage opening a book", () => {
  it("asks for its contents at the tap, and leaves a failure to the reader", async () => {
    state.listReadingProgress.mockResolvedValue([]);
    state.getToc.mockRejectedValue(new Error("offline"));
    state.sources = [
      { id: "doc-1", title: "Rerum Novarum", author: "Pope Leo XIII", year: 1891, collection: "papal", translation: null, chunk_count: 50, metadata: {}, reader_access: "full" },
    ] as unknown as SourceDocument[];
    render(<SourcesPage />);
    const row = await screen.findByRole("link", { name: /Rerum Novarum/ });
    expect(state.getToc).not.toHaveBeenCalled();
    fireEvent.click(row);
    expect(state.getToc).toHaveBeenCalledExactlyOnceWith("user-a", "doc-1", expect.any(AbortSignal), undefined, "top");
  });
});
