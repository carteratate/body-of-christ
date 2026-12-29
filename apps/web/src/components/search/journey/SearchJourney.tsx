"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { FALLBACK_HEX, getCollectionMeta } from "@/lib/collections";
import { arrivedBy, type JourneyEvent } from "./events";
import { draw, sceneFor, type Ink, type JourneyLook, type Scene } from "./draw";
import type { Size } from "./layout";
import { FADE, pictureTime, planFor, progress, revealAt, type Plan } from "./schedule";
import { captionFor, type Caption } from "./story";

export const DEFAULT_LOOK: JourneyLook = {
  bubbles: "solid", origins: false, widths: "gentle", named: true, words: "simple",
};

interface Props {
  /** The steps so far, oldest first. Later ones may be added; none is used before its `at`. */
  events: readonly JourneyEvent[];
  /** Seconds since the search began. Left out, the component keeps real time itself. */
  clock?: () => number;
  look?: JourneyLook;
  /** Follow the reader's reduced-motion setting unless told. */
  still?: boolean;
  onFiltersReady?: () => void;
  onReadyToShow?: () => void;
  onFadeComplete?: () => void;
  /** Size of the question's bubble, top right, as `LoadingAnimation` takes it. */
  reservedTopRight?: Size | null;
}

function readInk(element: HTMLElement): Ink {
  const style = getComputedStyle(element);
  const token = (name: string) => style.getPropertyValue(name).trim();
  return {
    text: token("--color-brand-primary"), muted: token("--color-brand-muted"),
    ground: token("--color-brand-bg"), font: style.fontFamily,
  };
}

