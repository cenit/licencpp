"""Entry point for the PyInstaller build: runs the same code as the `licencpp` script."""

from licencpp.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
