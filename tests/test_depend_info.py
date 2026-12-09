import json
from pathlib import Path

import pytest

from licencpp.depend_info import DependInfoError, parse_depend_info

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return {p.name: p for p in parse_depend_info((FIXTURES / name).read_text(encoding="utf-8"))}


def entry(name: str, triplet: str = "x64-linux", **kw) -> dict:
    base = {
        "name": name,
        "triplet": triplet,
        "version": "1.0",
        "port-version": 0,
        "features": [],
        "depth": 0,
        "host-only": False,
        "dependencies": [],
    }
    return {f"{name}:{triplet}": {**base, **kw}}


def parse(*entries: dict):
    merged: dict = {}
    for e in entries:
        merged.update(e)
    return parse_depend_info(json.dumps(merged))


def test_native_fixture_is_sorted():
    names = [p.name for p in parse_depend_info((FIXTURES / "depend_info_native.json").read_text())]
    assert names == sorted(names)


def test_native_versions_come_from_the_baseline_not_head():
    ports = load("depend_info_native.json")
    assert ports["fmt"].version == "11.0.2#1"
    assert ports["zlib"].version == "1.2.13"


def test_native_features_and_license():
    ports = load("depend_info_native.json")
    assert ports["ffmpeg"].features == ("gpl", "x264")
    assert ports["ffmpeg"].license is None
    assert "null" in ports["ffmpeg"].license_note
    assert ports["curl"].license == "BSD-3-Clause AND ISC AND curl"
    assert ports["curl"].license_note is None


def test_native_host_only_and_direct():
    ports = load("depend_info_native.json")
    assert ports["protobuf"].host_only and ports["protobuf"].direct
    assert not ports["fmt"].host_only
    assert not ports["zlib"].direct


def test_native_dependencies():
    ports = load("depend_info_native.json")
    assert "zlib" in ports["curl"].dependencies
    assert ports["curl"].dependencies == tuple(sorted(ports["curl"].dependencies))
    assert ports["curl"].triplets == ("x64-windows",)


def test_cross_fixture_keeps_host_and_target_triplets():
    ports = load("depend_info_cross.json")
    assert ports["fmt"].triplets == ("x64-linux",)
    assert not ports["fmt"].host_only
    assert ports["protobuf"].triplets == ("x64-windows",)
    assert ports["protobuf"].host_only
    # In this fixture no port is built for both triplets: the merge is covered below.


def test_same_port_for_two_triplets_merges():
    ports = parse(
        entry(
            "zlib",
            "x64-windows",
            **{
                "host-only": True,
                "version": "1.0",
                "features": ["a"],
                "depth": 3,
                "dependencies": [{"name": "tool", "triplet": "x64-windows", "host": True}],
            },
        ),
        entry(
            "zlib",
            "x64-linux",
            version="2.0",
            features=["b", "core"],
            depth=0,
            license="Zlib",
            homepage="https://zlib.net",
            dependencies=[
                {"name": "zlib", "triplet": "x64-linux", "host": False},
                {"name": "other", "triplet": "x64-linux", "host": False},
            ],
        ),
    )
    assert len(ports) == 1
    port = ports[0]
    assert port.triplets == ("x64-linux", "x64-windows")
    assert port.host_only is False
    assert port.direct is True
    assert port.features == ("a", "b")
    assert port.version == "2.0"
    assert port.license == "Zlib"
    assert port.homepage == "https://zlib.net"
    assert port.dependencies == ("other", "tool")


def test_all_host_only_entries_stay_host_only():
    ports = parse(
        entry("tool", "x64-windows", **{"host-only": True}),
        entry("tool", "arm64-windows", **{"host-only": True}),
    )
    assert ports[0].host_only is True


def test_absent_license_note():
    port = parse(entry("a"))[0]
    assert port.license is None
    assert port.license_note == "the port declares no license"


def test_null_license_note():
    port = parse(entry("a", license="LicenseRef-vcpkg-null"))[0]
    assert port.license is None
    assert port.license_note == (
        'the port declares "license": null (not expressible as an SPDX expression; '
        "see the port's copyright file)"
    )


def test_port_version_suffix():
    assert parse(entry("a", **{"port-version": 2}))[0].version == "1.0#2"
    assert parse(entry("a", **{"port-version": 0}))[0].version == "1.0"


def test_core_feature_removed():
    assert parse(entry("a", features=["core", "x"]))[0].features == ("x",)


def test_invalid_json():
    with pytest.raises(DependInfoError, match="not valid JSON"):
        parse_depend_info("{nope")


def test_top_level_not_object():
    with pytest.raises(DependInfoError, match="JSON object"):
        parse_depend_info("[]")


def test_entry_without_name():
    with pytest.raises(DependInfoError, match="no 'name'"):
        parse_depend_info('{"a:x64": {"version": "1"}}')


def test_error_is_value_error():
    assert issubclass(DependInfoError, ValueError)
