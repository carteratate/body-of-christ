import json
import logging
import math
import re
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.config import settings
from app.db import get_pool
from app.deps.auth import get_current_user
from app.models.auth import AuthUser
from app.models.evaluate import (
    CollectionScore,
    EvaluateRequest,
    EvaluateResponse,
    ExplainRequest,
)
import app.rag.steps.rerank_haiku as _rerank_mod
from app.routes.common import require_pool, seconds_until_utc_midnight

logger = logging.getLogger(__name__)

router = APIRouter()

_DAILY_EVALUATE_LIMIT = 10

# Shared system prompt — cached for both Phase 1 (scores) and Phase 2 (explain).
_EVALUATE_SYSTEM = (
    "You are evaluating which Catholic theological source collections are most "
    "likely to contain passages that directly answer a user's question. You have "
    "access to exactly 9 collections. Score each 0.0–1.0 and provide a 1–2 "
    "sentence explanation.\n\n"
    "IMPORTANT: You are scoring the LIKELIHOOD that each collection contains "
    "relevant passages, not generating those passages. Base your assessment on "
    "the content and scope described below.\n\n"
    "COLLECTION DESCRIPTIONS:\n\n"
    '1. "bible" — The complete 73-book Catholic biblical canon in the World '
    "English Bible — Catholic Edition (WEB-C) translation. Includes all 46 "
    "Old Testament books (protocanonical + 7 deuterocanonicals: Tobit, Judith, "
    "1 & 2 Maccabees, Wisdom, Sirach, Baruch) and 27 New Testament books. "
    "Chunked by pericope (named passage units for the 66 protocanonical books) "
    "or by chapter (deuterocanonicals). Coverage spans: Pentateuch law and "
    "narrative, historical books, wisdom literature (Job, Proverbs, "
    "Ecclesiastes, Song of Songs (Song of Solomon), Wisdom, Sirach), Psalms, prophetic books "
    "(major and minor), the four Gospels, Acts, Pauline and general epistles, "
    "and Revelation.\n"
    "STRONGEST FOR: scriptural foundations of any doctrine, moral teaching "
    "rooted in Scripture, prayer/devotion from Psalms and wisdom, Jesus's "
    "direct teachings and parables, Pauline theology, Old Testament typology, "
    "prophetic and apocalyptic literature.\n\n"
    '2. "catechism" — Three catechisms: the complete Catechism of the Catholic Church '
    "(CCC), paragraphs §1–§2865; its Compendium (2005), in short questions and answers; and the "
    "Roman Catechism, or Catechism of the Council of Trent (1566). All follow the "
    "four pillars: the Profession of Faith "
    "(Creed), the Celebration of the Christian Mystery (Sacraments), Life in "
    "Christ (Moral teaching and the Commandments), and Christian Prayer "
    "(including commentary on the Our Father).\n"
    'STRONGEST FOR: "What does the Church teach about X?" questions, systematic '
    "doctrinal definitions, sacramental theology, moral theology organized by "
    "the Commandments, the theological virtues, and prayer.\n\n"
    '3. "summa" — The complete Summa Theologiae by St. Thomas Aquinas (1265–1274). '
    "Structured as: First Part (God, creation, angels, man), First Part of the "
    "Second Part (happiness, human acts, habits, virtues, vices, law, grace), "
    "Second Part of the Second Part (faith, hope, charity, prudence, justice, "
    "fortitude, temperance, specific moral questions), and Third Part "
    "(Incarnation, sacraments). Each article follows the dialectical structure: "
    'Objections, Sed Contra, Respondeo ("I answer that..."), and Replies to '
    "Objections. Cites Aristotle (\"the Philosopher\"), Augustine, and Scripture "
    "extensively.\n"
    "STRONGEST FOR: rigorous philosophical theology, virtue and vice analysis, "
    "natural law, the nature and attributes of God, the soul and intellect, "
    "sacramental theology grounded in metaphysics, questions that benefit from "
    "systematic dialectical reasoning using act/potency, form/matter, "
    "essence/existence distinctions.\n\n"
    '4. "papal" — Several hundred papal documents, 1302–2026, from Boniface VIII '
    "through Pope Leo XIV, most of them from Pius IX onward and Leo XIII the most "
    "numerous. Mainly encyclicals (Rerum Novarum on labor and social "
    "justice, Humanae Vitae on marriage and contraception, Fides et Ratio on faith "
    "and reason, Laudato Si' on creation care, Veritatis Splendor on moral "
    "theology, Evangelium Vitae on the sanctity of life, Deus Caritas Est on love, "
    "Mit Brennender Sorge against Nazism, Mystici Corporis Christi on the Church as "
    "Body of Christ, Mediator Dei on the liturgy); also apostolic "
    "exhortations (Familiaris Consortio on the family, Evangelii Gaudium on the joy "
    "of the Gospel, Amoris Laetitia on love in the family, Christifideles Laici on "
    "the lay faithful, Pastores Dabo Vobis on priestly formation, Gaudete et "
    "Exsultate on holiness); apostolic letters (Salvifici Doloris on suffering, "
    "Mulieris Dignitatem on the dignity of women, Ordinatio Sacerdotalis on "
    "ordination, Dies Domini on the Lord's Day, Rosarium Virginis Mariae on the "
    "Rosary, Apostolicae Curae on Anglican orders); apostolic constitutions (the bulls Unam Sanctam on papal "
    "authority and Exsurge Domine against Luther; Ineffabilis Deus and "
    "Munificentissimus Deus, defining the Immaculate Conception and the "
    "Assumption, Indulgentiarum Doctrina on indulgences); and the Syllabus of Errors. "
    "Most papal legislation is in church-law instead.\n"
    "STRONGEST FOR: Catholic social teaching, papal responses to modern moral "
    "questions, faith and reason, marriage and family, economic justice, dignity of "
    "human life, pastoral guidance on Christian living, evangelization, priestly "
    "and religious vocation, specific papal declarations and definitions, "
    "devotional practices (Rosary, Sunday observance), suffering and redemption.\n\n"
    '5. "councils" — Documents from all 20 ecumenical councils (Nicaea I in 325 '
    "through Vatican I in 1870) plus 16 Vatican II documents (4 constitutions: "
    "Dei Verbum, Lumen Gentium, Sacrosanctum Concilium, Gaudium et Spes; 9 "
    "decrees; 3 declarations including Nostra Aetate and Dignitatis Humanae). "
    "Earlier councils are canons and anathemas; Vatican II is pastoral prose.\n"
    "STRONGEST FOR: dogmatic definitions (Trinity, Christology, canon of "
    "Scripture), sacramental validity, Church governance, ecumenism, religious "
    "liberty, liturgical reform, the nature of the Church, responses to "
    "historical heresies (Arianism, Nestorianism, Pelagianism, Protestant "
    "Reformation doctrines).\n\n"
    '6. "church-fathers" — Some three hundred works by the Fathers and other early '
    "Christian writers, from about 96 to the eighth century: the Apostolic Fathers (Clement of Rome, "
    "Ignatius, Polycarp, the Didache), apologists (Justin Martyr, Irenaeus Against "
    "Heresies, Tertullian), Augustine (Confessions, City of God, On the Holy Trinity, "
    "the Psalms, letters), John Chrysostom's homilies on the Gospels and Epistles, "
    "Athanasius (On the Incarnation), Cyril of Alexandria, Cyril of Jerusalem, Basil, the "
    "two Gregories, Ambrose, Jerome, Hilary, Leo the Great, Gregory the Great, John Cassian "
    "on the monastic life, John of Damascus (On the Orthodox Faith, holy images), Cyprian, Clement of Alexandria, "
    "Ephrem, Pseudo-Dionysius (mystical theology), Boethius (Consolation of "
    "Philosophy), and the church historians Socrates, Sozomen, Theodoret and Bede. "
    "Dense with Scripture quotation and theological interpretation.\n"
    "STRONGEST FOR: early Church interpretation of Scripture, patristic "
    "theology of the Trinity and Incarnation, development of doctrine in the "
    "first centuries, anti-heretical arguments, spiritual and devotional "
    "writings from the Fathers, monasticism, early Church history, Augustinian theology (grace, original sin, "
    "the two cities, the Trinity).\n\n"
    '7. "theologians" — Theology & Spirituality: more than a hundred works by '
    "theologians and spiritual writers after the age of the Fathers, from the eleventh "
    "century to the early twentieth. Medieval: Anselm (Proslogion, Cur Deus Homo, "
    "Monologion), Bernard of Clairvaux, Aquinas's Catena Aurea (the Fathers' comments on "
    "the four Gospels), Julian of Norwich, Catherine of Siena and Thomas à Kempis "
    "(Imitation of Christ). Later: Ignatius of Loyola (Spiritual Exercises), Teresa of "
    "Avila, John of the Cross, Francis de Sales, Alphonsus Liguori, Louis de Montfort, "
    "Thérèse of Lisieux, Newman (Development of Christian Doctrine, Grammar of Assent), "
    "Pascal and Chesterton, with the dogmatic theology manuals of Pohle and Preuss and "
    "the moral theology of Koch and Preuss.\n"
    "STRONGEST FOR: prayer, contemplation and mystical theology, devotion and the "
    "spiritual life, holiness in daily life, Marian devotion, the ontological argument "
    "for God's existence, atonement theory, systematic dogmatic and moral theology, "
    "apologetics, conversion, faith and reason, Gospel commentary.\n\n"
    '8. "church-law" — Church law: the complete 1983 Code of Canon Law (Codex Iuris '
    "Canonici), canons 1–1752, in 7 books: General Norms, The "
    "People of God, The Teaching Function, The Sanctifying Function, Temporal "
    "Goods, Sanctions, and Processes; and the popes' laws beside it, 1897–2023 "
    "(apostolic constitutions and motu proprios): the Roman Curia (Pastor Bonus, Praedicate "
    "Evangelium), papal elections (Universi Dominici Gregis), the older Latin Mass "
    "(Ecclesia Dei, Summorum Pontificum, Traditionis Custodes), sexual abuse and grave "
    "crimes (Vos Estis Lux Mundi, Sacramentorum Sanctitatis Tutela), marriage nullity "
    "(Mitis Iudex Dominus Iesus), Catholic universities (Ex Corde Ecclesiae), "
    "Anglican ordinariates (Anglicanorum Coetibus), permanent deacons, and lay "
    "ministries. Prescriptive legal language defining rights, duties, and procedures.\n"
    "STRONGEST FOR: Church law and governance, sacramental requirements "
    "(marriage validity, baptism, ordination), rights and obligations of the "
    "faithful, ecclesiastical offices, penal law, abuse procedures, the rules for the "
    "Latin Mass, tribunal procedures, papal elections, religious life regulations.\n\n"
    '9. "roman-curia" — Roman Curia: documents of the Dicastery (until 2022 '
    "the Congregation) for the Doctrine of the Faith, 1966–2026: declarations (Persona "
    "Humana, Iura et Bona, Dominus Iesus, Dignitas Infinita, Fiducia Supplicans), instructions "
    "(Donum Vitae, "
    "Donum Veritatis, Libertatis Nuntius, Dignitas Personae), doctrinal notes, letters "
    "(Placuit Deo, Samaritanus Bonus, Orationis Formas) and formal responses to questions "
    "(dubia); and from the worship congregation Redemptionis Sacramentum, on abuses in "
    "celebrating Mass, and the Directory on Popular Piety and the Liturgy. Precise and "
    "authoritative; many expressly approved by the Pope.\n"
    "STRONGEST FOR: bioethics (IVF, embryos, end-of-life care, artificial nutrition and "
    "hydration), human dignity, sexual ethics, Catholics in political life, ecumenism and "
    "other religions, the priesthood and ordination, liberation theology, blessings, "
    "Freemasonry, apparitions, artificial intelligence, liturgical norms, validity of "
    "baptism, popular piety, abortion, cremation and ashes, the death penalty, same-sex "
    "unions, Communion for the divorced and remarried, Marian titles.\n\n"
    "SCORING GUIDELINES — use the FULL 0.0–1.0 range:\n"
    "  0.9–1.0: This collection almost certainly contains passages that directly "
    "and substantively answer the question. Reserve for collections where the "
    "topic is a primary focus.\n"
    "  0.7–0.89: Strong relevance — the collection addresses this topic from a "
    "clearly useful angle, even if not its central focus.\n"
    "  0.4–0.69: Tangential — may touch on the theme but won't directly answer.\n"
    "  0.1–0.39: Unlikely to contain relevant material for this specific question.\n"
    "  0.0–0.09: No meaningful connection between this question and this collection.\n\n"
    "QUESTION TYPE AWARENESS — let the nature of the question guide scoring:\n"
    '  - Doctrinal ("What does the Church teach about..."): weight catechism, '
    "councils, summa higher.\n"
    '  - Scriptural ("What does the Bible say about..."): weight bible highest.\n'
    '  - Moral/Ethical ("Is it moral to...", "What is the Church\'s position on..."): '
    "weight summa, catechism, papal.\n"
    '  - Historical ("When did the Church...", "How did early Christians..."): '
    "weight councils, church-fathers, theologians.\n"
    '  - Pastoral/Devotional ("How do I pray about...", "How should a Catholic..."): '
    "weight bible, papal, catechism, theologians.\n"
    '  - Legal/Canonical ("Is it required to...", "What are the rules for..."): '
    "weight church-law highest.\n"
    '  - Social Teaching ("What about poverty...", "economic justice..."): '
    "weight papal highest.\n"
    '  - Philosophical ("Does God exist?", "What is the soul?", "faith and reason"): '
    "weight summa, theologians, church-fathers.\n\n"
    "Respond with ONLY a JSON array of all 9 collections, ordered by score "
    "descending. Each element: {\"collection\": \"<key>\", \"score\": <float>}. "
    "No text before or after the array. No explanations in this response."
)

