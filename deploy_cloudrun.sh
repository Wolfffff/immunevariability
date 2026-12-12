#!/usr/bin/env bash
# Build the app image from Dockerfile with Cloud Build and deploy it to Cloud Run.
# Usage: ./deploy_cloudrun.sh <gcp-project-id> [--public]
# Needs the gcloud CLI, logged in with `gcloud auth login`.
set -euo pipefail

SERVICE='immune-variability'
# us-west1 is a Cloud Run free-tier region.
REGION='us-west1'

if [[ $# -lt 1 ]]; then
    echo 'Usage: ./deploy_cloudrun.sh <gcp-project-id> [--public]' >&2
    exit 1
fi
PROJECT="$1"
# Private by default: the service then needs a Google login with IAM access.
ACCESS='--no-allow-unauthenticated'
if [[ "${2:-}" == '--public' ]]; then
    ACCESS='--allow-unauthenticated'
fi

cd "$(dirname "$0")"

# The data files are gitignored, so a fresh clone does not have them.
# Importing the app's data modules loads every file the app reads at startup,
# so a missing, empty or broken file fails here, not in the deployed service.
python -c 'import modules.data, modules.results_data' || {
    echo 'The app data does not load; run preprocess.py and preprocess_results.py.' >&2
    exit 1
}

gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
    artifactregistry.googleapis.com --project "$PROJECT"

# --port: the Dockerfile serves on 7860, not Cloud Run's default 8080.
# --min-instances 0: the service stops when nobody uses it, so it costs nothing then.
# --max-instances 2: a limit on cost if the link gets a lot of traffic.
# --timeout 3600: a shiny session is one websocket, which Cloud Run closes at
#   this timeout; the default of 300 s would disconnect a visitor every 5 min.
# --session-affinity: sends a visitor's requests to the instance that holds
#   their shiny session.
gcloud run deploy "$SERVICE" \
    --project "$PROJECT" \
    --region "$REGION" \
    --source . \
    --port 7860 \
    --cpu 1 \
    --memory 2Gi \
    --min-instances 0 \
    --max-instances 2 \
    --timeout 3600 \
    --session-affinity \
    "$ACCESS"
