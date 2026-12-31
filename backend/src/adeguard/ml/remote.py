"""Fetch the served models over HTTPS, for hosts whose code package is too small to hold them.

models.json is in git and lists every file with its hash. So the code decides which models it runs,
and a changed or damaged download is refused.

To publish new models: uv run python -m adeguard.ml.remote ../artifacts ../dist
"""

import hashlib
import json
import shutil
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MANIFEST = Path(__file__).with_name("models.json")
FILES = (
    "seriousness/model.onnx",
    "seriousness/tokenizer.json",
    "seriousness/config.json",
    "ner/model.onnx",
    "ner/tokenizer.json",
    "embedding/model.onnx",
    "embedding/tokenizer.json",
)


def asset(name: str) -> str:
    """Release files have no folders."""
    return name.replace("/", "-")


def fetch(url: str, target: Path, sha256: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    # The address comes from our own settings, not from a user.
    with urllib.request.urlopen(url, timeout=60) as response, partial.open("wb") as out:  # noqa: S310
        while block := response.read(1 << 20):
            digest.update(block)
            out.write(block)
    if digest.hexdigest() != sha256:
        partial.unlink()
        raise RuntimeError(f"{url} does not match models.json")
    partial.replace(target)  # a file with its final name is always complete


def download(base_url: str, folder: Path, manifest: Path = MANIFEST) -> None:
    """Put the listed models in the folder. Files already there are kept."""
    missing = {
        n: h for n, h in json.loads(manifest.read_text()).items() if not (folder / n).exists()
    }
    with ThreadPoolExecutor(4) as pool:
        jobs = [
            pool.submit(fetch, f"{base_url.rstrip('/')}/{asset(name)}", folder / name, sha256)
            for name, sha256 in missing.items()
        ]
        for job in jobs:
            job.result()


def prepare(artifacts: Path, out: Path, manifest: Path = MANIFEST) -> None:
    """Copy the served files to one flat folder, ready to upload, and record their hashes."""
    out.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copyfile(artifacts / name, out / asset(name))
    hashes = {n: hashlib.sha256((artifacts / n).read_bytes()).hexdigest() for n in FILES}
    manifest.write_text(json.dumps(hashes, indent=2) + "\n", newline="\n")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
