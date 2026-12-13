#!/usr/bin/env python3
"""Differential fuzz suite for cobol2rust, driven by cobsmith.

cobsmith (C:\\git\\cobsmith) generates random-but-structurally-valid COBOL
programs.  This harness feeds each one through the full pipeline and checks
that cobol2rust behaves like a correct COBOL implementation:

    generate (cobsmith)
      -> structural check (cobsmith.check_program)
      -> cobol2rust  -> rustc -> native binary        (compiler under test)
      -> GnuCOBOL    -> cobc -x -> native binary      (reference)
      -> compare the two programs' stdout

Robustness gauntlet (always on): every seed must be accepted by cobol2rust,
the emitted Rust must compile with rustc, and the binary must run to
completion without panicking, exiting non-zero, or hanging.

Differential layer (on when a GnuCOBOL is found): stdout of the cobol2rust
binary and the GnuCOBOL binary must match after normalization.  Normalization
drops the two cosmetic, non-semantic differences every COBOL runtime has:
CRLF vs LF line endings and trailing spaces (GnuCOBOL pads DISPLAY fields
with trailing spaces; cobol2rust does not).

Usage:
    python fuzz_differential.py                 # 100 seeds, auto-detect tools
    python fuzz_differential.py --seeds 300     # wider sweep
    python fuzz_differential.py --start 1000    # fresh range (CI nightlies)
    python fuzz_differential.py --no-diff       # robustness only (no cobc)
    python fuzz_differential.py --strict-diff   # fail on stdout mismatches too
    python fuzz_differential.py --verbose       # show diffs / generated code

Two verdicts per seed:

  * robustness  -- compiles (cobol2rust + rustc) and runs without crashing.
                   This is the hard gate: exit status is non-zero if ANY seed
                   fails it.  It is what catches codegen bugs (a bad MOVE that
                   emits non-compiling Rust, a panic, an infinite loop).
  * differential-- stdout matches GnuCOBOL after normalization.  cobol2rust is
                   an approximating subset compiler, so mismatches are reported
                   as a correctness *metric* (with a gap taxonomy) rather than
                   failing the run.  Pass --strict-diff to gate on them as well.
"""
import argparse
import collections
import glob
import os
import random
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

# Reuse the golden suite's toolchain resolution (local .cargo/bin rustup on
# Windows, rustc on PATH elsewhere) so both suites agree on the compiler.
from run_tests import rustc, BUILD, IS_WIN  # noqa: E402

RUN_TIMEOUT = 10      # seconds a generated program may run
COMPILE_TIMEOUT = 180  # seconds cobc may take on a large program


def ensure_rustup():
    r"""Make sure the GNU toolchain is resolvable by the rustup shim.

    run_tests.py already tried ~ and %USERPROFILE%; some shells (sandboxes,
    service accounts) point those somewhere without a toolchain.  Fall back
    to scanning C:\Users\*\.rustup for a home that has the GNU toolchain.
    """
    if not IS_WIN:
        return
    tc = os.path.join("toolchains", "stable-x86_64-pc-windows-gnu")

    def has(home):
        return os.path.isdir(os.path.join(home, tc))

    cur = os.environ.get("RUSTUP_HOME", "")
    if cur and has(cur):
        return
    for home in sorted(glob.glob(r"C:\Users\*\.rustup")):
        if has(home):
            os.environ["RUSTUP_HOME"] = home
            return


# --------------------------------------------------------------------------
# tool discovery
# --------------------------------------------------------------------------
def find_cobsmith(cli=None):
    """Locate a directory containing cobsmith.py."""
    cands = [cli, os.environ.get("COBSMITH_DIR"),
             r"C:\git\cobsmith", os.path.expanduser("~/git/cobsmith"),
             os.path.join(os.path.dirname(ROOT), "cobsmith")]
    for c in cands:
        if not c:
            continue
        if os.path.isfile(os.path.join(c, "cobsmith.py")):
            return c
        if os.path.isfile(os.path.join(c, "cobsmith", "cobsmith.py")):
            return c
    sys.exit("fuzz: cobsmith not found (looked for cobsmith.py in: %s)"
             % ", ".join(str(c) for c in cands if c))


