"use client";

import { GOLD_LIFT } from "@/lib/lift";
import { useEffect } from "react";
import ReactDOM from "react-dom";
import { useRouter } from "next/navigation";
import { IntentLink } from "./NavPending";
import { trackSignupPromptClicked, trackSignupPromptShown } from "@/lib/analytics";

interface GuestSignupModalProps {
  isOpen: boolean;
  onDismiss: () => void;
  reason?: "limit" | "library" | "saved" | "history" | "notes" | "feature";
}

const COPY = {
  limit: {
    title: "You’ve used your trial searches",
    body: "Create a free account to continue searching and keep your trial searches, saved passages, and private notes. Your account is completely free.",
  },
  library: {
    title: "Read this document",
    body: "Create a free account to read this document and the Library’s other full-text documents, and to keep your searches, saved passages, and private notes together. Your account is completely free.",
  },
  saved: {
    title: "Keep your saved passages",
    body: "This passage is saved for your trial. Create a free account to access all your saved passages, add private notes, and read the Library’s full-text documents.",
  },
  history: {
    title: "Keep your search history",
    body: "Create a free account to access your trial searches, return to the sources you found, and read the Library’s full-text documents.",
  },
  notes: {
    title: "Add private notes",
    body: "Create a free account to keep your saved passages, add private notes alongside them, and read the Library’s full-text documents.",
  },
  feature: {
    title: "Continue with TheoCorpus",
    body: "Create a free account to keep your searches, saved passages, and notes together and read the Library’s full-text documents. Your account is completely free.",
  },
} as const;

export function GuestSignupModal({ isOpen, onDismiss, reason = "feature" }: GuestSignupModalProps) {
  const router = useRouter();
  // An open dialog is intent enough: warm sign-up so the click shows it at once.
  useEffect(() => {
    if (isOpen) router.prefetch("/signup");
  }, [isOpen, router]);
  // Once per opening, with what asked for it.
  useEffect(() => {
    if (isOpen) trackSignupPromptShown(reason);
  }, [isOpen, reason]);

  if (!isOpen) return null;

  const content = (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="guest-modal-title"
        className="bg-brand-surface text-brand-primary rounded-lg p-6 max-w-sm w-full mx-4 shadow-xl"
      >
        <h2 id="guest-modal-title" className="text-lg font-semibold mb-3">
          {COPY[reason].title}
        </h2>
        <p className="text-brand-muted text-sm leading-relaxed mb-6">
          {COPY[reason].body}
        </p>
        <IntentLink
          href="/signup"
          onClick={() => trackSignupPromptClicked(reason)}
          className={`block w-full text-center bg-brand-accent text-brand-bg font-semibold py-2 px-4 rounded mb-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent ${GOLD_LIFT}`}
        >
          Create free account
        </IntentLink>
        <button
          onClick={onDismiss}
          className="w-full text-brand-muted text-sm py-2 hover:text-brand-primary transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent rounded"
        >
          Maybe later
        </button>
      </div>
    </div>
  );

  return ReactDOM.createPortal(content, document.body);
}
