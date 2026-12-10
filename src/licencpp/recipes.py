"""Find the recipe (vcpkg.json and portfile.cmake) of a port at the version vcpkg resolved.

vcpkg's depend-info output has no description and no source location; both are in
the port's recipe. A recipe is looked up where vcpkg itself takes it from, and used
only when its own version is the resolved one:

1. overlay ports (``--overlay-ports``, ``VCPKG_OVERLAY_PORTS``, and the
   ``overlay-ports`` of the vcpkg configuration), which take precedence in vcpkg;
2. the registry the vcpkg configuration assigns the port to, through that
   registry's versions database: the builtin registry and a Git registry of
   microsoft/vcpkg in the vcpkg checkout, another Git registry in vcpkg's registry
   cache, a filesystem registry on disk.

Git objects are read with ``git cat-file --batch``, one process per repository.
Anything that cannot be read (no Git, a shallow clone, an empty cache) gives no
recipe, never an error: the document is then written without that information.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .portfile import source_location

VERSION_KEYS = ("version", "version-semver", "version-date", "version-string")
# Never prompt for credentials, never fetch a missing object (partial clones):
# licencpp reads what is on disk and nothing else.
_GIT_ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"}
_MICROSOFT_VCPKG = re.compile(r"^https?://github\.com/microsoft/vcpkg(\.git)?/?$", re.IGNORECASE)


@dataclass(frozen=True)
class Recipe:
    description: str | None
    download_location: str | None


def split_version(version: str | None) -> tuple[str | None, int]:
    """("8.14.0", 2) for "8.14.0#2"."""
    if not version:
        return None, 0
    base, sep, port_version = version.rpartition("#")
    if sep and port_version.isdigit():
        return base, int(port_version)
    return version, 0


def _entry_version(entry: dict) -> tuple[str | None, int]:
    base = next((str(entry[k]) for k in VERSION_KEYS if k in entry), None)
    port_version = entry.get("port-version") or 0
    return base, port_version if isinstance(port_version, int) else 0


class _GitReader:
    """Read blobs of one repository through a single ``git cat-file --batch``."""

    def __init__(self, args: list[str], where: str, warn=None) -> None:
        self._args = args
        self._where = where
        self._warn = warn
        self._process: subprocess.Popen[bytes] | None = None
        self._broken = False

    def read(self, spec: str) -> bytes | None:
        if self._broken or "\n" in spec:
            return None
        try:
            if self._process is None:
                self._process = subprocess.Popen(
                    ["git", *self._args, "cat-file", "--batch"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    env=_GIT_ENV,
                )
            assert self._process.stdin and self._process.stdout
            self._process.stdin.write(spec.encode("utf-8") + b"\n")
            self._process.stdin.flush()
            line = self._process.stdout.readline()
            if not line:  # git exited: not a repository it can read
                raise OSError("git cat-file ended")
            header = line.decode("utf-8", "replace").split()
            if len(header) != 3:
                return None  # "<spec> missing" or "ambiguous"
            data = self._process.stdout.read(int(header[2]))
            self._process.stdout.read(1)
            return data if header[1] == "blob" else None
        except (OSError, ValueError):
            if not self._broken and self._warn:
                self._warn(
                    f"git cannot read {self._where}: descriptions and source locations "
                    "of the ports in it are left out"
                )
            self._broken = True
            return None

    def close(self) -> None:
        if self._process is not None:
            try:
                if self._process.stdin:
                    self._process.stdin.close()
                self._process.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                self._process.kill()
                self._process.wait()
            finally:
                if self._process.stdout:
                    self._process.stdout.close()


def registries_cache() -> Path:
    """vcpkg's registry cache, as vcpkg-tool computes it."""
    explicit = os.environ.get("X_VCPKG_REGISTRIES_CACHE")
    if explicit:
        return Path(explicit)
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", "")) / "vcpkg" / "registries"
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "vcpkg" / "registries"


