#!/usr/bin/env python3
"""Golden-file test harness for cobol2rust.

Compiles every examples/*.cbl, runs the resulting binary, and diffs its
stdout against expected/<name>.txt. Usage:
    python run_tests.py            # test all
    python run_tests.py hello      # test one
    python run_tests.py --regen    # rewrite expected/*.txt from current output
expected/<name>.rc, if present, holds the exit status the run must end with.

examples/machine/*.cbl go through the machine backend (--backend machine),
which needs cobfront; their goldens in expected/machine/ are GnuCOBOL's own
output (cobc -x), not output this compiler once produced. They are skipped
when no cobfront executable can be found. One whose first line says
"backend: auto" is compiled without --backend: cobol2rust must choose the
machine backend itself (nested programs, LINKAGE SECTION).

A machine example may ship a companion data file examples/machine/<name>.dat:
it is copied into a fresh working directory and the program runs there (the
machine backend only reads files, so the data has to pre-exist).
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
EX = os.path.join(ROOT, "examples")
EXP = os.path.join(ROOT, "expected")
BUILD = os.path.join(ROOT, "build")

# rustup shims locate their home via RUSTUP_HOME, else %USERPROFILE%\.rustup.
# Some shells (sandboxes, CI) override USERPROFILE/HOME to somewhere without
# a toolchain; fall back to the real user profile so the suite still runs.
if not os.environ.get("RUSTUP_HOME"):
    _candidates = [os.path.expanduser("~/.rustup"),
                   os.path.join(os.environ.get("USERPROFILE", ""), ".rustup")]
    for _c in _candidates:
        if os.path.isdir(os.path.join(_c, "toolchains")):
            os.environ["RUSTUP_HOME"] = _c
            break

# GNU toolchain: this box has no MSVC link.exe. On non-Windows (CI) there
# are no local shims -- fall back to rustc on PATH.
IS_WIN = os.name == "nt"
RUSTC = os.path.join(ROOT, ".cargo", "bin", "rustc.exe")
TOOLCHAIN = "stable-x86_64-pc-windows-gnu"


def rustc():
    if IS_WIN and os.path.exists(RUSTC):
        return [os.path.join(ROOT, ".cargo", "bin", "rustup.exe"),
                "run", TOOLCHAIN, RUSTC]
    return ["rustc"]


def run_one(name, regen=False):
    machine = name.startswith("machine/")
    if machine and find_cobfront() is None:
        return "SKIP", "no cobfront executable (tools/get-cobfront.sh builds one)"
    cbl = os.path.join(EX, name + ".cbl")
    rs = os.path.join(BUILD, name + ".rs")
    exe = os.path.join(BUILD, name + (".exe" if IS_WIN else ""))
    exp = os.path.join(EXP, name + ".txt")

    os.makedirs(os.path.dirname(rs), exist_ok=True)
    cmd = [sys.executable, os.path.join(ROOT, "cobol2rust.py"), cbl, "-o", rs]
    if machine:
        with open(cbl) as f:
            auto = "backend: auto" in f.readline()
        # a first line naming "backend: auto" leaves the choice to
        # cobol2rust, whatever COBOL2RUST_PARSER says: it must pick machine
        cmd += ["--parser", "auto"] if auto else ["--backend", "machine"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        return "FAIL", f"compile: {r.stdout.strip()} {r.stderr.strip()}"
    if machine and "machine backend" not in r.stdout:
        return "FAIL", f"compile: not the machine backend: {r.stdout.strip()}"
    r = subprocess.run(rustc() + ["-O", rs, "-o", exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return "FAIL", f"rustc: {r.stderr.strip()[:500]}"
    # a companion <name>.dat seeds the working directory (machine backend:
    # READ-only programs need their data file to pre-exist)
    dat = os.path.join(EX, name + ".dat")
    cwd = None
    if machine and os.path.exists(dat):
        cwd = tempfile.mkdtemp(prefix="cobol2rust_")
        with open(dat, "rb") as fi, open(os.path.join(cwd, os.path.basename(dat)), "wb") as fo:
            shutil.copyfileobj(fi, fo)
    try:
        r = subprocess.run([exe], capture_output=True, text=True, timeout=10,
                           cwd=cwd)
    finally:
        if cwd:
            shutil.rmtree(cwd, ignore_errors=True)
    out = r.stdout
    if regen and not machine:   # machine goldens come from cobc, not from us
        os.makedirs(EXP, exist_ok=True)
        with open(exp, "w", newline="") as f:
            f.write(out)
        return "REGEN", exp
    if not os.path.exists(exp):
        return "NEW", f"no expected file; run with --regen to create"
    with open(exp, newline="") as f:
        want = f.read()
    # expected/<name>.rc, when present, holds the exit status the program
    # must end with (RETURN-CODE); without it any status is accepted
    rcf = os.path.join(EXP, name + ".rc")
    if out == want and os.path.exists(rcf):
        with open(rcf) as f:
            want_rc = int(f.read().strip())
        if r.returncode != want_rc:
            return "DIFF", f"exit status {r.returncode}, want {want_rc}"
    if out == want:
        return "PASS", ""
    if r.returncode != 0:
        return "FAIL", f"exit code {r.returncode}: {r.stderr.strip()[:300]}"
    return "DIFF", f"got:\n{out!r}\nwant:\n{want!r}"


def find_cobfront():
    sys.path.insert(0, ROOT)
    import cobol2rust
    return cobol2rust.find_cobfront()


def main():
    os.makedirs(BUILD, exist_ok=True)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    regen = "--regen" in sys.argv
    names = args or (sorted(f[:-4] for f in os.listdir(EX)
                            if f.endswith(".cbl"))
                     + sorted("machine/" + f[:-4]
                              for f in os.listdir(os.path.join(EX, "machine"))
                              if f.endswith(".cbl")))
    results = []
    for n in names:
        status, msg = run_one(n, regen)
        results.append((n, status, msg))
        line = f"[{status:>5}] {n}"
        if status == "NEW":
            line += "\n       UNVERIFIED: no golden file; add via --regen once output is confirmed correct"
        if msg and status != "REGEN":
            line += "\n" + "\n".join("       " + l for l in msg.splitlines())
        print(line)
    bad = [n for n, s, _ in results if s in ("FAIL", "DIFF", "NEW")]
    skipped = [n for n, s, _ in results if s == "SKIP"]
    ran = len(results) - len(skipped)
    print(f"\n{ran - len(bad)}/{ran} passed"
          + (f" ({len(skipped)} skipped)" if skipped else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
