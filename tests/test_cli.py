import json
import os
import shutil
import stat
import sys
from pathlib import Path

import pytest
import yaml
from spdx_tools.spdx.parser.parse_anything import parse_file
from spdx_tools.spdx.validation.document_validator import validate_full_spdx_document

from licencpp import __version__
from licencpp.cli import main
from licencpp.vcpkg import VcpkgError, find_vcpkg

FIXTURES = Path(__file__).parent / "fixtures"
FAKE = Path(__file__).parent / "fake_vcpkg.py"

UNKNOWN_FORMAT = (
    "error: --format=bogus is not a recognized format. "
    "--format must be one of `list`, `tree`, `mermaid`, `dot`, `dgml`, or `json`."
)


@pytest.fixture
def launcher(tmp_path: Path) -> str:
    """A launcher for fake_vcpkg.py that works on Windows and POSIX."""
    if os.name == "nt":
        path = tmp_path / "bin" / "fake vcpkg.cmd"
        path.parent.mkdir()
        path.write_text(f'@"{sys.executable}" "{FAKE}" %*\r\n', encoding="utf-8")
    else:
        path = tmp_path / "bin" / "fake vcpkg"
        path.parent.mkdir()
        path.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n', encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path)


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A manifest directory, the current directory, and the fake's environment."""
    proj = tmp_path / "my project"
    proj.mkdir()
    shutil.copy(FIXTURES / "manifest" / "vcpkg.json", proj / "vcpkg.json")
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.delenv("VCPKG_ROOT", raising=False)
    monkeypatch.setenv("FAKE_VCPKG_LOG", str(tmp_path / "calls.jsonl"))
    monkeypatch.setenv("FAKE_VCPKG_JSON", str(FIXTURES / "depend_info_native.json"))
    monkeypatch.delenv("FAKE_VCPKG_EXIT", raising=False)
    return proj


def calls(tmp_path: Path) -> list[dict]:
    log = tmp_path / "calls.jsonl"
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def run(project: Path, launcher: str, *extra: str) -> int:
    return main(
        [
            "--project-vcpkg-json",
            str(project / "vcpkg.json"),
            "--vcpkg-executable",
            launcher,
            *extra,
        ]
    )


def test_writes_valid_document(project, launcher, capsys):
    assert run(project, launcher) == 0
    out = Path("project_spdx_document.spdx.yaml")
    assert out.is_file()
    assert validate_full_spdx_document(parse_file(str(out))) == []
    captured = capsys.readouterr()
    assert captured.out == ""
    assert f"licencpp {__version__}" in captured.err


def test_vcpkg_invocation(project, launcher, tmp_path):
    rc = run(
        project, launcher,
        "--triplet", "x64-linux", "--host-triplet", "x64-linux-host",
        "--project-features", "a;b,c;;",
        "--overlay-ports", "ov1", "--overlay-ports", "ov2",
    )  # fmt: skip
    assert rc == 0
    first = calls(tmp_path)[0]
    assert Path(first["cwd"]).resolve() == project.resolve()
    argv = first["argv"]
    assert argv[0] == "depend-info"
    assert "--format=json" in argv
    assert any(a.startswith("--x-install-root=") for a in argv)
    assert "--triplet=x64-linux" in argv
    assert "--host-triplet=x64-linux-host" in argv
    assert [a for a in argv if a.startswith("--x-feature=")] == [
        "--x-feature=a",
        "--x-feature=b",
        "--x-feature=c",
    ]
    assert [a for a in argv if a.startswith("--overlay-ports=")] == [
        f"--overlay-ports={Path('ov1').resolve()}",
        f"--overlay-ports={Path('ov2').resolve()}",
    ]


def test_optional_arguments_absent_by_default(project, launcher, tmp_path):
    assert run(project, launcher) == 0
    argv = calls(tmp_path)[0]["argv"]
    assert not any(
        a.startswith(("--triplet", "--host-triplet", "--x-feature", "--overlay")) for a in argv
    )


