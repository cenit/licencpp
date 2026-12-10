"""Read a vcpkg installed tree: what was built, with the licence vcpkg concluded."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .depend_info import NOTE_NULL_LICENSE, NULL_LICENSE
from .model import Port
from .portfile import homepage_location

NO_LICENSE_NOTE = "vcpkg concluded no license for this port"
_EMPTY_LICENSES = {"", "NOASSERTION", "NONE"}
_SOURCE = re.compile(r"^([a-z]+\+)?https?://\S+$")


class InstalledTreeError(Exception):
    """The installed tree cannot be read."""


def _license(package: dict) -> str | None:
    for key in ("licenseConcluded", "licenseDeclared"):
        value = package.get(key)
        if isinstance(value, str) and value.strip() not in _EMPTY_LICENSES:
            return value.strip()  # may be NULL_LICENSE: the caller maps it
    return None


def _read_spdx(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise InstalledTreeError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise InstalledTreeError(f"cannot read {path}: not a JSON object")
    return data


def _read_port(directory: Path, triplet: str) -> dict | None:
    """Fields of one port from its vcpkg.spdx.json, or None when it has none.

    The package named after the port carries the version and homepage; the binary
    package ``<port>:<triplet>`` carries the licence concluded for the enabled
    features (its ``versionInfo`` is the ABI hash, not a version).
    """
    path = directory / "vcpkg.spdx.json"
    if not path.is_file():
        return None
    packages = [p for p in _read_spdx(path).get("packages", []) if isinstance(p, dict)]
    port_pkg = next((p for p in packages if p.get("SPDXID") == "SPDXRef-port"), None)
    binary = next((p for p in packages if str(p.get("name", "")).endswith(f":{triplet}")), None)
    if port_pkg is None:
        port_pkg = next((p for p in packages if p is not binary), None)
    name = (port_pkg or {}).get("name") or (binary or {}).get("name", "").rsplit(":", 1)[0]
    license_text = _license(binary) if binary else None
    if license_text is None and port_pkg:
        license_text = _license(port_pkg)
    # vcpkg records each source it downloaded as a SPDXRef-resource-N package,
    # e.g. downloadLocation "git+https://github.com/google/googletest@v1.17.0".
    resources = [
        str(p.get("downloadLocation", ""))
        for p in packages
        if str(p.get("SPDXID", "")).startswith("SPDXRef-resource-")
    ]
    # vcpkg-tool derives these from the portfile text: an unexpanded ${...} or
    # anything that is not a URL is no location.
    source = next((r for r in resources if _SOURCE.match(r) and "${" not in r), None)
    description = (port_pkg or {}).get("description")
    return {
        "name": name or directory.name,
        "version": (port_pkg or {}).get("versionInfo") if port_pkg else None,
        "homepage": (port_pkg or {}).get("homepage") if port_pkg else None,
        "license": license_text,
        "description": description if isinstance(description, str) and description else None,
        "download_location": source,
    }


def _paragraphs(text: str) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        fields: dict[str, str] = {}
        for line in block.split("\n"):
            if line[:1] in (" ", "\t") or ":" not in line:
                continue
            key, _, value = line.partition(":")
            fields[key.strip()] = value.strip()
        if fields:
            result.append(fields)
    return result


def _depends(value: str) -> list[str]:
    names = []
    for item in re.sub(r"\[[^\]]*\]", "", value).split(","):
        name = item.strip().split(":", 1)[0].split(" ", 1)[0]
        if name:
            names.append(name)
    return names


def _read_status(path: Path, triplet: str) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Features and raw dependency names per package, for this triplet."""
    features: dict[str, set[str]] = {}
    depends: dict[str, set[str]] = {}
    for fields in _paragraphs(path.read_text(encoding="utf-8-sig")):
        if fields.get("Architecture") != triplet:
            continue
        # the last word: "not-installed" must not count, "installed" must
        if fields.get("Status", "").split(" ")[-1] != "installed":
            continue
        package = fields.get("Package")
        if not package:
            continue
        if fields.get("Feature"):
            features.setdefault(package, set()).add(fields["Feature"])
        depends.setdefault(package, set()).update(_depends(fields.get("Depends", "")))
    return features, depends


def read_installed(
    installed_dir: Path, triplet: str, missing: list[str] | None = None
) -> list[Port]:
    """The ports of an installed tree for one triplet.

    Ports that vcpkg/status lists as installed but that have no vcpkg.spdx.json are
    warned about on stderr and their names appended to ``missing`` when it is given.
    """
    share = installed_dir / triplet / "share"
    if not share.is_dir():
        raise InstalledTreeError(
            f"{share} does not exist: not a vcpkg installed tree for {triplet}"
        )

    found: dict[str, dict] = {}
    for directory in sorted(p for p in share.iterdir() if p.is_dir()):
        info = _read_port(directory, triplet)
        if info is not None:
            found[info["name"]] = info

    features: dict[str, set[str]] = {}
    depends: dict[str, set[str]] = {}
    status = installed_dir / "vcpkg" / "status"
    try:
        features, depends = _read_status(status, triplet)
    except (OSError, UnicodeError) as exc:
        print(
            f"licencpp: warning: cannot read {status} ({exc}): "
            "no features or dependency edges in the document",
            file=sys.stderr,
        )

    for name in sorted(depends.keys() - found.keys()):
        print(
            f"licencpp: warning: {name} is installed for {triplet} but has no "
            f"vcpkg.spdx.json in {share}: it is left out of the document",
            file=sys.stderr,
        )
        if missing is not None:
            missing.append(name)

    edges = {
        name: tuple(sorted((depends.get(name, set()) & found.keys()) - {name})) for name in found
    }
    depended_on = {dep for deps in edges.values() for dep in deps}

    def note(license_text: str | None) -> str | None:
        if license_text is None:
            return NO_LICENSE_NOTE
        return NOTE_NULL_LICENSE if license_text == NULL_LICENSE else None

    return [
        Port(
            name=name,
            version=info["version"],
            license=None if info["license"] == NULL_LICENSE else info["license"],
            license_note=note(info["license"]),
            homepage=info["homepage"],
            features=tuple(sorted(features.get(name, set()) - {"core"})),
            triplets=(triplet,),
            host_only=False,
            direct=name not in depended_on,
            dependencies=edges[name],
            description=info["description"],
            download_location=info["download_location"] or homepage_location(info["homepage"]),
        )
        for name, info in sorted(found.items())
    ]
