"""Shared setup for API tests: a few invented reports, and models with predictable answers."""

from collections.abc import Iterator
from datetime import date

import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from adeguard.api.deps import get_analyzer
from adeguard.api.main import app
from adeguard.db.models import (
    ModelVersion,
    Report,
    ReportEmbedding,
    ReportSymptom,
    ReportVaccine,
    Symptom,
    Vaccine,
)
from adeguard.db.session import get_session
from adeguard.ml.analyzer import Result
from adeguard.ml.ner import Entity
from adeguard.ml.seriousness import Evidence

PASSWORD = "correct horse battery"


def unit(axis: int) -> np.ndarray:
    vector = np.zeros(384, dtype=np.float32)
    vector[axis] = 1
    return vector


class FakeAnalyzer:
    versions = {"seriousness": "s1", "ner": "n1", "embedding": "e1"}

    def analyze(self, narrative: str) -> Result:
        if "explode" in narrative:
            raise ValueError("model failure")
        serious = "hospital" in narrative
        return Result(
            serious_probability=0.9 if serious else 0.1,
            flagged=serious,
            threshold=0.5,
            evidence=[Evidence(0, 5, narrative[:5], 0.4)],
            entities=[Entity("ADE", 0, 5, narrative[:5], 0.99)],
        )

    def embed(self, narrative: str) -> np.ndarray:
        return unit(1)


def make_client(engine: Engine, ip: str = "10.0.0.1") -> TestClient:
    def session() -> Iterator[Session]:
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_analyzer] = FakeAnalyzer
    # https, because the refresh cookie is Secure.
    return TestClient(app, base_url="https://test", headers={"X-Forwarded-For": ip})


def sign_in(client: TestClient, email: str = "a@example.com") -> TestClient:
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
    return client


def seed(db: Session) -> None:
    flu = Vaccine(vax_type="FLU3", manufacturer="ACME", name="FLU (ACME)")
    mmr = Vaccine(vax_type="MMR", manufacturer="ACME", name="MMR (ACME)")
    fever, rash = Symptom(term="Pyrexia"), Symptom(term="Rash")
    db.add_all([flu, mmr, fever, rash])
    db.add_all(
        ModelVersion(task=t, version=v, metrics={}, is_active=True)
        for t, v in FakeAnalyzer.versions.items()
    )
    texts = {
        1: "Fever and chills after the shot",
        2: '=HYPERLINK("http://bad.example") fevers',
        3: "A rash on the arm",
        4: "Admitted to hospital with a rash",
        5: "Nothing to report",
    }
    for i, narrative in texts.items():
        # Reports 2 and 3 share a date, which exercises the tie-break in paging.
        day = date(2025, 1, i if i != 3 else 2)
        db.add(
            Report(
                vaers_id=i,
                revision=1,
                received_date=day,
                first_received_date=day,
                narrative=narrative,
                age_years=10 * i,
                sex="F" if i % 2 else "M",
                died=False,
                life_threatening=False,
                hospitalized=i == 4,
                prolonged_hospitalization=False,
                disabled=False,
                birth_defect=False,
                er_visit=False,
                office_visit=False,
            )
        )
    db.flush()
    for i in texts:
        db.add(ReportVaccine(vaers_id=i, line_no=1, vaccine_id=(flu if i < 3 else mmr).id))
        db.add(ReportEmbedding(vaers_id=i, embedding=unit(i), map_x=i, map_y=0))
    # The same vaccine twice in one report must still count as one report.
    db.add(ReportVaccine(vaers_id=1, line_no=2, vaccine_id=flu.id))
    for vaers_id, symptom in ((1, fever), (2, fever), (3, rash), (4, rash)):
        db.add(ReportSymptom(vaers_id=vaers_id, symptom_id=symptom.id))
    db.commit()
