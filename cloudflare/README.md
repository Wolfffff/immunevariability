# Deploying immunevariability.org

Architecture:

- Static Shinylive site on GitHub Pages at `immunevariability.org` (built by `.github/workflows/deploy.yml`).
- Per-gene parquet data (17,102 files, ~220 MB) in Cloudflare R2 bucket `immune-variability-data`, served at `https://data.immunevariability.org/persample/<GENE>.parquet`.
- DNS on Cloudflare.

Do the steps in order. Replace `<ZONE_ID>` and `<ACCOUNT_ID>` (both are on the Cloudflare dashboard: open the immunevariability.org zone, Overview page, right sidebar, API section).

## 1. Prerequisites

Log in to Cloudflare with wrangler (opens a browser):

```bash
npx wrangler login
```

Confirm it worked:

```bash
npx wrangler whoami
```

Install rclone:

```bash
brew install rclone
```

Install and log in to the GitHub CLI:

```bash
brew install gh
```

```bash
gh auth login
```

R2 must be enabled on the account (Cloudflare dashboard > R2 Object Storage > Purchase/Enable; the free tier covers this data, but a payment method is required).

## 2. Create the bucket

```bash
npx wrangler r2 bucket create immune-variability-data
```

Dashboard alternative: R2 Object Storage > Create bucket > name `immune-variability-data` > Create.

## 3. Attach the custom domain data.immunevariability.org

Dashboard: R2 Object Storage > `immune-variability-data` > Settings > Custom Domains > Connect Domain > enter `data.immunevariability.org` > Continue > Connect Domain. Cloudflare creates the DNS record and certificate automatically. Status should change to Active within a minute or two.

Wrangler alternative (both flags are required):

```bash
npx wrangler r2 bucket domain add immune-variability-data --domain data.immunevariability.org --zone-id <ZONE_ID>
```

Check it:

```bash
npx wrangler r2 bucket domain list immune-variability-data
```

Do NOT enable the `r2.dev` public URL (Settings > Public Development URL; leave it Disabled). The custom domain is the only public path; it also gives you Cloudflare caching.

## 4. CORS rule

The app runs on `https://immunevariability.org` and fetches from `data.immunevariability.org`, so the bucket must allow that origin.

Dashboard: R2 > `immune-variability-data` > Settings > CORS Policy > Add CORS policy > JSON tab, paste:

```json
[
  {
    "AllowedOrigins": [
      "https://immunevariability.org",
      "https://www.immunevariability.org"
    ],
    "AllowedMethods": ["GET", "HEAD"],
    "AllowedHeaders": ["*"],
    "MaxAgeSeconds": 86400
  }
]
```

Wrangler alternative: the rule is committed as `cloudflare/cors.json` (note the different shape from the dashboard JSON: a `rules` wrapper with lowercase keys, origins/methods/headers nested under `allowed`).

Apply it:

```bash
npx wrangler r2 bucket cors set immune-variability-data --file cloudflare/cors.json
```

Check it:

```bash
npx wrangler r2 bucket cors list immune-variability-data
```

For local testing against R2 (for example the app served from `python -m http.server 8000`), temporarily add `"http://localhost:8000"` to the origins list, re-apply, and remove it again when done.

## 5. R2 API token, upload, verify

Create the token: Cloudflare dashboard > R2 Object Storage > Manage API Tokens (right side of the overview page) > Create API token. Set:

- Permissions: Object Read & Write
- Specify bucket(s): Apply to specific buckets only > `immune-variability-data`
- TTL: as you like

Click Create API Token and copy the Access Key ID and Secret Access Key now (the secret is shown once). Your Account ID is shown on the same page.

Create the rclone remote (the remote name `r2` is what `upload_data.sh` expects by default; override with `RCLONE_REMOTE`):

```bash
rclone config create r2 s3 provider=Cloudflare access_key_id=<ACCESS_KEY_ID> secret_access_key=<SECRET_ACCESS_KEY> endpoint=https://<ACCOUNT_ID>.r2.cloudflarestorage.com acl=private no_check_bucket=true
```

Confirm the remote works:

```bash
rclone lsd r2:
```

Upload (from the repo root). The script syncs `site_data/persample` (including `_index.json`) to `immune-variability-data/persample` using the rclone remote named by `RCLONE_REMOTE` (default `r2`):

```bash
./cloudflare/upload_data.sh
```

The deploy workflow rewrites `DATA_BASE` in `static_app/modules/data.py` to `https://data.immunevariability.org` at build time, so the app fetches `https://data.immunevariability.org/persample/<GENE>.parquet`.

Verify the file is served (expect `HTTP/2 200` and `content-type` of parquet or octet-stream; a second request should show `cf-cache-status: HIT`):

```bash
curl -I https://data.immunevariability.org/persample/CD3E.parquet
```

Verify the index file:

```bash
curl -I https://data.immunevariability.org/persample/_index.json
```

