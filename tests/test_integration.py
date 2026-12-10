import os
import shutil
from pathlib import Path

import pytest
from spdx_tools.spdx.parser.parse_anything import parse_file
from spdx_tools.spdx.validation.document_validator import validate_full_spdx_document

from licencpp.cli import main

FIXTURES = Path(__file__).parent / "fixtures"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.environ.get("VCPKG_ROOT"), reason="VCPKG_ROOT does not point at a bootstrapped vcpkg"
    ),
]


def test_real_vcpkg_run(tmp_path: Path, capsys):
    project = tmp_path / "project"
    project.mkdir()
    shutil.copy(FIXTURES / "manifest" / "vcpkg.json", project / "vcpkg.json")
    out = project / "out.spdx.yaml"

    rc = main(["--project-vcpkg-json", str(project / "vcpkg.json"), "--output", str(out)])

    assert rc == 0
    assert capsys.readouterr().out == ""
    doc = parse_file(str(out))
    assert validate_full_spdx_document(doc) == []
    versions = {p.name: p.version for p in doc.packages}
    assert versions["fmt"] == "11.0.2#1"
    assert versions["zlib"] == "1.2.13"
    fmt = next(p for p in doc.packages if p.name == "fmt")
    # the recipe of the baseline's fmt, not the checkout's
    assert str(fmt.download_location) == "git+https://github.com/fmtlib/fmt.git@11.0.2"
    assert "formatting library" in fmt.description
    assert sorted(p.name for p in project.iterdir()) == ["out.spdx.yaml", "vcpkg.json"]
