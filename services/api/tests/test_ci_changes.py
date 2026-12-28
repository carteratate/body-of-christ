"""scripts/ci_changes.sh runs a job whenever a file its tests read changes.

A skipped job reports success, so a missing path means CI silently skips the test."""

import re
import subprocess
from pathlib import Path

REPO = Path(__file__).parents[3]
AREAS = ["apps", "datapipeline", "docs", "scripts", "services", "supabase"]


def jobs(path: str) -> dict[str, str]:
    out = subprocess.run([REPO / "scripts/ci_changes.sh"], input=path + "\n",
                         capture_output=True, text=True, check=True).stdout
    return dict(line.split("=") for line in out.split())


def _repo_files(paths) -> list[str]:
    return sorted(p for p in set(paths) if (REPO / p).is_file())


def web_reads() -> list[str]:
    """Files outside apps/web that a web test names by a ../ path."""
    found = []
    for test in (REPO / "apps/web/src").rglob("*.test.ts*"):
        for path in re.findall(r"""["'`]((?:\.\./)+[\w./-]+)["'`]""", test.read_text()):
            target = (test.parent / path).resolve()
            if target.is_relative_to(REPO) and not target.is_relative_to(REPO / "apps/web"):
                found.append(str(target.relative_to(REPO)))
        # path.resolve/join spell it from the repo root: "../../services/api/..."
        found += [m.lstrip("./") for m in re.findall(
            r"""["'`]((?:\.\./)*(?:services|datapipeline|supabase|docs|scripts)/[\w./-]+)["'`]""", test.read_text())]
    return _repo_files(found)


def python_reads(tests: str, pattern: str) -> list[str]:
    """Repo files a Python test names, as "docs/x.md" or as "docs" / "x.md"."""
    found = []
    for test in (REPO / tests).glob(pattern):
        joined = re.sub(r"""["']\s*/\s*["']""", "/", test.read_text())
        found += re.findall(r"""["']((?:%s)/[\w./-]+)["']""" % "|".join(AREAS), joined)
    return _repo_files(found)


def test_web_runs_when_a_file_its_tests_read_changes():
    reads = web_reads()
    assert "datapipeline/registry/works.json" in reads
    assert [p for p in reads if jobs(p)["web"] != "true"] == []


def test_python_runs_when_a_file_its_tests_read_changes():
    reads = python_reads("services/api/tests", "test_*.py") + python_reads("datapipeline/tests", "test_*.py")
    assert "docs/eval/trials.md" in reads
    assert [p for p in reads if jobs(p)["tests"] != "true"] == []


def test_the_eval_job_runs_when_a_file_its_tests_read_changes():
    reads = python_reads("services/api/tests", "test_theoeval_*.py")
    assert "docs/eval/trials.md" in reads
    assert [p for p in reads if jobs(p)["evaltests"] != "true"] == []


def test_prose_alone_runs_nothing():
    assert set(jobs("docs/notes.md").values()) == {"false"}
