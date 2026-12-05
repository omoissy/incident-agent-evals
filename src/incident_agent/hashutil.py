"""Canonical hashing shared by manifests, baselines, and fixture identity."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def file_hash(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def group_hash(files: dict[str, str]) -> str:
    """Hash a mapping of relative path to content hash, independent of dict order."""
    lines = [f"{path}:{digest}" for path, digest in sorted(files.items())]
    return sha256_text("\n".join(lines))
