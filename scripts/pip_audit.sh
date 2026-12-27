#!/usr/bin/env bash
# Known vulnerabilities in what the API image and the datapipeline install. Any finding
# fails: upgrade it (scripts/lock_python_deps.sh --upgrade-package NAME), or, if it cannot
# apply to us, add its ID to IGNORE with a comment saying why.
# Run by ci.yml when a PR changes a lock, and by audit.yml every day.
set -euo pipefail
cd "$(dirname "$0")/.."

IGNORE=(
  # Pillow 13.0.0: a crash in ImageMath's integer divide and modulo. Nothing here uses
  # ImageMath, and 13.0.0 is the newest release. Remove this and upgrade once 13.1.0 is
  # on PyPI.
  CVE-2026-137940
)

status=0
for lock in services/api/requirements.lock datapipeline/requirements.lock; do
  echo "== $lock"
  pip-audit -r "$lock" --require-hashes --disable-pip --progress-spinner off \
    "${IGNORE[@]/#/--ignore-vuln=}" || status=1
done
exit "$status"
