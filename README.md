# licencpp

licencpp turns the `vcpkg.json` of a C++ project into an
[SPDX 2.3](https://spdx.github.io/spdx-spec/v2.3/) document that the
[OSS Review Toolkit (ORT)](https://oss-review-toolkit.org/) can read.

## The problem

ORT has no analyzer for vcpkg. It does have one for SPDX documents: the analyzer
reads files named `*.spdx.yml`, `*.spdx.yaml` or `*.spdx.json` and treats each one
as a project with its packages and their dependency relationships. licencpp writes
such a file, so that ORT can audit the licences of a vcpkg-managed project.

licencpp does not guess what the manifest means. It runs
`vcpkg depend-info --format=json`, which resolves the baseline, version overrides,
registries, overlay ports, features and triplets, and it reports what vcpkg
reports: the resolved version of each port, its declared licence, the features
enabled and what each port is required by. Ports that vcpkg only needs at build
time (host tools) are marked as such.

## Quick start

Both modes write `project_spdx_document.spdx.yaml` in the current directory, which is
the name and place ORT looks in when you analyze that directory.

Before the build, from the manifest (runs vcpkg, needs no installed packages):

```bash
cd /path/to/project            # the folder that holds vcpkg.json
export VCPKG_ROOT=/path/to/vcpkg
licencpp
ort analyze -i . -o . -f JSON
```

After the build, from the installed tree (does not run vcpkg, reads what was built):

```bash
licencpp --from-installed /path/to/build/vcpkg_installed --triplet x64-linux
ort analyze -i . -o . -f JSON
```

The first mode describes what vcpkg would install for the manifest. The second one
describes what was actually installed, with the licence vcpkg concluded for the
enabled features. Use `--strict` to make either mode fail when a port has no
licence. All options are in [docs/cli.md](docs/cli.md).

## Requirements

- Python 3.10 or later.
- For the manifest mode, vcpkg-tool 2026-10-29 or later: that release added
  `depend-info --format=json`, and nothing older has it. A checkout of the vcpkg
  repository carries that tool version from 2026-10-31; run its bootstrap script again
  after updating. licencpp looks for the executable in `--vcpkg-executable`, then in
  `$VCPKG_ROOT`, then on `PATH`. If your vcpkg is too old, licencpp says so and
  suggests updating it.
- For `--from-installed`, only a vcpkg installed tree. No vcpkg executable is needed.
- ORT, to analyze the document. See its
  [installation guide](https://oss-review-toolkit.org/ort/docs/getting-started/installation).

## Install

licencpp is not published on PyPI yet. Two ways to get it:

- From source, with [uv](https://docs.astral.sh/uv/):

  ```bash
  git clone https://github.com/cenit/licencpp
  cd licencpp
  uv sync
  uv run licencpp --help
  ```

  `python -m licencpp` works as well.
- As a portable binary (Linux x64 and arm64, macOS, Windows) from the
  [GitHub Releases](https://github.com/cenit/licencpp/releases) page, each with a
  `SHA256SUMS` file and a build provenance attestation
  (`gh attestation verify <asset> --repo cenit/licencpp`).

## What it does not do

- It does not apply a licence policy. Deciding which licences are acceptable is ORT's
  job (evaluator, rules) and your pipeline's.
- It does not scan source code. The licences are the ones the ports declare.
- It does not report vulnerabilities.
- It does not download sources. `downloadLocation` says where each port's sources
  come from, read from the port's recipe; licencpp does not fetch them.

## Documentation

- [docs/cli.md](docs/cli.md): every option, exit codes, examples.
- [docs/output.md](docs/output.md): what the SPDX document contains and where each
  value comes from.
- [CHANGELOG.md](CHANGELOG.md): what changed, including what a 0.2.6 user must know.
- [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

MIT, see [LICENSE.md](LICENSE.md).
