import json
import shutil
from pathlib import Path

import pytest

from licencpp.installed import InstalledTreeError, read_installed

FIXTURE = Path(__file__).parent / "fixtures" / "installed"
TRIPLET = "x64-windows"


def by_name(ports):
    return {p.name: p for p in ports}


def write_spdx(root: Path, port: str, packages: list[dict], triplet: str = TRIPLET) -> None:
    folder = root / triplet / "share" / port
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "vcpkg.spdx.json").write_text(json.dumps({"packages": packages}), encoding="utf-8")


def write_status(root: Path, text: str) -> None:
    (root / "vcpkg").mkdir(exist_ok=True)
    (root / "vcpkg" / "status").write_text(text, encoding="utf-8")


def test_fixture_ports_versions_and_licenses():
    ports = by_name(read_installed(FIXTURE, TRIPLET))
    assert sorted(ports) == ["benchmark", "gtest", "libwebp", "vcpkg-cmake", "vcpkg-cmake-config"]
    assert ports["benchmark"].version == "1.9.4"
    assert ports["benchmark"].license == "Apache-2.0"
    assert ports["benchmark"].homepage == "https://github.com/google/benchmark"
    assert ports["gtest"].version == "1.17.0#1"
    assert ports["vcpkg-cmake"].homepage is None
    for port in ports.values():
        assert port.triplets == (TRIPLET,)
        assert port.host_only is False


def test_fixture_edges_and_direct():
    ports = by_name(read_installed(FIXTURE, TRIPLET))
    assert ports["benchmark"].dependencies == ("vcpkg-cmake", "vcpkg-cmake-config")
    assert ports["libwebp"].dependencies == ("vcpkg-cmake", "vcpkg-cmake-config")  # not itself
    assert ports["vcpkg-cmake"].dependencies == ()
    direct = sorted(n for n, p in ports.items() if p.direct)
    assert direct == ["benchmark", "gtest", "libwebp"]


def test_feature_paragraphs_add_features():
    ports = by_name(read_installed(FIXTURE, TRIPLET))
    assert ports["libwebp"].features == ("libwebpmux", "nearlossless", "simd", "unicode")
    assert ports["benchmark"].features == ()


def test_feature_dependencies_and_qualified_names(tmp_path):
    for name in ("a", "b", "c"):
        write_spdx(tmp_path, name, [{"name": name, "versionInfo": "1"}])
    write_status(
        tmp_path,
        "Package: a\nVersion: 1\nDepends: b:x64-windows, zlib\nArchitecture: x64-windows\n"
        "Status: install ok installed\n\n"
        "Package: a\nFeature: extra\nDepends: c[core,x]:x64-windows\nArchitecture: x64-windows\n"
        "Status: install ok installed\n\n"
        "Package: b\nVersion: 1\nArchitecture: x64-windows\nStatus: install ok installed\n\n",
    )
    ports = by_name(read_installed(tmp_path, TRIPLET))
    assert ports["a"].dependencies == ("b", "c")  # zlib is not in this tree
    assert ports["a"].features == ("extra",)
    assert {n for n, p in ports.items() if p.direct} == {"a"}


def test_other_architecture_and_not_installed_are_ignored(tmp_path):
    for name in ("a", "b"):
        write_spdx(tmp_path, name, [{"name": name, "versionInfo": "1"}])
    write_status(
        tmp_path,
        "Package: a\nFeature: f1\nDepends: b\nArchitecture: x64-linux\n"
        "Status: install ok installed\n\n"
        "Package: a\nFeature: f2\nArchitecture: x64-windows\nStatus: purge ok not-installed\n\n"
        "Package: a\nFeature: f3\nArchitecture: x64-windows\nStatus: install ok installed\n\n",
    )
    port = by_name(read_installed(tmp_path, TRIPLET))["a"]
    assert port.features == ("f3",)
    assert port.dependencies == ()


def test_license_prefers_binary_package_then_declared(tmp_path):
    write_spdx(
        tmp_path,
        "p",
        [
            {"name": "p", "versionInfo": "2", "licenseConcluded": "MIT"},
            {"name": "p:x64-windows", "versionInfo": "abi", "licenseConcluded": "MIT AND Zlib"},
        ],
    )
    write_spdx(
        tmp_path,
        "q",
        [
            {"name": "q:x64-windows", "licenseConcluded": "NOASSERTION", "licenseDeclared": "ISC"},
        ],
    )
    write_spdx(
        tmp_path,
        "r",
        [{"name": "r", "licenseConcluded": "", "licenseDeclared": "NONE"}],
    )
    ports = by_name(read_installed(tmp_path, TRIPLET))
    assert ports["p"].license == "MIT AND Zlib"
    assert ports["p"].version == "2"
    assert ports["q"].license == "ISC"
    assert ports["q"].version is None
    assert ports["r"].license is None
    assert ports["r"].license_note == "vcpkg concluded no license for this port"


def test_port_directory_without_spdx_is_skipped(tmp_path):
    write_spdx(tmp_path, "a", [{"name": "a", "versionInfo": "1"}])
    (tmp_path / TRIPLET / "share" / "doc").mkdir()
    assert [p.name for p in read_installed(tmp_path, TRIPLET)] == ["a"]


