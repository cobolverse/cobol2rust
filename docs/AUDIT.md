# Feature audit follow-up (issue #1)

The 2026-12-11 COBOL feature audit scored cobol2rust fbdda88 (v0.2.0) per
feature ID: **Y** supported, **P** partial, **?** unknown, **–** not
supported. Its planning model counts every P and ? as blocking, so the
first action was to settle them with tests rather than by reading code.

## How the cells were verified

`tests/audit/<ID>.cbl` is one small synthetic program per feature ID,
written for this purpose (nothing from any audited corpus). 
`tools/audit_check.py` compiles and runs each one through cobol2rust and
through GnuCOBOL 3.1.2 (`cobc -x`), then compares stdout:

```
python tools/audit_check.py          # all probes
python tools/audit_check.py D03 P05  # some
```

| Verdict | Meaning | Status |
|---|---|---|
| MATCH | same stdout as GnuCOBOL | Y |
| REJECTED | cobol2rust stops with an error naming the gap | – (or P: the plain form works, see notes) |
| DIFF | runs, different output: silently wrong | bug, must be fixed |
| KNOWN-DIFF | a DIFF already tracked in ROADMAP.md | stays P |
| RUSTFAIL | emitted Rust does not compile | bug, must be fixed |

The script exits non-zero on any DIFF or RUSTFAIL. A probe checks one
representative form of its ID, not every form the audit counted.

## Results

"Audit" is the status the audit recorded for v0.2.0; "Now" is this branch.
Both front ends agree on every row except three, which wait on cobfront
itself. With cobfront (the default when it is installed; see the README),
a `$` line in column 7 (S11) and a `*` comment line after
`>>SOURCE FORMAT FREE` (S02) are rejected, and `2 ** 3 ** 2` groups to the
left (A12), giving 64 where cobc gives 512.

| ID | Feature | Audit | Now | Notes |
|---|---|---|---|---|
| S02 | Free format | P | **Y** | `>>SOURCE FORMAT FREE` switches the file to free format (M14). cobc 3.1.2 has no directive; its `-F` flag oracle-verifies the semantics |
| S04 | Continuation lines | ? | **Y** | column-7 continuations join columns 8+ (`examples/contseq.cbl` matches cobc); a literal split mid-string (S13) is still an error |
| S05 | Debugging / page-eject lines | P | **Y** | `D` and `/` in column 7 are ignored, like cobc outside DEBUG MODE |
| S11 | `$` vendor directives | – | **Y** | `$SET ...` and other `$` lines are skipped; probe S11 matches cobc |
| S15 | Lower/mixed case | ? | **Y** | |
| P-NEW-1 | THREAD-LOCAL-STORAGE | ? | – | rejected; GnuCOBOL 3.1.2 rejects it too, so there is no oracle |
| P05 | PROCEDURE DIVISION SECTIONs | – | **Y** | new: `examples/sectiontest.cbl` |
| C07/C08 | PERFORM THRU; section targets | Y/– | **Y** | THRU was a call chain that re-ran paragraphs after a GO TO inside the range |
| C09/C10 | PERFORM UNTIL / VARYING | Y | **Y** | only the inline forms worked; `PERFORM para UNTIL` / `VARYING` / `n TIMES` were rejected |
| C18 | EXIT forms | P | P | EXIT, EXIT PARAGRAPH, EXIT SECTION work; EXIT PERFORM [CYCLE] is rejected. Bare EXIT used to pop the PERFORM stack |
| C20 | GOBACK; EXIT PROGRAM | P | **Y** | EXIT PROGRAM used to stop the run; in a main program it is a no-op |
| D01 | Group items | P | **Y** | same-shape group MOVE / DISPLAY / INITIALIZE (v0.2.1) |
| D03/D04/D05 | Level 88, THRU, WHEN SET TO FALSE | – | **Y** | new: `examples/level88test.cbl`. Not yet: 88 on a group item (error) |
| K04 | Condition-name tests | – | **Y** | in IF, EVALUATE TRUE, PERFORM UNTIL, SEARCH WHEN |
| M14 | SET condition TO TRUE | – | **Y** | and TO FALSE |
| D12 | OCCURS DEPENDING ON | P | **Y** | DISPLAY of a group holding a table is still an error |
| D13 / B02 | INDEXED BY, KEY; SEARCH ALL | P | P | SEARCH and SEARCH ALL work with an ordinary numeric item as the index, but INDEXED BY and KEY IS in the OCCURS clause are rejected |
| D07 | REDEFINES of an elementary item | – | **Y** | M13: byte storage for records that use REDEFINES (`examples/redefinestest.cbl`) |
| D08 | Group, table or packed overlay | – | **Y** | M13: group, OCCURS and COMP-3 views; not yet in FILE SECTION records, with ODO or edited PICs (loud errors) |
| D14 | Several FILLERs | – | **Y** | fixed in v0.2.1, after the audited snapshot |
| D19 | Group VALUE, VALUE ALL, figuratives | P | **Y** | group VALUE ZEROS was ignored and VALUE ALL "x" stored one copy. A literal group VALUE is an error |
| N04 / M05 | Numeric-edited PIC, MOVE to edited | P/– | P | DISPLAY-time editing works; CR, DB and `/` in a PIC are rejected |
| N09 | COMP-5, native binary | – | – | rejected (with or without PIC) |
| N11 | USAGE INDEX items | P | P | index-names work; a USAGE INDEX data item is rejected. It used to be taken for an empty group |
| A11 | Division, mixed scale | P | P | f64 intermediates: `1/3*3`-style results differ in the last digit (ROADMAP M11) |
| A12 | `**` | ? | **Y** | f64 `powf`, right-associative; `examples/exponent.cbl` matches cobc (`2**3**2 = 0512`) |
| M02 | Numeric/alphanumeric MOVE | ? | **Y** | MOVE of a numeric item to PIC X lost its leading zeros, and of a literal was not padded |
| K07 | Numeric vs alphanumeric compare | P | **Y** | emitted Rust that did not compile |
| M11 | Subscripts | P | **Y** | `T(I)`, `T (I)`, `T(I + 1)` |
| M15 | SET UP BY / DOWN BY | P | **Y** | |
| M17 / K08 | Figurative constants | P/? | **Y** | added HIGH-VALUE, LOW-VALUE, QUOTE(S), ALL "x", ALL SPACES |
| K03 | Abbreviated conditions | ? | **Y** | `IF A = 1 OR 3`, `AND < 5`; a full condition after AND/OR (`OR B IS EQUAL TO C`) is not misread as abbreviated |
| C05 | EVALUATE ALSO / ANY / NOT | P | P | single-subject EVALUATE works; multi-subject ALSO is rejected |
| T04 | UNSTRING DELIMITED BY ALL / OR | P | P | one delimiter works; `OR` is rejected |
| T05 | DELIMITER IN / COUNT IN | P | P | COUNT IN works; DELIMITER IN is rejected |
| T07 | INSPECT TALLYING | P | **Y** | ALL, LEADING, CHARACTERS with BEFORE/AFTER INITIAL; `examples/inspectchars.cbl` |
| T08 | INSPECT REPLACING | Y | **Y** | REPLACING LEADING used to replace only the first copy: `examples/inspectlead.cbl` |
| B03 | SORT of a table | P | **Y** | |
| F04 | LINE SEQUENTIAL | P | **Y** | |
| F17 | REWRITE FROM | P | **Y** | `examples/fdrewrite.cbl` verified against cobc (OUTPUT→I-O→INPUT session) |
| F20 | Several 01 records per FD | ? | – | the second record became separate storage; now an error |
| F21 | FD clauses | P | **Y** | BLOCK / RECORD CONTAINS, LABEL RECORDS, VALUE OF FILE-ID, RECORDING MODE (M14) |
| I01 | CALL literal | – | – | rejected (non-goal in v1) |
| C16, K07† | detector caveats | P | n/a | "control-flow graph not built" and "type binding unavailable" describe the audit's detector, not a feature |

