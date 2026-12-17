# TASK: COBOL feature-usage audit of three proprietary codebases (READ-ONLY)

## Your role and my goal
You have read access to three proprietary COBOL codebases. I do not. I maintain two
tools that consume COBOL:

1. **crustsmith** — a random COBOL program generator (a "csmith for COBOL", in Rust):
   it emits syntactically valid, runtime-sane, seed-reproducible COBOL programs used
   to fuzz compilers and static analyzers.
2. **cobol2rust** — a COBOL-to-Rust compiler (single Python file, stdlib only, v0.2.0):
   it compiles a practical subset of COBOL 85 to native Rust binaries, and is
   differential-verified against GnuCOBOL 3.1.2 (1600-seed fuzz gauntlet, 99.94%
   stdout match).

Your job is to inventory which COBOL language features my three codebases ACTUALLY
use, and map every feature to the support status of BOTH tools, so I can (a) extend
crustsmith's grammar and (b) prioritize cobol2rust's missing-feature milestones.
Your report is the only channel between us, so it must be complete, structured, and
self-contained: I will paste your ENTIRE report back, unedited, into the maintenance
agent for cobol2rust, which has no access to my repositories or to your codebases.

Codebases (fill in before sending):
  A = <path or name>
  B = <path or name>
  C = <path or name>

## HARD RULES (privacy — these override everything else)
1. READ-ONLY. Do not modify, format, build, compile, or execute anything.
2. NEVER quote, and never closely paraphrase, any real line of code, identifier,
   literal, comment, paragraph/section name, program name, file name, copybook
   name, table name, or path from these codebases. Aggregate counts, structural
   descriptions, and generic role descriptors ("the batch payroll module in B")
   are fine.
3. THE REPORT MUST CONTAIN ZERO REAL CODE. The only code-like content permitted is
   a SYNTHETIC ILLUSTRATION that you fabricate yourself: neutral names (WS-DEMO-1,
   DEMO-REC, literals like 100 or 'AAAA'), at most 10 lines, explicitly labeled
   "synthetic illustration". No real code may appear anywhere — not as a fragment,
   not as a "modified excerpt", and NOT as an "obfuscated" or "renamed" version of
   real code: obfuscating real code is still real code. If you cannot describe a
   construct without showing it, describe it structurally in prose instead.
4. No business-logic detail, secrets, credentials, hostnames, usernames, or
   personal data anywhere in the report.
5. Anti-triangulation: for any feature occurring 5 times or fewer across a
   codebase, report its count as a small range (e.g. "1-3") rather than an exact
   number. Larger counts may be approximate but must be internally consistent.
6. If a codebase or part of one is inaccessible (e.g. missing copybooks,
   generated code you cannot resolve), say so in Methodology. Never guess.

## BASELINE 1: crustsmith's CURRENT grammar
SUPPORTED today: fixed-format 72-column source; PROGRAM-ID; FILE-CONTROL /
SELECT ... ASSIGN; FD and SD; PIC 9 / X / A / S9 with VALUE; fixed OCCURS with
subscripts; REDEFINES groups; level-88 condition names with SET ... TO TRUE;
USAGE PACKED-DECIMAL; MOVE; ADD / SUBTRACT / MULTIPLY / DIVIDE (GIVING and
REMAINDER only); COMPUTE; IF / ELSE; PERFORM (plain, VARYING ... UNTIL, ... TIMES);
DISPLAY; EVALUATE / WHEN / WHEN OTHER; STRING and UNSTRING (DELIMITED BY
variants, no WITH POINTER); INSPECT ... TALLYING only; OPEN / READ ... AT END /
WRITE / CLOSE (no REWRITE, no KEY/INTO forms); SORT ... USING ... GIVING
(ASCENDING/DESCENDING single or multiple keys). Verified against GnuCOBOL under
cobol85 / cobol2002 / cobol2014.

KNOWN GAPS (deliberately not emitted): CALL / CANCEL; MERGE; RENAMES (level 66);
STRING/UNSTRING WITH POINTER; free-format source; OCCURS ... DEPENDING ON;
reference modification f(i:j); INSPECT CONVERTING / REPLACING; REWRITE;
MOVE CORRESPONDING; INITIALIZE; ON SIZE ERROR / NOT ON SIZE ERROR;
DIVIDE ... ROUNDED; COMPUTE built-in functions; SIGN LEADING/TRAILING,
BLANK WHEN ZERO, JUSTIFIED, SYNCHRONIZED, truncated/rounded picture clauses;
hex string literals X".."; EVALUATE TRUE / ALL TRUE; ALTER; GO TO (any form);
COPY ... REPLACING; EXEC SQL / EXEC CICS / EXEC DLI; vendor extensions;
nested or recursive programs; REPORT WRITER; SCREEN SECTION; ORGANIZATION
INDEXED/RELATIVE with START/DELETE/UNLOCK; ACCEPT / GENERATE / EXHIBIT;
multi-program output.

