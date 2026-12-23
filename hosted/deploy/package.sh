#!/usr/bin/env bash
# Run on your own computer. Builds dist/ste-release.tar.gz from the committed code
# plus your local dictionary, with a hash list that deploy.sh checks.
#   bash hosted/deploy/package.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
[ -f data/ste-dict.json ] || { echo "data/ste-dict.json is missing. Run scripts/parse_ste.py." >&2; exit 1; }
git diff --quiet HEAD -- || { echo "Commit your changes first." >&2; exit 1; }
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
git archive HEAD mcp_server.py project-terms.yaml scripts/validate_ste.py hosted | tar -x -C "$stage"
mkdir -p "$stage/data" dist
cp data/ste-dict.json "$stage/data/"
(cd "$stage" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS)
tar -czf dist/ste-release.tar.gz -C "$stage" .
echo "built dist/ste-release.tar.gz from $(git rev-parse --short HEAD)"
