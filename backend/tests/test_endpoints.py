import csv
import io
import threading
import uuid

import pytest
from api_support import FakeAnalyzer, make_client, seed, sign_in, unit
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from adeguard import analysis, jobs
from adeguard.config import get_settings
from adeguard.db.models import Analysis, Cluster, ReportEmbedding, User
from adeguard.signals import refresh


@pytest.fixture
def client(db: Session, engine: Engine) -> TestClient:
    seed(db)
    return make_client(engine)


def ids(client: TestClient, **params: object) -> list[int]:
    response = client.get("/api/reports", params=params)
    assert response.status_code == 200, response.text
    return [r["vaers_id"] for r in response.json()["items"]]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({}, [5, 4, 3, 2, 1]),
        ({"q": "fever"}, [2, 1]),
        ({"q": "rash -hospital"}, [3]),
        ({"serious": True}, [4]),
        ({"vax_type": "FLU3"}, [2, 1]),
        ({"symptom": "Rash", "sex": "F"}, [3]),
        ({"age_min": 20, "age_max": 40}, [4, 3, 2]),
        ({"received_from": "2025-01-02", "received_to": "2025-01-04"}, [4, 3, 2]),
        ({"q": "'; DROP TABLE reports; --"}, []),
    ],
)
def test_search_filters(client: TestClient, params: dict[str, object], expected: list[int]) -> None:
    assert ids(client, **params) == expected


