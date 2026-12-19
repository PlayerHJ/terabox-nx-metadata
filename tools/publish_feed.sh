#!/usr/bin/env bash
# Only explicit files from successful builders and their state records are staged.
set -euo pipefail
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
exec python tools/publish_snapshot.py "$@"