Every probe that runs matches GnuCOBOL, apart from A11. Eight cells were
silently wrong or did not compile before this branch (C07 THRU with GO TO,
C18 bare EXIT, C20 EXIT PROGRAM, D19, M02, K07, T07/T08 LEADING, F20); each
now matches or stops with an error. The differential
fuzz gauntlet (cobsmith seeds 1-800) matches GnuCOBOL on 799 of 800 seeds
after these changes; seed 763 is the known division gap, as before.

## The issue's other actions

- **Unlock order (action 2).** Level 88 (D03/D04) and SECTIONs (P05) are
  done; D14 was already done. REDEFINES (D07/D08) is done too (ROADMAP
  M13): a record that uses REDEFINES keeps a byte image. The leading
  blockers left per corpus are then S11 (`$SET` directives) for A, P03/P04
  (SPECIAL-NAMES, OBJECT-COMPUTER) and S13 for C, and THREAD-LOCAL-STORAGE
  and S04 (continuation lines) for B.
- **M14 unlock (2026-12-14).** The source-format blockers above are done:
  S11 (`$` directives, probe added), P03/P04 (probes added, both MATCH),
  S04 (column-7 continuations, `examples/contseq.cbl`). The leading
  blockers left per corpus are S13 (literal continued mid-string) for C
  and THREAD-LOCAL-STORAGE for B.
- **THREAD-LOCAL-STORAGE (action 3).** cobol2rust builds one
  single-threaded main program with no CALL, so thread-local storage would
  behave exactly like WORKING-STORAGE today; real semantics need run units
  and CALL (I01) first. It stays a loud error, and GnuCOBOL 3.1.2 cannot
  check it either.
- **Arithmetic (action 4).** Storage is `i64`, which holds 18 digits
  exactly, and PICs over 18 digits are rejected. The hazard is f64
  intermediates in COMPUTE and DIVIDE (A11); the scoped plan is ROADMAP
  M11.
- **Vendor flags (action 5).** None are modelled. Stores truncate to the
  PIC (TRUNC behaviour), so NOTRUNC programs can differ; there is no binary
  storage, so SIGN=EBCDIC and COMP-5 sizes do not apply yet. A `--notrunc`
  option or a FATAL on request is the follow-up.
- **Oracle (action 6).** All checks above use GnuCOBOL 3.1.2 in its default
  dialect, not `-std=mf`.
