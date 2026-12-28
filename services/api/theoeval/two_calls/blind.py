"""Carter's own reading: twelve searches, two unlabelled lists each, left / right / no difference.

The page never holds which setup is on which side. The sides come from a seed and are put back
together only by ``tally``. A choice is saved the moment it is made and can be changed.
"""

from __future__ import annotations

import html
import json
import random
import re
from collections import Counter
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from theoeval.artifacts import atomic_write_text
from theoeval.final_selection.freeze import experiment_dir
from theoeval.two_calls import confirm
from theoeval.two_calls.study import A, B

NAMES = {"bible": "Bible", "catechism": "Catechism", "summa": "Summa Theologiae", "papal": "Papal documents", "councils": "Councils",
         "church-fathers": "Church Fathers", "theologians": "Theology & Spirituality", "church-law": "Church law", "roman-curia": "Roman Curia"}
CHOICES = ("left", "right", "same")


def chosen(lists: Mapping[str, Mapping[str, list[str]]]) -> list[str]:
    """Six wide searches and six narrow ones, by seed, in a seeded order. Two equal lists cannot be compared, so the next one takes the place."""
    rng, out = random.Random("exp011:blind"), []
    for narrow in (False, True):
        some = sorted(k for k in lists if k.endswith(".narrow") == narrow)
        rng.shuffle(some)
        out += [k for k in some if lists[k][A] != lists[k][B]][:6]
    rng.shuffle(out)
    return out


def left(key: str) -> str:
    return random.Random(f"exp011:side:{key}").choice((A, B))


def answers_path(home: Path | None) -> Path:
    return experiment_dir(home, "blind.json", experiment=confirm.EXPERIMENT)


def saved(home: Path | None) -> dict[str, dict[str, str]]:
    p = answers_path(home)
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def tally(home: Path | None, keys: list[str]) -> dict[str, int] | None:
    """How often he preferred each setup, or None until he has read all of them."""
    got = saved(home)
    if any(k not in got for k in keys):
        return None
    out: Counter[str] = Counter()
    for k in keys:
        side = got[k]["choice"]
        out["same" if side == "same" else left(k) if side == "left" else ({A, B} - {left(k)}).pop()] += 1
    return dict(out)


def _text(s: str) -> str:
    s = html.escape(re.sub(r"\{\{v:(\d+)\}\}", r"[\1] ", s))
    return "".join(f"<p>{p}</p>" for p in re.split(r"\n\s*\n", s) if p.strip())


def _list(f: Any, shown: list[str]) -> str:
    out = []
    for n, i in enumerate(shown, 1):
        c = f.chunk(i)
        who = f"{c.author} · " if c.author else ""
        out.append(f'<details><summary><b>{n}. {html.escape(who + str(c.reference or c.document_title))}</b>'
                   f'<span class="w">{html.escape(NAMES.get(str(c.collection), ""))}</span>'
                   f'<span class="s">{html.escape(re.sub(r"{{v:[0-9]+}}", "", c.content)[:230])}…</span></summary>{_text(c.content)}</details>')
    return "".join(out)


def page(plan: confirm.Plan, lists: Mapping[str, Mapping[str, list[str]]], keys: list[str], n: int, got: Mapping[str, Any]) -> str:
    k = keys[n]
    f, mine = plan.frozen[k], got.get(k, {})
    first = left(k)
    sides = [first, ({A, B} - {first}).pop()]
    where = "all nine collections" if len(f.collections) == 9 else ", ".join(NAMES[c] for c in f.collections)
    cols = "".join(f'<section id="{s}" class="{"on" if s == "L" else ""}"><h2>{name} list</h2>{_list(f, lists[k][a])}</section>'
                   for s, name, a in zip("LR", ("Left", "Right"), sides))
    nav = "".join(f'<a href="/{i}" class="{"here" if i == n else "done" if x in got else ""}">{i + 1}</a>' for i, x in enumerate(keys))
    buttons = "".join(f'<button name="choice" value="{v}" class="{"mine" if mine.get("choice") == v else ""}">{t}</button>'
                      for v, t in (("left", "Left is better"), ("same", "No difference"), ("right", "Right is better")))
    left_to_do = sum(x not in got for x in keys)
    state = "All twelve are done. Thank you: tell Claude, and you'll get the results." if not left_to_do else f"{left_to_do} of {len(keys)} left."
    return f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Which list is better?</title>
