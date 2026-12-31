"""Batch processing, with Postgres as the queue.

A claimed row stays locked until its result commits. If the process dies, Postgres releases the lock
and the row can be claimed again. SKIP LOCKED lets several requests share one batch.
"""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from adeguard.analysis import run_analysis
from adeguard.db.models import BatchItem
from adeguard.ml.analyzer import Analyzer

log = logging.getLogger(__name__)


def process_next(
    session: Session, analyzer: Analyzer, batch_id: uuid.UUID, user_id: uuid.UUID
) -> bool:
    """Process one waiting narrative. Returns False when none is left to claim."""
    item = session.scalar(
        select(BatchItem)
        .where(BatchItem.batch_id == batch_id, BatchItem.status == "pending")
        .order_by(BatchItem.position)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if item is None:
        session.rollback()
        return False
    try:
        with session.begin_nested():
            analysis = run_analysis(session, analyzer, user_id, item.narrative)
        item.analysis_id, item.status = analysis.id, "done"
    except Exception:
        # One bad narrative must not block the rest.
        log.exception("batch item %s failed", item.id)
        item.status = "failed"
    session.commit()
    return True
