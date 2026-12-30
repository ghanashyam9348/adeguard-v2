"""Write the API description to a file, for generating the frontend's types."""

import json
import sys
from pathlib import Path

from adeguard.api.main import app

if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps(app.openapi()), encoding="utf-8")
