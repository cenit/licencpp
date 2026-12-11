import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from licencpp.recipes import Recipe, recipe_finder, split_version

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

PORTFILE = 'vcpkg_from_github(OUT_SOURCE_PATH S REPO acme/{name} REF "v${{VERSION}}")\n'


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def write_port(directory: Path, name: str, version: str, port_version: int = 0) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    manifest = {"name": name, "version": version, "description": f"{name} {version}"}
    if port_version:
        manifest["port-version"] = port_version
    (directory / "vcpkg.json").write_text(json.dumps(manifest), encoding="utf-8")
    (directory / "portfile.cmake").write_text(PORTFILE.format(name=name), encoding="utf-8")


def make_registry(root: Path, history: list[tuple[str, str, int]]) -> str:
    """A Git registry holding each (name, version, port-version) in turn; returns its HEAD."""
    root.mkdir(parents=True)
    git(root, "init", "-q")
    versions: dict[str, list[dict]] = {}
    for name, version, port_version in history:
        write_port(root / "ports" / name, name, version, port_version)
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", f"{name} {version}")
        tree = git(root, "rev-parse", f"HEAD:ports/{name}")
        entry = {"git-tree": tree, "version": version, "port-version": port_version}
        versions.setdefault(name, []).insert(0, entry)
    for name, entries in versions.items():
        path = root / "versions" / f"{name[0]}-" / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"versions": entries}), encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "versions")
    return git(root, "rev-parse", "HEAD")


def write_manifest(project: Path, data: dict, config: dict | None = None) -> Path:
    project.mkdir(parents=True, exist_ok=True)
    manifest = project / "vcpkg.json"
    manifest.write_text(json.dumps({"name": "app", **data}), encoding="utf-8")
    if config is not None:
        (project / "vcpkg-configuration.json").write_text(json.dumps(config), encoding="utf-8")
    return manifest


def test_split_version():
    assert split_version("8.14.0#2") == ("8.14.0", 2)
    assert split_version("2024-01-01") == ("2024-01-01", 0)
    assert split_version(None) == (None, 0)


def test_builtin_registry_reads_the_resolved_version_from_history(tmp_path):
    root = tmp_path / "vcpkg"
    make_registry(root, [("zlib", "1.2.13", 0), ("zlib", "1.3.1", 2)])
    manifest = write_manifest(tmp_path / "app", {"builtin-baseline": "x"})
    with recipe_finder(manifest, root, cache=tmp_path / "no-cache") as finder:
        old = finder.find("zlib", "1.2.13")
        new = finder.find("zlib", "1.3.1#2")
        assert finder.find("zlib", "9.9") is None
        assert finder.find("absent", "1.0") is None
    assert old == Recipe("zlib 1.2.13", "git+https://github.com/acme/zlib.git@v1.2.13")
    assert new == Recipe("zlib 1.3.1", "git+https://github.com/acme/zlib.git@v1.3.1")


def test_git_registry_from_the_vcpkg_cache_follows_package_patterns(tmp_path):
    root = tmp_path / "vcpkg"
    make_registry(root, [("boost-graph", "1.0", 0)])
    cache = tmp_path / "cache"
    baseline = make_registry(cache / "git", [("boost-graph", "2.0", 1), ("mylib", "3.0", 0)])
    config = {
        "default-registry": {"kind": "builtin", "baseline": "x"},
        "registries": [
            {"kind": "git", "repository": "https://example.invalid/reg.git", "baseline": baseline,
             "packages": ["boost-*", "mylib"]},
        ],
    }  # fmt: skip
    manifest = write_manifest(tmp_path / "app", {}, config)
    with recipe_finder(manifest, root, cache=cache) as finder:
        assert finder.find("mylib", "3.0").description == "mylib 3.0"
        assert finder.find("boost-graph", "2.0#1").description == "boost-graph 2.0"
        # the builtin registry is not consulted for a port the configuration assigns elsewhere
        assert finder.find("boost-graph", "1.0") is None


def test_git_registry_of_microsoft_vcpkg_uses_the_vcpkg_checkout(tmp_path):
    root = tmp_path / "vcpkg"
    baseline = make_registry(root, [("fmt", "11.0.2", 1)])
    config = {"default-registry": {"kind": "git", "baseline": baseline,
                                   "repository": "https://github.com/microsoft/vcpkg"}}  # fmt: skip
    manifest = write_manifest(tmp_path / "app", {}, config)
    with recipe_finder(manifest, root, cache=tmp_path / "no-cache") as finder:
        assert finder.find("fmt", "11.0.2#1").description == "fmt 11.0.2"


def test_null_default_registry_and_missing_root(tmp_path):
    manifest = write_manifest(tmp_path / "app", {}, {"default-registry": None})
    with recipe_finder(manifest, tmp_path, cache=tmp_path) as finder:
        assert finder.find("fmt", "1.0") is None
    manifest = write_manifest(tmp_path / "app2", {})
    with recipe_finder(manifest, None, cache=tmp_path) as finder:
        assert finder.find("fmt", "1.0") is None


def test_overlays_win_and_must_match_the_version(tmp_path, monkeypatch):
    root = tmp_path / "vcpkg"
    make_registry(root, [("fmt", "1.0", 0)])
    overlay = tmp_path / "overlay"
    write_port(overlay / "fmt", "fmt", "1.0")
    (overlay / "fmt" / "portfile.cmake").write_text(
        "vcpkg_from_git(OUT_SOURCE_PATH S URL https://mirror.example/fmt.git REF v1)", "utf-8"
    )
    single = tmp_path / "single-port"
    write_port(single, "zlib", "2.0")
    monkeypatch.setenv("VCPKG_OVERLAY_PORTS", str(single))
    manifest = write_manifest(tmp_path / "app", {})
    with recipe_finder(manifest, root, [str(overlay)], cache=tmp_path / "c") as finder:
        assert (
            finder.find("fmt", "1.0").download_location == "git+https://mirror.example/fmt.git@v1"
        )
        assert finder.find("zlib", "2.0").description == "zlib 2.0"
        assert finder.find("zlib", "3.0") is None


