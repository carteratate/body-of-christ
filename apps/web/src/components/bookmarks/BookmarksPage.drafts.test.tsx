// @vitest-environment jsdom

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { BookmarksPage } from "./BookmarksPage";

const getBookmarks = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push() {}, prefetch() {} }), usePathname: () => "/bookmarks", useSearchParams: () => new URLSearchParams() }));
vi.mock("@/components/layout/AppContext", () => ({ useAppContext: () => ({ token: "t", setBookmarkForChunk: vi.fn() }) }));
vi.mock("@/lib/api", async (original) => ({ ...await original<object>(), getBookmarks }));

const passages = Array.from({ length: 40 }, (_, i) => ({
  id: `b${i}`, chunk_id: `c${i}`, created_at: "2026-08-01T00:00:00Z", note: null,
  chunk: {
    content: i % 4 === 3 ? `mercy ${i}` : `passage ${i}`,
    source: { collection: "bible", document_title: "Genesis", author: null, reference: `Genesis ${i}:1`, document_id: "d", anchor: null, chapter_key: "g" },
  },
}));
const shown = (n: number) => waitFor(() => expect(screen.getAllByLabelText("Copy passage")).toHaveLength(n), { timeout: 8000 });

afterEach(cleanup);

// The list is drawn a few cards at a time; a filter must not take away the card being written on.
it("keeps a note being written when the filter changes", async () => {
  getBookmarks.mockResolvedValue(passages);
  render(<BookmarksPage />);
  const filter = await screen.findByRole("searchbox");
  await shown(40);
  await userEvent.type(filter, "mercy");
  await shown(10);
  await userEvent.click(screen.getAllByText("Add a note")[2]);
  await userEvent.type(screen.getByLabelText("Your note"), "my draft");
  await userEvent.clear(filter);
  await shown(40);
  expect((screen.getByLabelText("Your note") as HTMLTextAreaElement).value).toBe("my draft");
}, 30000);
