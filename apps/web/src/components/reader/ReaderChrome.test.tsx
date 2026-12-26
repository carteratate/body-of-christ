// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ReaderChrome } from "./ReaderChrome";
import { navigations } from "@/test/next-link-mock";

const openMobileNavigation = vi.hoisted(() => vi.fn());

vi.mock("next/link", () => import("@/test/next-link-mock"));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), prefetch: vi.fn() }) }));

vi.mock("@/components/layout/AppShell", () => ({
  useAppContext: () => ({ mobileNavigationOpen: false, openMobileNavigation }),
}));

afterEach(() => {
  cleanup();
  navigations.length = 0;
});

type Props = React.ComponentProps<typeof ReaderChrome>;

function readerDocument(overrides: Partial<Props["document"]> = {}): Props["document"] {
  return { id: "doc-1", title: "Catechism of the Catholic Church", author: null, collection: "catechism", year: null, metadata: {}, chunk_count: 1, ...overrides };
}

function props(overrides: Partial<Props> = {}): Props {
  return {
    document: readerDocument(),
    toc: [],
    currentChapterKey: null,
    backLabel: "Back to Library",
    onBack: vi.fn(),
    onBrowseSections: vi.fn(),
    onJump: vi.fn(),
    fontSize: "medium",
    spacing: "comfortable",
    onFontSizeChange: vi.fn(),
    onSpacingChange: vi.fn(),
    onReportContent: vi.fn(),
    reportHref: "/feedback",
    ...overrides,
  };
}

describe("ReaderChrome", () => {
  it("keeps the TheoCorpus brand beside the mobile app-menu trigger", () => {
    render(<ReaderChrome {...props({
      toc: [{ chapter_key: "chapter-1", chapter_label: "Chapter 1" }],
      currentChapterKey: "chapter-1",
    })} />);

    const menu = screen.getByRole("button", { name: "Open app navigation" });
    expect(menu.nextElementSibling?.textContent?.trim()).toBe("TheoCorpus");
    expect(menu.getAttribute("aria-controls")).toBe("mobile-nav-drawer");
    expect(menu.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(menu);
    expect(openMobileNavigation).toHaveBeenCalledWith("reader-app-nav-trigger");
  });

  it("names the overview action for the document", () => {
    const onBrowseSections = vi.fn();
    render(<ReaderChrome {...props({
      document: readerDocument({ title: "Catechism" }),
      toc: [{ chapter_key: "chapter-1", chapter_label: "Chapter 1" }],
      currentChapterKey: "chapter-1",
      onBrowseSections,
    })} />);

    fireEvent.click(screen.getByRole("button", { name: "Back to Catechism" }));
    expect(onBrowseSections).toHaveBeenCalledOnce();
    expect(screen.queryByText("Contents")).toBeNull();
  });

  it("names the overview action for the document in every collection, cutting a long title to fit", () => {
    for (const [collection, title] of [
      ["bible", "Genesis"],
      ["summa", "Summa Theologiae"],
      ["church-law", "Code of Canon Law"],
      ["vatican-ii", "Pastoral Constitution on the Church in the Modern World (Gaudium et Spes)"],
    ]) {
      render(<ReaderChrome {...props({ document: readerDocument({ title, collection }), backLabel: "Back to Search" })} />);
      const overview = screen.getByRole("button", { name: `Back to ${title}` });
      expect(overview.textContent).toBe(`Back to ${title}`);
      expect(overview.querySelector("span")?.className).toContain("truncate");
      expect(screen.queryByText(/^Browse /)).toBeNull();
      cleanup();
    }
  });

  it("orders the reading title before the explicit back and browse controls", () => {
    render(<ReaderChrome {...props({
      toc: [{ chapter_key: "chapter-1", chapter_label: "CCC §§100–199" }],
      currentChapterKey: "chapter-1",
    })} />);

    const back = screen.getByRole("button", { name: "Back to Library" });
    const browse = screen.getByRole("button", { name: "Back to Catechism of the Catholic Church" });
    const title = screen.getByText("Catechism of the Catholic Church");
    expect(title.compareDocumentPosition(back) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(back.compareDocumentPosition(browse) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(document.querySelector('[aria-label="Reading settings"]')).not.toBeNull();
    expect(screen.getByText("CCC §§100–199 · 1 of 1")).toBeTruthy();
  });

  it("navigates by the chapter's own neighbours until the contents arrive", () => {
    const onJump = vi.fn();
    render(<ReaderChrome {...props({
      document: readerDocument({ title: "Summa", collection: "summa" }),
      tocStatus: "loading",
      currentChapter: { chapter_label: "Question 2 — Article 1", prev_chapter_key: "q1-a3", next_chapter_key: "q2-a2" },
      currentChapterKey: "q2-a1",
      onJump,
    })} />);

    expect(screen.getByText("Question 2 — Article 1")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(onJump.mock.calls).toEqual([["q1-a3"], ["q2-a2"]]);
  });

  it("offers a retry when the contents fail to load", () => {
    const onRetryToc = vi.fn();
    render(<ReaderChrome {...props({
      document: readerDocument({ title: "Summa", collection: "summa" }),
      tocStatus: "error",
      onRetryToc,
      currentChapter: { chapter_label: "Question 2 — Article 1", prev_chapter_key: null, next_chapter_key: null },
      currentChapterKey: "q2-a1",
    })} />);

    const retry = screen.getByRole("button", { name: "Contents didn't load. Retry" });
    expect(retry.closest("p")).toBeNull();
    fireEvent.click(retry);
    expect(onRetryToc).toHaveBeenCalledOnce();
  });

  it("falls back to the chapter's neighbours when the contents do not list it", () => {
    const onJump = vi.fn();
    render(<ReaderChrome {...props({
      document: readerDocument({ title: "Summa", collection: "summa" }),
      toc: [{ chapter_key: "renamed", chapter_label: "Renamed" }],
      tocStatus: "ready",
      currentChapter: { chapter_label: "Question 2 — Article 1", prev_chapter_key: null, next_chapter_key: "q2-a2" },
      currentChapterKey: "q2-a1",
      onJump,
    })} />);

    expect(screen.getByText("Question 2 — Article 1")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(onJump).toHaveBeenCalledWith("q2-a2");
  });

  it("reports a content issue through a link that saves the report context first", () => {
    const onReportContent = vi.fn();
    render(<ReaderChrome {...props({
      backLabel: "Back to Search",
      onReportContent,
      reportHref: "/guest/feedback",
    })} />);
    const report = screen.getByRole("link", { name: "Report a content issue" });
    expect(report.getAttribute("href")).toBe("/guest/feedback");
    fireEvent.click(report);
    expect(onReportContent).toHaveBeenCalledTimes(1);
    expect(navigations).toEqual(["/guest/feedback"]);
  });

  it("marks Back busy while its navigation is pending", () => {
    const chrome = props();
    const { rerender } = render(<ReaderChrome {...chrome} />);
    const back = screen.getByRole("button", { name: "Back to Library" });
    expect(back.getAttribute("aria-busy")).toBeNull();
    expect(back.querySelector(".nav-pending")?.getAttribute("data-pending")).toBeNull();
    rerender(<ReaderChrome {...chrome} backPending />);
    expect(back.getAttribute("aria-busy")).toBe("true");
    expect(back.querySelector(".nav-pending")?.getAttribute("data-pending")).toBe("true");
  });
});

