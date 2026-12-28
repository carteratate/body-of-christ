# apps/web — frontend rules

Repo-wide invariants live in `/CLAUDE.md` at the root. This file covers what bites you
inside `apps/web`.

## Networking

- **Never call the API host from the browser.** Every request goes through the Vercel
  proxy at `src/app/v1/[...path]/route.ts`, which adds `x-internal-secret` server-side.
- **`const API_URL = ""` in `src/lib/api.ts` is correct.** The empty string forces
  relative `/v1/...` paths into the proxy. Do not "fix" it to read an env var.
- **`NEXT_PUBLIC_API_URL` does not route anything.** It is read only by
  `next.config.ts`, for the CSP `connect-src` header.
- No database SDK in the frontend, ever. (Root §1)

## The three modules that own behavior

Reach for these before writing new state handling — each is the single owner of its
concern, and duplicating it in a component is the usual way this codebase regresses.

| Concern | Owner | Don't |
|---|---|---|
| SSE decoding | `src/lib/search-stream.ts` | Add a second decoder, or parse events in a component. Add a new event field here **once**. |
| Search + restore lifecycle | `src/lib/search-experience/` | Put AbortControllers, run generations, stream buffers, terminal flags, or animation timers in `SearchPage.tsx`. |
| Draft collection rules, and genre/issuer (5.1a) and work selections | `src/lib/search-draft.ts` | Send a number of passages: the site picks it (root §6). |
| Collection keys, old and new (5.1b) | `src/lib/collections.ts` (`canonicalCollectionKey`, `getCollectionMeta`), `src/lib/collection-scopes.ts` (`canonicalSearchFilters`) | Send an old key (`encyclicals`, `canon-law`, `medieval`) to the API, which ignores it since 5.1b.4. A key read from the browser's own storage can still be old: translate it first. |

`src/lib/collection-scopes.json`, the genres, issuers and works each narrowable collection
offers, is generated from `datapipeline/registry/works.json` by its test.

## Search runtime (`src/lib/search-experience/`)

`createSearchExperience()` in `runtime.ts` is the one owner of the search and restore
lifecycle, exposed as `read`, `subscribe` and `send`. Everything external is an injected port
(wiring in `useSearchPageExperience.ts`). `SearchPage.tsx` renders snapshots and forwards
commands; draft controls, result filtering and DOM measurement stay in the page, and Next
routing and React stay outside the runtime.

- `LoadingAnimation` owns visual timing and emits semantic milestones (`filters-ready`,
  ready-to-reveal, fade-complete). Passages stay buffered until ready-to-reveal. Add no
  page-side timer.
- **The signed-in runtime outlives the page.** `AppShell` holds it in
  `searchExperienceSlot`, so leaving `/search` does not abort a search or its explanations.
  `SearchPage` reattaches on mount and sends `resume-presentation`. New Search resets it
  through `AppShell.newSearch`; sign-out and `AppShell` unmount dispose it. The guest runtime
  lives and dies with the page. Every guest search whose results were shown is also kept in
  localStorage (`theocorpus-guest-search:` keys, tagged with a hash of the guest session, 30
  days, cleared on claim): the guest sidebar's Search History reopens one with
  `open-guest-search`, which spends no trial search, and the guest Library opens their
  documents.
- **`/search?restore=<id>` names what the page holds** (`routeSearchId` in `view.ts`). The
  page rewrites it once a live search is saved and drops it while a new one runs, keeping
  Next's history state (`__NA`) so Next does not sync it: a synced write dispatches a router
  restore that cancels any navigation in flight. `useSearchParams` therefore misses these
  writes; compare against `location`, and don't read `?restore=` as "came from History". A
  `restore` of the search the runtime already holds is a no-op.

## Search stream (`src/lib/search-stream.ts`)

- An empty corpus result is a `done` whose outcome is `no_candidates` (the decoder also reads a
  legacy `done` with no outcome and zero results that way). An error is not a no-results
  screen.
- Explanations (`explanation_delta`) arrive after `done` for a signed-in search and before
  it for a guest one, after `results_ready` (root §5); both are normal.
