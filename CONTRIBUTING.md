# Contributing

Thanks for looking at licencpp. Bug reports and pull requests are welcome.

## Set up

You need Python 3.10 or later and [uv](https://docs.astral.sh/uv/). Do not install
anything with a global `pip`.

```bash
git clone https://github.com/cenit/licencpp
cd licencpp
uv sync
uv run licencpp --version
```

`uv sync` creates `.venv` with the runtime dependency (PyYAML) and the development
tools (`pytest`, `ruff`, `spdx-tools`, `pyinstaller`) from `uv.lock`. Commit changes
to `uv.lock` together with changes to `pyproject.toml`.

## Tests

```bash
uv run pytest
```

The tests need neither the network nor a real vcpkg. They use recorded fixtures and a
fake vcpkg. The one test that runs a real vcpkg is marked `integration` and is skipped
unless `VCPKG_ROOT` points at a bootstrapped vcpkg checkout:

```bash
VCPKG_ROOT=/path/to/vcpkg uv run pytest -m integration
```

On PowerShell: `$env:VCPKG_ROOT = 'C:\src\vcpkg'; uv run pytest -m integration`.
That vcpkg must support `depend-info --format=json`, and the test needs the ports
history to contain the baseline named in `tests/fixtures/manifest/vcpkg.json`.

## Style

```bash
uv run ruff check
uv run ruff format --check
```

Run `uv run ruff format` to fix formatting. The code has type hints, uses only the
standard library and PyYAML at runtime, and never runs a command through a shell:
subprocess calls take argument lists. Standard output stays empty unless a flag asks
for output; messages go to stderr. Everything, code and documentation, is in English.

## Fixtures

Fixtures in `tests/fixtures/` are recorded from real vcpkg runs, never written by hand.
When vcpkg's output changes, record it again. `tests/fixtures/README.md` says how each
fixture was made and with which vcpkg version: update it with the new recording
(command, date, version). A trimmed fixture says what was removed.

## Documentation

A change to an option, an exit code or a field of the document updates
[docs/cli.md](docs/cli.md) or [docs/output.md](docs/output.md) in the same pull
request, and [CHANGELOG.md](CHANGELOG.md) under `[Unreleased]`. Output quoted in the
docs comes from a real run.

## Releasing

1. Set `__version__` in `src/licencpp/__init__.py` (`pyproject.toml` reads it).
2. In `CHANGELOG.md`, rename `[Unreleased]` to the version with the date, add a new
   empty `[Unreleased]` above it, and update the links at the bottom.
3. Run the tests, `ruff check` and `ruff format --check`.
4. Merge to `master`, then tag the merge commit `v<version>` and push the tag.

The release workflow fails unless the tag is `v` plus `__version__` and `CHANGELOG.md`
has a section for that version. It then builds the sdist and wheel and the binaries
for Linux (x64 and arm64), macOS (arm64) and Windows (x64), tests each with
`--version`, and creates the GitHub release from the changelog section with the
archives (`licencpp-Linux.zip`, `licencpp-Linux-arm64.zip`, `licencpp-macOS.zip`,
`licencpp-Windows.zip`), the sdist, the wheel, a `SHA256SUMS` file and a build
provenance attestation. A version with a pre-release segment (`1.0.0rc1`) is marked
as a pre-release. Run the workflow by hand from the Actions tab for a dry run that
builds everything and publishes nothing. licencpp is not published on PyPI.
