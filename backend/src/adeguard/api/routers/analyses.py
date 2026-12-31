import math
import time
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload, selectinload

from adeguard import jobs
from adeguard.analysis import run_analysis
from adeguard.api.deps import CurrentUser, Db, Models, limit
from adeguard.api.schemas import (
    AnalysisOut,
    AnalysisSummary,
    BatchDetail,
    BatchItemOut,
    BatchOut,
)
from adeguard.config import get_settings
from adeguard.db.models import Analysis, Batch, BatchItem

router = APIRouter(tags=["analyses"])

DAILY_ANALYSES = 100  # each started 1,000 characters count as one
MAX_BATCH = 100
STEP_SECONDS = 3

# PostgreSQL text cannot store NUL characters.
Narrative = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=10, max_length=10_000, pattern=r"^[^\x00]*$"
    ),
]


class AnalysisRequest(BaseModel):
    narrative: Narrative


class BatchRequest(BaseModel):
    narratives: list[Narrative] = Field(min_length=1, max_length=MAX_BATCH)


def spend(session: Db, user: CurrentUser, narratives: list[str]) -> None:
    """Count against the daily limits. Time grows with length, so long texts count for more."""
    cost = sum(math.ceil(len(n) / 1000) for n in narratives)
    limit(session, f"analyses:{user.id}", DAILY_ANALYSES, timedelta(days=1), cost)
    if total := get_settings().daily_analyses_total:
        limit(session, "analyses:all", total, timedelta(days=1), cost)


@router.post("/analyses", status_code=201)
def analyze(body: AnalysisRequest, session: Db, user: CurrentUser, analyzer: Models) -> AnalysisOut:
    spend(session, user, [body.narrative])
    analysis = run_analysis(session, analyzer, user.id, body.narrative)
    session.commit()
    return AnalysisOut.model_validate(analysis)


@router.get("/analyses")
def list_analyses(
    session: Db,
    user: CurrentUser,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[AnalysisSummary]:
    rows = session.scalars(
        select(Analysis)
        .where(Analysis.user_id == user.id)
        .order_by(Analysis.created_at.desc(), Analysis.id)
        .offset(offset)
        .limit(limit)
    )
    return [
        AnalysisSummary(
            id=a.id,
            created_at=a.created_at,
            excerpt=a.narrative[:200],
            serious_probability=a.serious_probability,
            flagged=a.result["flagged"],
        )
        for a in rows
    ]


def own_analysis(session: Db, user: CurrentUser, analysis_id: uuid.UUID) -> Analysis:
    analysis = session.get(Analysis, analysis_id)
    # The same answer for "not yours" and "does not exist", so ids cannot be probed.
    if analysis is None or analysis.user_id != user.id:
        raise HTTPException(404, "Analysis not found")
    return analysis


@router.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: uuid.UUID, session: Db, user: CurrentUser) -> AnalysisOut:
    return AnalysisOut.model_validate(own_analysis(session, user, analysis_id))


@router.delete("/analyses/{analysis_id}", status_code=204)
def delete_analysis(analysis_id: uuid.UUID, session: Db, user: CurrentUser) -> None:
    session.delete(own_analysis(session, user, analysis_id))
    session.commit()


@router.post("/batches", status_code=202)
def create_batch(body: BatchRequest, session: Db, user: CurrentUser) -> BatchOut:
    """Store narratives and return at once. POST /batches/{id}/work then processes them."""
    spend(session, user, body.narratives)
    batch = Batch(user_id=user.id)
    batch.items = [BatchItem(position=i, narrative=n) for i, n in enumerate(body.narratives, 1)]
    session.add(batch)
    session.commit()
    return BatchOut(
        id=batch.id, created_at=batch.created_at, total=len(body.narratives), done=0, failed=0
    )


@router.get("/batches")
def list_batches(session: Db, user: CurrentUser) -> list[BatchOut]:
    status = BatchItem.status
    rows = session.execute(
        select(
            Batch.id,
            Batch.created_at,
            func.count().label("total"),
            func.count().filter(status == "done").label("done"),
            func.count().filter(status == "failed").label("failed"),
        )
        .join(BatchItem, BatchItem.batch_id == Batch.id)
        .where(Batch.user_id == user.id)
        .group_by(Batch.id)
        .order_by(Batch.created_at.desc())
        .limit(50)
    )
    return [BatchOut.model_validate(dict(r._mapping)) for r in rows]


@router.get("/batches/{batch_id}")
def get_batch(batch_id: uuid.UUID, session: Db, user: CurrentUser) -> BatchDetail:
    batch = session.get(
        Batch,
        batch_id,
        options=[selectinload(Batch.items).options(joinedload(BatchItem.analysis))],
    )
    if batch is None or batch.user_id != user.id:
        raise HTTPException(404, "Batch not found")
    statuses = [i.status for i in batch.items]
    return BatchDetail(
        id=batch.id,
        created_at=batch.created_at,
        total=len(statuses),
        done=statuses.count("done"),
        failed=statuses.count("failed"),
        items=[
            BatchItemOut.model_validate(
                {
                    "position": i.position,
                    "status": i.status,
                    "excerpt": i.narrative[:200],
                    "analysis_id": i.analysis_id,
                    "serious_probability": i.analysis and i.analysis.serious_probability,
                    "flagged": i.analysis and i.analysis.result["flagged"],
                }
            )
            for i in batch.items
        ],
    )


@router.post("/batches/{batch_id}/work", status_code=204)
def work_on_batch(batch_id: uuid.UUID, session: Db, user: CurrentUser, analyzer: Models) -> None:
    """Process narratives for a few seconds. Call again until none are pending.

    This needs no process that runs all the time, which free hosts do not offer.
    """
    batch = session.get(Batch, batch_id)
    if batch is None or batch.user_id != user.id:
        raise HTTPException(404, "Batch not found")
    stop = time.monotonic() + STEP_SECONDS
    while jobs.process_next(session, analyzer, batch_id, user.id) and time.monotonic() < stop:
        pass
