"""Build and write the SPDX 2.3 document."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from .model import Port, Project

NOASSERTION = "NOASSERTION"
_UNSAFE = re.compile(r"[^A-Za-z0-9.-]")


def _spdx_ids(names: Sequence[str]) -> list[str]:
    """One unique SPDXID per name, in order; collisions get -2, -3, ... suffixes."""
    used: set[str] = set()
    ids: list[str] = []
    for name in names:
        base = f"SPDXRef-Package-{_UNSAFE.sub('-', name)}"
        candidate, n = base, 1
        while candidate in used:
            n += 1
            candidate = f"{base}-{n}"
        used.add(candidate)
        ids.append(candidate)
    return ids


def _package(
    spdx_id: str, name: str, version: str | None, homepage: str | None, license_: str | None
) -> dict[str, Any]:
    pkg: dict[str, Any] = {"SPDXID": spdx_id, "name": name}
    if version is not None:
        pkg["versionInfo"] = version
    pkg["downloadLocation"] = NOASSERTION
    if homepage is not None:
        pkg["homepage"] = homepage
    pkg["filesAnalyzed"] = False
    pkg["licenseConcluded"] = NOASSERTION
    pkg["licenseDeclared"] = license_ or NOASSERTION
    pkg["copyrightText"] = NOASSERTION
    return pkg


def _port_comment(port: Port) -> str:
    parts = ["vcpkg port", f"triplets: {', '.join(port.triplets)}"]
    if port.features:
        parts.append(f"features: {', '.join(port.features)}")
    if port.host_only:
        parts.append("host-only (build-time tool)")
    return "; ".join(parts)


def build_document(
    project: Project,
    ports: Sequence[Port],
    *,
    created: datetime,
    namespace_uuid: str,
    tool_version: str,
) -> dict[str, Any]:
    ids = _spdx_ids([project.name, *(p.name for p in ports)])
    project_id, port_ids = ids[0], dict(zip((p.name for p in ports), ids[1:], strict=True))

    project_pkg = _package(
        project_id, project.name, project.version, project.homepage, project.license
    )
    if project.description:
        project_pkg["description"] = project.description
    project_pkg["primaryPackagePurpose"] = "APPLICATION"
    packages = [project_pkg]

    for port in ports:
        pkg = _package(port_ids[port.name], port.name, port.version, port.homepage, port.license)
        if port.license_note:
            pkg["licenseComments"] = port.license_note
        pkg["comment"] = _port_comment(port)
        packages.append(pkg)

    def depends(src: str, dst: str) -> dict[str, str]:
        return {"spdxElementId": src, "relationshipType": "DEPENDS_ON", "relatedSpdxElement": dst}

    relationships = [
        {
            "spdxElementId": "SPDXRef-DOCUMENT",
            "relationshipType": "DESCRIBES",
            "relatedSpdxElement": project_id,
        }
    ]
    reached: set[str] = set()
    for port in ports:
        if port.direct:
            relationships.append(depends(project_id, port_ids[port.name]))
            reached.add(port.name)
    for port in ports:
        for dep in port.dependencies:
            if dep in port_ids:
                relationships.append(depends(port_ids[port.name], port_ids[dep]))
                reached.add(dep)
    for port in ports:
        if port.name not in reached:
            relationships.append(depends(project_id, port_ids[port.name]))

    created_utc = created.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": project.name,
        "documentNamespace": f"https://spdx.org/spdxdocs/{project.name}-{namespace_uuid}",
        "creationInfo": {
            "created": created_utc,
            "creators": [f"Tool: licencpp-{tool_version}"],
        },
        "packages": packages,
        "relationships": relationships,
    }


def write_document(doc: dict[str, Any], path: Path) -> None:
    path = Path(path)
    if path.suffix.lower() == ".json":
        text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    else:
        text = yaml.safe_dump(doc, sort_keys=False, allow_unicode=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
