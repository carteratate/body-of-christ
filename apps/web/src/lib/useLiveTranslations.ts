import { useEffect, useState } from "react";
import { getBibleTranslations } from "./api";

// This page load's last answer, so the caret does not blink each time the search page opens.
let lastAnswer: readonly string[] | null = null;

/** The translations the API can search now; null until it says, or when it cannot. */
export function useLiveTranslations(): readonly string[] | null {
  const [live, setLive] = useState(lastAnswer);
  useEffect(() => {
    let shown = true;
    getBibleTranslations().then((answer) => {
      lastAnswer = answer;
      if (shown) setLive(answer);
    }, () => { /* the pill stays as it is without a choice */ });
    return () => { shown = false; };
  }, []);
  return live;
}

export function __forgetLiveTranslationsForTests(): void {
  lastAnswer = null;
}
