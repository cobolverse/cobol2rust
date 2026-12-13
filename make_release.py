#!/usr/bin/env python3
"""Build a standalone release zip for cobol2rust.

Bundles the compiler, the test harness, examples, goldens and docs into
dist/cobol2rust-<version>.zip. Anyone with the zip and a Rust toolchain
can compile+test without any other files.

Usage:  python make_release.py
"""
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))

FILES = [
    "cobol2rust.py",
    "run_tests.py",
    "make_release.py",
    "README.md",
    "ROADMAP.md",
    "AGENTS.md",
    "tools/audit_check.py",
]
DIRS = [
    "examples",
    "expected",
    "tests/audit",
]


def main():
    src = open(os.path.join(ROOT, "cobol2rust.py"), encoding="utf-8").read()
    ver = re.search(r'__version__\s*=\s*"([^"]+)"', src).group(1)
    out_dir = os.path.join(ROOT, "dist")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"cobol2rust-{ver}.zip")
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in FILES:
            p = os.path.join(ROOT, f)
            if os.path.exists(p):
                z.write(p, f"cobol2rust/{f}")
                n += 1
            else:
                print(f"warning: missing {f}", file=sys.stderr)
        for d in DIRS:
            for dirpath, _, names in os.walk(os.path.join(ROOT, d)):
                for name in sorted(names):
                    full = os.path.join(dirpath, name)
                    rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
                    z.write(full, f"cobol2rust/{rel}")
                    n += 1
    print(f"wrote {out} ({n} files, {os.path.getsize(out)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