def test_configuration_overlays_and_filesystem_registry(tmp_path):
    project = tmp_path / "app"
    write_port(project / "my-ports" / "local", "local", "0.1")
    registry = tmp_path / "fsreg"
    write_port(registry / "ports" / "corp", "corp", "4.2", 3)
    versions = registry / "versions" / "c-" / "corp.json"
    versions.parent.mkdir(parents=True)
    versions.write_text(json.dumps({"versions": [
        {"version": "4.2", "port-version": 3, "path": "$/ports/corp"}]}), "utf-8")  # fmt: skip
    config = {
        "overlay-ports": ["my-ports"],
        "registries": [{"kind": "filesystem", "path": "../fsreg", "packages": ["corp"]}],
    }
    manifest = write_manifest(project, {}, config)
    with recipe_finder(manifest, None, cache=tmp_path / "c") as finder:
        assert finder.find("local", "0.1").description == "local 0.1"
        assert finder.find("corp", "4.2#3").download_location == (
            "git+https://github.com/acme/corp.git@v4.2"
        )


def test_configuration_embedded_in_the_manifest(tmp_path):
    registry = tmp_path / "fsreg"
    write_port(registry / "ports" / "corp", "corp", "1.0")
    versions = registry / "versions" / "c-" / "corp.json"
    versions.parent.mkdir(parents=True)
    versions.write_text(
        json.dumps({"versions": [{"version": "1.0", "path": "$/ports/corp"}]}), "utf-8"
    )
    config = {"default-registry": {"kind": "filesystem", "path": "../fsreg"}}
    manifest = write_manifest(tmp_path / "app", {"vcpkg-configuration": config})
    with recipe_finder(manifest, None, cache=tmp_path / "c") as finder:
        assert finder.find("corp", "1.0").description == "corp 1.0"


def test_shallow_or_broken_repository_gives_no_recipe(tmp_path):
    root = tmp_path / "vcpkg"
    root.mkdir()
    versions = root / "versions" / "f-" / "fmt.json"
    versions.parent.mkdir(parents=True)
    tree = "0" * 40
    versions.write_text(json.dumps({"versions": [{"version": "1.0", "git-tree": tree}]}), "utf-8")
    manifest = write_manifest(tmp_path / "app", {})
    with recipe_finder(manifest, root, cache=tmp_path / "c") as finder:
        assert finder.find("fmt", "1.0") is None


def registry_config(baseline: str, *registries: list[str]) -> dict:
    return {
        "registries": [
            {"kind": "git", "repository": f"https://example.invalid/r{i}.git",
             "baseline": baseline, "packages": packages}
            for i, packages in enumerate(registries)
        ]
    }  # fmt: skip


def test_registry_precedence_exact_longest_prefix_then_first(tmp_path, monkeypatch):
    from licencpp import recipes

    seen = []
    monkeypatch.setattr(
        recipes.RecipeFinder,
        "_from_registry",
        lambda self, registry, name, wanted: seen.append(
            (name, registry.get("repository", registry.get("kind")))
        ),
    )
    config = registry_config("b", ["boost-*", "zlib"], ["boost-graph"], ["b*"], ["zlib"])
    manifest = write_manifest(tmp_path / "app", {}, config)
    with recipe_finder(manifest, None, cache=tmp_path) as finder:
        for name in ("boost-graph", "boost-any", "bzip2", "zlib", "curl"):
            finder.find(name, "1")
    assert seen == [
        ("boost-graph", "https://example.invalid/r1.git"),  # exact beats any prefix
        ("boost-any", "https://example.invalid/r0.git"),  # longer prefix wins
        ("bzip2", "https://example.invalid/r2.git"),
        ("zlib", "https://example.invalid/r0.git"),  # same rank: first registry
        ("curl", "builtin"),  # no match: the default registry
    ]


def test_reader_skips_non_blob_bodies_and_warns_once_on_an_unreadable_repository(tmp_path):
    from licencpp.recipes import _GitReader

    root = tmp_path / "repo"
    make_registry(root, [("fmt", "1.0", 0)])
    reader = _GitReader(["-C", str(root)], "repo")
    try:
        assert reader.read("HEAD:ports") is None  # a tree, body discarded
        assert reader.read("HEAD:ports/fmt/vcpkg.json") is not None  # still in step
        assert reader.read("HEAD:no-such-file") is None
        assert reader.read("HEAD:ports/fmt/portfile.cmake") is not None
    finally:
        reader.close()
    warnings = []
    broken = _GitReader(["-C", str(tmp_path / "not-a-repo")], "nowhere", warnings.append)
    try:
        assert broken.read("HEAD:x") is None
        assert broken.read("HEAD:y") is None
    finally:
        broken.close()
    assert len(warnings) == 1 and "nowhere" in warnings[0]


def test_vcpkg_root_for_a_bare_name_on_path(tmp_path, monkeypatch):
    from licencpp.recipes import vcpkg_root_for

    root = tmp_path / "vcpkg"
    root.mkdir()
    (root / ".vcpkg-root").write_text("", "utf-8")
    exe = root / ("vcpkg.exe" if os.name == "nt" else "vcpkg")
    exe.write_text("", "utf-8")
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", str(root))
    monkeypatch.delenv("VCPKG_ROOT", raising=False)
    assert vcpkg_root_for("vcpkg") == root.resolve()
    assert vcpkg_root_for(str(tmp_path / "elsewhere" / "vcpkg")) is None
