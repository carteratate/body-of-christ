// The raised hover shared by clickable cards and rows (Search History, Continue Reading,
// Library rows, document sections): on hover and keyboard focus, a darker surface plus
// shadow-lift's soft shadow and hairline edge. outline-hidden keeps a focus outline in
// forced-colors mode. Use with a bg-brand-surface (or similar) resting background.
export const LIFT =
  "transition-[background-color,box-shadow] duration-200 hover:bg-brand-surface-hover hover:shadow-lift focus-visible:bg-brand-surface-hover focus-visible:shadow-lift focus-visible:outline-hidden";

// The same raise for a gold (bg-brand-accent) button: on hover and keyboard focus the gold
// brightens toward white instead of darkening, and gains the same shadow-lift. Pressed, it
// settles back onto the page (resting gold, no shadow); a disabled button never raises.
// Only background and shadow animate: nothing moves, scales or fades. It sets no outline,
// so a button keeps its own focus ring (ring-* composes with the shadow).
export const GOLD_LIFT =
  "transition-[background-color,box-shadow] duration-200 hover:bg-brand-accent-hover hover:shadow-lift focus-visible:bg-brand-accent-hover focus-visible:shadow-lift active:bg-brand-accent active:shadow-none disabled:bg-brand-accent disabled:shadow-none";
