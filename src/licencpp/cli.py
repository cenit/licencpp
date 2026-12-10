"""Command-line interface."""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import NoReturn

from . import __version__
from .depend_info import DependInfoError, parse_depend_info
from .installed import InstalledTreeError, read_installed
from .manifest import ManifestError, direct_dependency_names, load_project
from .model import Port
from .portfile import homepage_location
from .recipes import Recipe, recipe_finder, vcpkg_root_for
from .spdx import GRAPH_MODES, build_document, write_document
from .vcpkg import VcpkgError, find_vcpkg, run_depend_info

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_STRICT = 2

DEPRECATED = ("vcpkg_ports_dir", "vcpkg_additional_registry")


def _err(text: str = "") -> None:
    print(text, file=sys.stderr)


def _add(parser: argparse.ArgumentParser, name: str, **kwargs) -> None:
    """Register ``--kebab-case`` and the old ``--snake_case`` spelling with one dest."""
    flags = [f"--{name}"]
    if "-" in name:
        flags.append(f"--{name.replace('-', '_')}")
    parser.add_argument(*flags, dest=name.replace("-", "_"), **kwargs)


class _Parser(argparse.ArgumentParser):
    """Usage errors exit with 1: status 2 is reserved for a --strict violation."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(EXIT_ERROR, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="licencpp",
        description="Generate an ORT-compatible SPDX document from a vcpkg manifest.",
    )
    parser.add_argument("--version", action="version", version=f"licencpp {__version__}")
    _add(
        parser,
        "project-vcpkg-json",
        default="vcpkg.json",
        metavar="PATH",
        help="the project's vcpkg.json (default: %(default)s); vcpkg runs in its directory",
    )
    _add(
        parser,
        "vcpkg-executable",
        metavar="PATH",
        help="vcpkg executable (default: $VCPKG_ROOT/vcpkg, else vcpkg on PATH)",
    )
    _add(
        parser,
        "from-installed",
        metavar="DIR",
        help="build the document from this vcpkg installed tree (what was built) "
        "instead of running vcpkg; requires --triplet",
    )
    _add(parser, "triplet", metavar="T", help="target triplet")
    _add(parser, "host-triplet", metavar="T", help="host triplet")
    _add(
        parser,
        "project-features",
        default="",
        metavar="A;B",
        help="project features to enable, separated by ';' or ','",
    )
    _add(
        parser,
        "overlay-ports",
        action="append",
        default=[],
        metavar="PATH",
        help="overlay ports directory (repeatable)",
    )
    _add(
        parser,
        "output",
        default="project_spdx_document.spdx.yaml",
        metavar="PATH",
        help="SPDX document to write (default: %(default)s)",
    )
    _add(
        parser,
        "graph",
        choices=GRAPH_MODES,
        default="tree",
        help="dependency relationships to write: tree (default; each port once, under "
        "the first port that needs it), full (every edge; a consumer that expands the "
        "graph as a tree, as ORT does, can take hours on a dense graph) or flat (every "
        "port under the project). The full list of dependants is in each package's "
        "comment in every mode",
    )
    _add(
        parser,
        "exclude-host",
        action="store_true",
        help="leave host-only ports (build-time tools) out of the document",
    )
    _add(
        parser,
        "strict",
        action="store_true",
        help="exit with status 2 when any port in the document has no license, or (with "
        "--from-installed) an installed port has no vcpkg.spdx.json",
    )
    _add(
        parser,
        "mermaid",
        action="store_true",
        help="also write the dependency graph as Mermaid to --dependencies-md",
    )
    _add(
        parser,
        "dependencies-md",
        default="dependencies.md",
        metavar="PATH",
        help="Mermaid output for --mermaid (default: %(default)s)",
    )
    _add(
        parser,
        "dependencies-dgml",
        metavar="PATH",
        help="also write the dependency graph as DGML to this path",
    )
    _add(parser, "verbose", action="store_true", help="print one line per port on stderr")
    for old in DEPRECATED:
        _add(parser, old.replace("_", "-"), default="", metavar="PATH", help="deprecated, ignored")
    return parser


def split_features(value: str) -> list[str]:
    return [f.strip() for f in value.replace(",", ";").split(";") if f.strip()]


@dataclass
class RunResult:
    ports: list[Port]
    unlicensed: list[Port]
    host_only: int
    missing: list[str] = field(default_factory=list)  # installed, but no vcpkg.spdx.json


def _announce_deprecated(args: argparse.Namespace) -> None:
    for old in DEPRECATED:
        if getattr(args, old):
            flag = "--" + old.replace("_", "-")
            _err(
                f"licencpp: {flag} is deprecated and ignored: vcpkg resolves registries "
                "itself from vcpkg-configuration.json (use --overlay-ports for overlays)"
            )


def _absolute(value: str) -> str:
    return str(Path(value).resolve())


# Options that only make sense when vcpkg runs, with the test that says they were given.
_VCPKG_ONLY = (
    ("--exclude-host", lambda a: a.exclude_host),
    ("--project-features", lambda a: a.project_features),
    ("--overlay-ports", lambda a: a.overlay_ports),
    ("--host-triplet", lambda a: a.host_triplet),
    ("--mermaid", lambda a: a.mermaid),
    ("--dependencies-dgml", lambda a: a.dependencies_dgml),
)


def check_installed_options(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if not args.from_installed:
        return
    if not args.triplet:
        parser.error("--from-installed requires --triplet")
    for flag, given in _VCPKG_ONLY:
        if given(args):
            parser.error(f"{flag} cannot be used with --from-installed: vcpkg is not run")


def _warning(text: str) -> None:
    _err(f"licencpp: warning: {text}")


def add_recipe(port: Port, recipe: Recipe | None) -> Port:
    """Description and source location from the port's recipe, else from its homepage."""
    description = recipe.description if recipe else None
    location = recipe.download_location if recipe else None
    return replace(
        port,
        description=description or port.description,
        download_location=location or port.download_location or homepage_location(port.homepage),
    )


