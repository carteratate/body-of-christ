// @vitest-environment jsdom

import { cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { beforeSend, resetAnalyticsForTests } from "@/lib/analytics";
import { PostHogProvider } from "./PostHogProvider";

const posthog = vi.hoisted(() => ({ init: vi.fn(), capture: vi.fn(), register: vi.fn(), register_once: vi.fn(), onSessionId: vi.fn() }));
const route = vi.hoisted(() => ({ pathname: "/search" }));
vi.mock("posthog-js", () => ({ default: posthog }));
vi.mock("posthog-js/react", () => ({ PostHogProvider: ({ children }: { children: React.ReactNode }) => children }));
vi.mock("next/navigation", () => ({ usePathname: () => route.pathname }));

afterEach(() => {
  cleanup();
  delete process.env.NEXT_PUBLIC_POSTHOG_KEY;
  resetAnalyticsForTests();
  route.pathname = "/search";
  vi.clearAllMocks();
});

describe("PostHogProvider privacy defaults", () => {
  it("turns off every automatic capture and sends a path-only manual pageview", async () => {
    process.env.NEXT_PUBLIC_POSTHOG_KEY = "test-key";
    render(<PostHogProvider><div>App</div></PostHogProvider>);

    expect(posthog.init).toHaveBeenCalledTimes(1);
    expect(posthog.init).toHaveBeenCalledWith("test-key", expect.objectContaining({
      person_profiles: "identified_only",
      capture_pageview: false,
      capture_pageleave: false,
      autocapture: false,
      rageclick: false,
      capture_dead_clicks: false,
      capture_heatmaps: false,
      capture_exceptions: false,
      capture_performance: false,
      disable_session_recording: true,
      disable_surveys: true,
      save_campaign_params: false,
      before_send: beforeSend,
    }));
    await waitFor(() => expect(posthog.capture).toHaveBeenCalledWith("$pageview", { $current_url: "/search" }));
  });

  it("never records which document a reader page shows", async () => {
    process.env.NEXT_PUBLIC_POSTHOG_KEY = "test-key";
    route.pathname = "/reader/guest/3f2b8c1e-1d2a-4c5b-9e8f-0a1b2c3d4e5f";
    render(<PostHogProvider><div>App</div></PostHogProvider>);
    await waitFor(() => expect(posthog.capture).toHaveBeenCalledWith("$pageview", { $current_url: "/reader/guest/[id]" }));
  });

  it("sends nothing without a key", async () => {
    render(<PostHogProvider><div>App</div></PostHogProvider>);
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(posthog.init).not.toHaveBeenCalled();
    expect(posthog.capture).not.toHaveBeenCalled();
  });
});
