# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-11

The first stable release of the rewrite: the code of 1.0.0rc3, unchanged. From this
release the command line, the exit codes, the default output file and the document
fields listed in [docs/output.md](docs/output.md#stability) follow semantic
versioning. A 0.2.6 user reads the "Changed" section of 1.0.0rc1 first.

In short, since 0.2.6: versions, licences and dependencies are the ones vcpkg
resolves (`vcpkg depend-info --format=json`, vcpkg-tool 2026-10-29 or later); every
port carries its features, its dependants, its description and its upstream source;
the relationships are a spanning tree ORT analyses in seconds; `--strict` and the
summary name the ports without a licence; `--from-installed` describes an installed
tree; the document is valid SPDX 2.3.

## [1.0.0rc3] - 2026-12-11

Two gaps of the ORT report found on the first real project.

### Added

- Ports carry a `description` and a `downloadLocation` again, now from the port's
  recipe at the version vcpkg resolved, not from the ports checkout: the
  `description` of its `vcpkg.json`, and the upstream source of its `portfile.cmake`
  (`git+https://github.com/fmtlib/fmt.git@11.0.2`, or an archive URL). In the
  installed mode both come from vcpkg's own `vcpkg.spdx.json`. See
  [Sources and descriptions](docs/output.md#sources-and-descriptions).
- The summary counts the ports with no known source location and with no description;
  `--verbose` shows each port's source. A warning says when Git cannot read the vcpkg
  checkout or vcpkg's registry cache, which leaves those fields out.

### Fixed

- ORT gave every port the VCS of the analysed repository. It reads a package's VCS
  from the Git working tree that holds its `packageFileName` before it looks at
  `downloadLocation`, and `vcpkg-ports/<name>` is inside the repository. Ports now say
  `/.licencpp/vcpkg-ports/<name>`, which is in no working tree, so ORT takes their
  real repository and revision from `downloadLocation`.

## [1.0.0rc2] - 2026-12-10

Two defects of 1.0.0rc1 found on the first real project, a C++ application with 173
ports.

### Added

- `--graph {tree,full,flat}`, default `tree`. Each package's comment gains
  `direct dependency` and `required by: <ports>`, the complete list of its dependants
  in every mode.

### Changed

- **The default relationships are a spanning tree, not every edge.** Each port
  appears once, under the first port that needs it. 1.0.0rc1 wrote every edge, and
  ORT's SPDX-document analyzer, which walks every path of the graph, did not finish
  in two hours on that project (2.1 million paths for 1224 edges). `--graph full`
  writes every edge as before.

### Fixed

- A direct dependency that another port also needs was not marked as direct: vcpkg
  reports the longest path to a port as its depth, so only a direct dependency that
  nothing else needs has depth 0. The manifest's own dependency list (with its
  default features and `--project-features`) is now the source, in both modes.

## [1.0.0rc1] - 2026-12-09

This is the 1.0.0rc1 rewrite. If you use 0.2.6, read "Changed" first.

### Added

- `--from-installed DIR` with `--triplet`: build the document from a vcpkg installed
  tree (what was built) without running vcpkg. Versions and homepages come from each
  port's `vcpkg.spdx.json`, the licence vcpkg concluded for the enabled features from
  its binary package, features and dependencies from `vcpkg/status`.
- `--strict`: exit with status 2 when a port in the document has no licence.
- `--triplet`, `--host-triplet`, `--overlay-ports` (repeatable), `--output`,
  `--exclude-host` and `--version`.
- Features and triplets of each port, and a host-only mark for build-time tools, in the
  `comment` of its package. Ports that appear for several triplets are merged.
- `licenseComments` on a port whose licence is missing or `null`.
- JSON output when `--output` ends in `.json`.
- `--vcpkg-executable` falls back to `$VCPKG_ROOT`, then to `vcpkg` on `PATH`.
- Clear errors, with exit code 1, for a missing or invalid manifest, a vcpkg that is
  not found or fails, and a vcpkg too old for `depend-info --format=json`.
- `--option-name` spellings of every option. The `--option_name` ones keep working.
- A `licencpp` console script and `python -m licencpp`; a `pyproject.toml` package
  built with hatchling, managed with uv.
- `packageFileName` on every package: `.` on the project, `vcpkg-ports/<port>` on a
  port, so that ORT recognises the project package.
- `hasExtractedLicensingInfos`, with one entry per `LicenseRef-*` id that a licence
  expression uses (for example `LicenseRef-Public-Domain`), so the document stays valid
  SPDX.
- A warning, and `--strict` exit status 2, for a port that `vcpkg/status` lists as
  installed but whose share folder has no `vcpkg.spdx.json` (installed mode).
- Tests, including a validation of the output with `spdx-tools`.
- `README.md`, `docs/cli.md`, `docs/output.md`, `CONTRIBUTING.md`, `SECURITY.md`.

### Changed

- **Breaking:** the manifest mode needs vcpkg-tool 2026-10-29 or later, the first
  release with `depend-info --format=json` (it reached the vcpkg repository on
  2026-10-31). 0.2.6 worked with older tools. `--from-installed` needs no vcpkg
  executable.
- Versions are the resolved ones. 0.2.6 read the version and licence from the
  checkout of the ports at its current HEAD, which is wrong when the manifest pins a
  baseline or an override. Now they come from `vcpkg depend-info --format=json`.
- The document is SPDX 2.3 (it was 2.2), is valid for `spdx-tools`, and its creator
  is `Tool: licencpp-<version>` only.
- `downloadLocation` is `NOASSERTION`. It used to hold the homepage, which is not a
  download location.
- Missing values are left out instead of written as `NOASSERTION` (`versionInfo`,
  `homepage`, `description`). Ports no longer carry a `description`.
- The dependency relationships are the real edges between ports, as vcpkg reports
  them. 0.2.6 linked the project to every port and had no edges between ports.
- Host tools are marked as host-only. Use `--exclude-host` to leave them out.
- Features are passed to vcpkg as `--x-feature` arguments, and vcpkg runs without a
  shell and with a temporary install root, so a path with spaces needs no quoting and
  nothing is left in the project.
- The DGML file is written only when `--dependencies-dgml` is given. It used to be
  written always, to `dependencies.dgml`.
- The banner and every message go to stderr. Standard output is empty.
- Usage errors exit with 1, not 2. Status 2 means `--strict` only.
- Python 3.10 or later is required (it was 3.6). The only runtime dependency is PyYAML.
- The old `licencpp.py` script is replaced by the `licencpp` package in `src/`.

### Removed

- `--vcpkg-ports-dir` and `--vcpkg-additional-registry` are deprecated. They are still
  accepted, are ignored, and print a notice on stderr. vcpkg resolves registries itself.
- The `Organization` and `Person` creators of the document.

### Fixed

- Malformed SPDX output from 0.2.6.
- `licenseDeclared` of a port with `"license": null` is `NOASSERTION` with a comment
  instead of an invalid reference.
- Shell quoting problems, by never using a shell.
- A vcpkg path taken from a relative `VCPKG_ROOT` is made absolute, because vcpkg runs
  in the manifest's directory.
- A `vcpkg.json` (or `vcpkg.spdx.json`) saved with a UTF-8 byte order mark is read; a
  manifest that is not UTF-8 is an error with exit code 1, not a traceback.
- The document namespace percent-encodes the project name.

## [0.2.6] - 2026-04-11

### Added

- Compatibility with vcpkg-tool 2026-04-08.
- Handling of all version formats vcpkg supports.

## [0.2.5] - 2024-06-14

### Changed

- Better handling of lists in `description` and of `version-date`.
- A custom registry is preferred when one is defined.

## [0.2.4] - 2024-06-12

### Added

- `--mermaid` and `--dependencies_md`: a dependency plot in Mermaid.

## [0.2.3] - 2024-06-11

### Added

- `--verbose`.
- Handling of additional registries.

## [0.2.2] - 2024-06-07

### Added

- Support for vcpkg features (`--project_features`).
- Release binaries for Linux, macOS and Windows, built by the CI on every tag.

## [0.2.1] - 2024-02-22

### Fixed

- A vcpkg installed in a path with spaces.

## [0.2.0] - 2024-02-15

### Changed

- The paths to `vcpkg.json`, the ports and vcpkg itself are given on the command line.

[1.0.0]: https://github.com/cenit/licencpp/compare/v1.0.0rc3...v1.0.0
[1.0.0rc3]: https://github.com/cenit/licencpp/compare/v1.0.0rc2...v1.0.0rc3
[1.0.0rc2]: https://github.com/cenit/licencpp/compare/v1.0.0rc1...v1.0.0rc2
[1.0.0rc1]: https://github.com/cenit/licencpp/compare/v0.2.6...v1.0.0rc1
[0.2.6]: https://github.com/cenit/licencpp/compare/v0.2.5...v0.2.6
[0.2.5]: https://github.com/cenit/licencpp/compare/v0.2.4...v0.2.5
[0.2.4]: https://github.com/cenit/licencpp/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/cenit/licencpp/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/cenit/licencpp/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/cenit/licencpp/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/cenit/licencpp/releases/tag/v0.2.0
