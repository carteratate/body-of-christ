import { ChevronLeft } from "lucide-react";
import { NavPendingBar } from "@/components/common/NavPending";

/** The reader's Back, drawn alike in the chapter view and the overview. */
export function ReaderBackButton({ label, onClick, pending, className = "" }: {
  label: string;
  onClick: () => void;
  pending: boolean;
  className?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-busy={pending || undefined}
      className={`relative flex min-h-9 items-center gap-1 rounded-md border border-brand-accent px-3 text-xs font-semibold text-brand-accent transition-colors hover:bg-brand-accent hover:text-brand-bg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent ${className}`}
    >
      <ChevronLeft size={16} aria-hidden="true" />
      {label}
      <NavPendingBar pending={pending} />
    </button>
  );
}
