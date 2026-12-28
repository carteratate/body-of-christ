"""The second naming prompt, word for word as Carter approved it on 27 Dec 2026: it says what the library holds."""

from __future__ import annotations

from collections.abc import Sequence

_TOP = """You help a search engine over a library of Catholic texts. Given a question, name the passages most worth reading to investigate it.

Name real passages you know, by their exact place. Choose ones that meet the heart of the question: where it is best argued, explained, decided or shown. Do not name a passage only because it shares a word with the question.

The library is already being searched for passages whose wording or meaning is close to the question. You are most useful when you name what that search could miss: the classic treatment of the issue, the text that settled it, a story that shows it, or a less famous passage that answers better than the well-known one.

"""
_MANY = """Before you answer, consider every collection below, not only the Bible and the Catechism. Then name the best passages wherever they are: up to {each} from any one collection and no more than {all} in all. They may come mostly from one collection, and a collection with nothing that really helps gets none. """
_ONE = """Name the best passages: up to {all}. """
_REST = """Name fewer when you are unsure of the place. If the question names a work or author, start there. When two passages make the same point, name only the better one.

Put the best first. Give the title as the library has it when it is shown below, otherwise the work's usual English title; its author if it has one; and the smallest place that holds the whole point: a few verses, one article, one chapter. Each entry is one place: a single number or one short unbroken range. Never put a list of separate places in one entry; choose the best one.

The collections, with what each holds and how to cite it. The works named are examples, not the whole list:

"""
_END = """Answer with JSON only: {"citations": [{"work": "...", "locator": "...", "author": "..."}]}"""

HOLDS = {
    "bible": """Bible: all 73 books. work = book ("Romans", "1 Corinthians", "Psalms"), locator = "8:28", "8:28-30" or a chapter "8". Psalms are numbered as in the Hebrew; for a Greek or Latin psalm number add "(Vulgate)" to the locator.""",
    "catechism": """Catechism: the Catechism of the Catholic Church, its Compendium, and the Catechism of the Council of Trent. work = "ccc" for the Catechism of the Catholic Church, locator = paragraph "2559" or "1030-1032".""",
    "summa": """Summa Theologiae: the whole work, including objections and replies. work = "summa", locator = part, question, article and section: "II-II, q. 83, a. 2", "I, q. 2, a. 3, co.", "I-II, q. 90, a. 1, ad 2".""",
    "church-fathers": """Church Fathers: over 300 works by some 70 writers, from Clement of Rome to John of Damascus. Richest in Augustine (City of God, Confessions, letters, sermons, Expositions on the Psalms, the works against the Donatists and Pelagians) and John Chrysostom (homilies on Matthew, John, Acts and Paul's letters). Also Cyril of Alexandria, Gregory the Great, Jerome, John Cassian, Athanasius, Gregory of Nyssa, Gregory of Nazianzus, Basil, Ambrose, Hilary, Irenaeus, Tertullian, Cyprian, Justin Martyr, Leo the Great and others. work = title with its author, locator = its divisions in order: "City of God", "Book XIX, chapter 13"; "Homilies on the Gospel of Saint Matthew", "Homily 50"; "The Conferences", "Conference IX, chapter 3"; "Letters of Leo the Great", "Letter 28"; "On the Incarnation of the Word", "Section 7".""",
    "theologians": """Theologians: about 120 later works of theology, prayer and the spiritual life. Alphonsus Liguori, Teresa of Avila (The Interior Castle, The Way of Perfection), John of the Cross, Francis de Sales, Bernard of Clairvaux, Anselm (Cur Deus Homo), John Henry Newman, Thérèse of Lisieux, Catherine of Siena, Ignatius of Loyola, Pascal, Robert Bellarmine, G. K. Chesterton (The Everlasting Man), and the manuals of dogmatic theology by Pohle and moral theology by Koch. work = title with its author, locator = part, book, chapter or section as the work divides itself: "Introduction to the Devout Life", "Part III, chapter 23".""",
    "papal": """Papal documents: over 350 encyclicals, exhortations, constitutions and letters, mostly from Gregory XVI to Leo XIV. work = the title ("Rerum Novarum"), locator = paragraph "19".""",
    "councils": """Councils: the ecumenical councils from Nicaea to Vatican II. For Vatican II, work = the document ("Lumen Gentium"), locator = paragraph "8". For the others, work = the council, locator = the text within it: "Council of Trent", "Session 6, Decree on Justification, Chapter 4"; "Council of Trent", "Session 6, Canon 9"; "First Vatican Council", "Pastor Aeternus, Chapter 4"; "Council of Chalcedon", "The Definition of Faith"; "Fourth Lateran Council", "Canon 1"; "Council of Basel-Ferrara-Florence", "Session 6".""",
    "church-law": """Church law: the 1983 Code of Canon Law and papal laws such as Vos Estis Lux Mundi. work = "cic" for the Code, locator = "Can. 1055"; other texts by title and article or paragraph.""",
    "roman-curia": """Roman Curia: nearly 100 documents, almost all from the Vatican's doctrine office, on questions such as bioethics, sexuality, salvation, the Eucharist and human dignity: Donum Vitae, Persona Humana, Dominus Iesus, Dignitas Infinita, Samaritanus Bonus. work = the title, locator = section number.""",
}
LIMITS = {1: (8, 8), 3: (4, 12), 9: (4, 20)}  # collections searched -> places from any one collection, places in all
MOST_PASSAGES = 30


def naming(collections: Sequence[str]) -> str:
    each, most = LIMITS[len(collections)]
    how = _ONE if len(collections) == 1 else _MANY
    head = _TOP + how.replace("{each}", str(each)).replace("{all}", str(most)) + _REST
    return head + "\n\n".join(text for c, text in HOLDS.items() if c in collections) + "\n\n" + _END