def test_snake_case_spellings(project, launcher, tmp_path):
    rc = main(
        [
            "--project_vcpkg_json", str(project / "vcpkg.json"),
            "--vcpkg_executable", launcher,
            "--project_features", "x",
            "--host_triplet", "h",
            "--overlay_ports", "ov",
            "--exclude_host",
        ]
    )  # fmt: skip
    assert rc == 0
    argv = calls(tmp_path)[0]["argv"]
    assert (
        "--x-feature=x" in argv
        and "--host-triplet=h" in argv
        and f"--overlay-ports={Path('ov').resolve()}" in argv
    )


def test_exclude_host(project, launcher):
    assert run(project, launcher, "--output", "all.yaml") == 0
    assert run(project, launcher, "--exclude-host", "--output", "nohost.yaml") == 0
    all_names = {p.name for p in parse_file("all.yaml").packages}
    kept = {p.name for p in parse_file("nohost.yaml").packages}
    assert "vcpkg-cmake" in all_names
    assert "vcpkg-cmake" not in kept
    assert "zlib" in kept


def test_strict_exits_2_but_writes_document(project, launcher, capsys):
    assert run(project, launcher, "--strict", "--output", "strict.yaml") == 2
    assert Path("strict.yaml").is_file()
    assert "ffmpeg" in capsys.readouterr().err


def test_not_strict_exits_0_with_unlicensed(project, launcher):
    assert run(project, launcher) == 0


def test_strict_passes_when_all_licensed(project, launcher, tmp_path, monkeypatch):
    data = json.loads((FIXTURES / "depend_info_native.json").read_text(encoding="utf-8"))
    for entry in data.values():
        entry["license"] = "MIT"
    licensed = tmp_path / "licensed.json"
    licensed.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setenv("FAKE_VCPKG_JSON", str(licensed))
    assert run(project, launcher, "--strict") == 0


def test_summary_on_stderr_stdout_empty(project, launcher, capsys):
    assert run(project, launcher) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "ports" in captured.err
    assert "host-only" in captured.err
    assert "no license" in captured.err
    assert "  ffmpeg " in captured.err
    assert "the port declares" in captured.err


def test_verbose_lists_ports(project, launcher, capsys):
    assert run(project, launcher, "--verbose") == 0
    assert "zlib" in capsys.readouterr().err


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    captured = capsys.readouterr()
    assert captured.out == f"licencpp {__version__}\n"


def test_deprecated_options_notice(project, launcher, capsys):
    rc = run(project, launcher, "--vcpkg-ports-dir", "x", "--vcpkg_additional_registry", "y")
    assert rc == 0
    err = capsys.readouterr().err
    assert err.count("deprecated") == 2
    assert "--vcpkg-ports-dir" in err and "--vcpkg-additional-registry" in err
    assert "vcpkg-configuration.json" in err and "--overlay-ports" in err


def test_no_notice_without_deprecated_options(project, launcher, capsys):
    assert run(project, launcher, "--vcpkg-ports-dir", "") == 0
    assert "deprecated" not in capsys.readouterr().err


