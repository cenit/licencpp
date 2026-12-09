import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml
from spdx_tools.spdx.parser.parse_anything import parse_file
from spdx_tools.spdx.validation.document_validator import validate_full_spdx_document

from licencpp.depend_info import parse_depend_info
from licencpp.manifest import load_project
from licencpp.model import Port, Project
from licencpp.spdx import build_document, write_document

FIXTURES = Path(__file__).parent / "fixtures"
CREATED = datetime(2026, 12, 9, 10, 30, 0, tzinfo=timezone.utc)
UUID = "11111111-2222-3333-4444-555555555555"


def build(project: Project, ports: list[Port], created: datetime = CREATED) -> dict:
    return build_document(
        project, ports, created=created, namespace_uuid=UUID, tool_version="1.0.0rc1"
    )


def make_port(name: str, **kwargs) -> Port:
    defaults = dict(
        version="1.0",
        license="MIT",
        license_note=None,
        homepage=None,
        features=(),
        triplets=("x64-linux",),
        host_only=False,
        direct=False,
        dependencies=(),
    )
    defaults.update(kwargs)
    return Port(name=name, **defaults)


PROJECT = Project(name="demo-app", version="1.2.3", license="MIT", homepage=None, description=None)


@pytest.fixture(scope="module")
def native() -> dict:
    text = (FIXTURES / "depend_info_native.json").read_text(encoding="utf-8")
    project = load_project(FIXTURES / "manifest" / "vcpkg.json")
    return build(project, parse_depend_info(text))


def package(doc: dict, name: str) -> dict:
    return next(p for p in doc["packages"] if p["name"] == name)


def edges(doc: dict, kind: str = "DEPENDS_ON") -> set[tuple[str, str]]:
    return {
        (r["spdxElementId"], r["relatedSpdxElement"])
        for r in doc["relationships"]
        if r["relationshipType"] == kind
    }


def test_document_header(native):
    assert native["spdxVersion"] == "SPDX-2.3"
    assert native["dataLicense"] == "CC0-1.0"
    assert native["SPDXID"] == "SPDXRef-DOCUMENT"
    assert native["name"] == "demo-app"
    assert native["documentNamespace"] == f"https://spdx.org/spdxdocs/demo-app-{UUID}"
    assert native["creationInfo"] == {
        "created": "2026-12-09T10:30:00Z",
        "creators": ["Tool: licencpp-1.0.0rc1"],
    }
    assert "documentDescribes" not in native


def test_non_utc_created_is_converted():
    created = datetime(2026, 12, 9, 21, 5, 11, 147000, tzinfo=timezone(timedelta(hours=1)))
    doc = build(PROJECT, [], created)
    assert doc["creationInfo"]["created"] == "2026-12-09T20:05:11Z"


def test_project_package(native):
    first = native["packages"][0]
    assert first["SPDXID"] == "SPDXRef-Package-demo-app"
    assert first["name"] == "demo-app"
    assert first["versionInfo"] == "1.2.3"
    assert first["primaryPackagePurpose"] == "APPLICATION"
    assert first["licenseDeclared"] == "MIT"
    assert first["downloadLocation"] == "NOASSERTION"
    assert first["filesAnalyzed"] is False
    assert first["licenseConcluded"] == "NOASSERTION"
    assert first["copyrightText"] == "NOASSERTION"
    assert "homepage" not in first
    assert "description" not in first
    assert "comment" not in first


def test_project_description_and_homepage():
    project = Project("p", None, None, "https://example.org", "A thing")
    pkg = build(project, [])["packages"][0]
    assert pkg["description"] == "A thing"
    assert pkg["homepage"] == "https://example.org"
    assert "versionInfo" not in pkg
    assert pkg["licenseDeclared"] == "NOASSERTION"


def test_packages_follow_input_order(native):
    names = [p["name"] for p in native["packages"]]
    assert names[0] == "demo-app"
    assert names[1:] == [
        p.name
        for p in parse_depend_info(
            (FIXTURES / "depend_info_native.json").read_text(encoding="utf-8")
        )
    ]


