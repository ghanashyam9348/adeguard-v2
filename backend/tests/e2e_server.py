"""The real API on invented data, for the browser tests in web/e2e.

Only the models are replaced, so the tests are fast, repeatable and need no trained weights.
"""

import os
import threading
import time

import uvicorn
from api_support import PASSWORD, FakeAnalyzer, make_client, seed
from conftest import recreate_database
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from adeguard import jobs
from adeguard.api.main import app
from adeguard.db.models import Cluster, ReportEmbedding, User
from adeguard.security import hash_password

# Its own database, so pytest can run at the same time.
url = make_url(os.environ["TEST_DATABASE_URL"]).set(database="adeguard_e2e_test")
engine = create_engine(recreate_database(url.render_as_string(False)))

with Session(engine) as db:
    seed(db)
    db.add(User(email="admin@example.com", password_hash=hash_password(PASSWORD), role="admin"))
    top = [{"term": "Rash", "share": 1.0}, {"term": "Pyrexia", "share": 0.5}]
    db.add(Cluster(id=1, label="Rash, Pyrexia", size=2, serious_rate=0.5, top_symptoms=top))
    db.flush()
    for vaers_id in (3, 4):
        db.get_one(ReportEmbedding, vaers_id).cluster_id = 1
    db.execute(
        text(
            "INSERT INTO signals SELECT 'MMR', id, 'clinical', 3, 1, 0.5, 9, 3, 27, 10, 8, 7, 2,"
            " 1, true FROM symptoms WHERE term = 'Rash'"
        )
    )
    db.commit()


def work() -> None:
    while True:
        with Session(engine) as session:
            busy = jobs.process_next(session, FakeAnalyzer())
        if not busy:
            time.sleep(0.2)


make_client(engine)  # installs the test database and the stand-in models
threading.Thread(target=work, daemon=True).start()
# Without lifespan, the API does not load the real models at startup.
uvicorn.run(app, host="127.0.0.1", port=8001, lifespan="off", log_level="warning")
