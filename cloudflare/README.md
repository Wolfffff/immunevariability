# Deploying immunevariability.org

- Site: static Shinylive export on GitHub Pages, built by `.github/workflows/deploy.yml` from the repo `Wolfffff/immunevariability`.
- Per-gene data: one parquet per gene (17,103 files, ~220 MB) served by a free Cloudflare Worker with static assets, at `https://data.immunevariability.org/persample/<GENE>.parquet`. Not R2.
- DNS is on Cloudflare.

## Site (GitHub Pages)

- Repo Settings > Pages > Source: GitHub Actions.
- Custom domain: `immunevariability.org`, Enforce HTTPS on. The workflow also writes `docs/CNAME`.
- DNS records at Cloudflare, all DNS only (grey cloud):

| Type  | Name | Content |
|-------|------|---------|
| A     | @    | 185.199.108.153 |
| A     | @    | 185.199.109.153 |
| A     | @    | 185.199.110.153 |
| A     | @    | 185.199.111.153 |
| CNAME | www  | wolfffff.github.io |

- The workflow rewrites `DATA_BASE` in `static_app/modules/data.py` to `https://data.immunevariability.org` at build time. The committed value (`site_data`) is for local testing.
- Every push to `main` redeploys. To run it by hand: `gh workflow run deploy.yml`.

## Data Worker

Worker name: `immunevariability-data`. Custom domain: `data.immunevariability.org`, attached by the script's `--domain` flag.

```bash
npx wrangler login          # once
cloudflare/deploy_data_worker.sh
```

The script stages `site_data/persample` in a temp folder with a `_headers` file and runs `wrangler deploy --assets` from there. Headers come from `_headers`:

- `Access-Control-Allow-Origin: *`
- `Cache-Control: public, max-age=31536000, immutable`

The free Worker limit is 20,000 files; this set is 17,103. Env overrides: `WORKER_NAME`, `DATA_DOMAIN` (empty means workers.dev only).

## Updating the data

Rebuild the per-gene files, then redeploy:

```bash
python tools/split_persample.py data/v_persample.parquet site_data
cloudflare/deploy_data_worker.sh
```

Because of the immutable caching, never overwrite files in place. Put changed data under a new prefix (e.g. `persample-v2`) and update the path the app uses (`DATA_BASE` or the `persample` path in `static_app/modules/data.py`), then push.

## Check it

```bash
curl -sI https://data.immunevariability.org/persample/CD3E.parquet
```

Expect `200` and `access-control-allow-origin: *`. Then open https://immunevariability.org and confirm gene pages load data.

## Alternative: R2

Not used now. `cloudflare/upload_data.sh` syncs the files to the R2 bucket `immune-variability-data` with rclone, and `cloudflare/cors.json` holds the CORS rule. R2 must be enabled in the Cloudflare dashboard first (payment method required). Apply the CORS rule with:

```bash
npx wrangler r2 bucket cors set immune-variability-data --file cloudflare/cors.json
```
