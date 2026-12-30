import csv
import io
from collections.abc import Iterator
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ColumnElement, Select, exists, func, select, tuple_
from sqlalchemy.orm import Session, selectinload

from adeguard.api.deps import CurrentUser, Db, audit
from adeguard.api.schemas import Dose, ReportDetail, ReportPage, ReportSummary, SimilarReport
from adeguard.db.models import (
    Report,
    ReportEmbedding,
    ReportSymptom,
    ReportVaccine,
    Symptom,
    Vaccine,
)
from adeguard.similar import nearest_reports

router = APIRouter(prefix="/reports", tags=["reports"])


class ReportFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: str | None = Field(
        None, max_length=200, description='Words to find. Supports "quotes", OR and -exclusion.'
    )
    vax_type: str | None = Field(None, max_length=20)
    symptom: str | None = Field(None, max_length=200, description="Exact MedDRA term")
    serious: bool | None = None
    sex: str | None = Field(None, pattern="^[FM]$")
    age_min: float | None = Field(None, ge=0, le=130)
    age_max: float | None = Field(None, ge=0, le=130)
    received_from: date | None = None
    received_to: date | None = None
    cluster: int | None = None

    def conditions(self) -> list[ColumnElement[bool]]:
        found: list[ColumnElement[bool]] = []
        if self.q:
            found.append(Report.search.op("@@")(func.websearch_to_tsquery("english", self.q)))
        if self.vax_type:
            found.append(
                exists().where(
                    ReportVaccine.vaers_id == Report.vaers_id,
                    ReportVaccine.vaccine_id == Vaccine.id,
                    Vaccine.vax_type == self.vax_type,
                )
            )
        if self.symptom:
            found.append(
                exists().where(
                    ReportSymptom.vaers_id == Report.vaers_id,
                    ReportSymptom.symptom_id == Symptom.id,
                    Symptom.term == self.symptom,
                )
            )
        if self.serious is not None:
            found.append(Report.is_serious.is_(self.serious))
        if self.sex:
            found.append(Report.sex == self.sex)
        if self.age_min is not None:
            found.append(Report.age_years >= self.age_min)
        if self.age_max is not None:
            found.append(Report.age_years <= self.age_max)
        if self.received_from:
            found.append(Report.received_date >= self.received_from)
        if self.received_to:
            found.append(Report.received_date <= self.received_to)
        if self.cluster is not None:
            found.append(
                exists().where(
                    ReportEmbedding.vaers_id == Report.vaers_id,
                    ReportEmbedding.cluster_id == self.cluster,
                )
            )
        return found


class ReportQuery(ReportFilter):
    cursor: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}_\d{1,9}$")
    limit: int = Field(25, ge=1, le=100)


def parse_cursor(cursor: str) -> tuple[date, int]:
    day, _, vaers_id = cursor.partition("_")
    try:
        return date.fromisoformat(day), int(vaers_id)
    except ValueError as exc:
        raise HTTPException(422, "Invalid cursor") from exc


def vaccine_names() -> Any:
    return (
        select(func.array_agg(Vaccine.name.distinct()))
        .join(ReportVaccine, ReportVaccine.vaccine_id == Vaccine.id)
        .where(ReportVaccine.vaers_id == Report.vaers_id)
        .scalar_subquery()
    )


