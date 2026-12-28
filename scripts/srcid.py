#!/usr/bin/env python3
"""srcid.py <folder> ... : the fingerprint of an example's sources, 8 characters, to compare with the one in its README and result files.

sha256 over every file below <folder>/src (or <folder> itself when it has no src): its path with "/" and its content with line
ends as LF, in the order of the paths. So a clone on Windows and one on Linux give the same."""
import hashlib, pathlib, sys


def srcid(folder):
    top = pathlib.Path(folder)
    top = top / "src" if (top / "src").is_dir() else top
    files = sorted((f.relative_to(top).as_posix(), f) for f in top.rglob("*") if f.is_file() and not f.name.startswith(".") and "__pycache__" not in f.parts)
    if not files:
        raise SystemExit("srcid: no files in %s" % top)
    h = hashlib.sha256()
    for name, f in files:
        data = f.read_bytes().replace(b"\r\n", b"\n")
        h.update(b"%s\0%d\0" % (name.encode(), len(data)) + data)
    return h.hexdigest()[:8]


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        raise SystemExit(__doc__)
    for a in sys.argv[1:]:
        print(srcid(a), a)
