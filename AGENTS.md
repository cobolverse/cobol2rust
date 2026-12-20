# AGENTS.md — cobol2rust maintenance guide for AI agents

You (an AI agent) may be asked to continue developing this COBOL→Rust
compiler. Read this file first, then ROADMAP.md for status.

## What this project is

`cobol2rust.py` (single file, stdlib only) compiles a subset of COBOL to
Rust source, then shells out to `rustc` for a native binary. It targets
batch-style procedural COBOL: WORKING-STORAGE data, arithmetic, string
verbs (incl. ON SIZE ERROR), control flow, tables (OCCURS/SEARCH/SORT),
sequential file I/O (line-based FD records via `__files` HashMap in the
generated main), PIC edit symbols at DISPLAY time, ACCEPT FROM DATE,
and COPY expansion. All roadmap milestones M0–M8 are complete; see
ROADMAP.md. `make_release.py` builds the standalone zip in `dist/`.
CI: `.github/workflows/ci.yml` runs `run_tests.py` on ubuntu + windows.

## Ground rules

1. **Never break the golden suite** (33 examples). Before any change run:
   ```bash
   python run_tests.py
   ```
   (from the project root; it compiles + runs every example in
   `examples/` and diffs stdout against `expected/<name>.txt`).
2. **One feature per change**, each with a new `examples/<name>.cbl`
   and `expected/<name>.txt`. Run the harness after each.
3. **No third-party Python deps.** rustc comes from the local toolchain:
   ```bash
   export PATH="$PWD/.cargo/bin:$PATH"
   rustup run stable-x86_64-pc-windows-gnu rustc -O build/x.rs -o build/x.exe
   ```
   (GNU toolchain — this box has no MSVC linker.)
4. **Keep the PC state-machine design.** Every statement compiles to a
   numbered block in `self.out` (`(id, comment, [lines])`); control flow
   is `pc = N;` assignments, never Rust `match`/`loop`. New block-shaped
   statements get ids via `_assign_one`; bodies are *lists* of stmt dicts
   (an `else` field containing a bare dict will crash id assignment).
5. **Desugar at parse time when possible.** EVALUATE is the model:
   `st_evaluate` returns nested `{"k":"if",...}` nodes, so codegen never
   learned a new keyword. Prefer this for new verbs (e.g. STRING →
   MOVE+COMPUTE sequences) unless the verb needs runtime state.

## Front ends: cobfront and the built-in parser

