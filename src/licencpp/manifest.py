"""Read the project's own metadata from its vcpkg.json."""

from __future__ import annotations

import json
from pathlib import Path

from .model import Project

VERSION_KEYS = ("version", "version-semver", "version-date", "version-string")


class ManifestError(ValueError):
    """The manifest is missing or not valid JSON."""


def load_project(path: Path) -> Project:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ManifestError(f"cannot read manifest {path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ManifestError(f"manifest {path} is not valid UTF-8: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ManifestError(f"manifest {path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ManifestError(f"manifest {path} must be a JSON object")

    version = next((str(data[k]) for k in VERSION_KEYS if k in data), None)
    port_version = data.get("port-version") or 0
    if version is not None and port_version > 0:
        version = f"{version}#{port_version}"

    description = data.get("description")
    if isinstance(description, list):
        description = " ".join(str(d) for d in description)

    return Project(
        name=data.get("name") or path.resolve().parent.name,
        version=version,
        license=data.get("license"),
        homepage=data.get("homepage"),
        description=description,
    )
