# The playground's glue: the browser runs this, and cobol2rust.py itself,
# in Pyodide (CPython compiled to WebAssembly). Nothing here translates
# COBOL; it only hands the text to the compiler and catches its errors.
# tools/build_site.py runs the same function in CPython as a smoke test.
import json
import os
import tempfile

import cobol2rust


def translate(src, copies=None, ast=None):
    """COBOL source text -> {"ok", "rust", "program", "error"}.

    copies maps COPY member file names ("CUSTREC.cbl") to their text, so
    the examples that use COPY work in the browser too. ast, when given,
    is cobfront's JSON reply for src (the page runs cobfront's WebAssembly
    build, the same front end as the command line); without it the
    built-in parser reads src.
    """
    try:
        if ast is not None:
            rust, prog = cobol2rust.compile_json(json.loads(ast), "PLAYGROUND")
            return {"ok": True, "rust": rust, "program": prog or "",
                    "error": ""}
        with tempfile.TemporaryDirectory() as d:
            for name, text in (copies or {}).items():
                os.makedirs(os.path.join(d, "copy"), exist_ok=True)
                with open(os.path.join(d, "copy", name), "w") as f:
                    f.write(text)
            src = cobol2rust.expand_copies(src, d)
            rust, prog = cobol2rust.compile_file(src, "PLAYGROUND")
        return {"ok": True, "rust": rust, "program": prog or "", "error": ""}
    except cobol2rust.CobolError as e:
        return {"ok": False, "rust": "", "program": "", "error": str(e)}
    except Exception as e:  # a crash is a bug report, not a user error
        return {"ok": False, "rust": "", "program": "",
                "error": "internal error (please open an issue): %s: %s"
                         % (type(e).__name__, e)}