def mark_direct(ports: Sequence[Port], names: frozenset[str]) -> list[Port]:
    """Also flag as direct the ports the manifest itself lists."""
    return [replace(p, direct=True) if p.name in names and not p.direct else p for p in ports]


def run_installed(args: argparse.Namespace) -> RunResult:
    manifest = Path(args.project_vcpkg_json)
    project = load_project(manifest)
    missing: list[str] = []
    ports = read_installed(Path(args.from_installed), args.triplet, missing)
    ports = mark_direct(ports, direct_dependency_names(manifest))
    document = build_document(
        project,
        ports,
        created=datetime.now(timezone.utc),
        namespace_uuid=str(uuid.uuid4()),
        tool_version=__version__,
        graph=args.graph,
    )
    write_document(document, Path(args.output))
    return RunResult(ports, [p for p in ports if not p.license], 0, missing)


def run(args: argparse.Namespace) -> RunResult:
    if args.from_installed:
        return run_installed(args)
    manifest = Path(args.project_vcpkg_json)
    project = load_project(manifest)
    vcpkg = find_vcpkg(args.vcpkg_executable)
    if os.path.dirname(vcpkg):
        vcpkg = os.path.abspath(vcpkg)
    manifest_dir = manifest.resolve().parent
    common = dict(
        triplet=args.triplet,
        host_triplet=args.host_triplet,
        features=split_features(args.project_features),
        overlay_ports=[_absolute(p) for p in args.overlay_ports],
    )

    text = run_depend_info(vcpkg, manifest_dir, fmt="json", **common)
    # vcpkg's depth is 0 only for a direct dependency nothing else needs.
    ports = mark_direct(
        parse_depend_info(text), direct_dependency_names(manifest, common["features"])
    )
    root = vcpkg_root_for(vcpkg)
    with recipe_finder(manifest, root, common["overlay_ports"], warn=_warning) as finder:
        ports = [add_recipe(port, finder.find(port.name, port.version)) for port in ports]
    host_only = sum(1 for p in ports if p.host_only)
    if args.exclude_host:
        ports = [p for p in ports if not p.host_only]

    document = build_document(
        project,
        ports,
        created=datetime.now(timezone.utc),
        namespace_uuid=str(uuid.uuid4()),
        tool_version=__version__,
        graph=args.graph,
    )
    write_document(document, Path(args.output))

    if args.mermaid:
        graph = run_depend_info(vcpkg, manifest_dir, fmt="mermaid", **common)
        Path(args.dependencies_md).write_text(graph, encoding="utf-8")
    if args.dependencies_dgml:
        graph = run_depend_info(vcpkg, manifest_dir, fmt="dgml", **common)
        Path(args.dependencies_dgml).write_text(graph, encoding="utf-8")

    return RunResult(ports, [p for p in ports if not p.license], host_only)


def print_summary(args: argparse.Namespace, result: RunResult) -> None:
    unsourced = sum(1 for p in result.ports if not p.download_location)
    undescribed = sum(1 for p in result.ports if not p.description)
    if args.verbose:
        for port in result.ports:
            _err(
                f"  {port.name} {port.version or '?'}: {port.license or 'no license'}; "
                f"source {port.download_location or 'unknown'}"
            )
    _err(
        f"{len(result.ports)} ports in the document, {result.host_only} host-only, "
        f"{len(result.unlicensed)} with no license"
        + (f", {len(result.missing)} with no vcpkg.spdx.json" if result.missing else "")
        + (f", {unsourced} with no known source location" if unsourced else "")
        + (f", {undescribed} with no description" if undescribed else "")
        + f"; written to {args.output}"
    )
    for port in result.unlicensed:
        _err(f"  {port.name} {port.version}: {port.license_note}")
    if args.strict and result.unlicensed:
        _err(f"licencpp: --strict: {len(result.unlicensed)} port(s) have no license")
    if args.strict and result.missing:
        _err(
            f"licencpp: --strict: {len(result.missing)} port(s) are missing from the "
            f"installed tree: {', '.join(result.missing)}"
        )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    check_installed_options(parser, args)
    _err(f"licencpp {__version__}")
    _announce_deprecated(args)
    try:
        result = run(args)
    except (ManifestError, DependInfoError, VcpkgError, InstalledTreeError, OSError) as exc:
        _err(f"licencpp: error: {exc}")
        return EXIT_ERROR
    print_summary(args, result)
    return EXIT_STRICT if args.strict and (result.unlicensed or result.missing) else EXIT_OK