Verify CORS (expect an `access-control-allow-origin: https://immunevariability.org` header):

```bash
curl -sI -H "Origin: https://immunevariability.org" https://data.immunevariability.org/persample/CD3E.parquet
```

If the CORS header is missing, check that the rule was saved (step 4) and that you sent the exact origin, with no trailing slash. After changing CORS you may need to wait a minute or purge the cache for that URL (Caching > Configuration > Purge Cache > Custom Purge).

## 6. DNS for GitHub Pages (Cloudflare DNS)

### 6a. Remove the old Cloudflare Worker/Containers setup first

An earlier version attached `immunevariability.org` and `www.immunevariability.org` as Worker custom domains (routes in an old `wrangler.jsonc`). Those are managed records that block you from adding A records for the same names, so remove them first.

Dashboard: Workers & Pages > the `immune-variability` worker > Settings > Domains & Routes > delete the custom domains `immunevariability.org` and `www.immunevariability.org` (and any routes).

Or, if the worker was deployed, delete the whole worker (this also removes its custom domains; it asks for confirmation):

```bash
npx wrangler delete immune-variability
```

Then open DNS > Records for the zone and delete any leftover apex or `www` A/AAAA/CNAME records that do not point at GitHub. Keep the `data` record that R2 created in step 3.

### 6b. Add the GitHub Pages records

DNS > Records > Add record. Add all eight apex records (Name `@`, Proxy status DNS only, TTL Auto):

| Type | Name | Content |
|------|------|---------|
| A | @ | 185.199.108.153 |
| A | @ | 185.199.109.153 |
| A | @ | 185.199.110.153 |
| A | @ | 185.199.111.153 |
| AAAA | @ | 2606:50c0:8000::153 |
| AAAA | @ | 2606:50c0:8001::153 |
| AAAA | @ | 2606:50c0:8002::153 |
| AAAA | @ | 2606:50c0:8003::153 |

And the www record:

| Type | Name | Target |
|------|------|--------|
| CNAME | www | wolfffff.github.io |

(Use `wolfffff.github.io`, the account domain only, never the repo name.) All of these must be DNS only (grey cloud), at least until GitHub has issued the certificate. Proxying (orange cloud) can break certificate issuance and the HTTPS check. If you want Cloudflare proxying afterwards, set SSL/TLS mode to Full (strict) first; the simplest setup is to leave them grey.

Check propagation:

```bash
dig +short immunevariability.org A
```

```bash
dig +short www.immunevariability.org CNAME
```

## 7. GitHub repo and Pages

Optional but recommended: verify the domain at the account level so nobody else can claim it. GitHub > your avatar > Settings > Pages > Add a domain > `immunevariability.org`. GitHub shows a TXT record named `_github-pages-challenge-Wolfffff` with a value; add it in Cloudflare DNS (type TXT, name `_github-pages-challenge-Wolfffff`, content = the value GitHub gives you), then click Verify.

The local folder is not a git repo yet. Create and push it (example; Pages on a free plan requires a public repo):

```bash
git init -b main
```

```bash
git add .
```

```bash
git commit -m "Static site"
```

```bash
gh repo create immune-variability --public --source . --push
```

Before the first commit, make sure large or unneeded things (`node_modules`, `data`, local parquet copies, `__pycache__`) are in `.gitignore`.

Then in the repo on GitHub: Settings > Pages:

1. Build and deployment > Source: GitHub Actions.
2. Custom domain: `immunevariability.org` > Save. (The workflow also writes `docs/CNAME`, which keeps this setting.)
3. Wait for the DNS check to pass and the certificate to be issued (can take up to about an hour), then tick Enforce HTTPS.

Trigger or watch the deployment:

```bash
gh workflow run deploy.yml
```

```bash
gh run watch
```

(The workflow also runs on push to the branch it is configured for.) Then open https://immunevariability.org and confirm gene pages load data (browser dev tools > Network: requests to `data.immunevariability.org` should be 200 with an `access-control-allow-origin` header).

## 8. Updating the data later

Parquet files are served with long, immutable caching, so overwriting a file in place can leave visitors and Cloudflare's edge on the old copy. Preferred approach: upload the new version under a new prefix and point the app at it.

1. Upload to a new prefix, for example `persample-v2/` (edit the destination path in `upload_data.sh`, or run rclone directly):

```bash
rclone copy data/persample r2:immune-variability-data/persample-v2 --progress --transfers 32
```

2. Change `DATA_BASE` (or the path) in the app to `https://data.immunevariability.org/persample-v2`, commit and push to redeploy.
3. Once the new site is live, delete the old prefix if you want:

```bash
rclone purge r2:immune-variability-data/persample
```

If you must overwrite in place instead, purge the cache afterwards: Cloudflare dashboard > zone > Caching > Configuration > Purge Cache > Custom Purge > enter the URLs (or purge everything for the `data.` hostname).
