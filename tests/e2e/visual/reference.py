"""One refactor's fresh, complete reference pictures, kept outside git."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path


class References:
    def __init__(self, path: Path, *, capture: bool, cases: list[str],
                 environment: dict, source: dict) -> None:
        self.path = path.resolve()
        self.capture = capture
        self.seen: set[str] = set()
        self.manifest = self.path / "manifest.json"
        if capture:
            # Never refresh a reference after the refactor, even by accident.
            self.path.mkdir(parents=True, exist_ok=False)
            self.data = {"schema": 1, "complete": False, "created": time.time(),
                         "cases": sorted(cases), "environment": environment,
                         "source": source, "pictures": {}}
            self._save()
        else:
            self.data = json.loads(self.manifest.read_text())
            if self.data.get("schema") != 1 or self.data.get("complete") is not True:
                raise ValueError("the before capture did not finish successfully")
            age = time.time() - self.data["created"]
            if age < 0 or age > 24 * 60 * 60:
                raise ValueError("the before pictures must be captured in this run, within 24 hours")
            if self.data["cases"] != sorted(cases):
                raise ValueError("capture and compare must select exactly the same checks")
            if self.data["environment"] != environment:
                raise ValueError("capture and compare must use the same browser and picture settings")
            for key in ("worktree", "run"):
                if self.data["source"][key] != source[key]:
                    raise ValueError("the before pictures belong to another worktree or run")
            if not self.data["pictures"]:
                raise ValueError("the before capture contains no pictures")
            # Refuse damaged/missing references before starting the app world.
            for name in self.data["pictures"]:
                self._read(name)

    def _save(self) -> None:
        temporary = self.path / "manifest.json.tmp"
        temporary.write_text(json.dumps(self.data, indent=2) + "\n")
        temporary.replace(self.manifest)

    def _read(self, name: str) -> bytes:
        if name not in self.data["pictures"]:
            raise ValueError(f"{name}: no before picture; comparison never creates one")
        png = (self.path / f"{name}.png").read_bytes()
        if hashlib.sha256(png).hexdigest() != self.data["pictures"][name]:
            raise ValueError(f"{name}: the before picture was changed after capture")
        return png

    def picture(self, name: str, png: bytes) -> bytes | None:
        if name in self.seen:
            raise ValueError(f"{name}: a screen was photographed twice")
        self.seen.add(name)
        if self.capture:
            with (self.path / f"{name}.png").open("xb") as out:
                out.write(png)
            self.data["pictures"][name] = hashlib.sha256(png).hexdigest()
            self._save()
            return None
        return self._read(name)

    def finish(self, passed: bool) -> None:
        if not self.seen or self.seen != set(self.data["pictures"]):
            raise ValueError("capture and compare must photograph the complete same set of screens")
        if self.capture:
            self.data["complete"] = passed
            self._save()