_EXPLAIN_USER_TEMPLATE = (
    "Query: {query}\n\n"
    "Relevance scores for this query (highest to lowest):\n{score_lines}\n\n"
    "For each collection above, write 1-2 sentences explaining the score. "
    "For high scores (0.7+): explain what specific content in that collection "
    "makes it directly useful for this question. "
    "For low scores (below 0.4): explain specifically what this collection covers "
    "and why that content does not address this particular question.\n\n"
    "Output ONLY JSONL — one JSON object per line in the exact order listed above, "
    "no other text before or after:\n"
    '{{"collection": "<key>", "explanation": "<1-2 sentences>"}}'
)


def _extract_scores(text: str) -> list[CollectionScore]:
    """The model's scores, best first. Raises on anything that is not a list of
    collections with finite scores: a clamp alone turns NaN into a perfect match."""
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if not match:
        raise ValueError("No JSON array found in evaluate response")
    scores = []
    for item in json.loads(match.group(0)):
        score = float(item.get("score", 0.0))
        if not math.isfinite(score):
            raise ValueError("Evaluate response has a score that is not a number")
        scores.append(CollectionScore(
            collection=str(item.get("collection", "")), score=max(0.0, min(1.0, score))))
    return sorted(scores, key=lambda s: s.score, reverse=True)


