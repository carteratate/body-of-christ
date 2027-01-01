"use client";

import { useRef, type KeyboardEvent, type RefObject } from "react";

import { BIBLE_TRANSLATIONS } from "@/lib/bible-translations";
import type { CollectionMeta } from "@/lib/collections";
import { CollectionPanel } from "./CollectionPanel";
import styles from "./CollectionPanel.module.css";

const NEXT = new Map([["ArrowDown", 1], ["ArrowRight", 1], ["ArrowUp", -1], ["ArrowLeft", -1]]);

/**
 * Which Bible to search, in the Bible pill's panel. One is always chosen, and choosing
 * another switches to it: a radio group, so Tab stops once at the chosen one and the
 * arrow keys move the choice.
 */
export function TranslationChoice({ collection, anchor, chosen, onChoose, onClose }: {
  collection: CollectionMeta;
  anchor: RefObject<HTMLElement | null>;
  chosen: string;
  onChoose: (translation: string) => void;
  onClose: () => void;
}) {
  const radios = useRef<(HTMLButtonElement | null)[]>([]);

  function handleKeyDown(event: KeyboardEvent, index: number) {
    const step = NEXT.get(event.key);
    if (step === undefined) return;
    event.preventDefault();
    const next = (index + step + BIBLE_TRANSLATIONS.length) % BIBLE_TRANSLATIONS.length;
    onChoose(BIBLE_TRANSLATIONS[next].value);
    radios.current[next]?.focus();
  }

  return (
    <CollectionPanel collection={collection} anchor={anchor} onClose={onClose}>
      <div role="radiogroup" aria-label="Translation">
        <div className={styles.section}>
          <span className={styles.heading} aria-hidden>Translation</span>
        </div>
        {BIBLE_TRANSLATIONS.map(({ value, label }, index) => (
          <div key={value} className={styles.row}>
            <button
              ref={(element) => { radios.current[index] = element; }}
              type="button"
              role="radio"
              aria-checked={value === chosen}
              tabIndex={value === chosen ? 0 : -1}
              className={styles.option}
              onClick={() => onChoose(value)}
              onKeyDown={(event) => handleKeyDown(event, index)}
            >
              <span className={`${styles.box} ${styles.round}`} aria-hidden>
                {value === chosen && <span className={styles.pip} />}
              </span>
              <span className={styles.label}>{label}</span>
            </button>
          </div>
        ))}
      </div>
    </CollectionPanel>
  );
}