## BASELINE 2: cobol2rust's CURRENT support (v0.2.0, 2026-12-08)
Source format: fixed-format 72-column is the native case; the token-based lexer
also tolerates free-format layout and sequence-number columns 1-6 (lexically
accepted, not deeply verified).

SUPPORTED today:
- Program/data: PROGRAM-ID; WORKING-STORAGE SECTION; levels 01-49 and 77; group
  items; PIC 9(n) / S9 / V / X(n) / Z; VALUE and VALUE ARE; USAGE DISPLAY,
  COMP-3 and PACKED-DECIMAL (COMP-3 accepted but modeled as DISPLAY-equivalent
  storage — layout only, not physical packing).
- Edit pictures at DISPLAY time: comma, period, $, *, +, -, B, zero-suppression
  (0/Z), floating $$ and **, conditional commas, leading/trailing signs.
- Procedure statements: MOVE (single, broadcast, multi-item); SET ... TO;
  INITIALIZE; CONTINUE; NEXT SENTENCE; STOP RUN / RUN; EXIT PARAGRAPH /
  EXIT PROGRAM; GO TO (paragraph-name form); ADD / SUBTRACT (TO / FROM / GIVING
  forms); MULTIPLY (BY / GIVING); DIVIDE (BY / INTO forms — GIVING clause
  REQUIRED, plus REMAINDER and a parsed ROUNDED flag); COMPUTE (full expression
  grammar: =, +, -, *, /, parentheses, unary minus, ROUNDED); ON SIZE ERROR /
  NOT ON SIZE ERROR on arithmetic and on STRING / UNSTRING; DISPLAY;
  ACCEPT ... FROM DATE (DATE unit only).
- Control flow: IF / ELSE IF / ELSE; PERFORM paragraph, PERFORM ... TIMES,
  PERFORM VARYING ... UNTIL, WITH TEST BEFORE / AFTER; EVALUATE (TRUE form,
  expression form, ALSO, THRU, WHEN OTHER; WHEN ANY / WHEN ALL are rejected);
  scoped statement terminators (END-IF, END-PERFORM, END-EVALUATE, ...).
- Tables: OCCURS fixed and OCCURS ... DEPENDING ON (with runtime length
  variable); subscripting; SEARCH (linear scan, AT END, VARYING index);
  SEARCH ALL (linear scan — correct results, no binary indexing); SET / ADD /
  COMPUTE index arithmetic; out-of-range subscript reads yield deterministic
  zeros and out-of-range writes are skipped (bounds-safe).
- In-memory SORT of a flat OCCURS table (ASCENDING / DESCENDING, stable).
- Sequential file I/O (line-based records): OPEN INPUT / OUTPUT / I-O / EXTEND;
  READ (AT END, NOT AT END, AT END <paragraph-name>); WRITE (WITH FROM
  identifier); REWRITE (without FROM); CLOSE (plain file list).
- String verbs: STRING and UNSTRING with DELIMITED BY SIZE / SPACE / literal
  (note: "DELIMITED BY ALL <literal>" parses but is treated as first-occurrence
  semantics — PARTIAL); UNSTRING ... COUNT IN; STRING / UNSTRING WITH POINTER
  are NOT supported; INSPECT with TALLYING and REPLACING (FIRST / ALL / LEADING /
  TRAILING qualifiers).
- Conditions: relational comparison with blank-padding semantics for strings,
  numeric comparison, AND / OR / NOT, IS / = / = EQUAL TO / GREATER / LESS etc.

PARTIAL (parsed, but semantics differ or are limited): DIVIDE without GIVING
(in-place) is a compile error; SEARCH ALL is linear not binary; DELIMITED BY ALL
approximated as first-occurrence; COMP-3 is storage-equivalent only; PIC A is
not in the supported picture set (X covers alphabetic); free-format is lexically
tolerated but unverified end-to-end.

MISSING / rejected at compile time: REDEFINES; level-88 condition names;
MOVE CORRESPONDING; reference modification f(i:j); external CALL / CANCEL;
nested or recursive programs; PROCEDURE DIVISION SECTION headers; INDEXED DATA,
SET ... INDEXED, ORGANIZATION INDEXED / RELATIVE / RANDOM, START / DELETE /
UNLOCK / INVALID KEY; file-based SORT ... USING / GIVING and MERGE; REPORT
WRITER; SCREEN SECTION; EXEC SQL / EXEC CICS / EXEC DLI; ALTER; GO TO ...
DEPENDING ON; SET ... UP / DOWN BY; class conditions (NUMERIC / ALPHABETIC /
etc.); COMPUTE built-in FUNCTION calls; hex string literals X".."; PIC A;
SIGN LEADING / SIGN TRAILING; BLANK WHEN ZERO; JUSTIFIED; SYNCHRONIZED;
truncated / rounded picture clauses; USAGE COMP-1 / COMP-2 / COMP-4 / COMP-5 /
BINARY / INDEX / POINTER / NATIVE; RENAMES (level 66); COPY ... REPLACING
(plain textual COPY only); WRITE / REWRITE advanced forms (ADVANCING,
REWRITE ... FROM); CLOSE REEL / CLOSE UNIT; ACCEPT units other than DATE;
ANSI-74/85 dialect switching; vendor extensions; multi-program output units.