def test_ffmpeg_comment_and_license_comments(native):
    ffmpeg = package(native, "ffmpeg")
    assert ffmpeg["comment"] == "vcpkg port; triplets: x64-windows; features: gpl, x264"
    assert ffmpeg["licenseDeclared"] == "NOASSERTION"
    assert '"license": null' in ffmpeg["licenseComments"]
    assert ffmpeg["versionInfo"] == "7.1.1#2"
    assert ffmpeg["homepage"] == "https://ffmpeg.org"


def test_protobuf_host_only_comment(native):
    protobuf = package(native, "protobuf")
    assert protobuf["comment"] == ("vcpkg port; triplets: x64-windows; host-only (build-time tool)")
    assert "licenseComments" not in protobuf
    assert protobuf["licenseDeclared"] == "BSD-3-Clause"


def test_relationships(native):
    assert native["relationships"][0] == {
        "spdxElementId": "SPDXRef-DOCUMENT",
        "relationshipType": "DESCRIBES",
        "relatedSpdxElement": "SPDXRef-Package-demo-app",
    }
    deps = edges(native)
    assert ("SPDXRef-Package-curl", "SPDXRef-Package-zlib") in deps
    assert ("SPDXRef-Package-demo-app", "SPDXRef-Package-fmt") in deps
    assert ("SPDXRef-Package-demo-app", "SPDXRef-Package-zlib") not in deps
    assert edges(native, "DESCRIBES") == {("SPDXRef-DOCUMENT", "SPDXRef-Package-demo-app")}


def test_no_orphans_in_native_fixture(native):
    related = {b for _, b in edges(native)}
    for pkg in native["packages"][1:]:
        assert pkg["SPDXID"] in related


def test_spdxid_sanitising_and_collision():
    ports = [make_port("a_b", direct=True), make_port("a+b", direct=True), make_port("a-b")]
    doc = build(PROJECT, ports)
    assert [p["SPDXID"] for p in doc["packages"]] == [
        "SPDXRef-Package-demo-app",
        "SPDXRef-Package-a-b",
        "SPDXRef-Package-a-b-2",
        "SPDXRef-Package-a-b-3",
    ]


def test_orphan_is_attached_to_project():
    doc = build(PROJECT, [make_port("lonely")])
    assert ("SPDXRef-Package-demo-app", "SPDXRef-Package-lonely") in edges(doc)


def test_missing_dependency_is_skipped():
    ports = [make_port("a", direct=True, dependencies=("ghost", "b")), make_port("b")]
    doc = build(PROJECT, ports)
    assert edges(doc) == {
        ("SPDXRef-Package-demo-app", "SPDXRef-Package-a"),
        ("SPDXRef-Package-a", "SPDXRef-Package-b"),
    }


def test_dependency_edge_uses_collision_suffix():
    ports = [
        make_port("a_b", direct=True),
        make_port("a+b", direct=True),
        make_port("c", direct=True, dependencies=("a+b",)),
    ]
    assert ("SPDXRef-Package-c", "SPDXRef-Package-a-b-2") in edges(build(PROJECT, ports))


def test_writers_round_trip(native, tmp_path):
    json_path = tmp_path / "out.json"
    yaml_path = tmp_path / "out.yaml"
    write_document(native, json_path)
    write_document(native, yaml_path)
    assert json.loads(json_path.read_text(encoding="utf-8")) == native
    assert yaml.safe_load(yaml_path.read_text(encoding="utf-8")) == native
    assert b"\r" not in json_path.read_bytes()
    assert b"\r" not in yaml_path.read_bytes()
    assert yaml_path.read_text(encoding="utf-8").startswith("spdxVersion")


@pytest.mark.parametrize("suffix", [".json", ".yaml"])
def test_spdx_tools_validates(native, tmp_path, suffix):
    path = tmp_path / f"out{suffix}"
    write_document(native, path)
    document = parse_file(str(path))
    assert validate_full_spdx_document(document) == []
