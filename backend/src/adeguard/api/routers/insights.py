"""Read-only views over the public VAERS data: totals, signals, clusters and model quality."""

from collections import defaultdict
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import Date, Integer, case, cast, func, select
from sqlalchemy.orm import Session

from adeguard.api.deps import Db
from adeguard.api.schemas import (
    AgeCount,
    Category,
    ClusterDetail,
    ClusterMap,
    ClusterOut,
    ModelOut,
    MonthCount,
    NamedCount,
    Overview,
    SignalDetail,
    SignalOut,
    SignalPage,
    SymptomShare,
    TypicalReport,
    VaccineShare,
)
from adeguard.db.models import (
    Cluster,
    ModelVersion,
    Report,
    ReportEmbedding,
    ReportSymptom,
    ReportVaccine,
    Signal,
    Symptom,
    Vaccine,
)
from adeguard.groups import place

router = APIRouter(tags=["insights"])

MONTH = cast(func.date_trunc("month", Report.first_received_date), Date)
SERIOUS = func.sum(cast(Report.is_serious, Integer))
SORTS: dict[str, Any] = {
    "ic025": Signal.ic025,
    "reports": Signal.reports,
    "serious_reports": Signal.serious_reports,
    "prr": Signal.prr,
}


def cache(response: Response, seconds: int = 300) -> None:
    """This data changes only when a new VAERS file is loaded."""
    response.headers["Cache-Control"] = f"public, max-age={seconds}"


@router.get("/overview")
def overview(session: Db, response: Response) -> Overview:
    cache(response)
    totals = session.execute(
        select(
            func.count().label("reports"),
            func.count().filter(Report.is_serious).label("serious"),
            func.count().filter(Report.died).label("deaths"),
            func.count().filter(Report.hospitalized).label("hospitalized"),
            func.min(Report.first_received_date).label("first_received"),
            func.max(Report.received_date).label("last_received"),
        )
    ).one()
    if not totals.reports:
        raise HTTPException(503, "No VAERS data has been loaded")
    months = session.execute(
        select(MONTH.label("month"), func.count(), SERIOUS).group_by(MONTH).order_by(MONTH)
    )
    # A report can list several doses of one vaccine, so count distinct reports.
    given = (
        select(ReportVaccine.vaers_id, Vaccine.vax_type)
        .join(Vaccine, Vaccine.id == ReportVaccine.vaccine_id)
        .distinct()
        .subquery()
    )
    vaccines = session.execute(
        select(given.c.vax_type, func.count(), SERIOUS)
        .join(Report, Report.vaers_id == given.c.vaers_id)
        .group_by(given.c.vax_type)
        .order_by(func.count().desc(), given.c.vax_type)
    )
    symptoms = session.execute(
        select(Symptom.term, func.count(), SERIOUS)
        .join(ReportSymptom, ReportSymptom.symptom_id == Symptom.id)
        .join(Report, Report.vaers_id == ReportSymptom.vaers_id)
        .group_by(Symptom.term)
        .order_by(func.count().desc(), Symptom.term)
        .limit(20)
    )
    signals = select(func.count()).where(Signal.is_signal, Signal.category == "clinical")
    return Overview(
        **totals._mapping,
        signals=session.scalar(signals) or 0,
        months=[MonthCount(month=m, reports=n, serious=s) for m, n, s in months],
        vaccines=[NamedCount(name=v, reports=n, serious=s) for v, n, s in vaccines],
        symptoms=[NamedCount(name=t, reports=n, serious=s) for t, n, s in symptoms],
    )


@router.get("/symptoms")
def symptom_terms(session: Db, q: Annotated[str, Query(min_length=2, max_length=100)]) -> list[str]:
    """Suggest MedDRA terms, most reported first."""
    return list(
        session.scalars(
            select(Symptom.term)
            .join(ReportSymptom, ReportSymptom.symptom_id == Symptom.id)
            .where(Symptom.term.icontains(q, autoescape=True))
            .group_by(Symptom.term)
            .order_by(func.count().desc(), Symptom.term)
            .limit(15)
        )
    )