COBOL is read by [cobfront](https://github.com/cobolverse/cobfront), the parser
shared with ferrobol and crustsmith. `compile_path` runs `cobfront parse
--compact --ext cobol2rust` and `CobfrontParser` turns its JSON AST into
the same `items` / `conds` / `files` / `paragraphs` that `Parser` builds,
so CodeGen does not know which front end ran. The playground does the same
with cobfront's WebAssembly build (`compile_json`).

- **New syntax goes into cobfront** (an issue or PR there; cobol2rust-only
  syntax becomes an extension in its `cobol2rust` preset). Then map the new
  AST node in `CobfrontParser._st_<verb>` (or `_entry` for data), emitting
  the dict CodeGen already handles. Unsupported nodes raise `CobolError`
  naming the line, never a silent drop.
- `Parser` (the built-in parser) is the fallback when cobfront is not
  installed (`--parser legacy`). Keep the golden suite green with both: CI
  runs it twice. Before changing either, check that the generated Rust is
  identical for both on examples/ and on crustsmith `--compat cobol2rust`
  programs (2,400 of them were, at the switch).
- `tools/cobfront/Cargo.toml` pins the cobfront commit (`rev`), and cargo
  fetches it; `tools/get-cobfront.sh` builds it into `build/cobfront`. To pick
  up cobfront fixes, bump `rev` and run
  `cargo update -p cobfront --manifest-path tools/cobfront/Cargo.toml`.

## Architecture map (cobol2rust.py)

| Section | What to edit for |
|---|---|
| `STMT_KEYWORDS` | new statement words — **required** for `at_stmt_boundary()`; forgetting a word made DISPLAY swallow the next statement (the EVALUATE/WHEN bug) |
| `CobfrontParser` | cobfront JSON AST -> the parser dicts (`_entry`, `_cond`, `_st_*`) |
| `lex` / `TOKRE` | tokenization (built-in parser) |
| `Parser.parse_data_record` | DATA DIVISION levels, PIC, VALUE |
| `Parser.parse_item` / `parse_expr` | operands, literals (ZERO/SPACE/HIGH-VALUES), arithmetic |
| `Parser.parse_cond` / `parse_cond_clause` | IF/EVALUATE conditions |
| `Parser.st_*` | one handler per COBOL verb (dispatch: `st_` + keyword) |
| `CodeGen.assign_ids` / `_assign_one` | statement numbering, block bodies |
| `CodeGen.emit_stmt` | Rust emission per statement kind |
| `CodeGen.clause` / `cond` | condition → Rust bool (`AND`→`&&`, `OR`→`||`) |
| `CodeGen.expr` / `unify` / `conv` | type flow i64/f64/str, PIC conversion, pad_str |

## Conventions

- Numeric data: `i64` (fixed-point, scaled by PIC decimals); float
  literals `f64`; `unify()` promotes mixed arithmetic to f64. A COMPUTE
  with only `+ - *` takes the exact i128 path instead (`_exact_result`).
- STRING writes only the characters it transfers (`__string_into`); the
  rest of the receiver keeps its old contents.
- String data: Rust `String` fields, always space-**padded** to PIC X(n)
  via `pad_str()`; comparisons of padded strings must trim first
  (see how `clause()` handles str).
- COBOL semantics are display-oriented: PIC 9(3)V99 stores 12345 meaning
  123.45. Never "fix" this by switching to floats.
- Error messages: `CobolError(f"line {n}: ...")` with a `did you mean`
  suggestion where useful (`_suggest`).
- Statements that open/close blocks (IF, PERFORM) carry `closed` and
  their own end labels; flat statements just fall through to `ft`.

## Testing checklist for a new feature

1. `examples/<feat>.cbl` exercising the new verb (and its edge cases:
   empty input, max length, not-found).
2. `expected/<feat>.txt` — run the binary once, eyeball the output for
   COBOL correctness (trailing spaces! padded fields!), then save it.
3. `python run_tests.py` → all green.
4. Update ROADMAP.md: check the box, bump "Last verified".
5. Push — CI (`.github/workflows/ci.yml`) re-runs the whole suite on
   ubuntu-latest + windows-latest; keep `run_tests.py` platform-agnostic
   (no hardcoded `.exe`, no `\r\n` literals, goldens are LF via
   `.gitattributes`).

## Fuzz / differential testing (cobsmith + GnuCOBOL)

`fuzz_differential.py` is a broader test than the golden suite. It uses
`cobsmith` (`C:\git\cobsmith`, a random-but-structurally-valid COBOL program
generator) and runs each generated program two ways, then compares:

  * **Robustness gauntlet (hard gate).** cobol2rust must accept the program,
    `rustc` must compile the emitted Rust, and the binary must run to
    completion without panicking / non-zero exit / hanging. This catches
    codegen bugs the 30 golden examples never reach (e.g. the `pad_str`
    E0308 borrow error). **Bar: 100/100 green** (default seed count).
  * **Differential layer (correctness metric).** GnuCOBOL (`cobc -x`)
    compiles + runs the same program; stdout is compared after normalization
    (CRLF + trailing spaces dropped). cobol2rust is an *approximating subset*
    compiler, so mismatches are reported as a match-rate metric with a gap
    taxonomy (LINECOUNT / NUMERIC / OTHER), **not** as run failures. Pass
    `--strict-diff` to gate on them too.

```
python fuzz_differential.py                 # 100 seeds, auto-detect cobsmith + GnuCOBOL
python fuzz_differential.py --seeds 40      # robustness gate + differential metric
python fuzz_differential.py --no-diff       # robustness only (no GnuCOBOL needed)
python fuzz_differential.py --strict-diff   # also fail on stdout mismatches
```

GnuCOBOL is auto-detected (`--gnucobol DIR`, `cobc` on PATH, or a studio
sandbox download); if it is missing the suite degrades to robustness-only.
Current dominant gap class is **LINECOUNT** (control-flow divergence — one
implementation executed a paragraph / loop body the other did not); most
NUMERIC gaps are the known "integer DISPLAY does not zero-pad" convention
(see ROADMAP blockers), not bugs. Run this after any codegen / control-flow
change, and keep the robustness gauntlet green.

## Audit probes

`tests/audit/<ID>.cbl` holds one tiny program per feature ID of the
2026-12-11 feature audit; `python tools/audit_check.py` runs each through
cobol2rust and `cobc -x` and compares stdout (docs/AUDIT.md has the table).
A DIFF is a silently wrong result: fix it or make it a loud error.

## Pages site

`site/` (static HTML/CSS/JS) plus `tools/build_site.py`, which writes
`build/site/data/site.json` from a real build: generated Rust, rustc
output, GnuCOBOL's verdict per example, `audit_check.py --json`. Never
type a number into the page; add it to site.json. The playground runs
`site/playground.py` + `cobol2rust.py` in Pyodide, so the compiler must
keep importing cleanly with only the stdlib (no top-level subprocess
calls). New example? Give it a title and group in `site/examples.json`.

## PERFORM ranges

`ret_stack` holds `(return pc, end label of the range's last paragraph)`.
A paragraph's end label returns only if it matches the top entry, else it
falls into the next paragraph. Sections are paragraphs flagged `section`
whose range runs to the next section header (`CodeGen._range`).

## REDEFINES areas (M13)

`CodeGen._layout` gives every item `off`/`size`; a record that uses
REDEFINES becomes `self.areas[k]` and its items get `area = k`. Fields stay
typed; `ctx.__sync()` (top of the dispatch loop) encodes changed fields into
`__areaK` and decodes all of them. Code that writes an area's *bytes*
directly (group stores, `_area_store`) must call `ctx.__sync()` first and
`ctx.__decode()` after. A group check is `_is_area_group(g)` (type group
AND area), never `g.get("area")`: elementary fields carry `area` too.

## Common failure modes (seen before, don't repeat)

- New verb word missing from `STMT_KEYWORDS` → previous statement eats it.
- Block field (`then`/`else`/`body`) assigned a dict instead of a list →
  `TypeError` in `_assign_one` iterating dict keys.
- `parse_cond` returns a `cond` node; a single WHEN clause must still be
  wrapped: `{"k":"cond","clauses":[cmp],"ops":[]}` — bare `cmp` crashes
  `cond()` with KeyError.
- Emitted Rust can't contain COBOL words (`AND`, `OR`) — always map to
  `&&`/`||`.
- MSVC linker absent → always `rustup run stable-x86_64-pc-windows-gnu`.
- **Compound-statement id budget**: `_assign_one` consumes ONE id for the
  statement itself (`s["id"] = nid; nid += 1`). Extra inner labels must add
  `n-1`, not `n`. The THRU call-chain over-consumed by one → a label was
  never emitted → returns silently vanished.
- **Unemitted labels fail SILENTLY**: dispatch is `match pc { _ => break }`,
  so a bad jump exits the program with code 0 and truncated output. If a
  golden diff shows *missing* lines (not wrong lines), grep the generated
  `.rs` for the label the jump targets.
- Python f-strings: no nested f-strings with the same quote type — use
  `%`-formatting for generated Rust snippets (see INSPECT/UNSTRING codegen).
- `ctx` String fields are NOT Copy: never move them (`ctx.x = ctx.x` is a
  borrow error) — clone with `.to_string()` before transforming.
- `pad_str` takes `&str`: call `pad_str("", len)`, never `pad_str(String::new(), len)`,
  and borrow String *fields* too — `pad_str(&(ctx.field), len)`. `CodeGen.conv()`
  emits `pad_str(&({code}), …)` for the str→str MOVE path; passing an owned
  `String` field is an E0308 (cobsmith fuzz). Same for `pad_str(&__today(), …)`.
- SORT codegen uses `sort_by` (STABLE) — never `sort_unstable_by`, so equal
  elements keep input order. String elements are space-padded to their PIC
  width, so plain `a.cmp(b)` is already COBOL-correct; f64 needs
  `partial_cmp(...).unwrap()`. DESC = swap the operands, don't reverse the
  vec (reversing breaks stability).
- Codegen helpers must live on the CodeGen class only — a duplicate
  `_inspect_str` on Parser was dead code that masked a real lookup.
- After adding an example, `run_tests.py` reports NEW = FAIL until you
  eyeball the output and `--regen` the golden. Never leave NEW unverified.
- **Clause phrases need their own body parser**: ON/NOT ON SIZE ERROR and
  AT END bodies must stop at the statement's end keyword, a period, AND a
  following clause header (`NOT ON ...`) — `_parse_size_body` is the model.
  `_parse_block` either swallows the next clause or crashes in `parse_stmt`
  on the `NOT` token. Don't consume the trailing period in clause bodies.
- **File I/O plumbing**: FD registry is `Parser.files` keyed by UPPERCASE
  name; the record area is the 01 entry parsed right after the FD line
  (`_pending_fd` hook at the end of `parse_data_entry`). WRITE resolves
  record→file by item *identity* (`cand["rec"] is it`), not name equality.
  Runtime state lives in `__files` (see PRELUDE `__FileState`); dirty files
  are flushed on CLOSE, so a test that writes then reads must CLOSE first.
- The harness runs exes with cwd = project root, so FD paths in test
  examples must be relative to the root (use `build/...` paths).
- **I-O mode string**: OPEN stores `mode.lower()` — strip hyphens
  (`"I-O".lower()` = `"i-o"`), else the `read_existing` tuple and the
  READ match arm (`mode == "input" || mode == "io"`) never match. REWRITE
  replaces `lines[idx-1]`; with idx==0 (EXTEND/OUTPUT, no READ yet) it
  falls back to the last written line, so a write-then-rewrite round-trip
  works without a preceding READ.
- **AT END bare-paragraph form**: after `AT END`, if the next token is a
  word NOT in STMT_KEYWORDS it's a paragraph name (jump, no return),
  else it's a statement body. `_parse_size_body` must also stop at
  `NOT AT` (not just `NOT ON`) so `AT END ... NOT AT END ...` parses.
- parse_stmt dispatches by reflection: `getattr(self, "st_" + word)`.
  A new statement verb only needs the `st_<verb>` method (hyphens →
  underscores); no registration table to update.
- **`vec![expr; n]` takes a SEMICOLON** (Rust repeat syntax). A comma
  (`vec![dflt, n]`) silently builds a 2-element vector `[dflt, n]` —
  rustc accepts it, the table is wrong at runtime. Same in INITIALIZE
  and ctx render paths.
- **Subscript lvalues go through `store()`**: evaluate the RHS value
  FIRST, then `ctx.field.get_mut(i)` — evaluating inside the mutable
  borrow of ctx trips the borrow checker. Out-of-bounds reads are
  bounds-safe via `.get(i).unwrap_or(default)` (writes silently skip).
- Integer DISPLAY zero-pads to the PIC width (M6): `{:+0W}` signed /
  `{:0W}` unsigned; goldens encode the padded form — don't "unpad".
- **Baked control-flow exits are position bugs**: `_assign_one` gives
  `perform_varying.exit_id` / `perform_call` return addresses their
  PARSE-TIME next id. When the loop/PERFORM is the LAST statement of an
  IF then-branch, that id IS the else-branch label — the loop exit fell
  into the ELSE code and `PERFORM para` returned straight into it.
  `emit_stmts` retargets compound exits at EMIT time; any new compound
  stmt with a baked exit/return label MUST be in that retarget list
  (and `perform_call` must push the `ft` parameter, never `i + 1`).
  Symptom class: output has EXTRA lines / wrong branch taken (vs the
  "missing lines" silent-exit class above).
- `__trunc_f64`'s render precision must SHRINK with magnitude: f64
  carries ~16 significant digits, so a 6-digit float's repr noise sits
  at the 11th decimal — rendering dec+9 places prints the noise and
  truncates it away (-641223.928 -> .927). Hence `extra =
  (15 - idig - dec).clamp(1, 9)`; don't restore a constant 9.
- **`AT END` is a statement terminator**: `at_stmt_boundary` must stop
  before an `AT` + `END` pair, or the previous statement (DISPLAY,
  INITIALIZE, ...) swallows `AT` as a data name and `parse_stmt` then
  hits a bare `END` → "unsupported or unknown statement 'END'".
- **Clause-body labels ARE the body's first statement id**: in
  `_assign_one`, do `s["x_id"] = nid` then `nid = _assign_body(body, nid)`
  — never `nid += 1` first. Off-by-one jumps land on an unemitted label
  and the program exits silently with code 0 (same class as the THRU
  id-budget bug above).
- **OCCURS DEPENDING ON**: the Vec is allocated at MAX count; the odo
  variable guards every access (reads: `.filter(|_| i <= ctx.n)`,
  writes: `if i <= ctx.n`). Truncating the count hides entries (reads
  return the default) and extending reveals them again — that is the
  odotest golden's point, don't "optimize" it away.
- **Rust `else` chains**: build branch lists and `" else ".join(...)`;
  appending a trailing `"else "` string per branch leaves a dangling
  else → `expected '{', found ...` rustc error (hit this in SEARCH).
- SEARCH ALL codegens as a linear scan (entry-order first match);
  `KEY IS` parses like `WHERE`. Don't promise binary-search behavior.
- **Stray copybooks get globbed as tests**: `run_tests.py` tests every
  top-level `examples/*.cbl`. A member like `CUSTREC.cbl` must live in
  `examples/copy/` (a subdir), or it shows up as a NEW failing test with no
  golden. Also: when creating files via edit_file, use paths relative to the
  project root — a `cobol2rust/examples/x.cbl` prefix silently creates a
  nested `cobol2rust/` dir instead of landing in the real `examples/`.
- **PIC `.` is ambiguous**: a `.` in a PIC clause is either the implied
  decimal point (edit symbol) or the statement terminator. Resolve with
  same-line lookahead: treat it as part of the picture ONLY if another
  picture char (`num` or pic-word) follows it on the SAME line
  (`nx[2] == t[2]`). `read_pic` also refuses to cross line boundaries,
  so `PIC ZZ9.99.` followed by the next `01` entry on the next line is
  safe.
- **Edit pictures are DISPLAY-time only**: MOVE/COMPUTE store the raw
  numeric value; `parse_pic` strips insertion chars and maps `.`→`V`,
  `0`→`9` to compute type/len/dec, and keeps the raw picture in
  `picinfo["edit"]`. Codegen emits `__edit_fmt(value, "PIC")` only in
  DISPLAY. Do not try to make MOVE truncate into edit layout — that
  needs stored-picture semantics (OUT of scope v1).
- **Floating `$$`/`**` rule**: a run of ≥2 `$`/`*` floats (symbol goes
  left of the first significant digit; earlier slots blank for `$`,
  asterisks for `*`); a lone `$`/`*` is fixed. Zero values: `$`-runs
  blank out entirely, `*`-runs stay as check protection. Values that
  don't fit the integer slots keep the RIGHTMOST digits (overflow).
- **Data item type tags are `"i64"` / `"f64"` / `"str"`** (parse_pic maps
  int/float/str → those tags). A helper checking `dt == "float"` silently
  never matches — ROUNDED on float destinations was a no-op until fixed.
  Also: COBOL syntax is `COMPUTE x = expr ROUNDED` (ROUNDED follows the
  expression); `COMPUTE x ROUNDED = expr` is a parse error.
- **CLI `--run` splits `--rustc` on whitespace** (`args.rustc.split()`):
  a rustc path containing spaces must be quoted via the `COBOL2RUST_RUSTC`
  env var with a wrapper script, not passed inline. The generated program
  is `build/<out>.exe`; stdio is inherited so DISPLAY output goes straight
  to the terminal.
- **COPY member name regex**: `([A-Za-z][\w-]*)\.?` — do NOT put `.` inside
  the name char class (`[\w.-]*`), or `COPY CUSTREC.` captures the trailing
  dot and searches for `CUSTREC..cbl`.

## When blocked

Append the blocker to ROADMAP.md § Blockers with what you tried, then
move to the next unchecked item. The project is "done" when every
milestone except the stretch items is checked and `run_tests.py` is
green on the full example suite.
