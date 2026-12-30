"""Streaming SHA-256 checksum utility for project and asset downloads."""

import hashlib
from pathlib import Path

CHUNK_SIZE = 1024 * 1024


def compute_sha256(file_path: Path) -> str:
    """Compute hex-encoded SHA-256 digest without loading the whole file into memory."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()
