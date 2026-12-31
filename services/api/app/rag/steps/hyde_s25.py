"""S2.5 HyDE strategy: genre-selected bible passages + 1 per other collection."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Mapping, NamedTuple

import anthropic

from app.config import HyDEProvider, settings
from app.rag import progress
from app.rag.api_keys import get_client, get_key_for, get_semaphore
from app.rag.collection_scope import CollectionScope
from app.rag.constants import GENRES_BY_COLLECTION
from app.rag.steps.cost_tracker import CostTracker
from app.rag.steps.embed import run as embed_run
from app.rag.steps import degradation, hyde_luna

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Bible passage generation prompts
# ---------------------------------------------------------------------------

_HYDE_BIBLE_FREE_PROMPT = (
    "Write one hypothetical biblical passage of about 80-120 words that bears directly on the "
    "question. Choose the book and form most likely to address its central subject and the "
    "relationship between its main ideas. Use a question, warning, or counterexample when the "
    "user seeks one; otherwise choose the most direct biblical treatment. When a real passage "
    "or scene comes to mind, stay close to its substance and imagery rather than combining "
    "several books into one invented text. Keep relevant biblical people, places, and images "
    "from the question; express later theological terms through the closest biblical ideas. "
    "Use natural Bible-translation prose without forced archaism. Return only the passage, "
    "without a citation label, verse number, or explanation. A book name may appear within "
    "the prose if it is central to the question."
)

_HYDE_PSALMS_PROMPT = (
    "Write a psalm-like passage of about 80-120 words that addresses the question's central "
    "concern. Choose the fitting movement of prayer: lament, repentance, trust, thanksgiving, "
    "or praise. Let a complaint remain unresolved when the question calls for it. Address God "
    "through concrete images and parallel lines, as the Psalms do. Keep a relevant person, "
    "place, or image from the question when it belongs in this form. If a named event or "
    "later doctrine does not belong in a psalm, express its underlying concern through prayer "
    "without transplanting its details. Do not insert stock psalm words merely to signal the "
    "genre. Return only the passage, without a psalm number, heading, or attribution. A "
    "naturally brief prayer may be shorter."
)

_HYDE_OT_WISDOM_PROMPT = (
    "Write one passage of about 80-120 words in the manner of Old Testament wisdom "
    "literature, such as Proverbs, Job, Ecclesiastes, Wisdom, or Sirach. Choose the form that "
    "best addresses the question's central concern: a proverb, reflection, counsel, or part "
    "of a dispute about suffering and justice. Challenge an easy answer when the user asks "
    "about doubt, dispute, or an apparent exception; otherwise address the question directly. "
    "Connect the main concepts of a broad question within one coherent passage. Keep relevant "
    "names and images when they belong in the chosen form. If a named event or later doctrine "
    "does not belong in wisdom literature, express its underlying concern without "
    "transplanting its details. Do not blend these books into one generic voice. Return only "
    "the passage, without a citation label or invented title."
)

_HYDE_OT_PROPHETS_PROMPT = (
    "Write one prophetic passage of about 80-120 words that addresses the question's central "
    "concern. Draw on the concerns of Isaiah, Jeremiah, Ezekiel, the Twelve, or other "
    "prophetic books when relevant: covenant, injustice, judgment, repentance, mercy, "
    "restoration, and hope. Give the passage a warning, promise, or appeal that fits the "
    "question; use a protest when the user seeks one. Keep a relevant biblical name or place "
    "when it belongs, but do not invent an event involving it. If a named event or later "
    "doctrine belongs elsewhere, express its underlying concern through prophetic material. "
    "Use an oracle opening only if it fits; avoid stock prophetic phrases. Return only the "
    "passage, without a citation label or heading."
)

_HYDE_OT_STORIES_PROMPT = (
    "Write a concise Old Testament narrative passage of about 90-140 words based on one "
    "episode relevant to the question's central concern. It may come from Genesis, Exodus, "
    "Israel's judges and kings, or another historical book. Show the action and consequence "
    "that make the episode relevant. Let the outcome remain unsettled when the user asks "
    "about uncertainty or conflict. If the question names a biblical person, place, or event "
    "that belongs in this route, keep it. If it names something outside Old Testament "
    "narrative, choose a known episode that addresses the underlying concern. Do not invent a "
    "new deed for a named figure or combine episodes. Use direct narrative prose without "
    "forced archaic openings. Return only the passage, without a citation label or heading."
)

_HYDE_NT_STORIES_PROMPT = (
    "Write a Gospel or Acts narrative passage of about 90-140 words based on one event "
    "relevant to the question's central concern. Focus on an encounter, action, healing, "
    "Passion or Resurrection scene, or event in the early Church. Show what happens and how "
    "others respond; include resistance or uncertainty when the question calls for it. Keep a "
    "named person or event from the question when it belongs here. If the named subject "
    "belongs outside Gospel or Acts narrative, choose a known event that addresses its "
    "underlying concern. Do not invent a miracle or encounter, combine events, or replace the "
    "scene with a doctrinal summary. Return only the passage, without a citation label or "
    "heading."
)

_HYDE_NT_EPISTLES_PROMPT = (
    "Write one coherent passage of about 90-130 words in the manner of a New Testament "
    "letter. Develop the argument or exhortation that most directly addresses the question. "
    "Focus on a correction, objection, or unresolved tension when the user asks for one. For "
    "a broad question, connect its main concepts rather than treating one in isolation. Keep "
    "relevant people and theological terms when they fit the likely letter. If a named event "
    "or later doctrine does not belong in an epistle, express its underlying concern without "
    "transplanting its details. Do not pad the passage with stock terms about grace, "
    "suffering, or hope. Write as a letter to believers rather than a modern theological "
    "summary. Return only the passage, without a citation label, verse number, or "
    "attribution."
)

_HYDE_NT_TEACHINGS_PROMPT = (
    "Write a passage of about 80-120 words that paraphrases the substance of one teaching of "
    "Jesus relevant to the question's central concern. It may be a saying, parable, question, "
    "sermon, or discourse. Include a challenge or qualification when the user seeks one; "
    "otherwise choose the most direct teaching. Preserve a relevant person, image, or term "
    "when it belongs to that teaching. If a named event or later doctrine belongs outside "
    "Jesus's teaching, express its underlying concern without attributing that event or "
    "doctrine to him. If unsure of exact words or details, paraphrase the known point without "
    "inventing a claim or parable. Use natural biblical language without forced openings such "
    "as \"Blessed are\" or \"I am.\" Return only the passage, without a citation label or "
    "heading. A naturally brief saying may be shorter."
)

_GENRE_HYDE_PROMPTS: dict[str, str] = {
    "psalms": _HYDE_PSALMS_PROMPT,
    "ot-wisdom": _HYDE_OT_WISDOM_PROMPT,
    "ot-prophets": _HYDE_OT_PROPHETS_PROMPT,
    "ot-stories": _HYDE_OT_STORIES_PROMPT,
    "nt-stories": _HYDE_NT_STORIES_PROMPT,
    "nt-epistles": _HYDE_NT_EPISTLES_PROMPT,
    "nt-teachings": _HYDE_NT_TEACHINGS_PROMPT,
}

# ---------------------------------------------------------------------------
# Non-Bible collection passage generation prompts
# ---------------------------------------------------------------------------

_COLLECTION_HYDE_PROMPTS: dict[str, str] = {
    "catechism": (
        "Write one paragraph of about 100-140 words in the manner of the Catechism of the "
        "Catholic Church. State the teaching that most directly addresses the question; focus on "
        "a limit, distinction, or difficulty when the user asks for it. For a broad question, "
        "connect its main concepts within the paragraph. Keep named sacraments, doctrines, and "
        "other distinctive terms when they belong. Bring in Scripture, Tradition, or a practical "
        "implication only when it helps; do not force a three-part formula. Use careful "
        "distinctions rather than polemic. Do not invent a paragraph number or exact quotation. "
        "Return only the passage, without a heading or attribution. An essential name or title "
        "may appear within the prose."
    ),
    "church-fathers": (
        "Write one passage of about 100-150 words in the manner of an early Church Father "
        "speaking in a homily or treatise. Address the question's central concern through a "
        "concrete scriptural reading, theological distinction, or spiritual exhortation. Present "
        "an objection or disputed view when the user asks about it. For a broad question, connect "
        "its main concepts within one coherent passage. Keep a named biblical figure, doctrine, "
        "author, or work when it is essential to the subject. Scripture may shape the argument "
        "without invented verse quotations. Keep the formal, earnest voice of patristic writing "
        "without stock addresses such as \"beloved\" or \"brethren.\" Return only the passage, "
        "without an attribution label or heading."
    ),
    "summa": (
        "Write one passage of about 80-140 words in the manner of a single part of a Summa "
        "Theologiae article. When the user asks what Aquinas holds, choose the main answer or a "
        "reply. Choose an objection when the user asks for the opposing argument or why a "
        "position seems plausible; an objection may argue for a view Aquinas later rejects, so do "
        "not present it as his conclusion. A brief contrary authority is suitable when the user "
        "seeks that evidence. Keep the question's central subject and relevant technical terms; "
        "for a broad question, connect its main concepts within this one article part. Use act, "
        "potency, will, or intellect only when they belong. Do not compress several article parts "
        "into one passage or invent a citation. Return only the passage, without an article "
        "number or heading. An essential name or work may appear within the prose."
    ),
    "councils": (
        "Write one conciliar passage of about 120-170 words that directly addresses the "
        "question's central subject. Use the precise register of a decree or canon for a "
        "doctrinal definition or condemned position; use a developed pastoral register for the "
        "Church's life or mission. Focus on a condemnation, exception, or dispute when the user "
        "asks about it; otherwise develop the most relevant teaching or directive. For a broad "
        "question, connect its main concepts in one coherent passage. Keep a relevant doctrine, "
        "practice, council, or document name when it belongs in the prose, but do not invent what "
        "a named document says. Do not force the words \"let him be anathema.\" Return only the "
        "passage, without a citation label, section number, or attribution."
    ),
    "church-law": (
        "Write one provision of about 50-100 words in the manner of the Church's universal law, "
        "such as a canon of the 1983 Code of Canon Law or a numbered norm of an apostolic "
        "constitution. Express the right, duty, condition, procedure, or consequence that "
        "most directly addresses the question; focus on an exception or limit when the user asks "
        "for one. Keep a named office, sacrament, or legal term when it belongs. For a broad "
        "legal question, connect its main concepts within one rule. Add another clause only if it "
        "clarifies that rule. Do not invent a canon or norm number, legal effect, or unrelated "
        "provision. "
        "Where exact details are uncertain, use a general legal formulation without invented "
        "specifics. Return only the provision, without a citation label or heading. A naturally "
        "brief rule may be shorter."
    ),
}

# Theology & Spirituality holds writers to the 1930s, so its prompt is the medieval one
# past the medieval period. Church law's prompt was canon law's, which 5.4 broadened to
# the universal laws beside the Code (Universi Dominici Gregis).
_COLLECTION_HYDE_PROMPTS["theologians"] = (
    "Write one passage of about 100-150 words in the manner of a Christian theologian or "
    "spiritual writer, from the medieval schoolmen and mystics to later masters of the "
    "spiritual life. Choose careful reasoning or direct meditation on prayer and the "
    "spiritual life according to the question. Develop an objection or qualification when "
    "the user asks for one. For a broad question, connect its main concepts while keeping "
    "one coherent line of thought. Keep relevant names and theological terms when they fit. "
    "Use the concepts of the writer's own period when they illuminate the question, not as "
    "decoration. Return only the passage, without an attribution label or heading. An "
    "essential author or work may appear within the prose."
)
# The Dicastery for the Doctrine of the Faith's documents (5.3a).
_COLLECTION_HYDE_PROMPTS["roman-curia"] = (
    "Write one paragraph of about 110-160 words in the manner of a doctrinal document of "
    "the Dicastery for the Doctrine of the Faith: a declaration, instruction, note, or "
    "response to a question. State the Church's judgment on the question as that office "
    "would, and give the reasons it would give, drawing on Scripture, Tradition, and the "
    "Magisterium only when the subject calls for them. For a moral or bioethical question, "
    "name the act and whether it is licit. For a broad question, connect its main concepts "
    "in one coherent paragraph. Keep precise doctrinal and moral terms. Do not invent what a "
    "named document says or cite a paragraph number. Return only the passage, without a "
    "citation label, heading, or signature. An essential title may appear within the prose."
)

# The papal collection writes one passage per kind of papal document the search
# includes, in the prompt that kind's old collection used (Carter, 22 Nov 2026), so a
# search of all papal documents draws the three passages a search of the three old
# collections drew. A kind is skipped when the genre filter turns off every genre it
# covers; `None` covers every genre the other kinds do not.
_PAPAL = "papal"
_DEFAULT_MAX_TOKENS = 300


class _PapalKind(NamedTuple):
    prompt: str
    max_tokens: int
    genres: frozenset[str] | None


_PAPAL_KINDS: dict[str, _PapalKind] = {
    "encyclical": _PapalKind((
        "Write one paragraph of about 120-170 words in the manner of a papal encyclical. Develop "
        "the theological or moral argument that most directly addresses the question. Focus on a "
        "concern or qualification when the user asks for it. For a broad question, connect its "
        "main concepts in one line of reasoning rather than reducing it to a single subtopic. "
        "Draw on Scripture, earlier Church teaching, or human experience when relevant. Keep "
        "distinctive terms and named subjects when they belong. Preserve the formal, measured "
        "voice of an encyclical without forcing a closing directive or quotation. Do not invent "
        "exact quotations or document claims. Return only the passage, without a citation label, "
        "signature, or heading. An essential title may appear within the prose."
    ), 400, frozenset({"encyclical"})),
    "apostolic-exhortation": _PapalKind((
        "Write one paragraph of about 110-160 words in the manner of an apostolic exhortation. "
        "Connect the teaching most relevant to the question with Christian life; focus on a "
        "difficulty or qualification when the user asks about one. For a broad question, connect "
        "its main concepts within one pastoral line of thought. Keep distinctive terms and named "
        "subjects when they belong. Use a pastoral voice without turning every passage into a "
        "generic appeal or easy resolution. Draw on prayer, family life, holiness, "
        "evangelization, or care for others only when the subject calls for it. Do not invent "
        "what a named exhortation says. Return only the passage, without a citation label, "
        "paragraph number, or signature. An essential title may appear within the prose."
    ), _DEFAULT_MAX_TOKENS, frozenset({"apostolic-exhortation"})),
    "other": _PapalKind((
        "Write one paragraph of about 100-160 words in the manner of a papal letter, "
        "constitution, or bull. If the question concerns a papal act, address what it "
        "establishes, defines, directs, limits, or changes. If it concerns teaching, develop the "
        "most direct relevant claim; focus on an objection or qualification when the user asks "
        "about one. For a broad question, connect its main concepts in one coherent paragraph. "
        "Keep named offices, doctrines, and documents when they belong, but do not invent what a "
        "particular document says or does. Where exact details are uncertain, address the issue "
        "at a level that does not require invented dates or legal effects. Match the document's "
        "operative or teaching character. Return only the passage, without a citation label or "
        "signature. An essential title may appear within the prose."
    ), _DEFAULT_MAX_TOKENS, None),
}


def papal_hyde_kinds(excluded_genres: frozenset[str] = frozenset()) -> list[str]:
    """The papal kinds whose prompts a `papal` search uses, in a fixed order."""
    named = frozenset().union(*(k.genres for k in _PAPAL_KINDS.values() if k.genres))
    rest = GENRES_BY_COLLECTION[_PAPAL] - named
    return [name for name, kind in _PAPAL_KINDS.items()
            if (kind.genres if kind.genres is not None else rest) - excluded_genres]


_BIBLE_SELECTED_GENRE_COUNT = 4
_BIBLE_VALID_GENRES = {"free", *_GENRE_HYDE_PROMPTS}
_BIBLE_DEFAULT_GENRES = ["free", "nt-epistles", "psalms", "nt-teachings"]

_BIBLE_GENRE_SELECT_CONTEXT = (
    "You are choosing four genres to search for a question about the Bible.\n\n"
    "For each genre you choose, another model will write a hypothetical biblical "
    "passage in that style. We will use each passage to search the entire Bible "
    "by meaning. Your choices do not restrict the search to those genres.\n\n"
    "Choose four distinct genres that, together, are likely to find relevant "
    "passages from different parts or forms of Scripture. Seek useful coverage, "
    "not four versions of the same likely answer.\n\n"
    "If the question names a book, person, event, or teaching, include the genre "
    "that best fits it. Use the remaining choices to find relevant support, "
    "contrast, or application elsewhere in Scripture. Do not force a balance "
    "between Old and New Testament when the question points strongly to one "
    "of them.\n\n"
    "Genres:\n"
    "free: A passage from any biblical book or form, guided by the question. "
    "Useful when the question crosses genres or a specific genre might miss "
    "its most direct biblical answer.\n"
    "psalms: Prayer and song addressed to God, including lament, guilt, trust, "
    "gratitude, and praise. Useful when a person's response to God matters as "
    "much as a doctrinal statement.\n"
    "ot-wisdom: Proverbs, Job, Ecclesiastes, Wisdom, and Sirach reflecting on "
    "suffering, virtue, death, justice, and daily life. Useful for counsel or "
    "sustained reflection rather than a narrated event.\n"
    "ot-prophets: God's words through the prophets about covenant, injustice, "
    "judgment, repentance, mercy, restoration, and the Messiah. Useful when a "
    "divine warning or promise could answer the question.\n"
    "ot-stories: Narratives of creation, the patriarchs, Exodus, Israel's rulers, "
    "and exile. Useful when God's actions in history or a person's choices could "
    "be helpful or informative to the user\n"
    "nt-stories: Narrated events in the Gospels and Acts, including Jesus's "
    "encounters, miracles, Passion, Resurrection, and the early Church. Useful "
    "for revealing Christ through his actions\n"
    "nt-epistles: Apostolic letters explaining Christ, grace, faith, the Church, "
    "moral life, suffering, and hope. Useful for theological argument or pastoral "
    "instruction.\n"
    "nt-teachings: Jesus's own teaching in sermons, parables, conversations, and "
    "discourses. Useful for what Jesus says and commands, rather than the event "
    "surrounding his words.\n\n"
    "Choose both nt-stories and nt-teachings only when an event and a teaching "
    "could provide meaningfully different evidence. Apply the same test to "
    "other overlapping genres.\n\n"
)
_BIBLE_GENRE_SELECT_HAIKU_SYSTEM = (
    _BIBLE_GENRE_SELECT_CONTEXT
    + "Return only a JSON array of exactly four distinct genre keys. No explanation. "
    "Example: [\"psalms\", \"ot-wisdom\", \"nt-epistles\", \"free\"]"
)
_BIBLE_GENRE_SELECT_LUNA_SYSTEM = (
    _BIBLE_GENRE_SELECT_CONTEXT
    + "Return a JSON object with a genres array of exactly four distinct genre keys. "
    "No explanation. Example: "
    "{\"genres\": [\"psalms\", \"ot-wisdom\", \"nt-epistles\", \"free\"]}"
)

_COLLECTION_MAX_TOKENS: dict[str, int] = {
    "bible": 300,
    "catechism": 250,
    "church-fathers": 400,
    "summa": 300,
    "councils": 450,
    "church-law": 350,
    "theologians": 350,
    "roman-curia": 350,
}

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _record_incomplete(cost_tracker: CostTracker | None, step: str, exc: Exception) -> None:
    """The cost of an answer that was billed but could not be used."""
    if cost_tracker is not None and isinstance(exc, hyde_luna.IncompleteAnswer):
        cost_tracker.record(step, exc.model, input_tokens=exc.input_tokens,
                            output_tokens=exc.output_tokens)


async def _generate_single(
    client: anthropic.AsyncAnthropic,
    system: str,
    query: str,
    max_tokens: int,
    cost_tracker: CostTracker | None = None,
    scope: str | None = None,
    passage_provider: HyDEProvider | None = None,
    passage_model: str | None = None,
) -> str | None:
    """Generate one HyDE passage and optionally record token cost.

    `passage_model` overrides `settings.hyde_luna_model` on the Luna path only.
    """
    try:
        provider = passage_provider or settings.hyde_passage_provider
        if provider == "luna":
            model = passage_model or settings.hyde_luna_model
            passage, input_tokens, output_tokens = await hyde_luna.generate(
                system, query, max_tokens, model=model,
            )
        else:
            response = await client.messages.create(
                model=settings.hyde_model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": query}],
            )
            passage = response.content[0].text
            input_tokens = response.usage.input_tokens
            output_tokens = response.usage.output_tokens
            model = settings.hyde_model
        if cost_tracker is not None:
            cost_tracker.record(
                "hyde", model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
        return passage
    except Exception as exc:
        _record_incomplete(cost_tracker, "hyde", exc)
        logger.warning("HyDE passage generation failed: %s", exc)
        degradation.record(
            "hyde", type(exc).__name__, "passage_omitted",
            scope=scope,
            details={"message": str(exc)[:300]},
        )
        return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def _parse_bible_genres(raw: str) -> list[str]:
    genres = json.loads(raw.strip())
    if isinstance(genres, dict):
        genres = genres.get("genres")
    if not isinstance(genres, list):
        return []
    return list(dict.fromkeys(
        genre for genre in genres
        if isinstance(genre, str) and genre in _BIBLE_VALID_GENRES
    ))


async def choose_bible_hyde_genres(
    query: str,
    client: anthropic.AsyncAnthropic,
    cost_tracker: CostTracker | None = None,
    genre_model: str | None = None,
) -> list[str]:
    """Pre-select four Bible genres before any HyDE generation (S2.5).

    One schema-constrained Luna call normally decides which genre passages
    to generate. The configured Haiku path remains available for rollback.
    """
    try:
        if settings.hyde_genre_provider == "luna":
            model = genre_model or settings.hyde_genre_luna_model
            raw, input_tokens, output_tokens = await hyde_luna.select_bible_genres(
                _BIBLE_GENRE_SELECT_LUNA_SYSTEM, query, model=model,
            )
        else:
            response = await client.messages.create(
                model=settings.hyde_model,
                max_tokens=50,
                system=_BIBLE_GENRE_SELECT_HAIKU_SYSTEM,
                messages=[{"role": "user", "content": query}],
            )
            raw = response.content[0].text
            input_tokens = response.usage.input_tokens
            output_tokens = response.usage.output_tokens
            model = settings.hyde_model
        if cost_tracker is not None:
            cost_tracker.record(
                "hyde_genre_select", model,
                input_tokens=input_tokens, output_tokens=output_tokens,
            )
        selected = _parse_bible_genres(raw)
        if len(selected) == _BIBLE_SELECTED_GENRE_COUNT:
            return selected
        logger.warning(
            "choose_bible_hyde_genres: expected %d valid genres, got %d; using defaults",
            _BIBLE_SELECTED_GENRE_COUNT, len(selected),
        )
        degradation.record(
            "hyde_genre_select", "invalid_response", "defaults_used",
            scope="bible", details={"valid_genre_count": len(selected)},
        )
    except Exception as exc:
        _record_incomplete(cost_tracker, "hyde_genre_select", exc)
        logger.warning("choose_bible_hyde_genres: failed (%s); using defaults", exc)
        degradation.record(
            "hyde_genre_select", type(exc).__name__, "defaults_used",
            scope="bible",
        )

    return list(_BIBLE_DEFAULT_GENRES)


async def generate_hyde_passages(
    query: str,
    collection: str,
    client: anthropic.AsyncAnthropic,
    semaphore: asyncio.Semaphore,
    selected_genres: list[str] | None = None,
    cost_tracker: CostTracker | None = None,
    passage_provider: HyDEProvider | None = None,
    passage_model: str | None = None,
    excluded_genres: frozenset[str] = frozenset(),
) -> list[str]:
    """Return hypothetical passages for the given collection, tracking LLM cost.
    `excluded_genres` is the papal genre filter, which decides the papal kinds."""
    max_tokens = _COLLECTION_MAX_TOKENS.get(collection, _DEFAULT_MAX_TOKENS)
    provider = passage_provider or settings.hyde_passage_provider

    async def _written(sample: int, system: str, tokens: int = max_tokens) -> str | None:
        passage = await _guarded(system, tokens)
        progress.report("written", lambda: {"collection": collection, "sample": sample})
        return passage

    async def _guarded(system: str, tokens: int) -> str | None:
        async def _generate() -> str | None:
            return await _generate_single(
                client, system, query, tokens,
                cost_tracker=cost_tracker, scope=collection,
                passage_provider=provider, passage_model=passage_model,
            )

        if provider == "haiku":
            async with semaphore:
                return await _generate()
        return await _generate()

    if collection == "bible":
        all_bible_prompts: dict[str, str] = {"free": _HYDE_BIBLE_FREE_PROMPT, **_GENRE_HYDE_PROMPTS}
        prompts = (
            {g: all_bible_prompts[g] for g in selected_genres if g in all_bible_prompts}
            if selected_genres
            else all_bible_prompts
        )

        results = await asyncio.gather(*[_written(i, p) for i, p in enumerate(prompts.values())])
        return [r for r in results if r is not None]

    if collection == _PAPAL:
        results = await asyncio.gather(*[
            _written(i, _PAPAL_KINDS[kind].prompt, _PAPAL_KINDS[kind].max_tokens)
            for i, kind in enumerate(papal_hyde_kinds(excluded_genres))
        ])
        return [r for r in results if r is not None]

    result = await _written(0, _COLLECTION_HYDE_PROMPTS[collection])
    return [result] if result is not None else []


def sample_counts(collections: list[str], *, all_bible_genres: bool = False,
                  scopes: Mapping[str, CollectionScope] | None = None) -> dict[str, int]:
    """How many passages `run` will ask for, per collection."""
    def count(col: str) -> int:
        if col == "bible":
            return len(_BIBLE_VALID_GENRES) if all_bible_genres else _BIBLE_SELECTED_GENRE_COUNT
        if col == _PAPAL:
            scope = (scopes or {}).get(col)
            return len(papal_hyde_kinds(scope.excluded_genres if scope else frozenset()))
        return 1
    return {col: count(col) for col in collections}


async def run(
    query: str,
    collections: list[str],
    cost_tracker: CostTracker,
    *,
    all_bible_genres: bool = False,
    passage_provider: HyDEProvider | None = None,
    passage_model: str | None = None,
    genre_model: str | None = None,
    scopes: Mapping[str, CollectionScope] | None = None,
) -> dict[str, list[list[float]]]:
    """Generate HyDE passages and embed them per collection.

    Returns dict[collection, list[embedding_vectors]].
    Bible normally gets 4 vectors (1 selector call + 4 genre generators).
    Focused Bible searches can request all 8 without a selector call.
    `papal` gets one per kind its scope in `scopes` leaves on, up to 3.
    Each other collection gets 1 vector.
    """
    async def _hyde_and_embed(col: str) -> tuple[str, list[list[float]]]:
        key = get_key_for(col)
        client = get_client(key)
        semaphore = get_semaphore(key)

        if col == "bible":
            selected: list[str] | None = None
            if not all_bible_genres:
                selected = await choose_bible_hyde_genres(
                    query, client, cost_tracker=cost_tracker,
                    genre_model=genre_model,
                )
            passages = await generate_hyde_passages(
                query, col, client, semaphore, selected_genres=selected,
                cost_tracker=cost_tracker,
                passage_provider=passage_provider,
                passage_model=passage_model,
            )
        else:
            scope = (scopes or {}).get(col)
            passages = await generate_hyde_passages(
                query, col, client, semaphore, cost_tracker=cost_tracker,
                passage_provider=passage_provider,
                passage_model=passage_model,
                excluded_genres=scope.excluded_genres if scope else frozenset(),
            )

        if not passages:
            return col, []
        embed_results = await asyncio.gather(
            *[embed_run(p, cost_tracker) for p in passages],
            return_exceptions=True,
        )
        for result in embed_results:
            if isinstance(result, BaseException):
                degradation.record(
                    "hyde_embed", type(result).__name__, "vector_omitted",
                    scope=col, details={"message": str(result)[:300]},
                )
        vecs = [v for v in embed_results if not isinstance(v, BaseException)]
        return col, vecs

    results = await asyncio.gather(
        *[_hyde_and_embed(col) for col in collections],
        return_exceptions=True,
    )
    output: dict[str, list[list[float]]] = {}
    for col, item in zip(collections, results):
        if isinstance(item, BaseException):
            logger.warning("hyde_s25: collection failed: %s", item)
            degradation.record(
                "hyde", type(item).__name__, "collection_omitted",
                scope=col,
                details={"message": str(item)[:300]},
            )
            continue
        col, vecs = item
        if vecs:
            output[col] = vecs
    return output
