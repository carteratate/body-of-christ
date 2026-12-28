import { useRef } from "react";
import { Search, X } from "lucide-react";

/** The bordered search box of a list page. `onClear` adds a clear button of its own in
 *  place of the browser's, and Escape to clear. */
export function SearchField({ label, value, onChange, placeholder, id, className = "", onClear }: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
  id?: string;
  className?: string;
  onClear?: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const clear = () => {
    onClear?.();
    inputRef.current?.focus();
  };
  return (
    <label className={`${className} flex min-w-0 items-center gap-2 rounded-md border border-brand-muted/30 bg-brand-surface px-3 focus-within:border-brand-accent`}>
      <Search size={17} className="shrink-0 text-brand-muted" aria-hidden="true" />
      <span className="sr-only">{label}</span>
      <input
        ref={inputRef}
        id={id}
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        {...(onClear ? {
          onKeyDown: (event: React.KeyboardEvent) => {
            if (event.key === "Escape" && value) { event.preventDefault(); clear(); }
          },
          autoComplete: "off",
          spellCheck: false,
        } : {})}
        // eslint-disable-next-line no-restricted-syntax -- the label's border shows the focus
        className={`min-w-0 flex-1 bg-transparent py-3 text-brand-primary outline-none placeholder:text-brand-muted ${onClear ? "[&::-webkit-search-cancel-button]:hidden" : ""}`}
      />
      {onClear && value && (
        <button
          type="button"
          onClick={clear}
          aria-label="Clear search"
          className="-mr-1 shrink-0 rounded p-1 text-brand-muted hover:text-brand-primary focus-visible:outline-2 focus-visible:outline-brand-focus"
        >
          <X size={17} aria-hidden="true" />
        </button>
      )}
    </label>
  );
}
