"""Stand-in for vcpkg used by the CLI tests.

Environment variables:
  FAKE_VCPKG_LOG     file to which one JSON line (argv, cwd) is appended per call
  FAKE_VCPKG_JSON    fixture printed for ``--format=json``
  FAKE_VCPKG_EXIT    when set, exit with this code after printing FAKE_VCPKG_STDERR
  FAKE_VCPKG_STDERR  text written to stderr on failure
"""

import json
import os
import sys

MERMAID = "graph TD\n  a --> b\n"
DGML = '<?xml version="1.0"?>\n<DirectedGraph/>\n'


def main() -> int:
    argv = sys.argv[1:]
    log = os.environ.get("FAKE_VCPKG_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"argv": argv, "cwd": os.getcwd()}) + "\n")
    code = os.environ.get("FAKE_VCPKG_EXIT")
    if code:
        sys.stderr.write(os.environ.get("FAKE_VCPKG_STDERR", ""))
        return int(code)
    fmt = next((a.split("=", 1)[1] for a in argv if a.startswith("--format=")), "")
    sys.stdout.reconfigure(encoding="utf-8")
    if fmt == "json":
        with open(os.environ["FAKE_VCPKG_JSON"], encoding="utf-8") as handle:
            sys.stdout.write(handle.read())
    elif fmt == "mermaid":
        sys.stdout.write(MERMAID)
    elif fmt == "dgml":
        sys.stdout.write(DGML)
    return 0


if __name__ == "__main__":
    sys.exit(main())
