#!/usr/bin/env python3
"""Run the audit probes in tests/audit/ through cobol2rust and GnuCOBOL.

Each probe is a small synthetic program for one feature ID of the
2026-12-11 COBOL feature audit (issue #1). For every probe this compiles
and runs it two ways and compares stdout:

    cobol2rust -> rustc -> run        (the compiler under test)
    cobc -x -> run                    (GnuCOBOL 3.x, the reference)

Verdicts:
    MATCH     both ran, identical stdout          -> the feature works (Y)
    KNOWN-DIFF  a DIFF already tracked in ROADMAP.md (see KNOWN)
    DIFF      both ran, different stdout          -> silently wrong: a bug
    REJECTED  cobol2rust refused it (loud error)  -> not supported (-)
    RUSTFAIL  cobol2rust emitted Rust that does not compile: a bug
    NO-ORACLE GnuCOBOL refused or failed to run it; cobol2rust's result
              is shown but cannot be checked

Usage:
    python tools/audit_check.py              # table on stdout
    python tools/audit_check.py --md         # markdown table
    python tools/audit_check.py --json       # JSON list (the Pages site reads it)
    python tools/audit_check.py D03 P05      # some probes only
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBES = os.path.join(ROOT, "tests", "audit")
C2R = os.path.join(ROOT, "cobol2rust.py")
IS_WIN = os.name == "nt"


def binp(td, name):
    """Absolute path of a built binary in td (Windows needs .exe, and a
    relative "./x" is resolved against the PARENT's cwd by CreateProcess,
    not the child's -- POSIX resolves it in the child, hence the split)."""
    return os.path.join(td, name + (".exe" if IS_WIN else ""))

# Divergences that are understood and tracked elsewhere: reported as
# KNOWN-DIFF and not counted as failures.
KNOWN = {
    "A11": "f64 intermediates in division (ROADMAP: M11 scaled decimal)",
}


def run(cmd, cwd, timeout=60):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                           errors="replace", timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "timeout"


def first_line(text):
    for ln in text.splitlines():
        ln = ln.strip()
        if ln and "_FORTIFY_SOURCE" not in ln and "previous definition" \
                not in ln and not ln.startswith("<command-line>"):
            return ln[:110]
    return ""


def probe(path, rustc):
    pid = os.path.splitext(os.path.basename(path))[0]
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "probe.cbl")
        shutil.copy(path, src)
        # GnuCOBOL
        rc, _o, e = run(["cobc", "-x", "-o", "gc", "probe.cbl"], td)
        gc_out = None
        gc_note = ""
        if rc != 0:
            gc_note = "cobc: " + first_line(e)
        else:
            rc, gc_out, e = run([binp(td, "gc")], td)
            if rc != 0:
                gc_note = "runtime: " + first_line(e)
                gc_out = None
        for f in glob.glob(os.path.join(td, "*.dat")):
            os.remove(f)
        # cobol2rust
        rc, _o, e = run([sys.executable, C2R, "probe.cbl", "-o", "p.rs"], td)
        if rc != 0:
            return pid, "REJECTED", first_line(e or _o), gc_note
        rc, _o, e = run(rustc.split() + ["-O", "p.rs", "-o", "p"], td, 300)
        if rc != 0:
            return pid, "RUSTFAIL", first_line(e), gc_note
        rc, out, e = run([binp(td, "p")], td)
        if gc_out is None:
            return pid, "NO-ORACLE", first_line(out) or first_line(e), gc_note
        if rc != 0:
            return pid, "DIFF", "panic: " + first_line(e), ""
        if out == gc_out:
            return pid, "MATCH", "", ""
        v = "KNOWN-DIFF" if pid in KNOWN else "DIFF"
        note = KNOWN.get(pid, "") + (": " if pid in KNOWN else "")
        return pid, v, note + "ours %r vs cobc %r" % (out[:60], gc_out[:60]), ""


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--md", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--rustc", default=os.environ.get("COBOL2RUST_RUSTC",
                                                      "rustc"))
    a = ap.parse_args()
    if not shutil.which("cobc"):
        sys.exit("audit_check: cobc (GnuCOBOL 3.x) is not on PATH")
    paths = sorted(glob.glob(os.path.join(PROBES, "*.cbl")))
    if a.ids:
        paths = [p for p in paths
                 if os.path.splitext(os.path.basename(p))[0] in a.ids]
    rows = [probe(p, a.rustc) for p in paths]
    if a.json:
        print(json.dumps([{"id": pid, "verdict": v, "note": note, "cobc": gc}
                          for pid, v, note, gc in rows], indent=1))
    elif a.md:
        print("| ID | Verdict | cobol2rust | GnuCOBOL |")
        print("|---|---|---|---|")
        for pid, v, note, gc in rows:
            print("| %s | %s | %s | %s |" % (pid, v, note.replace("|", "\\|"),
                                             gc.replace("|", "\\|")))
    else:
        for pid, v, note, gc in rows:
            print("%-8s %-9s %s%s" % (pid, v, note,
                                      ("  [" + gc + "]") if gc else ""))
    bad = [r for r in rows if r[1] in ("DIFF", "RUSTFAIL")]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
