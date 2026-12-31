import threading
import uuid
from dataclasses import asdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from adeguard.api.schemas import AnalysisResult
from adeguard.db.models import Analysis, ModelVersion
from adeguard.ml.analyzer import Analyzer
from adeguard.similar import nearest_reports

# One at a time per process. The models use every core they get, and two long texts at once could
# exceed the memory of a small host.
_one_at_a_time = threading.Lock()


def model_id(session: Session, analyzer: Analyzer, task: str) -> int:
    """The registry row of the exact file in memory, not of whichever version is newest."""
    found = session.scalar(
        select(ModelVersion.id).where(
            ModelVersion.task == task, ModelVersion.version == analyzer.versions[task]
        )
    )
    if found is None:
        raise RuntimeError(f"The loaded {task} model is not registered; run adeguard_ml.register")
    return found


def run_analysis(
    session: Session, analyzer: Analyzer, user_id: uuid.UUID, narrative: str
) -> Analysis:
    """Analyze a narrative and add the result to the session. The caller commits."""
    with _one_at_a_time:
        outcome = analyzer.analyze(narrative)
        vector = analyzer.embed(narrative)
    similar = nearest_reports(session, vector, k=5)
    result = AnalysisResult.model_validate({**asdict(outcome), "similar": similar})
    analysis = Analysis(
        user_id=user_id,
        seriousness_model_id=model_id(session, analyzer, "seriousness"),
        ner_model_id=model_id(session, analyzer, "ner"),
        narrative=narrative,
        serious_probability=outcome.serious_probability,
        result=result.model_dump(mode="json"),
    )
    session.add(analysis)
    session.flush()
    return analysis
