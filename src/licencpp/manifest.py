"""Read the project's own metadata from its vcpkg.json."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from .model import Project

VERSION_KEYS = ("version", "version-semver", "version-date", "version-string")


class ManifestError(ValueError):
    """The manifest is missing or not valid JSON."""


def _read(path: Path) -> dict:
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
    return data


def _names(entries: object) -> list[tuple[str, list[str]]]:
    """(name, features) of each entry of a dependency or default-features list."""
    result = []
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, str):
            result.append((entry, []))
        elif isinstance(entry, dict) and isinstance(entry.get("name"), str):
            wanted = entry.get("features") if isinstance(entry.get("features"), list) else []
            features = [f if isinstance(f, str) else f.get("name") for f in wanted]
            result.append((entry["name"], [f for f in features if isinstance(f, str)]))
    return result


def direct_dependency_names(path: Path, features: Sequence[str] = ()) -> frozenset[str]:
    """Names the manifest lists as dependencies: its own and its enabled features'.

    Enabled features are the default ones plus `features`. vcpkg's `depth` cannot
    tell a direct dependency that another port also needs from a transitive one,
    so the manifest is the source. Platform expressions are not evaluated: the
    caller keeps only the names vcpkg resolved.
    """
    path = Path(path)
    data = _read(path)
    own_name = data.get("name")
    declared = data.get("features") if isinstance(data.get("features"), dict) else {}
    pending = [name for name, _ in _names(data.get("default-features"))] + list(features)
    enabled: set[str] = set()
    direct: set[str] = set()

    def take(entries: object) -> None:
        for name, wanted in _names(entries):
            if name == own_name:
                pending.extend(wanted)  # the project asking for its own features
            else:
                direct.add(name)

    take(data.get("dependencies"))
    while pending:
        feature = pending.pop()
        if feature in enabled or feature not in declared:
            continue
        enabled.add(feature)
        if isinstance(declared[feature], dict):
            take(declared[feature].get("dependencies"))
    return frozenset(direct)


def load_project(path: Path) -> Project:
    path = Path(path)
    data = _read(path)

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
