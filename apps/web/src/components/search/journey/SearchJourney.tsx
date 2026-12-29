"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { FALLBACK_HEX, getCollectionMeta } from "@/lib/collections";
import type { SearchStep } from "@/lib/search-progress";
import { arrivedBy } from "./events";
import { draw, sceneFor, type Ink, type JourneyLook, type Scene } from "./draw";
import type { Size } from "./layout";
import { FADE, edge, pictureTime, planFor, revealAt, type Plan } from "./schedule";
import { captionFor } from "./story";

export const DEFAULT_LOOK: JourneyLook = { widths: "gentle", words: true, logo: false, collections: "cards" };

interface Props {
  /** The steps so far, oldest first. Later ones may be added; none is used before its `at`. */
  events: readonly SearchStep[];
  /** Seconds since the search began. Left out, the component keeps real time itself. */
  clock?: () => number;
  look?: JourneyLook;
  /** Follow the reader's reduced-motion setting unless told. */
  still?: boolean;
  onFiltersReady?: () => void;
  onReadyToShow?: () => void;
  onFadeComplete?: () => void;
  /** Size of the question's bubble, top right, which the picture keeps clear of. */
  reservedTopRight?: Size | null;
}

function readInk(element: HTMLElement): Ink {
  const style = getComputedStyle(element);
  const token = (name: string) => style.getPropertyValue(name).trim();
  const text = token("--color-brand-primary");
  const ground = token("--color-brand-bg");
  const light = document.documentElement.dataset.theme === "light";
  return { text, ground, light, muted: token("--color-brand-muted"), onColour: light ? text : ground, font: style.fontFamily, logo: null };
}

export function SearchJourney(props: Props) {
  const box = useRef<HTMLDivElement>(null);
  const base = useRef<HTMLCanvasElement>(null);
  const top = useRef<HTMLCanvasElement>(null);
  const border = useRef<HTMLDivElement>(null);
  const latest = useRef(props);
  useLayoutEffect(() => { latest.current = props; });
  // React renders only when the words change, a handful of times in a search.
  const [caption, setCaption] = useState("");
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
    // The results are shown when this says so. A browser that cannot draw still gets them.
    let drawable = Boolean(under && over);
    let fresh = true; // the lower layer must be painted again

    let ink: Ink;
    const dress = () => {
      const next = readInk(element);
      ink = next;
      fresh = true;
      const logo = new Image();
      logo.onload = () => { if (ink === next) ink = { ...next, logo }; };
      logo.src = `/query-logo-classical-serif-${next.light ? "light" : "dark"}.png`;
    };
    dress();
    const themes = new MutationObserver(dress);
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
    let plan: Plan = planFor(arrivedBy([], 0));
    let made = "";
    let madeFrom: readonly SearchStep[] | null = null;
    let said = "";
    let rested = false;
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
      border.current!.style.opacity = String(edge(plan, time));

      if (scene && gone < 1) {
        if (drawable) {
          try {
            for (const ctx of [under!, over!]) ctx.setTransform(density, 0, 0, density, 0, 0);
            rested = draw(under!, over!, fresh || !rested || still !== calm, scene, plan, time, now, ink, still);
          } catch (error) {
            drawable = false;
            console.error("The search animation stopped drawing.", error);
          }
        }
        fresh = false;
        calm = still;
        const next = captionFor(scene, plan, time);
        if (next !== said) { said = next; setCaption(next); }
      }
      if (gone === 1 && said) { said = ""; setCaption(""); }
      if (reveal !== null && now >= reveal && !ready) { ready = true; p.onReadyToShow?.(); }
      if (gone === 1 && !faded) { faded = true; p.onFadeComplete?.(); }
    };
    frame = requestAnimationFrame(tick);
    return () => { cancelAnimationFrame(frame); sizes.disconnect(); themes.disconnect(); };
  }, []);

  const started = props.events.find((e) => e.type === "started");
  const names = started?.collections.map((key) => getCollectionMeta(key)?.label ?? key).join(", ");
  return (
    <div ref={box} className="absolute inset-0 z-10 bg-brand-bg" data-still={props.still ?? reducedMotion}>
      <canvas ref={base} aria-hidden="true" className="absolute inset-0 h-full w-full" />
      <canvas ref={top} aria-hidden="true" className="absolute inset-0 h-full w-full" />
      <p role="status" className="sr-only">
        {caption.startsWith("Searching") ? `Searching in ${names}…` : caption}
      </p>
      <div ref={border} aria-hidden="true" className="pointer-events-none absolute inset-0"
        style={{ boxShadow: `inset 0 0 0 8px ${FALLBACK_HEX}`, opacity: 0 }} />
    </div>
  );
}
