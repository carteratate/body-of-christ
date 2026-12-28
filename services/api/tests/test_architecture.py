"""The API's architecture rules, checked over the source of `app/`.

Each scanner is also run on the mistake it is for, so a rule that stops matching fails."""

import ast
import re
import tomllib
from pathlib import Path

import pytest

from app.rag.constants import VALID_COLLECTIONS
from app.routes.evaluate import _EVALUATE_SYSTEM

REPO = Path(__file__).parents[3]
APP = REPO / "services/api/app"
FILES = {str(p.relative_to(APP)): ast.parse(p.read_text()) for p in sorted(APP.rglob("*.py"))}

DB_CALLS = {"execute", "executemany", "fetch", "fetchrow", "fetchval"}
AGENT_FRAMEWORKS = {"langgraph", "langchain", "llama_index", "crewai", "autogen", "pgvector"}
PGVECTOR = re.compile(r"<=>|<->|<#>|\b(content|annotation)_embedding\b")


def _name(node: ast.AST) -> str:
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")


def _is_dumps(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and _name(node.func) == "dumps"


def encoded_db_parameters(tree: ast.AST) -> list[int]:
    """Lines passing json.dumps output to asyncpg, directly or through a local name.

    app/db.py registers a jsonb codec, so asyncpg encodes jsonb itself: encoding first
    stores a JSON string, which SQL cannot query (0033 repaired 205 such rows)."""
    encoded = {_name(t) for n in ast.walk(tree) if isinstance(n, ast.Assign) and
               any(map(_is_dumps, ast.walk(n.value))) for t in n.targets} - {""}
    return [c.lineno for c in ast.walk(tree)
            if isinstance(c, ast.Call) and _name(c.func) in DB_CALLS
            and any(_is_dumps(n) or (isinstance(n, ast.Name) and n.id in encoded)
                    for a in [*c.args, *c.keywords] for n in ast.walk(a))]


def stderr_writers(tree: ast.AST) -> list[int]:
    """Lines that write to stderr, which Railway labels an error whatever the level."""
    return [n.lineno for n in ast.walk(tree)
            if (isinstance(n, ast.Attribute) and n.attr == "stderr")
            or (isinstance(n, ast.Call) and _name(n.func) == "StreamHandler" and not (n.args or n.keywords))]


def forbidden_imports(tree: ast.AST) -> list[int]:
    return [n.lineno for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
            for m in ([a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""])
            if m.split(".")[0] in AGENT_FRAMEWORKS or m.startswith("langchain")]


def pgvector_sql(tree: ast.AST) -> list[int]:
    """Qdrant owns vector search; the two embedding columns are NULL in every row."""
    return [n.lineno for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and re.search(r"\b(SELECT|ORDER BY|WHERE)\b", n.value) and PGVECTOR.search(n.value)]


def quota_ten_checks(tree: ast.AST) -> list[int]:
    """Lines comparing a quota with 10. `SearchPlan.focused` is the one place that decides."""
    return [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Compare)
            and any("quota" in _name(s).lower() for s in [n.left, *n.comparators])
            and any((isinstance(s, ast.Constant) and s.value == 10) or _name(s) == "FOCUSED_QUOTA"
                    for s in [n.left, *n.comparators])]


# rule: (scanner, files where it does not apply, an example it must catch)
RULES = {
    "no json.dumps on a database parameter: the jsonb codec in app/db.py encodes it": (
        encoded_db_parameters, set(),
        "payload = json.dumps(x)\nawait conn.execute('INSERT INTO t VALUES ($1)', payload)"),
    "log through logging, which app/logging_setup.py sends to stdout": (
        stderr_writers, {"logging_setup.py"}, "logging.StreamHandler()"),
    "no agent framework and no pgvector client": (
        forbidden_imports, set(), "from langgraph.graph import StateGraph"),
    "vectors live in Qdrant, not pgvector": (
        pgvector_sql, set(), "q = 'SELECT id FROM chunks ORDER BY content_embedding <=> $1'"),
    # The two preference modules mirror the default_quota database constraint.
    "take SearchPlan.focused instead of comparing a quota with 10": (
        quota_ten_checks, {"rag/search_plan.py", "models/preferences.py", "routes/preferences.py"},
        "if plan.quota == 10: pass"),
}


@pytest.mark.parametrize("rule", RULES)
def test_rule(rule):
    scan, exempt, example = RULES[rule]
    assert scan(ast.parse(example)), "the scanner no longer catches its own example"
    assert [f"{path}:{line}" for path, tree in FILES.items() if path not in exempt
            for line in scan(tree)] == [], rule


def test_no_agent_framework_dependency():
    project = tomllib.loads((REPO / "services/api/pyproject.toml").read_text())["project"]
    pipeline = (REPO / "datapipeline/requirements.txt").read_text().splitlines()
    names = {re.split(r"[^\w-]", d.strip())[0].lower().replace("-", "_") for d in [*project["dependencies"], *pipeline]}
    assert not {n for n in names if n in AGENT_FRAMEWORKS or n.startswith("langchain")}


# --- Lists kept in step across areas --------------------------------------------------

def _event_types(path: str) -> set[str]:
    """Types of the stream events a module builds: dicts with a literal "type" that are
    yielded, or assigned or queued by the guest route."""
    found = set()
    for node in ast.walk(FILES[path]):
        if isinstance(node, (ast.Yield, ast.Assign)) and isinstance(node.value, ast.Dict):
            for k, v in zip(node.value.keys, node.value.values):
                if isinstance(k, ast.Constant) and k.value == "type" and isinstance(v, ast.Constant):
                    found.add(v.value)
    return found


def test_the_web_decodes_every_stream_event():
    """The web's decoder throws on an event type it does not know, which ends the search."""
    decoder = (REPO / "apps/web/src/lib/search-stream.ts").read_text()
    decoded = set(re.findall(r'\btype === "(\w+)"', decoder))
    sent = _event_types("rag/pipeline.py") | _event_types("routes/guest_search.py")
    assert {"chunk", "done", "results_ready", "explanation_delta"} <= sent
    assert sent <= decoded, "add the event to apps/web/src/lib/search-stream.ts in the same change"


def test_the_latest_collection_constraint_allows_every_collection():
    latest = max(p for p in (REPO / "supabase/migrations").glob("*.sql")
                 if "ADD CONSTRAINT documents_collection_check" in p.read_text())
    sql = re.sub(r"--.*", "", latest.read_text())
    checks = [set(re.findall(r"'([^']+)'", body))
              for body in re.findall(r"CHECK\s*\(collection IN \((.*?)\)\)", sql, re.S)]
    # public.documents, and staging.documents when it exists.
    assert checks == [set(VALID_COLLECTIONS)] * 2, latest.name


def test_the_evaluate_prompt_describes_every_released_collection():
    """A released collection is one the web offers (COLLECTIONS, not UNRELEASED_COLLECTIONS)."""
    web = (REPO / "apps/web/src/lib/collections.ts").read_text()
    offered = re.findall(r'\{ key: "([\w-]+)",\s+label',
                         web.split("export const COLLECTIONS")[1].split("];")[0])
    assert set(re.findall(r'^\d+\. "([\w-]+)"', _EVALUATE_SYSTEM, re.M)) == set(offered)
    assert set(re.findall(r"(?:exactly|all) (\d+) collections", _EVALUATE_SYSTEM)) == {str(len(offered))}