export function SearchJourney(props: Props) {
  const box = useRef<HTMLDivElement>(null);
  const base = useRef<HTMLCanvasElement>(null);
  const top = useRef<HTMLCanvasElement>(null);
  const border = useRef<HTMLDivElement>(null);
  const latest = useRef(props);
  useLayoutEffect(() => { latest.current = props; });
  // React renders only when the words change, a handful of times in a search.
  const [caption, setCaption] = useState<Caption | null>(null);
  const [reducedMotion, setReducedMotion] = useState(false);
  const reduced = useRef(false);

  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const read = () => { reduced.current = query.matches; setReducedMotion(query.matches); };
    read();
    query.addEventListener("change", read);
    return () => query.removeEventListener("change", read);
  }, []);

  useEffect(() => {
    const element = box.current!;
    const surfaces = [base.current!, top.current!];
    const [under, over] = surfaces.map((surface) => surface.getContext("2d"));
    if (!under || !over) return;
    let fresh = true; // the lower layer must be painted again

    let ink = readInk(element);
    const themes = new MutationObserver(() => { ink = readInk(element); fresh = true; });
    themes.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

    // Sharp enough on a phone without drawing nine device pixels for each one on the page.
    const density = Math.min(window.devicePixelRatio || 1, 2);
    let size: Size = { width: 0, height: 0 };
    const measure = () => {
      const { clientWidth: width, clientHeight: height } = element;
      if (width === size.width && height === size.height) return;
      size = { width, height };
      for (const surface of surfaces) {
        surface.width = Math.round(width * density);
        surface.height = Math.round(height * density);
      }
      fresh = true;
    };
    measure();
    const sizes = new ResizeObserver(measure);
    sizes.observe(element);

    const began = performance.now();
    let frame = 0;
    let scene: Scene | null = null;
    let plan: Plan = planFor({});
    let made = "";
    let madeFrom: readonly JourneyEvent[] | null = null;
    let said = "";
    let rested = false;
    let side = 0;
    let calm = false;
    let filters = false;
    let ready = false;
    let faded = false;

    const tick = () => {
      frame = requestAnimationFrame(tick);
      const p = latest.current;
      const now = p.clock ? p.clock() : (performance.now() - began) / 1000;
      const look = p.look ?? DEFAULT_LOOK;
      const still = p.still ?? reduced.current;
      if (!filters) { filters = true; p.onFiltersReady?.(); }

      const count = p.events.reduce((n, e) => (e.at <= now ? n + 1 : n), 0);
      const reserved = p.reservedTopRight ?? null;
      const key = [count, size.width, size.height, reserved?.width, reserved?.height, ...Object.values(look)].join();
      if (key !== made || p.events !== madeFrom) {
        made = key;
        madeFrom = p.events;
        const seen = arrivedBy(p.events, now);
        plan = planFor(seen);
        scene = sceneFor(size, reserved, seen, look);
        fresh = true;
      }

      const time = pictureTime(plan, now);
      const reveal = revealAt(plan);
      const gone = reveal === null ? 0 : Math.min(1, Math.max(0, (now - reveal) / FADE));
      element.style.opacity = String(1 - gone);
      element.style.pointerEvents = gone > 0 ? "none" : "";
      element.style.visibility = gone === 1 ? "hidden" : "";
      const edge = progress(plan, "line", time - 0.12);
      border.current!.style.opacity = String(edge);

      if (scene && gone < 1) {
        for (const ctx of [under, over]) ctx.setTransform(density, 0, 0, density, 0, 0);
        const weighed = progress(plan, "weigh", time);
        // At rest it is the same picture only while on the same side of Luna's answer.
        const atRest = draw(under, over, fresh || !rested || weighed !== side || still !== calm, scene, plan, time, now, ink, still);
        fresh = false;
        rested = atRest;
        side = weighed;
        calm = still;
        const next = captionFor(scene, plan, time, look.named);
        const text = next.main + next.detail;
        if (text !== said) { said = text; setCaption(next); }
      }
      if (gone === 1 && said) { said = ""; setCaption(null); }
      if (reveal !== null && now >= reveal && !ready) { ready = true; p.onReadyToShow?.(); }
      if (gone === 1 && !faded) { faded = true; p.onFadeComplete?.(); }
    };
    frame = requestAnimationFrame(tick);
    return () => { cancelAnimationFrame(frame); sizes.disconnect(); themes.disconnect(); };
  }, []);

  const showWords = (props.look ?? DEFAULT_LOOK).words !== "none";
  const started = props.events.find((e) => e.type === "started");
  const names = started?.collections.map((c) => getCollectionMeta(c.key)?.label ?? c.key).join(", ");
  return (
    <div ref={box} className="absolute inset-0 z-10 bg-brand-bg" data-still={props.still ?? reducedMotion}>
      <canvas ref={base} aria-hidden="true" className="absolute inset-0 h-full w-full" />
      <canvas ref={top} aria-hidden="true" className="absolute inset-0 h-full w-full" />
      <p role="status" className="sr-only">
        {caption && (caption.main === "Opening the library" ? `Searching in ${names}…` : caption.main)}
      </p>
      {showWords && caption && (
        <div aria-hidden="true" className="absolute inset-x-0 bottom-0 flex h-[50px] flex-col items-center justify-center px-3 text-center">
          <p key={caption.main} className="text-[15px] motion-safe:animate-fade-in leading-5 text-brand-primary">{caption.main}</p>
          <p className="h-4 text-xs leading-4 text-brand-muted">
            {caption.legend ? <Legend /> : caption.detail}
          </p>
        </div>
      )}
      <div ref={border} aria-hidden="true" className="pointer-events-none absolute inset-0"
        style={{ boxShadow: `inset 0 0 0 8px ${FALLBACK_HEX}`, opacity: 0 }} />
    </div>
  );
}

function Legend() {
  const dot = "mr-1 inline-block h-2 w-2 rounded-full border border-current align-[0px]";
  return (
    <span className="inline-flex gap-3 whitespace-nowrap">
      <span><i className={`${dot} bg-current`} />your question</span>
      <span><i className={dot} style={{ background: "color-mix(in srgb, currentColor 40%, transparent)" }} />imagined passages</span>
      <span><i className={dot} />keywords</span>
    </span>
  );
}
