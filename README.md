---
title: Immune Cell Transcriptional Variability
emoji: 📊
colorFrom: blue
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
short_description: Explore per-gene transcriptional variability in PBMCs
---

# Immune cell transcriptional variability: interactive companion

A shiny for Python app to explore the variability estimates (`v`) behind the paper.
The YAML block above is the Hugging Face Space configuration; keep it at the top of
this file.

## Run locally

```bash
python preprocess.py            # writes data/v_summary.parquet and data/v_persample.parquet
python preprocess_results.py    # writes data/results/
shiny run app.py
```

## Deploy to Google Cloud Run

`deploy_cloudrun.sh` uploads this directory, data included, to Cloud Build, which
builds the image from `Dockerfile`. Cloud Run then serves it. `.gcloudignore`
lists the files it does not upload.

1. Make the data files with the two preprocess scripts above.
2. Log in once: `gcloud auth login`.
3. Run `./deploy_cloudrun.sh <gcp-project-id>`.

The service is **private** unless you add `--public`. The script prints the
service URL. Run the script again to publish a new version.

## Deploy to Hugging Face Spaces (needs a PRO account)

`deploy_hf.py` uploads this directory to a Docker Space, which builds the image
from `Dockerfile`. Docker Spaces need a paid PRO account. Log in with
`hf auth login`, then run `python deploy_hf.py <user-or-org>/<space-name>`.
The Space is private unless you add `--public`.
