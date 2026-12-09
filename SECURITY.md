# Security policy

## Supported versions

Only the latest release gets security fixes. Please check that the problem exists in
the latest release (or in the current `master`) before you report it.

## Reporting a vulnerability

Do not open a public issue for a vulnerability. Report it privately through GitHub:
on the repository's page open the **Security** tab and choose **Report a
vulnerability** (GitHub's private vulnerability reporting).

Please include:

- the licencpp version (`licencpp --version`) and how you installed it;
- your operating system and Python version;
- the command line, and a minimal `vcpkg.json` or installed tree that shows the problem;
- what you expected and what happened;
- what an attacker could do with it, if you know.

You can expect an answer in a reasonable time, but this is a personal project
maintained in spare time, with no fixed response times. There is no bug bounty.

## Scope

licencpp reads a `vcpkg.json`, runs the vcpkg executable you point it at, and reads a
vcpkg installed tree or the output of vcpkg. It writes the files you name. It makes no
network connections of its own. Issues in vcpkg, in ORT, or in the ports you depend on
belong to those projects.
