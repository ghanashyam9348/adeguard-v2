# ADEGuard

**Explore vaccine side-effect reports, find unusual patterns, and check how serious a new report looks.**

[Open the live site](https://adeguard-v2-muqi.vercel.app) ·
[Architecture](docs/ARCHITECTURE.md) ·
[Model card](docs/MODEL_CARD.md) ·
[Safety signals](docs/SIGNALS.md) ·
[Deploying](docs/DEPLOY.md)

![ADEGuard home page](docs/images/home.png)

VAERS, the US vaccine safety reporting system, receives thousands of free-text reports. Reading them all to
find the serious or unusual ones is slow. ADEGuard makes 19,980 reports from 2025 searchable and helps a
reviewer decide what to read first.

> VAERS reports are unverified and do not show that a vaccine caused an event.
> This is a portfolio project, not a medical device.

## What it does

| | |
|---|---|
| **Search reports** | Filter by words, vaccine, symptom, age and outcome, and export to CSV |
| **Safety signals** | Shows symptoms reported unusually often with one vaccine, adjusted for age |
| **Report groups** | Puts similar reports together and sorts the groups into clinical areas |
| **Check a report** | Estimates seriousness, shows which passages raised the score, marks reactions and drugs, and finds similar cases |
| **Check many reports** | Up to 100 at once, most likely serious first |

![Safety signals page](docs/images/signals.png)

## Results

Measured on data the models had not seen, with the 8-bit files the site runs:

| Task | ADEGuard | Simple baseline |
|---|---|---|
| Spot serious reports (average precision, later months) | **0.887** | 0.849, TF-IDF |
| Find reactions in text (exact F1, ADE Corpus) | **0.848** | 0.485, dictionary |
| Find drugs in text (exact F1, ADE Corpus) | **0.912** | 0.810, dictionary |
| Find similar reports (symptom overlap) | 0.315 | **0.325**, TF-IDF |

The seriousness model finds 84% of serious reports, and 75% of its flags are right. Its advantage over TF-IDF is
mostly on text written by manufacturers. The [model card](docs/MODEL_CARD.md) has the intervals, the splits and
the known weak spots.

## Built with

| | |
|---|---|
| Website | React 19, TypeScript, Vite, TanStack Query, Tailwind |
| API | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Data | Postgres with pgvector and full-text search |
| Models | BioBERT (fine-tuned), MiniLM embeddings, UMAP, HDBSCAN, ONNX Runtime on CPU |
| Quality | pytest, Vitest, Playwright with accessibility checks, mypy strict, Ruff, GitHub Actions |
| Hosting | Vercel and Neon, both on free plans |

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/), Node 24 and the three 2025
[VAERS CSV files](https://vaers.hhs.gov/data.html).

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

The API needs the trained models in `artifacts/` and refuses to start without them. The
[model card](docs/MODEL_CARD.md#reproduce) lists the commands that build and register them.

Then the website, in `web/`:

```sh
npm ci
npm run dev                               # http://localhost:5173
npm run api                               # after changing the API: regenerate its TypeScript types
```

## Test it

```sh
cd backend && uv run ruff check . && uv run mypy && uv run pytest
cd web && npm run lint && npm test && npm run e2e
```

The tests need the database running, but not the models. They recreate their own `adeguard_test` database.
