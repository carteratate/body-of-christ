"use client";

import { GOLD_LIFT } from "@/lib/lift";
import React from "react";
import { trackErrorOccurred } from "@/lib/analytics";

interface ErrorBoundaryProps {
  children: React.ReactNode;
  fallback?: React.ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error };
  }

  componentDidCatch(_error: Error, _info: React.ErrorInfo): void {
    trackErrorOccurred({ page: "unknown", errorType: "render_error" });
  }

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) {
        return this.props.fallback;
      }

      return (
        <div className="flex flex-col items-center justify-center gap-4 p-8">
          <p className="text-center text-brand-primary text-base">We couldn&apos;t open this page. Anything you already saved is still safe.</p>
          <p className="text-center text-sm text-brand-muted">Try loading it again.</p>
          <button
            className={`text-brand-bg bg-brand-accent font-semibold py-2 px-4 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent ${GOLD_LIFT}`}
            onClick={() => window.location.reload()}
          >
            Try again
          </button>
        </div>
      );
    }

    return this.props.children;
  }
}
