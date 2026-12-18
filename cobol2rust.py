#!/usr/bin/env python3
"""
cobol2rust -- a compiler from a practical subset of COBOL (85-ish) to Rust.

Pipeline:  source -> lexer -> parser (AST) -> codegen (Rust source)

The generated Rust program is a single self-contained file:
  * WORKING-STORAGE items  -> fields of a `__Ctx` struct (fixed-point semantics
                              are approximated: integer PICs become i64,
                              PICs with a V assume decimal, X PICs become String)
  * paragraphs             -> labels inside an explicit program-counter loop
                              (handles GO TO / PERFORM / EXIT PARAGRAPH uniformly)

Supported subset
  DATA DIVISION : WORKING-STORAGE SECTION, levels 01-49/77, group levels,
                  PIC 9/9(...)/S9/V/X(n)/Z, VALUE / VALUE IS, literal values.
  PROCEDURE DIV : MOVE..TO, ADD/SUBTRACT/MULTIPLY/DIVIDE (TO/BY/INTO/GIVING),
                  COMPUTE (full arithmetic expression grammar), DISPLAY,
                  IF/ELSE/END-IF, PERFORM para., PERFORM UNTIL..END-PERFORM,
                  GO TO, EXIT PARAGRAPH / EXIT PROGRAM, STOP RUN / RUN,
                  SET..TO, INITIALIZE, CONTINUE, NEXT SENTENCE,
                  STRING/UNSTRING (WITH/NOT ON SIZE ERROR), INSPECT,
                  OCCURS tables (fixed + DEPENDING ON), SEARCH / SEARCH ALL,
                  SORT tbl [ASCENDING|DESCENDING] (stable in-memory sort of a
                  flat table), sequential file I/O (OPEN/READ/WRITE/REWRITE/
                  CLOSE, AT END / NOT AT END).
  PIC editing   : DISPLAY with edit symbols , . $ * + - B 0/Z (zero
                  suppression, floating $$/**, conditional commas, signs).
  Misc          : ACCEPT ... FROM DATE, COPY (textual include), INITIALIZE.
  Lexing        : fixed-format sequence numbers (cols 1-6) stripped,
                  `*` / `--` comments (full line and inline), free format OK.

Not supported (v1): sections, dynamic CALL, REPORT WRITER, MERGE and
file-based SORT ... USING/GIVING (needs record/group-item tables),
interprogram communication, threads, ANSI-74/85 dialect switching.
"""
import argparse
import os
import re
import subprocess
import sys

__version__ = "0.3.0"


class CobolError(Exception):
    pass


# --------------------------------------------------------------------------
# Lexer
# --------------------------------------------------------------------------

RUST_KEYWORDS = {
    "as", "break", "const", "continue", "crate", "else", "enum", "extern",
    "false", "fn", "for", "if", "impl", "in", "let", "loop", "match", "mod",
    "move", "mut", "pub", "ref", "return", "self", "static", "struct",
    "super", "trait", "true", "type", "unsafe", "use", "where", "while",
    "box", "dyn", "abstract", "become", "final", "macro", "override",
    "priv", "typeof", "unsized", "virtual", "yield", "try", "async", "await",
}

# figurative constants that may start a literal (88 VALUE lists)
_FIGURATIVES = {"ZERO", "ZEROS", "ZEROES", "SPACE", "SPACES", "HIGH-VALUE",
                "HIGH-VALUES", "LOW-VALUE", "LOW-VALUES"}

STMT_KEYWORDS = {
    "MOVE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "COMPUTE", "DISPLAY",
    "IF", "PERFORM", "GO", "STOP", "SET", "INITIALIZE", "EXIT", "CONTINUE",
    "NEXT", "EVALUATE", "CALL", "OPEN", "CLOSE", "READ", "WRITE", "STRING",
    "UNSTRING", "INSPECT", "SEARCH", "SORT", "MERGE", "COPY", "EXEC",
    "ACCEPT", "END", "ELSE",
    "END-IF", "END-PERFORM", "END-EVALUATE", "END-ADD", "END-SUBTRACT",
    "END-MULTIPLY", "END-DIVIDE", "END-COMPUTE", "END-CALL", "END-STRING",
    "END-UNSTRING", "END-WRITE", "END-READ", "END-RETURN", "END-SEARCH",
    "END-INSPECT",
    "END-RECEIVE", "END-DELETE", "END-INVOKE", "THEN", "UNTIL", "WHILE",
    "TO", "BY", "INTO", "GIVING", "IS", "NOT", "AND", "OR", "ROUNDED",
    "TIMES", "THRU", "THROUGH", "WITH", "TEST", "AFTER", "BEFORE", "UPON",
    "USING", "RETURNING", "VALUE", "VALUES", "ARE", "FROM", "INPUT",
    "WHEN", "OTHER", "ALSO", "THAN", "GREATER", "LESS", "EQUAL",
    "EQUALS", "EQUAL-TO", "ABOVE", "BELOW",
    "OUTPUT", "I-O", "EXTEND", "RESET", "REWRITE", "VALIDATE",
    "GOBACK",
}

TOKRE = re.compile(r"""
    (?P<str>\"[^\"]*\")
  | (?P<num>\d+(?:\.\d+)?)
  | (?P<word>[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9][A-Za-z0-9]*)*)
  | (?P<op>>=|<=|<>|!=|[=<>+\-*/(),;.$])
  | (?P<ws>\s+)
""", re.X)


_FREE_DIRECTIVE_RE = re.compile(
    r">>\s*SOURCE\s+FORMAT\s+(?:IS\s+)?FREE", re.IGNORECASE)


def _clean_source(src):
    # Audit S02: >>SOURCE FORMAT FREE switches off every column-7 rule
    # (sequence area, debug/page-eject lines, continuation joins), like
    # GnuCOBOL's free-form mode.  Without the directive we assume fixed
    # format, which is GnuCOBOL's default.
    free = _FREE_DIRECTIVE_RE.search(src) is not None
    joined = []          # [(text, lineno)] after continuation handling
    for lineno, line in enumerate(src.splitlines(), 1):
        l = line
        s = l.strip()
        # Comment indicators: fixed format puts '*' in col 7 (the goldens
        # use that form); a bare '*'/'--' at col 1 is the common free form.
        # cobsmith also emits '*>' section comments at col 9, so '*>' is a
        # comment at any indent. A plain '*' further right is NOT a comment
        # -- cobsmith wraps continuation lines that start with '* operand',
        # and swallowing those breaks expression parsing (fuzz seed 77).
        if s.startswith("*") or s.startswith("--"):
            ind = len(l) - len(l.lstrip())
            if s.startswith("*>") or ind in (0, 6):
                continue
        # Compiler directives (audit S02: >>SOURCE FORMAT FREE, >>EJECT,
        # ...; audit S11: $SET and friends) are accepted and ignored --
        # cobol2rust has no vendor-directive processing, and no legal
        # statement starts with '>>' or '$'.
        if s.startswith(">>") or s.startswith("$"):
            continue
        if not free:
            seq = (len(l) >= 7
                   and (l[:6].strip() == "" or l[:6].strip().isdigit()))
            # Audit S05: debug lines ('D') and page-eject lines ('/') in
            # column 7 are ignored, like GnuCOBOL outside DEBUG MODE.
            if seq and l[6] in "D/":
                continue
            # Audit S04: fixed-format continuation -- a non-blank column 7
            # character that is not '0'/'*' and not a letter continues the
            # previous statement; columns 8+ are appended directly, with no
            # separator.  A letter marks an ordinary statement: sources put
            # statements in column 7 (cobsmith output, for one), and
            # gluing those to the previous line corrupts the program (the
            # fuzz gauntlet showed 115/200 seeds CR-COMPILE without this
            # guard).
            if seq and l[6] not in " 0*" and not l[6].isalpha():
                cont = l[7:]
                if joined:
                    joined[-1] = (joined[-1][0] + cont, joined[-1][1])
                else:
                    joined.append((cont, lineno))
                continue
            # Sequence-number area (columns 1-6): strip when all six are
            # digits (audit S04-adjacent; GnuCOBOL accepts sequence-numbered
            # source).  Stripping six -- not seven -- keeps both digits of a
            # level number that starts in column 7: '00010001 A' -> '01 A'.
            if seq and l[:6].strip().isdigit():
                l = l[6:]
                s2 = l.strip()
                if s2.startswith("*") or s2.startswith("--"):
                    continue
        joined.append((l, lineno))
    # strip inline -- comments outside of string literals
    out = []
    for l, lineno in joined:
        inq = False
        cut = len(l)
        for j, ch in enumerate(l):
            if ch == '"':
                inq = not inq
            elif not inq and l[j:j + 2] == "--":
                cut = j
                break
        out.append((l[:cut], lineno))
    return out


def lex(src):
    toks = []  # (kind, value, line)
    for text, lineno in _clean_source(src):
        pos = 0
        while pos < len(text):
            m = TOKRE.match(text, pos)
            if not m:
                raise CobolError(f"line {lineno}: unexpected character {text[pos]!r}")
            pos = m.end()
            kind = m.lastgroup
            v = m.group()
            if kind == "ws":
                continue
            if kind == "str":
                toks.append(("str", v[1:-1], lineno))
            elif kind == "num":
                toks.append(("num", v, lineno))
            elif kind == "word":
                toks.append(("word", v, lineno))
            else:
                toks.append(("op", v, lineno))
    toks.append(("eof", "", 0))
    return toks


# --------------------------------------------------------------------------
# PIC handling
# --------------------------------------------------------------------------

EDIT_INSERT = "$,*+-B"  # pure insertion / floating / sign / blank pic chars

_PAREN_RE = re.compile(r"([9Z$*0])\((\d+)\)")


def expand_pic_parens(pic):
    """Replace 9(6)/Z(3)/$(*2)-style repetition with literal characters."""
    return _PAREN_RE.sub(lambda m: m.group(1) * int(m.group(2)), pic)


def parse_pic(pic):
    """Return dict(kind, indig, dec, signed, len[, edit]).

    Edit pictures (containing , . $ * + - B or Z symbols) also carry the
    raw picture in info["edit"]; DISPLAY then routes the field through the
    runtime __edit_fmt() helper. Type/len/dec are computed from the
    underlying unedited picture: '.' acts as implied 'V', '0' as '9', and
    the insertion characters are ignored.
    """
    raw = pic.upper().replace(" ", "")
    signed = raw.startswith("S")
    p = raw[1:] if signed else raw
    has_edit = any(c in p for c in EDIT_INSERT) or "." in p or "Z" in p
    if has_edit:
        # GnuCOBOL store semantics: MOVE truncates edit fields too (verified:
        # MOVE 12345.67 TO PIC ZZZZ.99 stores 2345.67), so the underlying
        # picture must describe real capacity.  Digit slots are 9/0/Z/$/*;
        # ',' '.' B '+' '-' (and a leading S) are not slots -- GnuCOBOL
        # truncates 9BB.99 to a single integer digit -- and a sign symbol in
        # an edit PIC makes the field signed.  $/* behave as digit slots for
        # capacity, so they map to '9' here; __edit_fmt gets the raw picture.
        signed = signed or "-" in p or "+" in p
        under = []
        for c in p:
            if c in ",B+-":
                continue
            if c in "$*" or c == "0":
                under.append("9")
            elif c == ".":
                under.append("V")
            else:
                under.append(c)
        under = "".join(under)
    else:
        under = p
    info = _parse_pic_under(under, signed, pic)
    if has_edit:
        info["edit"] = raw
    return info


def _parse_pic_under(p, signed, pic):
    """Analyse an already-unedited picture string (S prefix removed)."""

    def expand(seg):
        out, i = [], 0
        while i < len(seg):
            c = seg[i]
            if c not in "9VXZ":
                raise CobolError(f"unsupported PIC character {c!r} in {pic!r}")
            if i + 1 < len(seg) and seg[i + 1] == "(":
                j = seg.find(")", i)
                if j < 0:
                    raise CobolError(f"unbalanced PIC parentheses in {pic!r}")
                out.append(c * int(seg[i + 2:j]))
                i = j + 1
            else:
                out.append(c)
                i += 1
        return "".join(out)

    if "V" in p:
        int_part, dec_part = p.split("V", 1)
        int_part, dec_part = expand(int_part), expand(dec_part)
    else:
        int_part, dec_part = expand(p), ""

    if not int_part:
        int_part = "9"

    is_str = "X" in (int_part + dec_part) or "X" in p
    if is_str:
        return {"kind": "str", "len": len(int_part) + len(dec_part),
                "signed": signed, "indig": 0, "dec": 0}
    # i64 codegen capacity: the store modulus 10^indig (int) or
    # 10^(indig+dec) (float) is emitted as a Rust integer literal, which
    # overflows i64 past 18 digits. Reject such PICs with a clear
    # diagnostic instead of generating Rust that cannot compile.
    if dec_part:
        total = len(int_part) + len(dec_part)
        if total > 18:
            raise CobolError(
                f"PIC {pic!r}: {total} digits exceed the 18-digit capacity "
                f"of the i64 codegen (field values could not be stored)")
        return {"kind": "float", "len": len(int_part) + len(dec_part),
                "signed": signed, "indig": len(int_part), "dec": len(dec_part)}
    if len(int_part) > 18:
        raise CobolError(
            f"PIC {pic!r}: {len(int_part)} digits exceed the 18-digit "
            f"capacity of the i64 codegen (field values could not be stored)")
    return {"kind": "int", "len": len(int_part), "signed": signed,
            "indig": len(int_part), "dec": 0}


def field_name(full):
    f = full.replace("-", "_").lower()
    if f in RUST_KEYWORDS or not re.match(r"^[a-z_][a-z0-9_]*$", f):
        f = "_" + f
    return f


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------