def _explanation_event(line: str) -> str | None:
    """The SSE event for one JSONL line, or None for a blank, unreadable or incomplete one."""
    try:
        data = json.loads(line.strip())
    except json.JSONDecodeError:
        return None
    if "collection" in data and "explanation" in data:
        return f"event: explanation\ndata: {json.dumps(data)}\n\n"
    return None


# Explanations started today, by user. In memory, so a restart clears it: production runs
# one process, and a stored count would need a migration.
_explain_counts: dict[str, int] = {}
_explain_day: date | None = None


def _check_explain_rate_limit(user_id: str) -> None:
    """One explanation stream for each evaluation a day allows."""
    global _explain_day
    today = datetime.now(timezone.utc).date()
    if today != _explain_day:
        _explain_counts.clear()
        _explain_day = today
    count = _explain_counts.get(user_id, 0)
    if count >= _DAILY_EVALUATE_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Daily explanation limit reached",
            headers={"Retry-After": str(seconds_until_utc_midnight())},
        )
    _explain_counts[user_id] = count + 1


async def _check_evaluate_rate_limit(user_id: str) -> int:
    pool = require_pool(get_pool())

    try:
        row = await pool.fetchrow(
            """
            INSERT INTO user_usage (user_id, evaluate_date, evaluate_count)
            VALUES ($1, CURRENT_DATE, 1)
            ON CONFLICT (user_id) DO UPDATE SET
                evaluate_count = CASE
                    WHEN user_usage.evaluate_date = CURRENT_DATE
                    THEN user_usage.evaluate_count + 1
                    ELSE 1
                END,
                evaluate_date = CURRENT_DATE
            RETURNING evaluate_count
            """,
            user_id,
        )
    except Exception as exc:
        logger.error("evaluate rate_limit check failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc

    count = row["evaluate_count"]
    if count > _DAILY_EVALUATE_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Daily evaluation limit reached",
            headers={"Retry-After": str(seconds_until_utc_midnight())},
        )
    return count