- `onDone`'s `persisted: false` means the results are usable but not saved to history.
  `deliveryOutcome` says when a list holds only the closest matches (`minimum_floor`). A search
  restored from when readers chose 3, 4 or 5 per collection has none; a restored search for 10 may lack it too (an older or a claimed guest
  search), which the runtime marks `historicalOutcomeUnknown`. Neither is a failure.
- Pass an `AbortController.signal` and abort when the owning runtime is disposed: page
  unmount for the guest runtime, `AppShell` (sign-out, unmount, New Search) for the signed-in
  one.

## AppContext

`AppShell` provides it (`useAppContext()`); **every authenticated page must be wrapped in
`AppShell`**, and `GuestShell` supplies the guest equivalent.

- **`clearPendingSearch(expectedId)` is generation-guarded:** it no-ops when the id does not
  match the current pending entry, so a stale aborted run cannot clear its replacement's
  row. Always pass the owning entry's id.
- **Search defaults are saved by `AppShell`** (`lib/useSearchDefaults.ts`), one writer per
  signed-in account, so saves stay in order across page visits. A page calls
  `saveSearchDefault`, which updates `preferences` at once. Never put a whole
  `/v1/preferences` answer into `setPreferences`: it can be older than a save still waiting.
  Merge the field you changed.
- `activeSearchId` (History's "Current" marker) is derived (`currentSearchId` in
  `search-experience/view.ts`), never set by hand.


## Shells and routes

`src/components/layout/AuthenticatedRouteShell.tsx` picks between `AppShell`
(authenticated) and `GuestShell` by matching the pathname against its own
`AUTHENTICATED_ROUTES` list; the guest prefixes (`/guest`, `/search/guest`,
`/reader/guest`) take `GuestShell`. **A new authenticated route must be added to that list,
or it renders bare, without `AppShell` and its context.**

Authenticated pages live at the bare path; the guest mirror is a sibling under
`/guest/`, `/search/guest` or `/reader/guest/`. They share components via an `isGuest` prop rather than
forking — update both together.

## Navigation feedback

Every route is dynamic, so a click shows the destination's `loading.tsx` at once only
if that route was prefetched. For links in lists and cards use `IntentLink`
(`src/components/common/NavPending.tsx`): it prefetches on hover or keyboard focus,
never on sight (a viewport prefetch per row is a middleware run and server render each)
and **never on press** — a prefetch still in flight when the click lands makes that
navigation slower than none (measured in `src/lib/useIntentPrefetch.ts`). Put
same-tab-only side effects in `onNavigate`, which a cmd/ctrl-click never calls. A
navigation that must stay a button uses `usePendingNavigation` and renders
`NavPendingBar`.

## Styling

Tokens are defined in `src/app/globals.css` under `@theme`. Use the Tailwind `brand`
namespace (`bg-brand-surface`, `text-brand-muted`, …) and `var(--color-collection-*)`
for collection accents.

**No hardcoded hex in components.** Two themes are selected by `data-theme` on `<html>`
— any new color must be added to **both** theme blocks.

`brand-muted` (secondary text) must read at WCAG 4.5:1 on every collection card tint
(`rgba(<collection>, 0.32)` over `brand-bg`) and on `brand-bg` and `brand-surface` in both
themes (`src/app/globals.contrast.test.ts` checks it).

The heading font is `font-brand` (Judson, set in capitals): use the class, never an inline
`fontFamily`. Cinzel was removed and must not come back.

## CSP (`next.config.ts`)

- `script-src` and `default-src` are omitted on purpose: Next.js hydration needs
  `unsafe-inline` until nonce-based CSP lands. **Never add `unsafe-eval`.**
- `connect-src` must keep PostHog's US hosts (`us.i.posthog.com`, `us-assets.i.posthog.com`);
  allowing only the legacy `app.posthog.com` blocks every event.

## Before you commit

```bash
npm run lint    # baseline is ZERO errors; leave no new warnings in files you touch
npm test        # vitest run
npm run build
```

Test the search runtime through its `read`/`subscribe`/`send` interface with scripted
in-memory adapters, never private reducer state. Test `src/lib/search-draft.ts`'s transition
rules directly.

## Not product surface

`src/app/chat/` only redirects old links to `/search`, and `src/app/onboarding-preview/`
is a development-only preview that 404s in production.
