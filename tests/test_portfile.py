import pytest

from licencpp.portfile import homepage_location, source_location


def test_github_with_version_variable():
    portfile = """
vcpkg_from_github(
    OUT_SOURCE_PATH SOURCE_PATH
    REPO fmtlib/fmt
    REF "${VERSION}"
    SHA512 0
    HEAD_REF master
)
"""
    assert source_location(portfile, "11.0.2") == "git+https://github.com/fmtlib/fmt.git@11.0.2"


def test_github_literal_ref_with_trailing_comment():
    portfile = """vcpkg_from_github(
    OUT_SOURCE_PATH SOURCE_PATH
    REPO nothings/stb
    REF 2c980bb59875b0d32144a71867fbdebb2f77cd20 # committed on 2026-08-02
    SHA512 0
)"""
    assert source_location(portfile, "2026-08-02") == (
        "git+https://github.com/nothings/stb.git@2c980bb59875b0d32144a71867fbdebb2f77cd20"
    )


def test_prefix_around_the_version():
    portfile = 'vcpkg_from_github(OUT_SOURCE_PATH S REPO openssl/openssl REF "openssl-${VERSION}")'
    assert source_location(portfile, "3.6.5") == (
        "git+https://github.com/openssl/openssl.git@openssl-3.6.5"
    )


def test_gitlab_with_a_set_variable():
    portfile = """
set(ref 31e19f92f00c7003fa115047ce50978bc98c3a0d)
vcpkg_from_gitlab(
    GITLAB_URL https://code.videolan.org
    OUT_SOURCE_PATH SOURCE_PATH
    REPO videolan/x264
    REF "${ref}"
)
"""
    assert source_location(portfile, "0.164") == (
        "git+https://code.videolan.org/videolan/x264.git@31e19f92f00c7003fa115047ce50978bc98c3a0d"
    )


def test_git_and_bitbucket():
    assert source_location(
        "vcpkg_from_git(OUT_SOURCE_PATH S URL https://x.org/a.git REF v1)", "1"
    ) == ("git+https://x.org/a.git@v1")
    assert source_location("vcpkg_from_bitbucket(OUT_SOURCE_PATH S REPO o/r REF abc)", "1") == (
        "git+https://bitbucket.org/o/r.git@abc"
    )


def test_github_host_override():
    portfile = (
        "vcpkg_from_github(OUT_SOURCE_PATH S GITHUB_HOST https://ghe.example REPO o/r REF v2)"
    )
    assert source_location(portfile, "2") == "git+https://ghe.example/o/r.git@v2"


def test_archive_is_used_only_without_a_git_source():
    archive = """
vcpkg_download_distfile(ARCHIVE
    URLS
        "https://ftpmirror.gnu.org/gmp/gmp-${VERSION}.tar.xz"
        "https://ftp.gnu.org/gnu/gmp/gmp-${VERSION}.tar.xz"
    FILENAME "gmp-${VERSION}.tar.xz"
    SHA512 0
)
"""
    assert source_location(archive, "6.3.0") == "https://ftpmirror.gnu.org/gmp/gmp-6.3.0.tar.xz"
    patch_then_github = archive + "\nvcpkg_from_github(OUT_SOURCE_PATH S REPO o/r REF v1)\n"
    assert source_location(patch_then_github, "6.3.0") == "git+https://github.com/o/r.git@v1"


def test_unresolved_ref_keeps_the_repository_without_revision():
    portfile = 'vcpkg_from_github(OUT_SOURCE_PATH S REPO o/r REF "v${VERSION_UNDERSCORE}")'
    assert source_location(portfile, "1.2") == "git+https://github.com/o/r.git"


def test_unresolved_url_is_no_location():
    assert source_location("vcpkg_from_git(OUT_SOURCE_PATH S URL ${MY_URL} REF v1)", "1") is None
    assert (
        source_location('vcpkg_download_distfile(A URLS "${BASE}/a.zip" FILENAME a.zip)', "1")
        is None
    )


def test_commented_calls_are_ignored():
    portfile = """
# vcpkg_from_github(OUT_SOURCE_PATH S REPO wrong/one REF v0)
#[[ vcpkg_from_github(OUT_SOURCE_PATH S REPO wrong/two REF v0) ]]
vcpkg_from_github(OUT_SOURCE_PATH S REPO right/one REF v1)
"""
    assert source_location(portfile, "1") == "git+https://github.com/right/one.git@v1"


def test_no_source():
    assert source_location('file(INSTALL "${CMAKE_CURRENT_LIST_DIR}/x" DESTINATION y)', "1") is None


@pytest.mark.parametrize(
    ("homepage", "expected"),
    [
        ("https://github.com/fmtlib/fmt", "git+https://github.com/fmtlib/fmt.git"),
        ("https://github.com/fmtlib/fmt/", "git+https://github.com/fmtlib/fmt.git"),
        ("https://gitlab.com/g/p.git", "git+https://gitlab.com/g/p.git"),
        ("https://github.com/fmtlib", None),
        ("https://github.com/fmtlib/fmt/tree/main", None),
        ("https://fmt.dev", None),
        (None, None),
    ],
)
def test_homepage_location(homepage, expected):
    assert homepage_location(homepage) == expected


def test_a_literal_set_version_in_the_portfile_wins():
    portfile = """
set(VERSION ed2c21cbd6ef)
vcpkg_download_distfile(ARCHIVE
    URLS "http://lemon.example/hg/lemon/archive/${VERSION}.zip"
    FILENAME "lemon-${VERSION}.zip"
)
"""
    assert source_location(portfile, "2019-06-13") == (
        "http://lemon.example/hg/lemon/archive/ed2c21cbd6ef.zip"
    )


def test_the_call_extracted_into_source_path_is_the_port_source():
    portfile = """
vcpkg_from_github(OUT_SOURCE_PATH IDL_PATH REPO acme/idl REF v1)
vcpkg_from_github(OUT_SOURCE_PATH SOURCE_PATH REPO acme/client REF v2)
"""
    assert source_location(portfile, "2") == "git+https://github.com/acme/client.git@v2"
