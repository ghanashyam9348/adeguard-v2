# Deploying for free

The website and API run in one [Vercel](https://vercel.com) project, and the database on
[Neon](https://neon.com). Both have a free plan. `vercel.json` sends `/api` to the API and everything
else to the website, so the browser sees one address and the login cookie stays same-site.

## Steps

1. **Neon:** create a project with Postgres 17, in AWS US East (N. Virginia), next to Vercel's default region.
   Copy two connection strings: *direct* (pooling off) and *pooled* (pooling on).
2. **Fill the database.** Put the direct string in `.env`, which is not in git:

   ```
   CLOUD_DATABASE_URL=postgresql://...
   ```

   Then, in `backend/`, with the local database running:

   ```sh
   uv run adeguard-copy-to-cloud                          # tables and data; no accounts
   uv run adeguard-create-admin you@example.com --cloud
   ```

3. **Publish the models** as a GitHub release. The API downloads them from there:

   ```sh
   uv run python -m adeguard.ml.remote ../artifacts ../dist/models   # also updates models.json
   gh release create models-v1 ../dist/models/* --title "Models v1" --notes "See docs/MODEL_CARD.md"
   ```

4. **Vercel:** import the GitHub repository, keep the root folder, and add two settings:
   `DATABASE_URL` (the pooled string) and `JWT_SECRET` (`openssl rand -hex 32`). Deploy.
   Every push to `main` then deploys again.

For new models, use a new release name and change `MODELS_URL` in `backend/main.py`. Never replace the
files of an existing release: running servers check them against `models.json`.

## What the free plans changed

| Limit | Answer |
|---|---|
| 500 MB per Python package | Pandas is an optional extra, and the models (298 MB) are downloaded to `/tmp` on first use and checked by hash |
| 2 GB memory, 1 CPU | One analysis at a time, one passage per model run, one thread |
| No always-on process | The open page asks the API to work on its batch for a few seconds at a time |
| 4 CPU hours a month | Each started 1,000 characters count as one check: 100 a day per account, 200 for all accounts together |

Memory and sizes were measured in a container with one CPU core, 2 GB and a read-only disk. Times were
measured on the live site on 1 January 2027, one or two runs each.

| | |
|---|---|
| Python packages | 265 MB |
| Peak memory of the process | 1.0 GB |
| Database | 130 MB of Neon's 1 GB |
| First check after a start, models included | 5–6 s |
| Ten short reports, models already loaded | 2.6 s |
| Longest text allowed (10,000 characters) | 35 s |

## Schema changes

Run `uv run adeguard-copy-to-cloud` only for the first setup. Later migrations:

```sh
DATABASE_URL="<direct string>" uv run alembic upgrade head
```
