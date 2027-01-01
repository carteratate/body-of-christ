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
  It holds the anonymous IDs and no URL: referrer and campaign storage are off, and
  `guardPersistedState` rewrites the session's stored entry URL and referrer to a route
  template and an origin, stops the SDK storing a search engine's keywords, and removes
  `$initial_person_info` left by older builds.
- Never sent: query text, passage or document text, notes, document IDs, emails, user
  IDs, tokens, query strings, full referrer URLs, page titles. Every property is a value
  from a closed set, a flag or a bounded count.
- What leaves is an allowlist (`beforeSend`): only the events below and `$pageview`,
  carrying only their declared properties, our two super properties, and a short list
  of SDK fields PostHog needs (IDs, time, library, browser, OS, device, screen, host,
  referring host). No person properties. Paths are route templates: a known page's
  path, `/reader/[id]` or `/reader/guest/[id]`, else `/other`.
- Off in code and in the project: autocapture, session replay, heatmaps, dead clicks,
  exceptions, web vitals, page-leave, surveys, PostHog's own campaign parameters, and
  feature flags (the `/flags` request is not an event, so it would bypass the allowlist
  and carry the full landing URL and referrer).
- Attribution is passive. Nothing on the site asks how a visitor found TheoCorpus.

## Super properties (on every event)

| Property | Values | Set by |
|---|---|---|
| `internal` | `true` / `false` | `?internal=1` marks the browser internal for good, `?internal=0` clears it; every other browser is `false` |
| `campaign` | slug | the first allowlisted `?ref=` (else `utm_campaign`) this browser arrived with: lowercase letters, digits and hyphens, at least one letter, at most 40 characters; anything ID-like is refused (a UUID, 8+ hex characters with a digit, 5+ digits in a row; a year like `parish-2026` is fine) |

Both parameters (and every `utm_*`) are removed from the address bar on arrival,
before PostHog starts. The middleware carries them, validated, through its redirects
(a signed-in visit to `/?internal=1` lands on `/search?internal=1`).
`$referring_domain` is the linking site's host only.

## Events

Audience is `guest` or `signed_in`.

| Event | Properties | When |
|---|---|---|
| `$pageview` | path only | every route change |
| `search_started` | audience, collections, collection_count, narrowed, guest_search_number | a submitted search begins (never a restore, a reload of guest results, or a return to a held search) |
| `search_completed` | audience, outcome, result_count, collection_count, wait_ms, guest_search_number | the stream finished |
| `search_failed` | audience, error_type, after_results, guest_search_number | it failed (once per search), including a guest search the server refused for the used-up trial (`trial_exhausted`) |
| `search_results_revealed` | audience, result_count, wait_ms, guest_search_number | passages first shown (the fade's start), once per run; only when there are passages. A guest's can come before `search_completed` |
| `suggested_query_clicked` | audience, suggestion_index | a suggestion chip (its position, not its words) |
| `passage_expanded` | audience, collection, rank, example | a result card opened, once per card; `example: true` on a curated example's card |
| `explanation_opened` | audience | "Why this is relevant" opened, once per opened card |
| `passage_copied` | audience, collection, example | copy succeeded |
| `passage_saved` / `passage_unsaved` | audience, collection, rank | bookmark (signed in, after the API succeeds) or trial save (guest) |
| `document_opened` | audience, collection, surface, example | Open in Context, or a saved passage's link |
| `example_viewed` | slug, available, passage_count | the curated example page loaded (`available: false` when the API had none to show) |
| `example_search_started` | slug | "Try Your Own Search" on the example page |
| `external_source_opened` | audience, surface | "Read the full text at the source" |
| `library_searched` | audience, has_results | once per Library visit, after typing settles |
| `signup_prompt_shown` / `signup_prompt_clicked` | reason | the guest signup dialog |
| `signup_completed` | method | the auth callback saw a new account's first sign-in (`last_sign_in_at` within a minute of the email confirmation, or of `created_at` for Google; a later sign-in never counts; signing out and back in within that minute can count twice) and left the method in a short-lived cookie; or an email signup signed in at once |
| `guest_claim_succeeded` / `guest_claim_failed` | reason (failed) | the claim moved trial work into the account (a repeat claim that moved nothing is not counted) |
| `collection_toggled`, `navigation_selected`, `history_restored`, `search_deleted`, `feedback_submitted`, `rate_limit_hit`, `error_occurred` | closed sets | as named |

## Funnels and reports to build in PostHog

Filter every insight on `internal = false`.

- **Acquisition:** unique browsers with `$pageview`, broken down by `campaign` and
  `$referring_domain`.
- **First use (guest):** `$pageview` path `/` → `$pageview` path `/search/guest` →
  `search_started` (guest) → `search_results_revealed` (the milestone: passages on
  screen). Report `search_completed` separately: for guests it can come after the
  reveal, while explanations stream. Wait: median `wait_ms` on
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
- **Question pages:** `$pageview` path `/` → `example_viewed` (`available = true`) →
  `example_search_started` → `search_started` (guest, `guest_search_number = 1`), by `slug`,
  the question's permanent ID (never question text). The names are from when there was one
  such page, "Try an Example" at `/guest/example`. A question page sends no `search_*`
  event; its card engagement carries `example: true`, so exclude `example = true` to keep
  the passage-engagement funnel to real searches.
  The numbers break where the page moved to `/questions/…`: since then visitors also come
  from Google, shared links and their own history, signed in or not, and find 10 passages,
  not 6. To compare with before, keep `audience = guest` (absent on older events) and
  sessions with `$session_entry_pathname = "/"`. Page views moved from `/guest/example` to
  `/questions/[question]`.
