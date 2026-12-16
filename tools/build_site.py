#!/usr/bin/env python3
"""Build the GitHub Pages site into build/site/.

The site's numbers are measured, not typed. This script:

  * translates every examples/*.cbl with cobol2rust (the gallery shows the
    real generated Rust),
  * if rustc is on PATH, compiles and runs each one and checks its stdout
    against expected/<name>.txt (the gallery shows the real output),
  * if cobc (GnuCOBOL 3.x) is on PATH, runs each example through GnuCOBOL
    too, and runs tools/audit_check.py --json for the feature matrix,
  * smoke-tests the browser playground's glue (site/playground.py) in
    CPython, so a playground that cannot translate hello.cbl fails CI,
  * writes build/site/data/site.json and copies site/ and cobol2rust.py,
    and cobfront's WebAssembly build (tools/get-cobfront.sh --wasm) for the
    playground: the same front end as the command line.

Usage:
    python tools/build_site.py            # everything the PATH allows
    python tools/build_site.py --fast     # translate only (no rustc/cobc)
    python tools/build_site.py --strict   # fail unless rustc and cobc ran
    python -m http.server -d build/site   # then open http://localhost:8000
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE_SRC = os.path.join(ROOT, "site")
OUT = os.path.join(ROOT, "build", "site")
EX = os.path.join(ROOT, "examples")
EXP = os.path.join(ROOT, "expected")
IS_WIN = os.name == "nt"

sys.path.insert(0, ROOT)
sys.path.insert(0, SITE_SRC)
import cobol2rust  # noqa: E402
import playground  # noqa: E402


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def run(cmd, cwd, timeout=120):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                           timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "timeout"


def first_error(err, path, name):
    """The first line of cobc's stderr that says what went wrong."""
    lines = [l.replace(path, name + ".cbl") for l in err.strip().splitlines()]
    for l in lines:
        if "error" in l or "attempt" in l:
            return l[:200]
    return lines[0][:200] if lines else "failed"


def split_rust(rust):
    """(runtime prelude, the program's own part). The prelude is the same
    helpers for every program; the gallery folds it away."""
    i = rust.find("\nstruct __Ctx")
    if i < 0:
        return "", rust
    return rust[:i + 1], rust[i + 1:]


def example(name, meta, rustc, cobc, copies):
    cbl = os.path.join(EX, name + ".cbl")
    src = read(cbl)
    title, group = meta.get(name, [name, "Other"])
    t0 = time.perf_counter()
    rust, prog = cobol2rust.compile_path(cbl)
    ms = (time.perf_counter() - t0) * 1000
    prelude, own = split_rust(rust)
    want = read(os.path.join(EXP, name + ".txt"))
    e = {"name": name, "title": title, "group": group, "program": prog,
         "cobol": src, "rust": own, "prelude_lines": prelude.count("\n"),
         "rust_lines": rust.count("\n"), "cobol_lines": src.count("\n"),
         "translate_ms": round(ms, 1), "expected": want,
         "uses_copy": bool(re.search(r"^\s+COPY\s", src, re.M)),
         "output": None, "golden": None, "gnucobol": None}
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "build"))  # FD paths are build/...
        if rustc:
            rs = os.path.join(td, "p.rs")
            exe = os.path.join(td, "p" + (".exe" if IS_WIN else ""))
            with open(rs, "w", encoding="utf-8") as f:
                f.write(rust)
            rc, _, err = run(rustc + ["-O", rs, "-o", exe], td)
            if rc != 0:
                e["golden"] = "RUSTFAIL"
                e["output"] = err[:2000]
            else:
                rc, out, err = run([exe], td, 20)
                e["output"] = out
                e["golden"] = "PASS" if out == want else "DIFF"
        if cobc:
            # cobc wants the copybook next to the source
            for cname, text in copies.items():
                with open(os.path.join(td, cname), "w") as f:
                    f.write(text)
            src_path = os.path.join(td, "g.cbl")
            with open(src_path, "w", encoding="utf-8") as f:
                f.write(src)
            for d in os.listdir(os.path.join(td, "build")):
                os.remove(os.path.join(td, "build", d))
            gexe = os.path.join(td, "g" + (".exe" if IS_WIN else ""))
            rc, _, err = run(["cobc", "-x", "-o", gexe, src_path], td)
            if rc != 0:
                e["gnucobol"] = {"verdict": "REJECTED",
                                 "note": first_error(err, src_path, name)}
            else:
                rc, gout, gerr = run([gexe], td, 20)
                if rc not in (0,) and not gout:
                    e["gnucobol"] = {"verdict": "CRASHED",
                                     "note": first_error(gerr, src_path, name)}
                    return e
                # same normalization as fuzz_differential.py
                norm = lambda s: "\n".join(l.rstrip() for l in
                                           s.replace("\r\n", "\n").splitlines())
                same = norm(gout) == norm(want)
                e["gnucobol"] = {"verdict": "MATCH" if same else "DIFF",
                                 "output": None if same else gout}
    return e


