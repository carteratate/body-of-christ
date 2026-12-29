"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight, Pause, Play, RotateCcw, SlidersHorizontal, X } from "lucide-react";
import { BottomBar } from "@/components/search/BottomBar";
import { LoadingAnimation } from "@/components/search/LoadingAnimation";
import { getCollectionMeta, hexToRgb } from "@/lib/collections";
import { arrivedBy, type JourneyEvent } from "../events";
import { ENDING, planFor, revealAt, type Plan, type StageName } from "../schedule";
import { STYLES } from "../funnels";
import { DEFAULT_LOOK, SearchJourney } from "../SearchJourney";
import type { JourneyLook } from "../draw";
import saved from "./searches.json";

/** Development-only: play the new search animation from saved searches and try its choices. */
interface SavedSearch { key: string; question: string; note: string; ownTimes: boolean; events: JourneyEvent[] }
const SEARCHES = saved as unknown as SavedSearch[];
const NOTHING = () => {};

type Pretend = "real" | "imagining" | "luna" | "terra" | "early";
const LATER: Record<Exclude<Pretend, "real" | "early">, { by: number; steps: JourneyEvent["type"][] }> = {
  imagining: { by: 6, steps: ["imagined", "meaning", "found", "scored", "pooled", "rated", "shortlisted", "results"] },
  luna: { by: 8, steps: ["rated", "shortlisted", "results"] },
  terra: { by: 6, steps: ["results"] },
};

function retime(events: JourneyEvent[], pretend: Pretend): JourneyEvent[] {
  if (pretend === "real") return events;
  if (pretend === "early") {
    const last = events.at(-1)!.at;
    return events.map((e) => ({ ...e, at: (e.at * 4) / last }));
  }
  const { by, steps } = LATER[pretend];
  return events.map((e) => (steps.includes(e.type) ? { ...e, at: e.at + by } : e)).sort((a, b) => a.at - b.at);
}

const STAGES: { name: string; stage: StageName }[] = [
  { name: "Library", stage: "open" }, { name: "Searches", stage: "rise" }, { name: "Best of each", stage: "sift" },
  { name: "Gold", stage: "gather" }, { name: "Luna's cut", stage: "weigh" }, { name: "Chosen", stage: "line" },
];
/** The moment, in real seconds, that a movement lands. */
function stageTime(plan: Plan, stage: StageName): number {
  const end = plan.stages[stage]!.end!;
  const { arrived, end: finish } = plan.done!;
  return end <= arrived ? end : arrived + Math.min(0.97, (end - arrived) / (finish - arrived)) * ENDING;
}

export interface PreviewStart { search?: string; at?: string; panel?: string; look?: string; still?: string; pretend?: string }

