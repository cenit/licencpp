"""Parse the output of ``vcpkg depend-info --format=json`` into ports."""

from __future__ import annotations

import json
from typing import Any

from .model import Port

NULL_LICENSE = "LicenseRef-vcpkg-null"
NOTE_NO_LICENSE = "the port declares no license"
NOTE_NULL_LICENSE = (
    'the port declares "license": null (not expressible as an SPDX expression; '
    "see the port's copyright file)"
)


class DependInfoError(ValueError):
    """The depend-info output is not what vcpkg documents."""


def _version(entry: dict[str, Any]) -> str | None:
    version = entry.get("version")
    if version is None:
        return None
    port_version = entry.get("port-version") or 0
    return f"{version}#{port_version}" if port_version > 0 else str(version)


def _license(entry: dict[str, Any]) -> tuple[str | None, str | None]:
    value = entry.get("license")
    if value is None:
        return None, NOTE_NO_LICENSE
    if value == NULL_LICENSE:
        return None, NOTE_NULL_LICENSE
    return str(value), None


def _merge(name: str, entries: list[dict[str, Any]]) -> Port:
    preferred = [e for e in entries if not e.get("host-only", False)] or entries
    source = preferred[0]
    license_, note = _license(source)
    features = {f for e in entries for f in e.get("features", []) if f != "core"}
    triplets = {e["triplet"] for e in entries if e.get("triplet")}
    dependencies = {
        d["name"]
        for e in entries
        for d in e.get("dependencies", [])
        if isinstance(d, dict) and d.get("name") and d["name"] != name
    }
    return Port(
        name=name,
        version=_version(source),
        license=license_,
        license_note=note,
        homepage=source.get("homepage"),
        features=tuple(sorted(features)),
        triplets=tuple(sorted(triplets)),
        host_only=all(e.get("host-only", False) for e in entries),
        direct=any(e.get("depth") == 0 for e in entries),
        dependencies=tuple(sorted(dependencies)),
    )


def parse_depend_info(text: str) -> list[Port]:
    """Return one merged ``Port`` per port name, sorted by name."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DependInfoError(f"depend-info output is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise DependInfoError("depend-info output must be a JSON object keyed by port:triplet")
    grouped: dict[str, list[dict[str, Any]]] = {}
    for key, entry in data.items():
        if not isinstance(entry, dict) or not entry.get("name"):
            raise DependInfoError(f"depend-info entry {key!r} has no 'name'")
        grouped.setdefault(entry["name"], []).append(entry)
    return [_merge(name, grouped[name]) for name in sorted(grouped)]
