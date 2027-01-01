"use client";

import { useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { ChevronRight } from "lucide-react";
import type { ContentsNode } from "@/lib/api";
import { LIFT } from "@/lib/lift";
import {
  indexContents,
  matchingKeys,
  opensOwnContent,
  pathKeys,
  UNLOADED,
  visibleRows,
  type VisibleRow,
} from "@/lib/contents-tree";

const FILTER_LIMIT = 200;
const NO_KEYS: ReadonlySet<string> = new Set();

function rowElement(tree: HTMLElement | null, key: string): HTMLElement | undefined {
  return [...(tree?.querySelectorAll<HTMLElement>("[data-node-key]") ?? [])]
    .find((element) => element.dataset.nodeKey === key);
}

interface Props {
  nodes: ContentsNode[];
  /** Controlled filter text; empty shows the tree as expanded. */
  filter?: string;
  onOpen: (node: ContentsNode) => void;
  /** The tree's lower levels are still to come, or did not: a filter has not seen them. */
  rest?: "loading" | "failed";
  onRetry?: () => void;
}

/**
 * A document's contents tree (issue #251), as an ARIA tree. Rows render only for
 * expanded branches, so the Summa's ~3,700 nodes cost nothing until opened.
 *
 * Choosing a row opens its node, except a node that only groups its children (a Part
 * opens the same place as its first article): choosing that expands or collapses it.
 * The chevron always expands or collapses. A filter opens the branches leading to its
 * matches; those can be toggled too, and opening a matching node lists all its children.
 * Expansion made while filtering is dropped when the filter changes.
 */
export function ContentsTree({
  nodes,
  filter = "",
  onOpen,
  rest,
  onRetry,
}: Props) {
  const index = useMemo(() => indexContents(nodes), [nodes]);
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const [focusKey, setFocusKey] = useState<string | null>(null);
  const treeRef = useRef<HTMLDivElement | null>(null);

  const matches = useMemo(() => (filter.trim() ? matchingKeys(index, filter) : null), [filter, index]);
  const filterPaths = useMemo(() => (matches ? pathKeys(index, matches) : null), [index, matches]);
  // Toggles made while filtering, relative to the filter's opened paths.
  const [filterToggles, setFilterToggles] = useState<{ filter: string; keys: ReadonlySet<string> }>(
    { filter: "", keys: NO_KEYS });
  const toggles = filterToggles.filter === filter ? filterToggles.keys : NO_KEYS;
  const shownExpanded = useMemo(() => {
    if (!filterPaths) return expanded;
    const open = new Set(filterPaths);
    for (const key of toggles) if (!open.delete(key)) open.add(key);
    return open;
  }, [expanded, filterPaths, toggles]);
  const { rows, truncated } = useMemo(
    () => visibleRows(nodes, index, shownExpanded, matches, FILTER_LIMIT),
    [index, matches, nodes, shownExpanded],
  );

  // Whether a row has the focus. React sends no blur for a row it removes, so this still
  // tells, once a stand-in is gone, that the focus was on it and not elsewhere.
  const hasFocus = useRef(false);
  // A stand-in row leaves when the rows it stood for arrive: focus goes to the first of them.
  useLayoutEffect(() => {
    if (!hasFocus.current || !focusKey?.startsWith(UNLOADED) || index.has(focusKey)) return;
    const parent = index.get(focusKey.slice(UNLOADED.length));
    if (!parent) return;
    const next = parent.node.children[0]?.key ?? parent.node.key;
    // Without scrolling: the reader may have read on meanwhile.
    rowElement(treeRef.current, next)?.focus({ preventScroll: true });
  }, [focusKey, index]);

  const activeKey = rows.some((row) => row.node.key === focusKey)
    ? focusKey
    : rows[0]?.node.key ?? null;

  function toggle(key: string, open?: boolean) {
    if (matches) {
      if ((open ?? !shownExpanded.has(key)) === shownExpanded.has(key)) return;
      const keys = new Set(toggles);
      if (!keys.delete(key)) keys.add(key);
      setFilterToggles({ filter, keys });
      return;
    }
    setExpanded((previous) => {
      const next = new Set(previous);
      if (open ?? !next.has(key)) next.add(key);
      else next.delete(key);
      return next;
    });
  }

  function choose(row: VisibleRow) {
    setFocusKey(row.node.key);
    if (opensOwnContent(row.node)) onOpen(row.node);
    else toggle(row.node.key);
  }

  function focusRow(key: string | null | undefined) {
    if (!key) return;
    setFocusKey(key);
    rowElement(treeRef.current, key)?.focus();
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const position = rows.findIndex((row) => row.node.key === activeKey);
    const row = rows[position];
    if (!row) return;
    const hasChildren = row.node.children.length > 0;
    switch (event.key) {
      case "ArrowDown": focusRow(rows[position + 1]?.node.key); break;
      case "ArrowUp": focusRow(rows[position - 1]?.node.key); break;
      case "Home": focusRow(rows[0]?.node.key); break;
      case "End": focusRow(rows[rows.length - 1]?.node.key); break;
      case "ArrowRight":
        if (hasChildren && !row.expanded) toggle(row.node.key, true);
        else if (hasChildren && row.expanded) focusRow(rows[position + 1]?.node.key);
        break;
      case "ArrowLeft":
        if (hasChildren && row.expanded) toggle(row.node.key, false);
        else focusRow(row.parentKey);
        break;
      case "Enter":
      case " ":
        choose(row);
        break;
      default:
        return;
    }
    event.preventDefault();
  }

  return (
    <div>
      <div ref={treeRef} role="tree" aria-label="Contents" onKeyDown={onKeyDown} onFocus={() => { hasFocus.current = true; }} onBlur={() => { hasFocus.current = false; }} className="flex min-w-0 flex-col gap-1">
        {rows.map((row) => {
          const { node } = row;
          const hasChildren = node.children.length > 0;
          return (
            <div
              key={node.key}
              data-node-key={node.key}
              // No row is ever selected, and "not selected" on every row is noise.
              // eslint-disable-next-line jsx-a11y/role-has-required-aria-props
              role="treeitem"
              aria-level={row.level}
              aria-setsize={row.setSize}
              aria-posinset={row.posInSet}
              aria-expanded={hasChildren ? row.expanded : undefined}
              tabIndex={node.key === activeKey ? 0 : -1}
              onClick={() => choose(row)}
              onFocus={() => setFocusKey(node.key)}
              // Hover and keyboard focus raise the row as Search History's rows do (LIFT).
              // The indent is a margin so the raised card starts at the row's own level.
              className={`group flex min-h-11 min-w-0 cursor-pointer items-start gap-1 rounded-md py-2 pr-2 text-left text-brand-primary ${LIFT}`}
              style={{ marginLeft: `${(row.level - 1) * 1.25}rem` }}
            >
              <span
                aria-hidden="true"
                onClick={(event) => {
                  // The chevron never opens the node, only expands or collapses it.
                  event.stopPropagation();
                  if (!hasChildren) return;
                  setFocusKey(node.key);
                  toggle(node.key);
                }}
                className={`flex h-7 w-7 shrink-0 items-center justify-center rounded text-brand-muted ${hasChildren ? "hover:text-brand-accent" : "invisible"}`}
              >
                <ChevronRight size={16} className={`transition-transform ${row.expanded ? "rotate-90" : ""}`} />
              </span>
              <span className="min-w-0 flex-1 pt-1">
                <span className={`block text-sm leading-snug ${row.level === 1 ? "font-semibold" : ""} ${row.matched ? "underline decoration-brand-accent/60 underline-offset-4" : ""}`}>
                  {node.short_label}
                </span>
                {node.range_label && (
                  <span className="mt-0.5 block text-xs text-brand-muted">{node.range_label}</span>
                )}
              </span>
            </div>
          );
        })}
      </div>
      {matches && rest === "loading" && (
        <div role="status" className="mt-1 animate-pulse space-y-1">
          <span className="sr-only">Loading…</span>
          {[0, 1, 2].map((row) => <div key={row} className="h-11 rounded-md bg-brand-surface" />)}
        </div>
      )}
      {matches && rest === "failed" && (
        <p role="status" className="px-2 py-6 text-center text-sm text-brand-muted">
          <button type="button" onClick={onRetry} className="text-brand-accent hover:underline">Couldn&apos;t load. Try again</button>
        </p>
      )}
      {matches && !rest && rows.length === 0 && (
        <p className="px-2 py-6 text-center text-sm text-brand-muted">Nothing in the contents matches that search.</p>
      )}
      {truncated && (
        <p className="px-2 pt-3 text-center text-xs text-brand-muted">
          Showing the first {FILTER_LIMIT} matches. Refine your search to see the rest.
        </p>
      )}
    </div>
  );
}
