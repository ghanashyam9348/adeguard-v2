"""Entry point on Vercel. Only what differs there is set here; secrets are project settings."""

import os

os.environ.update(
    {
        # The code package may not exceed 500 MB, so the models are fetched when first needed.
        "ARTIFACTS_DIR": "/tmp/models",  # noqa: S108
        "MODELS_URL": "https://github.com/ghanashyam9348/adeguard-v2/releases/download/models-v1",
        "MODEL_THREADS": "1",  # one CPU; more threads only compete for it
        "TRUSTED_PROXIES": "1",
        "DAILY_ANALYSES_TOTAL": "500",  # the free plan has 4 CPU hours a month
    }
)

from adeguard.api.main import app  # noqa: E402

__all__ = ["app"]