class Parser:
    def __init__(self, src):
        self.toks = lex(src)
        self.i = 0
        self.items = []          # data items
        self.paragraphs = []     # {'name', 'body'}
        self.files = {}          # FD registry: NAME -> {name, path, rec}
        self._pending_fd = None  # FD awaiting its record entry
        self.program = None
        self._filler_seq = 0     # unique internal names for FILLER items
        self.conds = {}          # level-88 condition names: NAME -> [cond]
        self._last_fd = None     # FD whose record entry was just read

    # -- token helpers -----------------------------------------------------
    def peek(self, k=0):
        j = self.i + k
        return self.toks[j] if j < len(self.toks) else ("eof", "", 0)

    def next(self):
        t = self.peek()
        self.i += 1
        return t

    def at_word(self, w):
        t = self.peek()
        return t[0] == "word" and t[1].upper() == w

    def at_op(self, s):
        t = self.peek()
        return t[0] == "op" and t[1] == s

    def eat_word(self, w):
        if self.at_word(w):
            self.i += 1
            return True
        return False

    def at_dot(self):
        t = self.peek()
        return t[0] == "op" and t[1] == "."

    def expect_word(self, w):
        if not self.eat_word(w):
            t = self.peek()
            raise CobolError(f"line {t[2]}: expected {w}, found {t[1]!r}")

    def expect_dot(self):
        if not self.at_dot():
            t = self.peek()
            raise CobolError(f"line {t[2]}: expected '.', found {t[1]!r}")
        self.i += 1

    def at_stmt_boundary(self):
        t = self.peek()
        if t[0] == "eof":
            return True
        if t[0] == "op" and t[1] in ".,":
            return True
        if t[0] == "word" and t[1].upper() in STMT_KEYWORDS:
            return True
        # an AT END clause header ends the previous statement (SEARCH/READ
        # inline bodies): stop before AT so it is never parsed as a data name
        if t[0] == "word" and t[1].upper() == "AT" \
                and self.peek(1)[0] == "word" \
                and self.peek(1)[1].upper() == "END":
            return True
        return False

    def ident(self):
        t = self.peek()
        if t[0] != "word":
            raise CobolError(f"line {t[2]}: expected identifier, found {t[1]!r}")
        self.i += 1
        return t[1].upper()

    # -- whole program ------------------------------------------------------
    def parse_program(self):
        self.expect_word("IDENTIFICATION")
        self.expect_word("DIVISION")
        self.expect_dot()
        # Identification entries (PROGRAM-ID., AUTHOR., INSTALLATION.,
        # DATE-WRITTEN., ...): each is terminated by a period. Skip them all
        # up to the next DIVISION keyword or EOF, capturing the PROGRAM-ID
        # value. (The old loop stopped at the first entry-terminating dot,
        # so a second paragraph like AUTHOR. made it fall through to
        # "expected PROCEDURE" -- a real gap the cobsmith fuzzer caught.)
        while True:
            t = self.peek()
            if t[0] == "eof":
                break
            if t[0] == "word" and t[1].upper() in ("DATA", "PROCEDURE"):
                break
            if self.at_dot():
                self.next()          # entry terminator; keep scanning
                continue
            if t[0] == "word" and t[1].upper() == "PROGRAM-ID":
                self.next()
                if self.at_dot():
                    self.next()
                if self.peek()[0] in ("word", "string"):
                    self.program = self.ident()
                continue
            self.next()              # any other entry name / value token

        if self.at_word("DATA"):
            self.parse_data_division()
        self.expect_word("PROCEDURE")
        self.expect_word("DIVISION")
        self.expect_dot()
        self.parse_procedure_division()
        if not self.paragraphs:
            self.paragraphs.append({"name": None, "body": [], "sec": None})
        return self

    # -- DATA DIVISION ------------------------------------------------------
    def parse_data_division(self):
        self.expect_word("DATA")
        self.expect_word("DIVISION")
        self.expect_dot()
        prefix_stack = []  # [(level, name)]
        while True:
            t = self.peek()
            if t[0] == "eof":
                raise CobolError("DATA DIVISION never reaches PROCEDURE DIVISION")
            if t[0] == "word" and t[1].upper() == "PROCEDURE":
                break
            if t[0] == "word" and t[1].upper() in ("WORKING-STORAGE", "LOCAL-STORAGE",
                                                    "FILE", "REPORT"):
                self.next()
                self.expect_word("SECTION")
                self.expect_dot()
                self._last_fd = None
                continue
            if t[0] == "word" and t[1].upper() == "SD":
                raise CobolError(
                    f"line {t[2]}: SD (sort-file) records and file-based "
                    "SORT ... USING/GIVING are not supported in v1 (see the "
                    "ROADMAP non-goals); to generate programs cobol2rust "
                    "accepts, use crustsmith --compat cobol2rust")
            if t[0] == "word" and t[1].upper() == "FD":
                self._last_fd = None
                self._parse_fd()
                continue
            self.parse_data_entry(prefix_stack)

    def _parse_fd(self):
        """FD name <informational clauses> .

        Accepts and ignores the informational clauses real programs carry
        (audit F21): BLOCK CONTAINS n [TO m] RECORDS|CHARACTERS, RECORD
        CONTAINS ..., LABEL RECORDS ARE|IS ..., ORGANIZATION IS ...,
        ACCESS MODE IS ..., RELATIVE KEY ..., RESERVE n AREA[S], DATA
        RECORD[S] ARE ..., RECORDING MODE IS x.  VALUE OF FILE-ID is
        captured because it names the file."""
        self.next()
        fname = self.ident().upper()
        path = None
        while not self.at_dot():
            t = self.peek()
            if t[0] == "eof":
                raise CobolError(f"line {t[2]}: unterminated FD description")
            if t[0] == "word" and t[1].upper() in ("VALUE", "VALUES"):
                self.next()
                self.eat_word("OF")
                self.expect_word("FILE-ID")
                self.eat_word("IS")
                t = self.next()
                if t[0] != "str":
                    raise CobolError(
                        f"line {t[2]}: FILE-ID expects a quoted path")
                path = t[1]
            else:
                self.next()                  # informational clause: ignored
        self.expect_dot()
        self._pending_fd = {"name": fname, "path": path}

    def _occurs_clause(self, item):
        """OCCURS n [TO m] [TIMES] [DEPENDING ON var] on an elementary item
        or a group (cobol2rust#10); the OCCURS word is next."""
        self.next()
        t = self.next()
        if t[0] != "num":
            raise CobolError(f"line {t[2]}: OCCURS expects a count")
        n = int(float(t[1]))
        if n < 1:
            raise CobolError(f"line {t[2]}: OCCURS count must be >= 1")
        lo = 1
        if self.at_word("TO") or self.at_word("THROUGH"):
            self.next()
            t2 = self.next()
            if t2[0] != "num":
                raise CobolError(f"line {t2[2]}: OCCURS n TO expects "
                                 "an upper count")
            lo = n
            n = int(float(t2[1]))
            if n < lo:
                raise CobolError(f"line {t2[2]}: OCCURS range is lo TO "
                                 "hi, got hi < lo")
        self.eat_word("TIMES")
        if self.at_word("DEPENDING"):
            self.next()
            self.expect_word("ON")
            vt = self.next()
            if vt[0] != "word":
                raise CobolError(f"line {vt[2]}: DEPENDING ON expects a "
                                 "numeric data name")
            # allocate for the max; runtime length = the odo variable
            item["occurs"] = n
            item["odo"] = {"var": vt[1].upper(), "min": lo, "max": n}
        else:
            item["occurs"] = n

    def parse_data_entry(self, prefix_stack):
        t = self.next()
        if t[0] == "num":
            level = int(t[1])
        elif t[0] == "word" and t[1].upper() == "77":
            level = 77
        else:
            raise CobolError(f"line {t[2]}: expected record level, found {t[1]!r}")
        if level == 88:
            return self._parse_88(t[2])
        if level == 1 and self._pending_fd is None and self._last_fd:
            raise CobolError(
                f"line {t[2]}: FD {self._last_fd} has more than one record "
                "description; record areas that share storage are not "
                "supported yet (audit F20)")
        name = self.ident()

        # REDEFINES target: a sibling declared earlier at the same level.
        # The byte layout that makes both names views of one storage area
        # is computed in CodeGen (_layout).
        redefines = None
        if self.eat_word("REDEFINES"):
            redefines = self.ident()
            if level in (66, 77, 88):
                raise CobolError(f"line {t[2]}: REDEFINES on a level "
                                 f"{level} item is not supported")

        # FILLER is not a referenceable name, and several FILLERs may
        # share one parent (COBOL). Give each a unique internal name and
        # mark it so CodeGen keeps it out of the name tables -- it still
        # gets storage and takes part in group MOVE / DISPLAY / INITIALIZE
        # like any other elementary field.
        is_filler = name.upper() == "FILLER"
        if is_filler:
            self._filler_seq += 1
            name = "FILLER-%03d" % self._filler_seq

        # pop group prefixes at or below this level
        while prefix_stack and prefix_stack[-1][0] >= level:
            prefix_stack.pop()
        # 77-level items are record-independent: never group members, even
        # when they appear between group entries.
        if level == 77:
            full, parents = name, []
        else:
            full = (prefix_stack[-1][1] + "-" + name) if prefix_stack else name
            parents = [p[1] for p in prefix_stack]
            prefix_stack.append((level, full))

        item = {"name": full, "short": name, "level": level,
                "field": field_name(full), "pic": None, "value": None,
                "parents": parents, "filler": is_filler, "line": t[2],
                "usage": "display"}
        if redefines is not None:
            tgt = (parents[-1] + "-" + redefines) if parents else redefines
            prev = next((x for x in reversed(self.items)
                         if x["name"] == tgt and x["level"] == level), None)
            if prev is None:
                raise CobolError(
                    f"line {t[2]}: {name} REDEFINES {redefines}: no item "
                    f"{redefines} at level {level:02d} directly before it")
            item["redefines"] = tgt
        # usage declared on a group applies to its elementary items
        for g in reversed(parents):
            gi = next((x for x in self.items if x["name"] == g), None)
            if gi is not None and gi.get("usage") == "comp3":
                item["usage"] = "comp3"
                break

        # optional PIC
        pic = None
        if self.at_word("PIC") or self.at_word("PICTURE"):
            self.next()
            self.eat_word("IS")
            pic = self.read_pic()
            item["pic"] = pic
            info = parse_pic(pic)
            item["picinfo"] = info
            item["type"] = {"int": "i64", "float": "f64", "str": "str"}[info["kind"]]
            item["len"] = info["len"]
            item["dec"] = info["dec"]

            # optional VALUE [IS]
            if self.at_word("VALUE") or self.at_word("VALUES"):
                self.next()
                self.eat_word("IS")
                self.eat_word("ARE")
                item["value"] = self.parse_item()
        else:
            # group level -> no code of its own (fields are flattened)
            item["picinfo"] = {"kind": "group", "len": 0, "dec": 0, "signed": False}
            item["type"] = "group"
            item["len"] = 0
            item["dec"] = 0
            # skip to the terminating period of the entry
            while not self.at_dot() and self.peek()[0] != "eof":
                if self.at_word("PIC"):
                    break
                if self.at_word("COMP-3") or self.at_word("PACKED-DECIMAL"):
                    item["usage"] = "comp3"
                    self.next()
                    continue
                if self.at_word("VALUE") or self.at_word("VALUES"):
                    # group VALUE: a figurative constant fills every
                    # elementary field that has no VALUE of its own
                    vl = self.next()[2]
                    self.eat_word("IS")
                    v = self.parse_item()
                    if not v.get("fig"):
                        raise CobolError(
                            f"line {vl}: VALUE on group {name} with a "
                            "literal is not supported yet (only figurative "
                            "constants: SPACES, ZEROS, ALL \"x\", ...; "
                            "audit D19)")
                    item["value"] = v
                    continue
                if self.at_word("OCCURS"):
                    self._occurs_clause(item)
                    continue
                u = self.peek()
                if u[0] == "word" and (
                        u[1].upper() in ("USAGE", "INDEX", "POINTER",
                                         "BINARY", "COMP", "COMPUTATIONAL",
                                         "COMP-1", "COMP-2", "COMP-4",
                                         "COMP-5", "COMP-X", "NATIVE")
                        or u[1].upper().startswith("BINARY-")
                        or u[1].upper().endswith("-POINTER")):
                    # an elementary item without PIC (USAGE INDEX,
                    # BINARY-LONG, POINTER, ...) -- it used to be taken
                    # for an empty group
                    if u[1].upper() == "USAGE":
                        self.next()
                        self.eat_word("IS")
                        u = self.peek()
                    raise CobolError(
                        f"line {u[2]}: {name}: USAGE {u[1].upper()} without "
                        "PIC is not supported yet (audit N09 native binary, "
                        "N11 USAGE INDEX, N12 pointers)")
                self.next()

        # Clause tail: USAGE (with or without the keyword) and VALUE may
        # appear in either order -- cobsmith emits "PIC 9999 COMP-3 VALUE
        # 8047". COMP-3 / PACKED-DECIMAL is accepted as DISPLAY-equivalent
        # storage: cobol2rust models numbers as i64/f64 rather than physical
        # packing, which affects layout only, not observable behaviour.
        while True:
            if self.at_word("USAGE"):
                self.next()
                self.eat_word("IS")
            t = self.peek()
            if t[0] == "word" and t[1].upper() in ("DISPLAY", "COMP-3",
                                                   "PACKED-DECIMAL"):
                item["usage"] = ("display" if t[1].upper() == "DISPLAY"
                                 else "comp3")
                self.next()
                continue
            if t[0] == "word" and t[1].upper() in (
                    "COMP-1", "COMP-2", "COMP-4", "COMP-5", "COMP-6",
                    "COMP-U", "BINARY", "INDEX", "POINTER", "NATIVE"):
                raise CobolError(
                    f"line {t[2]}: USAGE {t[1]} is not supported "
                    "(cobol2rust models numbers as i64/f64; only DISPLAY "
                    "and COMP-3 storage are handled)")
            if self.at_word("VALUE") or self.at_word("VALUES"):
                self.next()
                self.eat_word("IS")
                self.eat_word("ARE")
                item["value"] = self.parse_item()
                continue
            break

        # OCCURS n [TO m] [TIMES] [DEPENDING ON var] -- tables (M5)
        if self.at_word("OCCURS"):
            self._occurs_clause(item)
            # VALUE may trail OCCURS: PIC X(3) OCCURS 2 VALUE "ab"
            if self.at_word("VALUE") or self.at_word("VALUES"):
                self.next()
                self.eat_word("IS")
                self.eat_word("ARE")
                item["value"] = self.parse_item()
        self.expect_dot()
        self.items.append(item)
        # an FD's record area is the 01 entry that follows the FD line
        if self._pending_fd is not None:
            fd = self._pending_fd
            fd["rec"] = item
            if fd["path"] is None:
                # path may also trail the record entry
                if self.at_word("VALUE") or self.at_word("VALUES"):
                    self.next()
                    self.eat_word("OF")
                    self.expect_word("FILE-ID")
                    self.eat_word("IS")
                    fd["path"] = self.next()[1]
                else:
                    fd["path"] = fd["name"].lower() + ".dat"
            self.files[fd["name"]] = fd
            self._pending_fd = None
            self._last_fd = fd["name"]

    def _parse_88(self, line):
        """88 cond-name VALUE[S] [IS|ARE] lit [THRU lit] [, lit ...]
        [WHEN SET TO FALSE [IS] lit] .

        A condition name has no storage: it names a test of the most
        recently declared data item (its conditional variable)."""
        name = self.ident()
        parent = next((it for it in reversed(self.items)
                       if it["level"] != 66), None)
        if parent is None:
            raise CobolError(f"line {line}: level 88 {name} has no "
                             "conditional variable before it")
        if parent["type"] == "group":
            raise CobolError(
                f"line {line}: level 88 {name} on group item "
                f"{parent['short']} is not supported yet (only elementary "
                "conditional variables; audit D03)")
        if not (self.eat_word("VALUE") or self.eat_word("VALUES")):
            raise CobolError(f"line {line}: level 88 {name} needs a VALUE "
                             "clause")
        self.eat_word("IS")
        self.eat_word("ARE")
        values = []
        while True:
            if self.at_op(","):
                self.next()
                continue
            t = self.peek()
            if self.at_dot() or t[0] == "eof" or self.at_word("WHEN") \
                    or (t[0] == "word" and t[1].upper() not in
                        _FIGURATIVES):
                break
            lo = self.parse_item()
            hi = None
            if self.eat_word("THRU") or self.eat_word("THROUGH"):
                hi = self.parse_item()
            values.append((lo, hi))
        if not values:
            raise CobolError(f"line {line}: level 88 {name}: expected a "
                             "literal after VALUE")
        false_val = None
        if self.eat_word("WHEN"):
            self.expect_word("SET")
            self.expect_word("TO")
            self.expect_word("FALSE")
            self.eat_word("IS")
            false_val = self.parse_item()
        self.expect_dot()
        cond = {"name": name, "var": parent["name"], "values": values,
                "false": false_val, "line": line}
        self.conds.setdefault(name, []).append(cond)
        return None

    def _cond_ref(self, name, line):
        """The single condition named `name` (unqualified)."""
        cands = self.conds[name]
        if len(cands) > 1:
            raise CobolError(f"line {line}: condition name {name} is "
                             "declared more than once; qualification is not "
                             "supported yet (audit M10)")
        return cands[0]

    def _cond_var_node(self, cond, ref):
        """The conditional variable as an operand, keeping ref's subscript."""
        if ref["k"] == "sub":
            return {"k": "sub", "name": cond["var"], "idx": ref["idx"],
                    "dec": 0, "line": ref.get("line")}
        return {"k": "var", "name": cond["var"], "dec": 0,
                "line": ref.get("line")}

    def at_cond_name(self):
        t = self.peek()
        return t[0] == "word" and t[1].upper() in self.conds

    def parse_cond_name(self):
        """IF cond-name -> (var = v1) OR (var >= lo AND var <= hi) ..."""
        ref = self.parse_item()
        cond = self._cond_ref(ref["name"], ref.get("line"))
        var = self._cond_var_node(cond, ref)
        clauses, ops = [], []
        for lo, hi in cond["values"]:
            if hi is None:
                cl = {"k": "cmp", "op": "=", "l": var, "r": lo}
            else:
                cl = {"k": "cond", "ops": ["AND"], "clauses": [
                    {"k": "cmp", "op": ">=", "l": var, "r": lo},
                    {"k": "cmp", "op": "<=", "l": var, "r": hi}]}
            if clauses:
                ops.append("OR")
            clauses.append(cl)
        return {"k": "cond", "clauses": clauses, "ops": ops}

    def read_pic(self):
        PICW = re.compile(r"[0-9SVXZPB]+")
        pl = None                      # line the picture started on
        chars = ""
        while True:
            t = self.peek()
            if pl is None:
                if t[0] == "eof":
                    break
                pl = t[2]
            if t[2] != pl:
                break                  # pictures live on a single line
            if t[0] == "word":
                w = t[1].upper()
                if w in STMT_KEYWORDS or w.startswith("VALUE"):
                    break
                if PICW.fullmatch(w) and w[0] in "0123456789SVXZPB":
                    chars += w
                    self.next()
                    continue
                break
            if t[0] == "num":
                chars += t[1]
                self.next()
                continue
            if t[0] == "op" and t[1] in "(),$*+-,":
                chars += t[1]
                self.next()
                continue
            if t[0] == "op" and t[1] == ".":
                # A '.' is a decimal point INSIDE the picture only when more
                # picture characters follow it on the same line; otherwise it
                # is the statement-terminating period.
                nx = self.peek(1)
                picish = (nx[0] == "num" or
                          (nx[0] == "word" and PICW.fullmatch(nx[1].upper())))
                if picish and nx[2] == t[2]:
                    chars += "."
                    self.next()
                    continue
                break
            break
        if not chars:
            raise CobolError(f"line {t[2]}: malformed PIC clause")
        return chars

    # -- items / expressions --------------------------------------------------
    def parse_item(self):
        t = self.peek()
        if t[0] == "op" and t[1] in ("-", "+"):
            neg = t[1] == "-"
            self.next()
            inner = self.parse_item()
            if inner["k"] == "num":
                if neg:
                    inner["v"] = -inner["v"]
                return inner
            if not neg:
                raise CobolError(f"line {t[2]}: unary + applies only to "
                                 "numeric literals")
            return {"k": "neg", "op": inner}
        if t[0] == "num":
            self.next()
            if "." in t[1]:
                dec = len(t[1].split(".", 1)[1])
                return {"k": "num", "v": float(t[1]), "dec": dec}
            return {"k": "num", "v": int(t[1]), "dec": 0}
        if t[0] == "str":
            self.next()
            return {"k": "str", "v": t[1], "dec": 0}
        if t[0] == "word":
            w = t[1].upper()
            if w in ("ZERO", "ZEROS", "ZEROES"):
                self.next()
                return {"k": "num", "v": 0, "dec": 0, "fig": True}
            if w in ("HIGH-VALUE", "HIGH-VALUES"):
                self.next()
                return {"k": "str", "v": "\xff", "dec": 0, "fig": True}
            if w in ("LOW-VALUE", "LOW-VALUES"):
                self.next()
                return {"k": "str", "v": "\x00", "dec": 0, "fig": True}
            if w == "SPACE" or w == "SPACES":
                self.next()
                return {"k": "str", "v": " ", "dec": 0, "fig": True}
            if w in ("QUOTE", "QUOTES"):
                self.next()
                return {"k": "str", "v": '"', "dec": 0, "fig": True}
            if w == "ALL" and self.peek(1)[0] == "word" and \
                    self.peek(1)[1].upper() in _FIGURATIVES | {"QUOTE",
                                                              "QUOTES"}:
                self.next()                    # ALL SPACES == SPACES
                return self.parse_item()
            if w == "ALL" and self.peek(1)[0] == "str":
                # ALL "lit": the literal repeated to fill the other operand
                self.next()
                v = self.next()[1]
                if not v:
                    raise CobolError(f"line {t[2]}: ALL needs a non-empty "
                                     "literal")
                return {"k": "str", "v": v, "dec": 0, "fig": True}
            if w in STMT_KEYWORDS:
                raise CobolError(f"line {t[2]}: {w!r} used where an operand was expected")
            self.next()
            node = {"k": "var", "name": w, "dec": 0, "line": t[2]}
            if self.at_op("("):
                self.next()
                idx = self.parse_expr()
                if not self.at_op(")"):
                    raise CobolError(f"line {t[2]}: unbalanced ( in "
                                     f"subscript {w}(")
                self.next()
                node = {"k": "sub", "name": w, "idx": idx, "dec": 0,
                        "line": t[2]}
            return node
        raise CobolError(f"line {t[2]}: expected an operand, found {t[1]!r}")

    def parse_expr(self):
        node = self.parse_term()
        while True:
            t = self.peek()
            if t[0] == "op" and t[1] in "+-":
                self.next()
                rhs = self.parse_term()
                node = {"k": "bin", "op": t[1], "l": node, "r": rhs}
            else:
                break
        return node

    def parse_term(self):
        node = self.parse_power()
        while True:
            t = self.peek()
            if t[0] == "op" and t[1] in "*/":
                self.next()
                rhs = self.parse_power()
                node = {"k": "bin", "op": t[1], "l": node, "r": rhs}
            else:
                break
        return node

    def parse_power(self):
        # ** (audit A12): exponentiation binds tighter than * / and is
        # right-associative, like COBOL's.  Two adjacent '*' ops form '**'
        # -- the lexer keeps them as separate ops so PIC '**' edit strings
        # (WS PIC **9.99) are untouched.
        node = self.parse_factor()
        t = self.peek()
        if (t[0] == "op" and t[1] == "*"
                and self.peek(1)[0] == "op" and self.peek(1)[1] == "*"):
            self.next()
            self.next()
            node = {"k": "bin", "op": "**", "l": node,
                    "r": self.parse_power()}
        return node

    def parse_factor(self):
        t = self.peek()
        if t[0] == "op" and t[1] == "-":
            self.next()
            return {"k": "neg", "op": self.parse_factor()}
        if t[0] == "op" and t[1] == "(":
            self.next()
            e = self.parse_expr()
            if not (self.peek()[0] == "op" and self.peek()[1] == ")"):
                raise CobolError(f"line {self.peek()[2]}: expected ')'")
            self.next()
            return e
        return self.parse_item()

    def parse_cond(self):
        clauses, ops = [], []
        clauses.append(self.parse_cond_clause())
        while self.at_word("AND") or self.at_word("OR"):
            conj = self.next()[1].upper()
            # Abbreviated relation condition (audit K03): after AND/OR,
            # '<rel-op> operand' or a bare 'operand' repeats the previous
            # relation with the same left operand -- 'A = 1 OR 3' means
            # 'A = 1 OR A = 3', 'A > 1 AND < 5' means 'A > 1 AND A < 5'.
            prev = clauses[-1]
            if prev["k"] == "cmp" and not self.at_word("NOT"):
                t = self.peek()
                if t[0] == "op" and t[1] in ("=", ">", "<", ">=", "<=",
                                             "<>", "!="):
                    op = self.next()[1]
                    clauses.append({"k": "cmp",
                                    "op": "<>" if op == "!=" else op,
                                    "l": prev["l"],
                                    "r": self.parse_expr()})
                    ops.append(conj)
                    continue
                # A relation word (IS / EQUAL / GREATER / ...) or a
                # comparison op after the operand means a FULL condition
                # follows ('OR B IS EQUAL TO C'), not an abbreviated one;
                # only a statement boundary or statement keyword may end
                # the bare operand ('OR 3.', 'OR 3 STOP-RUN'-style).
                t1 = self.peek(1)
                rel_cont = (
                    t1[0] == "word" and t1[1].upper() in
                    ("IS", "EQUAL", "GREATER", "LESS", "THAN", "TO", "NOT",
                     "CONTAINS")) or (
                    t1[0] == "op" and t1[1] in ("=", ">", "<", ">=", "<=",
                                                "<>", "!="))
                if (t[0] in ("num", "word") and not rel_cont
                        and self._starts_stmt(t1)):
                    clauses.append({"k": "cmp", "op": prev["op"],
                                    "l": prev["l"],
                                    "r": self.parse_expr()})
                    ops.append(conj)
                    continue
            ops.append(conj)
            clauses.append(self.parse_cond_clause())
        return {"k": "cond", "clauses": clauses, "ops": ops}

    def _starts_stmt(self, t):
        """True when a token can only begin (or end) a statement -- used to
        recognise the bare operand of an abbreviated relation condition."""
        if t[0] in ("op", "eof") and t[1] in (".", None):
            return True
        return t[0] == "word" and t[1].upper() in STMT_KEYWORDS

    def parse_cond_clause(self):
        neg = False
        if self.at_word("NOT"):
            self.next()
            neg = True
            inner = self.parse_cond_clause()
            return {"k": "not", "c": inner}
        # parenthesized condition: ( ... ) possibly containing AND/OR
        if self.at_op("("):
            self.next()
            inner = self.parse_cond()
            if not (self.peek()[0] == "op" and self.peek()[1] == ")"):
                raise CobolError(f"line {self.peek()[2]}: expected ')'")
            self.next()
            return {"k": "not", "c": inner} if neg else inner
        if self.at_cond_name():
            return self.parse_cond_name()
        left = self.parse_expr()
        is_op = self.eat_word("IS")
        if self.at_word("NOT"):
            self.next()
            neg = not neg
            self.eat_word("IS")   # IS NOT form: x IS NOT = y
        op = None
        t = self.peek()
        if t[0] == "op" and t[1] in ("=", ">", "<", ">=", "<=", "<>", "!="):
            op = self.next()[1]
            if op == "!=":
                op = "<>"
        elif is_op:
            op, neg2 = self._eval_rel()
            if neg2 != neg:
                op = {"=": "<>", "<>": "=", ">": "<=", "<": ">=",
                      ">=": "<", "<=": ">"}[op]
                neg = False
        right = self.parse_expr()
        cmp = {"k": "cmp", "op": op, "l": left, "r": right}
        return {"k": "not", "c": cmp} if neg else cmp

    # -- PROCEDURE DIVISION --------------------------------------------------
    def parse_procedure_division(self):
        cur = {"name": None, "body": [], "sec": None}
        sec = None
        while True:
            t = self.peek()
            if t[0] == "eof":
                break
            # section header: NAME SECTION [priority].  A section is a
            # procedure range: its own leading statements plus every
            # paragraph up to the next section header.
            if t[0] == "word" and self.peek(1)[0] == "word" \
                    and self.peek(1)[1].upper() == "SECTION" \
                    and t[1].upper() not in STMT_KEYWORDS:
                if t[1].upper() == "DECLARATIVES":
                    raise CobolError(f"line {t[2]}: DECLARATIVES are not "
                                     "supported (audit P06)")
                name = self.next()[1].upper()
                self.next()                      # SECTION
                if self.peek()[0] == "num":
                    self.next()                  # segment priority: ignored
                self.expect_dot()
                self.paragraphs.append(cur)
                sec = name
                cur = {"name": name, "body": [], "sec": sec,
                       "section": True}
                continue
            # paragraph header: NAME.
            if t[0] == "word" and self.peek(1)[0] == "op" and self.peek(1)[1] == "." \
                    and t[1].upper() not in STMT_KEYWORDS:
                name = self.next()[1].upper()
                self.next()  # the dot
                self.paragraphs.append(cur)
                cur = {"name": name, "body": [], "sec": sec}
                continue
            stmt, closed = self.parse_stmt()
            cur["body"].append(stmt)
            if cur["name"] is not None:
                # Inside a *named* paragraph.  In COBOL a period terminates a
                # *sentence*, never a paragraph: a paragraph runs from its
                # header to the next paragraph/section header or the end of
                # the PROCEDURE DIVISION.  So keep accumulating statements
                # here instead of splitting on every period -- otherwise
                # `PERFORM para` (and PERFORM THRU / n TIMES para) would jump
                # to the paragraph's first sentence and its <end> marker would
                # pop the return stack after just that one statement, skipping
                # the rest of the paragraph.  (cobsmith fuzz seed 1: the
                # `PERFORM P03-LOGIC.` that ends the implicit main only ran
                # P03-LOGIC's first COMPUTE and then fell through to P01-LOGIC,
                # so the program printed an extra line and never hit the
                # paragraph's STOP RUN.)  The period, if any, is consumed by
                # the statement itself (closed) or eaten here; an unnamed
                # (implicit-main) chunk keeps the historical per-sentence
                # split, which is laid out sequentially and falls through
                # anyway, so it never suffers the PERFORM bug.
                if not closed and self.at_dot():
                    self.next()
                continue
            if closed:
                self.paragraphs.append(cur)
                cur = {"name": None, "body": [], "sec": sec}
                continue
            if self.at_dot():
                self.next()
                self.paragraphs.append(cur)
                cur = {"name": None, "body": [], "sec": sec}
                continue
            # otherwise: statement had no trailing period; keep parsing
        self.paragraphs.append(cur)

    def _parse_block(self, end_kw):
        body = []
        closed_by_period = False
        # why the block ended: 'scope' (end_kw consumed), 'else', 'period',
        # 'eof'. Callers may need the distinction -- e.g. st_if must not let
        # a following ELSE bind to an IF already closed by its END-IF.
        self._block_stop = None
        while True:
            t = self.peek()
            if t[0] == "eof":
                closed_by_period = True
                self._block_stop = "eof"
                break
            if t[0] == "word" and t[1].upper() == end_kw:
                self.next()
                self._block_stop = "scope"
                break
            if t[0] == "word" and t[1].upper() == "ELSE":
                self._block_stop = "else"
                break  # ELSE terminates the THEN branch of an IF
            if self.at_dot():
                self.next()
                closed_by_period = True
                self._block_stop = "period"
                break
            body.append(self.parse_stmt()[0])
        return body, closed_by_period

    def parse_stmt(self):
        t = self.peek()
        if t[0] != "word":
            raise CobolError(f"line {t[2]}: expected a statement, found {t[1]!r}")
        w = t[1].upper()
        handler = getattr(self, "st_" + w.lower().replace("-", "_"), None)
        if handler is None:
            raise CobolError(f"line {t[2]}: unsupported or unknown statement {w!r}")
        res = handler()
        if isinstance(res, tuple):
            return res
        closed = bool(res.get("closed")) if isinstance(res, dict) else False
        return res, closed

    # MOVE
    def st_move(self):
        self.next()
        srcs = []
        while not self.at_word("TO") and self.peek()[0] != "eof":
            srcs.append(self.parse_item())
            if self.at_dot():
                break
        if not self.at_word("TO"):
            raise CobolError(f"line {self.peek()[2]}: MOVE requires TO")
        self.next()
        dests = []
        while True:
            dests.append(self.parse_item())
            if self.at_stmt_boundary():
                break
        if len(srcs) == 1 and len(dests) > 1:
            pass  # broadcast
        elif len(srcs) != len(dests) and len(srcs) != 1:
            raise CobolError("MOVE: source/destination count mismatch")
        return {"k": "move", "srcs": srcs, "dests": dests, "closed": False}

    # ADD / SUBTRACT
    def st_add(self):
        return self._arith("add")

    def st_subtract(self):
        return self._arith("subtract")

    def _arith(self, kind):
        self.next()
        terms = []
        stops = {"TO", "FROM"} if kind == "subtract" else {"TO"}
        while self.peek()[0] != "eof" and not any(self.at_word(w) for w in stops):
            terms.append(self.parse_item())
        if not terms:
            raise CobolError(f"{kind.upper()}: expected at least one operand")
        if self.at_word("FROM"):
            mode = "from"          # SUBTRACT a FROM b [GIVING c]
        elif self.at_word("TO"):
            mode = "to"            # ADD/SUBTRACT a TO b [GIVING c]
        else:
            raise CobolError(f"{kind.upper()}: expected TO or FROM")
        self.next()
        dest = self.parse_item()
        giving = None
        if self.eat_word("GIVING"):
            giving = self.parse_item()
        rounded = self.eat_word("ROUNDED")
        return {"k": kind, "terms": terms, "dest": dest, "mode": mode,
                "giving": giving, "rounded": rounded, "closed": False}

    # MULTIPLY / DIVIDE
    def st_multiply(self):
        self.next()
        a = self.parse_item()
        self.expect_word("BY")
        b = self.parse_item()
        giving = None
        if self.eat_word("GIVING"):
            giving = self.parse_item()
        rounded = self.eat_word("ROUNDED")
        return {"k": "multiply", "a": a, "b": b, "giving": giving,
                "rounded": rounded, "closed": False}

    def st_divide(self):
        self.next()
        a = self.parse_item()
        into = self.eat_word("INTO")
        if into:
            b = self.parse_item()
            a, b = b, a  # DIVIDE a INTO b  ==  b / a
        else:
            self.expect_word("BY")
            b = self.parse_item()
        giving = None
        if self.eat_word("GIVING"):
            giving = self.parse_item()
        remainder = None
        if self.eat_word("REMAINDER"):
            remainder = self.parse_item()
        rounded = self.eat_word("ROUNDED")
        if giving is None:
            raise CobolError("DIVIDE: GIVING clause required in cobol2rust v1")
        return {"k": "divide", "a": a, "b": b, "giving": giving,
                "remainder": remainder, "rounded": rounded, "closed": False}

    # COMPUTE
    def st_compute(self):
        self.next()
        dest = self.parse_item()
        if not (self.peek()[0] == "op" and self.peek()[1] == "="):
            raise CobolError(f"line {self.peek()[2]}: COMPUTE expects '=' after destination")
        self.next()
        expr = self.parse_expr()
        rounded = self.eat_word("ROUNDED")
        return {"k": "compute", "dest": dest, "expr": expr,
                "rounded": rounded, "closed": False}

    # -- shared piece: a STRING/UNSTRING source with optional DELIMITED BY --
    def _delimited_src(self):
        """Parse one source operand plus its optional DELIMITED BY clause.
        Returns (item, delim) where delim is None for SIZE (whole field),
        a str for a literal/space delimiter."""
        src = self.parse_item()
        delim = None
        if self.at_word("DELIMITED"):
            self.next()
            self.expect_word("BY")
            self.eat_word("ALL")          # ALL == first occurrence for us
            if self.at_word("SIZE"):
                self.next()
                delim = None
            elif self.at_word("SPACE") or self.at_word("SPACES"):
                self.next()
                delim = " "
            else:
                lit = self.parse_item()
                if lit["k"] != "str":
                    raise CobolError(
                        f"line {lit.get('line', '?')}: DELIMITED BY expects "
                        "a literal, SPACE, or SIZE")
                delim = lit["v"]
        return src, delim

    def _parse_size_error(self, end_kw):
        """Parse trailing [NOT] ON SIZE ERROR stmts clauses (either/both order).
        Returns (on_body, noton_body), each None when absent."""
        on_body = None
        noton_body = None
        while True:
            not_on = self.at_word("NOT")
            if not_on:
                self.next()
            if not self.at_word("ON"):
                break
            self.next()
            self.expect_word("SIZE")
            self.expect_word("ERROR")
            body, _ = self._parse_size_body(end_kw)
            if not_on:
                noton_body = body
            else:
                on_body = body
        return on_body, noton_body

    def _parse_size_body(self, end_kw):
        """Statements of an ON/NOT ON SIZE ERROR clause: stop at end_kw, a
        period, EOF, or a trailing 'NOT ON SIZE ERROR' clause header."""
        body = []
        while True:
            t = self.peek()
            if t[0] == "eof" or self.at_dot():
                break
            if t[0] == "word" and t[1].upper() == end_kw:
                break
            if t[0] == "word" and t[1].upper() == "NOT" \
               and self.peek(1)[0] == "word" \
               and self.peek(1)[1].upper() in ("ON", "AT"):
                break
            body.append(self.parse_stmt()[0])
        return body, False

    # ACCEPT ident FROM DATE -- system date YYYYMMDD into the field
    def st_accept(self):
        self.next()
        dest = self.parse_item()
        self.expect_word("FROM")
        unit = self.ident()
        return {"k": "accept", "dest": dest, "unit": unit, "closed": False}

    # STRING a [DELIMITED BY x] ... INTO b
    def st_string(self):
        self.next()
        parts = []
        while not self.at_word("INTO"):
            if self.peek()[0] == "eof" or self.at_dot():
                raise CobolError(f"line {self.peek()[2]}: STRING expects INTO")
            parts.append(self._delimited_src())
        if not parts:
            raise CobolError("STRING: no source items")
        self.expect_word("INTO")
        dest = self.parse_item()
        if self.at_word("WITH"):
            raise CobolError("STRING WITH POINTER is not supported yet")
        on_body, noton_body = self._parse_size_error("END-STRING")
        closed = False
        if self.at_word("END-STRING"):
            self.next()
            # NB: a scope terminator does NOT close the sentence. The
            # paragraph/block loop owns the trailing period and uses the
            # statement's `closed` flag to end the paragraph. Setting
            # closed=True here made `END-STRING.` leave a stray '.' that
            # the next parse_stmt() rejected (cobsmith fuzz seed 12).
            # We leave closed=False; the loop consumes the period via
            # at_dot() and ends the paragraph itself.
        return {"k": "string", "parts": parts, "dest": dest,
                "onsize": on_body, "notonsize": noton_body, "closed": closed}

    # UNSTRING src [DELIMITED BY x] INTO a[, b ...] [COUNT IN n]
    def st_unstring(self):
        self.next()
        src, delim = self._delimited_src()
        self.expect_word("INTO")
        # COBOL separates receiving fields with spaces; commas tolerated too.
        # Stop at any statement keyword (COUNT, END-UNSTRING, the next stmt...).
        dests = []
        while True:
            t = self.peek()
            if t[0] == "eof" or self.at_dot():
                break
            if t[0] == "word" and (t[1].upper() in STMT_KEYWORDS
                                   or t[1].upper() in ("COUNT", "COUNTS")):
                break
            # "ON SIZE ERROR" (no NOT) would otherwise be eaten as a dest id
            if t[0] == "word" and t[1].upper() == "ON" \
               and self.peek(1)[0] == "word" and self.peek(1)[1].upper() == "SIZE":
                break
            dests.append(self.parse_item())
            if self.peek()[0] == "op" and self.peek()[1] == ",":
                self.next()          # comma separator; keep going
        count = None
        counts = None
        if self.at_word("COUNT"):
            self.next()
            self.expect_word("IN")
            count = self.parse_item()
        elif self.at_word("COUNTS"):
            self.next()
            self.expect_word("IN")
            counts = []
            while True:
                t = self.peek()
                if t[0] == "eof" or self.at_dot():
                    break
                if t[0] == "word" and (t[1].upper() in STMT_KEYWORDS
                                       or t[1].upper() in ("COUNT", "COUNTS")):
                    break
                counts.append(self.parse_item())
        on_body, noton_body = self._parse_size_error("END-UNSTRING")
        closed = False
        if self.at_word("END-UNSTRING"):
            self.next()
            # scope terminator only -- see st_string note; the loop owns
            # the trailing period (cobsmith fuzz seed 12).
        return {"k": "unstring", "src": src, "delim": delim, "dests": dests,
                "count": count, "counts": counts,
                "onsize": on_body, "notonsize": noton_body, "closed": closed}

    # DISPLAY
    def st_display(self):
        self.next()
        items = []
        while not self.at_stmt_boundary():
            items.append(self.parse_item())
        if not items:
            raise CobolError("DISPLAY: no items")
        return {"k": "display", "items": items, "closed": False}

    # EVALUATE -- desugared into a chain of nested IF nodes
    def st_evaluate(self):
        self.next()
        truthy = False
        negate = False
        if self.at_word("TRUE"):
            self.next()
            truthy = True
        elif self.at_word("FALSE"):
            self.next()
            negate = True
        selector = None if (truthy or negate) else self.parse_expr()
        arms = []            # (cond_node | None-for-OTHER, body)
        period_closed = False
        while True:
            t = self.peek()
            if t[0] == "eof":
                period_closed = True
                break
            if self.at_dot():
                self.next()
                period_closed = True
                break
            if self.at_word("END-EVALUATE"):
                self.next()
                # the period terminating the END-EVALUATE sentence belongs
                # to us; leaving it behind made the next statement parse
                # fail with "expected a statement, found '.'" (cobsmith
                # fuzz seed 6).
                if self.at_dot():
                    self.next()
                break
            if not self.at_word("WHEN"):
                raise CobolError(f"line {t[2]}: expected WHEN in EVALUATE, "
                                 f"found {t[1]!r}")
            self.next()
            if self.at_word("OTHER"):
                self.next()
                arms.append((None, self._eval_arm_body()))
                continue
            conds, cops = self._eval_when_conds(selector, truthy, negate)
            arms.append(({"k": "cond", "clauses": conds, "ops": cops},
                          self._eval_arm_body()))
        if not arms:
            raise CobolError("EVALUATE: no WHEN clauses")
        node = None
        for cond_node, body in reversed(arms):
            if cond_node is None:                       # WHEN OTHER
                cond_node = {"k": "cond", "clauses":
                             [{"k": "num", "v": 1, "dec": 0}], "ops": []}
            node = {"k": "if", "cond": cond_node, "then": body,
                    "else": [node] if node is not None else None,
                    "closed": True}
        return node, True

    def _eval_arm_body(self):
        body = []
        while True:
            t = self.peek()
            if (t[0] == "eof" or self.at_dot() or self.at_word("WHEN")
                    or self.at_word("END-EVALUATE")):
                break
            body.append(self.parse_stmt()[0])
        return body

    def _eval_when_conds(self, selector, truthy, negate=False):
        """Parse one WHEN's condition list (up to ALSO); returns (clauses, ops).
        ALSO-joined clauses are OR-ed; a THRU range is internally AND-ed.
        In EVALUATE FALSE every clause is wrapped in NOT."""
        conds, ops = [], []
        while True:
            if truthy or negate:
                cl = self.parse_cond()
                conds.append({"k": "not", "c": cl} if negate else cl)
            else:
                if self.at_word("ANY") or self.at_word("ALL"):
                    raise CobolError("EVALUATE WHEN ANY/ALL is not supported")
                lhs = self.parse_item()
                if self.eat_word("THRU") or self.eat_word("THROUGH"):
                    hi = self.parse_item()
                    conds = [{"k": "cmp", "op": ">=", "l": selector, "r": lhs},
                             {"k": "cmp", "op": "<=", "l": selector, "r": hi}]
                    ops = ["AND"]
                    break
                op = None
                neg = False
                if self.eat_word("IS"):
                    if self.at_op("=") or self.at_op("<>") or self.at_op(">") \
                            or self.at_op("<") or self.at_op(">=") or self.at_op("<="):
                        op = self.next()[1]
                    else:
                        op, neg = self._eval_rel()
                    if neg:
                        op = {"=": "<>", "<>": "=", ">": "<=", "<": ">=",
                              ">=": "<", "<=": ">"}[op]
                    rhs = self.parse_item()
                    conds.append({"k": "cmp", "op": op, "l": lhs, "r": rhs})
                else:
                    conds.append({"k": "cmp", "op": "=", "l": selector, "r": lhs})
            if self.at_word("ALSO"):
                self.next()
                ops.append("OR")
                continue
            break
        return conds, ops

    def _eval_rel(self):
        """Read COBOL relational words: IS [NOT] GREATER THAN ... etc."""
        neg = self.eat_word("NOT")
        if self.at_word("GREATER") or self.at_word("ABOVE"):
            self.next()
            self.eat_word("THAN")
            op = ">"
            if self.eat_word("OR") and (self.at_word("EQUAL") or self.at_word("EQUAL-TO")):
                self.next()
                self.eat_word("TO")
                op = ">="
            return op, neg
        if self.at_word("LESS") or self.at_word("BELOW"):
            self.next()
            self.eat_word("THAN")
            op = "<"
            if self.eat_word("OR") and (self.at_word("EQUAL") or self.at_word("EQUAL-TO")):
                self.next()
                self.eat_word("TO")
                op = "<="
            return op, neg
        if self.at_word("EQUAL") or self.at_word("EQUALS") or self.at_word("EQUAL-TO"):
            self.next()
            self.eat_word("TO")
            return ("=", neg)
        raise CobolError(f"line {self.peek()[2]}: expected a relational "
                         f"operator after IS in EVALUATE WHEN")

    # IF
    def st_if(self):
        self.next()
        cond = self.parse_cond()
        self.eat_word("THEN")
        then_body, closed = self._parse_block("END-IF")
        else_body = None
        # An explicit END-IF fully closes this IF, so a following ELSE
        # belongs to the enclosing IF instead (nested IF/END-IF/ELSE --
        # cobsmith fuzz seed 11). Only an ELSE after an unterminated THEN
        # body binds to this IF.
        if self.at_word("ELSE") and self._block_stop != "scope":
            self.next()
            else_body, closed2 = self._parse_block("END-IF")
            closed = closed or closed2
        return {"k": "if", "cond": cond, "then": then_body,
                "else": else_body, "closed": closed}

    # PERFORM
    #
    # Inline forms (UNTIL / VARYING / n TIMES ... END-PERFORM) carry their own
    # body. Out-of-line forms name a procedure range -- a paragraph, a
    # SECTION, or "A THRU B" -- and are desugared at parse time into the
    # same loop nodes with a one-statement body: a perform_call of the range.
    # So "PERFORM A UNTIL X > 3" is a perform_until whose body is
    # "PERFORM A", and codegen never learned a second loop shape.
    def st_perform(self):
        self.next()
        test_after = self._eat_test_clause()
        if self.at_word("UNTIL"):
            self.next()
            cond = self.parse_cond()
            test_after = self._eat_test_clause() or test_after
            body, closed = self._parse_block("END-PERFORM")
            return {"k": "perform_until", "cond": cond, "body": body,
                    "test_after": test_after, "closed": closed}
        if self.at_word("VARYING"):
            var, init, step, cond, ta = self._varying_header()
            body, closed = self._parse_block("END-PERFORM")
            return {"k": "perform_varying", "var": var, "init": init,
                    "step": step, "cond": cond, "body": body,
                    "test_after": ta or test_after, "closed": closed}
        if test_after:
            t = self.peek()
            raise CobolError(f"line {t[2]}: WITH TEST must be followed by "
                             "UNTIL or VARYING")
        # PERFORM n TIMES / PERFORM count-var TIMES [inline body]
        if self.peek()[0] in ("num", "word") and self._times_follows(1):
            count = self.parse_item()
            self.next()                     # TIMES/TIME
            return self._finish_times(count)
        name = self.ident()
        thru = None
        if self.eat_word("THRU") or self.eat_word("THROUGH"):
            thru = self.ident()
        call = {"k": "perform_call", "para": name, "thru": thru,
                "closed": False}
        # PERFORM range n TIMES
        if self.peek()[0] in ("num", "word") and self._times_follows(1):
            count = self.parse_item()
            self.next()                     # TIMES/TIME
            return {"k": "perform_times", "count": count, "body": [call],
                    "closed": False}
        test_after = self._eat_test_clause()
        if self.at_word("UNTIL"):
            self.next()
            cond = self.parse_cond()
            test_after = self._eat_test_clause() or test_after
            return {"k": "perform_until", "cond": cond, "body": [call],
                    "test_after": test_after, "closed": False}
        if self.at_word("VARYING"):
            var, init, step, cond, ta = self._varying_header()
            return {"k": "perform_varying", "var": var, "init": init,
                    "step": step, "cond": cond, "body": [call],
                    "test_after": ta or test_after, "closed": False}
        if test_after:
            t = self.peek()
            raise CobolError(f"line {t[2]}: WITH TEST must be followed by "
                             "UNTIL or VARYING")
        return call

    def _times_follows(self, k):
        t = self.peek(k)
        return t[0] == "word" and t[1].upper() in ("TIMES", "TIME")

    def _varying_header(self):
        """VARYING v FROM a [BY b] UNTIL c [WITH TEST ...]."""
        self.expect_word("VARYING")
        var = self.parse_item()
        self.expect_word("FROM")
        init = self.parse_item()
        step = {"k": "num", "v": 1, "dec": 0}
        if self.eat_word("BY"):
            step = self.parse_item()
        self.expect_word("UNTIL")
        cond = self.parse_cond()
        if self.at_word("AFTER"):
            raise CobolError(
                f"line {self.peek()[2]}: PERFORM VARYING ... AFTER (nested "
                "varying, audit C11) is not supported yet")
        return var, init, step, cond, self._eat_test_clause()

    def _eat_test_clause(self):
        """[WITH TEST BEFORE | WITH TEST AFTER] -> False (default) / True."""
        if not (self.at_word("WITH") and self.peek(1)[0] == "word"
                and self.peek(1)[1].upper() == "TEST"):
            return False
        self.next()
        self.expect_word("TEST")
        if self.eat_word("AFTER"):
            return True
        self.eat_word("BEFORE")
        return False

    def _finish_times(self, count):
        """PERFORM n TIMES followed by a paragraph name or an inline body."""
        t = self.peek()
        if t[0] == "word" and t[1].upper() not in STMT_KEYWORDS | {"END-PERFORM"}:
            # PERFORM n TIMES para-name (accepted for compatibility)
            call = {"k": "perform_call", "para": self.ident(), "thru": None,
                    "closed": False}
            return {"k": "perform_times", "count": count, "body": [call],
                    "closed": False}
        body, closed = self._parse_block("END-PERFORM")
        return {"k": "perform_times", "count": count, "body": body,
                "closed": closed}

    # GO TO
    def st_go(self):
        self.next()
        self.expect_word("TO")
        name = self.ident()
        return {"k": "goto", "para": name, "closed": False}

    # GOBACK: this compiler only builds main programs, where GOBACK ends
    # the run unit like STOP RUN.
    def st_goback(self):
        self.next()
        return {"k": "stop", "closed": False}

    # STOP RUN / STOP RUNNING
    def st_stop(self):
        self.next()
        if self.at_word("RUNNING") or self.at_word("RUN"):
            self.next()
        return {"k": "stop", "closed": False}

    # SET x TO y
    def st_set(self):
        t = self.next()
        dests = []
        while not (self.at_word("TO") or self.at_word("UP")
                   or self.at_word("DOWN")) and self.peek()[0] != "eof":
            if self.at_op(","):
                self.next()
                continue
            dests.append(self.parse_item())
        if not dests:
            raise CobolError(f"line {t[2]}: SET needs a receiving item")
        if self.at_word("UP") or self.at_word("DOWN"):
            # SET idx UP BY n / DOWN BY n
            op = "+" if self.next()[1].upper() == "UP" else "-"
            self.expect_word("BY")
            n = self.parse_item()
            stmts = [{"k": "compute", "dest": d, "rounded": False,
                      "closed": False,
                      "expr": {"k": "bin", "op": op, "l": d, "r": n}}
                     for d in dests]
            if len(stmts) == 1:
                return stmts[0]
            return {"k": "if", "closed": False, "else": None, "then": stmts,
                    "cond": {"k": "cond", "ops": [],
                             "clauses": [{"k": "num", "v": 1, "dec": 0}]}}
        self.expect_word("TO")
        names = [d.get("name") for d in dests]
        if any(n in self.conds for n in names):
            # SET cond-name ... TO TRUE / FALSE
            if not all(n in self.conds for n in names):
                raise CobolError(f"line {t[2]}: SET ... TO TRUE/FALSE mixes "
                                 "condition names and data items")
            truth = self.at_word("TRUE")
            if not (self.eat_word("TRUE") or self.eat_word("FALSE")):
                raise CobolError(f"line {t[2]}: SET condition-name expects "
                                 "TO TRUE or TO FALSE")
            moves = []
            for d in dests:
                cond = self._cond_ref(d["name"], t[2])
                if truth:
                    src = cond["values"][0][0]   # first value (or range lo)
                elif cond["false"] is not None:
                    src = cond["false"]
                else:
                    raise CobolError(
                        f"line {t[2]}: SET {d['name']} TO FALSE needs "
                        "WHEN SET TO FALSE on its level 88 entry")
                moves.append({"k": "move", "srcs": [src], "closed": False,
                              "dests": [self._cond_var_node(cond, d)]})
            if len(moves) == 1:
                return moves[0]
            return {"k": "if", "closed": False, "else": None, "then": moves,
                    "cond": {"k": "cond", "ops": [],
                             "clauses": [{"k": "num", "v": 1, "dec": 0}]}}
        src = self.parse_item()
        return {"k": "move", "srcs": [src], "dests": dests, "closed": False}

    # SEARCH / SEARCH ALL -- linear scan over an OCCURS table (M5).
    # SEARCH ALL is codegen'd as a linear scan too (same results for
    # correct programs; a real binary search is a pure optimization).
    def st_search(self):
        self.next()
        is_all = bool(self.eat_word("ALL"))
        t = self.next()
        if t[0] != "word":
            raise CobolError(f"line {t[2]}: SEARCH expects a table name")
        tbl = {"k": "var", "name": t[1].upper(), "line": t[2]}
        vary = None
        if self.at_word("VARYING") or self.at_word("INDEXED"):
            self.next()
            self.eat_word("BY")
            vt = self.next()
            if vt[0] != "word":
                raise CobolError(f"line {vt[2]}: SEARCH index expects a name")
            vary = {"k": "var", "name": vt[1].upper(), "line": vt[2]}
        where = None
        if self.at_word("WHERE"):
            self.next()
            where = self.parse_cond()
        elif self.at_word("KEY") and self.peek(1)[0] == "word" \
                and self.peek(1)[1].upper() == "IS":
            self.next()
            self.next()
            where = self.parse_cond()
        at_end = None
        whens = []
        body = []
        while True:
            t = self.peek()
            if t[0] == "eof" or self.at_dot():
                break
            if t[0] == "word" and t[1].upper() == "END-SEARCH":
                self.next()
                break
            if t[0] == "word" and t[1].upper() == "AT" \
                    and self.peek(1)[0] == "word" \
                    and self.peek(1)[1].upper() == "END":
                self.next()
                self.next()
                at_end, _ = self._parse_search_body()
                continue
            if t[0] == "word" and t[1].upper() == "WHEN":
                self.next()
                c = self.parse_cond()
                b, _ = self._parse_search_body()
                whens.append((c, b))
                continue
            body.append(self.parse_stmt()[0])
        return {"k": "search", "all": is_all, "tbl": tbl, "vary": vary,
                "where": where, "at_end": at_end, "whens": whens,
                "body": body, "closed": False}

    # SORT -- stable in-memory sort of a flat OCCURS table (M8).
    # Subset: SORT tbl [ASCENDING|DESCENDING]. Record-based SORT ... KEY,
    # USING/GIVING (file sort) and MERGE stay out of scope (no group-item
    # OCCURS in v1); they are rejected with a clear diagnostic.
    def st_sort(self):
        self.next()
        t = self.next()
        if t[0] != "word":
            raise CobolError(f"line {t[2]}: SORT expects a table name")
        name = t[1].upper()
        line = t[2]
        self.eat_word("ON")
        direction = None
        if self.at_word("ASCENDING"):
            self.next()
            direction = "asc"
        elif self.at_word("DESCENDING"):
            self.next()
            direction = "desc"
        if self.at_word("KEY"):
            raise CobolError(
                f"line {line}: SORT ... KEY needs a record table; group-item "
                "OCCURS is not supported yet, so only whole-element sorts "
                "of flat tables work")
        if self.at_word("USING") or self.at_word("GIVING"):
            raise CobolError(
                f"line {line}: SORT ... USING/GIVING (file-to-file sort) is "
                "not supported; SORT here sorts an in-memory OCCURS table")
        return {"k": "sort", "tbl": {"k": "var", "name": name, "line": line},
                "dir": direction or "asc", "closed": False}

    def _parse_search_body(self):
        """Statements of a SEARCH clause body: stop at a WHEN / AT END /
        END-SEARCH header, a period, or EOF."""
        body = []
        while True:
            t = self.peek()
            if t[0] == "eof" or self.at_dot():
                break
            if t[0] == "word":
                w = t[1].upper()
                if w in ("WHEN", "END-SEARCH"):
                    break
                if w == "AT" and self.peek(1)[0] == "word" \
                        and self.peek(1)[1].upper() == "END":
                    break
            body.append(self.parse_stmt()[0])
        return body, False

    # INITIALIZE
    def st_initialize(self):
        self.next()
        dests = []
        while not self.at_stmt_boundary():
            dests.append(self.parse_item())
        return {"k": "initialize", "dests": dests, "closed": False}

    # -- FILE I/O (sequential, line-based records) ---------------------------
    def _file_list(self, allow_modes=False):
        """f1[, f2 ...] with optional INPUT/OUTPUT/EXTEND/I-O mode words."""
        out = []
        mode = None
        while True:
            t = self.peek()
            if t[0] == "eof" or (t[0] == "op" and t[1] == "."):
                break
            if t[0] == "word" and t[1].upper() in ("INPUT", "OUTPUT", "I-O", "EXTEND"):
                if not allow_modes:
                    break
                mode = t[1].upper()
                self.next()
                continue
            if t[0] != "word":
                break
            out.append({"mode": mode, "file": self.ident().upper()})
            if self.peek()[0] == "op" and self.peek()[1] == ",":
                self.next()
                continue
            t2 = self.peek()
            if t2[0] == "word" and t2[1].upper() in ("INPUT", "OUTPUT", "I-O", "EXTEND"):
                self.next()   # trailing mode suffix, e.g. CLOSE f INPUT
                continue
            break
        return out

    def st_open(self):
        self.next()
        opens = self._file_list(allow_modes=True)
        if not opens:
            raise CobolError(f"line {self.peek()[2]}: OPEN expects MODE file[, file]")
        return {"k": "open", "opens": opens, "closed": False}

    def st_close(self):
        self.next()
        closes = self._file_list(allow_modes=True)
        if not closes:
            raise CobolError(f"line {self.peek()[2]}: CLOSE expects a file name")
        return {"k": "close", "closes": [c["file"] for c in closes], "closed": False}

    def st_read(self):
        self.next()
        fname = self.ident().upper()
        into = None
        if self.eat_word("INTO"):
            into = self.parse_item()
        atend = None
        atend_para = None
        notend = None
        if self.at_word("AT"):
            self.next()
            self.expect_word("END")
            t = self.peek()
            if t[0] == "word" and t[1].upper() not in STMT_KEYWORDS:
                # legacy bare-paragraph form: AT END eof-para (jump, no return)
                atend_para = self.ident().upper()
            else:
                atend, _ = self._parse_size_body("END-READ")
                if self.at_word("NOT") and self.peek(1)[0] == "word" \
                        and self.peek(1)[1].upper() == "AT":
                    self.next()
                    self.expect_word("AT")
                    self.expect_word("END")
                    notend, _ = self._parse_size_body("END-READ")
        closed = False
        if self.at_word("END-READ"):
            self.next()
            # scope terminator only -- see st_string note (cobsmith fuzz).
        return {"k": "read", "file": fname, "into": into, "atend": atend,
                "atend_para": atend_para, "notend": notend, "closed": closed}

    def st_write(self):
        self.next()
        name = self.ident().upper()
        frm = None
        if self.eat_word("FROM"):
            frm = self.parse_item()
        closed = False
        if self.at_word("END-WRITE"):
            self.next()
            # scope terminator only -- see st_string note (cobsmith fuzz).
        return {"k": "write", "name": name, "frm": frm, "closed": closed}

    def st_rewrite(self):
        self.next()
        name = self.ident().upper()
        frm = None
        if self.eat_word("FROM"):
            # REWRITE rec FROM field (audit F17): the field replaces the
            # record content, padded/truncated to the record size.
            frm = self.parse_expr()
        return {"k": "rewrite", "name": name, "frm": frm, "closed": False}

    # -- INSPECT -------------------------------------------------------------
    def _inspect_scope(self):
        """ALL / FIRST / LEADING / TRAILING -> all|first|leading|trailing.

        LEADING is every consecutive occurrence at the start, not just the
        first one (it used to be read as FIRST)."""
        if self.at_word("LEADING"):
            self.next()
            return "leading"
        if self.at_word("TRAILING"):
            self.next()
            return "trailing"
        if self.eat_word("FIRST"):
            return "first"
        self.eat_word("ALL")
        return "all"

    def st_inspect(self):
        self.next()
        tgt = self.parse_item()
        clauses = []
        while not self.at_stmt_boundary():
            if self.eat_word("TALLYING"):
                var = self.parse_item()
                self.expect_word("FOR")
                if self.at_word("CHARACTERS"):
                    # FOR CHARACTERS [BEFORE|AFTER INITIAL item] (audit
                    # T07): counts characters; no pattern is required.
                    self.next()
                    scope, pat = "characters", None
                    if self.eat_word("BEFORE"):
                        self.expect_word("INITIAL")
                        scope = "characters_before"
                        pat = self.parse_item()
                    elif self.eat_word("AFTER"):
                        self.expect_word("INITIAL")
                        scope = "characters_after"
                        pat = self.parse_item()
                else:
                    scope = self._inspect_scope()
                    pat = self.parse_item()
                clauses.append({"op": "tally", "var": var, "scope": scope,
                                "pat": pat})
            elif self.at_word("REPLACING"):
                self.next()
                scope = self._inspect_scope()
                pat = self.parse_item()
                self.expect_word("BY")
                rep = self.parse_item()
                clauses.append({"op": "replace", "scope": scope, "pat": pat,
                                "rep": rep})
            else:
                break
        if not clauses:
            raise CobolError("INSPECT: expected TALLYING or REPLACING clause")
        closed = False
        if self.at_word("END-INSPECT"):
            self.next()
            # scope terminator only -- see st_string note (cobsmith fuzz).
        return {"k": "inspect", "tgt": tgt, "clauses": clauses,
                "closed": closed}

    # EXIT PARAGRAPH / EXIT PROGRAM
    def st_exit(self):
        t = self.next()
        if self.eat_word("PARAGRAPH"):
            return {"k": "exit_paragraph", "closed": False}
        if self.eat_word("SECTION"):
            return {"k": "exit_section", "closed": False, "line": t[2]}
        if self.eat_word("PROGRAM"):
            # In a main program (the only kind cobol2rust builds) EXIT
            # PROGRAM is ignored and execution continues -- GnuCOBOL 3.1.2
            # agrees. It used to be compiled as STOP RUN.
            return {"k": "noop", "closed": False}
        if self.at_word("PERFORM"):
            raise CobolError(f"line {t[2]}: EXIT PERFORM [CYCLE] is not "
                             "supported yet (audit C18)")
        # Bare EXIT is a no-op: it only gives a paragraph something to hold
        # ("A-EXIT. EXIT."). It used to pop the PERFORM return stack.
        return {"k": "noop", "closed": False}

    def st_continue(self):
        self.next()
        return {"k": "noop", "closed": False}

    def st_next(self):
        self.next()
        self.eat_word("SENTENCE")
        return {"k": "noop", "closed": False}


