#!/usr/bin/env bash
# Serve site_data/persample from a Cloudflare Worker's static assets (free plan,
# no R2 needed), the same way bimp-st serves its gene files and tiles:
#
#   site_data/persample/<gene>.parquet  ->  https://data.immunevariability.org/persample/<gene>.parquet
#
# A free Worker holds at most 20,000 files of at most 25 MiB each; this set is
# 17,103 files (~220 MB), so one Worker is enough.
# Needs `npx wrangler login` once. The files are staged in a temporary folder
# with a _headers file (CORS for the site's origins, long-lived cache), and
# wrangler runs from there, never from this repo (with no config file it would
# try to configure the folder itself).
#
# Usage: cloudflare/deploy_data_worker.sh
# Env:   WORKER_NAME (default immunevariability-data)
#        DATA_DOMAIN (default data.immunevariability.org; empty = workers.dev only)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/site_data/persample"
NAME="${WORKER_NAME:-immunevariability-data}"
DOMAIN="${DATA_DOMAIN-data.immunevariability.org}"

test -f "$SRC/_index.json" || { echo "no $SRC/_index.json (run tools/split_persample.py)"; exit 1; }
echo "$(find "$SRC" -type f | wc -l | tr -d ' ') files in $SRC"

ST="$(mktemp -d "${TMPDIR:-/tmp}/iv-data.XXXXXX")"
trap 'rm -rf "$ST"' EXIT
# The files never change in place (new data goes to a new prefix), so they
# are cached for a year. Origin is * because the data is public anyway and
# this also lets a local copy of the site (http://localhost) read it.
printf '/*\n  Access-Control-Allow-Origin: *\n  Cache-Control: public, max-age=31536000, immutable\n' > "$ST/_headers"
cp -c -R "$SRC" "$ST/persample" 2>/dev/null || cp -R "$SRC" "$ST/persample"

cd "$ST"
ARGS=(deploy --name "$NAME" --assets . --compatibility-date 2026-12-01)
[[ -n "$DOMAIN" ]] && ARGS+=(--domain "$DOMAIN")
CI=1 WRANGLER_SEND_METRICS=false npx --yes wrangler "${ARGS[@]}"