def test_vcpkg_failure_shows_stderr(project, launcher, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_VCPKG_EXIT", "3")
    monkeypatch.setenv("FAKE_VCPKG_STDERR", "error: something broke in vcpkg\n")
    assert run(project, launcher) == 1
    err = capsys.readouterr().err
    assert "licencpp: error:" in err
    assert "something broke in vcpkg" in err
    assert "Traceback" not in err


def test_unknown_json_format_gives_update_hint(project, launcher, monkeypatch, capsys):
    old = UNKNOWN_FORMAT.replace("bogus", "json").replace(", or `json`", "")
    monkeypatch.setenv("FAKE_VCPKG_EXIT", "1")
    monkeypatch.setenv("FAKE_VCPKG_STDERR", old + "\n")
    assert run(project, launcher) == 1
    err = capsys.readouterr().err
    assert "depend-info --format=json" in err
    assert "2026-10-29" in err
    assert "git pull" in err and "bootstrap" in err
    assert "--from-installed" in err


def test_missing_manifest(tmp_path, launcher, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("VCPKG_ROOT", raising=False)
    rc = main(["--project-vcpkg-json", str(tmp_path / "nope.json"), "--vcpkg-executable", launcher])
    assert rc == 1
    assert "licencpp: error:" in capsys.readouterr().err


def test_mermaid_and_dgml_files(project, launcher):
    assert run(project, launcher, "--mermaid", "--dependencies-dgml", "deps.dgml") == 0
    assert "graph TD" in Path("dependencies.md").read_text(encoding="utf-8")
    assert "DirectedGraph" in Path("deps.dgml").read_text(encoding="utf-8")


def test_no_dgml_or_mermaid_by_default(project, launcher):
    assert run(project, launcher) == 0
    assert not Path("dependencies.md").exists()
    assert not list(Path(".").glob("*.dgml"))


def test_mermaid_custom_path(project, launcher):
    assert run(project, launcher, "--mermaid", "--dependencies-md", "out docs.md") == 0
    assert Path("out docs.md").is_file()


def test_no_vcpkg_installed_left_in_project(project, launcher):
    assert run(project, launcher) == 0
    assert sorted(p.name for p in project.iterdir()) == ["vcpkg.json"]


class TestFindVcpkg:
    def test_explicit_wins(self, monkeypatch):
        monkeypatch.setenv("VCPKG_ROOT", "/nonexistent")
        assert find_vcpkg("/some/vcpkg") == "/some/vcpkg"

    def test_from_vcpkg_root(self, tmp_path, monkeypatch):
        exe = tmp_path / ("vcpkg.exe" if os.name == "nt" else "vcpkg")
        exe.write_text("", encoding="utf-8")
        monkeypatch.setenv("VCPKG_ROOT", str(tmp_path))
        assert find_vcpkg(None) == str(exe)

    def test_from_path(self, tmp_path, monkeypatch):
        monkeypatch.delenv("VCPKG_ROOT", raising=False)
        name = "vcpkg.cmd" if os.name == "nt" else "vcpkg"
        exe = tmp_path / name
        exe.write_text("", encoding="utf-8")
        exe.chmod(0o755)
        monkeypatch.setenv("PATH", str(tmp_path))
        monkeypatch.setenv("PATHEXT", ".CMD;.EXE")
        assert Path(find_vcpkg(None)).name.lower() == name

    def test_nothing_found(self, tmp_path, monkeypatch):
        monkeypatch.delenv("VCPKG_ROOT", raising=False)
        monkeypatch.setenv("PATH", str(tmp_path))
        with pytest.raises(VcpkgError):
            find_vcpkg(None)


def test_features_are_stripped(project, launcher, tmp_path):
    assert run(project, launcher, "--project-features", " a ; b , c ") == 0
    argv = calls(tmp_path)[0]["argv"]
    assert [a for a in argv if a.startswith("--x-feature=")] == [
        "--x-feature=a",
        "--x-feature=b",
        "--x-feature=c",
    ]


@pytest.mark.parametrize("argv", [["--bogus-option"], ["--triplet"]])
def test_usage_errors_exit_1(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "usage:" in captured.err


def test_help_exits_0(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    assert "usage:" in capsys.readouterr().out


INSTALLED = FIXTURES / "installed"


def run_installed(project: Path, *extra: str, vcpkg: str = "does-not-exist/vcpkg") -> int:
    return main(
        [
            "--project-vcpkg-json",
            str(project / "vcpkg.json"),
            "--vcpkg-executable",
            vcpkg,
            "--from-installed",
            str(INSTALLED),
            *extra,
        ]
    )


def test_from_installed_writes_valid_document(project, tmp_path, capsys):
    assert run_installed(project, "--triplet", "x64-windows") == 0
    out = Path("project_spdx_document.spdx.yaml")
    assert validate_full_spdx_document(parse_file(str(out))) == []
    text = out.read_text(encoding="utf-8")
    assert "benchmark" in text and "libwebp" in text
    assert not (tmp_path / "calls.jsonl").exists()  # vcpkg never ran
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "5 ports in the document" in captured.err


def test_from_installed_snake_case_spelling(project):
    rc = main(
        [
            "--project_vcpkg_json", str(project / "vcpkg.json"),
            "--from_installed", str(INSTALLED),
            "--triplet", "x64-windows",
        ]
    )  # fmt: skip
    assert rc == 0


def test_from_installed_requires_triplet(project, capsys):
    with pytest.raises(SystemExit) as exc:
        run_installed(project)
    assert exc.value.code == 1
    assert "--triplet" in capsys.readouterr().err
    assert not Path("project_spdx_document.spdx.yaml").exists()


@pytest.mark.parametrize(
    "extra",
    [
        ["--exclude-host"],
        ["--project-features", "a"],
        ["--overlay-ports", "ov"],
        ["--host-triplet", "x64-windows"],
        ["--mermaid"],
        ["--dependencies-dgml", "g.dgml"],
    ],
)
def test_from_installed_rejects_vcpkg_options(project, tmp_path, capsys, extra):
    with pytest.raises(SystemExit) as exc:
        run_installed(project, "--triplet", "x64-windows", *extra)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert extra[0] in err and "--from-installed" in err
    assert not (tmp_path / "calls.jsonl").exists()
    assert not Path("project_spdx_document.spdx.yaml").exists()


def test_from_installed_missing_tree_exits_1(project, tmp_path, capsys):
    rc = main(
        [
            "--project-vcpkg-json", str(project / "vcpkg.json"),
            "--from-installed", str(tmp_path / "nowhere"),
            "--triplet", "x64-windows",
        ]
    )  # fmt: skip
    assert rc == 1
    assert "share" in capsys.readouterr().err


def test_from_installed_strict(project, tmp_path, capsys):
    tree = tmp_path / "tree"
    shutil.copytree(INSTALLED, tree)
    spdx = tree / "x64-windows" / "share" / "gtest" / "vcpkg.spdx.json"
    data = json.loads(spdx.read_text(encoding="utf-8"))
    for package in data["packages"]:
        package["licenseConcluded"] = "NOASSERTION"
    spdx.write_text(json.dumps(data), encoding="utf-8")
    argv = [
        "--project-vcpkg-json", str(project / "vcpkg.json"),
        "--from-installed", str(tree),
        "--triplet", "x64-windows",
    ]  # fmt: skip
    assert main(argv) == 0
    assert main([*argv, "--strict"]) == 2
    assert "gtest 1.17.0#1: vcpkg concluded no license" in capsys.readouterr().err


def test_from_installed_strict_when_a_listed_port_has_no_spdx(project, tmp_path, capsys):
    tree = tmp_path / "tree"
    shutil.copytree(INSTALLED, tree)
    shutil.rmtree(tree / "x64-windows" / "share" / "gtest")
    argv = [
        "--project-vcpkg-json", str(project / "vcpkg.json"),
        "--from-installed", str(tree),
        "--triplet", "x64-windows",
    ]  # fmt: skip
    assert main(argv) == 0
    err = capsys.readouterr().err
    assert "gtest" in err and "1 with no vcpkg.spdx.json" in err
    assert main([*argv, "--strict"]) == 2
    assert "--strict: 1 port(s) are missing from the installed tree" in capsys.readouterr().err


def test_relative_vcpkg_root_is_made_absolute(project, tmp_path, monkeypatch):
    root = tmp_path / "work" / "vroot"
    root.mkdir()
    (root / "vcpkg").write_text("", encoding="utf-8")
    monkeypatch.setenv("VCPKG_ROOT", "vroot")  # relative to the current directory
    seen: list[str] = []

    def fake_run(vcpkg, manifest_dir, **kwargs):
        seen.append(vcpkg)
        return (FIXTURES / "depend_info_native.json").read_text(encoding="utf-8")

    monkeypatch.setattr("licencpp.cli.run_depend_info", fake_run)
    assert main(["--project-vcpkg-json", str(project / "vcpkg.json")]) == 0
    assert os.path.isabs(seen[0])
    assert Path(seen[0]) == (root / "vcpkg").resolve()


def load_output(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def depends_on(doc: dict) -> set[tuple[str, str]]:
    return {
        (r["spdxElementId"], r["relatedSpdxElement"])
        for r in doc["relationships"]
        if r["relationshipType"] == "DEPENDS_ON"
    }


def test_default_graph_is_a_tree(project, launcher):
    assert run(project, launcher) == 0
    doc = load_output(Path("project_spdx_document.spdx.yaml"))
    targets = [b for _, b in depends_on(doc)]
    assert len(targets) == len(set(targets)) == len(doc["packages"]) - 1


def test_graph_full_and_flat(project, launcher):
    assert run(project, launcher, "--graph", "full", "--output", "full.spdx.yaml") == 0
    assert run(project, launcher, "--graph", "flat", "--output", "flat.spdx.yaml") == 0
    assert run(project, launcher, "--output", "tree.spdx.yaml") == 0
    full, flat, tree = (
        depends_on(load_output(Path(f"{n}.spdx.yaml"))) for n in ("full", "flat", "tree")
    )
    assert {a for a, _ in flat} == {"SPDXRef-Package-demo-app"}
    assert tree < full
    assert len(flat) == len(tree) < len(full)


def test_unknown_graph_is_a_usage_error(project, launcher, capsys):
    with pytest.raises(SystemExit) as exc:
        run(project, launcher, "--graph", "dense")
    assert exc.value.code == 1
    assert "--graph" in capsys.readouterr().err


def test_manifest_dependency_that_others_also_need_is_direct(project, launcher):
    # In the fixture zlib has depth 1 (curl needs it); here the manifest lists it too.
    manifest = json.loads((project / "vcpkg.json").read_text(encoding="utf-8"))
    manifest["dependencies"].append("zlib")
    (project / "vcpkg.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert run(project, launcher) == 0
    doc = load_output(Path("project_spdx_document.spdx.yaml"))
    zlib = next(p for p in doc["packages"] if p["name"] == "zlib")
    assert "direct dependency" in zlib["comment"]
    assert "required by: curl" in zlib["comment"]
    assert ("SPDXRef-Package-demo-app", "SPDXRef-Package-zlib") in depends_on(doc)


def test_without_the_manifest_entry_zlib_is_not_direct(project, launcher):
    assert run(project, launcher) == 0
    doc = load_output(Path("project_spdx_document.spdx.yaml"))
    zlib = next(p for p in doc["packages"] if p["name"] == "zlib")
    assert "direct dependency" not in zlib["comment"]
    assert ("SPDXRef-Package-curl", "SPDXRef-Package-zlib") in depends_on(doc)


def test_source_falls_back_to_the_homepage_without_a_vcpkg_root(project, launcher):
    # The fake vcpkg has no .vcpkg-root and VCPKG_ROOT is unset: no recipe can be read.
    assert run(project, launcher) == 0
    doc = load_output(Path("project_spdx_document.spdx.yaml"))
    curl = next(p for p in doc["packages"] if p["name"] == "curl")
    ffmpeg = next(p for p in doc["packages"] if p["name"] == "ffmpeg")
    assert curl["downloadLocation"] == "NOASSERTION"  # homepage https://curl.se/ is no repository
    assert ffmpeg["downloadLocation"] == "NOASSERTION"
    fmt = next(p for p in doc["packages"] if p["name"] == "fmt")
    assert fmt["downloadLocation"] == "git+https://github.com/fmtlib/fmt.git"


def test_summary_counts_ports_without_a_source(project, launcher, capsys):
    assert run(project, launcher) == 0
    assert "with no known source location" in capsys.readouterr().err