export function JourneyPreview({ start }: { start: PreviewStart }) {
  const [searchKey, setSearchKey] = useState(SEARCHES.find((s) => s.key === start.search)?.key ?? SEARCHES[0].key);
  const search = SEARCHES.find((s) => s.key === searchKey)!;
  const [pretend, setPretend] = useState<Pretend>((start.pretend as Pretend) ?? "real");
  const [look, setLook] = useState<JourneyLook>(() => ({ ...DEFAULT_LOOK, ...Object.fromEntries([...new URLSearchParams(start.look ?? "")].map(([k, v]) => [k, v === "true" ? true : v === "false" ? false : v])) }));
  const [still, setStill] = useState<boolean | undefined>(start.still ? true : undefined);
  const [theme, setTheme] = useState<"dark" | "light" | null>(null);
  const [panel, setPanel] = useState(start.panel === "open");
  const [full, setFull] = useState(false); // phones: the whole panel, or just its slim strip
  const [today, setToday] = useState(false);
  const [run, setRun] = useState(0);
  const [todayFilters, setTodayFilters] = useState(false);

  const events = useMemo(() => retime(search.events, pretend), [search, pretend]);
  const plan = useMemo(() => planFor(arrivedBy(events, Infinity)), [events]);
  const collections = useMemo(() => {
    const first = search.events.find((e) => e.type === "started");
    return first?.type === "started" ? first.collections.map((c) => c.key) : [];
  }, [search]);
  const shown = useMemo(() => {
    const last = search.events.at(-1)!;
    return last.type === "results" ? last.shown : [];
  }, [search]);
  const resultsAt = events.at(-1)!.at;
  const reveal = revealAt(plan)!;
  // `LoadingAnimation`'s own script: fixed timers, then 0.2 s once the results are in.
  const todayShows = Math.max(14.65 + 0.75 * collections.length, resultsAt) + 0.2;

  // ── The clock: real seconds, which can be paused, slowed and moved ──
  const watch = useRef({ time: Number(start.at ?? 0), since: 0, speed: 1, playing: false });
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const clock = useCallback(() => {
    const w = watch.current;
    return w.playing ? w.time + ((performance.now() - w.since) / 1000) * w.speed : w.time;
  }, []);
  const set = useCallback((next: Partial<{ time: number; playing: boolean; speed: number }>) => {
    const time = next.time ?? clock();
    watch.current = { ...watch.current, ...next, time, since: performance.now() };
    setPlaying(watch.current.playing);
    setSpeed(watch.current.speed);
  }, [clock]);
  const restart = useCallback((withToday = false) => {
    setToday(withToday);
    setTodayFilters(false);
    setRun((r) => r + 1);
    set({ time: 0, playing: true, ...(withToday ? { speed: 1 } : {}) });
  }, [set]);

  useEffect(() => {
    if (!start.at) set({ time: 0, playing: true });
  }, [set, start.at]);

  const end = Math.max(reveal, today ? todayShows : 0) + 2;
  const [answered, setAnswered] = useState(false);
  useEffect(() => {
    let frame = 0;
    const tick = () => {
      frame = requestAnimationFrame(tick);
      const now = clock();
      if (watch.current.playing && now > end) set({ time: end, playing: false });
      setAnswered(now >= resultsAt);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [clock, end, resultsAt, set]);

  useEffect(() => {
    if (theme) document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  // As SearchPage measures it.
  const bubble = useRef<HTMLDivElement>(null);
  const [bubbleSize, setBubbleSize] = useState<{ width: number; height: number } | null>(null);
  useLayoutEffect(() => {
    const read = () => {
      const { width, height } = bubble.current!.getBoundingClientRect();
      setBubbleSize({ width, height });
    };
    read();
    const watcher = new ResizeObserver(read);
    watcher.observe(bubble.current!);
    return () => watcher.disconnect();
  }, [searchKey]);

  const choose = (patch: Partial<JourneyLook>) => setLook((l) => ({ ...l, ...patch }));
  const pick = (key: string) => { setSearchKey(key); restart(); };
  const jump = (time: number) => { setToday(false); set({ time, playing: false }); };

  // Flipping between styles keeps the moment you are at; once a search is over, it plays again.
  const flip = (by: number) => {
    const now = STYLES.findIndex((s) => s.key === look.style);
    choose({ style: STYLES[(now + by + STYLES.length) % STYLES.length].key });
    if (today || clock() >= reveal) restart();
  };
  const styleNumber = Math.max(0, STYLES.findIndex((s) => s.key === look.style));
  const flipper = (
    <div className="flex items-center">
      <Round label="Previous funnel style" onClick={() => flip(-1)}><ChevronLeft size={19} /></Round>
      <span className="w-28 text-center leading-tight">
        <span className="block truncate text-sm">{STYLES[styleNumber].name}</span>
        <span className="block text-[11px] text-brand-muted">{styleNumber + 1} of {STYLES.length}</span>
      </span>
      <Round label="Next funnel style" onClick={() => flip(1)}><ChevronRight size={19} /></Round>
    </div>
  );

  const transport = (
    <Transport clock={clock} end={end} playing={playing} locked={today} onMove={jump} onRestart={() => restart(today)}
      onToggle={() => (playing ? set({ playing: false }) : clock() >= end - 0.01 ? restart(today) : set({ playing: true }))} />
  );
  const stages = STAGES.map(({ name, stage }) => <Chip key={stage} onClick={() => jump(stageTime(plan, stage))}>{name}</Chip>);

  const controls = (
    <div className="space-y-5 px-4 pb-6 pt-3 text-sm">
      <p className="rounded-lg bg-brand-bg px-3 py-2 text-xs leading-5 text-brand-muted">
        Results ready at <b className="text-brand-primary">{resultsAt.toFixed(1)} s</b>. This animation shows them
        at <b className="text-brand-primary">{reveal.toFixed(1)} s</b>; today&apos;s would at <b className="text-brand-primary">{todayShows.toFixed(1)} s</b>.
        {" "}{pretend !== "real" ? "These times are pretend." : search.ownTimes ? "Times measured on a run of this search." : "This search was not timed, so its times are typical ones."}
      </p>

      <Group title="Funnel style" note="Everything else stays the same. The arrows flip through these while it plays." stacked>
        {STYLES.map((s, i) => (
          <button key={s.key} type="button" aria-pressed={look.style === s.key} onClick={() => { choose({ style: s.key }); if (today || clock() >= reveal) restart(); }}
            className={`block w-full rounded-lg border px-3 py-1.5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent ${look.style === s.key ? "border-brand-accent bg-brand-accent/10" : "border-brand-muted/25"}`}>
            <span className="block">{i + 1}. {s.name}</span>
            <span className="text-xs text-brand-muted">{s.note}</span>
          </button>
        ))}
      </Group>
      <Group title="Jump to a moment" note="Stops there, so you can look.">
        {stages}
      </Group>
      <Group title="Speed" note="1× is how long the search really took.">
        {[0.25, 0.5, 1, 2, 4].map((s) => <Chip key={s} on={speed === s} onClick={() => { if (!today) set({ speed: s }); }}>{s}×</Chip>)}
      </Group>
      <Group title="Compare" note="Same search, same moment the results arrive. Today's runs only at real speed and cannot be paused.">
        <Chip on={!today} onClick={() => restart()}>New animation</Chip>
        <Chip on={today} onClick={() => restart(true)}>Play today&apos;s animation</Chip>
      </Group>

      <Group title="Search" note="Real saved searches. The counts are what each one really found and kept." stacked>
        {SEARCHES.map((s) => (
          <button key={s.key} type="button" aria-pressed={s.key === searchKey} onClick={() => pick(s.key)}
            className={`block w-full rounded-lg border px-3 py-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent ${s.key === searchKey ? "border-brand-accent bg-brand-accent/10" : "border-brand-muted/25"}`}>
            <span className="block leading-5">{s.question}</span>
            <span className="text-xs text-brand-muted">{s.note} · {s.events.at(-1)!.at.toFixed(0)} s</span>
          </button>
        ))}
      </Group>
      <Group title="Pretend" note="See how it copes when a step drags or everything comes back at once.">
        {([["real", "As it happened"], ["imagining", "Slow start (+6 s)"], ["luna", "Slow weighing (+8 s)"], ["terra", "Slow final choice (+6 s)"], ["early", "Results in 4 s"]] as const)
          .map(([value, name]) => <Chip key={value} on={pretend === value} onClick={() => { setPretend(value); restart(); }}>{name}</Chip>)}
      </Group>

      <Group title="Library widths" note="Gentle gives every collection a least width so it can be seen, then shares the rest by size. True is exact.">
        <Chip on={look.widths === "gentle"} onClick={() => choose({ widths: "gentle" })}>Gentle</Chip>
        <Chip on={look.widths === "true"} onClick={() => choose({ widths: "true" })}>True</Chip>
      </Group>
      <Group title="Numbers and names" note="The counts in the bubbles, and the collection names on a laptop.">
        <Chip on={look.words} onClick={() => choose({ words: true })}>Show</Chip>
        <Chip on={!look.words} onClick={() => choose({ words: false })}>Hide</Chip>
      </Group>
      <Group title="Theme" note="The site's two themes.">
        <Chip onClick={() => setTheme("dark")}>Dark</Chip>
        <Chip onClick={() => setTheme("light")}>Light</Chip>
      </Group>
      <Group title="Movement" note="Calm is what someone who asked their device for less motion gets: still shapes that fade in.">
        <Chip on={!still} onClick={() => setStill(undefined)}>Follow my device</Chip>
        <Chip on={still === true} onClick={() => setStill(true)}>Calm</Chip>
      </Group>
      <p className="text-xs leading-5 text-brand-muted">
        A passage found by several searches is counted once, for the meaning search that ranked it highest. Keyword
        bubbles hold only passages no meaning search found. In each collection the bubbles run: your question, the
        imagined passages, then keywords. The result cards after the ending are placeholders.
      </p>
    </div>
  );

  return (
    <div className="flex h-full bg-brand-bg text-brand-primary">
      {/* The dev server's own badge would sit on the filter pills. */}
      <style>{"nextjs-portal{display:none}"}</style>
      <aside className={`hidden h-full shrink-0 flex-col border-r border-brand-bg bg-brand-surface md:flex ${panel ? "w-[340px]" : "w-56"}`}>
        <div className="flex items-center justify-between px-4 py-4">
          <span className="font-brand text-lg text-brand-accent">TheoCorpus</span>
          {panel && <Round label="Hide the controls" onClick={() => setPanel(false)}><X size={17} /></Round>}
        </div>
        {panel ? (
          <><div className="px-4">{flipper}{transport}</div><div className="mt-2 min-h-0 flex-1 overflow-y-auto">{controls}</div></>
        ) : (
          <div className="space-y-2 px-3">
            {flipper}
            <Wide onClick={() => setPanel(true)}><SlidersHorizontal size={16} />Controls</Wide>
            <Wide onClick={() => restart(today)}><RotateCcw size={16} />Play again</Wide>
          </div>
        )}
      </aside>

      <main className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex h-[52px] shrink-0 items-center gap-1 border-b border-brand-bg bg-brand-surface px-3 md:hidden">
          <div className="min-w-0 flex-1">{flipper}</div>
          <Round label="Play again" onClick={() => { setPanel(false); restart(today); }}><RotateCcw size={18} /></Round>
          <Round label="Controls" onClick={() => setPanel(!panel)}><SlidersHorizontal size={18} /></Round>
        </header>

        <div className="relative min-h-0 flex-1 overflow-y-auto px-4 pb-2 pt-4">
          {today ? (
            <LoadingAnimation key={`today-${run}`} collections={collections} isQueryDone={answered} retrievalStarted ranking
              onFiltersReady={() => setTodayFilters(true)} onReadyToShow={NOTHING} onFadeComplete={() => set({ playing: false })}
              reservedTopRight={bubbleSize} />
          ) : (
            <SearchJourney key={`new-${run}`} events={events} clock={clock} look={look} still={still} reservedTopRight={bubbleSize} />
          )}
          <div className="pointer-events-none relative z-20 mb-4 flex justify-end">
            <div ref={bubble} className="max-w-[70%] rounded-2xl bg-brand-surface px-4 py-2.5 text-sm max-md:max-w-[85%]">{search.question}</div>
          </div>
          <ol aria-label="Placeholder results" className="mx-auto max-w-3xl space-y-3">
            {shown.map((key, i) => {
              const meta = getCollectionMeta(key);
              const rgb = hexToRgb(meta?.hex ?? "");
              return (
                <li key={i} className="rounded-xl border p-4" style={{ background: `rgba(${rgb},0.12)`, borderColor: `rgba(${rgb},0.35)` }}>
                  <span className="text-xs font-medium" style={{ color: meta?.color }}>{meta?.label}</span>
                  <span aria-hidden className="mt-3 block h-2 w-11/12 rounded bg-brand-muted/20" />
                  <span aria-hidden className="mt-2 block h-2 w-3/4 rounded bg-brand-muted/20" />
                </li>
              );
            })}
          </ol>
        </div>
        <BottomBar activeCollections={collections} onToggleCollection={NOTHING} searchValue="" onSearchChange={NOTHING} onSearch={NOTHING}
          loading isSearchActive={!today || todayFilters} submittedCollections={collections} visibleCollections={collections} onToggleVisible={NOTHING} />
      </main>

      {panel && (
        <section aria-label="Controls" className="fixed inset-x-0 bottom-0 z-40 flex max-h-[70dvh] flex-col rounded-t-2xl border-t border-brand-accent/40 bg-brand-surface shadow-lift md:hidden">
          <div className="flex items-center gap-2 px-4 pt-3">
            <div className="min-w-0 flex-1">{transport}</div>
            <Round label="Hide the controls" onClick={() => setPanel(false)}><X size={18} /></Round>
          </div>
          {/* On a phone the whole panel would hide the picture, so any choice folds it back. */}
          <div className="flex shrink-0 items-center gap-1.5 overflow-x-auto whitespace-nowrap px-4 pb-[calc(0.75rem+env(safe-area-inset-bottom))] pt-1">
            <Chip on={full} onClick={() => setFull(!full)}>{full ? "Fewer controls" : "All controls"}</Chip>
            {!full && stages}
          </div>
          {full && (
            <div className="min-h-0 flex-1 overflow-y-auto"
              onClick={(e) => { if ((e.target as HTMLElement).closest("button")) setFull(false); }}>{controls}</div>
          )}
        </section>
      )}
    </div>
  );
}

function Transport({ clock, end, playing, locked, onToggle, onRestart, onMove }: {
  clock: () => number; end: number; playing: boolean; locked: boolean;
  onToggle: () => void; onRestart: () => void; onMove: (time: number) => void;
}) {
  const slider = useRef<HTMLInputElement>(null);
  const readout = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    let frame = 0;
    const tick = () => {
      frame = requestAnimationFrame(tick);
      const now = Math.min(clock(), end);
      slider.current!.value = String(now);
      const text = `${now.toFixed(1)} s`;
      if (readout.current!.textContent !== text) readout.current!.textContent = text;
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [clock, end]);
  return (
    <div className="flex items-center gap-1.5">
      <Round label={playing ? "Pause" : "Play"} onClick={onToggle} disabled={locked}>{playing ? <Pause size={18} /> : <Play size={18} />}</Round>
      <Round label="Restart" onClick={onRestart}><RotateCcw size={17} /></Round>
      <input ref={slider} type="range" min={0} max={end} step={0.02} defaultValue={0} aria-label="Move through the search" disabled={locked}
        onInput={(e) => onMove(Number(e.currentTarget.value))}
        className="h-8 min-w-0 flex-1 cursor-pointer accent-brand-accent disabled:opacity-40" />
      <span ref={readout} className="w-12 text-right text-xs tabular-nums text-brand-muted" />
    </div>
  );
}

function Group({ title, note, stacked = false, children }: { title: string; note: string; stacked?: boolean; children: ReactNode }) {
  return (
    <section>
      <h2 className="font-medium">{title}</h2>
      <p className="mb-2 mt-0.5 text-xs leading-4 text-brand-muted">{note}</p>
      <div className={stacked ? "space-y-2" : "flex flex-wrap gap-1.5"}>{children}</div>
    </section>
  );
}

function Chip({ on, onClick, children }: { on?: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" aria-pressed={on} onClick={onClick}
      className={`min-h-8 shrink-0 rounded-full border px-3 py-1 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent ${on ? "border-brand-accent bg-brand-accent/20" : "border-brand-muted/30 text-brand-muted hover:text-brand-primary"}`}>
      {children}
    </button>
  );
}

function Round({ label, onClick, disabled, children }: { label: string; onClick: () => void; disabled?: boolean; children: ReactNode }) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick} disabled={disabled}
      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-brand-primary hover:bg-brand-bg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent disabled:opacity-40">
      {children}
    </button>
  );
}

function Wide({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" onClick={onClick}
      className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-brand-primary hover:bg-brand-bg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent">
      {children}
    </button>
  );
}
