# Product analytics

PostHog (US cloud), production only. The code is `apps/web/src/lib/analytics.ts`: it
starts PostHog, declares every event and the only properties each may carry, and drops
anything else before it is sent. The search funnel's events come from
`apps/web/src/lib/search-experience/analytics.ts`, which watches the search runtime's
snapshots.

## Privacy rules (Carter, 16 Dec 2026)

- No `identify`, ever. Events stay on PostHog's anonymous browser ID. Signups and guest
  claims are events on that ID, so "retention" means "this browser came back".
- PostHog's first-party cookie stays; no consent banner. The privacy page discloses it.
- Never sent: query text, passage or document text, notes, document IDs, emails, user
  IDs, tokens, query strings, full referrer URLs, page titles. Every property is a value
  from a closed set, a flag or a bounded count. Page paths have IDs replaced with
  `[id]` (`/reader/guest/[id]`).
- Off in code and in the project: autocapture, session replay, heatmaps, dead clicks,
  exceptions, web vitals, page-leave, surveys, PostHog's own campaign parameters.
- Attribution is passive. Nothing on the site asks how a visitor found TheoCorpus.

## Super properties (on every event)

| Property | Values | Set by |
|---|---|---|
| `internal` | `true` / `false` | `?internal=1` marks the browser internal for good, `?internal=0` clears it; every other browser is `false` |
| `campaign` | slug | the first allowlisted `?ref=` (else `utm_campaign`) this browser arrived with: lowercase letters, digits and hyphens, at least one letter, at most 40 characters |

Both parameters (and every `utm_*`) are removed from the address bar on arrival.
`$referring_domain` is the linking site's host only.

## Events

Audience is `guest` or `signed_in`.

| Event | Properties | When |
|---|---|---|
| `$pageview` | path only | every route change |
| `search_started` | audience, collections, collection_count, quota, focused, narrowed, guest_search_number | a submitted search begins (never a restore, a reload of guest results, or a return to a held search) |
| `search_completed` | audience, outcome, result_count, quota, focused, collection_count, wait_ms, guest_search_number | the stream finished |
| `search_failed` | audience, error_type, after_results, guest_search_number | it failed (once per search) |
| `search_results_revealed` | audience, result_count, wait_ms, guest_search_number | passages shown after the animation |
| `suggested_query_clicked` | audience, suggestion_index | a suggestion chip (its position, not its words) |
| `passage_expanded` | audience, collection, rank | a result card opened, once per card |
| `explanation_opened` | audience | "Why this is relevant" opened, once per opened card |
| `passage_copied` | audience, collection | copy succeeded |
| `passage_saved` / `passage_unsaved` | audience, collection, rank | bookmark (signed in) or trial save (guest) |
| `document_opened` | audience, collection, surface | Open in Context, or a saved passage's link |
| `external_source_opened` | audience, surface | "Read the full text at the source" |
| `library_searched` | audience, has_results | once per Library visit, after typing settles |
| `signup_prompt_shown` / `signup_prompt_clicked` | reason | the guest signup dialog |
| `signup_completed` | method | a new account's first signed-in load in this browser (created under 30 min ago) |
| `guest_claim_succeeded` / `guest_claim_failed` | reason (failed) | guest work moved into the account |
| `collection_toggled`, `quota_changed`, `navigation_selected`, `history_restored`, `search_deleted`, `feedback_submitted`, `rate_limit_hit`, `error_occurred` | closed sets | as named |

## Funnels and reports to build in PostHog

Filter every insight on `internal = false`.

- **Acquisition:** unique browsers with `$pageview`, broken down by `campaign` and
  `$referring_domain`.
- **First use (guest):** `$pageview` path `/` → `$pageview` path `/search/guest` →
  `search_started` (guest) → `search_completed` with result_count > 0 →
  `search_results_revealed`. Wait: median `wait_ms` on `search_completed` and
  `search_results_revealed`.
- **Passage engagement:** of browsers with `search_results_revealed`, share with
  `passage_expanded`, `explanation_opened`, `document_opened`, `external_source_opened`,
  `passage_copied`, `passage_saved`.
- **Guest progression:** `search_started` (guest) by `guest_search_number` 1, 2, 3.
- **Account conversion:** `signup_prompt_shown` → `signup_prompt_clicked` →
  `signup_completed` → `guest_claim_succeeded`, broken down by prompt `reason`.
- **Library:** browsers with `$pageview` on `/sources` or `/guest/sources`, and
  `library_searched` by `has_results`.
- **Retention:** PostHog retention on `$pageview`, day 1, 7 and 30.
- **Curated example:** not built yet. When it is, it needs its own events
  (`example_viewed`, and the step from it to a first own search) and must not send
  `search_started`.
