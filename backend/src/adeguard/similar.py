import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from adeguard.api.schemas import SimilarReport
from adeguard.db.models import Report, ReportEmbedding, ReportSymptom, Symptom


def nearest_reports(
    session: Session, vector: np.ndarray, k: int, exclude: int | None = None
) -> list[SimilarReport]:
    """The k stored reports whose narratives are closest to the vector."""
    distance = ReportEmbedding.embedding.cosine_distance(vector)
    # Fetch one extra and drop the excluded report here, so the vector index is still used.
    nearest = (
        select(ReportEmbedding.vaers_id, distance.label("distance"))
        .order_by(distance)
        .limit(k + 1)
        .subquery()
    )
    terms = (
        select(func.array_agg(Symptom.term))
        .join(ReportSymptom, ReportSymptom.symptom_id == Symptom.id)
        .where(ReportSymptom.vaers_id == Report.vaers_id)
        .scalar_subquery()
    )
    rows = session.execute(
        select(
            Report.vaers_id,
            nearest.c.distance,
            Report.is_serious,
            func.coalesce(terms, []).label("symptoms"),
            func.left(Report.narrative, 300).label("excerpt"),
        )
        .join(nearest, nearest.c.vaers_id == Report.vaers_id)
        .order_by(nearest.c.distance)
    )
    return [
        SimilarReport(
            vaers_id=r.vaers_id,
            similarity=1 - r.distance,
            is_serious=r.is_serious,
            symptoms=r.symptoms,
            excerpt=r.excerpt or "",
        )
        for r in rows
        if r.vaers_id != exclude
    ][:k]
