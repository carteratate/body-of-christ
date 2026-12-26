#!/usr/bin/env bash
# Finds PostgreSQL's initdb and pg_ctl, installing the package if the runner lacks it, and
# puts them on the job's PATH. Called by the api and datapipeline jobs in ci.yml.
# No pipefail: a missing install makes `ls` fail, and that must lead to the install.
set -e
bin=$(ls -d /usr/lib/postgresql/*/bin 2>/dev/null | sort -V | tail -1)
if [ -z "$bin" ]; then
  sudo apt-get update -qq
  sudo apt-get install -y -qq --no-install-recommends postgresql
  bin=$(ls -d /usr/lib/postgresql/*/bin | sort -V | tail -1)
fi
echo "$bin" >> "$GITHUB_PATH"
"$bin/initdb" --version
