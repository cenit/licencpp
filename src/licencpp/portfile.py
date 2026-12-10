"""Find where a vcpkg port takes its sources from, by reading its portfile.cmake.

The result is an SPDX ``downloadLocation``: ``git+<url>@<revision>`` for a Git
repository (``vcpkg_from_github``, ``vcpkg_from_gitlab``, ``vcpkg_from_git``,
``vcpkg_from_bitbucket``), or the URL of an archive (``vcpkg_download_distfile``).
The portfile is not run: only literal values, ``${VERSION}`` and simple
``set(NAME value)`` definitions are resolved. A value that needs anything else
is left out rather than guessed.
"""

from __future__ import annotations

import re

_VCS_CALLS = ("vcpkg_from_github", "vcpkg_from_gitlab", "vcpkg_from_bitbucket", "vcpkg_from_git")
_ARCHIVE_CALL = "vcpkg_download_distfile"
_CALL = re.compile(r"\b(" + "|".join((*_VCS_CALLS, _ARCHIVE_CALL)) + r")\s*\(", re.IGNORECASE)
_SET = re.compile(
    r"""\bset\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s+"?([^"\s()]+)"?\s*\)""", re.IGNORECASE
)
_VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([^\s()"]+)')
_BRACKET_COMMENT = re.compile(r"#\[(=*)\[.*?\]\1\]", re.DOTALL)
_KEYWORDS = {
    "OUT_SOURCE_PATH", "REPO", "REF", "SHA512", "HEAD_REF", "PATCHES", "GITHUB_HOST",
    "AUTHORIZATION_TOKEN", "FILE_DISAMBIGUATOR", "GITLAB_URL", "URL", "FETCH_REF",
    "URLS", "FILENAME", "SKIP_SHA512", "QUIET", "ALWAYS_REDOWNLOAD", "HEADERS", "LFS",
    "USE_TARBALL_API", "NO_REMOVE_ONE_LEVEL", "WORKING_DIRECTORY",
}  # fmt: skip


def _strip_comments(text: str) -> str:
    text = _BRACKET_COMMENT.sub("", text)
    lines = []
    for line in text.splitlines():
        quoted = False
        for i, char in enumerate(line):
            if char == '"' and (i == 0 or line[i - 1] != "\\"):
                quoted = not quoted
            elif char == "#" and not quoted:
                line = line[:i]
                break
        lines.append(line)
    return "\n".join(lines)


def _arguments(text: str, start: int) -> list[str]:
    """The tokens of the call whose opening parenthesis ends at ``start``."""
    depth, quoted, i = 1, False, start
    while i < len(text) and depth:
        char = text[i]
        if char == '"' and text[i - 1] != "\\":
            quoted = not quoted
        elif not quoted and char == "(":
            depth += 1
        elif not quoted and char == ")":
            depth -= 1
        i += 1
    body = text[start : i - 1]
    return [m.group(1) if m.group(1) is not None else m.group(2) for m in _TOKEN.finditer(body)]


def _values(tokens: list[str], keyword: str) -> list[str]:
    """The values that follow ``keyword`` up to the next keyword."""
    for i, token in enumerate(tokens):
        if token == keyword:
            values = []
            for value in tokens[i + 1 :]:
                if value in _KEYWORDS:
                    break
                values.append(value)
            return values
    return []


def _resolve(value: str | None, variables: dict[str, str]) -> str | None:
    if value is None:
        return None
    for _ in range(5):
        replaced = _VARIABLE.sub(lambda m: variables.get(m.group(1), m.group(0)), value)
        if replaced == value:
            break
        value = replaced
    return None if "${" in value or not value else value


def _first(tokens: list[str], keyword: str, variables: dict[str, str]) -> str | None:
    values = _values(tokens, keyword)
    return _resolve(values[0], variables) if values else None


def _git_location(url: str | None, ref: str | None) -> str | None:
    if not url or not re.match(r"^https?://", url):
        return None
    return f"git+{url}@{ref}" if ref else f"git+{url}"


def _vcs_location(call: str, tokens: list[str], variables: dict[str, str]) -> str | None:
    ref = _first(tokens, "REF", variables)
    if call == "vcpkg_from_git":
        return _git_location(_first(tokens, "URL", variables), ref)
    repo = _first(tokens, "REPO", variables)
    if not repo:
        return None
    if call == "vcpkg_from_github":
        host = _first(tokens, "GITHUB_HOST", variables) or "https://github.com"
    elif call == "vcpkg_from_gitlab":
        host = _first(tokens, "GITLAB_URL", variables)
    else:
        host = "https://bitbucket.org"
    if not host:
        return None
    return _git_location(f"{host.rstrip('/')}/{repo}.git", ref)


def _archive_location(tokens: list[str], variables: dict[str, str]) -> str | None:
    for value in _values(tokens, "URLS"):
        url = _resolve(value, variables)
        if url and re.match(r"^https?://", url):
            return url
    return None


def source_location(portfile: str, version: str | None) -> str | None:
    """The SPDX downloadLocation of the port's main source, or None when not known.

    ``version`` is the port's version without the port-version suffix: the value
    of ``${VERSION}`` in the portfile. The first Git source wins; an archive is
    used only when the portfile downloads no Git repository.
    """
    text = _strip_comments(portfile)
    # vcpkg sets VERSION before the portfile runs; a literal set(VERSION x) in
    # the portfile replaces it, as it does in CMake.
    variables = {"VERSION": version} if version else {}
    variables.update({name: value for name, value in _SET.findall(text) if "${" not in value})
    archive = None
    vcs: list[tuple[bool, str]] = []
    for match in _CALL.finditer(text):
        call = match.group(1).lower()
        tokens = _arguments(text, match.end())
        if call == _ARCHIVE_CALL:
            archive = archive or _archive_location(tokens, variables)
            continue
        location = _vcs_location(call, tokens, variables)
        if location:
            vcs.append((_values(tokens, "OUT_SOURCE_PATH")[:1] == ["SOURCE_PATH"], location))
    # The port's own source is the one extracted into SOURCE_PATH, the name
    # every vcpkg port builds from; other calls fetch helpers (CMake wrappers,
    # IDL files, tools). Without such a call, the first Git source.
    main = [location for is_main, location in vcs if is_main]
    if main or vcs:
        return (main or [location for _, location in vcs])[0]
    return archive


_REPOSITORY_HOMEPAGE = re.compile(
    r"^https://(github\.com|gitlab\.com|bitbucket\.org)/([^/\s?#]+)/([^/\s?#]+?)(\.git)?/?$"
)


def homepage_location(homepage: str | None) -> str | None:
    """``git+<url>`` when the homepage is itself a repository on a known host."""
    match = _REPOSITORY_HOMEPAGE.match(homepage or "")
    if not match:
        return None
    host, owner, repo = match.group(1), match.group(2), match.group(3)
    return f"git+https://{host}/{owner}/{repo}.git"
