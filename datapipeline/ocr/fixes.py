"""What a person settles after the model: tracked fixes, and the frozen final text.

`ocr/works/<work>.fixes.json` lists edits checked against the page images, each
`{"passage", "find", "replace", "why"}`, or `{"passage", "continues": true, "why"}` for a
passage whose first paragraph runs on from the passage before it where the clean-up saw
a paragraph break. `find` must occur exactly once, so a fix that no
longer fits its passage stops the run instead of doing nothing. They are not bound by the
model's 2% limit: a person, not a model, made them, and each says why. A passage's fixes
are applied to its corrected text in the order listed, and the sampled check runs on the
result.

`freeze` writes the text adapters read to `ocr/texts/<work>.json`. The clean-up can be
repeated from the locked scan files; the model's correction cannot, so what the gate
passed is kept in the repository and not only in the gitignored work directory.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ocr.gate import evaluate
from ocr.label import ocr_metadata
from ocr.work import TEXTS_DIR, WORKS_DIR, WorkDir


def read_fixes(work: str, works_dir: Path = WORKS_DIR) -> list[dict]:
    path = works_dir / f"{work}.fixes.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _recover_cuts(workdir: WorkDir, passages: list, **clean) -> None:
    """A run cleaned before `cut` was recorded: clean its pages again, aside, for the
    clean-up's own cuts. The passages' corrections stay as they are."""
    import tempfile

    from ocr.furniture import clean_work

    with tempfile.TemporaryDirectory() as tmp:
        fresh = WorkDir(workdir.config, root=Path(tmp))
        clean_work(fresh, **clean)
        cuts = {p.id: p.cut for p in fresh.passages()}
    for p in passages:
        if p.cut is None:
            if p.id not in cuts:
                raise ValueError(f"{p.id}: not in a fresh clean-up; clean the work again")
            p.cut = cuts[p.id]


def apply_fixes(workdir: WorkDir, works_dir: Path = WORKS_DIR, **clean) -> int:
    """Rebuild every passage's `fixed` text from the fixes file. Returns the fixes applied.
    `clean` passes `sources` and `passage_words` to a clean-up that recovers missing cuts."""
    fixes = read_fixes(workdir.config.work, works_dir)
    passages = workdir.passages()
    by_id = {p.id: p for p in passages}
    if any(p.cut is None for p in passages):
        _recover_cuts(workdir, passages, **clean)
    for p in passages:
        p.fixed = None
        p.continues = p.cut   # a `continues` fix taken out of the file no longer holds
        p.text_italics = [list(span) for span in p.italics] if p.italics else None
        p.text_settings = list(p.settings) if p.settings else None
        p.text_paragraph_pages = list(p.paragraph_pages) if p.paragraph_pages else None
    for fix in fixes:
        passage = by_id.get(fix["passage"])
        if passage is None:
            raise ValueError(f"fix names no passage: {fix['passage']}")
        if not fix.get("why"):
            raise ValueError(f"{fix['passage']}: a fix says why ({fix.get('find')!r})")
        if "find" not in fix:
            if fix.get("continues") is not True:
                raise ValueError(f"{fix['passage']}: a fix without `find` joins the passage "
                                 "to the paragraph before it, with `continues: true`")
            passage.continues = True
            continue
        text = passage.text
        if text.count(fix["find"]) != 1:
            raise ValueError(f"{fix['passage']}: {fix['find']!r} occurs "
                             f"{text.count(fix['find'])} times, not once")
        at = text.index(fix["find"])
        passage.fixed = text.replace(fix["find"], fix["replace"])
        if passage.text_italics:
            passage.text_italics = carry_spans(passage.text_italics, at, fix["find"],
                                               fix["replace"])
        # A paragraph a fix adds is set as the text and opens on the next one's page.
        if passage.text_settings:
            passage.text_settings = carry_paragraphs(
                passage.text_settings, text, passage.fixed, lambda values, i: "")
        if passage.text_paragraph_pages:
            passage.text_paragraph_pages = carry_paragraphs(
                passage.text_paragraph_pages, text, passage.fixed,
                lambda values, i: values[min(i, len(values) - 1)])
    workdir.save_passages(passages)
    return len(fixes)


def carry_spans(spans: list[list[int]], at: int, find: str, replace: str) -> list[list[int]]:
    """Spans in a text after `find` at `at` became `replace`. The characters the two share
    at either end keep their formatting; only the changed ones between are remapped: a
    span before them keeps its place, one after them moves by the difference, and one
    they touch keeps its start and ends where the change does or past it."""
    head = 0
    while head < min(len(find), len(replace)) and find[head] == replace[head]:
        head += 1
    tail = 0
    while tail < min(len(find), len(replace)) - head and find[-1 - tail] == replace[-1 - tail]:
        tail += 1
    start, removed, added = at + head, len(find) - head - tail, len(replace) - head - tail
    end, delta = start + removed, added - removed
    out = []
    for s, e in spans:
        if e <= start:
            out.append([s, e])
        elif s >= end:
            out.append([s + delta, e + delta])
        else:
            s2 = s if s <= start else start
            e2 = e + delta if e >= end else start + added
            if e2 > s2:
                out.append([s2, e2])
    return out


def carry_paragraphs(values: list, old: str, new: str, fill) -> list:
    """A value per paragraph of `old` (split at blank lines), carried to `new`: a
    paragraph kept or changed in place keeps its value; one added takes `fill(values, i)`,
    `i` the old paragraph it stands before."""
    from difflib import SequenceMatcher

    before, after = old.split("\n\n"), new.split("\n\n")
    if len(values) != len(before):
        raise ValueError(f"{len(values)} values for {len(before)} paragraphs")
    out = []
    for _, i1, i2, j1, j2 in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        for j in range(j2 - j1):
            out.append(values[i1 + j] if i1 + j < i2 else fill(values, i2))
    return out


def frozen_form(workdir: WorkDir, gate: str | None = None, passages: list | None = None) -> dict:
    """The work's passages (`passages`, else the work's own) as `freeze` writes them, which
    an adapter reads."""
    config = workdir.config
    return {
        "work": config.work,
        "title": config.title,
        "metadata": ocr_metadata(config.scan),
        "gate": gate,
        "passages": [{"id": p.id, "pages": list(p.pages), "leaves": list(p.leaves), "text": p.text,
                      **({"continues": True} if p.continues else {}),
                      **({"italics": [list(span) for span in
                                      (p.text_italics if p.text_italics is not None else p.italics)]}
                         if p.italics else {}),
                      **_paragraph_values("settings", p, p.settings, p.text_settings),
                      **_paragraph_values("paragraph_pages", p, p.paragraph_pages,
                                          p.text_paragraph_pages)}
                     for p in (passages if passages is not None else workdir.passages())],
    }


def _paragraph_values(key: str, p, values: list | None, carried: list | None) -> dict:
    """One value per paragraph of the passage's text, or none: a list that does not
    match its paragraphs is refused."""
    values = carried if carried is not None else values
    if not values:
        return {}
    paragraphs = len(p.text.split("\n\n"))
    if len(values) != paragraphs:
        raise ValueError(f"{p.id}: {len(values)} {key} for {paragraphs} paragraphs")
    return {key: list(values)}


def freeze(workdir: WorkDir, texts_dir: Path = TEXTS_DIR) -> Path:
    """Write the work's final text with the gate's status at this moment."""
    config = workdir.config
    result = evaluate(workdir)
    data = frozen_form(workdir, result.status)
    texts_dir.mkdir(parents=True, exist_ok=True)
    path = texts_dir / f"{config.work}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


def read_text(work: str, texts_dir: Path = TEXTS_DIR) -> dict:
    return json.loads((texts_dir / f"{work}.json").read_text(encoding="utf-8"))


_PART = re.compile(r"^(.+?)(?:-\d{2})?$")


def joined_texts(frozen: dict) -> dict[str, tuple[str, list[str]]]:
    """Each OCR unit's whole text and pages, its passages (`<unit>-NN`) joined back: a passage
    that `continues` was cut from its paragraph only for correction and the check."""
    out: dict[str, tuple[str, list[str]]] = {}
    for unit in frozen["passages"]:
        name = _PART.match(unit["id"]).group(1)
        text, pages = out.get(name, ("", []))
        sep = "" if not text else " " if unit.get("continues") else "\n\n"
        out[name] = (text + sep + unit["text"], pages + [p for p in unit["pages"] if p])
    return out
