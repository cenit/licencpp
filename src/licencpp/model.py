"""Data model shared by the parser and the SPDX writer."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Port:
    name: str
    version: str | None  # "8.14.0#2" when port-version > 0, else "8.14.0"
    license: str | None  # SPDX expression, or None
    license_note: str | None  # why license is None, human readable
    homepage: str | None
    features: tuple[str, ...]  # sorted, without "core"
    triplets: tuple[str, ...]  # sorted
    host_only: bool
    direct: bool  # a direct dependency of the project
    dependencies: tuple[str, ...]  # sorted port names, self excluded
    description: str | None = None
    download_location: str | None = None  # SPDX downloadLocation of the upstream source


@dataclass(frozen=True)
class Project:
    name: str
    version: str | None
    license: str | None
    homepage: str | None
    description: str | None
