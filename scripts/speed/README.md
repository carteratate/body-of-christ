# Speed bench

Measures how long readers wait, on a private copy of the site: the real code in a production
build and a local database. `stack.sh` points everything at this machine. No search can run: every model key is a dummy.

| File | What it does |
|---|---|
| `stack.sh <checkout> <port> [build\|start\|stop]` | Serves one checkout at `https://localhost:<port>` (HTTP/2, as Vercel does) |
| `try.sh <checkout> <port> <name> [options]` | Builds, serves and measures it |
| `measure.mjs --base <url>` | Opens 18 pages and makes the common moves on a simulated phone (4x slower processor, 10 Mbps, 100 ms) and laptop |
| `same.mjs <url A> <url B> [--webkit]` | Compares pictures, text and errors of two copies, both themes, phone and laptop |
| `slow.mjs <url>` | Opens every page and makes every move with the page, its code or its data held back, and marks (`!!`) any wait with no loading screen |
| `js.mjs <checkout> <url> <path ...>` | The scripts a page's HTML asks for, with their sizes |
| `seed.sql`, `auth-stub.mjs`, `front.mjs` | Made-up accounts, a stand-in for Supabase sign-in, the HTTP/2 front |

To compare a change, serve the base in a second worktree on a port at least 3 away (each copy takes three) and give both the same
`measure.mjs` options, one after the other, with no tests or builds running. `main` is the time
to the main content or to the end of the move, the median of `n` tries in ms; `lo` and `hi` are
the fastest and slowest. A gain smaller than that spread is not a gain yet. `inp` is the slowest
answer to a tap or key, `long` the longest block, `js0` the KB of JavaScript before the page has
loaded.

## Database

PostgreSQL 17 on port 55432, database `tc`, with every migration in `supabase/migrations` applied,
then the corpus tables (`corpus_genres`, `corpus_forms`, `documents`, `document_chapters`,
`document_contents`, `document_works`, `corpus_tombstones`, and `chunks` for the documents you
open) copied over one read-only connection, then the made-up accounts:

    psql -h 127.0.0.1 -p 55432 -U postgres tc -f scripts/speed/seed.sql

It replaces every account in the database it runs on, and stops unless that is `tc`. Never copy
a reader's data.

State (results, pictures, process ids) is kept in `~/.t3/speed`, or `SPEED_STATE`. `stack.sh`
makes a certificate there the first time. `stop` leaves the sign-in stand-in running, since every
copy shares it: `kill $(cat ~/.t3/speed/auth.pid)`.

`measure.mjs --guest-only` opens the signed-out pages alone and needs no local sign-in. Do not
point it at the live site for more than a visit or two.

WebKit needs system libraries. Where they cannot be installed, set `WEBKIT_RUN` to a wrapper
that starts it with its own copies.

CI does not run this: times depend on the machine. It runs `scripts/check_page_size.mjs`.
