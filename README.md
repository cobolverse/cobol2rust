# cobol2rust

A self-contained **COBOL → Rust compiler** in a single Python file (3.10+,
zero third-party dependencies). Compiles a useful subset of COBOL 85 to a
Rust program, which you then compile to a native binary with `rustc`.

**Website and in-browser playground: <https://cobolverse.github.io/cobol2rust/>**
(paste COBOL, get Rust; the compiler runs in your browser on Pyodide).

```console
$ python cobol2rust.py examples/hello.cbl -o build/hello.rs
compiled examples/hello.cbl -> build/hello.rs  (program HELLO)
next: rustc -O build/hello.rs -o build/hello.exe

$ rustc -O build/hello.rs -o build/hello.exe && build/hello.exe
Hello, World!
```

Or let the compiler drive rustc for you:

```console
$ python cobol2rust.py examples/payroll.cbl --run          # uses `rustc` from PATH
$ python cobol2rust.py prog.cbl --run --rustc "rustup run stable rustc"   # custom
```

## CLI

| Flag | Meaning |
|---|---|
| `source` | COBOL source file (`.cbl`/`.cob`, fixed-format) |
| `-o PATH`, `--output PATH` | where to write the generated `.rs` (default: beside the source) |
| `--emit-rs` | write the `.rs` and stop (the default; explicit form) |
| `--run` | after emitting, compile with rustc and run the program |
| `--rustc CMD` | rustc command line for `--run` (default `$COBOL2RUST_RUSTC` or `rustc`; whitespace-split, so wrapper commands work) |
| `--parser auto\|cobfront\|legacy` | front end (default `$COBOL2RUST_PARSER` or `auto`: cobfront when it is installed, else the built-in parser) |
| `--backend auto\|classic\|machine` | code generator (default `$COBOL2RUST_BACKEND` or `auto`: machine when there are several source files, several programs (nested ones too), a LINKAGE SECTION or PROCEDURE DIVISION USING, or `--entry`; classic otherwise) |
| `--entry NAME` | machine backend: the program (or `AS` name) the run starts in |
| `-I DIR` | another directory to search for COPY members (repeatable) |
| `--static-call` | machine backend: a `CALL "name"` that names no COBOL program in the run unit calls the C function `name`, as `cobc -fstatic-call` does (also `*> cobc: -fstatic-call` on a file's first line) |
| `--trace` | classic backend: the program records its run for [cobrewind](https://github.com/iladin/cobrewind), the time-travel debugger, when `COBREWIND_TRACE` names a file; also writes `<output>.rewind.json` |
| `--version` | print version |

### Machine backend: several programs, one binary

`--backend machine` compiles programs that CALL each other, from one file
or several, into one Rust program. It keeps every data item in one byte
array laid out the way GnuCOBOL lays it out (DISPLAY, COMP-3, big-endian
BINARY, native COMP-5, EXTERNAL records, LOCAL-STORAGE frames on a stack),
so programs that pass records BY REFERENCE and REDEFINE them freely behave
as they do under `cobc`. It needs cobfront. It exists to run what
[cobolc](https://github.com/cobolverse/cobolc) emits for C programs:

```console
$ c2cob -S hello.c -o hello.cob
$ python cobol2rust.py hello.cob runtime/core.cob runtime/libcobolc.cob \
      runtime/softfloat.cob -I runtime --entry cobolc_start -o hello.rs
$ rustc -O hello.rs && ./hello
```

ROADMAP.md (M15) lists what it does not do yet; for one program that uses
files, SORT or UNSTRING, the classic backend is still the default. A source
with nested programs, or a subprogram that takes parameters (LINKAGE SECTION,
PROCEDURE DIVISION USING), gets the machine backend without `--backend`: the
classic backend builds one main program only.

### Front end: cobfront

cobol2rust reads COBOL with [cobfront](https://github.com/cobolverse/cobfront),
the COBOL parser it shares with ferrobol and crustsmith (source formats,
`COPY ... REPLACING`, `REPLACE`, the whole grammar), checked token for token
against `cobc -E`. cobol2rust.py runs `cobfront parse --ext cobol2rust` and
turns its JSON AST into its own (`CobfrontParser`); Python stays stdlib-only.
`--ext cobol2rust` turns on cobol2rust's own syntax (`--` comments, `!=`,
`WHEN a ALSO b`, `AT END para`, `SEARCH ... WHERE`, lines past column 72).

```
tools/get-cobfront.sh          # cargo fetches the commit pinned in tools/cobfront/Cargo.toml; builds it into build/cobfront
```

cobol2rust.py looks for it in `$COBOL2RUST_COBFRONT`, on `PATH`, in
`build/cobfront/`, then in a `../cobfront` checkout. Without it, the
built-in parser (`--parser legacy`) still works: it reads every example and
generates the same Rust, but rejects free format, continuation lines, `D`
lines, abbreviated conditions and `REPLACING` (docs/AUDIT.md).

COPY members are found in `copy/`, the source directory, and `copylib/`
(`.cbl`/`.cob`, and with cobfront `.cpy` too).

### Recording a run: `--trace` (cobrewind)

`--trace` builds a program that can record itself for
[cobrewind](https://github.com/iladin/cobrewind), a time-travel debugger.
With `COBREWIND_TRACE=<file>` set, the program writes one JSON line per
statement it runs: the block id, the PERFORM depth, every field the statement
changed (new value as text; a REDEFINES record's bytes as hex) and what it
DISPLAYed. Without the variable it runs as a normal build.
`<output>.rewind.json` maps block ids to source lines and paragraphs and
holds every data item's byte layout. Classic backend only so far;
`COBREWIND_MAX_STEPS` (default 5,000,000) caps a trace.

```console
$ python cobol2rust.py --trace examples/payroll.cbl -o build/payroll.rs
$ rustc -O build/payroll.rs -o build/payroll
$ COBREWIND_TRACE=build/payroll.trace build/payroll
$ head -3 build/payroll.trace
{"t":"hdr","v":1,"prog":"PAYROLL"}
{"t":"init","w":[[0,"0"],[1,"alice     "],...]}
{"t":"s","pc":0,"d":0,"w":[[1,"ACME CORP "]]}
```

`python tools/trace_check.py` checks every example this way (CI runs it).

## Supported subset

| Area | Supported |
|---|---|
| **Division structure** | IDENTIFICATION, ENVIRONMENT, DATA (WORKING-STORAGE/LOCAL-STORAGE), PROCEDURE; period-scoped blocks |
| **Data** | `01`–`49` level records, group items (also as tables: `OCCURS` on a group makes each field a table, and `ENT(I)` moves, initializes, displays and searches a whole element), `77`, numeric/alphabetic pictures incl. `V`, `S`, repetition counts and edit symbols, `VALUE` clauses |
| **Arithmetic** | `ADD`/`SUBTRACT` (TO & FROM), `MULTIPLY`, `DIVIDE` (GIVING/REMAINDER), `COMPUTE` with `+ - * /`, parentheses, unary minus |
| **MOVE** | single, broadcast (`MOVE ZEROS TO ...`), multi-item; truncation of overlong literals into `PIC X` fields |
| **Conditionals** | `IF/ELSE IF/ELSE`, `EVALUATE` (TRUE/FALSE, expr & value forms, `ALSO`, `THRU`, `OTHER`), relational & boolean operators (`IS GREATER THAN`, `AND/OR/NOT`) |
| **REDEFINES** | elementary, group, table (OCCURS) and 01-level overlays with a byte-exact image: PIC X, zoned DISPLAY numerics (overpunch sign) and COMP-3 |
| **Level 88** | condition names with values, lists and `THRU` ranges; `IF cond`, `SET cond TO TRUE/FALSE` |
| **Control flow** | PROCEDURE DIVISION `SECTION`s, `PERFORM para[ THRU]` (also `UNTIL`/`VARYING`/`n TIMES` out of line), `EXIT SECTION/PARAGRAPH`, `GOBACK`, `PERFORM ... TIMES`, `PERFORM VARYING ... FROM ... BY ... UNTIL`, `WITH TEST BEFORE/AFTER`, `GO TO`, `STOP RUN`, `CONTINUE`, `EXIT` |
| **String verbs** | `STRING ... DELIMITED BY ... INTO ... SIZE`, `UNSTRING ... DELIMITED BY ... INTO ... COUNT IN/COUNTS IN`, `INSPECT TALLYING/REPLACING ALL/FIRST/LEADING/TRAILING`, ON/NOT ON SIZE ERROR, reference modification `X(start:len)` with variable start and length (alphanumeric items, as sender and receiver) |
| **Tables** | `OCCURS n`, `OCCURS n TO m DEPENDING ON var`, subscripting (bounds-safe), `SET index TO n`, index arithmetic, `SEARCH`/`SEARCH ALL` (linear scan), `AT END`, `SORT tbl [ASCENDING\|DESCENDING]` (stable in-memory sort of a flat table; int/float/string elements) |
| **File I/O** | `FD` + `VALUE OF FILE-ID`, line-based sequential files via `std::fs`: `OPEN INPUT/OUTPUT/I-O/EXTEND`, `READ ... INTO ... AT END/NOT AT END` (inline or paragraph), `WRITE`, `REWRITE`, `CLOSE` |
| **Misc** | `DISPLAY` (numeric formatting per PIC, string padding), **PIC edit symbols** `, . $ * + - B 0 Z` (Z suppression, floating `$$`/`**`, conditional commas, sign slots), `ACCEPT ... FROM DATE` (YYYYMMDD), `COPY` (textual), `RETURN-CODE` (the exit status), `INITIALIZE`, `ZERO/SPACE/HIGH-VALUES/LOW-VALUES` literals |
| **Codegen style** | Every statement is a numbered step in a PC state machine — no Rust control flow, so COBOL `GO TO`/`PERFORM THRU` semantics are exact |

### Explicit non-goals (v1)

- CICS/DB2/SQL embedded, REPORT WRITER, `MERGE` and file-based
  `SORT ... USING/GIVING` (in-memory `SORT` of flat tables is supported)
- dynamic `CALL`; `CALL` of a C function only in the machine backend with `--static-call`
- ANSI-74 vs ANSI-85 dialect switching, threads, free-format source
- stored edit pictures on `MOVE` (editing is DISPLAY-time only)

## Testing

```
python run_tests.py            # compile+run every examples/*.cbl, diff vs expected/
python run_tests.py hello      # one test
python run_tests.py --regen    # rewrite expected/*.txt after eyeballing output
```

Goldens live in `expected/`. A status of `NEW` means "no golden yet" and
counts as a failure until regenerated.

## Website

`site/` is the GitHub Pages site. `python tools/build_site.py` builds it into
`build/site/`: it translates every example, compiles and runs the Rust,
runs GnuCOBOL on the same sources and the audit probes (when `rustc` and
`cobc` are on PATH), and writes what it measured to `data/site.json`, so
the site states nothing CI did not check. `.github/workflows/pages.yml`
runs it with `--strict` on every pull request and deploys from `main`.
The playground runs cobol2rust.py in Pyodide and cobfront's WebAssembly
build (`tools/get-cobfront.sh --wasm`) as its front end, so the browser
reads COBOL exactly as the command line does.
Preview: `python -m http.server -d build/site`.

## Layout

```
cobol2rust.py    the compiler (single file)
run_tests.py     golden-file harness
examples/        sample programs, one feature area each
examples/copy/   COPY members (subdir so they aren't globbed as tests)
expected/        golden stdout per example
site/            the Pages site (tools/build_site.py builds it into build/site/)
ROADMAP.md       milestones & status
AGENTS.md        maintainer notes, codegen patterns, known pitfalls
```

## Notes & limitations

- Fixed-format source only; comments in column 7 (`*` or `/`).
- Files are line-based text records (`std::fs` lines); no record blocking, no variable-length segments.
- `SEARCH ALL` performs a linear scan (first match in entry order), not binary search.
- Division by zero panics with a message (same observable behavior as a COBOL run abort).
- The generated Rust is plain `fn main()` + a `__Ctx` struct; inspect `build/*.rs` to see exactly what your COBOL became.
