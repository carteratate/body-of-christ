// What ChunkCard needs from around it, for tests that assert on none of it. Use as
// `vi.mock("next/navigation", () => import("@/test/chunk-card-mocks").then((m) => m.navigation))`.
import { vi } from "vitest";

export const navigation = {
  useRouter: () => ({ push: vi.fn(), prefetch: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
};

export const appShell = {
  useAppContext: () => ({ bookmarkIds: {}, setBookmarkForChunk: vi.fn() }),
};

export const analytics = {
  trackDocumentOpened: vi.fn(), trackPassageCopied: vi.fn(), trackPassageExpanded: vi.fn(),
  trackPassageSaved: vi.fn(), trackPassageUnsaved: vi.fn(), trackExplanationOpened: vi.fn(),
  trackExternalSourceOpened: vi.fn(),
};
