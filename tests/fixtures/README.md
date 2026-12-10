# Fixtures

Recorded, not hand-written.

- `manifest/vcpkg.json`: the demo project (baseline `89dc8be6dbcf18482a5a1bf86a2f4615c939b0fb`).
- `depend_info_native.json`: stdout of
  `vcpkg depend-info --format=json --x-install-root=<temp>/inst`
  run in a directory holding that manifest (no triplet: the host triplet, `x64-windows`).
- `depend_info_cross.json`: the same with `--triplet=x64-linux` (host stays `x64-windows`).

Both were recorded on 2026-12-09 with `VCPKG_ROOT` pointing at a local vcpkg checkout and
`vcpkg package management program version 2026-10-29-139f2e53438b1529e178f6295bc563f4e0de734f`
(output of `vcpkg version`). The ports tree was at its HEAD; the manifest's
`builtin-baseline` and `overrides` decide the versions (fmt 11.0.2#1, zlib 1.2.13).

## installed/

A trimmed copy of a real vcpkg installed tree (triplet `x64-windows`), copied on 2026-12-09
from a local vcpkg installed tree (vcpkg-tool 2026-10-29):

- `x64-windows/share/<port>/vcpkg.spdx.json` for `vcpkg-cmake`, `vcpkg-cmake-config`,
  `benchmark`, `gtest` and `libwebp`, with the `files` arrays emptied. The
  relationships that pointed at those files were left in, so some of them now name
  file ids that no longer exist; licencpp does not read relationships or files
  (nothing else changed).
- `vcpkg/status`: the paragraphs of those five ports for `x64-windows`, verbatim
  (`benchmark` and `gtest` depend on the two `vcpkg-cmake*` ports; `libwebp` lists itself in
  `Depends` and has four `Feature` paragraphs; `gtest` has a port version).

## dense

`dense/vcpkg.json` is a hand-written manifest that depends on all of Boost (about 150
ports, each depending on many others). It is not recorded output: the CI runs licencpp
on it with a real vcpkg and gives the document to ORT with a time limit, because ORT
walks every path of the relationships it is given.
