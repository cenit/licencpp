"""Zip one file at the root of an archive, keeping its permissions.

Usage: make_zip.py ARCHIVE FILE
"""

import sys
import zipfile
from pathlib import Path

archive, source = Path(sys.argv[1]), Path(sys.argv[2])
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
    zf.write(source, arcname=source.name)  # from_file keeps the executable bit
print(f"wrote {archive}")