def test_paging_visits_every_report_once(client: TestClient) -> None:
    seen: list[int] = []
    cursor = None
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = client.get("/api/reports", params=params).json()
        assert page["total"] == 5
        seen += [r["vaers_id"] for r in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == [5, 4, 3, 2, 1]


def test_bad_input_is_a_client_error(client: TestClient) -> None:
    for params in ({"cursor": "2025-99-99_1"}, {"typo": "1"}, {"sex": "X"}, {"q": "a\0b"}):
        assert client.get("/api/reports", params=params).status_code == 422, params


def test_search_marks_matches(client: TestClient) -> None:
    item = client.get("/api/reports", params={"q": "chills"}).json()["items"][0]
    assert "⟦chills⟧" in item["excerpt"]


def test_detail_and_similar(client: TestClient, db: Session) -> None:
    report = client.get("/api/reports/1").json()
    assert (len(report["doses"]), report["symptom_terms"]) == (2, ["Pyrexia"])
    assert client.get("/api/reports/999").status_code == 404

    db.get_one(ReportEmbedding, 3).embedding = unit(1) + 0.1 * unit(3)
    db.commit()
    found = client.get("/api/reports/1/similar", params={"k": 2}).json()
    assert found[0]["vaers_id"] == 3 and found[0]["similarity"] > 0.99
    assert 1 not in [r["vaers_id"] for r in found]


def test_export_needs_login_and_defuses_formulas(client: TestClient) -> None:
    assert client.get("/api/reports/export.csv").status_code == 401
    sign_in(client)
    response = client.get("/api/reports/export.csv", params={"q": "fever"})
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert [r["vaers_id"] for r in rows] == ["2", "1"]
    assert rows[0]["narrative"].startswith("'=HYPERLINK")
    assert rows[1]["vaccines"] == "FLU (ACME)"


def test_overview_counts_a_report_once_per_vaccine(client: TestClient) -> None:
    body = client.get("/api/overview").json()
    assert (body["reports"], body["serious"], body["hospitalized"]) == (5, 1, 1)
    assert {v["name"]: v["reports"] for v in body["vaccines"]} == {"MMR": 3, "FLU3": 2}


def test_signals_endpoint_and_detail(client: TestClient, conn, db: Session) -> None:
    assert refresh(conn) == 0  # no pair reaches the minimum of three reports
    conn.execute(
        "INSERT INTO signals SELECT 'MMR', id, 'clinical', 3, 1, 0.5, 9, 3, 27, 10, 8, 7, 2, 1,"
        " true FROM symptoms WHERE term = 'Rash'"
    )
    (signal,) = client.get("/api/signals", params={"q": "ras"}).json()["items"]
    detail = client.get(f"/api/signals/MMR/{signal['symptom_id']}").json()
    assert [a["reports"] for a in detail["ages"]] == [2]
    assert detail["months"][0]["serious"] == 1
    assert client.get("/api/signals/MMR/999").status_code == 404
    # "%" is a literal character, not a wildcard.
    assert client.get("/api/signals", params={"q": "%"}).json()["total"] == 0


def test_analysis_is_saved_and_private(client: TestClient, engine: Engine) -> None:
    body = {"narrative": "Taken to hospital with a rash"}
    assert client.post("/api/analyses", json=body).status_code == 401
    owner, other = sign_in(client), sign_in(make_client(engine), "b@example.com")
    created = owner.post("/api/analyses", json=body)
    assert created.status_code == 201, created.text
    saved = created.json()
    assert saved["result"]["flagged"]
    assert saved["result"]["similar"][0]["vaers_id"] == 1

    path = f"/api/analyses/{saved['id']}"
    assert owner.get(path).json() == saved
    assert other.get(path).status_code == other.delete(path).status_code == 404
    assert other.get("/api/analyses").json() == []
    assert owner.delete(path).status_code == 204
    assert owner.get(path).status_code == 404


def test_daily_quota_covers_batches(client: TestClient) -> None:
    sign_in(client)
    batch = {"narratives": ["A long enough story"] * 100}
    codes = [client.post("/api/batches", json=batch).status_code for _ in range(2)]
    assert codes == [202, 429]
    single = client.post("/api/analyses", json={"narrative": "A long enough story"})
    assert single.status_code == 429 and int(single.headers["Retry-After"]) > 0


def test_batch_isolates_failures_and_is_private(client: TestClient, engine: Engine) -> None:
    sign_in(client)
    texts = ["Went to hospital", "This will explode", "Sore arm for a day"]
    batch_id = client.post("/api/batches", json={"narratives": texts}).json()["id"]
    path = f"/api/batches/{batch_id}"
    assert client.get(path).json()["done"] == 0
    assert client.post(f"{path}/work").status_code == 204
    batch = client.get(path).json()
    assert [i["status"] for i in batch["items"]] == ["done", "failed", "done"]
    assert [i["flagged"] for i in batch["items"]] == [True, None, False]
    assert client.get("/api/batches").json()[0]["failed"] == 1

    other = sign_in(make_client(engine), "b@example.com")
    assert other.get(path).status_code == other.post(f"{path}/work").status_code == 404


def test_requests_share_a_batch_and_survive_a_crash(
    client: TestClient, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_in(client)
    body = {"narratives": ["First story here", "Second story here"]}
    batch_id = uuid.UUID(client.post("/api/batches", json=body).json()["id"])
    with Session(engine) as session:
        user_id = session.scalars(select(User.id)).one()

    def step(session: Session, analyzer: FakeAnalyzer) -> bool:
        return jobs.process_next(session, analyzer, batch_id, user_id)

    class Crash(BaseException):
        """Not an Exception, like a killed process: no failure can be recorded."""

    class CrashingAnalyzer(FakeAnalyzer):
        def analyze(self, narrative: str):
            # While this row is claimed, another server takes the next one instead of waiting.
            # A server has its own lock; both run in this process here, so swap in a new one.
            with (
                monkeypatch.context() as patch,
                Session(engine) as second,
            ):
                patch.setattr(analysis, "_one_at_a_time", threading.Lock())
                assert step(second, FakeAnalyzer())
                assert not step(second, FakeAnalyzer())
            raise Crash

    with pytest.raises(Crash), Session(engine) as first:
        step(first, CrashingAnalyzer())
    with Session(engine) as third:
        assert step(third, FakeAnalyzer())
    assert client.get("/api/batches").json()[0]["done"] == 2


def test_daily_total_covers_all_accounts(
    client: TestClient, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "daily_analyses_total", 1)
    body = {"narrative": "A long enough story"}
    assert sign_in(client).post("/api/analyses", json=body).status_code == 201
    other = sign_in(make_client(engine), "b@example.com")
    assert other.post("/api/analyses", json=body).status_code == 429


def test_long_texts_count_for_more(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "daily_analyses_total", 3)
    sign_in(client)
    long = {"narrative": "x" * 1001}  # counts as two
    assert client.post("/api/analyses", json=long).status_code == 201
    assert client.post("/api/analyses", json=long).status_code == 429


def test_deleting_a_user_deletes_their_text(client: TestClient, db: Session) -> None:
    sign_in(client)
    client.post("/api/analyses", json={"narrative": "Some private story"})
    db.delete(db.scalars(select(User)).one())
    db.commit()
    assert db.scalar(select(Analysis.id)) is None


def test_cluster_summary_and_detail(client: TestClient, db: Session) -> None:
    rash = {"term": "Rash", "share": 1.0}
    db.add(Cluster(id=0, label="Rash", size=2, serious_rate=0.5, top_symptoms=[rash]))
    db.flush()
    for vaers_id in (3, 4):
        db.get_one(ReportEmbedding, vaers_id).cluster_id = 0
    db.commit()
    (summary,) = client.get("/api/clusters").json()
    assert (summary["area"], summary["age_median"]) == ("Skin and allergy", 35)
    assert summary["vaccines"] == [{"vax_type": "MMR", "share": 1.0, "usual_share": 0.6}]
    detail = client.get("/api/clusters/0").json()
    assert (detail["hospitalized"], detail["deaths"], detail["female_share"]) == (1, 0, 0.5)
    assert {r["vaers_id"] for r in detail["typical"]} == {3, 4}
    assert client.get("/api/clusters/99").status_code == 404