@router.get("")
def search(query: Annotated[ReportQuery, Query()], session: Db) -> ReportPage:
    """Newest first. Pages continue from the last row seen, so deep pages stay fast."""
    conditions = query.conditions()
    total = session.scalar(select(func.count()).select_from(Report).where(*conditions)) or 0
    page = select(Report.vaers_id, Report.received_date).where(*conditions)
    if query.cursor:
        page = page.where(
            tuple_(Report.received_date, Report.vaers_id) < tuple_(*parse_cursor(query.cursor))
        )
    page = page.order_by(Report.received_date.desc(), Report.vaers_id.desc())
    keys = session.execute(page.limit(query.limit + 1)).all()
    more, keys = len(keys) > query.limit, keys[: query.limit]

    excerpt: Any = func.left(Report.narrative, 300)
    if query.q:
        excerpt = func.ts_headline(
            "english",
            Report.narrative,
            func.websearch_to_tsquery("english", query.q),
            "StartSel=\u27e6, StopSel=\u27e7, MaxFragments=2, MinWords=10, MaxWords=25",
        )
    rows = session.execute(
        select(
            Report.vaers_id,
            Report.received_date,
            Report.age_years,
            Report.sex,
            Report.is_serious,
            func.coalesce(vaccine_names(), []).label("vaccines"),
            func.coalesce(excerpt, "").label("excerpt"),
        )
        .where(Report.vaers_id.in_([k.vaers_id for k in keys]))
        .order_by(Report.received_date.desc(), Report.vaers_id.desc())
    )
    return ReportPage(
        items=[ReportSummary.model_validate(dict(r._mapping)) for r in rows],
        total=total,
        next_cursor=f"{keys[-1].received_date}_{keys[-1].vaers_id}" if more else None,
    )


def safe_cell(value: Any) -> Any:
    """Stop spreadsheets from running narrative text such as "=HYPERLINK(...)" as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def csv_lines(session: Session, statement: Select[*tuple[Any, ...]]) -> Iterator[str]:
    result = session.execute(statement.execution_options(yield_per=500))
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(result.keys())
    for row in result:
        writer.writerow([safe_cell(v) for v in row])
        if buffer.tell() > 64_000:
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate()
    yield buffer.getvalue()


@router.get("/export.csv", response_class=StreamingResponse)
def export(
    query: Annotated[ReportFilter, Query()], session: Db, user: CurrentUser
) -> StreamingResponse:
    """Every report that matches the filters, streamed so memory use stays flat."""
    audit(session, user.id, "export", **query.model_dump(mode="json", exclude_none=True))
    session.commit()
    terms = (
        select(func.string_agg(Symptom.term, "; "))
        .join(ReportSymptom, ReportSymptom.symptom_id == Symptom.id)
        .where(ReportSymptom.vaers_id == Report.vaers_id)
        .scalar_subquery()
    )
    statement = (
        select(
            Report.vaers_id,
            Report.received_date,
            Report.age_years,
            Report.sex,
            Report.state,
            Report.is_serious,
            Report.died,
            Report.hospitalized,
            func.array_to_string(vaccine_names(), "; ").label("vaccines"),
            terms.label("symptoms"),
            Report.narrative,
        )
        .where(*query.conditions())
        .order_by(Report.received_date.desc(), Report.vaers_id.desc())
    )
    return StreamingResponse(
        csv_lines(session, statement),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="vaers-reports.csv"'},
    )


@router.get("/{vaers_id}")
def detail(vaers_id: int, session: Db) -> ReportDetail:
    report = session.get(
        Report,
        vaers_id,
        options=[
            selectinload(Report.vaccines).joinedload(ReportVaccine.vaccine),
            selectinload(Report.symptoms),
        ],
    )
    if report is None:
        raise HTTPException(404, "Report not found")
    out = ReportDetail.model_validate(report)
    out.doses = [
        Dose(
            vax_type=d.vaccine.vax_type,
            manufacturer=d.vaccine.manufacturer,
            name=d.vaccine.name,
            lot=d.lot,
            dose_series=d.dose_series,
        )
        for d in sorted(report.vaccines, key=lambda d: d.line_no)
    ]
    out.symptom_terms = sorted(s.term for s in report.symptoms)
    return out


@router.get("/{vaers_id}/similar")
def similar(
    vaers_id: int, session: Db, k: Annotated[int, Query(ge=1, le=20)] = 5
) -> list[SimilarReport]:
    stored = session.get(ReportEmbedding, vaers_id)
    if stored is None:
        raise HTTPException(404, "Report not found")
    return nearest_reports(session, stored.embedding, k, exclude=vaers_id)
