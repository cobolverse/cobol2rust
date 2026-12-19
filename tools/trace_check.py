#!/usr/bin/env python3
"""Check --trace builds (the run log cobrewind replays) on every example.

For each examples/<name>.cbl with a golden in expected/:
  * compile it with --trace and rustc;
  * run it with COBREWIND_TRACE unset: stdout must match the golden
    (a --trace build behaves like a normal one);
  * run it again with COBREWIND_TRACE set: stdout must still match, the
    trace must be well-formed JSON lines (hdr, init, s..., end), every
    block id and slot index must be in <name>.rewind.json, and the
    DISPLAY text recorded per statement must add up to stdout.

  python tools/trace_check.py            # all examples
  python tools/trace_check.py payroll    # some of them
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build", "trace")


def rustc():
    return os.environ.get("COBOL2RUST_RUSTC", "rustc").split()


def check(name):
    src = os.path.join("examples", name + ".cbl")
    golden = open(os.path.join(ROOT, "expected", name + ".txt"),
                  encoding="utf-8").read()
    rs = os.path.join(OUT, name + ".rs")
    exe = os.path.join(OUT, name + (".exe" if os.name == "nt" else ""))
    r = subprocess.run([sys.executable, "cobol2rust.py", "--trace", src,
                        "-o", rs], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        return f"compile: {r.stderr.strip()[-300:]}"
    r = subprocess.run(rustc() + ["-O", rs, "-o", exe], cwd=ROOT,
                       capture_output=True, text=True)
    if r.returncode:
        return f"rustc: {r.stderr.strip()[-300:]}"
    env = dict(os.environ)
    env.pop("COBREWIND_TRACE", None)
    plain = subprocess.run([exe], cwd=ROOT, capture_output=True, text=True,
                           timeout=20, env=env, stdin=subprocess.DEVNULL)
    if plain.stdout.replace("\r\n", "\n") != golden:
        return "stdout differs from the golden without tracing"
    trace = os.path.join(OUT, name + ".trace")
    env["COBREWIND_TRACE"] = trace
    traced = subprocess.run([exe], cwd=ROOT, capture_output=True, text=True,
                            timeout=20, env=env, stdin=subprocess.DEVNULL)
    if traced.stdout.replace("\r\n", "\n") != golden:
        return "stdout differs from the golden while tracing"
    syms = json.load(open(os.path.join(OUT, name + ".rewind.json"),
                          encoding="utf-8"))
    nslots = len(syms["slots"])
    recs = [json.loads(ln) for ln in open(trace, encoding="utf-8")]
    if [r["t"] for r in recs[:2]] != ["hdr", "init"]:
        return "trace does not start with hdr, init"
    if recs[-1]["t"] != "end":
        return f"trace ends with {recs[-1]['t']!r}, not end"
    if len(recs[1]["w"]) != nslots:
        return "init does not give every slot"
    said = []
    for r in recs[2:-1]:
        if r["t"] != "s":
            return f"unexpected record {r['t']!r}"
        if str(r["pc"]) not in syms["blocks"]:
            return f"block {r['pc']} is not in the symbol map"
        if any(not 0 <= i < nslots for i, _ in r["w"]):
            return "slot index out of range"
        said.append(r.get("o", ""))
    if "".join(said) != golden:
        return "recorded DISPLAY text does not add up to stdout"
    if traced.returncode != plain.returncode or \
            recs[-1]["rc"] != plain.returncode:
        return "exit status differs"
    return None


def main(argv):
    os.makedirs(OUT, exist_ok=True)
    names = argv or sorted(
        f[:-4] for f in os.listdir(os.path.join(ROOT, "examples"))
        if f.endswith(".cbl")
        and os.path.exists(os.path.join(ROOT, "expected", f[:-4] + ".txt")))
    bad = 0
    for n in names:
        err = check(n)
        print(f"[{'FAIL' if err else ' OK '}] {n}" + (f": {err}" if err else ""))
        bad += bool(err)
    print(f"\n{len(names) - bad}/{len(names)} traced runs check out")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
