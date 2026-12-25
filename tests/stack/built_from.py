"""An image name with the digest a published base was built from: `built_from.py python:3.12.16-slim-trixie`,
with the base's build record (`docker buildx imagetools inspect --format '{{json .Provenance}}'`) on its input.
The name as it was given when the record does not hold it, or cannot be read (tests/stack/run.sh)."""

from __future__ import annotations

import json
import platform
import re
import sys


def materials(found) -> list[dict]:
    """Every {uri, digest} anywhere in the record, whichever version of its format it is in."""
    if isinstance(found, dict):
        here = [found] if isinstance(found.get("uri"), str) and isinstance(found.get("digest"), dict) else []
        return here + [m for v in found.values() for m in materials(v)]
    return [m for v in found for m in materials(v)] if isinstance(found, list) else []


def pinned(image: str, record: str) -> str:
    try:
        rows = materials(json.loads(record))
    except ValueError:
        return image
    name, _, tag = image.partition(":")
    arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
    for row in rows:
        digest = str(row["digest"].get("sha256") or "")
        if row["uri"].startswith(f"pkg:docker/{name}@{tag}?") and row["uri"].endswith(arch) and re.fullmatch("[0-9a-f]{64}", digest):
            return f"{image}@sha256:{digest}"
    return image


if __name__ == "__main__":
    print(sys.argv[1] if "@" in sys.argv[1] else pinned(sys.argv[1], sys.stdin.read()))
