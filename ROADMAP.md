# cobol2rust — Project Roadmap & Schedule

> Goal: a self-contained COBOL→Rust compiler (single Python file, no deps)
> that compiles a useful subset of COBOL 85/2002 to native Rust binaries.

## Current status: M12 audit follow-up COMPLETE (PRs #2, #3 merged) -- v0.3.0 ✅; M13 REDEFINES in review; M15 machine backend in review

M13 (2026-12-13, issue #1): REDEFINES via byte storage, see the M13
section below. Golden suite 39/39; audit probes D07/D08 MATCH.

M12 (2026-12-12/13, issue #1, PR #2 + stacked PR #3): sections,
PERFORM ... THRU ranges (ret_stack range-end semantics), level-88
condition names, figurative-constant fills, INSPECT LEADING, group-item
MOVE/DISPLAY/INITIALIZE + multiple FILLERs (v0.2.1), numeric<->alnum
MOVE fixes, and *named* REDEFINES / SD / file-SORT rejections that point
at `crustsmith --compat cobol2rust`.

Last verified (2026-12-13, this tree, Windows + GnuCOBOL 3.1.2):
- golden suite **38/38 green** (`python run_tests.py`; CI runs it on
  ubuntu-latest and windows-latest for every push/PR)
- audit probes (`python tools/audit_check.py`, docs/AUDIT.md):
  **39/39 -- 17 MATCH, 21 loud REJECTED, 1 KNOWN-DIFF (A11 division),
  0 DIFF/RUSTFAIL** vs GnuCOBOL; the probes are the standing regression
  gate for every audit unlock
- cobsmith fuzz gauntlet seeds 1-1600: **robustness 1600/1600**,
  **stdout match vs GnuCOBOL 1598/1600 (99.88%)** -- the two DIFFs are
  the documented M10 divergences (seed 763 division-boundary precision,
  seed 1567 out-of-bounds read; decision record below). Re-verified
  after the M12 review fixes (997ad5a): identical to the pre-fix run,
  so the fixes are regression-free. (An earlier "1599/1600" headline
  above was stale -- both known gaps were present, hence 1598.)
- crustsmith `--compat cobol2rust`: **100/100** generated programs
  (seeds 424242-424341, `--check` clean) transpile with zero failures
- release zip `dist/cobol2rust-0.3.0.zip` smoke-tested from a fresh
  extract; it now also bundles `tools/audit_check.py` + `tests/audit/`
  so the probe gate travels with the release (the probe oracle still
  needs GnuCOBOL on PATH)

The golden suite covers arithmetic (ROUNDED, ON SIZE ERROR, DIVIDE
GIVING/REMAINDER, divprec), tables (OCCURS/subscripting/SET/INITIALIZE),
file I/O (FD/OPEN/WRITE/READ/REWRITE/EXTEND/AT END), PIC EDIT formatting,
EVALUATE, PERFORM/GO TO/THRU, level 88, ACCEPT/COPY/INSPECT/STRING --
`expected/` + `run_tests.py` are authoritative.

All roadmap milestones are checked. The project is COMPLETE per the
done-criteria in AGENTS.md § When blocked (stretch items documented as
out of scope). Future work = new milestones, not open items.

CI: `.github/workflows/ci.yml` runs the golden suite on `ubuntu-latest`
and `windows-latest` for every push/PR to `main`.

## Milestones

### M0 — Core language (DONE ✅)
- [x] Lexer for fixed-format COBOL, comments, string literals
- [x] Data Division: 01/05-level records, groups, 77-level items,
      PIC 9/99V99/X, VALUE clauses, unqualified-name resolution
- [x] Arithmetic: ADD/SUBTRACT (TO & FROM forms), MULTIPLY, DIVIDE,
      COMPUTE (=, +, -, *, /, parentheses, unary minus)
- [x] MOVE (single/broadcast/multi), SET, INITIALIZE
- [x] DISPLAY (numeric formatting per PIC, string padding)
- [x] IF/ELSE IF/ELSE, END-IF, period-terminated blocks
- [x] PERFORM para, PERFORM ... UNTIL, GO TO, STOP RUN, CONTINUE, EXIT
- [x] Conditional expressions: IS/=/NOT, AND/OR/NOT, parenthesized conds
- [x] EVALUATE (TRUE form, expr form, THRU, ALSO, OTHER, relational words)
- [x] PC state-machine codegen (no Rust control flow — every stmt is a
      numbered block, jumps are `pc = N`)

### M1 — Correctness & infrastructure (DONE ✅)
- [x] Golden-file test harness (`run_tests.py` compiles+runs all examples,
      diffs against `expected/*.txt`; status NEW = FAIL so unverified
      examples can never hide)
- [x] String comparisons in IF (`IF NAME = "ACME"`, IS EQUAL TO —
      scmp space-padded compare, verified strtest)
- [x] ROUNDED semantics on ADD/SUBTRACT/MULTIPLY/DIVIDE/COMPUTE — round
      half away from zero to the destination's precision BEFORE storing
      (`_apply_rounded` wraps the value; verified roundedtest: 10/3→3.33,
      3.5→4 int, -7/3→-2.3, vs 3.33333/3 unrounded)
- [x] Sign handling: PIC S9v9 verified (negative values store/display with
      `-`, roundedtest WS-S); trailing external SIGN clause on DISPLAY is
      OUT of scope (rare dialect feature)
- [x] Better error messages (line numbers on most diagnostics; the rest are
      acceptable for v1)
- [x] Edge cases: zero-divide (panics w/ message), truncation (verified sizetest)

### M2 — Control flow completion
- [x] PERFORM ... TIMES n (inline + paragraph forms, verified timestest)
- [x] PERFORM VARYING i FROM a BY b UNTIL c (init-once fix + own check at step label, verified varyingtest: forward, negative step)
- [x] EVALUATE FALSE (every WHEN clause wrapped in NOT, verified evalfalse)
- [x] PERFORM WITH TEST BEFORE/AFTER (UNTIL + VARYING variants,
      verified testafter: body runs once even when cond already true)
- [x] PERFORM para THRU para (call-chain desugar, verified thru)
- [x] NOT ... END-PERFORM — OUT of scope, documented (inline END-PERFORM
      works; the scoped-exit variant is not standard COBOL 85 and adds no
      capability the PC state machine needs)

### M3 — String verbs (DONE ✅)
- [x] STRING a DELIMITED BY ... INTO b (SIZE / literal / SPACE delimiters)
- [x] STRING/UNSTRING **ON SIZE ERROR / NOT ON SIZE ERROR** (either or both,
      overflow = result longer than dest / more parts than receivers;
      verified sizetest: ovf1+AAAAA / ok1+abcd / uovf / uok)
- [x] UNSTRING ... INTO ... DELIMITED BY ... (COUNT IN n + COUNTS IN n
      per-dest counts, verified countstest)
- [x] INSPECT TALLYING/REPLACING, ALL/FIRST/LEADING/TRAILING scopes
      (verified inspecttest: tally=3, replace-all, replace-first)
- [x] String comparison ops: IS GREATER THAN / LESS THAN on PIC X (scmp runtime helper, space-padded)
- [x] MOVE of literals longer than field: **truncation verified** (pad_str
      takes first N chars — sizetest: MOVE "TRUNCATED" TO PIC X(3) → TRU)

### M4 — File I/O (sequential) — line-based records via std::fs
- [x] FD entries: VALUE OF FILE-ID [IS] "path" (before or after the record
      entry; default <name>.dat), RECORDING MODE accepted+ignored, FILE SECTION skipped
- [x] OPEN INPUT / OUTPUT / I-O / EXTEND (mode word before file name(s),
      comma lists, trailing mode suffix on CLOSE)
- [x] READ file INTO rec AT END <stmts> END-READ (inline AT END block;
      paragraph form not yet)
- [x] WRITE rec (record must belong to an FD; truncated to record length,
      trailing spaces trimmed; FROM not yet)
- [x] CLOSE (flushes dirty files: join lines + trailing newline)
- [x] EOF handling: AT END fires when idx >= lines.len() (verified filetest:
      write 2 lines, close, reopen input, read 2, 3rd read → AT END)
- [x] EXTEND append-verify (verified extendtest: OUTPUT "one", EXTEND
      "two"+"three", reread all 3; GO TO inside AT END block works)
- [x] REWRITE rec (replaces lines[idx-1] in I-O/EXTEND/OUTPUT files;
      idx==0 falls back to last written line; verified rewritetest)
- [x] NOT AT END clause after AT END body (verified notendtest)
- [x] READ ... AT END <paragraph-name> legacy form (bare para name after
      AT END when not a statement keyword -> jump, no return; verified
      endparatest)

### M5 — Tables & indexes
- [x] OCCURS n [TIMES] (fixed tables → indexed Vec in __Ctx, INITIALIZE)
- [x] OCCURS n TO m DEPENDING ON var (vec allocated at max; reads/writes
      guarded against runtime count via `.filter`/`if` — verified odotest)
- [x] Subscripting: TBL(I), TBL(var), bounds-safe (.get + default)
- [x] SET index TO n / index arithmetic (ADD/SUBTRACT/COMPUTE on index vars)
- [x] SEARCH / SEARCH ALL (linear-scan codegen: VARYING idx, WHERE,
      WHEN clauses, AT END; verified searchtest — entry-order scan)

### M6 — Numeric editing & misc
- [x] PIC editing symbols: , . $ * + - B 0 Z — parse_pic detects edit
      pictures (raw form kept in picinfo["edit"]); DISPLAY routes them
      through runtime `__edit_fmt(v, pic)`: Z suppression, floating $$/**
      runs, fixed $/*, conditional commas, . decimal point, B blanks,
      +/- sign slots; verified edittest
- [x] FROM DATE (ACCEPT) — `__today()` Hinnant date → YYYYMMDD into PIC 9
      or padded PIC X field; verified accepttest
- [x] Fixed-width numeric truncation on store (GnuCOBOL semantics) —
      conv() keeps only the low-order PIC digits (unsigned fields drop
      the sign); floats truncate at the implied decimal point; edit
      PICs excluded (formatted at DISPLAY time). GC-verified via
      probes: payroll, stress, editmisc, roundedtest
- [x] DISPLAY zero-pad convention — integer PICs pad to width
      ({:0W}), signed ints/floats show +/- ({:+0W}); 13 goldens
      regenerated; fuzz match 25% -> 50% over 100 seeds
- [x] All former known gaps closed (M9): X-field DISPLAY keeps full
      width (GC parity); INSPECT REPLACING FIRST matches GC; edit-PIC
      overflow truncates like GC ($$$9.99 + 1234.56 -> $234.56, 459/459
      edit-PIC matrix); ACCEPT FROM DATE decomposes year/month/day
      like GC
- [x] CALL "C" passthrough — OUT of scope, documented (see non-goals;
      dynamic/interprogram CALL is not supported in v1)
- [x] COPY replacement (textual, simple) — `COPY name.` line expanded from
      `copy/`, base dir, or `copylib/` (.cbl/.cob), recursive depth 8;
      verified copytest
- [x] REPORT Writer / SORT (explicitly OUT of scope, documented —
      see "Explicit non-goals (v1)" below)

### M7 — Packaging (DONE ✅)
- [x] `cobol2rust` CLI: compile, --emit-rs, --run, -o (+ --rustc for
      custom rustc command lines; $COBOL2RUST_RUSTC env supported)
- [x] README with supported-subset table
- [x] AGENTS.md for AI-agent maintenance (codegen patterns + pitfalls)
- [x] Single-file release zip: `make_release.py` → dist/cobol2rust-<ver>.zip
      (compiler + harness + examples + goldens + docs; smoke-tested)

### M8 — In-memory SORT (DONE ✅)
- [x] `SORT tbl [ASCENDING|DESCENDING]` — stable in-memory sort of a flat
      OCCURS table (int/float/string elements), codegen'd to Rust
      `sort_by` (`b.cmp(a)` for DESC, `partial_cmp` for f64). Verified
      sorttest (DESC int, ASC string, ASC 9V9 float).
- [x] Clear diagnostics for the unsupported forms: non-table target,
      `SORT ... KEY` (needs group-item OCCURS / record tables), and
      `SORT ... USING/GIVING` (file-to-file sort).
- [x] `run_tests.py` made platform-agnostic (no `.exe` suffix off Windows,
      `rustc` from PATH on CI) so the same harness runs in GitHub Actions.

### M9 — GnuCOBOL parity gauntlet (DONE ✅)
- [x] Edit-PIC matrix vs GnuCOBOL **459/459** — floating `$` anchor in
      character space (comma positions, fs=0 drops the leading digit),
      store-time truncation for edit PICs, representation-error-proof
      float truncation
- [x] INSPECT TALLYING promotes i64 counts to f64 for float counters
      (was E0277 `f64 + i64` in generated Rust)
- [x] X-field DISPLAY at full width (GC keeps padding); goldens
      regenerated
- [x] `__trunc_f64` magnitude-aware noise rounding: the extra-digit
      render count shrinks with the integer-part size, so 6-7 digit
      values no longer truncate their own repr noise
      (-641223.928 -> .927 fixed)
- [x] Control-flow exits retargeted at emit time: a PERFORM VARYING or
      PERFORM paragraph that is the LAST statement of an IF branch now
      exits/returns past END-IF instead of falling into / returning to
      the ELSE code (two distinct baked-id bugs)
- [x] `ifperform` golden locks all three M9 fixes against GnuCOBOL
- Result: differential stdout match vs GnuCOBOL went ~50% -> 94% ->
  **100/100** over the cobsmith fuzz gauntlet

### M10 — 400-seed parity: DIVIDE...REMAINDER semantics (DONE ✅)
- [x] Widened the differential gauntlet from 100 to **400** seeds:
      4 tail mismatches found (seeds 241, 251, 262, 330) — all ONE
      root cause
- [x] Root cause: GnuCOBOL computes `DIVIDE ... GIVING q REMAINDER r`
      as `r = dividend − divisor × Q′` where `Q′` is the quotient
      truncated to the **GIVING field's decimal scale d** (before
      overflow digit-truncation of the stored quotient) — equivalently
      `(dividend·10^d mod divisor) / 10^d` — NOT the plain integer
      remainder. Pinned by microtests: `2/3 GIVING 9(2)V9 REMAINDER
      9(3)V99` -> R=0.20 (not 2); `50661/5 GIVING 9(2)V9` stores 32.2
      but R=0.00 (remainder uses the pre-overflow quotient 10132.2);
      aliased GIVING/REMAINDER field -> remainder store wins (0.01)
- [x] Codegen emits the scale-aware remainder; integer GIVING (d=0)
      keeps the exact old `a % b` path (verified identical semantics)
- [x] New golden `divideremtest` (suite 31/31) locks the semantics;
      output byte-identical vs GnuCOBOL 3.1.2 (modulo CRLF)
- [x] Gotcha recorded: `RF` is a reserved word for GnuCOBOL's parser
      (every line using it fails to compile); the golden test uses `RM`.
      Our compiler accepts RF as a data name — noted, fuzzer never
      emits it
- Result: **400/400** differential match + robustness (was 396/400)
- [x] Gauntlet widened to **800 seeds** (401-800 fresh): **399/400** --
      one NUMERIC gap, seed 763, fully root-caused (below)
- [x] Gauntlet widened again to **1200 seeds** (801-1200 fresh): found
      seed 1085 -- `DIVIDE ... GIVING` **aliasing the dividend** stored
      the quotient before the REMAINDER was computed, clobbering the
      dividend (`DIVIDE NAW65 BY 8944 GIVING NAW65 REMAINDER FAX49`:
      ours R=0, GC R=60.30). Fixed by computing the remainder into a
      temporary before the quotient store (GnuCOBOL computes both
      results from the original operands, stores quotient then
      remainder). divideremtest cases 8-9 pin it. Post-fix re-verification:
      1-400: 400/400, 401-800: 399/400, 801-1200: 400/400
      -> **1199/1200 overall (99.92%)**, robustness 1200/1200

### Post-M10 fix (2026-12-11): group-item support + FILLER

Reported issue: "cobol2rust will reject almost every real program --
it refuses moving a whole group item, and it treats a second FILLER
in a group as a duplicate name." Both reproduced verbatim and fixed:

- **FILLER**: the parser registered each FILLER under its literal name
  (`REC-FILLER`), so a second FILLER under the same parent hit the
  duplicate-item check. FILLER is not a referenceable name in COBOL:
  the parser now gives each FILLER a unique internal name
  (`FILLER-001`, ...) and CodeGen keeps it out of the name tables --
  FILLER references stay "unknown data item" errors, but every FILLER
  gets storage, VALUE initialisation, and partakes in group MOVE /
  DISPLAY / INITIALIZE like any other elementary field.
- **Group items**: MOVE / DISPLAY / INITIALIZE accepted only
  elementary operands (the generic `item()` accessor raised on every
  group reference). Groups now have first-class handling:
  - `MOVE group TO group` copies the elementary fields pairwise in
    declaration order through the normal store conversion (`conv()`),
    exact for same-layout groups (the common record-move case).
    Physical byte-overlay of differently-shaped groups is not
    modelled: a field-count mismatch is a loud compile error, never
    silent truncation. Fixed-size OCCURS leaves inside a moved group
    clone when size and type match; anything else is a loud error.
  - `DISPLAY group` concatenates the elementary fields' images in
    declaration order (GnuCOBOL shows the physical record image,
    FILLER contents included). Groups containing OCCURS tables are a
    loud error (no single display image).
  - `INITIALIZE group` resets every elementary field (OCCURS leaves
    re-vec'd), reusing the per-field INITIALIZE semantics.
  - Parser: each item now records its ancestor chain (`parents`), and
    77-level items are record-independent (never group members, never
    name-prefixed by an enclosing group) -- previously a 77 declared
    between group entries was silently adopted into the group's name
    space.
  - Still rejected (unchanged): group operands in arithmetic, STRING,
    UNSTRING, INSPECT, SET and other value contexts -- a group has no
    single value there, matching COBOL validity rules.

Verification: `examples/grouptest.cbl` (group MOVE with mixed
elementary fields, DISPLAY of a whole group, INITIALIZE of a group,
multiple FILLERs) produces **byte-identical stdout to GnuCOBOL
3.1.2**; golden suite 33/33; full 1600-seed differential gauntlet
re-run post-fix: robustness 1600/1600, stdout 1599/1600 -- the same
two known M10 divergences (763, 1567), no new gaps.

### M12 — Audit follow-up, issue #1 (DONE ✅)
- [x] PROCEDURE DIVISION SECTIONs; PERFORM / GO TO / THRU take section names
- [x] PERFORM-range semantics: a PERFORM pushes (return, end of the range's
      last paragraph) and only that paragraph end returns. Replaces the THRU
      call chain, which re-ran paragraphs after a GO TO inside the range
- [x] Out-of-line PERFORM range UNTIL / VARYING / n TIMES / var TIMES
- [x] EXIT SECTION, EXIT PARAGRAPH, bare EXIT (no-op), EXIT PROGRAM (no-op in
      a main program; it was STOP RUN), GOBACK
- [x] Level 88: values, lists, THRU, WHEN SET TO FALSE, subscripted;
      condition-name tests; SET TO TRUE / FALSE; SET UP / DOWN BY
- [x] Figurative constants HIGH-VALUE, LOW-VALUE, QUOTE(S), ALL "x" fill
      the item they meet; group VALUE with a figurative constant
- [x] Fixed silently wrong: numeric to PIC X MOVEs, numeric vs PIC X
      comparisons, INSPECT LEADING, a second 01 record under an FD (now an
      error), USAGE INDEX / BINARY-x without PIC (now an error)
- [x] `tests/audit/` probes + `tools/audit_check.py` (differential vs cobc)
- [x] Review fixes (2026-12-12, verified against GnuCOBOL 3.1.2): numeric
      to alphanumeric stores UNSIGNED (MOVE -7 TO PIC X(5) -> "7    ",
      like cobc); unary-plus literals (+42) parse; a float moved to an
      alphanumeric item is a loud error (cobc: invalid MOVE statement);
      tools/audit_check.py runs on Windows too (absolute exe paths)

### M13 — REDEFINES (audit D07/D08)
- [x] A record (01 tree, plus 01-level items that REDEFINE it) that uses
      REDEFINES anywhere becomes an *area*: a `Vec<u8>` holding its
      physical image. Layout: PIC X one byte per char (Latin-1), DISPLAY
      numeric one digit per byte with GnuCOBOL's trailing overpunch for
      negatives ('0'..'9' -> 'p'..'y'), COMP-3 packed (C/D/F sign nibble);
      a REDEFINES starts at its target's offset, the group extent is the max
- [x] The area's elementary fields keep their typed Rust values plus a
      shadow copy. `ctx.__sync()` runs before every statement: each field
      that differs from its shadow is encoded into the area, then every
      field of the area is decoded again. A store through one name is seen
      through every other name at the next statement.
- [x] Groups in an area are alphanumeric byte strings: MOVE (to/from),
      DISPLAY, comparisons, figurative fills; INITIALIZE skips REDEFINES
      parts (COBOL rule); initial bytes come from the redefined items'
      VALUEs, extra bytes of a longer 01 redefinition are zero (as cobc)
- [x] Loud errors: REDEFINES in FILE SECTION records, edited PICs or ODO
      in an area, VALUE in a redefining item
- [x] Verified: `examples/redefinestest.cbl` byte-identical to GnuCOBOL
      3.1.2; audit probes D07/D08 MATCH; crustsmith (REDEFINES and level-88
      enabled, no files/sort) 200 programs: 183 match, 16 differ only after
      text was stored into a numeric view (invalid data: undefined, GnuCOBOL
      shows garbage, cobol2rust reads non-digits as their low nibble), 1 is
      an UNSTRING whose source is also a receiver (undefined, unrelated)
- Known divergence: arithmetic or DISPLAY on a numeric view holding
  non-numeric bytes. Same decision as seed 1567: not emulated.

### M14 — Corpus unlock: source-format tolerance + audit batch (DONE ✅)

Goal: stop rejecting real-world sources over innocuous formatting or one
missing clause (the per-corpus audit blockers).

- [x] **Source-format tolerance (S02/S04/S05/S11, sequence numbers).**
      A `_clean_source` pre-pass mirrors GnuCOBOL's fixed-format reader:
      columns 1-6 sequence numbers, column-7 `D` debug and `/` page-eject
      lines, `$` vendor directives (`$SET ...`), and column-7 continuations
      that join columns 8+ (S04: statement and word continuations, both
      oracle-verified). `>>SOURCE FORMAT FREE` switches the whole file to
      free format (S02); cobc 3.1.2 has no such directive, so its semantics
      are oracle-verified through cobc's `-F` flag. Guard: a letter in
      column 7 is an ordinary statement (cobsmith-style sources put
      statements there) -- the fuzz gauntlet caught the first over-eager
      version (115/200 seeds CR-COMPILE).
- [x] **A12 `**` exponentiation** -- right-associative, binds tighter than
      `*`/`/`, f64 `powf` with truncation for integer results. The lexer
      keeps two adjacent `*` ops separate so PIC `**9.99` edit strings are
      untouched. Matches cobc: `2**3+10**2 = 0108`, `2**3**2 = 0512`.
- [x] **T07 INSPECT ... FOR CHARACTERS** -- total byte length plus
      `BEFORE`/`AFTER INITIAL "x"` (byte index of the first match / the
      remainder), matching cobc (`02 07` on the probe).
- [x] **K03 abbreviated relation conditions** -- `IF A = 1 OR 3`,
      `IF A > 1 AND < 5`, chained `OR 2 OR 9`; a full condition after
      AND/OR (`OR B IS EQUAL TO C`) is not mistaken for an abbreviated one.
      All forms match cobc.
- [x] **F21 FD clauses** -- `BLOCK CONTAINS`, `RECORD CONTAINS`,
      `LABEL RECORDS ARE`, `VALUE OF FILE-ID`, `RECORDING MODE` are accepted
      on the FD (file semantics unchanged).
- [x] **F17 REWRITE ... FROM** -- replaces record content from a field;
      verified against cobc through an OUTPUT -> I-O -> INPUT session.
- [x] **P03/P04 ENVIRONMENT DIVISION** -- `OBJECT-COMPUTER`,
      `SPECIAL-NAMES` (incl. `CURRENCY SIGN IS "$"`) accepted and skipped.
- [x] Verified: 46/46 goldens (7 new examples -- exponent, inspectchars,
      abbrevcond, contseq, freefmt, envdiv, fdrewrite -- each oracle-checked
      against cobc 3.1.2); audit suite 30 MATCH + 1 KNOWN-DIFF (A11),
      13 REJECTED (all documented deferrals); differential gauntlet
      (cobsmith) seeds 1-800: 799 match, 800/800 robust; the single DIFF is
      seed 763, the known division-boundary gap (see below), as before.
- Deferred (loud errors, never silent miscompiles): S13 literal continued
  mid-string, M05/N04 `CR`/`DB`/`/` edit characters, B02/D13 `INDEXED BY` +
  `ASCENDING KEY`, C05 EVALUATE `ALSO`, C18 `EXIT PERFORM [CYCLE]`, F20
  several 01 records per FD, I01 `CALL`, N09 `COMP-5`, N11 `USAGE INDEX`,
  T04/T05 UNSTRING/INSPECT delimiter variants, P-NEW-1
  `THREAD-LOCAL-STORAGE` (no oracle: cobc rejects it too).

### Known gap: division-boundary precision (seed 763; 1/1200 overall)
GnuCOBOL evaluates COMPUTE/DIVIDE in truncated high-precision **decimal**
arithmetic; cobol2rust evaluates in **f64**. When a non-terminating quotient
is multiplied back out to an exact integer, GC's truncated decimal stays
just below it (50/97 = 0.515463917525773195... so 50/97*485+555 =
804.999999999999999575 -> stores 804) while f64 rounding lands ON the
integer ((50/97)*485+555 = 805.0 -> stores 805). Microtest table
(`examples/divprec.cbl`, locked as golden): GC 0/804/99/1 vs ours 1/805/
100/2 for 1/3*3, 50/97*485+555, 100/7*7, 2/3*3; exactly-representable
quotients (7/2*2) and plain truncations agree. Both readings are
standard-conforming (division precision is implementation-defined). A
full-parity fix needs scaled-decimal (i128) arithmetic through codegen --
candidate **M11**; not attempted (0.125% of corpus, large blast radius).
(Scoped plan + go/no-go in the Decision record below.)

Also found while bisecting seed 763:
- `RF` and `RD` are **reserved words for cobc's parser** (rejected as data
  names); our compiler accepts them, and the fuzz corpus never emits such
  names. Golden tests avoid both.
- PICs with >18 total numeric digits exceeded the i64 codegen (store
  modulus 10^19+ is not a valid i64 literal -> broken Rust). Now rejected
  at compile time with a clear diagnostic (`_parse_pic_under`).

### Known divergence: out-of-bounds / uninitialized reads (seed 1567)
Fuzz seed 1567's nested `PERFORM VARYING` rewrites the outer loop
variable, so `ADD ARR-ITEM(JFS91) TO KDX69` runs with JFS91=5 against
an `OCCURS 3` table. GnuCOBOL does not bounds-check variable subscripts
and reads adjacent WORKING-STORAGE memory (garbage, here -602.26);
its literal-subscript OOB reads are even rejected at compile time
("subscript out of bounds"). cobol2rust zero-initializes
WORKING-STORAGE and reads out-of-range subscripts as 0 --
deterministic and safe, but divergent from GC's undefined behavior.
Not fixable (GC's garbage depends on its internal struct layout) and
not worth fixing; the divergence is one-sided (GC reads garbage, we
read zero). Gauntlet state after 1600 seeds: **1599/1600 (99.94%)**.

### Decision record (2026-12-08): M11 vs GC-UB emulation

The two remaining gauntlet gaps (seeds 763 and 1567) each have exactly
one candidate fix. Both were evaluated; the decision:

**GC-UB emulation (seed 1567): WON'T-FIX, permanently.**
Reproducing GC's out-of-bounds garbage read would require replicating
GnuCOBOL's internal WORKING-STORAGE struct layout (field order,
alignment, padding, runtime descriptors) bit-for-bit inside `__Ctx`.
That is undefined behavior in C: the observed -602.26 is an accident of
one GnuCOBOL build on one platform -- a different GC version, compiler,
or machine yields different garbage. Emulating it means chasing one
build's accidental memory contents (not a specification), against our
own goal of compiling to *safe, deterministic* Rust. The divergence
stays documented as one-sided (GC reads garbage, we read zero).
Optional cheap adjacent hardening, NOT implemented: reject *literal*
out-of-bounds subscripts at compile time to match cobc's "subscript out
of bounds" diagnostic. Does not close seed 1567 (variable subscript).

**M11 scaled-decimal arithmetic (seed 763): DEFERRED -- only if the
project goal shifts from "GnuCOBOL-compatible reference compiler" to
"production-grade COBOL->Rust for real workloads."**
For parity's sake alone it is not worth it (1 seed in 1600; both gaps
root-caused and documented). But it is the only remaining investment
that makes the compiler *more correct* rather than more faithful to
someone else's UB: f64 intermediates are a genuine hazard for financial
COBOL (values > 2^53 lose precision; decimal fractions like 0.1 are not
representable; store-truncation depends on float representation luck).
If undertaken, do the SCOPED variant first:
1. Reverse-engineer GC's division quotient-scale rule empirically via
   divprec-style microtests (GC carries >= 18 truncated digits;
   `0.515463917525773195 x 485 = 249.999...99575`).
2. Add a `Dec` runtime type (i128 + scale) to the prelude: exact
   add/sub/mul, truncated-decimal div.
3. Codegen switch ONLY for division-containing COMPUTE/DIVIDE
   intermediates -- storage stays i64/f64, store-time `conv()` and
   DISPLAY paths unchanged (much smaller blast radius than a full
   storage-level overhaul).
4. Regression gate (hard): full 32-golden suite + 1600-seed
   differential gauntlet; any output drift is a bug to fix, never a
   baseline to re-cut.
5. Only then consider expanding to storage-level `Dec` (which would
   also lift the 18-digit PIC ceiling to ~38 via i128).

Update (2026-12-18, cobol2rust#7): a COMPUTE built only from `+ - *` on
fixed-point items and decimal literals now runs as an exact i128 scaled
by a power of ten (`CodeGen._exact`), so 17- and 18-digit results keep
their low digits. Storage, `conv()` and DISPLAY are unchanged. Division
and `**` still use f64 (audit A11), which is steps 1-3 above.

### M15 — Machine backend: multi-program COBOL (cobolc output)
Why: run C programs through cobolc (C -> COBOL) and then cobol2rust.
cobolc emits one RECURSIVE program per C function, LOCAL-STORAGE frames,
EXTERNAL registers, BINARY/COMP-5 arithmetic, STRING/INSPECT and edited
pictures in its printf runtime -- several programs in several files,
which the classic one-program backend cannot model.
- [x] `--backend machine` (auto when there are several sources, several
      programs -- nested ones too --, a LINKAGE SECTION or PROCEDURE
      DIVISION USING, or `--entry`; golden examples/machine/nested.cbl): every data item lives in one byte array
      with GnuCOBOL's physical layout; EXTERNAL records by name;
      LOCAL-STORAGE frames and CALL temporaries on a stack in the same
      array; each program is a Rust function and its paragraphs a PC
      state machine (GO TO, PERFORM ranges, fall-through)
- [x] CALL "literal" USING BY REFERENCE / CONTENT / VALUE, RETURNING
      (caller's RETURN-CODE kept), ON EXCEPTION, GOBACK, EXIT PROGRAM
      (no-op in the run unit's first program), RECURSIVE
- [x] INITIALIZE (WITH FILLER, REPLACING; not yet TO VALUE / DEFAULT)
      (golden examples/machine/initialize.cbl)
- [x] Numerics as GnuCOBOL 3.1.2 stores them: DISPLAY (overpunch
      sign, optional EBCDIC), COMP-3, BINARY/COMP truncated to PIC digits
      and big-endian, COMP-5 native and untruncated, BINARY-LONG/DOUBLE,
      scaled (V) items, ROUNDED, ON SIZE ERROR; numeric-edited pictures
- [x] Level-78 and CONSTANT entries: no storage, each use is the literal
      (golden examples/machine/consts.cbl)
- [x] Per-file cobc dialect flags from a first-line `cobc:` (or
      cobolc's `c2cob-cobc:`) comment: `-fsign=EBCDIC`, `-fnotrunc`,
      `-fbinary-size=`
- [x] POINTER / PROGRAM-POINTER: SET TO ENTRY / NULL / ADDRESS OF / another
      pointer, = NULL, CALL through a PROGRAM-POINTER (golden
      examples/machine/pointers.cbl). Not yet: SET ADDRESS OF, ALLOCATE.
      ENTRY finds any program of the run unit, where cobc finds only the
      ones a CALL could reach (a sibling nested program gives NULL)
- [x] Reference modification and subscripts with division truncate each
      step like GnuCOBOL; CBL_AND/OR/XOR/NOT
- [x] FUNCTION TRIM (LEADING / TRAILING) and STORED-CHAR-LENGTH
      (golden examples/machine/trim.cbl)
- [x] Goldens: examples/machine/*.cbl, expected output taken from
      `cobc -x` (not from this compiler); all 53 non-WASI tests of
      cobolc's own suite pass through C -> cobolc -> cobol2rust -> rustc
- Not yet in the machine backend (loud error): OPEN/READ/WRITE beyond
  INPUT, ACCEPT, UNSTRING, INITIALIZE ... TO VALUE, SORT, SEARCH, INSPECT REPLACING,
  SET ... TO FALSE, CALL of a data-name. Use the classic backend for
  those (one program) -- it is still the default for a single program.
- Known divergence: COMPUTE division is exact (rationals) where GnuCOBOL
  truncates intermediate decimals (`1 / 3 * 3` is 1 here, 0 in cobc).

## Explicit non-goals (v1)
- CICS/DB2/SQL embedded, REPORT WRITER, dynamic CALL,
  interprogram communication, ANSI-74 vs 85 dialect switching, threads.
- `MERGE`, and file-based `SORT ... USING/GIVING` — both need record
  (group-item) tables / a sort file, which v1 does not model. In-memory
  `SORT` of flat OCCURS tables IS supported (M8).

## Schedule (working sessions)
Each session: 1) run test harness, 2) implement next unchecked item,
3) add example + expected output, 4) re-run harness, 5) update this file.

| Session | Focus | Exit criteria |
|---------|-------|---------------|
| S1 | M1: harness + string cmp + ROUNDED | harness green on all 5 examples |
| S2 | M2: PERFORM TIMES/VARYING | new example passes |
| S3 | M3: STRING/UNSTRING/INSPECT | DONE — suite 14/14 green |
| S4 | M4: file I/O | read/write roundtrip example (NEXT) |
| S5 | M5: OCCURS tables | DONE — tabletest/odotest/searchtest pass, suite 23/23 |
| S6 | M6: editing + ACCEPT | example passes |
| S7 | M7: packaging | zip builds, README done |

Blocked = compiler can't make progress on an item without an
architecture change; log blockers at the bottom instead of stopping.

## Blockers / known limitations
- DIVIDE requires GIVING (no in-place divide yet)
- SEARCH ALL is a linear scan (same results as binary for correct
  programs; KEY IS is parsed but not indexed)
- Integer DISPLAY zero-padding: IMPLEMENTED (M6) — integer PICs pad
  to width ("0030"), signed ints show +/-, and stores truncate to PIC
  capacity GnuCOBOL-style (see M6 bullets below)
- rustc via GNU toolchain on this box: `rustup run
  stable-x86_64-pc-windows-gnu rustc ...` (no MSVC linker)
- Group operands are still rejected in arithmetic, STRING, UNSTRING,
  INSPECT and SET for ordinary records (a group has no single value
  there); differently-shaped group MOVEs between ordinary records are a
  loud error. Records that use REDEFINES have a byte image (M13), so
  their groups move, display and compare as bytes.
- REDEFINES and SD / file-SORT rejections now name the crustsmith
  `--compat cobol2rust` profile: crustsmith emits a strict subset cobol2rust
  accepts (no redefines, no level-88, no sort files). Verified 100/100
  generated compat programs transpile under v0.2.1 and main
- **Differential vs GnuCOBOL** (`fuzz_differential.py`): robustness
  gauntlet 400/400 green; stdout matches GnuCOBOL on **400/400** random
  cobsmith programs (was ~50% before M9; the former remaining gaps --
  string-field trailing-blank trimming, INSPECT REPLACING FIRST,
  edit-PIC overflow, ACCEPT date format -- plus large-magnitude float
  truncation and IF/ELSE loop+paragraph exits are all closed, see M9;
  the last 4 tail seeds -- DIVIDE...REMAINDER scale semantics --
  closed in M10)