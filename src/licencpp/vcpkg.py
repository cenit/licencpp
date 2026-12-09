"""Locate and run the vcpkg executable."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path


class VcpkgError(RuntimeError):
    """vcpkg could not be found or failed."""


UPDATE_HINT = (
    "licencpp needs vcpkg-tool 2026-10-29 or later (`depend-info --format=json`): "
    "update vcpkg (`git pull` in the vcpkg checkout, then run its bootstrap script again). "
    "`--from-installed` needs no vcpkg executable"
)


def find_vcpkg(explicit: str | None) -> str:
    if explicit:
        return explicit
    root = os.environ.get("VCPKG_ROOT")
    if root:
        for name in ("vcpkg.exe", "vcpkg"):
            candidate = Path(root) / name
            if candidate.is_file():
                return str(candidate)
    found = shutil.which("vcpkg")
    if found:
        return found
    raise VcpkgError(
        "vcpkg not found: pass --vcpkg-executable, set VCPKG_ROOT to a bootstrapped "
        "vcpkg checkout, or put vcpkg on PATH"
    )


def _tail(text: str, lines: int = 20) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])


def run_depend_info(
    vcpkg: str,
    manifest_dir: Path,
    *,
    fmt: str,
    triplet: str | None = None,
    host_triplet: str | None = None,
    features: Sequence[str] = (),
    overlay_ports: Sequence[str] = (),
) -> str:
    with tempfile.TemporaryDirectory(prefix="licencpp-") as tmp:
        cmd = [vcpkg, "depend-info", f"--format={fmt}", f"--x-install-root={tmp}"]
        if triplet:
            cmd.append(f"--triplet={triplet}")
        if host_triplet:
            cmd.append(f"--host-triplet={host_triplet}")
        cmd.extend(f"--x-feature={feature}" for feature in features)
        cmd.extend(f"--overlay-ports={path}" for path in overlay_ports)
        try:
            result = subprocess.run(
                cmd,
                cwd=manifest_dir,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except OSError as exc:
            raise VcpkgError(f"cannot run vcpkg ({vcpkg}): {exc}") from exc
    if result.returncode != 0:
        output = f"{result.stderr}\n{result.stdout}"
        if fmt == "json" and "not a recognized format" in output:
            raise VcpkgError(f"{UPDATE_HINT}\nvcpkg said: {_tail(result.stderr or result.stdout)}")
        message = f"vcpkg depend-info failed with exit code {result.returncode}"
        details = [part for part in (_tail(result.stderr), _tail(result.stdout)) if part]
        raise VcpkgError("\n".join([message, *details]))
    return result.stdout
