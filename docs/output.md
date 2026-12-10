# The SPDX document

This is the output contract of licencpp: the fields it writes, where each value comes
from, and what you can rely on. The document follows SPDX 2.3 and is written as YAML,
or as JSON when the output path ends in `.json`. The excerpts below are from a real
run on a small demo manifest (trimmed).

## Stability

From 1.0.0, these follow [semantic versioning](https://semver.org/): the option names
([cli.md](cli.md)), the exit codes, the default output file name
(`project_spdx_document.spdx.yaml`) and the fields listed in this document. A change
to any of them that breaks a consumer is a major version. Adding a field is a minor
version. Values that vary from run to run (the creation time, the document namespace)
are not part of the promise.

## Document fields

| Field | Value |
|---|---|
| `spdxVersion` | `SPDX-2.3` |
| `dataLicense` | `CC0-1.0` |
| `SPDXID` | `SPDXRef-DOCUMENT` |
| `name` | The project's name. |
| `documentNamespace` | `https://spdx.org/spdxdocs/<name>-<uuid>`, a new random UUID on every run. The name is percent-encoded, so a name with a space or a `/` still gives a valid URI. |
| `creationInfo.created` | The time of the run, in UTC, to the second. |
| `creationInfo.creators` | One entry: `Tool: licencpp-<version>`. No person or organisation. |
| `packages` | The project first, then the ports in alphabetical order. |
| `relationships` | See [Relationships](#relationships). |
| `hasExtractedLicensingInfos` | One entry per `LicenseRef-*` id that a licence expression uses, see [Licences](#licences). Not written when none is used. |

The project's name is the `name` of its `vcpkg.json`, or the name of the manifest's
directory when the manifest has none.

Two runs on the same input give documents that differ in the creation time and the
namespace only.

## Package fields

The project and every port are packages with these fields. `downloadLocation`,
`licenseConcluded` and `copyrightText` are always `NOASSERTION`: licencpp does not know
where the source came from, does not conclude a licence, and does not read copyright
notices. `filesAnalyzed` is always `false`.

| Field | Project | Port |
|---|---|---|
| `SPDXID` | `SPDXRef-Package-<name>` | `SPDXRef-Package-<name>` |
| `name` | as above | The port's name. |
| `versionInfo` | From the manifest: the first of `version`, `version-semver`, `version-date`, `version-string`, with `#<port-version>` appended when `port-version` is above 0. Left out when the manifest has none. | The version vcpkg resolved (see below). Left out when unknown. |
| `homepage` | The manifest's `homepage`. Left out when absent. | The port's `homepage`. Left out when absent. |
| `licenseDeclared` | The manifest's `license`, or `NOASSERTION`. | The port's licence expression, or `NOASSERTION`. See [Licences](#licences). |
| `description` | The manifest's `description` (a list is joined with spaces). Left out when absent. | Not written. |
| `primaryPackagePurpose` | `APPLICATION` | Not written. |
| `packageFileName` | `.` | `vcpkg-ports/<name>` |
| `licenseComments` | Not written. | Why `licenseDeclared` is `NOASSERTION`, when it is. |
| `comment` | Not written. | Triplets, features and host-only flag, see [Ports](#ports). |

ORT's SPDX-document analyzer takes as the project the one package whose
`packageFileName` is empty or `.`. The project therefore says `.`, and every port says
`vcpkg-ports/<name>`, a stable value that is neither empty nor `.`: without it ORT
would see several candidates, give up, and fall back to the first package.

ORT does treat the value as a path: it resolves it against the document's directory
and, when that directory is inside a Git working tree, records the project's
repository and revision, with the path `vcpkg-ports/<name>`, as the port's VCS
location. This does not affect `ort analyze` or the licence data, but it is not the
port's real provenance: add an ORT curation for a port before you scan or download
its sources with ORT.

Characters other than letters, digits, `.` and `-` in a name become `-` in the SPDXID.
If two names then give the same SPDXID, the later ones get a `-2`, `-3`, and so on, so
that the identifiers stay unique.

The project:

```yaml
- SPDXID: SPDXRef-Package-demo-app
  name: demo-app
  versionInfo: 1.2.3
  downloadLocation: NOASSERTION
  filesAnalyzed: false
  licenseConcluded: NOASSERTION
  licenseDeclared: MIT
  copyrightText: NOASSERTION
  primaryPackagePurpose: APPLICATION
  packageFileName: .
```

A port:

```yaml
- SPDXID: SPDXRef-Package-curl
  name: curl
  versionInfo: 8.14.0
  downloadLocation: NOASSERTION
  homepage: https://curl.se/
  filesAnalyzed: false
  licenseConcluded: NOASSERTION
  licenseDeclared: BSD-3-Clause AND ISC AND curl
  copyrightText: NOASSERTION
  comment: 'vcpkg port; triplets: x64-windows; features: schannel, ssl, sspi; direct
    dependency'
  packageFileName: vcpkg-ports/curl
```

### Versions

The version of a port is the one vcpkg resolved from the manifest: its baseline,
overrides and registries decide it, not the state of any ports checkout. In the
manifest mode it is the `version` that `vcpkg depend-info` reports. When the port
version is above 0 it is appended as `#<port-version>`, so `fmt` at 11.0.2 with port
version 1 is `11.0.2#1`. The `#` is vcpkg's own notation.

## Licences

`licenseDeclared` of a port holds the licence expression the port declares, unchanged.
vcpkg already writes it as an SPDX expression (`BSD-3-Clause AND ISC AND curl`).

| What the port says | `licenseDeclared` | `licenseComments` |
|---|---|---|
| A licence expression | The expression. | Not written. |
| No `license` field | `NOASSERTION` | `the port declares no license` |
| `"license": null` (vcpkg reports `LicenseRef-vcpkg-null`) | `NOASSERTION` | `the port declares "license": null (not expressible as an SPDX expression; see the port's copyright file)` |

`LicenseRef-vcpkg-null` is not a defined licence reference in the document, so it is
never written.

Some ports declare their own `LicenseRef-*` ids inside the expression
(`Apache-2.0 AND LicenseRef-BitMagic-Attribution AND MIT`, `LicenseRef-Public-Domain`).
SPDX requires every such id to be defined in the document, so licencpp collects them
from the `licenseDeclared` of the project and of all ports and writes one entry per
distinct id, sorted by id, in `hasExtractedLicensingInfos`:

```yaml
hasExtractedLicensingInfos:
- licenseId: LicenseRef-Public-Domain
  extractedText: Defined by the vcpkg port; see the port's copyright file.
  comment: 'Used by: some-port'
```

`extractedText` is that fixed sentence: licencpp does not read the port's copyright
file. `comment` names the packages that use the id. The key is left out when no id is
used. A port with `NOASSERTION` counts as "no licence" for `--strict` and for
the summary on stderr. In the installed mode an empty licence, `NOASSERTION` and
`NONE` count as no licence as well, with the note
`vcpkg concluded no license for this port`.

```yaml
- SPDXID: SPDXRef-Package-ffmpeg
  name: ffmpeg
  versionInfo: 7.1.1#2
  downloadLocation: NOASSERTION
  homepage: https://ffmpeg.org
  filesAnalyzed: false
  licenseConcluded: NOASSERTION
  licenseDeclared: NOASSERTION
  copyrightText: NOASSERTION
  licenseComments: 'the port declares "license": null (not expressible as an SPDX
    expression; see the port''s copyright file)'
  comment: 'vcpkg port; triplets: x64-windows; features: gpl, x264; direct dependency'
  packageFileName: vcpkg-ports/ffmpeg
```

## Ports

Every port that `vcpkg depend-info` lists is a package: the direct dependencies, their
dependencies, and the host tools. The project itself is not a port.

The `comment` of a port is a `;`-separated list:

- `vcpkg port`, always;
- `triplets: ` the triplets the port was resolved for, sorted;
- `features: ` the enabled features, sorted, without `core`, only when there are some;
- `host-only (build-time tool)`, when the port is needed only on the host;
- `direct dependency`, when the project itself asks for the port (see
  [Relationships](#relationships));
- `required by: ` every port in the document that depends on this one, sorted, only
  when there are some. This list is complete in every `--graph` mode, so the comment
  holds the whole dependency graph even when the relationships do not.

### Host-only ports

vcpkg marks ports that only run at build time (`"host": true` dependencies, and what
they need) as host-only. They are in the document so that a build-time tool's licence
is visible, and the comment says what they are. A consumer that audits only what ships
should leave them out with `--exclude-host`; the packages, and the relationships that
pointed at them, are then not written. In the installed mode no port is host-only.

### Ports that appear for several triplets

When you cross-compile, vcpkg lists a port once per triplet (for example once for the
host and once for the target). licencpp merges them into one package:

- triplets, features and dependencies are the union of all entries;
- the port is host-only only if every entry is host-only;
- the port is a direct dependency if any entry is;
- version, licence and homepage come from the entry that is not host-only, when there
  is one.

### The installed mode

With `--from-installed DIR --triplet T`, ports come from `DIR/T/share/<port>/` instead
of from vcpkg:

- Each directory with a `vcpkg.spdx.json` is a port. A directory without one is
  skipped, unless `DIR/vcpkg/status` lists that port as installed for the triplet:
  then licencpp prints one warning naming it on stderr, the summary counts it, and
  `--strict` exits with 2, because the port is missing from the licence document.
- The version and the homepage come from the package named after the port in that
  file (`SPDXRef-port`).
- The licence is the first usable one of: `licenseConcluded` and then
  `licenseDeclared` of the binary package (`<port>:<triplet>`, which vcpkg fills for
  the enabled features), and then the same two fields of the port package.
  `LicenseRef-vcpkg-null` is treated as no licence, as in the manifest mode.
- Features and dependencies come from `DIR/vcpkg/status`: the paragraphs for the
  triplet whose status is `installed`. Dependencies are kept only when they are
  ports found in the tree; a port is never its own dependency.
  If the file cannot be read, a warning goes to stderr and the document has no
  features and no dependency edges (and the check for missing ports above is skipped).
  A UTF-8 byte order mark at the start of `status` or of a `vcpkg.spdx.json` is
  ignored.
- A port is a direct dependency of the project when no other port depends on it, or
  when the manifest lists it (its own dependencies and those of its default
  features).
- The triplets of every port are the one given.

The project's own fields still come from the manifest.

## Relationships

All relationships are `DEPENDS_ON`, except the first.

1. `SPDXRef-DOCUMENT` `DESCRIBES` the project.
2. The project `DEPENDS_ON` each direct dependency (including a direct host-only
   one). A port is direct when the manifest lists it, among its own dependencies or
   those of an enabled feature (the default features and `--project-features`), or
   when vcpkg reports it at depth 0. The manifest is needed because vcpkg's depth is
   the longest path to a port: a direct dependency that another port also needs has
   a depth above 0.
3. The relationships between ports depend on `--graph`:
   - `tree` (the default): each port appears once, under the first port that needs
     it in a breadth-first walk from the direct dependencies. The relationships form
     a spanning tree of the dependency graph: as many `DEPENDS_ON` as there are
     ports.
   - `full`: each port `DEPENDS_ON` each port it depends on, as vcpkg reports it.
   - `flat`: every port is a direct `DEPENDS_ON` of the project.

   Edges to ports that are not in the document (because of `--exclude-host`) are
   dropped.
4. A port that none of the relationships above reaches gets a `DEPENDS_ON` from the
   project, so that every package is connected to the project and a consumer such as
   ORT does not lose it.

Why `tree` is the default: ORT's SPDX-document analyzer expands the relationships as
a tree and walks every path from the project to every port. On a dense graph the
number of paths is far larger than the number of edges. A project with 173 ports and
1224 edges (Boost, CGAL, OpenCV) has 2.1 million paths, and `ort analyze` of the
`full` document ran for more than two hours without finishing; the `tree` document of
the same project has 173. In `tree` mode a port that several ports need is shown
under one of them only; the others are in its `required by:` comment. Use `full` for
a consumer that reads the relationships as a graph.

```yaml
relationships:
- spdxElementId: SPDXRef-DOCUMENT
  relationshipType: DESCRIBES
  relatedSpdxElement: SPDXRef-Package-demo-app
- spdxElementId: SPDXRef-Package-demo-app
  relationshipType: DEPENDS_ON
  relatedSpdxElement: SPDXRef-Package-curl
- spdxElementId: SPDXRef-Package-curl
  relationshipType: DEPENDS_ON
  relatedSpdxElement: SPDXRef-Package-zlib
```

## What the document is for

The document is meant for ORT's SPDX-document analyzer: the file name ends in
`.spdx.yaml` (or `.spdx.json`), which is what that analyzer looks for. The tests
validate the output with the `spdx-tools` library. A check of the output with ORT
itself is not part of this release yet.