@router.post("/evaluate", response_model=EvaluateResponse)
async def evaluate_collections(
    body: EvaluateRequest,
    user: AuthUser = Depends(get_current_user),
) -> EvaluateResponse:
    """Phase 1 — return scores only (fast). Phase 2 explain is a separate SSE stream."""
    count = await _check_evaluate_rate_limit(user.user_id)

    if _rerank_mod._client is None:
        raise HTTPException(status_code=503, detail="LLM client not available")

    try:
        response = await _rerank_mod._client.messages.create(
            model=settings.evaluate_model,
            max_tokens=400,
            system=[{
                "type": "text",
                "text": _EVALUATE_SYSTEM,
                "cache_control": {"type": "ephemeral"},
            }],
            messages=[{"role": "user", "content": body.query}],
        )
        usage = response.usage
        logger.info(
            "evaluate: input=%d cache_create=%d cache_read=%d output=%d",
            getattr(usage, "input_tokens", 0),
            getattr(usage, "cache_creation_input_tokens", 0),
            getattr(usage, "cache_read_input_tokens", 0),
            getattr(usage, "output_tokens", 0),
        )
        raw_text = response.content[0].text
        scores = _extract_scores(raw_text)
    except Exception as exc:
        logger.error("evaluate LLM call failed: %s", exc)
        raise HTTPException(status_code=500, detail="Evaluation failed. Please try again.") from exc

    return EvaluateResponse(
        query=body.query,
        remaining=max(0, _DAILY_EVALUATE_LIMIT - count),
        scores=scores,
    )