def signal_out(signal: Signal, term: str) -> SignalOut:
    fields = {c.name: getattr(signal, c.name) for c in Signal.__table__.columns}
    return SignalOut(symptom=term, **fields)


@router.get("/signals")
def signals(
    session: Db,
    vax_type: Annotated[str | None, Query(max_length=20)] = None,
    q: Annotated[str | None, Query(max_length=100, description="Part of a symptom name")] = None,
    category: Category | None = "clinical",
    only_signals: bool = True,
    sort: Literal["ic025", "reports", "serious_reports", "prr"] = "ic025",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> SignalPage:
    statement = select(Signal, Symptom.term).join(Symptom, Symptom.id == Signal.symptom_id)
    if vax_type:
        statement = statement.where(Signal.vax_type == vax_type)
    if q:
        statement = statement.where(Symptom.term.icontains(q, autoescape=True))
    if category:
        statement = statement.where(Signal.category == category)
    if only_signals:
        statement = statement.where(Signal.is_signal)
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = session.execute(
        statement.order_by(SORTS[sort].desc().nulls_last(), Signal.vax_type, Signal.symptom_id)
        .offset(offset)
        .limit(limit)
    )
    return SignalPage(items=[signal_out(s, term) for s, term in rows], total=total)


@router.get("/signals/{vax_type}/{symptom_id}")
def signal_detail(vax_type: str, symptom_id: int, session: Db) -> SignalDetail:
    signal = session.get(Signal, (vax_type, symptom_id))
    if signal is None:
        raise HTTPException(404, "No signal data for this pair")
    matching = (
        select(ReportSymptom.vaers_id)
        .join(ReportVaccine, ReportVaccine.vaers_id == ReportSymptom.vaers_id)
        .join(Vaccine, Vaccine.id == ReportVaccine.vaccine_id)
        .where(ReportSymptom.symptom_id == symptom_id, Vaccine.vax_type == vax_type)
    )
    months = session.execute(
        select(MONTH, func.count(), SERIOUS)
        .where(Report.vaers_id.in_(matching))
        .group_by(MONTH)
        .order_by(MONTH)
    )
    band = case(
        (Report.age_years.is_(None), "Unknown"),
        (Report.age_years < 2, "0-1"),
        (Report.age_years < 12, "2-11"),
        (Report.age_years < 18, "12-17"),
        (Report.age_years < 50, "18-49"),
        (Report.age_years < 65, "50-64"),
        else_="65+",
    )
    ages = session.execute(
        select(band, func.count())
        .where(Report.vaers_id.in_(matching))
        .group_by(band)
        .order_by(func.min(Report.age_years).nulls_last())
    )
    return SignalDetail(
        signal=signal_out(signal, signal.symptom.term),
        months=[MonthCount(month=m, reports=n, serious=s) for m, n, s in months],
        ages=[AgeCount(age=a, reports=n) for a, n in ages],
    )


def cluster_summaries(session: Session, only: int | None = None) -> list[ClusterOut]:
    """Every group, or one, with the people and vaccines in it."""
    e = ReportEmbedding
    chosen = e.cluster_id.is_not(None) if only is None else e.cluster_id == only
    given = select(ReportVaccine.vaers_id, Vaccine.vax_type).join(Vaccine).distinct().subquery()
    all_reports = session.scalar(select(func.count()).select_from(Report)) or 1
    usual: dict[str, int] = {
        vax_type: reports
        for vax_type, reports in session.execute(
            select(given.c.vax_type, func.count()).group_by(given.c.vax_type)
        )
    }
    vaccines: dict[int | None, list[tuple[str, int]]] = defaultdict(list)
    for cluster_id, vax_type, reports in session.execute(
        select(e.cluster_id, given.c.vax_type, func.count())
        .join(given, given.c.vaers_id == e.vaers_id)
        .where(chosen)
        .group_by(e.cluster_id, given.c.vax_type)
        .order_by(func.count().desc(), given.c.vax_type)
    ):
        vaccines[cluster_id].append((vax_type, reports))
    quartiles = [func.percentile_cont(q).within_group(Report.age_years) for q in (0.25, 0.5, 0.75)]
    ages = {
        cluster_id: (low, median, high)
        for cluster_id, low, median, high in session.execute(
            select(e.cluster_id, *quartiles)
            .join(Report, Report.vaers_id == e.vaers_id)
            .where(chosen)
            .group_by(e.cluster_id)
        )
    }
    statement = select(Cluster).order_by(Cluster.size.desc(), Cluster.id)
    if only is not None:
        statement = statement.where(Cluster.id == only)
    found = []
    for cluster in session.scalars(statement):
        symptoms = [SymptomShare(**s) for s in cluster.top_symptoms]
        kind, area = place([(s.term, s.share) for s in symptoms], cluster.serious_rate)
        low, median, high = ages.get(cluster.id, (None, None, None))
        found.append(
            ClusterOut(
                id=cluster.id,
                kind=kind,
                area=area,
                size=cluster.size,
                serious_rate=cluster.serious_rate,
                top_symptoms=sorted(symptoms, key=lambda s: -s.share),
                vaccines=[
                    VaccineShare(
                        vax_type=v, share=n / cluster.size, usual_share=usual[v] / all_reports
                    )
                    for v, n in vaccines[cluster.id][:8]
                ],
                age_low=low,
                age_median=median,
                age_high=high,
            )
        )
    return found


@router.get("/clusters")
def clusters(session: Db, response: Response) -> list[ClusterOut]:
    cache(response)
    return cluster_summaries(session)


@router.get("/clusters/map")
def cluster_map(session: Db, response: Response) -> ClusterMap:
    cache(response, 3600)
    e = ReportEmbedding
    rows = session.execute(
        select(e.vaers_id, e.map_x, e.map_y, e.cluster_id, Report.is_serious)
        .join(Report, Report.vaers_id == e.vaers_id)
        .order_by(e.vaers_id)
    ).all()
    return ClusterMap(
        vaers_id=[r[0] for r in rows],
        x=[round(r[1], 2) for r in rows],
        y=[round(r[2], 2) for r in rows],
        cluster=[r[3] for r in rows],
        serious=[r[4] for r in rows],
    )


@router.get("/clusters/{cluster_id}")
def cluster_detail(cluster_id: int, session: Db, response: Response) -> ClusterDetail:
    summary = cluster_summaries(session, only=cluster_id)
    if not summary:
        raise HTTPException(404, "Group not found")
    cache(response)
    e = ReportEmbedding
    counts = session.execute(
        select(
            func.count().filter(Report.died).label("deaths"),
            func.count().filter(Report.hospitalized).label("hospitalized"),
            func.count().filter(Report.life_threatening).label("life_threatening"),
            func.avg(case((Report.sex == "F", 1.0), (Report.sex == "M", 0.0))).label(
                "female_share"
            ),
        )
        .join(e, e.vaers_id == Report.vaers_id)
        .where(e.cluster_id == cluster_id)
    ).one()
    # The reports nearest the middle of the group show what it is about better than any label.
    middle = select(func.avg(e.embedding)).where(e.cluster_id == cluster_id).scalar_subquery()
    typical = session.execute(
        select(
            Report.vaers_id,
            Report.age_years,
            Report.sex,
            Report.is_serious,
            func.left(Report.narrative, 700).label("excerpt"),
        )
        .join(e, e.vaers_id == Report.vaers_id)
        .where(e.cluster_id == cluster_id, Report.narrative.is_not(None))
        .order_by(e.embedding.op("<=>")(middle), Report.vaers_id)
        .limit(50)
    )
    # Reports copied from one source start the same way. Five copies would teach nothing.
    distinct: dict[str, TypicalReport] = {}
    for row in typical:
        distinct.setdefault(row.excerpt[:80].lower(), TypicalReport(**row._mapping))
    return ClusterDetail(
        **summary[0].model_dump(),
        **counts._mapping,
        typical=list(distinct.values())[:5],
    )


@router.get("/models")
def models(session: Db) -> list[ModelOut]:
    """The models in use, with the test metrics recorded when they were exported."""
    rows = session.scalars(
        select(ModelVersion).where(ModelVersion.is_active).order_by(ModelVersion.task)
    )
    return [ModelOut.model_validate(m) for m in rows]
