#!/usr/bin/env bash
# Which CI jobs a pull request needs, from the paths it changes (one per line on stdin).
# Prints `web=`, `tests=`, `evaltests=`, `image=`, `evaldash=` and `pydeps=` (each true or false)
# for $GITHUB_OUTPUT.
#
#   web    the web job: apps/web/, the size check it runs (scripts/check_page_size.mjs), plus the four files outside it that web tests read
#          (src/lib/collection-scopes.test.ts reads datapipeline/registry/works.json;
#          src/lib/collections.test.ts reads services/api/app/rag/constants.py;
#          src/lib/questions.test.ts reads services/api/app/curated_examples.json;
#          src/lib/fresh-visitor-defaults.test.ts reads services/api/theoeval/suites/fresh_visitor.json)
#   tests  the api-tests and datapipeline jobs: anything that is not documentation
#   evaltests  the api-eval job (services/api/tests/test_theoeval_*.py): services/api/, which those
#          tests import, and what they read outside it: the migrations, the dashboard's contract
#          samples and plain.ts, and the two docs/eval files below
#   image  the api-image job, which builds services/api/Dockerfile: services/api/
#   evaldash  the eval-dashboard job: apps/eval-dashboard/ (the local theoeval dashboard), and
#          services/api/theoeval/, which shapes the JSON the dashboard's types are checked against
#          (src/lib/contract.check.ts reads the samples theoeval.contract_samples writes)
#   pydeps the api-tests job's pip-audit step: the Python locks and the audit script
#
# Documentation is docs/ and any *.md, except docs/adr/, which datapipeline tests read
# (tests/test_papal_held.py checks ADR 0001's table), and docs/eval/trials.md, whose
# commands services/api/tests/test_theoeval_trials.py holds equal to `trial show`, and
# docs/eval/experiment-006.md, whose two prompts test_theoeval_final_selection.py checks. The workflow file counts for both.
# When a test starts reading a file outside these rules, add it here.
#
#   git diff --name-only HEAD^1 HEAD | scripts/ci_changes.sh
set -euo pipefail

web=false
tests=false
evaltests=false
image=false
evaldash=false
pydeps=false
while IFS= read -r path; do
  [ -z "$path" ] && continue
  case "$path" in
    apps/web/*|datapipeline/registry/works.json|services/api/app/rag/constants.py|services/api/app/curated_examples.json|services/api/theoeval/suites/fresh_visitor.json|.github/*|scripts/ci_changes.sh|scripts/check_page_size.mjs)
      web=true ;;
  esac
  case "$path" in
    docs/adr/*|docs/eval/trials.md|docs/eval/experiment-006.md) tests=true ;;
    docs/*|*.md) ;;
    *) tests=true ;;
  esac
  case "$path" in
    docs/eval/trials.md|docs/eval/experiment-006.md) evaltests=true ;;
    *.md) ;;
    services/api/*|supabase/migrations/*|apps/eval-dashboard/*|scripts/ci_postgres_tools.sh|.github/*|scripts/ci_changes.sh) evaltests=true ;;
  esac
  case "$path" in
    services/api/*|.github/*|scripts/ci_changes.sh) image=true ;;
  esac
  case "$path" in
    apps/eval-dashboard/*|services/api/theoeval/*|.github/*|scripts/ci_changes.sh) evaldash=true ;;
  esac
  case "$path" in
    services/api/requirements*.lock|datapipeline/requirements.lock|scripts/pip_audit.sh|.github/*|scripts/ci_changes.sh) pydeps=true ;;
  esac
done
echo "web=$web"
echo "tests=$tests"
echo "evaltests=$evaltests"
echo "image=$image"
echo "evaldash=$evaldash"
echo "pydeps=$pydeps"
