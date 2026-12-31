# ADEGuard

Vaccine safety signal detection and adverse event analysis on
[VAERS](https://vaers.hhs.gov/data.html) data.

> VAERS reports are unverified and do not show that a vaccine caused an event.
> This is a portfolio project, not a medical device.

## Status

| Phase | State |
|---|---|
| 1. Foundation: tooling, Docker, CI | Done |
| 2. Database and VAERS loader | Done |
| 3. ML: seriousness, NER, explanations, similar reports | Done, see the [model card](docs/MODEL_CARD.md) |
| 4. Safety signals (PRR / ROR) | Done, see [signals](docs/SIGNALS.md) |
| 5. API: auth, search, export, batch jobs | Done |
| 6. React + TypeScript frontend | Done |
| 7. Cloud deployment | Ready, see [deploying](docs/DEPLOY.md) |

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/) and the three 2025 VAERS CSV files.

```sh
cp .env.example .env
docker compose up -d --wait db
cd backend
uv sync
uv run alembic upgrade head
uv run adeguard-load <folder with the 2025VAERS*.csv files>
uv run adeguard-signals                   # after every load
uv run adeguard-create-admin you@example.com
docker compose up -d --build api          # http://localhost:8000/docs
```

The API needs the trained models in `artifacts/`; the [model card](docs/MODEL_CARD.md) lists the
commands that build and register them. The API refuses to start without them.

Checks: `uv run ruff check .`, `uv run mypy`, `uv run pytest`. Tests recreate their own
`adeguard_test` database.

Training lives in `ml/`, a separate project, so its GPU libraries never reach the API image. The API
runs 8-bit ONNX models on CPU. Trained models are written to `artifacts/`, which is not in git.

Then the web app, in `web/`:

```bash
npm ci
npm run dev                               # http://localhost:5173
npm test && npm run e2e                   # e2e needs the database running, not the models
npm run api                               # after changing the API: regenerate its TypeScript types
```

## Data model

```mermaid
erDiagram
    reports ||--o{ report_vaccines : lists
    vaccines ||--o{ report_vaccines : ""
    reports ||--o{ report_symptoms : "coded with"
    symptoms ||--o{ report_symptoms : ""
    reports ||--o| report_embeddings : ""
    clusters |o--o{ report_embeddings : groups
    symptoms ||--o{ signals : ""
    users ||--o{ batches : queues
    batches ||--o{ batch_items : ""
    batch_items |o--o| analyses : ""
    users ||--o{ refresh_tokens : ""
    users ||--o{ analyses : submits
    model_versions ||--o{ analyses : produced
    users |o--o{ audit_logs : ""
```

The 2025 files (received through 29 August) give 19,980 reports, 26,839 vaccine doses and
65,251 report-symptom pairs. 2,053 reports (10.3%) have a serious outcome.

## Design decisions

- **Normalized, not joined.** Joining the raw files gives 38,287 rows for 19,980 reports. The first
  version of this project sampled from that join, so about 28% of its NER test texts also
  appeared in the training or validation data.
- **Only the latest revision counts.** VAERS reissues a report when follow-up arrives. Vaccines and
  symptoms are taken from the same revision as the report. An older file never overwrites a newer one.
- **Seriousness comes from recorded outcomes,** as a generated column, not from words in the
  narrative. Predicting keyword-derived labels from the same text is circular.
- **"None" is an answer.** 2,777 reports state "none" or "N/A" for allergies. Pandas drops those as
  missing by default.
- **Repeatable loads.** Staging with `COPY` and merging in one transaction means a failed load
  changes nothing. Each run records file checksums.
- **Migrations are a separate step,** not run at container start, so replicas cannot race on them.
- **Exports are re-scored.** The first ONNX export of the seriousness model fell from 0.965 to 0.509
  ROC-AUC without any error, because the exporter merged two identical example inputs. Each export is now
  compared with the original model, and the final 8-bit file is evaluated on the test set.
- **Postgres is also the queue and the rate limiter.** Requests claim rows with `FOR UPDATE SKIP LOCKED`; a
  crashed server's row is released automatically. The open page drives its batch, so no worker process is needed. Limits hold across API instances. No Redis to run.
- **Sessions.** 15-minute access tokens, plus single-use refresh tokens in an HttpOnly, SameSite=Strict cookie,
  stored hashed. Replaying a used token revokes the whole session. Accounts are checked on every request, so
  disabling one takes effect at once.
- **Every analysis names its model** by a hash of the file that produced it.
- **Search terms and narratives stay out of the logs,** and ONNX Runtime's telemetry is switched off.
  Deleting a user deletes the text they submitted.
- **Frontend types come from the API.** They are generated from its OpenAPI description, and CI fails if the two
  drift apart.
- **The access token is kept in memory only.** Filters live in the URL, so any view can be shared.
- **Browser tests use the real API and database,** with invented reports and stand-in models. They include
  automated accessibility checks of the pages in light and dark.
- **Clusters are shown as named groups, not just a scatter plot.** Keyword rules sort them into clinical areas.
  A group with error codes but 10% or more serious reports is set aside for review, so that paperwork terms
  cannot hide harm.