def _load_json(data: bytes | str | None) -> dict | None:
    if data is None:
        return None
    try:
        value = json.loads(data.decode("utf-8-sig") if isinstance(data, bytes) else data)
    except (ValueError, UnicodeDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _versions_path(name: str) -> str:
    return f"versions/{name[0]}-/{name}.json"


class RecipeFinder:
    """Recipes of the ports of one manifest."""

    def __init__(
        self,
        manifest: Path,
        vcpkg_root: Path | None,
        overlay_ports: Sequence[str] = (),
        cache: Path | None = None,
        warn=None,
    ) -> None:
        self._warn = warn
        self._root = vcpkg_root
        self._cache = cache if cache is not None else registries_cache()
        self._readers: dict[str, _GitReader] = {}
        manifest = Path(manifest)
        data = _load_json(_read_text(manifest)) or {}
        config_path = manifest.parent / "vcpkg-configuration.json"
        config = _load_json(_read_text(config_path))
        config_dir = manifest.parent
        if config is None:
            embedded = data.get("vcpkg-configuration")
            config = embedded if isinstance(embedded, dict) else {}
        self._builtin_baseline = data.get("builtin-baseline")
        self._config = config
        self._config_dir = config_dir
        overlays = [Path(p) for p in overlay_ports]
        overlays += [
            Path(p) for p in os.environ.get("VCPKG_OVERLAY_PORTS", "").split(os.pathsep) if p
        ]
        for entry in _list(config.get("overlay-ports")):
            if isinstance(entry, str):
                overlays.append((config_dir / entry).resolve())
        self._overlays = overlays

    def close(self) -> None:
        for reader in self._readers.values():
            reader.close()

    def find(self, name: str, version: str | None) -> Recipe | None:
        wanted = split_version(version)
        for directory in self._overlay_dirs(name):
            recipe = self._from_directory(directory, name, wanted)
            if recipe is not None:
                return recipe
        registry = self._registry_for(name)
        if registry is None:
            return None
        return self._from_registry(registry, name, wanted)

    # -- overlays -----------------------------------------------------------------

    def _overlay_dirs(self, name: str) -> Iterator[Path]:
        for overlay in self._overlays:
            own = _load_json(_read_text(overlay / "vcpkg.json"))
            if own is not None:
                if own.get("name") == name:
                    yield overlay
            elif (overlay / name / "vcpkg.json").is_file():
                yield overlay / name

    # -- registries ---------------------------------------------------------------

    def _registry_for(self, name: str) -> dict | None:
        best: tuple[int, int] | None = None
        chosen: dict | None = None
        for registry in _list(self._config.get("registries")):
            if not isinstance(registry, dict):
                continue
            for pattern in _list(registry.get("packages")):
                if not isinstance(pattern, str):
                    continue
                if pattern == name:
                    rank = (2, len(pattern))
                elif pattern.endswith("*") and name.startswith(pattern[:-1]):
                    rank = (1, len(pattern))
                else:
                    continue
                if best is None or rank > best:
                    best, chosen = rank, registry
        if chosen is not None:
            return chosen
        if "default-registry" in self._config:
            default = self._config["default-registry"]
            return default if isinstance(default, dict) else None
        return {"kind": "builtin", "baseline": self._builtin_baseline}

    def _from_registry(self, registry: dict, name: str, wanted: tuple[str | None, int]):
        kind = registry.get("kind")
        if kind == "filesystem":
            return self._from_filesystem(registry, name, wanted)
        if kind == "builtin" or (
            kind == "git" and _MICROSOFT_VCPKG.match(str(registry.get("repository", "")))
        ):
            if self._root is None:
                return None
            reader = self._reader(
                "root", ["-C", str(self._root)], f"the vcpkg checkout {self._root}"
            )
            versions = _load_json(_read_text(self._root / _versions_path(name)))
            if versions is None and registry.get("baseline"):
                versions = _load_json(reader.read(f"{registry['baseline']}:{_versions_path(name)}"))
            return self._from_tree(reader, versions, "", name, wanted)
        if kind == "git" and registry.get("baseline"):
            git_dir = self._cache / "git"
            if not git_dir.is_dir():
                return None
            reader = self._reader(
                "cache", ["-C", str(git_dir)], f"vcpkg's registry cache {git_dir}"
            )
            prefix = str(registry.get("path", "")).strip("/")
            prefix = f"{prefix}/" if prefix else ""
            versions = _load_json(
                reader.read(f"{registry['baseline']}:{prefix}{_versions_path(name)}")
            )
            return self._from_tree(reader, versions, "", name, wanted)
        return None

    def _from_tree(self, reader, versions, prefix, name, wanted) -> Recipe | None:
        entry = _matching_entry(versions, wanted)
        tree = entry.get("git-tree") if entry else None
        if not tree:
            return None
        manifest = _load_json(reader.read(f"{tree}:{prefix}vcpkg.json"))
        portfile = reader.read(f"{tree}:{prefix}portfile.cmake")
        return _recipe(manifest, portfile, name, wanted)

    def _from_filesystem(self, registry: dict, name: str, wanted) -> Recipe | None:
        root = (self._config_dir / str(registry.get("path", ""))).resolve()
        entry = _matching_entry(_load_json(_read_text(root / _versions_path(name))), wanted)
        if not entry or not isinstance(entry.get("path"), str):
            return None
        directory = root / entry["path"].removeprefix("$/").removeprefix("$")
        return self._from_directory(directory, name, wanted)

    def _from_directory(self, directory: Path, name: str, wanted) -> Recipe | None:
        manifest = _load_json(_read_text(directory / "vcpkg.json"))
        portfile = _read_text(directory / "portfile.cmake")
        return _recipe(manifest, portfile, name, wanted)

    def _reader(self, key: str, args: list[str], where: str) -> _GitReader:
        if key not in self._readers:
            self._readers[key] = _GitReader(args, where, self._warn)
        return self._readers[key]


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None


def _matching_entry(versions: dict | None, wanted: tuple[str | None, int]) -> dict | None:
    for entry in _list((versions or {}).get("versions")):
        if isinstance(entry, dict) and _entry_version(entry) == wanted:
            return entry
    return None


def _recipe(manifest: dict | None, portfile, name: str, wanted) -> Recipe | None:
    if manifest is None or manifest.get("name") != name or _entry_version(manifest) != wanted:
        return None
    description = manifest.get("description")
    if isinstance(description, list):
        description = " ".join(str(d) for d in description)
    if isinstance(portfile, bytes):
        portfile = portfile.decode("utf-8", "replace")
    location = source_location(portfile, wanted[0]) if portfile else None
    return Recipe(
        description=description if isinstance(description, str) and description else None,
        download_location=location,
    )


@contextmanager
def recipe_finder(*args, **kwargs) -> Iterator[RecipeFinder]:
    finder = RecipeFinder(*args, **kwargs)
    try:
        yield finder
    finally:
        finder.close()


def vcpkg_root_for(executable: str) -> Path | None:
    """The vcpkg root of an executable: its own directory when it holds .vcpkg-root."""
    path = executable if os.path.dirname(executable) else shutil.which(executable)
    directory = Path(path).resolve().parent if path else None
    if directory is not None and (directory / ".vcpkg-root").exists():
        return directory
    root = os.environ.get("VCPKG_ROOT")
    return Path(root) if root and Path(root).is_dir() else None
