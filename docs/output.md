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

The project and every port are packages with these fields. `licenseConcluded` and
`copyrightText` are always `NOASSERTION`: licencpp does not conclude a licence and does
not read copyright notices. `filesAnalyzed` is always `false`.

| Field | Project | Port |
|---|---|---|
| `SPDXID` | `SPDXRef-Package-<name>` | `SPDXRef-Package-<name>` |
| `name` | as above | The port's name. |
| `versionInfo` | From the manifest: the first of `version`, `version-semver`, `version-date`, `version-string`, with `#<port-version>` appended when `port-version` is above 0. Left out when the manifest has none. | The version vcpkg resolved (see below). Left out when unknown. |
| `homepage` | The manifest's `homepage`. Left out when absent. | The port's `homepage`. Left out when absent. |
| `licenseDeclared` | The manifest's `license`, or `NOASSERTION`. | The port's licence expression, or `NOASSERTION`. See [Licences](#licences). |
| `downloadLocation` | `NOASSERTION` | Where the port takes its sources from, see [Sources and descriptions](#sources-and-descriptions); `NOASSERTION` when not known. |
| `description` | The manifest's `description` (a list is joined with spaces). Left out when absent. | The port's `description`, see [Sources and descriptions](#sources-and-descriptions). Left out when not known. |
| `primaryPackagePurpose` | `APPLICATION` | Not written. |
| `packageFileName` | `.` | `/.licencpp/vcpkg-ports/<name>` |
| `licenseComments` | Not written. | Why `licenseDeclared` is `NOASSERTION`, when it is. |
| `comment` | Not written. | Triplets, features and host-only flag, see [Ports](#ports). |

ORT's SPDX-document analyzer takes as the project the one package whose
`packageFileName` is empty or `.`. The project therefore says `.`, and every port says
`/.licencpp/vcpkg-ports/<name>`, which is neither: without it ORT would see several
candidates, give up, and fall back to the first package.

ORT also treats a package's `packageFileName` as a path, resolved against the
document's directory, and takes the package's VCS from the Git working tree that holds
that path before it looks at `downloadLocation`. A relative path is inside the analysed
repository, so every port got that repository as its source (1.0.0rc1 and rc2 wrote
`vcpkg-ports/<name>`). The rooted path `/.licencpp/vcpkg-ports/<name>` is in no working
tree, so ORT takes the VCS from `downloadLocation`: the port's real repository and
revision. The path does not exist and is never read.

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
  downloadLocation: git+https://github.com/curl/curl.git
  homepage: https://curl.se/
  filesAnalyzed: false
  licenseConcluded: NOASSERTION
  licenseDeclared: BSD-3-Clause AND ISC AND curl
  copyrightText: NOASSERTION
  description: A library for transferring data with URLs
  comment: 'vcpkg port; triplets: x64-windows; features: schannel, ssl, sspi; direct
    dependency'
  packageFileName: /.licencpp/vcpkg-ports/curl
```

### Sources and descriptions

vcpkg's `depend-info` output has neither. Both are in the port's recipe, its
`vcpkg.json` and `portfile.cmake`, which licencpp reads at the version vcpkg resolved.

In the manifest mode the recipe is looked up where vcpkg takes it from:

1. an overlay port (`--overlay-ports`, `VCPKG_OVERLAY_PORTS`, or the `overlay-ports`
   of the vcpkg configuration);
2. otherwise the registry that the vcpkg configuration (`vcpkg-configuration.json`, or
   the `vcpkg-configuration` of `vcpkg.json`) assigns the port to, the most specific
   `packages` entry winning, else the default registry, else the builtin one. In that
   registry's versions database licencpp finds the entry of the resolved version and
   reads the recipe from it:
   - the builtin registry, and a Git registry whose repository is
     `https://github.com/microsoft/vcpkg`, from the vcpkg checkout (the one of the
     vcpkg executable, else `VCPKG_ROOT`);
   - another Git registry from vcpkg's registry cache (`X_VCPKG_REGISTRIES_CACHE`,
     else the platform default), which vcpkg filled while resolving;
   - a filesystem registry from its directory.

A recipe is used only when its own name and version are the resolved ones. Git objects
are read with `git cat-file`; without Git, in a shallow clone, or with an empty cache a
port simply has no recipe, and its description and source location are left out.

The source location is read from the portfile, which is not run:

| Portfile call | `downloadLocation` |
|---|---|
| `vcpkg_from_github(REPO o/r REF x)` | `git+https://github.com/o/r.git@x` (`GITHUB_HOST` honoured) |
| `vcpkg_from_gitlab(GITLAB_URL u REPO g/p REF x)` | `git+u/g/p.git@x` |
| `vcpkg_from_bitbucket(REPO o/r REF x)` | `git+https://bitbucket.org/o/r.git@x` |
| `vcpkg_from_git(URL u REF x)` | `git+u@x` |
| `vcpkg_download_distfile(URLS u ...)` | the first URL, only when the portfile has none of the calls above |

When the portfile downloads several Git repositories, the port's source is the one
extracted into `SOURCE_PATH`, the folder every port builds from; the others are helpers
(CMake wrappers, interface files). `${VERSION}` (the port's version, or the portfile's
own literal `set(VERSION ...)`) and simple `set(NAME value)` definitions are resolved;
a `REF` that needs more is left out (the repository stays), a URL that needs more gives
no location. A source that depends on a feature (a different branch for a feature,
say) is not resolved: the portfile is read, not run, and the first matching call wins.
When the recipe gives no location and the port's `homepage` is itself a repository on
github.com, gitlab.com or bitbucket.org, `downloadLocation` is that repository without
a revision. Ports without sources of their own (most of vcpkg's helper ports, meta
ports such as `opencv`) stay `NOASSERTION`; a helper port that downloads a build tool
(`vcpkg-make` downloads automake) reports that tool. The summary counts the ports with
no location and the ports with no description.

In the installed mode both come from the port's `vcpkg.spdx.json`: the `description` of
the port package, and the first source vcpkg recorded in its `SPDXRef-resource-*`
packages, for example `git+https://github.com/google/googletest@v1.17.0`. vcpkg derives
those from the portfile text too, so a value with an unexpanded `${...}`, or one that is
not a URL, is skipped.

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
  downloadLocation: git+https://github.com/ffmpeg/ffmpeg.git@n7.1.1
  homepage: https://ffmpeg.org
  filesAnalyzed: false
  licenseConcluded: NOASSERTION
  licenseDeclared: NOASSERTION
  copyrightText: NOASSERTION
  description: 'A library to decode, encode, transcode, mux, demux, stream, filter
    and play pretty much anything that humans and machines have created. ...'
  licenseComments: 'the port declares "license": null (not expressible as an SPDX
    expression; see the port''s copyright file)'
  comment: 'vcpkg port; triplets: x64-windows; features: gpl, x264; direct dependency'
  packageFileName: /.licencpp/vcpkg-ports/ffmpeg
```

(The description is shortened here.) curl has no revision in its `downloadLocation`:
its portfile builds the tag name from the version with `string(REPLACE ...)`, which
licencpp does not evaluate.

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