<style>:root{{color-scheme:light dark}}body{{font:16px/1.5 system-ui,sans-serif;margin:0 auto;max-width:1200px;padding:12px 12px 230px}}h1{{font-size:1.25rem;margin:.6em 0 .2em}}
h2{{font-size:1rem}}nav{{display:flex;flex-wrap:wrap;gap:6px}}nav a{{min-width:40px;line-height:40px;text-align:center;border:1px solid #8888;border-radius:8px;text-decoration:none;color:inherit}}
nav a.done{{background:#3a83}}nav a.here{{outline:2px solid}}details{{border:1px solid #8886;border-radius:10px;padding:10px;margin:8px 0;overflow-wrap:anywhere}}summary{{cursor:pointer;list-style:none}}
.w,.s{{display:block;font-size:.88rem;opacity:.8}}details[open] .s{{display:none}}.tabs{{position:sticky;top:0;display:flex;gap:8px;background:Canvas;padding:8px 0;z-index:1}}
button{{font:inherit;padding:11px 6px;border-radius:10px;border:1px solid #888;flex:1;background:Canvas;color:CanvasText}}button.mine,.tabs button.on{{background:#2563eb;color:#fff}}
form{{position:fixed;bottom:0;left:0;right:0;background:Canvas;border-top:1px solid #8888;padding:10px 12px}}form div{{display:flex;gap:8px;max-width:1200px;margin:auto}}
textarea{{font:inherit;width:100%;box-sizing:border-box;margin-bottom:8px;border-radius:8px}}section{{display:none}}section.on{{display:block}}
@media(min-width:900px){{main{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}section{{display:block}}.tabs{{display:none}}}}</style>
<nav>{nav}</nav><p>{state}</p><h1>{html.escape(f.question)}</h1><p>Searched: {where}. Two lists for the same search. Which one would you rather have been given?
Tap a passage to read it whole. You can change an answer later.</p>
<div class="tabs"><button type="button" class="on" data-s="L">Left list</button><button type="button" data-s="R">Right list</button></div><main>{cols}</main>
<form method="post" action="/{n}"><textarea name="note" rows="2" placeholder="Why? (optional)">{html.escape(mine.get("note", ""))}</textarea><div>{buttons}</div></form>
<script>document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{{document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id===b.dataset.s));
document.querySelectorAll('.tabs button').forEach(x=>x.classList.toggle('on',x===b));scrollTo(0,document.querySelector('main').offsetTop-60)}})</script>"""


def server(plan: confirm.Plan, lists: Mapping[str, Mapping[str, list[str]]], port: int, host: str = "0.0.0.0") -> ThreadingHTTPServer:
    keys = chosen(lists)

    class Handler(BaseHTTPRequestHandler):
        def _n(self) -> int | None:
            s = self.path.strip("/").split("?")[0]
            if not s:
                return next((i for i, k in enumerate(keys) if k not in saved(plan.home)), 0)
            return int(s) if s.isdigit() and int(s) < len(keys) else None

        def _send(self, code: int, body: str = "", to: str | None = None) -> None:
            raw = body.encode()
            self.send_response(code)
            if to:
                self.send_header("Location", to)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            n = self._n()
            self._send(404, "Not found") if n is None else self._send(200, page(plan, lists, keys, n, saved(plan.home)))

        def do_POST(self) -> None:  # noqa: N802
            from urllib.parse import parse_qs

            size = int(self.headers.get("Content-Length") or 0)
            said = parse_qs(self.rfile.read(min(size, 20_000)).decode("utf-8", "replace"))
            n, choice = self._n(), said.get("choice", [""])[0]
            if n is None or choice not in CHOICES:
                self._send(400, "Choose left, right or no difference")
                return
            got = {**saved(plan.home), keys[n]: {"choice": choice, "note": said.get("note", [""])[0].strip()}}
            atomic_write_text(answers_path(plan.home), json.dumps(got, indent=1, ensure_ascii=False) + "\n")
            to = next((i for i in range(len(keys)) if keys[(n + i) % len(keys)] not in got), None)
            self._send(303, to=f"/{n if to is None else (n + to) % len(keys)}")

        def log_message(self, format: str, *args: Any) -> None: ...

    return ThreadingHTTPServer((host, port), Handler)
