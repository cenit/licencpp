# Fixtures

Recorded, not hand-written.

- `manifest/vcpkg.json`: the demo project (baseline `89dc8be6dbcf18482a5a1bf86a2f4615c939b0fb`).
- `depend_info_native.json`: stdout of
  `vcpkg depend-info --format=json --x-install-root=<temp>/inst`
  run in a directory holding that manifest (no triplet: the host triplet, `x64-windows`).
- `depend_info_cross.json`: the same with `--triplet=x64-linux` (host stays `x64-windows`).

Both were recorded on 2026-12-09 with `VCPKG_ROOT=E:/code/vcpkg` and
`vcpkg package management program version 2026-10-29-139f2e53438b1529e178f6295bc563f4e0de734f`
(output of `vcpkg version`). The ports tree was at its HEAD; the manifest's
`builtin-baseline` and `overrides` decide the versions (fmt 11.0.2#1, zlib 1.2.13).
