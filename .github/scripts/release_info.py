"""Check a release tag against the package version and extract its changelog section.

Usage: release_info.py TAG NOTES_FILE

TAG is the pushed tag. An empty TAG means a dry run (manual workflow run): the tag is
derived from the version, and a missing changelog section is only a warning.
Prints `version=` and `prerelease=` lines for $GITHUB_OUTPUT on stdout.
Exit codes: 0 ok, 1 tag or changelog check failed.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def package_version() -> str:
    text = (ROOT / "src" / "licencpp" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*"([^"]+)"\s*$', text, re.MULTILINE)
    if not match:
        raise SystemExit("error: __version__ not found in src/licencpp/__init__.py")
    return match.group(1)


def changelog_section(version: str) -> str | None:
    lines = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()
    heading = re.compile(r"^## \[" + re.escape(version) + r"\]")
    start = next((i for i, line in enumerate(lines) if heading.match(line)), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## [")), len(lines))
    body = [line for line in lines[start + 1 : end]]
    # The link definitions at the bottom of the file belong to no section.
    while body and (not body[-1].strip() or re.match(r"^\[[^\]]+\]: ", body[-1])):
        body.pop()
    text = "\n".join(body).strip()
    return text or None


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 1
    tag, notes_path = argv[1], Path(argv[2])
    version = package_version()
    dry_run = tag == ""
    if dry_run:
        tag = f"v{version}"
    elif tag != f"v{version}":
        print(
            f"error: tag {tag!r} does not match v{version} (src/licencpp/__init__.py)",
            file=sys.stderr,
        )
        return 1

    notes = changelog_section(version)
    if notes is None:
        message = f"CHANGELOG.md has no non-empty section '## [{version}]'"
        if not dry_run:
            print(f"error: {message}", file=sys.stderr)
            return 1
        print(f"warning: {message} (dry run, continuing)", file=sys.stderr)
        notes = f"Dry run: no changelog section for {version}."
    notes_path.write_text(notes + "\n", encoding="utf-8")

    prerelease = re.fullmatch(r"\d+(\.\d+)*", version) is None
    print(f"version={version}")
    print(f"prerelease={'true' if prerelease else 'false'}")
    print(f"tag={tag}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
