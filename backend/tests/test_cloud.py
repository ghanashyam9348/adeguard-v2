"""Pieces that only matter in the cloud: model download, data copy and address formats."""

import hashlib
import json
import os
from pathlib import Path

import psycopg
import pytest
from api_support import PASSWORD, seed
from conftest import recreate_database
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from adeguard.config import as_dsn, with_driver
from adeguard.db.models import Cluster, User
from adeguard.etl.cloud import copy_data
from adeguard.ml.remote import FILES, MANIFEST, asset, download


def test_download_checks_hashes_and_keeps_files(tmp_path: Path) -> None:
    release, folder, manifest = tmp_path / "release", tmp_path / "models", tmp_path / "m.json"
    release.mkdir()
    name = "ner/model.onnx"
    (release / asset(name)).write_bytes(b"weights")
    manifest.write_text(json.dumps({name: hashlib.sha256(b"weights").hexdigest()}))
    download(release.as_uri(), folder, manifest)
    assert (folder / name).read_bytes() == b"weights"

    (release / asset(name)).write_bytes(b"changed")
    download(release.as_uri(), folder, manifest)  # already there, so not fetched again
    with pytest.raises(RuntimeError, match="does not match"):
        download(release.as_uri(), tmp_path / "other", manifest)
    assert not list((tmp_path / "other").rglob("*.*"))


def test_manifest_lists_every_served_file() -> None:
    assert set(json.loads(MANIFEST.read_text())) == set(FILES)


def test_database_addresses() -> None:
    for scheme in ("postgres", "postgresql", "postgresql+psycopg"):
        url = with_driver(f"{scheme}://u:p@host/db?sslmode=require")
        assert url == "postgresql+psycopg://u:p@host/db?sslmode=require"
    assert as_dsn(url) == "postgresql://u:p@host/db?sslmode=require"


def test_copy_moves_data_but_no_accounts(db: Session, database_url: str) -> None:
    seed(db)
    db.add(Cluster(id=1, label="Rash", size=1, serious_rate=0, top_symptoms=[]))
    db.add(User(email="a@example.com", password_hash=PASSWORD))
    db.commit()
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(database="adeguard_copy_test")
    target = recreate_database(url.render_as_string(False))

    copied = copy_data(database_url, target)
    assert copied["reports"] == 5 and copied["clusters"] == 1
    with psycopg.connect(as_dsn(target)) as conn:
        assert conn.execute("SELECT count(*) FROM users").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM reports WHERE is_serious").fetchone() == (1,)
        # New rows are numbered after the copied ones.
        conn.execute("INSERT INTO symptoms (term) VALUES ('New')")
    with pytest.raises(SystemExit, match="already has reports"):
        copy_data(database_url, target)