# --------------------------------------------------------------------------
# Code generation
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# cobfront front end
# --------------------------------------------------------------------------
#
# cobfront (https://github.com/iladin/cobfront) is the COBOL parser shared
# with ferrobol and crustsmith: source formats, COPY/REPLACE and a parser,
# in Rust. `cobfront parse --compact --ext cobol2rust FILE` prints the AST as
# JSON, with cobol2rust's own syntax switched on (`--`/`!=`, WHEN a ALSO b,
# AT END para, SEARCH ... WHERE, COUNT IN after the receivers...).
# CobfrontParser turns that AST into exactly what Parser produces (items,
# conds, files, paragraphs of statement dicts), so CodeGen doesn't know
# which front end ran. Anything outside cobol2rust's subset is a
# CobolError naming the line, as it was with Parser.

COBFRONT_ENV = "COBOL2RUST_COBFRONT"


def find_cobfront():
    """The cobfront executable: $COBOL2RUST_COBFRONT, `cobfront` on PATH,
    the one tools/get-cobfront.sh builds, or a cobfront checkout built next
    to this one. None if there is none."""
    import shutil
    exe = os.environ.get(COBFRONT_ENV)
    if exe:
        return exe
    exe = shutil.which("cobfront")
    if exe:
        return exe
    here = os.path.dirname(os.path.abspath(__file__))
    for rel in ("build/cobfront/target/release/cobfront",   # get-cobfront.sh
                "../cobfront/target/release/cobfront",
                "../cobfront/target/debug/cobfront"):
        p = os.path.normpath(os.path.join(here, rel))
        for cand in (p, p + ".exe"):
            if os.path.isfile(cand):
                return cand
    return None


