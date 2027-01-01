// @vitest-environment jsdom

import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ChunkCard } from "./ChunkCard";
import type { ChunkResult } from "@/lib/api";
import { resetResultCardStyleForTests, setResultCardStyle } from "@/lib/result-card-style";

vi.mock("next/link", () => import("@/test/next-link-mock"));
vi.mock("next/navigation", () => import("@/test/chunk-card-mocks").then((m) => m.navigation));
vi.mock("@/components/layout/AppContext", () => import("@/test/chunk-card-mocks").then((m) => m.appShell));
vi.mock("@/lib/analytics", () => import("@/test/chunk-card-mocks").then((m) => m.analytics));

const RESULT = {
  chunk_id: "00000000-0000-0000-0000-000000000001",
  content: "In the sweat of thy face shalt thou eat bread",
  source: {
    collection: "bible",
    document_title: "Genesis",
    author: null,
    reference: "Genesis 3:19",
    document_id: "00000000-0000-0000-0000-000000000002",
    position: 1,
    anchor: "genesis-3-19",
  },
  reranker_score: 0.72,
  explanation: "Relevant",
} as ChunkResult;

function renderCard() {
  render(<ChunkCard result={RESULT} index={0} searchId={null} token="" />);
  const header = screen.getByRole("button", { expanded: false });
  // The card is the header row's parent.
  return { card: () => header.parentElement!.parentElement! };
}

beforeEach(() => {
  localStorage.clear();
  resetResultCardStyleForTests();
});
afterEach(cleanup);

describe("result card style", () => {
  it("redraws when the setting changes", () => {
    const { card } = renderCard();
    act(() => setResultCardStyle("plain"));
    expect(card().style.background).toBe("var(--color-brand-surface)");
    act(() => setResultCardStyle("tint"));
    expect(card().style.background).toMatch(/^rgba\(/);
  });
});
