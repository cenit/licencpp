import json
from pathlib import Path

import pytest

from licencpp.manifest import ManifestError, direct_dependency_names, load_project

FIXTURES = Path(__file__).parent / "fixtures"


def write(tmp_path: Path, data: dict, folder: str = "proj") -> Path:
    path = tmp_path / folder / "vcpkg.json"
    path.parent.mkdir()
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_fixture_manifest():
    project = load_project(FIXTURES / "manifest" / "vcpkg.json")
    assert project.name == "demo-app"
    assert project.version == "1.2.3"
    assert project.license == "MIT"
    assert project.homepage is None
    assert project.description is None


@pytest.mark.parametrize("key", ["version", "version-semver", "version-date", "version-string"])
def test_each_version_key(tmp_path, key):
    assert load_project(write(tmp_path, {"name": "x", key: "9"})).version == "9"


def test_version_precedence(tmp_path):
    data = {"name": "x", "version-string": "s", "version": "v"}
    assert load_project(write(tmp_path, data)).version == "v"


def test_port_version_suffix(tmp_path):
    data = {"name": "x", "version": "1.0", "port-version": 3}
    assert load_project(write(tmp_path, data)).version == "1.0#3"


def test_no_version(tmp_path):
    assert load_project(write(tmp_path, {"name": "x"})).version is None


def test_name_falls_back_to_parent_directory(tmp_path):
    assert load_project(write(tmp_path, {}, folder="my-folder")).name == "my-folder"


def test_list_description_joined(tmp_path):
    data = {"name": "x", "description": ["One.", "Two."], "homepage": "https://e.org"}
    project = load_project(write(tmp_path, data))
    assert project.description == "One. Two."
    assert project.homepage == "https://e.org"


def test_missing_file(tmp_path):
    with pytest.raises(ManifestError, match="cannot read"):
        load_project(tmp_path / "vcpkg.json")


def test_invalid_json(tmp_path):
    path = tmp_path / "vcpkg.json"
    path.write_text("{oops", encoding="utf-8")
    with pytest.raises(ManifestError, match="not valid JSON"):
        load_project(path)


def test_utf8_bom_is_accepted(tmp_path):
    path = tmp_path / "vcpkg.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps({"name": "x", "version": "1"}).encode("utf-8"))
    assert load_project(path).name == "x"


def test_non_utf8_manifest_is_a_manifest_error(tmp_path):
    path = tmp_path / "vcpkg.json"
    path.write_bytes('{"name": "caf\u00e9"}'.encode("utf-16"))
    with pytest.raises(ManifestError, match="UTF-8"):
        load_project(path)


FEATURED = {
    "name": "app",
    "dependencies": [
        "fmt",
        {"name": "curl", "features": ["ssl"]},
        {"name": "dbus", "platform": "linux"},
    ],
    "default-features": ["pdf", {"name": "gui", "platform": "windows"}],
    "features": {
        "pdf": {
            "description": "x",
            "dependencies": ["poppler", {"name": "app", "features": ["fonts"]}],
        },
        "fonts": {"description": "x", "dependencies": ["freetype"]},
        "gui": {"description": "x", "dependencies": ["qtbase"]},
        "cuda": {"description": "x", "dependencies": ["cudnn"]},
    },
}


def test_direct_names_from_dependencies_and_default_features(tmp_path):
    names = direct_dependency_names(write(tmp_path, FEATURED))
    assert names == {"fmt", "curl", "dbus", "poppler", "freetype", "qtbase"}


def test_direct_names_include_requested_features(tmp_path):
    names = direct_dependency_names(write(tmp_path, FEATURED), ["cuda", "unknown"])
    assert "cudnn" in names
    assert "app" not in names


def test_direct_names_of_a_plain_manifest(tmp_path):
    assert direct_dependency_names(write(tmp_path, {"name": "x"})) == frozenset()
    assert direct_dependency_names(FIXTURES / "manifest" / "vcpkg.json") == {
        "fmt",
        "ffmpeg",
        "protobuf",
        "curl",
    }


def test_direct_names_missing_manifest(tmp_path):
    with pytest.raises(ManifestError):
        direct_dependency_names(tmp_path / "nope" / "vcpkg.json")
