"""Model inference. Training lives in the separate ml/ project."""

import os

# ONNX Runtime starts its telemetry on import, so it must be switched off before that. The inputs
# are health narratives; nothing about this process should be reported anywhere.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

EMBEDDING_DIMENSIONS = 384