def parse_md_table(text, heading):
    """Rows (lists of cells) of the first table after a heading."""
    i = text.find(heading)
    if i < 0:
        return []
    rows = []
    for line in text[i:].splitlines()[1:]:
        if line.startswith("|"):
            cells = [c.strip() for c in
                     re.split(r"(?<!\\)\|", line.strip())[1:-1]]
            if not all(set(c) <= set("-: ") for c in cells):
                rows.append([c.replace("\\|", "|") for c in cells])
        elif rows:
            break
    return rows


def audit(cobc, rustc):
    doc = read(os.path.join(ROOT, "docs", "AUDIT.md"))
    rows = parse_md_table(doc, "## Results")[1:]
    table = [{"ids": r[0], "feature": r[1], "audit": r[2],
              "now": r[3].replace("*", ""), "notes": r[4]}
             for r in rows if len(r) >= 5]
    live = None
    if cobc and rustc:
        rc, out, err = run([sys.executable,
                            os.path.join(ROOT, "tools", "audit_check.py"),
                            "--json"], ROOT, 900)
        try:
            live = json.loads(out)
        except ValueError:
            sys.exit("build_site: audit_check.py --json failed:\n" + err)
    return {"table": table, "live": live}


def supported_subset():
    rows = parse_md_table(read(os.path.join(ROOT, "README.md")),
                          "## Supported subset")
    return [{"area": r[0].strip("*"), "what": r[1]} for r in rows[1:]]


def tool_version(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True).stdout
        return out.splitlines()[0].strip() if out else None
    except OSError:
        return None