def cobfront_json(path, exe):
    """Run cobfront on a source file; returns the parsed JSON."""
    import json
    base = os.path.dirname(os.path.abspath(path))
    cmd = [exe, "parse", "--compact", "--ext", "cobol2rust"]
    # COPY members: <dir>/copy, <dir>, <dir>/copylib (Parser's search path)
    for sub in ("copy", "copylib"):
        cmd += ["-I", os.path.join(base, sub)]
    r = subprocess.run(cmd + [path], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if not r.stdout.strip():
        raise CobolError(f"cobfront failed: {r.stderr.strip()}")
    return json.loads(r.stdout)


_REL = {"Eq": "=", "Ne": "<>", "Lt": "<", "Le": "<=", "Gt": ">", "Ge": ">="}
_NEG_REL = {"=": "<>", "<>": "=", ">": "<=", "<": ">=", ">=": "<", "<=": ">"}
_TRUE = {"k": "num", "v": 1, "dec": 0}


class CobfrontParser:
    """Parser's output, built from cobfront's AST."""

    def __init__(self, doc):
        self.items = []
        self.paragraphs = []
        self.files = {}
        self.program = None
        self.conds = {}
        self._filler_seq = 0
        errs = [d for d in doc.get("diagnostics", [])
                if d.get("severity") == "error"]
        if errs:
            files = doc.get("files") or ["?"]
            msgs = []
            for d in errs:
                p = d["pos"]
                f = files[p["file"]] if p["file"] < len(files) else "?"
                msgs.append(f"{f}:{p['line']}: {d['message']}")
            raise CobolError("; ".join(msgs))
        progs = doc.get("programs", [])
        if len(progs) != 1 or progs[0].get("nested"):
            raise CobolError("one program per source file is supported "
                             "(nested and multiple programs are not)")
        self._doc = doc

    # -- helpers -------------------------------------------------------------
    @staticmethod
    def _line(node):
        p = node.get("pos") if isinstance(node, dict) else None
        return p["line"] if p else "?"

    def err(self, line, msg):
        return CobolError(f"line {line}: {msg}")

    # -- whole program -------------------------------------------------------
    def parse_program(self):
        prog = self._doc["programs"][0]
        self.program = prog["name"]
        self._data(prog)
        pd = prog.get("procedure")
        if pd is None:
            raise CobolError("PROCEDURE DIVISION is missing")
        if pd.get("using"):
            raise self.err(self._line(pd), "PROCEDURE DIVISION USING is not "
                           "supported (cobol2rust builds main programs)")
        if pd.get("declaratives"):
            raise self.err(self._line(pd), "DECLARATIVES are not supported "
                           "(audit P06)")
        self._procedure(pd)
        if not self.paragraphs:
            self.paragraphs.append({"name": None, "body": [], "sec": None})
        return self

    # -- DATA DIVISION -------------------------------------------------------
    def _data(self, prog):
        d = prog["data"]
        if d.get("linkage"):
            raise self.err(self._line(d["linkage"][0]),
                           "LINKAGE SECTION is not supported")
        if d.get("screen"):
            raise self.err(self._line(d["screen"][0]),
                           "SCREEN SECTION is not supported")
        for name, _ in d.get("other_sections", []):
            raise CobolError(f"{name} SECTION is not supported")
        # sections in source order (a section's place is its first entry's)
        segs = []
        for fd in d.get("files", []):
            segs.append((fd["pos"], "fd", fd))
        for key in ("working_storage", "local_storage"):
            its = d.get(key) or []
            if its:
                segs.append((its[0]["pos"], "items", its))
        segs.sort(key=lambda s: (s[0]["file"] != 0, s[0]["line"],
                                 s[0]["col"]))
        for _, kind, x in segs:
            if kind == "fd":
                self._fd(x)
            else:
                for it in x:
                    self._entry(it, [], None)

    def _fd(self, fd):
        if fd.get("sort"):
            raise self.err(
                self._line(fd), "SD (sort-file) records and file-based "
                "SORT ... USING/GIVING are not supported in v1 (see the "
                "ROADMAP non-goals); to generate programs cobol2rust "
                "accepts, use crustsmith --compat cobol2rust")
        path = None
        for o in fd.get("other", []):
            m = re.match(r'VALUES? (?:OF )?FILE-ID (?:IS )?"(.*)"$', o)
            if m:
                path = m.group(1)
            elif o.startswith("VALUE"):
                raise self.err(self._line(fd),
                               "FILE-ID expects a quoted path")
            else:
                raise self.err(self._line(fd),
                               f"FD clause {o} is not supported")
        recs = fd.get("records", [])
        if not recs:
            raise self.err(self._line(fd), f"FD {fd['name']} has no record "
                           "description")
        if len(recs) > 1:
            raise self.err(
                self._line(recs[1]), f"FD {fd['name']} has more than one "
                "record description; record areas that share storage are "
                "not supported yet (audit F20)")
        rec = self._entry(recs[0], [], None)
        self.files[fd["name"]] = {
            "name": fd["name"], "rec": rec,
            "path": path if path is not None else fd["name"].lower() + ".dat"}

    def _entry(self, it, parents, parent_item):
        """One data entry and its subordinates, appended in order."""
        level = it["level"]
        line = self._line(it)
        if level == 88:
            self._entry_88(it, parent_item)
            return None
        if level == 66 or it.get("renames"):
            raise self.err(line, "level 66 RENAMES is not supported")
        name = it.get("name")
        is_filler = name is None or name == "FILLER"
        if is_filler:
            self._filler_seq += 1
            name = "FILLER-%03d" % self._filler_seq
        for flag, what in (("justified", "JUSTIFIED"),
                           ("blank_when_zero", "BLANK WHEN ZERO"),
                           ("synchronized", "SYNCHRONIZED"),
                           ("external", "EXTERNAL"), ("global", "GLOBAL"),
                           ("based", "BASED")):
            if it.get(flag):
                raise self.err(line, f"{name}: {what} is not supported")
        if it.get("sign") is not None:
            raise self.err(line, f"{name}: SIGN clause is not supported")
        if it.get("other"):
            raise self.err(line, f"{name}: {it['other'][0]} is not "
                           "supported")
        if it.get("inner_occurs"):
            raise self.err(line, f"{name}: OCCURS given twice")
        if level == 77:
            full, parents = name, []
        else:
            full = (parents[-1] + "-" + name) if parents else name
        item = {"name": full, "short": name, "level": level,
                "field": field_name(full), "pic": None, "value": None,
                "parents": list(parents), "filler": is_filler, "line": line,
                "usage": "display"}
        if it.get("redefines"):
            redef = it["redefines"]
            if level in (66, 77, 88):
                raise self.err(line, f"REDEFINES on a level {level} item is "
                               "not supported")
            tgt = (parents[-1] + "-" + redef) if parents else redef
            prev = next((x for x in reversed(self.items)
                         if x["name"] == tgt and x["level"] == level), None)
            if prev is None:
                raise self.err(line, f"{name} REDEFINES {redef}: no item "
                               f"{redef} at level {level:02d} directly "
                               "before it")
            item["redefines"] = tgt
        for g in reversed(parents):
            gi = next((x for x in self.items if x["name"] == g), None)
            if gi is not None and gi.get("usage") == "comp3":
                item["usage"] = "comp3"
                break
        usage = it.get("usage")
        utype = usage["type"] if usage else None
        pic = it.get("picture")
        if pic is not None:
            item["pic"] = pic["text"]
            info = parse_pic(pic["text"])
            item["picinfo"] = info
            item["type"] = {"int": "i64", "float": "f64",
                            "str": "str"}[info["kind"]]
            item["len"] = info["len"]
            item["dec"] = info["dec"]
            if utype == "Packed":
                item["usage"] = "comp3"
            elif utype == "Display":
                item["usage"] = "display"
            elif utype is not None:
                raise self.err(
                    line, f"USAGE {self._usage_word(usage)} is not supported "
                    "(cobol2rust models numbers as i64/f64; only DISPLAY "
                    "and COMP-3 storage are handled)")
            if it.get("value") is not None:
                item["value"] = self._value(it["value"], line)
        else:
            if utype not in (None, "Display", "Packed") \
                    and not it.get("children"):
                raise self.err(
                    line, f"{name}: USAGE {self._usage_word(usage)} without "
                    "PIC is not supported yet (audit N09 native binary, N11 "
                    "USAGE INDEX, N12 pointers)")
            if utype == "Packed":
                item["usage"] = "comp3"
            item["picinfo"] = {"kind": "group", "len": 0, "dec": 0,
                               "signed": False}
            item["type"] = "group"
            item["len"] = 0
            item["dec"] = 0
            if it.get("value") is not None:
                v = self._value(it["value"], line)
                if not v.get("fig"):
                    raise self.err(
                        line, f"VALUE on group {name} with a literal is not "
                        "supported yet (only figurative constants: SPACES, "
                        "ZEROS, ALL \"x\", ...; audit D19)")
                item["value"] = v
        occ = it.get("occurs")
        if occ:
            if occ.get("keys") or occ.get("indexed_by"):
                raise self.err(line, f"{name}: OCCURS ... KEY / INDEXED BY "
                               "is not supported yet")
            lo, hi = occ["min"], occ["max"]
            if hi < 1:
                raise self.err(line, "OCCURS count must be >= 1")
            if hi < lo:
                raise self.err(line, "OCCURS range is lo TO hi, got hi < lo")
            item["occurs"] = hi
            dep = occ.get("depending_on")
            if dep:
                item["odo"] = {"var": dep["name"], "min": lo, "max": hi}
        self.items.append(item)
        kids = parents + [full] if level != 77 else []
        for c in it.get("children", []):
            self._entry(c, kids, item)
        return item

    @staticmethod
    def _usage_word(u):
        return u.get("word") or {"Binary": "BINARY", "Index": "INDEX",
                                 "PackedUnsigned": "COMP-6",
                                 "National": "NATIONAL"}.get(u["type"],
                                                             u["type"])

    def _entry_88(self, it, parent):
        name, line = it["name"], self._line(it)
        if parent is None:
            raise self.err(line, f"level 88 {name} has no conditional "
                           "variable before it")
        if parent["type"] == "group":
            raise self.err(
                line, f"level 88 {name} on group item {parent['short']} is "
                "not supported yet (only elementary conditional variables; "
                "audit D03)")
        if it.get("condition_any"):
            raise self.err(line, f"level 88 {name}: VALUE ANY is not "
                           "supported")
        values = []
        for cv in it.get("condition_values", []):
            lo = self._value(cv["from"], line)
            hi = self._value(cv["thru"], line) if cv.get("thru") else None
            values.append((lo, hi))
        if not values:
            raise self.err(line, f"level 88 {name} needs a VALUE clause")
        false_val = None
        if it.get("false_value") is not None:
            false_val = self._value(it["false_value"], line)
        cond = {"name": name, "var": parent["name"], "values": values,
                "false": false_val, "line": line}
        self.conds.setdefault(name, []).append(cond)

    # -- literals and operands -----------------------------------------------
    @staticmethod
    def _num(text):
        neg = text.startswith("-")
        t = text.lstrip("+-")
        if "." in t:
            v = float(t)
            node = {"k": "num", "v": -v if neg else v,
                    "dec": len(t.split(".", 1)[1])}
        else:
            v = int(t)
            node = {"k": "num", "v": -v if neg else v, "dec": 0}
        return node

    def _lit(self, lit, line):
        kind = lit["kind"]
        if kind == "Numeric":
            return self._num(lit["value"])
        if kind == "Alphanumeric":
            return {"k": "str", "v": lit["value"], "dec": 0}
        raise self.err(line, f"literal {lit['text']} is not supported")

    _FIG = {"Zero": None, "Space": " ", "HighValue": "\xff",
            "LowValue": "\x00", "Quote": '"'}

    def _fig(self, fig, line):
        if fig == "Zero":
            return {"k": "num", "v": 0, "dec": 0, "fig": True}
        if fig not in self._FIG:
            raise self.err(line, f"figurative constant {fig} is not "
                           "supported")
        return {"k": "str", "v": self._FIG[fig], "dec": 0, "fig": True}

    def _value(self, v, line):
        t = v["type"]
        if t == "Literal":
            return self._lit(v["lit"], line)
        if t == "Figurative":
            return self._fig(v["fig"], line)
        if t == "AllLiteral":
            if not v["lit"]["value"]:
                raise self.err(line, "ALL needs a non-empty literal")
            return {"k": "str", "v": v["lit"]["value"], "dec": 0,
                    "fig": True}
        raise self.err(line, f"unsupported VALUE {t}")

    def _ident(self, idn):
        line = self._line(idn)
        if idn.get("qualifiers"):
            raise self.err(line, f"qualified name {idn['name']} OF "
                           f"{' OF '.join(idn['qualifiers'])} is not "
                           "supported yet (audit M10)")
        if idn.get("refmod"):
            raise self.err(line, f"reference modification of {idn['name']} "
                           "is not supported")
        subs = idn.get("subscripts") or []
        if not subs:
            return {"k": "var", "name": idn["name"], "dec": 0, "line": line}
        if len(subs) > 1:
            raise self.err(line, f"{idn['name']}: one subscript only "
                           "(tables are one-dimensional)")
        if subs[0]["type"] != "Expr":
            raise self.err(line, f"{idn['name']}(ALL) is not supported")
        return {"k": "sub", "name": idn["name"],
                "idx": self._expr(subs[0]["expr"], line), "dec": 0,
                "line": line}

    def _operand(self, op, line):
        """An operand in an item position (Parser.parse_item)."""
        t = op["type"]
        if t == "Ident":
            return self._ident(op["ident"])
        if t == "Literal":
            return self._lit(op["lit"], line)
        if t == "Figurative":
            return self._fig(op["fig"], line)
        if t == "AllLiteral":
            return self._value(op, line)
        if t == "Function":
            raise self.err(line, f"FUNCTION {op['call']['name']} is not "
                           "supported")
        raise self.err(line, f"{t} is not supported")

    def _expr(self, e, line):
        t = e["type"]
        if t == "Operand":
            op = e["operand"]
            if op["type"] == "Literal" and op["lit"]["kind"] == "Numeric" \
                    and op["lit"]["value"].startswith("-"):
                # Parser read -5 in an expression as negation of 5
                n = self._num(op["lit"]["value"][1:])
                return {"k": "neg", "op": n}
            return self._operand(op, line)
        if t == "Neg":
            return {"k": "neg", "op": self._expr(e["expr"], line)}
        if t == "Plus":
            return self._expr(e["expr"], line)
        if t == "Binary":
            op = {"Add": "+", "Sub": "-", "Mul": "*", "Div": "/",
                  "Pow": "**"}.get(e["op"])
            if op is None:
                raise self.err(line, f"unsupported operator {e['op']}")
            return {"k": "bin", "op": op, "l": self._expr(e["left"], line),
                    "r": self._expr(e["right"], line)}
        raise self.err(line, f"unsupported expression {t}")

    def _item_expr(self, e, line):
        """An expression in an operand position: -5 is the literal -5."""
        if e["type"] == "Neg" and e["expr"]["type"] == "Operand":
            op = e["expr"]["operand"]
            if op["type"] == "Literal" and op["lit"]["kind"] == "Numeric":
                n = self._num(op["lit"]["value"])
                n["v"] = -n["v"]
                return n
        if e["type"] == "Operand":
            return self._operand(e["operand"], line)
        return self._expr(e, line)

    # -- conditions ----------------------------------------------------------
    def _cond_ref(self, name, line):
        cands = self.conds[name]
        if len(cands) > 1:
            raise self.err(line, f"condition name {name} is declared more "
                           "than once; qualification is not supported yet "
                           "(audit M10)")
        return cands[0]

    @staticmethod
    def _cond_var_node(cond, ref):
        if ref["k"] == "sub":
            return {"k": "sub", "name": cond["var"], "idx": ref["idx"],
                    "dec": 0, "line": ref.get("line")}
        return {"k": "var", "name": cond["var"], "dec": 0,
                "line": ref.get("line")}

    def _cond_name(self, idn, line):
        ref = self._ident(idn)
        if ref["name"] not in self.conds:
            raise self.err(line, f"{ref['name']} is not a condition name "
                           "(a bare data name is not a condition)")
        cond = self._cond_ref(ref["name"], line)
        var = self._cond_var_node(cond, ref)
        clauses, ops = [], []
        for lo, hi in cond["values"]:
            if hi is None:
                cl = {"k": "cmp", "op": "=", "l": var, "r": lo}
            else:
                cl = {"k": "cond", "ops": ["AND"], "clauses": [
                    {"k": "cmp", "op": ">=", "l": var, "r": lo},
                    {"k": "cmp", "op": "<=", "l": var, "r": hi}]}
            if clauses:
                ops.append("OR")
            clauses.append(cl)
        return {"k": "cond", "clauses": clauses, "ops": ops}

    def _clause(self, c, line):
        """One condition as a clause (cmp, not, or a nested cond)."""
        t = c["type"]
        if t == "Relation":
            return {"k": "cmp", "op": _REL[c["op"]],
                    "l": self._expr(c["left"], line),
                    "r": self._expr(c["right"], line)}
        if t == "Name":
            return self._cond_name(c["ident"], line)
        if t == "Not":
            return {"k": "not", "c": self._clause(c["cond"], line)}
        if t in ("And", "Or"):
            return self._cond(c, line)
        if t == "Class":
            raise self.err(line, "class conditions (IS NUMERIC, ...) are "
                           "not supported yet")
        if t == "Sign":
            raise self.err(line, "sign conditions (IS POSITIVE, ...) are "
                           "not supported yet")
        raise self.err(line, f"unsupported condition {t}")

    def _cond(self, c, line):
        """A condition as Parser's flat {clauses, ops}: AND/OR in source
        order, which the generated && / || group the way COBOL does."""
        clauses, ops = [], []

        def walk(n, under_and):
            t = n["type"]
            if t == "Or" and not under_and:
                walk(n["left"], False)
                ops.append("OR")
                walk(n["right"], False)
            elif t == "And":
                walk(n["left"], True)
                ops.append("AND")
                walk(n["right"], True)
            else:
                # an OR inside an AND keeps its parentheses
                clauses.append(self._clause(n, line) if t != "Or"
                               else self._cond(n, line))
        walk(c, False)
        return {"k": "cond", "clauses": clauses, "ops": ops}

    # -- PROCEDURE DIVISION --------------------------------------------------
    def _procedure(self, pd):
        cur = {"name": None, "body": [], "sec": None}
        sec = None
        for s in pd.get("sections", []):
            if s.get("name"):
                self.paragraphs.append(cur)
                sec = s["name"]
                cur = {"name": sec, "body": [], "sec": sec, "section": True}
            for para in s.get("paragraphs", []):
                if para.get("name"):
                    self.paragraphs.append(cur)
                    cur = {"name": para["name"], "body": [], "sec": sec}
                for sent in para.get("sentences", []):
                    for st in sent.get("statements", []):
                        node = self._stmt(st)
                        cur["body"].append(node)
                        if cur["name"] is None and node.get("closed"):
                            # the implicit main is split per sentence, as
                            # Parser does
                            self.paragraphs.append(cur)
                            cur = {"name": None, "body": [], "sec": sec}
                    if cur["name"] is None and cur["body"]:
                        self.paragraphs.append(cur)
                        cur = {"name": None, "body": [], "sec": sec}
        self.paragraphs.append(cur)

    def _body(self, stmts):
        return [self._stmt(s) for s in stmts or []]

    def _handlers(self, hs, line, allowed):
        """{(kind, not): body} for the handlers a statement may have."""
        out = {}
        for h in hs or []:
            key = (h["kind"], bool(h.get("not")))
            if key not in allowed:
                neg = "NOT " if h.get("not") else ""
                raise self.err(line, f"{neg}{h['kind']} phrase is not "
                               "supported on this statement")
            out[key] = self._body(h["body"])
        return out

    @staticmethod
    def _rounded(targets):
        return any(t.get("rounded") is not None for t in targets)

    def _stmt(self, st):
        s = st["stmt"]
        t = s["type"]
        line = st["pos"]["line"]
        fn = getattr(self, "_st_" + t.lower(), None)
        if fn is None:
            raise self.err(line, f"unsupported or unknown statement "
                           f"{t.upper()!r}")
        node = fn(s, line)
        node.setdefault("closed", False)
        return node

    def _st_move(self, s, line):
        if s.get("corresponding"):
            raise self.err(line, "MOVE CORRESPONDING is not supported")
        return {"k": "move", "srcs": [self._operand(s["from"], line)],
                "dests": [self._ident(d) for d in s["to"]]}

    def _arith(self, kind, s, line, targets_key, mode):
        self._handlers(s.get("handlers"), line, ())
        if s.get("corresponding"):
            raise self.err(line, f"{kind.upper()} CORRESPONDING is not "
                           "supported")
        targets = s[targets_key]
        if len(targets) != 1:
            raise self.err(line, f"{kind.upper()}: expected TO or FROM "
                           "with one receiving item")
        if len(s.get("giving") or []) > 1:
            raise self.err(line, f"{kind.upper()} ... GIVING takes one "
                           "receiving item")
        giving = s.get("giving") or []
        return {"k": kind,
                "terms": [self._operand(o, line) for o in s["operands"]],
                "dest": self._ident(targets[0]["ident"]), "mode": mode,
                "giving": self._ident(giving[0]["ident"]) if giving else None,
                "rounded": self._rounded(targets + giving)}

    def _st_add(self, s, line):
        return self._arith("add", s, line, "to", "to")

    def _st_subtract(self, s, line):
        return self._arith("subtract", s, line, "from", "from")

    def _st_multiply(self, s, line):
        self._handlers(s.get("handlers"), line, ())
        giving = s.get("giving") or []
        if giving:
            if len(giving) > 1:
                raise self.err(line, "MULTIPLY ... GIVING takes one "
                               "receiving item")
            b = self._operand(s["by_operand"], line)
            g = self._ident(giving[0]["ident"])
        else:
            if len(s["by"]) != 1:
                raise self.err(line, "MULTIPLY ... BY takes one receiving "
                               "item")
            b = self._ident(s["by"][0]["ident"])
            g = None
        return {"k": "multiply", "a": self._operand(s["operand"], line),
                "b": b, "giving": g,
                "rounded": self._rounded(s["by"] + giving)}

    def _st_divide(self, s, line):
        self._handlers(s.get("handlers"), line, ())
        giving = s.get("giving") or []
        if not giving:
            raise CobolError("DIVIDE: GIVING clause required in cobol2rust v1")
        if len(giving) > 1:
            raise self.err(line, "DIVIDE ... GIVING takes one receiving item")
        a = self._operand(s["operand"], line)
        b = self._operand(s["other"], line)
        if s.get("into"):
            a, b = b, a          # DIVIDE a INTO b  ==  b / a
        rem = s.get("remainder")
        return {"k": "divide", "a": a, "b": b,
                "giving": self._ident(giving[0]["ident"]),
                "remainder": self._ident(rem) if rem else None,
                "rounded": self._rounded(giving)}

    def _st_compute(self, s, line):
        self._handlers(s.get("handlers"), line, ())
        if len(s["targets"]) != 1:
            raise self.err(line, "COMPUTE with several receiving items is "
                           "not supported")
        tg = s["targets"][0]
        return {"k": "compute", "dest": self._ident(tg["ident"]),
                "expr": self._expr(s["expr"], line),
                "rounded": tg.get("rounded") is not None}

    def _st_accept(self, s, line):
        self._handlers(s.get("handlers"), line, ())
        frm = s.get("from")
        if not frm or len(frm) != 1:
            raise self.err(line, "ACCEPT ... FROM DATE is the only ACCEPT "
                           "supported")
        return {"k": "accept", "dest": self._ident(s["target"]),
                "unit": frm[0]}

    def _delim(self, d, line):
        """DELIMITED BY operand -> None (SIZE), ' ', or the literal."""
        if d is None:
            return None
        t = d["type"]
        if t == "Figurative" and d["fig"] == "Space":
            return " "
        if t in ("Literal", "AllLiteral") \
                and d["lit"]["kind"] == "Alphanumeric":
            return d["lit"]["value"]   # ALL == first occurrence for us
        raise self.err(line, "DELIMITED BY expects a literal, SPACE, or SIZE")

    def _st_string(self, s, line):
        if s.get("pointer"):
            raise CobolError("STRING WITH POINTER is not supported yet")
        h = self._handlers(s.get("handlers"), line,
                           (("Overflow", False), ("Overflow", True),
                            ("SizeError", False), ("SizeError", True)))
        parts = []
        for g in s["sources"]:
            delim = self._delim(g.get("delimiter"), line)
            for it in g["items"]:
                parts.append((self._operand(it, line), delim))
        return {"k": "string", "parts": parts,
                "dest": self._ident(s["into"]),
                "onsize": h.get(("Overflow", False),
                                h.get(("SizeError", False))),
                "notonsize": h.get(("Overflow", True),
                                   h.get(("SizeError", True)))}

    def _st_unstring(self, s, line):
        if s.get("pointer"):
            raise self.err(line, "UNSTRING WITH POINTER is not supported")
        if s.get("tallying"):
            raise self.err(line, "UNSTRING ... TALLYING is not supported")
        h = self._handlers(s.get("handlers"), line,
                           (("Overflow", False), ("Overflow", True),
                            ("SizeError", False), ("SizeError", True)))
        dl = s.get("delimiters") or []
        if len(dl) > 1:
            raise self.err(line, "UNSTRING with several delimiters (OR) is "
                           "not supported")
        delim = None
        if dl and dl[0].get("value") is not None:
            delim = self._delim(dl[0]["value"], line)
        dests, count = [], None
        into = s["into"]
        for i, tg in enumerate(into):
            if tg.get("delimiter_in"):
                raise self.err(line, "UNSTRING ... DELIMITER IN is not "
                               "supported")
            if tg.get("count_in"):
                # cobol2rust reads a COUNT IN after the last receiver as the
                # number of receivers filled
                if i != len(into) - 1:
                    raise self.err(line, "COUNT IN is supported once, after "
                                   "the last receiving item")
                count = self._ident(tg["count_in"])
            dests.append(self._ident(tg["target"]))
        counts = [self._ident(c) for c in s.get("counts") or []] or None
        return {"k": "unstring",
                "src": self._operand(s["source"], line), "delim": delim,
                "dests": dests, "count": count, "counts": counts,
                "onsize": h.get(("Overflow", False),
                                h.get(("SizeError", False))),
                "notonsize": h.get(("Overflow", True),
                                   h.get(("SizeError", True)))}

    def _st_display(self, s, line):
        self._handlers(s.get("handlers"), line, ())
        if s.get("upon") or s.get("no_advancing"):
            raise self.err(line, "DISPLAY ... UPON / WITH NO ADVANCING is "
                           "not supported")
        return {"k": "display",
                "items": [self._operand(o, line) for o in s["items"]]}

    def _st_evaluate(self, s, line):
        subj = s["subjects"]
        if len(subj) != 1:
            raise self.err(line, "EVALUATE ... ALSO (several subjects) is "
                           "not supported")
        st = subj[0]["type"]
        truthy, negate = st == "True", st == "False"
        if st == "Expr":
            selector = self._expr(subj[0]["expr"], line)
        elif st in ("True", "False"):
            selector = None
        else:
            raise self.err(line, "EVALUATE subject must be TRUE, FALSE or "
                           "an expression")
        arms = []
        for w in s["whens"]:
            conds, cops = [], []
            for alt in w["conditions"]:
                if len(alt) != 1:
                    raise self.err(line, "EVALUATE ... ALSO (several "
                                   "subjects) is not supported")
                o = alt[0]
                ot = o["type"]
                if conds:
                    cops.append("OR")       # WHEN a ALSO b: either one
                if ot == "Cond":
                    if truthy or negate:
                        cl = self._cond(o["cond"], line)
                        conds.append({"k": "not", "c": cl} if negate else cl)
                    else:
                        # WHEN x IS > y under a value subject
                        conds.append(self._clause(o["cond"], line))
                elif ot == "Value" and selector is not None:
                    if o.get("not"):
                        raise self.err(line, "WHEN NOT value is not "
                                       "supported")
                    lo = self._expr(o["from"], line)
                    if o.get("thru") is not None:
                        hi = self._expr(o["thru"], line)
                        rng = [{"k": "cmp", "op": ">=", "l": selector,
                                "r": lo},
                               {"k": "cmp", "op": "<=", "l": selector,
                                "r": hi}]
                        if len(w["conditions"]) == 1:
                            conds, cops = rng, ["AND"]
                        else:
                            conds.append({"k": "cond", "clauses": rng,
                                          "ops": ["AND"]})
                    else:
                        conds.append({"k": "cmp", "op": "=", "l": selector,
                                      "r": lo})
                elif ot in ("Any",):
                    raise CobolError("EVALUATE WHEN ANY/ALL is not supported")
                else:
                    raise self.err(line, f"WHEN {ot.upper()} is not "
                                   "supported here")
            arms.append(({"k": "cond", "clauses": conds, "ops": cops},
                         self._body(w["body"])))
        if s.get("other") is not None:
            arms.append((None, self._body(s["other"])))
        if not arms:
            raise CobolError("EVALUATE: no WHEN clauses")
        node = None
        for cond_node, body in reversed(arms):
            if cond_node is None:
                cond_node = {"k": "cond", "clauses": [dict(_TRUE)],
                             "ops": []}
            node = {"k": "if", "cond": cond_node, "then": body,
                    "else": [node] if node is not None else None,
                    "closed": True}
        return node

    def _st_if(self, s, line):
        def branch(b):
            if b is None:
                return None
            if b["type"] == "NextSentence":
                return [{"k": "noop", "closed": False}]
            return self._body(b["body"])
        return {"k": "if", "cond": self._cond(s["cond"], line),
                "then": branch(s["then"]) or [],
                "else": branch(s.get("otherwise"))}

    def _st_perform(self, s, line):
        kind = s["kind"]
        kt = kind["type"]
        tgt = s.get("target")
        if tgt is not None:
            body = [{"k": "perform_call", "para": tgt["from"],
                     "thru": tgt.get("thru"), "closed": False}]
        elif kt == "Once":
            raise self.err(line, "an inline PERFORM needs TIMES, UNTIL or "
                           "VARYING")
        else:
            body = self._body(s.get("body"))
        if kt == "Once":
            return body[0]
        if kt == "Times":
            return {"k": "perform_times",
                    "count": self._operand(kind["count"], line),
                    "body": body}
        if kt == "Until":
            return {"k": "perform_until",
                    "cond": self._cond(kind["cond"], line), "body": body,
                    "test_after": bool(kind.get("test_after"))}
        if kt == "Varying":
            cl = kind["clauses"]
            if len(cl) != 1:
                raise self.err(line, "PERFORM VARYING ... AFTER (nested "
                               "varying, audit C11) is not supported yet")
            c = cl[0]
            return {"k": "perform_varying", "var": self._ident(c["var"]),
                    "init": self._item_expr(c["from"], line),
                    "step": self._item_expr(c["by"], line),
                    "cond": self._cond(c["until"], line), "body": body,
                    "test_after": bool(kind.get("test_after"))}
        raise self.err(line, f"PERFORM {kt.upper()} is not supported")

    def _st_goto(self, s, line):
        if s.get("depending") or len(s["targets"]) != 1:
            raise self.err(line, "GO TO ... DEPENDING ON is not supported")
        return {"k": "goto", "para": s["targets"][0]}

    def _st_goback(self, s, line):
        return {"k": "stop"}

    def _st_stop(self, s, line):
        if s["kind"]["type"] != "Run":
            raise self.err(line, "STOP literal is not supported")
        return {"k": "stop"}

    def _st_set(self, s, line):
        dests = [self._operand(t, line) for t in s["targets"]]
        a = s["action"]
        at = a["type"]
        if at in ("UpBy", "DownBy"):
            op = "+" if at == "UpBy" else "-"
            n = self._operand(a["value"], line)
            stmts = [{"k": "compute", "dest": d, "rounded": False,
                      "closed": False,
                      "expr": {"k": "bin", "op": op, "l": d, "r": n}}
                     for d in dests]
            return self._group(stmts)
        names = [d.get("name") for d in dests]
        if at in ("ToTrue", "ToFalse"):
            if not all(n in self.conds for n in names):
                raise self.err(line, "SET ... TO TRUE/FALSE needs condition "
                               "names")
            moves = []
            for d in dests:
                cond = self._cond_ref(d["name"], line)
                if at == "ToTrue":
                    src = cond["values"][0][0]
                elif cond["false"] is not None:
                    src = cond["false"]
                else:
                    raise self.err(line, f"SET {d['name']} TO FALSE needs "
                                   "WHEN SET TO FALSE on its level 88 entry")
                moves.append({"k": "move", "srcs": [src], "closed": False,
                              "dests": [self._cond_var_node(cond, d)]})
            return self._group(moves)
        if at != "To":
            raise self.err(line, f"SET ... {at} is not supported")
        if any(n in self.conds for n in names):
            raise self.err(line, "SET condition-name expects TO TRUE or TO "
                           "FALSE")
        return {"k": "move", "srcs": [self._operand(a["value"], line)],
                "dests": dests}

    @staticmethod
    def _group(stmts):
        if len(stmts) == 1:
            return stmts[0]
        return {"k": "if", "closed": False, "else": None, "then": stmts,
                "cond": {"k": "cond", "ops": [], "clauses": [dict(_TRUE)]}}

    def _st_search(self, s, line):
        tbl = s["table"]
        self._ident(tbl)
        vary = s.get("varying")
        whens = []
        for w in s.get("whens", []):
            whens.append((self._cond(w["cond"], line),
                          self._body(w.get("body"))))
        at_end = s.get("at_end")
        where, body = None, []
        if len(whens) == 1 and not s.get("all"):
            # one condition (WHERE, or a single WHEN): its body may be empty
            (where, body), whens = whens[0], []
        return {"k": "search", "all": bool(s.get("all")),
                "tbl": {"k": "var", "name": tbl["name"],
                        "line": self._line(tbl)},
                "vary": ({"k": "var", "name": vary["name"],
                          "line": self._line(vary)} if vary else None),
                "where": where,
                "at_end": self._body(at_end) if at_end is not None else None,
                "whens": whens, "body": body}

    def _st_sort(self, s, line):
        if s["input"]["type"] != "None" or s["output"]["type"] != "None":
            raise self.err(line, "SORT ... USING/GIVING (file-to-file sort) "
                           "is not supported; SORT here sorts an in-memory "
                           "OCCURS table")
        keys = s.get("keys") or []
        if len(keys) > 1 or any(k.get("keys") for k in keys):
            raise self.err(line, "SORT ... KEY needs a record table; "
                           "group-item OCCURS is not supported yet, so only "
                           "whole-element sorts of flat tables work")
        direction = "asc"
        if keys and not keys[0].get("ascending"):
            direction = "desc"
        f = s["file"]
        return {"k": "sort", "tbl": {"k": "var", "name": f["name"],
                                     "line": self._line(f)},
                "dir": direction}

    def _st_initialize(self, s, line):
        if s.get("replacing") or s.get("to_value") or s.get("with_filler") \
                or s.get("to_default"):
            raise self.err(line, "INITIALIZE ... REPLACING / TO VALUE is not "
                           "supported")
        return {"k": "initialize",
                "dests": [self._ident(d) for d in s["targets"]]}

    _MODES = {"Input": "INPUT", "Output": "OUTPUT", "InputOutput": "I-O",
              "Extend": "EXTEND"}

    def _st_open(self, s, line):
        opens = []
        for e in s["entries"]:
            for f in e["files"]:
                opens.append({"mode": self._MODES[e["mode"]], "file": f})
        return {"k": "open", "opens": opens}

    def _st_close(self, s, line):
        return {"k": "close", "closes": list(s["files"])}

    def _st_read(self, s, line):
        if s.get("key") or s.get("previous"):
            raise self.err(line, "READ ... KEY / PREVIOUS is not supported")
        h = self._handlers(s.get("handlers"), line,
                           (("AtEnd", False), ("AtEnd", True)))
        into = s.get("into")
        atend, atend_para = h.get(("AtEnd", False)), None
        if atend and len(atend) == 1 and atend[0]["k"] == "goto":
            # AT END para-name (or AT END GO TO para): jump straight there
            atend, atend_para = None, atend[0]["para"]
        return {"k": "read", "file": s["file"],
                "into": self._ident(into) if into else None,
                "atend": atend, "atend_para": atend_para,
                "notend": h.get(("AtEnd", True))}

    def _st_write(self, s, line):
        self._handlers(s.get("handlers"), line, ())
        if s.get("advancing"):
            raise self.err(line, "WRITE ... ADVANCING is not supported")
        frm = s.get("from")
        return {"k": "write", "name": self._ident(s["record"])["name"],
                "frm": self._operand(frm, line) if frm else None}

    def _st_rewrite(self, s, line):
        self._handlers(s.get("handlers"), line, ())
        frm = None
        if s.get("from"):
            # REWRITE rec FROM field (audit F17), as in Parser.st_rewrite
            frm = self._operand(s["from"], line)
        return {"k": "rewrite", "name": self._ident(s["record"])["name"],
                "frm": frm}

    _SCOPES = {"All": "all", "First": "first", "Leading": "leading",
               "Trailing": "trailing"}

    def _st_inspect(self, s, line):
        if s.get("converting"):
            raise self.err(line, "INSPECT ... CONVERTING is not supported")
        clauses = []
        for tf in s.get("tallying", []):
            for ti in tf["items"]:
                if ti["mode"] == "Characters":
                    # FOR CHARACTERS [BEFORE|AFTER INITIAL item] (audit
                    # T07), as in Parser.st_inspect
                    bounds = ti.get("bounds") or []
                    if len(bounds) > 1:
                        raise self.err(line, "INSPECT TALLYING FOR "
                                       "CHARACTERS takes one BEFORE or "
                                       "AFTER INITIAL phrase")
                    scope, pat = "characters", None
                    if bounds:
                        scope = ("characters_after" if bounds[0]["after"]
                                 else "characters_before")
                        pat = self._operand(bounds[0]["value"], line)
                    clauses.append({"op": "tally",
                                    "var": self._ident(tf["counter"]),
                                    "scope": scope, "pat": pat})
                    continue
                if ti.get("bounds") or ti["mode"] not in self._SCOPES \
                        or ti.get("value") is None:
                    raise self.err(line, "INSPECT TALLYING supports ALL / "
                                   "LEADING / TRAILING / FIRST literal "
                                   "without BEFORE/AFTER, or CHARACTERS")
                clauses.append({"op": "tally",
                                "var": self._ident(tf["counter"]),
                                "scope": self._SCOPES[ti["mode"]],
                                "pat": self._operand(ti["value"], line)})
        for r in s.get("replacing", []):
            if r.get("bounds") or r["mode"] not in self._SCOPES \
                    or r.get("from") is None:
                raise self.err(line, "INSPECT REPLACING supports ALL / "
                               "LEADING / TRAILING / FIRST, without "
                               "BEFORE/AFTER")
            clauses.append({"op": "replace", "scope": self._SCOPES[r["mode"]],
                            "pat": self._operand(r["from"], line),
                            "rep": self._operand(r["to"], line)})
        if not clauses:
            raise CobolError("INSPECT: expected TALLYING or REPLACING clause")
        return {"k": "inspect", "tgt": self._operand(s["target"], line),
                "clauses": clauses}

    def _st_exit(self, s, line):
        kt = s["kind"]["type"]
        if kt == "Paragraph":
            return {"k": "exit_paragraph"}
        if kt == "Section":
            return {"k": "exit_section", "line": line}
        if kt == "Perform":
            raise self.err(line, "EXIT PERFORM [CYCLE] is not supported yet "
                           "(audit C18)")
        if kt in ("Plain", "Program"):
            return {"k": "noop"}
        raise self.err(line, f"EXIT {kt.upper()} is not supported")

    def _st_continue(self, s, line):
        return {"k": "noop"}

    def _st_nextsentence(self, s, line):
        return {"k": "noop"}


class CodeGen:
    def __init__(self, parser):
        self.p = parser
        self.items_by_name = {}
        for it in parser.items:
            if it.get("filler"):
                continue          # FILLER is not referenceable (COBOL)
            if it["name"] in self.items_by_name:
                raise CobolError(f"duplicate data item {it['name']}")
            self.items_by_name[it["name"]] = it
        # unqualified-name fallback (real COBOL allows unique short names)
        self.short_names = {}
        for it in parser.items:
            if it.get("filler"):
                continue
            self.short_names.setdefault(it.get("short", it["name"]), []).append(it)
        self.para_label = {}
        for p in parser.paragraphs:
            if p["name"]:
                if p["name"] in self.para_label:
                    raise CobolError(f"duplicate paragraph {p['name']}")
                self.para_label[p["name"]] = None  # filled after id assignment
        self.out = []          # (id, comment, [lines])
        self._nid = 0
        self.areas = []        # byte-storage areas for REDEFINES (_layout)
        self._layout()

    # -- REDEFINES: byte storage ---------------------------------------------
    #
    # Fields normally live as separate typed Rust values (i64 / f64 /
    # String). A record that uses REDEFINES is different: two names view
    # the same bytes. Such a record becomes an *area*, a Vec<u8> holding
    # its physical image (PIC X as Latin-1 bytes, zoned DISPLAY digits with
    # a GnuCOBOL-style trailing overpunch sign, COMP-3 packed decimal).
    # Its elementary fields keep their typed Rust values as a cache, plus a
    # shadow copy. Before every statement `ctx.__sync()` re-encodes each
    # field whose value differs from its shadow into the area, then
    # decodes every field of the area, so a store through one name is seen
    # through every other name at the next statement.

    def _layout(self):
        items = self.p.items
        by = {it["name"]: it for it in items}
        children, roots = {}, []
        for it in items:
            if it["parents"]:
                children.setdefault(it["parents"][-1], []).append(it)
            else:
                roots.append(it)
        self._children = children

        def esize(it):
            pic = it.get("picinfo") or {}
            if pic.get("edit") is not None:
                return len(expand_pic_parens(pic["edit"]))
            if it["type"] == "str":
                return it["len"]
            digits = pic.get("indig", 0) + pic.get("dec", 0)
            if it.get("usage") == "comp3":
                return digits // 2 + 1
            return digits

        def place(it, off):
            it["off"] = off
            if it["type"] == "group":
                cur = end = off
                for c in children.get(it["name"], []):
                    if c.get("redefines"):
                        base = by[c["redefines"]]
                        end = max(end, base["off"] + place(c, base["off"]))
                    else:
                        cur += place(c, cur)
                        end = max(end, cur)
                # a group table: one element's size, times the count
                it["esize"] = end - off
                size = it["esize"] * (it.get("occurs") or 1)
            else:
                it["esize"] = esize(it)
                size = it["esize"] * (it.get("occurs") or 1)
            it["size"] = size
            return size

        area_of = {}
        groups = []                     # [[root, ...], ...]
        for r in roots:
            place(r, 0)
        self._group_tables(items, children)
        for r in roots:
            if r.get("redefines"):
                k = area_of[r["redefines"]]
                groups[k].append(r)
                area_of[r["name"]] = k
            else:
                area_of[r["name"]] = len(groups)
                groups.append([r])

        def subtree(r):
            out = [r]
            for c in children.get(r["name"], []):
                out.extend(subtree(c))
            return out

        fd_recs = {id(fd.get("rec")) for fd in self.p.files.values()}
        for rs in groups:
            members = [x for r in rs for x in subtree(r)]
            if not any(x.get("redefines") for x in members):
                continue
            k = len(self.areas)
            for x in members:
                where = f"line {x.get('line', '?')}: {x['short']}"
                if id(x) in fd_recs:
                    raise CobolError(
                        f"{where}: REDEFINES in a FILE SECTION record is not "
                        "supported yet (audit D07/D08)")
                if x["type"] != "group":
                    pic = x.get("picinfo") or {}
                    if pic.get("edit") is not None:
                        raise CobolError(
                            f"{where}: numeric-edited item in a record that "
                            "uses REDEFINES is not supported yet")
                    if x.get("odo"):
                        raise CobolError(
                            f"{where}: OCCURS DEPENDING ON in a record that "
                            "uses REDEFINES is not supported yet")
                if self._under_redef(x, by) and x.get("value") is not None:
                    raise CobolError(
                        f"{where}: VALUE is not allowed in a redefining item "
                        "or under one (COBOL); give it to the redefined item")
                x["area"] = k
            self.areas.append({
                "size": max(r["size"] for r in rs),
                "leaves": [x for x in members if x["type"] != "group"]})
        self._by_all = by

    def _under_redef(self, x, by=None, below=None):
        """Does x, or an ancestor of x below group `below`, REDEFINE?"""
        by = by or self._by_all
        chain = list(x["parents"]) + [x["name"]]
        if below is not None:
            chain = chain[chain.index(below["name"]) + 1:]
        return any(by[n].get("redefines") for n in chain if n in by)

    def _is_area_group(self, g):
        return g is not None and g["type"] == "group" \
            and g.get("area") is not None

    def _area_str(self, g, prefix="ctx."):
        return "__dec_str(&%s__area%d, %d, %d)" % (prefix, g["area"],
                                                   g["off"], g["size"])

    def _area_store(self, g, code):
        """Lines storing alphanumeric code into overlay group g's bytes."""
        return ["ctx.__sync();",
                "{ let __v = pad_str(&(%s), %d); "
                "__enc_str(&mut ctx.__area%d, %d, %d, &__v); }"
                % (code, g["size"], g["area"], g["off"], g["size"]),
                "ctx.__decode();"]

    def _leaf_codec(self, lf, elem, off):
        """(encode_stmt, decode_stmt) Rust for one element of leaf lf."""
        a = "self.__area%d" % lf["area"]
        pic = lf.get("picinfo") or {}
        n = lf["esize"]
        if lf["type"] == "str":
            return ("__enc_str(&mut %s, %s, %d, &%s);" % (a, off, n, elem),
                    "%s = __dec_str(&%s, %s, %d);" % (elem, a, off, n))
        signed = "true" if pic.get("signed") else "false"
        dec = pic.get("dec", 0) if lf["type"] == "f64" else 0
        if lf["type"] == "f64":
            scaled = ("((__trunc_f64(%s, %d) * %d.0).round() as i64)"
                      % (elem, dec, 10 ** dec))
        else:
            scaled = elem
        if lf.get("usage") == "comp3":
            enc = "__enc_packed(&mut %s, %s, %d, %s, %s);" % (a, off, n,
                                                             scaled, signed)
            raw = "__dec_packed(&%s, %s, %d)" % (a, off, n)
        else:
            enc = "__enc_zoned(&mut %s, %s, %d, %s, %s);" % (a, off, n,
                                                            scaled, signed)
            raw = "__dec_zoned(&%s, %s, %d, %s)" % (a, off, n, signed)
        if lf["type"] == "f64":
            return enc, "%s = (%s as f64) / %d.0;" % (elem, raw, 10 ** dec)
        return enc, "%s = %s;" % (elem, raw)

    def _group_tables(self, items, children):
        """OCCURS on a group item (cobol2rust#10): every elementary item
        under the group becomes a table of the group's size, so E-A(I)
        works as for an elementary OCCURS. "stride" is the byte distance
        between elements (the group element's size), "gocc" names the
        group table. Tables inside tables are not supported yet."""
        def below(g):
            out = []
            for c in children.get(g["name"], []):
                out.append(c)
                out.extend(below(c))
            return out
        tables = [g for g in items
                  if g["type"] == "group" and g.get("occurs")]
        for g in tables:
            where = f"line {g.get('line', '?')}: {g['short']}"
            if g.get("odo"):
                raise CobolError(f"{where}: OCCURS DEPENDING ON on a group "
                                 "item is not supported yet")
            for x in below(g):
                if x.get("occurs"):
                    raise CobolError(
                        f"{where}: a table inside a group table ({x['short']}"
                        " OCCURS) is not supported yet")
                if x.get("redefines"):
                    raise CobolError(
                        f"{where}: REDEFINES inside a group table is not "
                        "supported yet")
        for g in tables:
            for x in below(g):
                x["gocc"] = g["name"]
                if x["type"] != "group":
                    x["occurs"] = g["occurs"]
                    x["stride"] = g["esize"]

    def _area_methods(self):
        """impl block: __init_areas, __decode, __sync."""
        init, dec, sync = [], [], []
        for ar in self.areas:
            for lf in ar["leaves"]:
                f = lf["field"]
                n = lf.get("occurs")
                if n:
                    e, d = self._leaf_codec(lf, "self.%s[__i]" % f,
                                            "%d + __i * %d" % (
                                                lf["off"],
                                                lf.get("stride",
                                                       lf["esize"])))
                    e = "for __i in 0..%d { %s }" % (n, e)
                    d = "for __i in 0..%d { %s }" % (n, d)
                else:
                    e, d = self._leaf_codec(lf, "self.%s" % f, str(lf["off"]))
                if not self._under_redef(lf):
                    init.append(e)
                dec.append(d)
                dec.append("self.__sh_%s = self.%s.clone();" % (f, f))
                sync.append("if self.%s != self.__sh_%s { %s __ch = true; }"
                            % (f, f, e))
        ind = "\n        "
        return ("impl __Ctx {\n"
                "    fn __init_areas(&mut self) {" + ind + ind.join(init)
                + ind + "self.__decode();\n    }\n"
                "    fn __decode(&mut self) {" + ind + ind.join(dec)
                + "\n    }\n"
                "    fn __sync(&mut self) {" + ind + "let mut __ch = false;"
                + ind + ind.join(sync) + ind
                + "if __ch { self.__decode(); }\n    }\n}\n\n")

    # -- helpers -----------------------------------------------------------
    def item(self, ref, allow_group=False):
        if ref["k"] not in ("var", "sub"):
            raise CobolError("expected a data name here")
        it = self.items_by_name.get(ref["name"])
        if ref.get("_it") is not None:
            it = ref["_it"]         # built by _elem_refs (FILLER included)
        elif it is None:
            it = self._resolve_short(ref)
        if it is None:
            near = self._suggest(ref["name"])
            raise CobolError(f"line {ref.get('line','?')}: unknown data item "
                             f"{ref['name']}{near}")
        if it["type"] == "group" and not allow_group:
            raise CobolError(
                f"{ref['name']} is a group item; it has no single value -- "
                "reference an elementary field (MOVE, DISPLAY and "
                "INITIALIZE accept whole groups)")
        return it

    def _group_of(self, ref):
        """Return the group item a data reference names, else None."""
        if ref.get("k") not in ("var", "sub"):
            return None
        if ref.get("_it") is not None:
            return ref["_it"] if ref["_it"]["type"] == "group" else None
        it = self.items_by_name.get(ref["name"])
        if it is None:
            it = self._resolve_short(ref)
        if it is not None and it["type"] == "group":
            return it
        return None

    def leaves_of(self, g):
        """Elementary items of group g, in declaration order."""
        return [it for it in self.p.items
                if it["type"] != "group" and g["name"] in it.get("parents", ())]

    # -- a group as an alphanumeric item (cobol2rust#10) ---------------------
    #
    # Outside REDEFINES areas a group is a set of typed Rust fields, with no
    # byte image. When a group is moved as a whole, it is an alphanumeric
    # item made of its fields' DISPLAY bytes: _group_image builds those
    # bytes, and _group_fill stores bytes back into the fields, using the
    # offsets _layout gives every item.

    def _leaf_image(self, lf, elem):
        """Rust String: the DISPLAY bytes of one value `elem` of leaf lf."""
        pic = lf.get("picinfo") or {}
        n = lf["esize"]
        if lf["type"] == "str":
            return f"pad_str(&({elem}), {n})"
        if lf.get("usage") == "comp3":
            raise CobolError(f"{lf['name']}: a group holding the COMP-3 "
                             "item moves only to a group of the same shape")
        if pic.get("edit") is not None:
            num = f"({elem}) as f64" if lf["type"] == "i64" else elem
            return (f'pad_str(&__edit_fmt({num}, '
                    f'"{expand_pic_parens(pic["edit"])}"), {n})')
        signed = "true" if pic.get("signed") else "false"
        if lf["type"] == "f64":
            dec = pic.get("dec", 0)
            elem = (f"((__trunc_f64({elem}, {dec}) * {10 ** dec}.0)"
                    f".round() as i64)")
        return f"__zoned_str(({elem}) as i64, {n}, {signed})"

    def _group_image(self, g, ref=None):
        """Rust String: group g's bytes, field after field. With ref an
        element of a group table, ENT(I), that element's bytes."""
        pairs = self._elem_refs(ref or {"k": "var"}, g)
        if all(lr is not None for _, lr in pairs):
            parts = [self._leaf_image(lf, self.expr(lr)[0])
                     for lf, lr in pairs]
            if not parts:
                return '""'
            return "format!(\"%s\", %s)" % ("{}" * len(parts),
                                            ", ".join(parts))
        # the group holds tables: put each element at its offset
        lines = [f"let mut __g: Vec<char> = vec![' '; {g['size']}];"]
        for lf, lr in pairs:
            off = lf["off"] - g["off"]
            if lr is None:
                img = self._leaf_image(lf, "*__e")
                st = lf.get("stride", lf["esize"])
                lines.append(
                    f"for (__k, __e) in ctx.{lf['field']}.iter().enumerate() "
                    f"{{ for (__j, __c) in ({img}).chars().enumerate() "
                    f"{{ __g[{off} + __k * {st} + __j] = __c; }} }}")
            else:
                img = self._leaf_image(lf, self.expr(lr)[0])
                lines.append(f"for (__j, __c) in ({img}).chars().enumerate() "
                             f"{{ __g[{off} + __j] = __c; }}")
        return "{ %s __g.into_iter().collect::<String>() }" % " ".join(lines)

    def _group_fill(self, dg, code, ref=None):
        """Lines storing alphanumeric `code` into group dg as bytes (or into
        one element of a group table, when ref is ENT(I)): each field takes
        its slice, numeric DISPLAY fields read it as digits."""
        sub = ref is not None and ref.get("k") == "sub"
        size = dg["esize"] if sub else dg["size"]
        lines = [f"let __b: Vec<u8> = pad_str(&({code}), {size})"
                 ".chars().map(|__c| if (__c as u32) < 256 "
                 "{ __c as u32 as u8 } else { b'?' }).collect();"]
        for lf, lr in self._elem_refs(ref or {"k": "var"}, dg):
            pic = lf.get("picinfo") or {}
            n = lf["esize"]
            off = lf["off"] - dg["off"]
            if lf["type"] == "str":
                val = f"__dec_str(&__b, __o, {n})"
            elif lf.get("usage") == "comp3" or pic.get("edit") is not None:
                raise CobolError(
                    f"MOVE to group {dg['name']}: its field {lf['name']} is "
                    "COMP-3 or edited, which a byte move cannot fill yet")
            else:
                signed = "true" if pic.get("signed") else "false"
                val = f"__dec_zoned(&__b, __o, {n}, {signed})"
                if lf["type"] == "f64":
                    val = f"(({val}) as f64 / {10 ** pic.get('dec', 0)}.0)"
            if lr is None:
                st = lf.get("stride", n)
                lines.append(f"for __k in 0..{lf['occurs']} {{ "
                             f"let __o = {off} + __k * {st}; "
                             f"ctx.{lf['field']}[__k] = {val}; }}")
            else:
                lines.append(f"{{ let __o = {off}; let __v = {val};")
                lines.extend("    " + x for x in
                             self.store(lr, "__v", lf["type"], lf))
                lines.append("}")
        return lines

    def _same_shape(self, sg, dg):
        """Do two groups hold the same fields in the same layout? Then a
        pairwise field copy is the same as a byte move."""
        sig = lambda g: [(lf["type"], lf.get("esize"), lf.get("occurs"),
                          lf.get("usage"), lf.get("off") - g["off"],
                          tuple(sorted((lf.get("picinfo") or {}).items())))
                         for lf in self.leaves_of(g)]
        return sig(sg) == sig(dg)

    def _elem_refs(self, ref, g):
        """For a reference to group g -- whole, or one element of a group
        table, ENT(I) -- its elementary items paired with the reference
        that names each one's part: E-A(I) for an element, E-A for a plain
        group, None for a whole table."""
        sub = ref.get("k") == "sub"
        if sub and not (g.get("occurs") or g.get("gocc")):
            raise CobolError(f"{g['short']}: subscripted group item has no "
                             "OCCURS clause")
        out = []
        for lf in self.leaves_of(g):
            if sub:
                out.append((lf, {"k": "sub", "name": lf["name"], "_it": lf,
                                 "idx": ref["idx"], "line": ref.get("line")}))
            elif lf.get("occurs"):
                out.append((lf, None))
            else:
                out.append((lf, {"k": "var", "name": lf["name"], "_it": lf,
                                 "line": ref.get("line")}))
        return out

    def _elem_copy(self, sref, sg, dref, dg):
        """MOVE group TO group where either side is an element of a group
        table, ENT(I): the elementary fields pairwise, like _group_copy."""
        sl = self._elem_refs(sref, sg)
        dl = self._elem_refs(dref, dg)
        if len(sl) != len(dl):
            raise CobolError(
                f"MOVE {sg['short']} TO {dg['short']}: the groups have "
                f"{len(sl)} and {len(dl)} elementary fields; cobol2rust "
                "copies groups field-by-field, so both sides must match")
        lines = []
        for (s_it, sr), (d_it, dr) in zip(sl, dl):
            if sr is None or dr is None:
                raise CobolError(
                    f"MOVE {sg['short']} TO {dg['short']}: a whole table "
                    "cannot be moved into one table element")
            sc, st = self.expr(sr)
            if st == "str":
                sc = f"({sc}).clone()"
            lines.append("{")
            lines.extend("    " + x for x in self.store(dr, sc, st, d_it))
            lines.append("}")
        return lines

    def _group_copy(self, sg, dg):
        """MOVE group TO group: copy the elementary fields pairwise, in
        declaration order, through the normal store conversion. Groups are
        flattened typed fields in cobol2rust, so this is exact for
        same-layout groups (the common record-move case); physical
        byte-overlay of differently-shaped groups is not modeled -- a
        field-count mismatch is a loud error, never silent truncation."""
        sl = self.leaves_of(sg)
        dl = self.leaves_of(dg)
        if len(sl) != len(dl):
            raise CobolError(
                f"MOVE {sg['name']} TO {dg['name']}: the groups have "
                f"{len(sl)} and {len(dl)} elementary fields; cobol2rust "
                "copies groups field-by-field, so both sides must match")
        lines = []
        for s_it, d_it in zip(sl, dl):
            if s_it.get("occurs") or d_it.get("occurs"):
                if (s_it.get("occurs") == d_it.get("occurs")
                        and s_it["type"] == d_it["type"]):
                    lines.append(f"ctx.{d_it['field']} = "
                                 f"ctx.{s_it['field']}.clone();")
                else:
                    raise CobolError(
                        f"MOVE {sg['name']} TO {dg['name']}: OCCURS fields "
                        "inside a moved group must match in size and type")
                continue
            lines.append(f"ctx.{d_it['field']} = "
                         f"{self.conv('ctx.' + s_it['field'], s_it['type'], d_it)};")
        return lines

    def _init_one(self, dit, d):
        """Assignment line(s) resetting one elementary field to its initial
        value (INITIALIZE semantics). `d` is the original reference, used
        only for subscripted OCCURS fields."""
        if dit.get("occurs"):
            if dit["type"] == "str":
                dflt = f'pad_str("", {dit["len"]})'
            elif dit["type"] == "f64":
                dflt = "0.0f64"
            else:
                dflt = "0i64"
            if d is not None and d.get("k") == "sub":
                return self.store(d, dflt, dit["type"], dit)
            return [f"ctx.{dit['field']} = vec![{dflt}; {dit['occurs']}];"]
        if dit["type"] == "str":
            return [f"ctx.{dit['field']} = pad_str(\"\", {dit['len']});"]
        if dit["type"] == "f64":
            return [f"ctx.{dit['field']} = 0.0;"]
        return [f"ctx.{dit['field']} = 0;"]

    def _resolve_short(self, ref):
        """Resolve an unqualified data name (last segment of a qualified name)."""
        cands = self.short_names.get(ref["name"], [])
        if not cands:
            return None
        fields = [c for c in cands if c["type"] != "group"]
        if len(cands) > 1 and len(fields) == 0:
            names = ", ".join(c["name"] for c in cands[:4])
            raise CobolError(f"line {ref.get('line','?')}: {ref['name']} is "
                             f"ambiguous ({names}); qualify it fully")
        if len(fields) > 1:
            names = ", ".join(c["name"] for c in fields[:4])
            raise CobolError(f"line {ref.get('line','?')}: {ref['name']} is "
                             f"ambiguous ({names}); qualify it fully")
        if len(fields) == 1:
            return fields[0]
        if len(cands) == 1:
            return cands[0]       # a nested group named by its short name
        return None

    def _odo_field(self, odo, what="OCCURS DEPENDING ON"):
        """Resolve the runtime-length variable of an OCCURS DEPENDING ON
        table to its __Ctx field name."""
        it = self.items_by_name.get(odo["var"])
        if it is None:
            it = self._resolve_short({"k": "var", "name": odo["var"],
                                      "line": 0})
        if it is None or it["type"] == "group":
            raise CobolError(f"{what}: variable {odo['var']} not found "
                             "(or is a group item)")
        if it["type"] == "str":
            raise CobolError(f"{what}: variable {odo['var']} must be "
                             "numeric")
        return it["field"]
        # only a group matched -> fall through to the group error path
        return cands[0]

    def _suggest(self, name):
        import difflib
        close = difflib.get_close_matches(name, self.items_by_name, n=1, cutoff=0.6)
        return f" (did you mean {close[0]}?)" if close else ""

    def rust_str(self, s):
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'

    def _inspect_str(self, node):
        """Rust string expression for an INSPECT pattern/replacement operand."""
        code, t = self.expr(node)
        if t != "str":
            code = f"({code}).to_string()"
        return code

    # -- expressions ---------------------------------------------------------
    def expr(self, node):
        """Return (rust_code, rust_type) where rust_type in i64|f64|str."""
        k = node["k"]
        if k == "num":
            if isinstance(node["v"], float):
                return f"({node['v']}f64)", "f64"
            return f"({node['v']}i64)", "i64"
        if k == "str":
            return f"{self.rust_str(node['v'])}", "str"
        if k in ("var", "sub"):
            g = self._group_of(node)
            if self._is_area_group(g):
                if k == "sub":
                    raise CobolError(f"{node['name']}: a subscripted group "
                                     "is not supported")
                return self._area_str(g), "str"
        if k == "var":
            it = self.item(node)
            return f"ctx.{it['field']}", it["type"]
        if k == "sub":
            it = self.item(node)
            if not it.get("occurs"):
                raise CobolError(f"{node['name']}: subscripted item has no "
                                 "OCCURS clause")
            ic, ity = self.expr(node["idx"])
            if ity == "str":
                raise CobolError(f"{node['name']}: subscript must be numeric")
            idx = f"(({ic}) - 1) as usize"
            guard = ""
            odo = it.get("odo")
            if odo:
                of = self._odo_field(odo, node["name"])
                guard = (f".filter(|_| ({ic}) >= 1 "
                         f"&& ({ic}) <= (ctx.{of} as i64))")
            if it["type"] == "str":
                return (f"(ctx.{it['field']}.get({idx}){guard}"
                        f".cloned().unwrap_or_default())"), "str"
            if it["type"] == "f64":
                return (f"(ctx.{it['field']}.get({idx}){guard}"
                        f".copied().unwrap_or(0.0))"), "f64"
            return (f"(ctx.{it['field']}.get({idx}){guard}"
                    f".copied().unwrap_or(0))"), "i64"
        if k == "neg":
            c, t = self.expr(node["op"])
            return f"(-{c})", t
        if k == "bin":
            lc, lt = self.expr(node["l"])
            rc, rt = self.expr(node["r"])
            if node["op"] == "**":
                # COBOL ** (audit A12): computed in f64 -- exact for the
                # magnitudes real programs use.  Integer results are
                # truncated, matching GnuCOBOL on integral powers.
                if lt == "i64":
                    lc = f"({lc} as f64)"
                if rt == "i64":
                    rc = f"({rc} as f64)"
                if lt == "f64" or rt == "f64":
                    return f"({lc}.powf({rc}))", "f64"
                return f"(({lc}).powf({rc})).trunc() as i64", "i64"
            if lt == "f64" and rt == "f64":
                return f"({lc} {node['op']} {rc})", "f64"
            if "f64" in (lt, rt):
                if lt == "i64":
                    lc = f"({lc} as f64)"
                if rt == "i64":
                    rc = f"({rc} as f64)"
                return f"({lc} {node['op']} {rc})", "f64"
            if node["op"] == "/":
                # COBOL division is EXACT: the quotient may carry fraction
                # digits (6002 / 8 = 750.25); truncation/rounding happens
                # at store time against the recipient's PIC, not here.
                # Integer division would silently drop the fraction
                # (fuzz seed 5: COMPUTE into PIC 999V9 gave 750.0 vs GC
                # 750.2).
                if lt == "i64":
                    lc = f"({lc} as f64)"
                if rt == "i64":
                    rc = f"({rc} as f64)"
                return f"({lc} / {rc})", "f64"
            return f"({lc} {node['op']} {rc})", "i64"
        if k == "cmp":
            lc, lt = self.expr(node["l"])
            rc, rt = self.expr(node["r"])
            return self.cmp_code(lc, lt, node["op"], rc, rt), "bool"
        if k == "not":
            inner = self.cond(node["c"])
            return f"(!({inner}))", "bool"
        if k == "cond":
            return self.cond(node), "bool"
        raise CobolError(f"cannot compile expression node {k!r}")

    def cond(self, c):
        parts = []
        for idx, cl in enumerate(c["clauses"]):
            if idx:
                op = c["ops"][idx-1]
                parts.append(" && " if op == "AND" else " || ")
            s = self.clause(cl)
            parts.append(s)
        return "".join(parts)

    def clause(self, cl):
        k = cl["k"]
        if k == "cond":
            return f"({self.cond(cl)})"
        if k == "not":
            return f"(!({self.cond(cl['c']) if cl['c']['k']=='cond' else self.clause(cl['c'])}))"
        if k == "cmp":
            l, r = cl["l"], cl["r"]
            # a figurative constant takes the length of the other operand
            if r.get("fig") and l.get("k") in ("var", "sub"):
                r = self._fill_fig(r, self.item(l, allow_group=True))
            if l.get("fig") and r.get("k") in ("var", "sub"):
                l = self._fill_fig(l, self.item(r, allow_group=True))
            lc, lt = self.expr(l)
            rc, rt = self.expr(r)
            # numeric item vs alphanumeric: compare as alphanumeric
            if lt == "str" and rt in ("i64", "f64"):
                rc, rt = self._cmp_alnum(r, rc, rt)
            elif rt == "str" and lt in ("i64", "f64"):
                lc, lt = self._cmp_alnum(l, lc, lt)
            return self.cmp_code(lc, lt, cl["op"], rc, rt)
        return self.truthy(cl)

    def _run_count(self, s, p, leading):
        """Rust block: how many consecutive copies of p start (or end) s."""
        test = "starts_with" if leading else "ends_with"
        rest = "&%s[__k..]" % s if leading else "&%s[..%s.len() - __k]" % (s, s)
        return ("{ let mut __c = 0usize; let mut __k = 0usize; "
                "if !%s.is_empty() { while (%s).%s(%s) { __c += 1; "
                "__k += %s.len(); } } __c }" % (p, rest, test, p, p))

    def _alnum_image(self, node):
        """Rust code for a numeric item's value seen as alphanumeric (MOVE
        to PIC X, comparison with PIC X): its unsigned digits, zero-padded
        to the PIC's digit count, no sign or point -- as GnuCOBOL does.
        Returns None when node is not a plain numeric data item."""
        if node.get("k") not in ("var", "sub"):
            return None
        it = self.item(node)
        pic = it.get("picinfo") or {}
        if it["type"] not in ("i64", "f64") or pic.get("edit") \
                or pic.get("kind") not in ("int", "float"):
            return None
        if it["type"] != "i64" or pic.get("dec", 0):
            # cobc: "invalid MOVE statement"; the standard forbids it
            raise CobolError(
                f"line {node.get('line', '?')}: {it['name']} is a "
                "non-integer numeric item; it cannot be used as an "
                "alphanumeric value")
        code, _t = self.expr(node)
        w = pic.get("indig", 0)
        return f"format!(\"{{:0{w}}}\", (({code}) as i64).unsigned_abs())"

    def _cmp_alnum(self, node, code, t):
        img = self._alnum_image(node)
        if img is not None:
            return img, "str"
        if node.get("k") == "num" and t == "i64":
            return self.rust_str(str(abs(node["v"]))), "str"
        raise CobolError(f"line {node.get('line', '?')}: comparing this "
                         "numeric operand with an alphanumeric one is not "
                         "supported yet (audit K07)")

    def _fill_fig(self, node, it):
        """SPACES / HIGH-VALUES / LOW-VALUES / QUOTES / ALL "lit" repeat to
        fill an alphanumeric item (a bare literal would be space-padded)."""
        n = it.get("size") if self._is_area_group(it) else it.get("len")
        if not node.get("fig") or not n or not (
                it.get("type") == "str" or self._is_area_group(it)):
            return node
        if node["k"] == "num":                 # ZERO into PIC X: "000"
            return {"k": "str", "v": "0" * n, "dec": 0}
        v = node["v"]
        return dict(node, v=(v * (n // len(v) + 1))[:n])

    def cmp_code(self, lc, lt, op, rc, rt):
        """Compare two Rust code fragments with COBOL semantics."""
        if lt == "str" or rt == "str":
            # COBOL pads the shorter operand with spaces before comparing
            sa, sb = f"&({lc})", f"&({rc})"
            return {
                "=":  f"(scmp({sa}, {sb}) == std::cmp::Ordering::Equal)",
                "<>": f"(scmp({sa}, {sb}) != std::cmp::Ordering::Equal)",
                "<":  f"(scmp({sa}, {sb}) == std::cmp::Ordering::Less)",
                ">":  f"(scmp({sa}, {sb}) == std::cmp::Ordering::Greater)",
                "<=": f"(scmp({sa}, {sb}) != std::cmp::Ordering::Greater)",
                ">=": f"(scmp({sa}, {sb}) != std::cmp::Ordering::Less)",
            }[op]
        if "f64" in (lt, rt):
            if lt == "i64":
                lc = f"({lc} as f64)"
            if rt == "i64":
                rc = f"({rc} as f64)"
        rop = {"=": "==", "<>": "!="}.get(op, op)
        return f"({lc} {rop} {rc})"

    # -- truthiness of a bare expression clause -------------------------------
    def truthy(self, cl):
        code, t = self.expr(cl)
        if t == "bool":
            return code
        if t == "i64":
            return f"({code} != 0)"
        if t == "f64":
            return f"({code} != 0.0)"
        return f"(!{code}.trim().is_empty())"

    def store(self, d, value, vtype, it=None):
        """Assignment lines for destination node d: plain var or TBL(i).
        Out-of-range subscripts are silent no-ops (COBOL-undefined)."""
        it = it if it is not None else self.item(d)
        if d.get("k") != "sub":
            return [f"ctx.{it['field']} = {self.conv(value, vtype, it)};"]
        if not it.get("occurs"):
            raise CobolError(f"{d['name']}: subscripted item has no OCCURS")
        ic, ity = self.expr(d["idx"])
        if ity == "str":
            raise CobolError(f"{d['name']}: subscript must be numeric")
        odo = it.get("odo")
        if odo:
            of = self._odo_field(odo, d["name"])
            guard = f"({ic}) >= 1 && ({ic}) <= (ctx.{of} as i64)"
            return [f"let __v0 = ({value});",
                    f"let __si = (({ic}) - 1) as usize;",
                    f"if {guard} {{",
                    f"    if let Some(__e) = ctx.{it['field']}.get_mut(__si) "
                    f"{{ *__e = {self.conv('__v0', vtype, it)}; }}",
                    f"}}"]
        return [f"let __v0 = ({value});",
                f"let __si = (({ic}) - 1) as usize;",
                f"if let Some(__e) = ctx.{it['field']}.get_mut(__si) "
                f"{{ *__e = {self.conv('__v0', vtype, it)}; }}"]

    def _apply_rounded(self, val, t, dest_it):
        """COBOL ROUNDED: round the result to the destination's precision
        (half away from zero) BEFORE storing/truncating."""
        dt = dest_it.get("type")
        if dt == "f64":
            p = 10 ** dest_it.get("dec", 0)
            return f"(((( {val}) as f64) * {p}.0).round() / {p}.0)", "f64"
        if dt == "i64":
            return f"(( {val}) as f64).round()", "f64"
        return val, t

    def conv(self, code, st, dest):
        """Convert a value of type st to the type of data item `dest`.

        Fixed-width numeric fields truncate on store, matching GnuCOBOL:
        the value keeps only its low-order PIC digits (unsigned fields
        drop the sign), and floats truncate at the implied decimal point
        (MOVE 12345 TO PIC 9(3) stores 345; MOVE -30 TO PIC 9(4) stores
        30; 297.5/3 into PIC 9(3)V99 stores 99.16).
        """
        dt = dest["type"]
        if dt == "str":
            if st == "str":
                # borrow: fields are String, pad_str wants &str (fuzz E0308)
                return f"pad_str(&({code}), {dest['len']})"
            # A numeric value moved to PIC X is left-justified and
            # space-padded like any alphanumeric value, and GnuCOBOL
            # stores it WITHOUT its sign: MOVE -7 TO PIC X(5) gives
            # "7    " (verified against cobc 3.1.2).
            if st == "i64":
                return (f"pad_str(&(({code}) as i64).unsigned_abs()"
                        f".to_string(), {dest['len']})")
            # a float has no alphanumeric image at all; cobc rejects the
            # MOVE outright ("invalid MOVE statement"), so we do too
            raise CobolError(
                "moving a floating-point value to an alphanumeric item "
                "is not supported (GnuCOBOL: invalid MOVE statement)")
        pic = dest.get("picinfo") or {}
        # GnuCOBOL truncates edit PICs at store time too (MOVE 12345.67 TO
        # PIC ZZZZ.99 stores 2345.67), and parse_pic now derives indig/dec
        # for edit pictures from their digit slots.
        kind = pic.get("kind")
        if dt == "i64":
            if st == "i64":
                out = code
            elif st == "f64":
                out = f"({code} as i64)"
            else:
                out = f"({code}.trim().parse::<i64>().unwrap_or(0))"
            if kind == "int":
                m = 10 ** pic.get("indig", 0)
                if m > 1:
                    # Rust % keeps the sign for negative operands, which is
                    # exactly the low-order-digit semantics signed PICs need
                    if pic.get("signed"):
                        return f"(({out}) % {m})"
                    return f"(({out}).saturating_abs() % {m})"
            return out
        # f64
        if st == "i64":
            out = f"({code} as f64)"
        elif st == "f64":
            out = code
        else:
            out = f"({code}.trim().parse::<f64>().unwrap_or(0.0))"
        if kind == "float":
            dec = pic.get("dec", 0)
            if dec > 0:
                scale = 10 ** dec
                total = 10 ** (pic.get("indig", 0) + dec)
                # __trunc_f64 cuts at the implied decimal point without the
                # f64 representation error that breaks naive (.trunc()).
                # The scaled integer is then rounded (it is integral by
                # construction) and reduced to the low-order PIC digits.
                scaled = (f"(__trunc_f64({out}, {dec})"
                          f" * {scale}.0).round() as i64")
                if pic.get("signed"):
                    return f"(({scaled} % {total}) as f64 / {scale}.0)"
                return f"((({scaled}).abs() % {total}) as f64 / {scale}.0)"
        return out

    def unify(self, ca, ta, cb, tb):
        """Combine two numeric exprs to a common type. Returns (ca, cb, type)."""
        if ta == "f64" and tb == "f64":
            return ca, cb, "f64"
        if "f64" in (ta, tb):
            if ta == "i64":
                ca = f"({ca} as f64)"
            if tb == "i64":
                cb = f"({cb} as f64)"
            return ca, cb, "f64"
        return ca, cb, "i64"

    # -- id assignment -------------------------------------------------------
    def assign_ids(self):
        nxt = 0
        for p in self.p.paragraphs:
            p["start"] = nxt
            nxt = self._assign_body(p["body"], nxt)
            p["end"] = nxt
            nxt += 1
        for name in self.para_label:
            self.para_label[name] = None
        for p in self.p.paragraphs:
            if p["name"]:
                self.para_label[p["name"]] = p["start"]

    def _assign_body(self, stmts, nid):
        for s in stmts:
            nid = self._assign_one(s, nid)
        return nid

    def _assign_one(self, s, nid):
        s["id"] = nid
        nid += 1
        k = s["k"]
        if k == "if":
            s["then_id"] = nid
            nid = self._assign_body(s["then"], nid)
            s["else_id"] = nid
            if s.get("else"):
                nid = self._assign_body(s["else"], nid)
            s["end_id"] = nid
        elif k == "perform_until":
            s["body_start"] = nid
            nid = self._assign_body(s["body"], nid)
            if s.get("test_after"):
                s["check_id"] = nid
                nid += 1
            s["exit_id"] = nid
        elif k == "perform_times":
            if s.get("body"):
                s["body_start"] = nid
                nid = self._assign_body(s["body"], nid)
            s["check_id"] = nid
            nid += 1
        elif k == "perform_varying":
            if s.get("body"):
                s["body_start"] = nid
                nid = self._assign_body(s["body"], nid)
                s["inc_id"] = nid
                nid += 1
            else:
                # empty body: increment label doubles as body start
                s["body_start"] = nid
                s["inc_id"] = nid
                nid += 1
            s["exit_id"] = nid   # not consumed: exit falls into next stmt
        elif k == "search":
            # found label = first body stmt; each WHEN label = first stmt
            # of its body; AT END body gets its own labels. All end by
            # falling through to the statement's ft.
            if s.get("body"):
                s["found_id"] = nid
                nid = self._assign_body(s["body"], nid)
            else:
                s["found_id"] = None
            s["when_ids"] = []
            for c, b in s.get("whens", []):
                if not b:
                    raise CobolError("SEARCH WHEN clause has an empty body")
                s["when_ids"].append(nid)
                nid = self._assign_body(b, nid)
            if s.get("at_end"):
                s["atend_id"] = nid
                nid = self._assign_body(s["at_end"], nid)
        elif k == "read":
            if s.get("atend"):
                s["atend_id"] = nid
                nid = self._assign_body(s["atend"], nid)
            if s.get("notend"):
                s["notend_id"] = nid
                nid = self._assign_body(s["notend"], nid)
        elif k in ("string", "unstring"):
            # ON/NOT ON SIZE ERROR bodies get their own labels right after
            # the statement; they end by falling through to the statement's ft.
            if s.get("onsize"):
                s["onsize_id"] = nid
                nid = self._assign_body(s["onsize"], nid)
            if s.get("notonsize"):
                s["notonsize_id"] = nid
                nid = self._assign_body(s["notonsize"], nid)
        return nid

    def _range(self, name, thru=None):
        """Procedure range (first paragraph, last paragraph) for a
        paragraph or SECTION name, optionally extended THRU another."""
        paras = self.p.paragraphs
        names = [p["name"] for p in paras]

        def bounds(n):
            if n not in names:
                known = ", ".join(x for x in names if x) or "(none)"
                raise CobolError(f"paragraph or section {n} not found "
                                 f"(known: {known})")
            i = names.index(n)
            j = i
            if paras[i].get("section"):
                while j + 1 < len(paras) and not paras[j + 1].get("section"):
                    j += 1
            return i, j
        si, sj = bounds(name)
        if thru is not None:
            ti, tj = bounds(thru)
            if tj < si:
                raise CobolError(f"PERFORM {name} THRU {thru}: the end "
                                 "precedes the start")
            sj = tj
        return paras[si], paras[sj]

    # -- statement emission ----------------------------------------------------
    def L(self, sid, comment, lines):
        if isinstance(lines, str):
            lines = [lines]
        self.out.append((sid, comment, lines))

    def compile(self):
        # drop empty implicit paragraphs (no name, no statements)
        self.p.paragraphs = [p for p in self.p.paragraphs
                             if p["body"] or p["name"]]
        self.assign_ids()
        paras = self.p.paragraphs
        for idx, p in enumerate(paras):
            self._cur_para = p
            self.emit_stmts(p["body"], p["end"])
            nxt = paras[idx + 1]["start"] if idx + 1 < len(paras) \
                else "usize::MAX"
            # Return only if this paragraph ends the innermost active
            # PERFORM range; otherwise fall into the next paragraph (COBOL
            # semantics, and GnuCOBOL's).
            ret = (f"if ret_stack.last().map_or(false, |&(_, e)| e == "
                   f"{p['end']}) {{ pc = ret_stack.pop().unwrap().0; }} "
                   f"else {{ pc = {nxt}; }}")
            self.L(p["end"], f"<end of {p['name'] or 'implicit main'}>", ret)
        self.out.sort(key=lambda e: e[0])
        return self.render()

    def emit_stmts(self, stmts, fallthrough):
        for i, s in enumerate(stmts):
            last = i == len(stmts) - 1
            if last:
                # A compound statement's exit jumps are baked into its end/exit
                # labels; retarget them at this block's fallthrough so loops
                # (and paragraph ends) work when the compound stmt is last.
                if s["k"] == "if":
                    s["end_id"] = fallthrough
                elif s["k"] in ("perform_until", "perform_varying"):
                    # A loop that is the block's last statement must exit to
                    # the block's fallthrough, not to its parse-time next id:
                    # inside an IF ... ELSE, the then-branch's parse-time
                    # successor IS the else branch, so an unretargeted
                    # PERFORM VARYING exit would fall into the ELSE code.
                    s["exit_id"] = fallthrough
                self.emit_stmt(s, fallthrough)
            else:
                # fallthrough is the *next statement's* id: compound nodes
                # (if/perform_times) consume extra ids for their inner labels
                self.emit_stmt(s, stmts[i + 1]["id"])

    def emit_stmt(self, s, ft):
        k = s["k"]
        i = s["id"]
        if k == "move":
            lines = []
            single = len(s["srcs"]) == 1
            for j, d in enumerate(s["dests"]):
                dit = self.item(d, allow_group=True)
                src = s["srcs"][0] if single else s["srcs"][j]
                sg = self._group_of(src)
                if self._is_area_group(dit):
                    # a record with REDEFINES: an alphanumeric move into
                    # its bytes, as COBOL defines a group MOVE
                    if sg is not None and not self._is_area_group(sg):
                        raise CobolError(
                            f"MOVE {sg['name']} TO {dit['name']}: moving a "
                            "group into a record that uses REDEFINES needs "
                            "the source to use REDEFINES too (byte image)")
                    img = self._alnum_image(src) if sg is None else None
                    sit = (self.item(src) if sg is None and src.get("k")
                           == "var" else None)
                    if sit is not None and sit.get("area") is not None:
                        # a group move takes the source's bytes as they are
                        img = "__dec_str(&ctx.__area%d, %d, %d)" % (
                            sit["area"], sit["off"], sit["size"])
                    if img is not None:
                        sc, st = img, "str"
                    else:
                        sc, st = self.expr(self._fill_fig(src, dit))
                    if st != "str":
                        if src.get("k") == "num" and st == "i64":
                            sc = self.rust_str(str(abs(src["v"])))
                        else:
                            raise CobolError(
                                f"MOVE to group {dit['name']}: the source "
                                "must be alphanumeric or an integer")
                    lines.extend(self._area_store(dit, sc))
                    continue
                if self._is_area_group(sg):
                    if dit["type"] != "str":
                        raise CobolError(
                            f"MOVE {sg['name']} TO {dit['name']}: a group "
                            "moves only to an alphanumeric item or a group "
                            "that uses REDEFINES")
                    sc, st = self.expr(src)
                    lines.extend(self.store(d, sc, st, dit))
                    continue
                if dit["type"] == "group":
                    if not single:
                        raise CobolError(
                            "MOVE: a group destination requires exactly "
                            "one source")
                    src = s["srcs"][0]
                    sg = self._group_of(src)
                    elem = d.get("k") == "sub" or src.get("k") == "sub"
                    if sg is not None and self._same_shape(sg, dit):
                        # same layout: a pairwise copy is the byte move
                        lines.extend(self._elem_copy(src, sg, d, dit) if elem
                                     else self._group_copy(sg, dit))
                        continue
                    if sg is not None:
                        sc = self._group_image(sg, src)
                    else:
                        # an alphanumeric move into the group's bytes
                        img = self._alnum_image(src)
                        if img is not None:
                            sc, st = img, "str"
                        else:
                            sc, st = self.expr(self._fill_fig(
                                src, {"type": "str", "len": dit["esize"]}))
                        if st != "str":
                            if src.get("k") == "num" and st == "i64":
                                sc = self.rust_str(str(abs(src["v"])))
                            else:
                                raise CobolError(
                                    f"MOVE to group {dit['name']}: the "
                                    "source must be alphanumeric or an "
                                    "integer")
                    lines.append("{")
                    lines.extend("    " + ln
                                 for ln in self._group_fill(dit, sc, d))
                    lines.append("}")
                    continue
                src = s["srcs"][0] if single else s["srcs"][j]
                sg = self._group_of(src)
                if sg is not None:
                    if dit["type"] != "str":
                        raise CobolError(
                            f"MOVE {sg['name']} TO {dit['name']}: a group "
                            "moves only to an alphanumeric item or a group")
                    # a group sends its bytes, as an alphanumeric item
                    lines.extend(self.store(d, self._group_image(sg, src),
                                            "str", dit))
                    continue
                img = self._alnum_image(src) if dit["type"] == "str" \
                    else None
                if img is not None:
                    sc, st = img, "str"
                else:
                    sc, st = self.expr(self._fill_fig(src, dit))
                lines.extend(self.store(d, sc, st, dit))
            lines.append(f"pc = {ft};")
            self.L(i, "MOVE ... TO ...", lines)

        elif k in ("add", "subtract"):
            terms = [self.expr(t) for t in s["terms"]]
            acc, acc_t = terms[0]
            for cb, tb in terms[1:]:
                ca, cb2, t = self.unify(acc, acc_t, cb, tb)
                op = "+" if k == "add" else "-"
                acc, acc_t = f"({ca} {op} {cb2})", t
            mode = s.get("mode", "to")
            if s.get("giving"):
                git = self.item(s["giving"])
                gc, gt = self.expr(s["dest"])
                ca, gc2, t = self.unify(acc, acc_t, gc, gt)
                val = f"({ca} + {gc2})" if k == "add" else f"({gc2} - {ca})"
                if s.get("rounded"):
                    val, t = self._apply_rounded(val, t, git)
                lines = self.store(s["giving"], val, t, git) + [f"pc = {ft};"]
                self.L(i, f"{k.upper()} ... GIVING", lines)
            else:
                dit = self.item(s["dest"])
                dc, dt = self.expr(s["dest"])
                ca, dc2, t = self.unify(acc, acc_t, dc, dt)
                if k == "add" or mode == "to":
                    val = f"({ca} + {dc2})"
                else:
                    val = f"({dc2} - {ca})"   # SUBTRACT a FROM b
                expr_t = "f64" if "f64" in (t,) else "i64"
                if s.get("rounded"):
                    val, expr_t = self._apply_rounded(val, expr_t, dit)
                lines = self.store(s["dest"], val, expr_t, dit) + [f"pc = {ft};"]
                self.L(i, f"{k.upper()} ... {'TO' if mode == 'to' else 'FROM'}", lines)

        elif k == "multiply":
            ac, at = self.expr(s["a"])
            bc, bt = self.expr(s["b"])
            ac, bc, t = self.unify(ac, at, bc, bt)
            if s.get("giving"):
                git = self.item(s["giving"])
                mv = f"({ac} * {bc})"
                if s.get("rounded"):
                    mv, t = self._apply_rounded(mv, t, git)
                lines = self.store(s["giving"], mv, t, git) + [f"pc = {ft};"]
            else:
                bit = self.item(s["b"])
                lines = self.store(s["b"], f"({ac} * {bc})", t, bit) + [f"pc = {ft};"]
            self.L(i, "MULTIPLY ... BY ...", lines)

        elif k == "divide":
            ac, at = self.expr(s["a"])
            bc, bt = self.expr(s["b"])
            ac, bc, t = self.unify(ac, at, bc, bt)
            git = self.item(s["giving"])
            # Exact division: divide in f64 so a fractional quotient
            # survives to the store, where the recipient PIC truncates it
            # (DIVIDE 6002 BY 8 GIVING x with x PIC 999V9 -> 750.2, not
            # 750.0).  REMAINDER below still uses integer semantics.
            if t == "i64":
                dv = f"(({ac} as f64) / ({bc} as f64))"
            else:
                dv = f"({ac} / {bc})"
            if s.get("rounded"):
                dv, t = self._apply_rounded(dv, t, git)
            # REMAINDER (GnuCOBOL semantics): the quotient is truncated to
            # the GIVING field's decimal scale d, and the remainder is
            # dividend - divisor * that quotient -- equivalently
            # (dividend * 10^d mod divisor) / 10^d.  Verified against
            # GnuCOBOL 3.1.2: 2/3 GIVING 9(2)V9 REMAINDER 9(3)V99 -> 0.20
            # (not 2); 50661/5 GIVING 9(2)V9 -> 0.00 even though the
            # stored quotient overflows to 32.2; 7/2 GIVING 9(5) -> 1.
            # Rust's % truncates toward zero like COBOL and keeps the
            # dividend's sign, matching GnuCOBOL's convention.
            #
            # The remainder value is computed into a temporary BEFORE the
            # quotient store: GIVING may alias the dividend (fuzz seed
            # 1085: DIVIDE NAW65 BY 8944 GIVING NAW65 REMAINDER FAX49 --
            # storing the quotient first clobbered the dividend before
            # the remainder read it).  GnuCOBOL computes both results
            # from the original operands, then stores quotient then
            # remainder; remainder-last keeps GIVING/REMAINDER aliasing
            # winning with the remainder (divideremtest case 4).
            rem = s.get("remainder")
            pre, post = [], []
            if rem is not None:
                rt = self.item(rem)
                gdec = git.get("dec", 0) if git.get("type") == "f64" else 0
                if gdec == 0:
                    rv, rvt = f"({ac} % {bc})", t
                else:
                    p = 10 ** gdec
                    if t == "i64":
                        rv = f"(((({ac}) * {p}) % ({bc})) as f64 / {p}.0)"
                    else:
                        rv = f"((({ac}) * {p}.0) % ({bc}) / {p}.0)"
                    rvt = "f64"
                tmp = f"__rem{i}"
                pre = [f"let {tmp} = {rv};"]
                post = self.store(rem, tmp, rvt, rt)
            lines = (pre + self.store(s["giving"], dv, "f64", git)
                     + [f"pc = {ft};"] + post)
            self.L(i, "DIVIDE ... GIVING", lines)

        elif k == "compute":
            dit = self.item(s["dest"])
            ec, et = self.expr(s["expr"])
            if s.get("rounded"):
                ec, et = self._apply_rounded(ec, et, dit)
            lines = self.store(s["dest"], ec, et, dit) + [f"pc = {ft};"]
            self.L(i, "COMPUTE", lines)

        elif k == "sort":
            it = self.item(s["tbl"])
            if not it.get("occurs"):
                raise CobolError(
                    f"SORT: {s['tbl']['name']} has no OCCURS clause")
            if it.get("odo"):
                raise CobolError(
                    f"SORT: {s['tbl']['name']} is OCCURS DEPENDING ON; "
                    "variable-length tables cannot be sorted (v1)")
            if it["type"] not in ("i64", "f64", "str"):
                raise CobolError(f"SORT: unsupported element type "
                                 f"{it['type']!r}")
            if it["type"] == "f64":
                cmp = ("b.partial_cmp(a).unwrap()" if s["dir"] == "desc"
                       else "a.partial_cmp(b).unwrap()")
            else:
                cmp = "b.cmp(a)" if s["dir"] == "desc" else "a.cmp(b)"
            # sort_by is stable -- equal elements keep their relative order
            lines = [f"ctx.{it['field']}.sort_by(|a, b| {cmp});",
                     f"pc = {ft};"]
            self.L(i, "SORT " + s["tbl"]["name"]
                   + (" DESC" if s["dir"] == "desc" else ""), lines)

        elif k == "search":
            tblit = self.item(s["tbl"], allow_group=True)
            if not tblit.get("occurs"):
                raise CobolError("SEARCH: target item has no OCCURS clause")
            if tblit["type"] == "group":
                # a group table: its field tables all have its count
                tblit = self.leaves_of(tblit)[0]
            vit = None
            if s.get("vary"):
                vit = self.item(s["vary"])
                if vit["type"] == "str":
                    raise CobolError("SEARCH: VARYING index must be numeric")
            if not s["whens"] and not s.get("where") and not s.get("body"):
                raise CobolError("SEARCH: nothing to do (no body/WHEN)")
            found_tgt = s["found_id"] if s.get("body") else ft
            head = [f"let __n = ctx.{tblit['field']}.len() as i64;",
                    "let mut __i = 0i64;",
                    "let mut __found = usize::MAX;"]
            test = []
            if vit is not None:
                test.append(f"ctx.{vit['field']} = {self.conv('__i + 1', 'i64', vit)};")
            branches = []
            for (c, _b), wid in zip(s["whens"], s["when_ids"]):
                branches.append(f"if ({self.cond(c)}) "
                                f"{{ __found = {wid}; break; }}")
            if s.get("where"):
                branches.append(f"if ({self.cond(s['where'])}) "
                                f"{{ __found = {found_tgt}; break; }}")
            elif not s["whens"] and s.get("body"):
                branches.append(f"__found = {found_tgt}; break;")
            if branches:
                test.append(" else ".join(branches))
            test.append("__i += 1;")
            notft = s["atend_id"] if s.get("at_end") else ft
            tail = (f"if __found != usize::MAX {{ pc = __found; }} "
                    f"else {{ pc = {notft}; }}")
            self.L(i, "SEARCH" + (" ALL" if s.get("all") else ""),
                   head + ["while __i < __n {"] + test + ["}", tail])
            if s.get("body"):
                self.emit_stmts(s["body"], ft)
            for b in s["whens"]:
                self.emit_stmts(b[1], ft)
            if s.get("at_end"):
                self.emit_stmts(s["at_end"], ft)

        elif k == "accept":
            if s["unit"] != "DATE":
                raise CobolError("ACCEPT ... FROM supports only DATE (v1)")
            dit = self.item(s["dest"])
            if dit["type"] == "i64":
                lines = [f"ctx.{dit['field']} = "
                         f"{self.conv('__today().parse::<i64>().unwrap_or(0)', 'i64', dit)};"]
            elif dit["type"] == "str":
                lines = [f"ctx.{dit['field']} = pad_str(&__today(), "
                         f"{dit['len']});"]
            else:
                raise CobolError("ACCEPT FROM DATE: destination must be "
                                 "PIC 9 or PIC X")
            lines.append(f"pc = {ft};")
            self.L(i, "ACCEPT FROM DATE", lines)

        elif k == "display":
            # A group operand expands to its elementary fields: DISPLAY of
            # a group concatenates the fields' images in declaration order
            # (GnuCOBOL shows the physical record image).
            ops = []
            for it in s["items"]:
                g = self._group_of(it)
                if self._is_area_group(g):
                    ops.append((self._area_str(g), "str", {}, 0))
                    continue
                if g is None:
                    code, t = self.expr(it)
                    pic = {}
                    dec = 0
                    if it["k"] in ("var", "sub"):
                        pic = self.item(it).get("picinfo") or {}
                        dec = self.item(it)["dec"]
                    ops.append((code, t, pic, dec))
                    continue
                for lf, lr in self._elem_refs(it, g):
                    if lr is None:
                        raise CobolError(
                            f"DISPLAY {g['name']}: the group contains OCCURS "
                            "tables, which have no single display image")
                    code, _ = self.expr(lr)
                    ops.append((code, lf["type"],
                                lf.get("picinfo") or {}, lf.get("dec", 0)))
            fmt, args = [], []
            for code, t, pic, dec in ops:
                ed = pic.get("edit")
                if t == "str":
                    fmt.append("{}")
                    # GnuCOBOL displays X fields at full width (trailing
                    # padding included) -- do not trim here.
                    args.append(code)
                elif ed is not None:
                    fmt.append("{}")
                    num = f"({code}) as f64" if t == "i64" else code
                    args.append(f'__edit_fmt({num}, "{expand_pic_parens(ed)}")')
                elif t == "i64" and pic.get("kind") == "int":
                    # GnuCOBOL convention: zero-pad to the PIC width; signed
                    # fields always show + / - (even for zero: "+0000")
                    w = pic.get("indig", 0)
                    fmt.append("{:+0%d}" % (w + 1) if pic.get("signed")
                               else "{:0%d}" % w)
                    args.append(code)
                elif t == "i64":
                    fmt.append("{}")
                    args.append(code)
                else:
                    if pic.get("kind") == "float" and dec > 0:
                        # integer part zero-padded to PIC width, fixed decimals
                        w = pic.get("indig", 0) + dec + 1 + (1 if pic.get("signed") else 0)
                        fmt.append("{:%s0%d.%d}" % ("+" if pic.get("signed") else "", w, dec))
                    else:
                        fmt.append("{:.%d}" % dec)
                    args.append(code)
            lines = ['println!("%s", %s);' % ("".join(fmt), ", ".join(args)),
                     f"pc = {ft};"]
            self.L(i, "DISPLAY", lines)

        elif k == "if":
            c = self.cond(s["cond"])
            else_target = s["else_id"] if s.get("else") else s["end_id"]
            self.L(i, "IF", f"if {c} {{ pc = {s['then_id']}; }} "
                            f"else {{ pc = {else_target}; }}")
            self.emit_stmts(s["then"], s["end_id"])
            if s.get("else"):
                self.emit_stmts(s["else"], s["end_id"])

        elif k == "perform_until":
            c = self.cond(s["cond"])
            if s.get("test_after"):
                # entry jumps straight into the body; the check lives at its
                # own label so the body always runs at least once.
                self.L(i, "PERFORM UNTIL (test after)",
                       f"pc = {s['body_start']};")
                self.emit_stmts(s["body"], s["check_id"])
                self.L(s["check_id"], "PERFORM UNTIL check",
                       f"if !({c}) {{ pc = {s['body_start']}; }} "
                       f"else {{ pc = {s['exit_id']}; }}")
            else:
                self.L(i, "PERFORM UNTIL",
                       f"if {c} {{ pc = {s['exit_id']}; }} else {{ pc = {s['body_start']}; }}")
                self.emit_stmts(s["body"], i)

        elif k == "perform_times":
            cc, _ct = self.expr(s["count"])
            bs = s["body_start"]
            self.L(i, f"PERFORM {cc} TIMES",
                   f"let t0 = ({cc}) as i64; "
                   f"if t0 > 0 {{ times.push(t0); pc = {bs}; }} "
                   f"else {{ pc = {ft}; }}")
            self.emit_stmts(s["body"], s["check_id"])
            self.L(s["check_id"], "PERFORM TIMES check",
                   f"let t = times.pop().unwrap(); "
                   f"if t > 1 {{ times.push(t - 1); pc = {bs}; }} "
                   f"else {{ pc = {ft}; }}")

        elif k == "perform_varying":
            c = self.cond(s["cond"])
            vit = self.item(s["var"])
            ic, it = self.expr(s["init"])
            if s.get("test_after"):
                self.L(i, "PERFORM VARYING (test after)",
                       self.store(s["var"], ic, it, vit)
                       + [f"pc = {s['body_start']};"])
                step_test = (f"if !({c}) {{ pc = {s['body_start']}; }} "
                             f"else {{ pc = {s['exit_id']}; }}")
            else:
                self.L(i, "PERFORM VARYING",
                       self.store(s["var"], ic, it, vit)
                       + [f"if {c} {{ pc = {s['exit_id']}; }} "
                        f"else {{ pc = {s['body_start']}; }}"])
                step_test = (f"if {c} {{ pc = {s['exit_id']}; }} "
                             f"else {{ pc = {s['body_start']}; }}")
            self.emit_stmts(s["body"], s["inc_id"])
            stc, stt = self.expr(s["step"])
            dc, dt = self.expr(s["var"])
            ca, cb, t = self.unify(dc, dt, stc, stt)
            # Increment label carries its OWN check: jumping back to label `i`
            # would re-run the init and reset the variable every iteration.
            self.L(s["inc_id"], "PERFORM VARYING step",
                   self.store(s["var"], f"({ca} + {cb})", t, vit)
                   + [step_test])

        elif k == "string":
            dit = self.item(s["dest"])
            if dit["type"] != "str":
                raise CobolError("STRING INTO target must be a PIC X field")
            lines = ["let mut __sb = String::new();"]
            for (src, delim) in s["parts"]:
                code, t = self.expr(src)
                # always clone: ctx fields are String (not Copy) and must not move
                code = f"({code}).to_string()"
                if delim:
                    code = (f"{{ let __v = {code}; "
                            f"match __v.find({self.rust_str(delim)}) {{ "
                            f"Some(__p) => __v[..__p].to_string(), "
                            f"None => __v }} }}")
                lines.append(f"__sb.push_str(&({code}));")
            lines.append(f"let __ovf = __sb.chars().count() > {dit['len']};")
            lines.append(f"ctx.{dit['field']} = pad_str(&__sb, {dit['len']});")
            if s.get("onsize") or s.get("notonsize"):
                on_t = s["onsize_id"] if s.get("onsize") else ft
                not_t = s["notonsize_id"] if s.get("notonsize") else ft
                lines.append(f"if __ovf {{ pc = {on_t}; }} else {{ pc = {not_t}; }}")
            else:
                lines.append(f"pc = {ft};")
            self.L(i, "STRING", lines)
            if s.get("onsize"):
                self.emit_stmts(s["onsize"], ft)
            if s.get("notonsize"):
                self.emit_stmts(s["notonsize"], ft)

        elif k == "unstring":
            code, t = self.expr(s["src"])
            if t != "str":
                code = f"({code}).to_string()"
            ditems = [self.item(d) for d in s["dests"]]
            lines = [f"let mut __rest = ({code}).to_string();",
                     "let mut __parts: Vec<String> = Vec::new();"]
            if s["delim"]:
                d = self.rust_str(s["delim"])
                lines += [
                    f"while !__rest.is_empty() {{",
                    f"    match __rest.find({d}) {{",
                    f"        Some(__p) => {{ __parts.push(__rest[..__p].to_string());",
                    f"            __rest = __rest[__p + {d}.chars().count()..].to_string(); }}",
                    f"        None => {{ __parts.push(__rest.clone()); __rest = String::new(); }}",
                    f"    }}",
                    f"}}",
                ]
            else:
                lines.append("if !__rest.is_empty() { __parts.push(__rest); }")
            for idx, dit in enumerate(ditems):
                if dit["type"] == "str":
                    lines.append(
                        f"if let Some(__p) = __parts.get({idx}) {{ "
                        f"ctx.{dit['field']} = pad_str(__p, {dit['len']}); }}")
                else:
                    rt = "i64" if dit["type"] == "i64" else "f64"
                    lines.append(
                        f"if let Some(__p) = __parts.get({idx}) {{ "
                        f"ctx.{dit['field']} = "
                        f"{self.conv('__p.trim().parse::<%s>().unwrap_or_default()' % rt, rt, dit)}; }}")
            if s["count"] is not None:
                cit = self.item(s["count"])
                cnt_code = "std::cmp::min(__parts.len(), %d) as i64" % len(ditems)
                lines.append("ctx.%s = %s;" % (cit["field"],
                                                self.conv(cnt_code, "i64", cit)))
            if s.get("counts"):
                # COUNTS IN c1 c2 ...: 1 for each dest that received data
                for idx, cnode in enumerate(s["counts"]):
                    cit = self.item(cnode)
                    cnt_code = ("(if %d < __parts.len() { 1 } else { 0 }) as i64"
                                % idx)
                    lines.append("ctx.%s = %s;" % (cit["field"],
                                                    self.conv(cnt_code, "i64", cit)))
            # overflow: more parts than receivers, or a part too long for its dest
            ovf = [f"__parts.len() > {len(ditems)}"]
            for idx, dit in enumerate(ditems):
                if dit["type"] == "str":
                    ovf.append("__parts.get(%d).map_or(false, |__q| "
                               "__q.chars().count() > %d)" % (idx, dit["len"]))
            lines.append("let __ovf = %s;" % " || ".join(ovf))
            if s.get("onsize") or s.get("notonsize"):
                on_t = s["onsize_id"] if s.get("onsize") else ft
                not_t = s["notonsize_id"] if s.get("notonsize") else ft
                lines.append(f"if __ovf {{ pc = {on_t}; }} else {{ pc = {not_t}; }}")
            else:
                lines.append(f"pc = {ft};")
            self.L(i, "UNSTRING", lines)
            if s.get("onsize"):
                self.emit_stmts(s["onsize"], ft)
            if s.get("notonsize"):
                self.emit_stmts(s["notonsize"], ft)

        elif k == "perform_call":
            # Push (return address, end label of the range's last
            # paragraph). Only that paragraph's end returns; every other
            # paragraph end inside the range falls through, so GO TO within
            # the range and PERFORM of a SECTION behave like COBOL.
            # Return address is the EMIT-TIME fallthrough, not i+1: when
            # the PERFORM is the last statement of an IF then-branch, i+1
            # is the else_id -- the paragraph would return straight into
            # the ELSE code instead of past END-IF.
            first, last = self._range(s["para"], s.get("thru"))
            what = s["para"] + (" THRU " + s["thru"] if s.get("thru") else "")
            self.L(i, f"PERFORM {what}",
                   f"ret_stack.push(({ft}, {last['end']})); "
                   f"pc = {first['start']};")

        elif k == "goto":
            first, _last = self._range(s["para"])
            self.L(i, f"GO TO {s['para']}", f"pc = {first['start']};")

        elif k == "exit_paragraph":
            # to the paragraph's end label, which returns if this paragraph
            # ends the active PERFORM range and falls through otherwise
            self.L(i, "EXIT PARAGRAPH", f"pc = {self._cur_para['end']};")

        elif k == "exit_section":
            sec = self._cur_para.get("sec")
            if sec is None:
                raise CobolError(f"line {s.get('line', '?')}: EXIT SECTION "
                                 "outside a SECTION")
            _first, last = self._range(sec)
            self.L(i, "EXIT SECTION", f"pc = {last['end']};")

        elif k == "stop":
            self.L(i, "STOP RUN", "pc = usize::MAX;")

        elif k == "inspect":
            tit = self.item(s["tgt"])
            if tit["type"] != "str":
                raise CobolError("INSPECT target must be a PIC X field")
            lines = []
            for cl in s["clauses"]:
                p = (self._inspect_str(cl["pat"])
                     if cl.get("pat") is not None else '""')
                if cl["op"] == "replace":
                    r = self._inspect_str(cl["rep"])
                    if cl["scope"] == "all":
                        lines.append(
                            "{ let __p = %s; let __r = %s; "
                            "ctx.%s = ctx.%s.replace(__p, __r); }" % (p, r,
                                                           tit["field"],
                                                           tit["field"]))
                    elif cl["scope"] in ("leading", "trailing"):
                        lead = cl["scope"] == "leading"
                        lines.append(
                            "{ let __p = %s; let __r = %s; "
                            "let __s = ctx.%s.clone(); let __n = %s; "
                            "let __k = __n * __p.len(); "
                            "ctx.%s = %s; }" % (
                                p, r, tit["field"],
                                self._run_count("__s", "__p", lead),
                                tit["field"],
                                "format!(\"{}{}\", __r.repeat(__n), "
                                "&__s[__k..])" if lead else
                                "format!(\"{}{}\", &__s[..__s.len() - __k], "
                                "__r.repeat(__n))"))
                    else:
                        fn = "find"
                        lines.append(
                            "{ let __p = %s; let __r = %s; "
                            "let __s = ctx.%s.clone(); "
                            "match __s.%s(__p) { "
                            "Some(__i) => ctx.%s = format!(\"{}{}{}\", "
                            "&__s[..__i], __r, &__s[__i + __p.len()..]), "
                            "None => {} } }" % (p, r, tit["field"], fn,
                                                tit["field"]))
                else:  # tally
                    cit = self.item(cl["var"])
                    if cl["scope"] == "all":
                        cnt = "ctx.%s.matches(&(%s)).count() as i64" % (
                            tit["field"], p)
                    elif cl["scope"] in ("leading", "trailing"):
                        cnt = "({ let __s = &ctx.%s; let __p = %s; %s } " \
                              "as i64)" % (tit["field"], p, self._run_count(
                                  "__s", "__p", cl["scope"] == "leading"))
                    elif cl["scope"] == "characters":
                        # FOR CHARACTERS (audit T07): the field length.
                        cnt = ("ctx.%s.chars().count() as i64"
                               % tit["field"])
                    elif cl["scope"] == "characters_before":
                        # characters before the first INITIAL occurrence;
                        # the whole field when the pattern is absent.
                        cnt = ("{ let __s = &ctx.%s; let __p = %s; "
                               "match __s.find(&__p) { "
                               "Some(__i) => __i as i64, "
                               "None => __s.chars().count() as i64 } }"
                               % (tit["field"], p))
                    elif cl["scope"] == "characters_after":
                        # characters after the first INITIAL occurrence;
                        # zero when the pattern is absent.
                        cnt = ("{ let __s = &ctx.%s; let __p = %s; "
                               "match __s.find(&__p) { "
                               "Some(__i) => (__s.len() - __i - __p.len()) "
                               "as i64, "
                               "None => 0 } }" % (tit["field"], p))
                    else:
                        raise CobolError("INSPECT TALLYING FOR FIRST is not "
                                         "COBOL; use ALL or LEADING")
                    # If the TALLYING counter is a float field, promote the
                    # i64 count to f64 so the addition never mixes types
                    # (E0277: cannot add i64 to f64).
                    if cit["type"] == "f64":
                        cnt = f"({cnt} as f64)"
                    # GnuCOBOL/standard: TALLYING increments the counter,
                    # it does not reset it.
                    cnt = f"((ctx.{cit['field']}) + ({cnt}))"
                    lines.append("ctx.%s = %s;" % (cit["field"],
                                                   self.conv(cnt, "i64", cit)))
            lines.append(f"pc = {ft};")
            self.L(i, "INSPECT", lines)

        elif k == "initialize":
            lines = []
            for d in s["dests"]:
                dit = self.item(d, allow_group=True)
                if dit["type"] == "group" and d.get("k") == "sub":
                    # one element of a group table: INITIALIZE ENT(I)
                    for lf, lr in self._elem_refs(d, dit):
                        lines.extend(self._init_one(lf, lr))
                    continue
                if dit["type"] == "group":
                    # INITIALIZE of a group resets every elementary field
                    for lf in self.leaves_of(dit):
                        # INITIALIZE skips items under a REDEFINES
                        if self._is_area_group(dit) and \
                                self._under_redef(lf, below=dit):
                            continue
                        lines.extend(self._init_one(lf, None))
                    continue
                lines.extend(self._init_one(dit, d))
            lines.append(f"pc = {ft};")
            self.L(i, "INITIALIZE", lines)

        elif k in ("open", "close", "read", "write", "rewrite"):
            lines = self._emit_fileio(s, i, ft)
            self.L(i, s["k"].upper(), lines)
            if s["k"] == "read":
                if s.get("atend"):
                    self.emit_stmts(s["atend"], ft)
                if s.get("notend"):
                    self.emit_stmts(s["notend"], ft)

        elif k == "noop":
            self.L(i, "(continuation)", f"pc = {ft};")

        else:
            raise CobolError(f"internal: cannot emit {k!r}")

    # -- file I/O codegen ----------------------------------------------------
    def _fd(self, name, what):
        fd = self.p.files.get(name)
        if fd is None:
            known = ", ".join(self.p.files) or "(no FDs)"
            raise CobolError(f"{what}: unknown file {name} (known: {known})")
        return fd

    def _emit_fileio(self, s, i, ft):
        k = s["k"]
        lines = []
        if k == "open":
            for o in s["opens"]:
                fd = self._fd(o["file"], "OPEN")
                mode = o["mode"]
                if mode not in ("INPUT", "OUTPUT", "I-O", "EXTEND"):
                    raise CobolError(f"OPEN: mode {mode} required before file "
                                     f"{o['file']}")
                m = mode.lower().replace("-", "")
                read_existing = m in ("input", "extend", "io")
                lines.append(
                    '__files.insert(%s.to_string(), __FileState {\n'
                    '    path: %s.to_string(), mode: %s.to_string(),\n'
                    '    lines: %s, idx: 0, dirty: %s });'
                    % (self.rust_str(o["file"]), self.rust_str(fd["path"]),
                       self.rust_str(m),
                       "__read_lines(%s)" % self.rust_str(fd["path"]) if read_existing
                       else "Vec::new()",
                       "false" if m == "input" else "true"))
            lines.append(f"pc = {ft};")
        elif k == "close":
            for fname in s["closes"]:
                self._fd(fname, "CLOSE")
                lines.append(
                    'if let Some(__f) = __files.remove(%s) {\n'
                    '    if __f.dirty {\n'
                    '        let mut __out = __f.lines.join("\\n");\n'
                    '        if !__out.is_empty() { __out.push(\'\\n\'); }\n'
                    '        let _ = std::fs::write(&__f.path, __out);\n'
                    '    }\n}' % self.rust_str(fname))
            lines.append(f"pc = {ft};")
        elif k == "read":
            fd = self._fd(s["file"], "READ")
            it = self.item(s["into"]) if s.get("into") else fd["rec"]
            if it["type"] != "str":
                raise CobolError("READ INTO target must be a PIC X field")
            if s.get("atend_para"):
                lab = self.para_label.get(s["atend_para"])
                if lab is None:
                    raise CobolError(f"READ AT END: paragraph "
                                     f"{s['atend_para']} not found "
                                     f"(known: {', '.join(self.para_label) or '(none)'})")
                at_t = lab
            else:
                at_t = s["atend_id"] if s.get("atend") else ft
            ok_t = s["notend_id"] if s.get("notend") else ft
            lines.append(
                'match __files.get_mut(%s) {\n'
                '    Some(__f) if (__f.mode == "input" || __f.mode == "io") && __f.idx < __f.lines.len() => {\n'
                '        let __line = __f.lines[__f.idx].clone();\n'
                '        __f.idx += 1;\n'
                '        ctx.%s = pad_str(&__line, %d);\n'
                '        pc = %d;\n'
                '    }\n'
                '    _ => { pc = %d; }\n'
                '}' % (self.rust_str(s["file"]), it["field"], it["len"], ok_t, at_t))
        elif k in ("write", "rewrite"):
            verb = k.upper()
            if s["name"] in self.p.files:
                raise CobolError(f"{verb} expects a record name, not file {s['name']}")
            it = self.items_by_name.get(s["name"])
            fd = None
            for cand in self.p.files.values():
                if cand["rec"] is it:
                    fd = cand
                    break
            if fd is None:
                raise CobolError(f"{verb} {s['name']}: record does not belong to "
                                 "any FD")
            if k == "rewrite":
                # replace the record READ last positioned on (idx-1); in
                # EXTEND/OUTPUT files with idx==0, replace the last line
                # written so far. No-op only on a truly empty file.
                act = ('        let __rec = __rec.trim_end().to_string();\n'
                       '        if __f.idx > 0 {\n'
                       '            let __i = __f.idx - 1;\n'
                       '            if __i < __f.lines.len() { __f.lines[__i] = __rec; }\n'
                       '        } else if let Some(__i) = __f.lines.len().checked_sub(1) {\n'
                       '            __f.lines[__i] = __rec;\n'
                       '        }\n')
            else:
                act = '        __f.lines.push(__rec.trim_end().to_string());\n'
            src = 'ctx.%s.clone()' % it["field"]
            if s.get("frm"):
                fc, fty = self.expr(s["frm"])
                if fty != "str":
                    fc = 'format!("{}", %s)' % fc
                # REWRITE rec FROM field (audit F17): the field replaces
                # the record content, padded to the record size (the
                # take() below truncates).
                src = 'format!("{:<w$}", %s, w = %d)' % (fc, it["len"])
            lines.append(
                'match __files.get_mut(%s) {\n'
                '    Some(__f) if __f.mode != "input" => {\n'
                '        let __rec = %s;\n'
                '        let __rec = __rec.chars().take(%d).collect::<String>();\n'
                '%s'
                '        pc = %d;\n'
                '    }\n'
                '    _ => { pc = %d; }\n'
                '}' % (self.rust_str(fd["name"]), src, it["len"],
                       act, ft, ft))
        return lines

    # -- final render ----------------------------------------------------------
    def render(self):
        # context struct
        fields = []
        inits = []
        for it in self.p.items:
            if it["type"] == "group":
                continue
            t = "String" if it["type"] == "str" else it["type"]
            n = it.get("occurs")
            if n:
                t = f"Vec<{t}>"
            fields.append(f"    {it['field']}: {t},")
            val = it["value"]
            # nearest enclosing group VALUE (figurative) applies
            gval = next((self.items_by_name[g]["value"]
                         for g in reversed(it.get("parents", []))
                         if g in self.items_by_name
                         and self.items_by_name[g].get("value") is not None),
                        None)
            if gval is not None and val is not None:
                raise CobolError(
                    f"{it['name']} has a VALUE inside a group that has one "
                    "too; give the VALUE at one level only")
            if val is None:
                val = gval
            if val is not None:
                if val.get("fig") and it["type"] != "str" \
                        and val["k"] == "str":
                    raise CobolError(
                        f"VALUE {val['v']!r} on numeric item {it['name']} "
                        "(via its group) is not supported")
                vc, vt = self.expr(self._fill_fig(val, it))
                dflt = self.conv(vc, vt, it)
            elif it["type"] == "i64":
                dflt = "0"
            elif it["type"] == "f64":
                dflt = "0.0"
            else:
                dflt = f"pad_str(\"\", {it['len']})"
            if n:
                inits.append(f"            {it['field']}: vec![{dflt}; {n}],")
            else:
                inits.append(f"            {it['field']}: {dflt},")
            if it.get("area") is not None:
                fields.append(f"    __sh_{it['field']}: {t},")
                inits.append(inits[-1].replace(f" {it['field']}:",
                                               f" __sh_{it['field']}:", 1))
        for k, ar in enumerate(self.areas):
            fields.append(f"    __area{k}: Vec<u8>,")
            inits.append(f"            __area{k}: vec![0u8; {ar['size']}],")
        struct = "#[derive(Clone)]\nstruct __Ctx {\n" + "\n".join(fields) + "\n}\n\n"
        struct += "impl __Ctx {\n    fn new() -> Self {\n        let mut __s = Self {\n"
        struct += "\n".join(inits)
        struct += ("\n        };\n        __s.__init_areas();\n        __s\n"
                   "    }\n}\n\n")
        struct += self._area_methods()

        body = []
        for sid, comment, lines in self.out:
            body.append(f"            {sid} => {{")
            body.append(f"                // {comment}")
            for ln in lines:
                body.append(f"                {ln}")
            body.append(f"            }}")
        match_block = "\n".join(body)

        return PRELUDE + struct + """fn main() {
    let mut ctx = __Ctx::new();
    let mut pc: usize = 0;
    let mut ret_stack: Vec<(usize, usize)> = Vec::new();
    let mut times: Vec<i64> = Vec::new();
    let mut __files: std::collections::HashMap<String, __FileState> =
        std::collections::HashMap::new();
    'prog: loop {
        ctx.__sync();
        match pc {
%s
            _ => break 'prog,
        }
    }
}
""" % match_block


PRELUDE = """// Generated by cobol2rust -- DO NOT EDIT.
#![allow(dead_code, unused_imports, unused_variables, unused_mut, unused_parens)]

// Byte images for records that use REDEFINES (see CodeGen._layout).
fn __enc_str(a: &mut [u8], off: usize, len: usize, s: &str) {
    let mut cs = s.chars();
    for k in 0..len {
        a[off + k] = match cs.next() {
            Some(c) if (c as u32) < 256 => c as u32 as u8,
            Some(_) => b'?',
            None => b' ',
        };
    }
}

fn __dec_str(a: &[u8], off: usize, len: usize) -> String {
    a[off..off + len].iter().map(|&b| b as char).collect()
}

// Zoned decimal: one ASCII digit per byte; a negative signed value carries
// its sign in the last byte as GnuCOBOL does ('0'..'9' -> 'p'..'y').
fn __enc_zoned(a: &mut [u8], off: usize, n: usize, v: i64, signed: bool) {
    let mut m = v.unsigned_abs();
    for k in (0..n).rev() {
        a[off + k] = b'0' + (m % 10) as u8;
        m /= 10;
    }
    if signed && v < 0 && n > 0 {
        a[off + n - 1] += 0x40;
    }
}

// The zoned DISPLAY image of a numeric item as text (STRING sends it).
fn __zoned_str(v: i64, n: usize, signed: bool) -> String {
    let mut a = vec![0u8; n];
    __enc_zoned(&mut a, 0, n, v, signed);
    a.iter().map(|&b| b as char).collect()
}

// Bytes that are not digits read as their low nibble (spaces as 0),
// like GnuCOBOL's COB_D2I; such data is invalid COBOL either way.
fn __dec_zoned(a: &[u8], off: usize, n: usize, signed: bool) -> i64 {
    let mut v: i64 = 0;
    let mut neg = false;
    for k in 0..n {
        let mut b = a[off + k];
        if signed && k + 1 == n && (0x70..=0x79).contains(&b) {
            neg = true;
            b -= 0x40;
        }
        v = v * 10 + (b & 0x0F).min(9) as i64;
    }
    if neg { -v } else { v }
}

// Packed decimal (COMP-3): two digits per byte, sign in the last nibble
// (C positive, D negative, F unsigned).
fn __enc_packed(a: &mut [u8], off: usize, nb: usize, v: i64, signed: bool) {
    let mut m = v.unsigned_abs();
    let mut nib = vec![0u8; nb * 2];
    nib[nb * 2 - 1] = if !signed { 0x0F } else if v < 0 { 0x0D } else { 0x0C };
    for k in (0..nb * 2 - 1).rev() {
        nib[k] = (m % 10) as u8;
        m /= 10;
    }
    for k in 0..nb {
        a[off + k] = (nib[2 * k] << 4) | nib[2 * k + 1];
    }
}

fn __dec_packed(a: &[u8], off: usize, nb: usize) -> i64 {
    let mut v: i64 = 0;
    for k in 0..nb {
        let b = a[off + k];
        v = v * 10 + (b >> 4).min(9) as i64;
        if k + 1 < nb {
            v = v * 10 + (b & 0x0F).min(9) as i64;
        }
    }
    if a[off + nb - 1] & 0x0F == 0x0D { -v } else { v }
}

fn pad_str(s: &str, n: usize) -> String {
    let mut out = String::from(s);
    while out.chars().count() < n {
        out.push(' ');
    }
    out.chars().take(n).collect()
}

fn fmt_f64(v: f64, dec: u32) -> String {
    format!("{:.*}", dec as usize, v)
}

// Truncate an f64 to `dec` decimal places the way GnuCOBOL does (it keeps
// only the low-order PIC digits, e.g. 99.999 -> 99.99).  A naive
// (x * 10^dec).trunc() misfires on values whose binary representation is a
// hair short of the decimal one (MOVE -9.87 -> -986.9999.. -> -986).  We
// render with extra digits -- which rounds away that representation noise --
// then cut the string at `dec` places, so genuine truncation is preserved.
// The extra-digit count must shrink as the magnitude grows: f64 carries
// ~16 significant digits, so noise sits around 10^(idigits-16) -- for a
// 6-digit integer part with dec=3, 9 extra digits render the noise itself
// (-641223.927999999956) and truncate it away (-> .927).  Capping the
// render at 15 - idigits places keeps the noise rounded off the string.
fn __trunc_f64(x: f64, dec: u32) -> f64 {
    let mag = x.abs();
    let idig = if mag >= 1.0 { mag.log10().floor() as i32 + 1 } else { 0 };
    let extra = (15 - idig - dec as i32).clamp(1, 9);
    let s = format!("{:.*}", (dec as i32 + extra) as usize, x);
    let (s, neg) = if let Some(r) = s.strip_prefix('-') {
        (r.to_string(), true)
    } else {
        (s, false)
    };
    let (ip, fp) = match s.split_once('.') {
        Some((a, b)) => (a.to_string(), b.to_string()),
        None => (s.to_string(), String::new()),
    };
    let mut fp = fp;
    while fp.chars().count() < dec as usize { fp.push('0'); }
    let cut: String = fp.chars().take(dec as usize).collect();
    let mag = if dec == 0 { ip } else { format!("{}.{}", ip, cut) };
    let v: f64 = mag.parse().unwrap_or(0.0);
    if neg { -v } else { v }
}

fn scmp(a: &str, b: &str) -> std::cmp::Ordering {
    let n = a.chars().count().max(b.chars().count());
    pad_str(a, n).cmp(&pad_str(b, n))
}

// sequential file registry (line-based records)
struct __FileState {
    path: String,
    mode: String,        // "input" | "output" | "extend" | "io"
    lines: Vec<String>,
    idx: usize,
    dirty: bool,
}

fn __read_lines(path: &str) -> Vec<String> {
    std::fs::read_to_string(path)
        .map(|s| s.lines().map(|l| l.to_string()).collect())
        .unwrap_or_default()
}

// ACCEPT FROM DATE: days since epoch -> YYMMDD (Hinnant civil algorithm).
// GnuCOBOL stores the 2-digit-year short form; a PIC 9(8) field displays
// it zero-padded (00261208), PIC 9(6) as 261208.
fn __today() -> String {
    use std::time::{SystemTime, UNIX_EPOCH};
    let days = SystemTime::now().duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs() / 86400).unwrap_or(0) as i64;
    let z = days + 719468;
    let era = if z >= 0 { z } else { z - 146096 } / 146097;
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y0 = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = if m <= 2 { y0 + 1 } else { y0 };
    format!("{:02}{:02}{:02}", y % 100, m, d)
}

// PIC editing (M6): interpret an edit picture at runtime.  All rules
// verified against GnuCOBOL 3.1.2:
//   9/0   digit slot (always shows a digit, zero-padded to the slot count)
//   Z     a zero left of the first significant digit -> blank; a zero
//         value suppresses every Z slot (PIC 9 units slots still show 0)
//   *     a zero left of the first significant digit -> '*'; a zero value
//         turns every * slot into '*' (ZZZ.99 + 0 -> "   .00", ****.99 + 0
//         -> "****.00")
//   $     floating insertion: the symbol sits in the slot just left of the
//         first significant digit; slots further left become blanks and
//         slots further right keep their digit.  When the first significant
//         digit is already in the leftmost slot there is no room, so the
//         leftmost digit is dropped to make space ($$$9.99 + 1234.56 ->
//         "$234.56").  A zero value puts '$' left of the units slot.
//   ,     comma; suppressed (blank) when it falls left of the first
//         significant digit
//   .     decimal point; digit slots after it are decimals
//   B     always blank -- and NOT a digit slot: GnuCOBOL truncates
//         9BB.99 to a single integer digit at store time
//   +/-   sign slots: '+' shows for every value (+12.34 -> "+12.34"),
//         '-' shows the sign only when negative (positive -> blank)
fn __edit_fmt(v: f64, pic: &str) -> String {
    let neg = v < 0.0;
    let av = v.abs();
    let chars: Vec<char> = pic.chars().collect();
    let n = chars.len();
    let is_slot = |c: char| matches!(c, '9' | '0' | 'Z' | '$' | '*');
    let mut indig = 0usize;
    let mut dec = 0usize;
    let mut seen = false;
    for &c in &chars {
        if c == '.' || c == 'V' { seen = true; }
        else if seen { if is_slot(c) { dec += 1; } }
        else if is_slot(c) { indig += 1; }
    }
    let s = format!("{:.*}", dec, av);
    let (ip_s, fp_s) = match s.split_once('.') {
        Some((a, b)) => (a, b),
        None => (s.as_str(), ""),
    };
    // Defensive left-truncation: keep only the last `indig` integer digits
    // (store-time truncation normally already did this).
    let mut ipd: Vec<char> = ip_s.chars().collect();
    while ipd.len() < indig { ipd.insert(0, '0'); }
    let ipd: Vec<char> = ipd[ipd.len().saturating_sub(indig)..].to_vec();
    let fpd: Vec<char> = fp_s.chars().collect();
    let fs = ipd.iter().position(|c| *c != '0');
    let has_dollar = chars.iter().any(|c| *c == '$');
    // '$' anchor, computed in CHARACTER space: the character immediately
    // left of the first significant digit's slot.  When a comma sits there
    // the '$' takes the comma's place ($,$$9.99 + 123.45 -> " $123.45");
    // when the significant digit is already in the leftmost slot there is
    // no room, so '$' takes char 0 and the leftmost digit is dropped.  A
    // zero value anchors on the units area: the last integer slot when that
    // slot is itself '$' ($$$.99 -> "  $.00"), otherwise the slot left of
    // the units digit ($$$9.99 -> "  $0.00").
    let mut slot_char: Vec<usize> = Vec::new();
    let mut last_ch = ' ';
    for (k, &c) in chars.iter().enumerate() {
        if c == '.' || c == 'V' { break; }
        if is_slot(c) { slot_char.push(k); last_ch = c; }
    }
    let anchor: Option<usize> = if !has_dollar {
        None
    } else {
        match fs {
            Some(0) => Some(0),
            Some(p) => slot_char.get(p).and_then(|&k| k.checked_sub(1)),
            None => {
                if last_ch == '$' {
                    slot_char.last().copied()
                } else {
                    slot_char.get(indig.saturating_sub(2)).copied()
                }
            }
        }
    };
    let mut out = String::new();
    let mut past = false;
    let mut si = 0usize;
    let mut fslot = 0usize;
    let mut sign_seen = false;
    for k in 0..n {
        let c = chars[k];
        if c == '.' || c == 'V' {
            if c == '.' { out.push('.'); }
            past = true;
        } else if is_slot(c) && !past {
            let d = *ipd.get(si).unwrap_or(&'0');
            let at_anchor = anchor == Some(k);
            let left_of_anchor = anchor.map_or(false, |a| k < a);
            si += 1;
            if at_anchor {
                out.push('$');
            } else if left_of_anchor {
                out.push(' ');
            } else if c == 'Z' || c == '*' {
                let sup = d == '0'
                    && (fs.is_none() || si - 1 < fs.unwrap());
                if sup {
                    out.push(if c == 'Z' { ' ' } else { '*' });
                } else {
                    out.push(d);
                }
            } else {
                out.push(d);
            }
        } else if is_slot(c) {
            let d = *fpd.get(fslot).unwrap_or(&'0');
            fslot += 1;
            out.push(d);
        } else {
            if anchor == Some(k) {
                // the '$' anchor landed on a comma's character
                out.push('$');
            } else {
                match c {
                ',' => {
                    // A comma shows only to the right of the first
                    // significant digit's slot; zeros suppress it (and it
                    // is consumed when it is the '$' anchor).
                    let show = match fs {
                        Some(p) => k > slot_char[p],
                        None => false,
                    };
                    if show { out.push(','); } else { out.push(' '); }
                }
                'B' => out.push(' '),
                '+' => { sign_seen = true; out.push(if neg { '-' } else { '+' }); }
                '-' => { sign_seen = true; out.push(if neg { '-' } else { ' ' }); }
                _ => {}
                }
            }
        }
    }
    if neg && !sign_seen { out.insert(0, '-'); }
    out
}

"""


# --------------------------------------------------------------------------
# Driver
# --------------------------------------------------------------------------

_COPY_RE = re.compile(
    r"^[ \t0-9]*COPY[ \t]+([A-Za-z][\w-]*)\.?[ \t]*$")


def expand_copies(src, base_dir, depth=0):
    """Textual COPY replacement (M6): a line that is only `COPY name.` is
    replaced by the contents of name.cbl/.cob, searched in <dir>/copy/, then
    <dir>/, then <dir>/copylib/. Recursive, depth-limited to 8."""
    if depth > 8:
        raise CobolError("COPY: nesting too deep (cycle?)")
    out = []
    for line in src.splitlines():
        m = _COPY_RE.match(line.strip()) if line.strip() else None
        if not m:
            out.append(line)
            continue
        name = m.group(1)
        for sub in ("copy", "", "copylib"):
            d = os.path.join(base_dir, sub) if sub else base_dir
            for ext in (".cbl", ".cob"):
                path = os.path.join(d, name + ext)
                if os.path.exists(path):
                    with open(path, "r", encoding="utf-8",
                              errors="replace") as f:
                        out.extend(expand_copies(f.read(), d, depth + 1)
                                   .splitlines())
                    break
            else:
                continue
            break
        else:
            raise CobolError(f"COPY: source member {name!r} not found "
                             f"(looked for {name}.cbl/.cob)")
    return "\n".join(out)


def compile_file(src, program_name=None):
    """Compile COBOL text (COPY already expanded) with the built-in parser."""
    p = Parser(src).parse_program()
    return CodeGen(p).compile(), p.program or program_name


def compile_json(doc, program_name=None):
    """Compile cobfront's JSON AST (a dict: `cobfront parse --ext
    cobol2rust`, or the browser build's reply)."""
    p = CobfrontParser(doc).parse_program()
    return CodeGen(p).compile(), p.program or program_name


def compile_path(path, parser="auto"):
    """Compile a source file. parser: "cobfront" (the shared front end; COPY
    and REPLACE are its job), "legacy" (the built-in parser and textual
    COPY), or "auto" (cobfront when it is installed)."""
    name = os.path.splitext(os.path.basename(path))[0]
    exe = find_cobfront() if parser != "legacy" else None
    if parser == "cobfront" and exe is None:
        raise CobolError(f"cobfront not found: install it on PATH, set "
                         f"{COBFRONT_ENV}, or build ../cobfront "
                         "(cargo build --release)")
    if exe is not None:
        return compile_json(cobfront_json(path, exe), name)
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        src = f.read()
    src = expand_copies(src, os.path.dirname(os.path.abspath(path)))
    return compile_file(src, name)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compile a subset of COBOL to Rust.")
    ap.add_argument("source", help="COBOL source file (.cbl/.cob)")
    ap.add_argument("-o", "--output", help="output .rs file (default: <source>.rs)")
    ap.add_argument("--emit-rs", action="store_true",
                    help="emit the generated Rust and stop (default behaviour)")
    ap.add_argument("--run", action="store_true",
                    help="after emitting .rs, compile it with rustc and run it")
    ap.add_argument("--rustc", default=os.environ.get("COBOL2RUST_RUSTC", "rustc"),
                    help="rustc executable used by --run (env: COBOL2RUST_RUSTC)")
    ap.add_argument("--parser", choices=("auto", "cobfront", "legacy"),
                    default=os.environ.get("COBOL2RUST_PARSER", "auto"),
                    help="front end: cobfront (the shared COBOL parser), "
                         "legacy (the built-in one), or auto: cobfront if "
                         "it is installed (env: COBOL2RUST_PARSER)")
    ap.add_argument("--version", action="version", version=f"cobol2rust {__version__}")
    args = ap.parse_args(argv)

    try:
        rust, prog = compile_path(args.source, args.parser)
    except CobolError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    out = args.output or (os.path.splitext(args.source)[0] + ".rs")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(rust)
    print(f"compiled {args.source} -> {out}  (program {prog})")
    if args.run:
        exe = os.path.splitext(out)[0] + (".exe" if os.name == "nt" else "")
        rc = subprocess.run(args.rustc.split() + ["-O", out, "-o", exe])
        if rc.returncode != 0:
            print(f"error: rustc failed ({rc.returncode})", file=sys.stderr)
            return rc.returncode
        return subprocess.run([os.path.abspath(exe)]).returncode
    if not args.emit_rs:
        print(f"next: rustc -O {out} -o {os.path.splitext(out)[0]}"
              + (".exe" if os.name == "nt" else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
