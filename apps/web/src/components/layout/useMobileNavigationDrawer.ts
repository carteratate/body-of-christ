"use client";

import { useCallback, useEffect, useState } from "react";

const DEFAULT_TRIGGER_ID = "mobile-nav-trigger";

/** The mobile menu's state for both shells. Closing returns focus to the trigger that opened it. */
export function useMobileNavigationDrawer() {
  const [open, setOpen] = useState(false);
  const [triggerId, setTriggerId] = useState(DEFAULT_TRIGGER_ID);
  const close = useCallback(() => setOpen(false), []);
  const openMenu = useCallback((id = DEFAULT_TRIGGER_ID) => {
    setTriggerId(id);
    setOpen(true);
  }, []);

  // Close on resize to desktop
  useEffect(() => {
    const mql = window.matchMedia("(min-width: 768px)");
    function handleChange(e: MediaQueryListEvent) {
      if (e.matches) setOpen(false);
    }
    mql.addEventListener("change", handleChange);
    return () => mql.removeEventListener("change", handleChange);
  }, []);

  useEffect(() => {
    if (!open) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const drawer = document.getElementById("mobile-nav-drawer");
    const focusables = drawer?.querySelectorAll<HTMLElement>('a[href], button:not([disabled])');
    focusables?.[0]?.focus();

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        close();
        return;
      }
      if (event.key !== "Tab" || !drawer) return;
      const items = Array.from(drawer.querySelectorAll<HTMLElement>('a[href], button:not([disabled])'));
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", handleKeyDown);
      (document.getElementById(triggerId) ?? document.getElementById(DEFAULT_TRIGGER_ID))?.focus();
    };
  }, [close, open, triggerId]);

  return { open, openMenu, close };
}