def git(*args):
    try:
        return subprocess.run(["git"] + list(args), cwd=ROOT,
                              capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fast", action="store_true",
                    help="translate only; skip rustc and GnuCOBOL")
    ap.add_argument("--strict", action="store_true",
                    help="fail unless rustc and cobc both ran and agreed")
    a = ap.parse_args()

    rustc = None if a.fast or not shutil.which("rustc") else ["rustc"]
    cobc = None if a.fast or not shutil.which("cobc") else "cobc"
    if a.strict and not (rustc and cobc):
        sys.exit("build_site: --strict needs rustc and cobc on PATH")
    cf_exe = cobol2rust.find_cobfront()
    cf_wasm = os.environ.get("COBFRONT_WASM") or os.path.join(
        ROOT, "build", "cobfront", "web", "wasm", "target",
        "wasm32-unknown-unknown", "release", "cobfront_web.wasm")
    if not os.path.isfile(cf_wasm):
        cf_wasm = None
    if a.strict and not (cf_exe and cf_wasm):
        sys.exit("build_site: --strict needs cobfront and its WebAssembly "
                 "build: run tools/get-cobfront.sh --wasm")

    meta = json.loads(read(os.path.join(SITE_SRC, "examples.json")))
    copies = {f: read(os.path.join(EX, "copy", f))
              for f in sorted(os.listdir(os.path.join(EX, "copy")))}

    # the playground runs this exact function in the browser
    smoke = playground.translate(read(os.path.join(EX, "hello.cbl")))
    if not smoke["ok"] or "Hello, World!" not in smoke["rust"]:
        sys.exit("build_site: playground.translate(hello.cbl) failed: %r"
                 % smoke["error"])
    smoke = playground.translate(read(os.path.join(EX, "copytest.cbl")),
                                 copies)
    if not smoke["ok"]:
        sys.exit("build_site: playground COPY smoke test failed: %r"
                 % smoke["error"])

    if cf_exe:
        # the browser hands cobfront's JSON to the same function
        hello = os.path.join(EX, "hello.cbl")
        ast = json.dumps(cobol2rust.cobfront_json(hello, cf_exe))
        smoke = playground.translate(read(hello), None, ast)
        if not smoke["ok"] or "Hello, World!" not in smoke["rust"]:
            sys.exit("build_site: playground.translate(hello.cbl, ast) "
                     "failed: %r" % smoke["error"])

    names = sorted(f[:-4] for f in os.listdir(EX) if f.endswith(".cbl"))
    order = [k for k in meta if not k.startswith("_")]
    names.sort(key=lambda n: order.index(n) if n in order else len(order))
    examples = []
    for n in names:
        e = example(n, meta, rustc, cobc, copies)
        print("  %-14s golden=%-8s gnucobol=%s" % (
            n, e["golden"] or "-",
            e["gnucobol"]["verdict"] if e["gnucobol"] else "-"))
        examples.append(e)

    bad = [e["name"] for e in examples if e["golden"] in ("DIFF", "RUSTFAIL")]
    if bad:
        sys.exit("build_site: golden suite failed for: " + ", ".join(bad))

    au = audit(cobc, rustc)
    if au["live"] and any(r["verdict"] in ("DIFF", "RUSTFAIL")
                          for r in au["live"]):
        sys.exit("build_site: audit probes have a DIFF or RUSTFAIL")

    def count(key, val):
        return sum(1 for e in examples
                   if (e[key] if key == "golden" else
                       (e[key] or {}).get("verdict")) == val)

    live = au["live"] or []
    stats = {
        "version": cobol2rust.__version__,
        "compiler_lines": read(os.path.join(ROOT, "cobol2rust.py")).count("\n"),
        "examples": len(examples),
        "golden_pass": count("golden", "PASS") if rustc else None,
        "gnucobol_match": count("gnucobol", "MATCH") if cobc else None,
        "probes": len(live) or None,
        "probe_counts": {v: sum(1 for r in live if r["verdict"] == v)
                         for v in sorted({r["verdict"] for r in live})},
        "cobol_lines": sum(e["cobol_lines"] for e in examples),
        "rust_lines": sum(e["rust_lines"] for e in examples),
    }
    data = {
        "generated": datetime.datetime.now(datetime.timezone.utc)
                     .strftime("%Y-%m-%d %H:%M UTC"),
        "commit": git("rev-parse", "--short", "HEAD"),
        "tools": {"python": sys.version.split()[0],
                  "rustc": tool_version(["rustc", "--version"]) if rustc else None,
                  "cobc": tool_version(["cobc", "--version"]) if cobc else None},
        "stats": stats,
        "subset": supported_subset(),
        "audit": au,
        "cobfront": bool(cf_wasm),
        "front_end": "cobfront" if cf_exe else "built-in parser",
        "copies": copies,
        "prelude": split_rust(cobol2rust.compile_file(
            read(os.path.join(EX, "hello.cbl")))[0])[0],
        "examples": examples,
    }

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(SITE_SRC, OUT,
                    ignore=shutil.ignore_patterns("__pycache__", "examples.json"))
    os.makedirs(os.path.join(OUT, "data"))
    os.makedirs(os.path.join(OUT, "py"))
    shutil.copy(os.path.join(ROOT, "cobol2rust.py"), os.path.join(OUT, "py"))
    shutil.move(os.path.join(OUT, "playground.py"), os.path.join(OUT, "py"))
    if cf_wasm:
        shutil.copy(cf_wasm, os.path.join(OUT, "py", "cobfront.wasm"))
    with open(os.path.join(OUT, "data", "site.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"))
    with open(os.path.join(OUT, ".nojekyll"), "w"):
        pass
    print("build_site: %d examples (golden %s, GnuCOBOL %s), %s probes -> %s"
          % (len(examples), stats["golden_pass"], stats["gnucobol_match"],
             stats["probes"], os.path.relpath(OUT, ROOT)))


if __name__ == "__main__":
    main()
