# Architecture

## The running system

```mermaid
flowchart LR
    user([Browser])
    subgraph vercel [Vercel, one address]
        web[Website<br/>React + TypeScript]
        api[API<br/>FastAPI + ONNX Runtime]
    end
    db[(Neon<br/>Postgres + pgvector)]
    release[GitHub release<br/>model files]

    user -->|pages| web
    user -->|/api| api
    api <-->|data, vectors, queue, limits| db
    release -->|first use, checked by hash| api
```

Website and API share one address, so the login cookie never crosses sites and no CORS rules are needed.
The API keeps no state of its own between requests. Vercel can start or stop copies at any time.

## How the data gets there

This part runs on a developer machine, not in the cloud.

```mermaid
flowchart LR
    csv[VAERS CSV files] -->|adeguard-load| pg[(Local Postgres)]
    ade[ADE Corpus] --> train
    pg --> train[Training on a GPU<br/>ml/]
    train -->|8-bit ONNX, re-scored| art[Model files]
    train -->|embeddings, groups| pg
    pg <-->|adeguard-signals| stats[Signal statistics]
    pg -->|adeguard-copy-to-cloud| neon[(Neon)]
    art --> rel[GitHub release]
```

Training libraries stay in `ml/`, so the API needs neither PyTorch nor a GPU.

## Checking one report

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant P as Postgres
    B->>A: POST /api/analyses with the text
    A->>P: Check the account and daily limits
    Note over A: Seriousness score and the passages behind it
    Note over A: Reactions and drugs, then an embedding
    A->>P: Find the 5 nearest reports (HNSW index)
    A->>P: Save the result and the model versions
    A-->>B: Result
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

## Decisions

**Data**

- **Normalized, not joined.** Joining the raw files gives 38,287 rows for 19,980 reports. Sampling from that
  join would put the same narrative in both training and test data.
- **Only the latest revision counts.** VAERS reissues a report when follow-up arrives. Vaccines and
  symptoms are taken from the same revision as the report. An older file never overwrites a newer one.
- **Seriousness comes from recorded outcomes,** as a generated column, not from words in the
  narrative. Predicting keyword-derived labels from the same text is circular.
- **"None" is an answer.** 2,777 reports state "none" or "N/A" for allergies. Pandas drops those as
  missing by default.
- **Repeatable loads.** Staging with `COPY` and merging in one transaction means a failed load
  changes nothing. Each run records file checksums.
- **Migrations are a separate step,** not run when the API starts, so copies cannot race on them.

**Models**

- **Exports are re-scored.** The first ONNX export of the seriousness model fell from 0.965 to 0.509
  ROC-AUC without any error, because the exporter merged two identical example inputs. Each export is now
  compared with the original model, and the final 8-bit file is evaluated on the test set.
- **Every analysis names its model** by a hash of the file that produced it.
- **Groups have names, not just dots on a map.** Keyword rules sort them into clinical areas. A group with
  error codes but 10% or more serious reports is set aside for review, so that paperwork terms cannot hide harm.

**API**

- **Postgres is also the queue and the rate limiter.** Requests claim rows with `FOR UPDATE SKIP LOCKED`, and a
  crashed server's row is released automatically. The open page drives its batch, so there is no worker to run,
  and no Redis. Limits hold across all copies of the API.
- **Sessions.** 15-minute access tokens, plus single-use refresh tokens in an HttpOnly, SameSite=Strict cookie,
  stored hashed. Replaying a used token revokes the whole session. Accounts are checked on every request, so
  disabling one takes effect at once.
- **Private text stays private.** Search terms and narratives stay out of the logs, and ONNX Runtime's telemetry is
  switched off. Deleting a user deletes the text they submitted.

**Website**

- **Types come from the API.** They are generated from its OpenAPI description, and CI fails if the two
  drift apart.
- **The access token is kept in memory only.** Filters live in the URL, so any view can be shared.
- **Browser tests use the real API and database,** with invented reports and stand-in models. They include
  automated accessibility checks of the pages in light and dark.

What the free hosting plans changed is in [Deploying](DEPLOY.md#what-the-free-plans-changed).
