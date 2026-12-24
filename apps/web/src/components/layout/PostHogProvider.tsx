"use client";

import posthog from "posthog-js";
import { PostHogProvider as PHProvider } from "posthog-js/react";
import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { capturePageview, initAnalytics } from "@/lib/analytics";

// Setup, privacy rules and the event list live in `lib/analytics.ts`.

function PrivacySafePageView() {
  const pathname = usePathname();
  useEffect(() => {
    // After the provider's own effect has started PostHog and read the link's markers.
    const timer = window.setTimeout(() => capturePageview(pathname), 0);
    return () => window.clearTimeout(timer);
  }, [pathname]);
  return null;
}

export function PostHogProvider({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    initAnalytics();
  }, []);

  if (!process.env.NEXT_PUBLIC_POSTHOG_KEY) {
    // PostHog not configured — just render children without the provider
    return <>{children}</>;
  }

  return <PHProvider client={posthog}><PrivacySafePageView />{children}</PHProvider>;
}