def find_gnucobol(cli=None):
    """Locate a GnuCOBOL install prefix (the dir containing bin/cobc).

    Returns (prefix, env) or (None, None).  env carries the COB_* variables
    and PATH entry cobc needs at both compile and run time.
    """
    cands = [cli, os.environ.get("GNUCOBOL_DIR"), os.environ.get("COBC_PREFIX")]
    # cobc on PATH
    which = shutil.which("cobc")
    if which:
        cands.append(os.path.dirname(os.path.dirname(os.path.abspath(which))))
    # a GnuCOBOL downloaded into some studio sandbox (may be ephemeral).
    # ~ may point at the sandbox rather than the real profile, so scan both
    # the home dir and every C:\Users\* profile.
    homes = [os.path.expanduser("~")]
    homes += sorted(glob.glob(r"C:\Users\*"))
    pats = []
    for h in homes:
        pats.append(os.path.join(h, ".unsloth", "studio", "sandbox", "*",
                                 "unsloth-tmp", "gnucobol-dl", "out", "gnucobol-*"))
        pats.append(os.path.join(h, ".unsloth", "studio", "sandbox", "*",
                                 "unsloth-tmp", "gnucobol-*", "out", "gnucobol-*"))
    for pat in pats:
        cands.extend(sorted(glob.glob(pat), reverse=True))
    # common manual install locations
    cands += [r"C:\gnucobol", r"C:\Program Files\gnucobol",
              os.path.expanduser("~/gnucobol")]

    for c in cands:
        if not c:
            continue
        cobc = os.path.join(c, "bin", "cobc.exe" if IS_WIN else "cobc")
        if not os.path.exists(cobc):
            cobc = shutil.which("cobc", path=c) if IS_WIN else None
            if not cobc:
                continue
        prefix = os.path.dirname(os.path.dirname(os.path.abspath(cobc)))
        env = dict(os.environ)
        binp = os.path.join(prefix, "bin")
        pk = next((k for k in env if k.upper() == "PATH"), "Path")
        env[pk] = binp + os.pathsep + env.get(pk, "")
        # A self-built install keeps its config under share/gnucobol; a
        # distro package (Ubuntu's gnucobol3) already knows its own paths,
        # so only point cobc somewhere that exists.
        share = os.path.join(prefix, "share", "gnucobol")
        if os.path.isdir(os.path.join(share, "config")):
            env["COB_CONFIG_DIR"] = os.path.join(share, "config")
            env["COB_COPY_DIR"] = os.path.join(share, "copy")
            env["COB_LIBRARY_PATH"] = os.path.join(prefix, "lib")
        return prefix, env
    return None, None


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def normalize(text):
    """CRLF->LF and right-trim every line (cosmetic, non-semantic diffs)."""
    return "\n".join(ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n"))


def run_bin(exe, env=None):
    """Run a binary; return (status, stdout, stderr) where status is
    'ok' | 'crash' | 'timeout'."""
    try:
        r = subprocess.run([exe], capture_output=True, text=True,
                           timeout=RUN_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        return "timeout", "", "timed out after %ss" % RUN_TIMEOUT
    except OSError as e:
        return "crash", "", str(e)
    if r.returncode != 0:
        return "crash", r.stdout, r.stderr
    return "ok", r.stdout, r.stderr


def compile_cobol2rust(cbl, rs):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "cobol2rust.py"),
                        cbl, "-o", rs], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def compile_rust(rs, exe):
    r = subprocess.run(rustc() + ["-O", rs, "-o", exe],
                       capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


# --------------------------------------------------------------------------
# one seed
# --------------------------------------------------------------------------
def classify_diff(a, b):
    """Rough taxonomy of a stdout mismatch (a, b are normalized strings).

    LINECOUNT : different number of output lines (control-flow divergence --
                one run executed a paragraph / loop body the other did not).
    NUMERIC   : same line count, but a differing line is purely numeric
                (DISPLAY formatting: zero-padding, sign, precision).
    OTHER     : same line count, differing line(s) are non-numeric.
    """
    la, lb = a.split("\n"), b.split("\n")
    if len(la) != len(lb):
        return "LINECOUNT"

    def isnum(t):
        t = t.strip()
        if t[:1] in "+-":
            t = t[1:]
        return t.isdigit() or ("." in t and t.replace(".", "", 1).isdigit())

    for x, y in zip(la, lb):
        if x != y:
            return "NUMERIC" if (isnum(x) and isnum(y)) else "OTHER"
    return "OTHER"


def do_seed(seed, Cobsmith, check_program, work, gc_prefix, gc_env,
            do_diff, verbose):
    """Returns (category, detail)."""
    rng = random.Random(seed)
    stmts = rng.choice([10, 25, 40, 80, 150])
    gen = Cobsmith(rng, stmts, tables=rng.random() < 0.85)
    text = gen.generate("COBRAND-%08d" % seed, "seed=%d" % seed)

    cbl = os.path.join(work, "p%d.cbl" % seed)
    with open(cbl, "w", newline="") as f:
        f.write(text)

    # 1. structural sanity of the *generator* output
    err = check_program(text)
    if err:
        return "STRUCT", "cobsmith emitted invalid COBOL: %s" % err

    # 2. cobol2rust -> rustc -> run
    rs = os.path.join(work, "p%d.rs" % seed)
    ok, msg = compile_cobol2rust(cbl, rs)
    if not ok:
        return "CR-COMPILE", msg[:400]
    exe = os.path.join(work, "p%d.exe" % seed if IS_WIN else "p%d" % seed)
    ok, msg = compile_rust(rs, exe)
    if not ok:
        return "RC-COMPILE", msg[:400]
    status, out_r, err_r = run_bin(exe)
    if status == "timeout":
        return "TIMEOUT", "cobol2rust binary hung"
    if status == "crash":
        return "RUN-CRASH", (err_r or out_r)[:400]

    # 3. differential layer
    if not do_diff:
        return "MATCH", ""
    gc_exe = os.path.join(work, "g%d.exe" % seed if IS_WIN else "g%d" % seed)
    r = subprocess.run([os.path.join(gc_prefix, "bin",
                                     "cobc.exe" if IS_WIN else "cobc"),
                        "-x", "-o", gc_exe, cbl],
                       capture_output=True, text=True, env=gc_env,
                       timeout=COMPILE_TIMEOUT)
    if r.returncode != 0:
        return "GC-FAIL", (r.stdout + r.stderr)[:400]
    gstatus, out_g, err_g = run_bin(gc_exe, env=gc_env)
    if gstatus != "ok":
        return "GC-RUN", "GnuCOBOL binary %s: %s" % (gstatus, (err_g or out_g)[:200])

    nr, ng = normalize(out_r), normalize(out_g)
    if nr == ng:
        return "MATCH", ""
    # show a compact diff, tagged with a rough gap taxonomy
    import difflib
    d = list(difflib.unified_diff(ng.splitlines(), nr.splitlines(),
                                  "gnucobol", "cobol2rust", lineterm="", n=1))
    return "DIFF", "[%s]\n%s" % (classify_diff(ng, nr), "\n".join(d[:24]))


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=int, default=100, help="number of seeds (default 100)")
    ap.add_argument("--start", type=int, default=1, help="first seed (default 1)")
    ap.add_argument("--cobsmith", help="path to cobsmith dir (default C:\\git\\cobsmith)")
    ap.add_argument("--gnucobol", help="GnuCOBOL install prefix (auto-detected otherwise)")
    ap.add_argument("--no-diff", action="store_true",
                    help="robustness only: skip the GnuCOBOL stdout comparison")
    ap.add_argument("--strict-diff", action="store_true",
                    help="also fail on stdout mismatches vs GnuCOBOL (default: "
                         "mismatches are a reported metric; the hard gate is the "
                         "robustness gauntlet)")
    ap.add_argument("--verbose", action="store_true", help="show diffs and codegen errors")
    ap.add_argument("--keep", action="store_true", help="keep the work directory")
    args = ap.parse_args()

    cs_dir = find_cobsmith(args.cobsmith)
    sys.path.insert(0, cs_dir)
    from cobsmith import Cobsmith, check_program  # noqa: E402

    ensure_rustup()

    gc_prefix, gc_env = (None, None) if args.no_diff else find_gnucobol(args.gnucobol)
    do_diff = gc_prefix is not None

    work = os.path.join(BUILD, "fuzz")
    if os.path.isdir(work) and not args.keep:
        shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work, exist_ok=True)

    print("cobol2rust differential fuzz suite")
    print("  cobsmith : %s" % cs_dir)
    print("  rustc    : %s" % " ".join(rustc()))
    if do_diff:
        print("  gnucobol: %s" % gc_prefix)
    else:
        print("  gnucobol: (not found -- robustness-only mode; pass --gnucobol or "
              "install GnuCOBOL for differential checks)")
    print("  seeds    : %d..%d\n" % (args.start, args.start + args.seeds - 1))

    counts = {}
    gaps = collections.Counter()
    failures = []
    for i in range(args.seeds):
        seed = args.start + i
        cat, detail = do_seed(seed, Cobsmith, check_program, work,
                              gc_prefix, gc_env, do_diff, args.verbose)
        counts[cat] = counts.get(cat, 0) + 1
        if cat == "DIFF" and detail.startswith("["):
            gaps[detail[1:detail.index("]")]] += 1
        # Robustness failures are always a hard gate.  A stdout mismatch is a
        # correctness *metric* unless --strict-diff is given (cobol2rust is an
        # approximating subset compiler, so gaps vs GnuCOBOL are expected).
        robust = cat in ("CR-COMPILE", "RC-COMPILE", "RUN-CRASH", "TIMEOUT", "STRUCT")
        bad = robust or (cat == "DIFF" and args.strict_diff)
        warn = (not bad) and (cat in ("GC-FAIL", "GC-RUN") or cat == "DIFF")
        tag = "FAIL" if bad else ("WARN" if warn else " ok ")
        print("[%s] seed %-5d %s" % (tag, seed, cat))
        if detail and (bad or warn or args.verbose):
            for ln in detail.splitlines():
                print("        | %s" % ln)
        if bad:
            failures.append((seed, cat))

    total = args.seeds
    print("\n---- summary over %d seeds ----" % total)
    for cat in ("MATCH", "DIFF", "CR-COMPILE", "RC-COMPILE", "RUN-CRASH",
                "TIMEOUT", "STRUCT", "GC-FAIL", "GC-RUN"):
        if counts.get(cat):
            print("  %-11s %d" % (cat, counts[cat]))
    if gaps:
        print("  %-11s %s" % ("diff gaps:",
              ", ".join("%s=%d" % kv for kv in gaps.most_common())))
    if do_diff:
        ran = counts.get("MATCH", 0) + counts.get("DIFF", 0)
        if ran:
            m = counts.get("MATCH", 0)
            print("\ndifferential match rate: %d/%d (%d%%)" % (m, ran, 100 * m // ran))
    passed = total - len(failures)
    print("%d/%d seeds passed the robustness gauntlet" % (passed, total))
    if failures:
        print("ROBUSTNESS failures: %s" % ", ".join(str(s) for s, _ in failures[:40])
              + (" ..." if len(failures) > 40 else ""))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