@router.post("/evaluate/explain")
async def explain_collections(
    body: ExplainRequest,
    user: AuthUser = Depends(get_current_user),
) -> StreamingResponse:
    """Phase 2 — stream explanations for each collection, highest score first."""
    if _rerank_mod._client is None:
        raise HTTPException(status_code=503, detail="LLM client not available")
    _check_explain_rate_limit(user.user_id)

    score_lines = "\n".join(
        f"- {item.collection}: {item.score:.2f}"
        for item in body.scores
    )
    user_message = _EXPLAIN_USER_TEMPLATE.format(
        query=body.query,
        score_lines=score_lines,
    )

    async def generate():
        try:
            buffer = ""
            async with _rerank_mod._client.messages.stream(
                model=settings.evaluate_model,
                max_tokens=1200,
                system=[{
                    "type": "text",
                    "text": _EVALUATE_SYSTEM,
                    "cache_control": {"type": "ephemeral"},
                }],
                messages=[{"role": "user", "content": user_message}],
            ) as stream:
                async for text in stream.text_stream:
                    buffer += text
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        if event := _explanation_event(line):
                            yield event
                # the last line may end without a newline
                if event := _explanation_event(buffer):
                    yield event
            yield "event: done\ndata: {}\n\n"
        except Exception as exc:
            logger.error("explain stream failed: %s", exc)
            yield f"event: error\ndata: {json.dumps({'message': 'Explanation stream failed'})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