Map every feature you find to SUPPORTED, PARTIAL, MISSING, or UNKNOWN
(unknown = absent from BOTH baseline lists above) — give a separate status for
crustsmith and for cobol2rust. If a feature is UNKNOWN for one baseline but the
other lists it, say so in Notes.

## QUESTIONS THIS REPORT MUST ANSWER
1. Per codebase: language level and compiler/vendor; embedded technologies;
   structural conventions (copybooks, COPY REPLACING, conditional compilation,
   compile options that change semantics); scale and scan coverage.
2. The complete distinct-feature inventory with counts and dual-baseline status.
3. For cobol2rust specifically: which MISSING or PARTIAL features appear in real
   code here, and would a program using them fail to compile, fail at runtime,
   or silently produce wrong results? (Silent-wrong-result is the worst class —
   flag it explicitly.)
4. Risky feature COMBINATIONS a compiler must handle even when each feature is
   individually supported (see section 4).
5. Confidence and methodology per codebase.

## WHAT TO PRODUCE (one markdown document, plain text, copy-pasteable)

### 0. Executive summary (max 10 lines)
Dialects/vendors detected per codebase; top 5 coverage gaps by impact FOR EACH
tool (crustsmith and cobol2rust); the single riskiest construct family you found.

### 1. Per-codebase profile (Codebase A / B / C)
- Language level and compiler/vendor if detectable (dialect markers, directives,
  build scripts) — describe, do not quote.
- Embedded technologies: EXEC SQL (and which SQL dialect), EXEC CICS, EXEC DLI,
  report writer, screen section, or none.
- Structural conventions: copybook usage, COPY ... REPLACING, compile options
  that change semantics (flag NAMES only), conditional compilation.
- Scale and coverage: approximate LOC and program count; whether you scanned
  exhaustively or sampled (and how you sampled).

### 2. MASTER FEATURE INVENTORY (the core deliverable)
One row per DISTINCT feature/clause/statement/picture fragment used anywhere.
Columns: Feature | Class (data-def | procedure-stmt | clause | vendor | embedded)
| Dialect level (85/2002/2014/vendor) | Used in (A/B/C) | Approx occurrence count
| crustsmith status | cobol2rust status | Notes (one line: HOW it is used,
structural only, e.g. "REDEFINES chains to 4 levels over COMP-3 groups").
Sort by occurrence count, descending. Be exhaustive: include picture fragments,
arithmetic clauses, file verbs WITH their modes (OPEN I-O/EXTEND, READ KEY/INTO,
CLOSE REEL/UNIT), SET forms, string/inspect forms, condition names, table forms,
scope terminators, and every vendor/embedded construct. Counts may be approximate
but must be consistent within the report, and counts of 5 or fewer must be ranges
(Hard rule 5).

### 3. RANKED GAP LIST
Two ranked sub-lists, each top 10, ranked by frequency x impact:
- 3a. crustsmith gaps: features used here that are MISSING/PARTIAL in crustsmith.
- 3b. cobol2rust gaps: features used here that are MISSING/PARTIAL in cobol2rust.
For each item, one sentence on why it matters: for crustsmith, what bug class a
random-program fuzzer should stress by emitting it; for cobol2rust, whether real
programs here would fail to compile, fail at runtime, or silently compute wrong
results (label the class explicitly: COMPILE-ERROR / RUNTIME-ERROR /
SILENT-WRONG / PERF).

### 4. EDGE-CASE USAGE NOTES
Constructs used in unusual or risky COMBINATIONS that a generator or compiler
should target even though each is individually supported or missing — e.g.
variable-length tables inside redefines, reference modification on the left of a
MOVE, deep REDEFINES chains, signed/unsigned mixing across COMP-3 boundaries,
DIVIDE ... GIVING where the GIVING field is also the dividend (aliasing),
out-of-bounds table subscripts produced by loop-variable rewriting, edit-picture
fields used as arithmetic operands, ON SIZE ERROR chains across nested statements.
Describe structurally; synthetic illustration optional.

### 5. METHODOLOGY & CONFIDENCE
What you scanned, what you skipped, sampling strategy, confidence per codebase
(high/medium/low), ambiguities, and anything you could not determine.

### APPENDIX (optional, only where one-line descriptions are insufficient)
Synthetic illustrations. All fabricated, neutral names, labeled "synthetic".
Remember Hard rule 3: no real code, even obfuscated.

### APPENDIX — machine-readable inventory
CSV block: feature_id,name,class,dialect,codebases,frequency,crustsmith_status,
cobol2rust_status,priority_rank
(one row per inventory item; this will be diffed programmatically against both
generators' grammars, so keep names stable and snake_case).

## FORMAT
Single markdown document. No attachments, no external links. Terse everywhere
except the inventory. I will paste your entire report back to my tools unedited,
so treat it as the final artifact.
