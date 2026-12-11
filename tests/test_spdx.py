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


def build(
    project: Project, ports: list[Port], created: datetime = CREATED, graph: str = "tree"
) -> dict:
    return build_document(
        project,
        ports,
        created=created,
        namespace_uuid=UUID,
        tool_version="1.0.0rc1",
        graph=graph,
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
    assert ffmpeg["comment"] == (
        "vcpkg port; triplets: x64-windows; features: gpl, x264; direct dependency"
    )
    assert ffmpeg["licenseDeclared"] == "NOASSERTION"
    assert '"license": null' in ffmpeg["licenseComments"]
    assert ffmpeg["versionInfo"] == "7.1.1#2"
    assert ffmpeg["homepage"] == "https://ffmpeg.org"


def test_protobuf_host_only_comment(native):
    protobuf = package(native, "protobuf")
    assert protobuf["comment"] == (
        "vcpkg port; triplets: x64-windows; host-only (build-time tool); direct dependency"
    )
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
        make_port("a+b"),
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


def test_project_package_file_name_marks_the_project(native):
    assert native["packages"][0]["packageFileName"] == "."
    for pkg in native["packages"][1:]:
        assert pkg["packageFileName"] == f"/.licencpp/vcpkg-ports/{pkg['name']}"


def test_only_the_project_has_an_empty_or_dot_file_name():
    # ORT picks the project as the one package whose file name is empty or ".".
    doc = build(PROJECT, [make_port("a", direct=True), make_port("b")])
    marked = [p for p in doc["packages"] if p.get("packageFileName", "") in ("", ".")]
    assert [p["name"] for p in marked] == ["demo-app"]


def test_namespace_is_percent_encoded():
    project = Project("my proj/é", None, None, None, None)
    doc = build(project, [])
    assert doc["documentNamespace"] == f"https://spdx.org/spdxdocs/my%20proj%2F%C3%A9-{UUID}"
    assert doc["name"] == "my proj/é"


LICENSE_REF_PORTS = [
    make_port(
        "bm",
        direct=True,
        license="Apache-2.0 AND LicenseRef-BitMagic-Attribution AND MIT",
    ),
    make_port("pd", direct=True, license="LicenseRef-Public-Domain"),
    make_port("pd2", direct=True, license="(LicenseRef-Public-Domain OR ISC) AND Zlib"),
]


def test_extracted_licensing_infos():
    doc = build(PROJECT, LICENSE_REF_PORTS)
    infos = doc["hasExtractedLicensingInfos"]
    assert [i["licenseId"] for i in infos] == [
        "LicenseRef-BitMagic-Attribution",
        "LicenseRef-Public-Domain",
    ]
    for info in infos:
        assert info["extractedText"].strip()
    assert "bm" in infos[0]["comment"]
    assert "pd" in infos[1]["comment"] and "pd2" in infos[1]["comment"]
    assert "bm" not in infos[1]["comment"]


def test_project_license_ref_is_collected():
    project = Project("p", None, "LicenseRef-Mine", None, None)
    doc = build(project, [])
    (info,) = doc["hasExtractedLicensingInfos"]
    assert info["licenseId"] == "LicenseRef-Mine"
    assert "p" in info["comment"]


def test_no_extracted_infos_key_without_license_ref(native):
    assert "hasExtractedLicensingInfos" not in native


@pytest.mark.parametrize("suffix", [".json", ".yaml"])
def test_license_ref_document_validates(tmp_path, suffix):
    path = tmp_path / f"out{suffix}"
    write_document(build(PROJECT, LICENSE_REF_PORTS), path)
    assert validate_full_spdx_document(parse_file(str(path))) == []


# a -> b, c;  b -> d;  c -> d, e;  d -> e   (a is the only direct dependency)
DIAMOND = [
    make_port("a", direct=True, dependencies=("b", "c")),
    make_port("b", dependencies=("d",)),
    make_port("c", dependencies=("d", "e")),
    make_port("d", dependencies=("e",)),
    make_port("e"),
]
ROOT = "SPDXRef-Package-demo-app"


def ids(*pairs: tuple[str, str]) -> set[tuple[str, str]]:
    return {(f"SPDXRef-Package-{a}", f"SPDXRef-Package-{b}") for a, b in pairs}


def test_tree_graph_lists_each_port_once_under_its_first_dependant():
    doc = build(PROJECT, DIAMOND)
    assert edges(doc) == {(ROOT, "SPDXRef-Package-a")} | ids(
        ("a", "b"), ("a", "c"), ("b", "d"), ("c", "e")
    )
    targets = [r["relatedSpdxElement"] for r in doc["relationships"][1:]]
    assert sorted(targets) == sorted(f"SPDXRef-Package-{n}" for n in "abcde")


def test_tree_is_the_default_graph():
    assert build_document(
        PROJECT, DIAMOND, created=CREATED, namespace_uuid=UUID, tool_version="x"
    ) == build_document(
        PROJECT, DIAMOND, created=CREATED, namespace_uuid=UUID, tool_version="x", graph="tree"
    )


def test_full_graph_keeps_every_edge():
    doc = build(PROJECT, DIAMOND, graph="full")
    assert edges(doc) == {(ROOT, "SPDXRef-Package-a")} | ids(
        ("a", "b"), ("a", "c"), ("b", "d"), ("c", "d"), ("c", "e"), ("d", "e")
    )


def test_flat_graph_puts_every_port_under_the_project():
    doc = build(PROJECT, DIAMOND, graph="flat")
    assert edges(doc) == {(ROOT, f"SPDXRef-Package-{n}") for n in "abcde"}


def test_unknown_graph_mode_is_rejected():
    with pytest.raises(ValueError, match="graph must be one of"):
        build(PROJECT, DIAMOND, graph="dense")


@pytest.mark.parametrize("graph", ["tree", "full", "flat"])
def test_comment_names_every_dependant_in_every_mode(graph):
    doc = build(PROJECT, DIAMOND, graph=graph)
    assert package(doc, "d")["comment"] == "vcpkg port; triplets: x64-linux; required by: b, c"
    assert package(doc, "e")["comment"] == "vcpkg port; triplets: x64-linux; required by: c, d"
    assert package(doc, "a")["comment"] == "vcpkg port; triplets: x64-linux; direct dependency"


def test_tree_graph_stays_linear_on_a_dense_graph():
    # Every port depends on all the later ones: 2**(n-1) paths, n ports.
    names = [f"p{i:02d}" for i in range(40)]
    ports = [
        make_port(name, direct=(i == 0), dependencies=tuple(names[i + 1 :]))
        for i, name in enumerate(names)
    ]
    assert len(edges(build(PROJECT, ports))) == len(ports)
    assert len(edges(build(PROJECT, ports, graph="full"))) == 1 + 40 * 39 // 2


def test_tree_graph_attaches_a_cycle_without_entry_to_the_project():
    ports = [
        make_port("a", direct=True),
        make_port("x", dependencies=("y",)),
        make_port("y", dependencies=("x",)),
    ]
    doc = build(PROJECT, ports)
    targets = [r["relatedSpdxElement"] for r in doc["relationships"][1:]]
    assert sorted(targets) == ["SPDXRef-Package-a", "SPDXRef-Package-x", "SPDXRef-Package-y"]
    assert (ROOT, "SPDXRef-Package-x") in edges(doc)


@pytest.mark.parametrize("graph", ["tree", "full", "flat"])
def test_every_graph_mode_validates(tmp_path, graph):
    path = tmp_path / "out.json"
    write_document(build(PROJECT, DIAMOND, graph=graph), path)
    assert validate_full_spdx_document(parse_file(str(path))) == []


def test_port_description_and_download_location():
    ports = [
        make_port(
            "a", direct=True, description="A library", download_location="git+https://x/a.git@v1"
        ),
        make_port("b", direct=True),
    ]
    doc = build(PROJECT, ports)
    assert package(doc, "a")["description"] == "A library"
    assert package(doc, "a")["downloadLocation"] == "git+https://x/a.git@v1"
    assert "description" not in package(doc, "b")
    assert package(doc, "b")["downloadLocation"] == "NOASSERTION"


@pytest.mark.parametrize("suffix", [".json", ".yaml"])
def test_sources_and_descriptions_validate(tmp_path, suffix):
    ports = [
        make_port(
            "a", direct=True, description="A", download_location="git+https://x.org/a.git@v1"
        ),
        make_port("b", direct=True, download_location="https://x.org/b-1.0.tar.xz"),
        make_port("c", direct=True, download_location="git+https://x.org/c.git"),
    ]
    path = tmp_path / f"out{suffix}"
    write_document(build(PROJECT, ports), path)
    assert validate_full_spdx_document(parse_file(str(path))) == []
