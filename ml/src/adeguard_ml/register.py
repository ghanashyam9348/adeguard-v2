"""Record the exported models in Postgres, so every stored analysis names its exact model."""

import hashlib
import json

import psycopg
from adeguard.config import get_settings
from psycopg.types.json import Jsonb

from adeguard_ml.common import ARTIFACTS, REPORTS

MODELS = {"seriousness": "seriousness_int8", "ner": "ner_int8", "embedding": "similarity"}


def main() -> None:
    dsn = get_settings().psycopg_dsn
    with psycopg.connect(dsn) as conn:
        for task, report in MODELS.items():
            digest = hashlib.sha256((ARTIFACTS / task / "model.onnx").read_bytes()).hexdigest()
            metrics = json.loads((REPORTS / f"{report}.json").read_text(encoding="utf-8"))
            conn.execute("UPDATE model_versions SET is_active = false WHERE task = %s", (task,))
            conn.execute(
                "INSERT INTO model_versions (task, version, metrics, is_active)"
                " VALUES (%s, %s, %s, true) ON CONFLICT (task, version)"
                " DO UPDATE SET metrics = excluded.metrics, is_active = true",
                (task, digest[:12], Jsonb(metrics)),
            )
            print(task, digest[:12])


if __name__ == "__main__":
    main()
