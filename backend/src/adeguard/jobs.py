"""Background worker for batches, with Postgres as the queue.

A claimed row stays locked until its result commits. If the worker dies, Postgres releases the lock
and another worker picks the row up. SKIP LOCKED lets several workers run side by side.
"""

import argparse
import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from adeguard.analysis import run_analysis
from adeguard.config import get_settings
from adeguard.db.models import Batch, BatchItem
from adeguard.db.session import get_engine
from adeguard.ml.analyzer import Analyzer

log = logging.getLogger(__name__)


def process_next(session: Session, analyzer: Analyzer) -> bool:
    """Process one queued narrative. Returns False when the queue is empty."""
    claimed = session.execute(
        select(BatchItem, Batch.user_id)
        .join(Batch, Batch.id == BatchItem.batch_id)
        .where(BatchItem.status == "pending")
        .order_by(BatchItem.id)
        .limit(1)
        .with_for_update(of=BatchItem, skip_locked=True)
    ).one_or_none()
    if claimed is None:
        session.rollback()
        return False
    item, user_id = claimed
    try:
        with session.begin_nested():
            analysis = run_analysis(session, analyzer, user_id, item.narrative)
        item.analysis_id, item.status = analysis.id, "done"
    except Exception:
        # One bad narrative must not block the queue.
        log.exception("batch item %s failed", item.id)
        item.status = "failed"
    session.commit()
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="exit when the queue is empty")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    analyzer = Analyzer(get_settings().artifacts_dir)
    log.info("worker ready")
    while True:
        with Session(get_engine()) as session:
            busy = process_next(session, analyzer)
        if not busy:
            if args.once:
                return
            time.sleep(2)


if __name__ == "__main__":
    main()
