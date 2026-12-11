# Command line

```text
licencpp [options]
```

licencpp has two modes. Without `--from-installed` it runs
`vcpkg depend-info --format=json` for the manifest (the manifest mode). With
`--from-installed DIR` it reads a vcpkg installed tree and does not run vcpkg (the
installed mode). Both write one SPDX document. See [output.md](output.md) for its
contents.

Every option with more than one word has a `--kebab-case` spelling and the old
`--snake_case` one from 0.2.x (`--project-vcpkg-json` and `--project_vcpkg_json`).
Both do the same. Examples below use the first.

## Options

| Option | Default | Meaning |
|---|---|---|
| `--project-vcpkg-json PATH` | `vcpkg.json` | The project's manifest. In the manifest mode vcpkg runs in its directory. In the installed mode it is read for the project's name, version, licence, homepage and description. |
| `--vcpkg-executable PATH` | `$VCPKG_ROOT/vcpkg` (`vcpkg.exe` on Windows), else `vcpkg` on `PATH` | The vcpkg executable. A path with a directory part, whether given here or built from `$VCPKG_ROOT`, is made absolute, because vcpkg runs in the manifest's directory. |
| `--from-installed DIR` | none | Build the document from this vcpkg installed tree instead of running vcpkg. Requires `--triplet`. |
| `--triplet T` | vcpkg's default | Target triplet. Required with `--from-installed`, where it picks `DIR/T`. |
| `--host-triplet T` | vcpkg's default | Host triplet. Manifest mode only. |
| `--project-features A;B` | none | Project features to enable, separated by `;` or `,`. Manifest mode only. |
| `--overlay-ports PATH` | none | An overlay ports directory. Repeat the option for several. A relative path is made absolute. Manifest mode only. |
| `--output PATH` | `project_spdx_document.spdx.yaml` | The SPDX document to write. A path ending in `.json` gives JSON, anything else gives YAML. Relative to the current directory. |
| `--graph {tree,full,flat}` | `tree` | Which `DEPENDS_ON` relationships to write. `tree`: each port once, under the first port that needs it. `full`: every edge vcpkg reports; ORT expands the graph as a tree and can take hours on a dense one. `flat`: every port under the project. Each package's comment lists all its dependants in every mode. See [Relationships](output.md#relationships). |
| `--exclude-host` | off | Leave host-only ports (build-time tools) out of the document. Manifest mode only. |
| `--strict` | off | Exit with status 2 when any port in the document has no licence, or, in the installed mode, when a port that `vcpkg/status` lists as installed has no `vcpkg.spdx.json`. The document is still written. |
| `--mermaid` | off | Also write the dependency graph as Mermaid, to `--dependencies-md`. Manifest mode only. |
| `--dependencies-md PATH` | `dependencies.md` | Where `--mermaid` writes. |
| `--dependencies-dgml PATH` | none | Also write the dependency graph as DGML to this path. No DGML file is written unless this is given. Manifest mode only. |
| `--verbose` | off | Print one line per port on stderr. |
| `--version` | | Print `licencpp <version>` and exit. |
| `-h`, `--help` | | Print the help and exit. |

Features are stripped of spaces, so `--project-features "a; b"` is the same as
`--project-features a;b`.

`--dependencies-md` has no effect on its own: it only names the file `--mermaid`
writes.

### Deprecated options

| Option | Notice |
|---|---|
| `--vcpkg-ports-dir PATH` | Accepted and ignored. |
| `--vcpkg-additional-registry PATH` | Accepted and ignored. |

vcpkg resolves registries and baselines itself, from `vcpkg-configuration.json`
and the manifest. Use `--overlay-ports` for overlays. When one of the two options is
given, licencpp prints a one-line notice on stderr and carries on.

### Options that need the manifest mode

With `--from-installed`, these options are an error, because vcpkg does not run:
`--exclude-host`, `--project-features`, `--overlay-ports`, `--host-triplet`,
`--mermaid` and `--dependencies-dgml`. `--from-installed` without `--triplet` is an
error too. `--vcpkg-executable` and `--dependencies-md` are accepted and have no
effect.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success. |
| 1 | A usage error (unknown option, `--from-installed` without `--triplet`, an option that cannot be combined with it), or an I/O, manifest, installed-tree or vcpkg failure. |
| 2 | `--strict` and at least one port in the document has no licence, or (installed mode) at least one installed port is missing from the document because it has no `vcpkg.spdx.json`. |

Usage errors exit with 1, not with the usual 2 of Python's argument parser, so that 2
means one thing only.

## Standard output and standard error

licencpp writes nothing to stdout, except that `--help` and `--version` print there,
as usual. The document goes to the file `--output` names. Everything else goes to
stderr:

- the banner, `licencpp <version>`;
- the notice for a deprecated option;
- with `--verbose`, one line per port: name, version, licence and source location;
- a summary: ports in the document, how many of them are host-only, how many have no
  licence, how many have no known source location and how many no description (each
  when there are some), and where the document was written;
- a warning when Git cannot read the vcpkg checkout or vcpkg's registry cache
  (`safe.directory`, no Git installed): the ports read from there then have no
  description and no source location;