def test_missing_status_warns_and_attaches_flat(tmp_path, capsys):
    shutil.copytree(FIXTURE / TRIPLET, tmp_path / TRIPLET)
    ports = read_installed(tmp_path, TRIPLET)
    assert all(p.direct and p.dependencies == () and p.features == () for p in ports)
    assert "status" in capsys.readouterr().err


def test_missing_share_directory(tmp_path):
    with pytest.raises(InstalledTreeError, match="share"):
        read_installed(tmp_path, TRIPLET)


def test_unreadable_spdx_file_is_an_error(tmp_path):
    folder = tmp_path / TRIPLET / "share" / "a"
    folder.mkdir(parents=True)
    (folder / "vcpkg.spdx.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(InstalledTreeError, match="vcpkg.spdx.json"):
        read_installed(tmp_path, TRIPLET)


def test_null_license_reference_is_no_license(tmp_path):
    write_spdx(
        tmp_path,
        "n",
        [{"name": "n:x64-windows", "licenseConcluded": "LicenseRef-vcpkg-null"}],
    )
    port = by_name(read_installed(tmp_path, TRIPLET))["n"]
    assert port.license is None
    assert "null" in port.license_note


def test_listed_port_without_spdx_is_reported(tmp_path, capsys):
    write_spdx(tmp_path, "a", [{"name": "a", "versionInfo": "1"}])
    write_status(
        tmp_path,
        "Package: a\nVersion: 1\nArchitecture: x64-windows\nStatus: install ok installed\n\n"
        "Package: ghost\nVersion: 1\nArchitecture: x64-windows\nStatus: install ok installed\n\n"
        "Package: other\nVersion: 1\nArchitecture: x64-linux\nStatus: install ok installed\n\n"
        "Package: gone\nVersion: 1\nArchitecture: x64-windows\nStatus: purge ok not-installed\n\n",
    )
    missing: list[str] = []
    ports = read_installed(tmp_path, TRIPLET, missing=missing)
    assert [p.name for p in ports] == ["a"]
    assert missing == ["ghost"]
    err = capsys.readouterr().err
    assert err.count("warning") == 1
    assert "ghost" in err and "vcpkg.spdx.json" in err


def test_no_warning_when_every_listed_port_has_spdx(capsys):
    missing: list[str] = []
    read_installed(FIXTURE, TRIPLET, missing=missing)
    assert missing == []
    assert "warning" not in capsys.readouterr().err


def test_utf8_bom_in_spdx_and_status(tmp_path):
    folder = tmp_path / TRIPLET / "share" / "a"
    folder.mkdir(parents=True)
    (folder / "vcpkg.spdx.json").write_bytes(
        b"\xef\xbb\xbf" + json.dumps({"packages": [{"name": "a", "versionInfo": "7"}]}).encode()
    )
    (tmp_path / "vcpkg").mkdir()
    (tmp_path / "vcpkg" / "status").write_bytes(
        b"\xef\xbb\xbfPackage: a\nFeature: f\nArchitecture: x64-windows\n"
        b"Status: install ok installed\n\n"
    )
    port = by_name(read_installed(tmp_path, TRIPLET))["a"]
    assert port.version == "7"
    assert port.features == ("f",)


def test_fixture_descriptions_and_sources():
    ports = by_name(read_installed(FIXTURE, TRIPLET))
    assert ports["gtest"].download_location == "git+https://github.com/google/googletest@v1.17.0"
    assert ports["libwebp"].download_location == "git+https://github.com/webmproject/libwebp@v1.6.0"
    assert ports["libwebp"].description == (
        "WebP codec: library to encode and decode images in WebP format"
    )


def test_source_falls_back_to_a_repository_homepage(tmp_path):
    write_spdx(tmp_path, "a", [
        {"SPDXID": "SPDXRef-port", "name": "a", "versionInfo": "1", "homepage": "https://github.com/o/a"},
        {"SPDXID": "SPDXRef-resource-0", "name": "x", "downloadLocation": "NONE"},
    ])  # fmt: skip
    write_spdx(tmp_path, "b", [
        {"SPDXID": "SPDXRef-port", "name": "b", "versionInfo": "1", "homepage": "https://b.dev"},
    ])  # fmt: skip
    ports = by_name(read_installed(tmp_path, TRIPLET))
    assert ports["a"].download_location == "git+https://github.com/o/a.git"
    assert ports["b"].download_location is None


def test_unexpanded_or_non_url_resources_are_no_source(tmp_path):
    write_spdx(tmp_path, "meson", [
        {"SPDXID": "SPDXRef-port", "name": "meson", "versionInfo": "1"},
        {"SPDXID": "SPDXRef-resource-0", "name": "x", "downloadLocation": "${download_urls}"},
        {"SPDXID": "SPDXRef-resource-1", "name": "y", "downloadLocation": "https://x.org/${P}.patch"},
        {"SPDXID": "SPDXRef-resource-2", "name": "z", "downloadLocation": "https://x.org/m-1.tar.gz"},
    ])  # fmt: skip
    write_spdx(tmp_path, "only-bad", [
        {"SPDXID": "SPDXRef-port", "name": "only-bad", "versionInfo": "1"},
        {"SPDXID": "SPDXRef-resource-0", "name": "x", "downloadLocation": "${URLS}"},
    ])  # fmt: skip
    ports = by_name(read_installed(tmp_path, TRIPLET))
    assert ports["meson"].download_location == "https://x.org/m-1.tar.gz"
    assert ports["only-bad"].download_location is None
