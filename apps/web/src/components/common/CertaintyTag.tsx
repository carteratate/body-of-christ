/** "disputed", "pseudonymous" or "anonymous" beside the author: a sibling of the
 *  truncating author text, so the ellipsis never cuts the tag away. */
export function CertaintyTag({ tag }: { tag: string }) {
  return (
    <span className="ml-1.5 shrink-0 whitespace-nowrap rounded border border-brand-muted/40 px-1 text-[10px] leading-tight text-brand-muted">
      {tag}
    </span>
  );
}
