import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from adeguard.groups import Kind

Category = Literal["clinical", "investigation", "product_use", "target_disease"]


class FromOrm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserOut(FromOrm):
    id: uuid.UUID
    email: str
    role: Literal["analyst", "admin"]
    is_active: bool
    created_at: datetime


class ReportSummary(BaseModel):
    vaers_id: int
    received_date: date
    age_years: float | None
    sex: str | None
    is_serious: bool
    vaccines: list[str]
    # Matched words are wrapped in the characters U+27E6 and U+27E7. This is text, not HTML.
    excerpt: str


class ReportPage(BaseModel):
    items: list[ReportSummary]
    total: int
    next_cursor: str | None


class Dose(BaseModel):
    vax_type: str
    manufacturer: str
    name: str
    lot: str | None
    dose_series: str | None


class ReportDetail(FromOrm):
    vaers_id: int
    revision: int
    received_date: date
    first_received_date: date
    state: str | None
    age_years: float | None
    sex: str | None
    vaccinated_date: date | None
    onset_date: date | None
    onset_days: int | None
    narrative: str | None
    lab_data: str | None
    other_medications: str | None
    current_illness: str | None
    medical_history: str | None
    allergies: str | None
    died: bool
    life_threatening: bool
    hospitalized: bool
    hospital_days: int | None
    prolonged_hospitalization: bool
    disabled: bool
    birth_defect: bool
    er_visit: bool
    office_visit: bool
    recovered: str | None
    is_serious: bool
    doses: list[Dose] = []
    symptom_terms: list[str] = []


class SimilarReport(BaseModel):
    vaers_id: int
    similarity: float
    is_serious: bool
    symptoms: list[str]
    excerpt: str


class SignalOut(BaseModel):
    vax_type: str
    symptom_id: int
    symptom: str
    category: Category
    reports: int
    serious_reports: int
    expected: float
    prr: float | None
    prr_low: float | None
    prr_high: float | None
    ror: float | None
    ror_age_adjusted: float | None
    chi_square: float
    ic: float
    ic025: float
    is_signal: bool


class SignalPage(BaseModel):
    items: list[SignalOut]
    total: int


class MonthCount(BaseModel):
    month: date
    reports: int
    serious: int


class AgeCount(BaseModel):
    age: str
    reports: int


class SignalDetail(BaseModel):
    signal: SignalOut
    months: list[MonthCount]
    ages: list[AgeCount]


class NamedCount(BaseModel):
    name: str
    reports: int
    serious: int


class Overview(BaseModel):
    reports: int
    serious: int
    deaths: int
    hospitalized: int
    signals: int
    first_received: date
    last_received: date
    months: list[MonthCount]
    vaccines: list[NamedCount]
    symptoms: list[NamedCount]


class SymptomShare(BaseModel):
    term: str
    share: float


class VaccineShare(BaseModel):
    vax_type: str
    share: float
    # Share of all reports, to show whether the vaccine is unusually common in the group.
    usual_share: float


class ClusterOut(BaseModel):
    id: int
    kind: Kind
    area: str
    size: int
    serious_rate: float
    top_symptoms: list[SymptomShare]
    vaccines: list[VaccineShare]
    # The middle half of the ages. Null if no report gives an age.
    age_low: float | None
    age_median: float | None
    age_high: float | None


class TypicalReport(BaseModel):
    vaers_id: int
    age_years: float | None
    sex: str | None
    is_serious: bool
    excerpt: str


class ClusterDetail(ClusterOut):
    deaths: int
    hospitalized: int
    life_threatening: int
    female_share: float | None
    typical: list[TypicalReport]


class ClusterMap(BaseModel):
    """Parallel arrays, one entry per report, to keep 20,000 points small."""

    vaers_id: list[int]
    x: list[float]
    y: list[float]
    cluster: list[int | None]
    serious: list[bool]


class ModelOut(FromOrm):
    task: str
    version: str
    metrics: dict[str, Any]
    created_at: datetime


class EvidenceOut(BaseModel):
    start: int
    end: int
    text: str
    effect: float


class EntityOut(BaseModel):
    label: Literal["ADE", "DRUG"]
    start: int
    end: int
    text: str
    score: float


class AnalysisResult(BaseModel):
    flagged: bool
    threshold: float
    evidence: list[EvidenceOut]
    entities: list[EntityOut]
    similar: list[SimilarReport]


class AnalysisOut(FromOrm):
    id: uuid.UUID
    created_at: datetime
    narrative: str
    serious_probability: float
    result: AnalysisResult


class AnalysisSummary(BaseModel):
    id: uuid.UUID
    created_at: datetime
    excerpt: str
    serious_probability: float
    flagged: bool


class BatchOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    total: int
    done: int
    failed: int


class BatchItemOut(BaseModel):
    position: int
    status: Literal["pending", "done", "failed"]
    excerpt: str
    analysis_id: uuid.UUID | None
    serious_probability: float | None
    flagged: bool | None


class BatchDetail(BatchOut):
    items: list[BatchItemOut]


class AuditOut(BaseModel):
    id: int
    created_at: datetime
    email: str | None
    action: str
    detail: dict[str, Any]
