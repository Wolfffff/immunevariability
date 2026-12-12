#!/usr/bin/env bash
# Sync site_data/persample (incl. _index.json) to the Cloudflare R2 bucket
# immune-variability-data under the prefix persample/.
#
# One-time rclone setup (run this yourself, with your own R2 API credentials):
#   rclone config create r2 s3 provider=Cloudflare access_key_id=<KEY_ID> secret_access_key=<SECRET> endpoint=https://<ACCOUNT_ID>.r2.cloudflarestorage.com acl=private no_check_bucket=true
#
# Env: RCLONE_REMOTE (default: r2)
#
# NOTE: files are uploaded with "Cache-Control: immutable, max-age=1 year".
# Browsers and the CDN will not revalidate them, so changed data must go to a
# NEW prefix (e.g. persample-v2/) and the app's data URL updated accordingly,
# rather than overwriting persample/ in place.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

SRC="site_data/persample"
REMOTE="${RCLONE_REMOTE:-r2}"
DEST="${REMOTE}:immune-variability-data/persample"

if [[ ! -d "$SRC" ]]; then
  echo "error: source directory $SRC not found" >&2
  exit 1
fi
if [[ ! -f "$SRC/_index.json" ]]; then
  echo "error: $SRC/_index.json missing" >&2
  exit 1
fi

echo "Source: $SRC ($(find "$SRC" -type f | wc -l | tr -d ' ') files)"
echo "Target: $DEST"

rclone sync "$SRC" "$DEST" \
  --header-upload "Cache-Control: public, max-age=31536000, immutable" \
  --transfers 32 --checkers 32 \
  --fast-list \
  --s3-no-check-bucket \
  --progress