- one line per port with no licence, with the reason;
- with `--strict` and such ports, a final line saying so;
- in the installed mode, one warning per port that `vcpkg/status` lists as installed
  but that has no `vcpkg.spdx.json`, naming it; the summary then adds
  `N with no vcpkg.spdx.json`, and with `--strict` a final line names them;
- errors, as `licencpp: error: ...`.

"host-only" in the summary counts the host-only ports vcpkg reported, also those
`--exclude-host` removed from the document.

## How vcpkg is run

In the manifest mode licencpp runs, in the manifest's directory and without a shell:

```text
vcpkg depend-info --format=json --x-install-root=<temporary directory>
      [--triplet=T] [--host-triplet=T] [--x-feature=F ...] [--overlay-ports=P ...]
```

The install root is a temporary directory that is removed afterwards, so nothing is
left in your project. `--mermaid` and `--dependencies-dgml` run vcpkg once more with
`--format=mermaid` or `--format=dgml` and write its output unchanged.

## Examples

Examples whose output is shown were run with a vcpkg checkout in `VCPKG_ROOT`. The
output is trimmed.

### Native build

From the folder that holds `vcpkg.json`:

```bash
licencpp --verbose
```

```text
licencpp 1.0.0rc3
  abseil 20250127.1#1: Apache-2.0; source git+https://github.com/abseil/abseil-cpp.git@20250127.1
  curl 8.14.0: BSD-3-Clause AND ISC AND curl; source git+https://github.com/curl/curl.git
  ffmpeg 7.1.1#2: no license; source git+https://github.com/ffmpeg/ffmpeg.git@n7.1.1
  fmt 11.0.2#1: MIT; source git+https://github.com/fmtlib/fmt.git@11.0.2
  ...
  vcpkg-cmake 2024-04-23: MIT; source unknown
  ...
  zlib 1.2.13: Zlib; source git+https://github.com/madler/zlib.git@v1.2.13
15 ports in the document, 10 host-only, 3 with no license, 4 with no known source location, 5 with no description; written to project_spdx_document.spdx.yaml
  ffmpeg 7.1.1#2: the port declares "license": null (not expressible as an SPDX expression; see the port's copyright file)
  pkgconf 2.4.3#1: the port declares "license": null (not expressible as an SPDX expression; see the port's copyright file)
  vcpkg-make 2025-04-25: the port declares "license": null (not expressible as an SPDX expression; see the port's copyright file)
```

Version numbers come from the manifest's baseline and overrides: `#1` is a port
version.

### Cross-triplet

Describe a Linux target from a Windows host, as JSON, without the host tools:

```bash
licencpp --triplet x64-linux --host-triplet x64-windows --exclude-host --output sbom.spdx.json
```

A port that vcpkg resolves for both triplets appears once, with both triplets
recorded, see [output.md](output.md#ports-that-appear-for-several-triplets).

### Strict

Fail the pipeline when a port has no licence, the document still being written:

```bash
licencpp --triplet x64-linux --exclude-host --strict
echo $?
```

```text
licencpp 1.0.0rc3
6 ports in the document, 10 host-only, 1 with no license; written to project_spdx_document.spdx.yaml
  ffmpeg 7.1.1#2: the port declares "license": null (not expressible as an SPDX expression; see the port's copyright file)
licencpp: --strict: 1 port(s) have no license
2
```

### From an installed tree

After the build, describe what was installed. The tree is the directory that holds
`<triplet>/share` and `vcpkg/status`:

```bash
licencpp --from-installed /path/to/build/vcpkg_installed --triplet x64-windows --verbose
```

```text
licencpp 1.0.0rc3
  benchmark 1.9.4: Apache-2.0; source git+https://github.com/google/benchmark@v1.9.4
  gtest 1.17.0#1: BSD-3-Clause; source git+https://github.com/google/googletest@v1.17.0
  libwebp 1.6.0#2: BSD-3-Clause; source git+https://github.com/webmproject/libwebp@v1.6.0
  vcpkg-cmake 2024-04-23: MIT; source unknown
  vcpkg-cmake-config 2024-05-23: MIT; source unknown
5 ports in the document, 0 host-only, 0 with no license, 2 with no known source location, 2 with no description; written to project_spdx_document.spdx.yaml
```

In the installed mode vcpkg's own
`vcpkg.spdx.json` of each port supplies the version, homepage and licence, and the
`status` file the features and dependencies. See
[output.md](output.md#the-installed-mode).

### Usage error

```bash
licencpp --from-installed /path/to/build/vcpkg_installed
```

```text
licencpp: error: --from-installed requires --triplet
```

The usage line precedes the message on stderr, and the exit code is 1.

### Features and overlays

```bash
licencpp --project-features "gui;tests" --overlay-ports ./overlay-a --overlay-ports ./overlay-b
```

## Finding vcpkg

The executable is the first of:

1. `--vcpkg-executable`;
2. `vcpkg.exe` or `vcpkg` in `$VCPKG_ROOT`;
3. `vcpkg` on `PATH`.

If none is found, licencpp exits with 1 and says so. The manifest mode needs
vcpkg-tool 2026-10-29 or later, the first release with `--format=json`. If vcpkg is
older, licencpp exits with 1 and tells you to update it (`git pull` in the vcpkg
checkout, then run its bootstrap script again), and that `--from-installed` needs no
vcpkg executable.
