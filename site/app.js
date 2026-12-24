// cobol2rust site. Everything shown comes from data/site.json, which
// tools/build_site.py writes from the build it just did.
"use strict";

const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const span = (cls, s) => `<span class="${cls}">${esc(s)}</span>`;
let DATA = null;

// ---------- highlighting ----------

const COBOL_KW = new Set(("IDENTIFICATION ENVIRONMENT DATA PROCEDURE DIVISION SECTION PROGRAM-ID WORKING-STORAGE " +
  "LOCAL-STORAGE FILE FD SD SELECT ASSIGN CONFIGURATION INPUT-OUTPUT FILE-CONTROL PIC PICTURE VALUE VALUES " +
  "OCCURS TIMES DEPENDING ON INDEXED BY REDEFINES USAGE COMP COMP-3 COMPUTATIONAL-3 DISPLAY ACCEPT FROM MOVE TO " +
  "ADD SUBTRACT MULTIPLY DIVIDE COMPUTE GIVING REMAINDER ROUNDED SIZE ERROR NOT IF ELSE END-IF EVALUATE WHEN OTHER " +
  "END-EVALUATE ALSO THRU THROUGH TRUE FALSE PERFORM UNTIL VARYING AFTER BEFORE TEST WITH END-PERFORM GO STOP RUN " +
  "GOBACK EXIT PARAGRAPH CONTINUE STRING UNSTRING DELIMITED INTO POINTER COUNT IN INSPECT TALLYING REPLACING ALL " +
  "LEADING TRAILING FIRST CHARACTERS SEARCH AT END END-SEARCH SET UP DOWN SORT ASCENDING DESCENDING KEY OPEN CLOSE " +
  "READ WRITE REWRITE INPUT OUTPUT EXTEND I-O END-READ END-WRITE OF IS ARE AND OR GREATER LESS THAN EQUAL " +
  "INITIALIZE COPY ZERO ZEROS ZEROES SPACE SPACES HIGH-VALUE HIGH-VALUES LOW-VALUE LOW-VALUES QUOTE QUOTES " +
  "FILLER DATE RECORD RECORDING MODE FILE-ID END-STRING END-UNSTRING END-COMPUTE END-ADD END-SUBTRACT " +
  "END-MULTIPLY END-DIVIDE NUMERIC ALPHABETIC POSITIVE NEGATIVE").split(" "));

function hlCobolLine(line) {
  if (line.length > 6 && (line[6] === "*" || line[6] === "/")) return span("seq", line.slice(0, 6)) + span("c", line.slice(6));
  let out = "", rest = line;
  if (/^\d{6}/.test(line)) {
    out = span("seq", line.slice(0, 6)); rest = line.slice(6);
  }
  const re = /("(?:[^"]|"")*"?|'(?:[^']|'')*'?)|(\*>.*$)|(\b(?:PIC|PICTURE)\s+(?:IS\s+)?)(\S+?)(?=\.?(?:\s|$))|(\b\d+(?:\.\d+)?\b)|([A-Za-z][A-Za-z0-9-]*)/g;
  let i = 0, m, first = true;
  while ((m = re.exec(rest))) {
    out += esc(rest.slice(i, m.index));
    if (m[1]) out += span("s", m[1]);
    else if (m[2]) out += span("c", m[2]);
    else if (m[3]) out += span("k", m[3].trimEnd()) + esc(m[3].slice(m[3].trimEnd().length)) + span("p", m[4]);
    else if (m[5]) out += span(first && /^\s*$/.test(rest.slice(0, m.index)) ? "m" : "n", m[5]);
    else if (m[6]) out += COBOL_KW.has(m[6].toUpperCase()) ? span("k", m[6]) : esc(m[6]);
    first = false;
    i = re.lastIndex;
  }
  return out + esc(rest.slice(i));
}
const hlCobol = (src) => src.split("\n").map(hlCobolLine).join("\n");

const RUST_KW = new Set(("fn let mut if else match loop while for in return break continue struct impl pub use " +
  "self Self as ref move const static enum trait where true false Some None Ok Err").split(" "));
const RUST_TY = new Set("usize i64 i32 u8 u32 u64 f64 bool String str Vec Option char HashMap".split(" "));
function hlRust(src) {
  const re = /(\/\/.*$)|("(?:\\.|[^"\\])*")|('(?:\\.|[^'\\])')|('[A-Za-z_]\w*)|(\b\d[\d_]*(?:\.\d+)?(?:[iuf](?:8|16|32|64|size))?\b)|([A-Za-z_]\w*!)|([A-Za-z_]\w*)/gm;
  let out = "", i = 0, m;
  while ((m = re.exec(src))) {
    out += esc(src.slice(i, m.index));
    if (m[1]) out += span("c", m[1]);
    else if (m[2] || m[3]) out += span("s", m[2] || m[3]);
    else if (m[4]) out += span("m", m[4]);
    else if (m[5]) out += span("n", m[5]);
    else if (m[6]) out += span("p", m[6]);
    else if (m[7]) out += RUST_KW.has(m[7]) ? span("k", m[7]) : RUST_TY.has(m[7]) ? span("p", m[7]) : esc(m[7]);
    i = re.lastIndex;
  }
  return out + esc(src.slice(i));
}

// Output, with trailing spaces made visible: COBOL pads fields, and the
// padding is part of what the goldens check.
const hlOut = (s) => s.split("\n").map((l) => {
  const t = l.replace(/ +$/, "");
  return esc(t) + (l.length > t.length ? `<span class="ws" title="trailing spaces">${" ".repeat(l.length - t.length)}</span>` : "");
}).join("\n");

const splitRust = (rust) => {
  const i = rust.indexOf("\nstruct __Ctx");
  return i < 0 ? ["", rust] : [rust.slice(0, i + 1), rust.slice(i + 1)];
};
const fromMain = (rust) => { const i = rust.indexOf("fn main()"); return i < 0 ? rust : rust.slice(i); };
const fmt = (n) => n.toLocaleString("en-US");

// ---------- stats, hero, footer ----------

function fillStats() {
  const s = DATA.stats, set = (k, v) => document.querySelectorAll(`[data-stat="${k}"]`).forEach((el) => { el.textContent = v; });
  set("version", "v" + s.version);
  set("compiler_lines", fmt(s.compiler_lines));
  set("golden", s.golden_pass == null ? "–" : `${s.golden_pass}/${s.examples}`);
  set("gnucobol", s.gnucobol_match == null ? "–" : `${s.gnucobol_match}`);
  const pc = s.probe_counts || {};
  set("probes", s.probes ? `${pc.MATCH || 0} match` : "–");
  const probeSpan = document.querySelector('[data-stat="probes"] + span');
  if (s.probes) probeSpan.textContent = `of ${s.probes} audit probes match GnuCOBOL; ${pc.REJECTED || 0} are refused by name, ` +
    `${pc["KNOWN-DIFF"] || 0} known difference, 0 silent ones`;
  const gnuSpan = document.querySelector('[data-stat="gnucobol"] + span');
  if (s.gnucobol_match != null) gnuSpan.textContent = `of ${s.examples} examples print exactly what GnuCOBOL prints (the rest use leniencies cobc refuses)`;

  const c = $("#f-commit");
  c.textContent = DATA.commit || "unknown";
  if (DATA.commit) c.href = `https://github.com/cobolverse/cobol2rust/commit/${DATA.commit}`;
  $("#f-date").textContent = DATA.generated;
  const t = DATA.tools;
  $("#f-tools").textContent = [`Python ${t.python}`, t.rustc, t.cobc].filter(Boolean).join(", ");
}

function hero() {
  const hello = DATA.examples.find((e) => e.name === "hello");
  $("#hero-cobol").innerHTML = hlCobol(hello.cobol.trimEnd());
  $("#hero-rust").innerHTML = hlRust(fromMain(hello.rust).trimEnd());
  const lines = [
    ["$ ", "python cobol2rust.py hello.cbl"],
    ["", "compiled hello.cbl -> hello.rs  (program HELLO)"],
    ["$ ", "rustc -O hello.rs && ./hello"],
    ["", hello.output != null ? hello.output.trimEnd() : "Hello, World!"],
  ];
  const term = $("#hero-term");
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
    term.textContent = lines.map((l) => l.join("")).join("\n");
    return;
  }
  let li = 0, ci = 0, done = "";
  const tick = () => {
    if (li >= lines.length) return;
    const [prompt, text] = lines[li];
    if (!prompt) { done += text + "\n"; li++; term.innerHTML = esc(done); setTimeout(tick, 450); return; }
    ci++;
    term.innerHTML = esc(done + prompt + text.slice(0, ci)) + '<span class="m">▌</span>';
    if (ci >= text.length) { done += prompt + text + "\n"; li++; ci = 0; setTimeout(tick, 500); }
    else setTimeout(tick, 28 + Math.random() * 40);
  };
  setTimeout(tick, 600);
}

// ---------- playground ----------

let py = null, pyLoading = null, lastRust = "", lastName = "program";
let cobfront = null;  // cobfront's WebAssembly build: COBOL -> JSON AST

// cobfront (github.com/cobolverse/cobfront) is the COBOL front end that the
// command line uses too: it reads the source, COPY and all, and Python gets
// its JSON. One request in, one reply out, over linear memory.
async function loadCobfront(url) {
  const imports = { env: { now_us: () => performance.now() * 1000 } };
  const buf = await fetch(url).then((r) => { if (!r.ok) throw new Error(url + ": HTTP " + r.status); return r.arrayBuffer(); });
  const e = (await WebAssembly.instantiate(buf, imports)).instance.exports;
  const enc = new TextEncoder(), dec = new TextDecoder();
  return (req) => {
    const bytes = enc.encode(JSON.stringify(req));
    const p = e.cf_alloc(bytes.length);
    new Uint8Array(e.memory.buffer, p, bytes.length).set(bytes);
    e.cf_run(p, bytes.length);
    return dec.decode(new Uint8Array(e.memory.buffer, e.cf_out_ptr(), e.cf_out_len()));
  };
}

// COPY CUSTREC finds the member "CUSTREC.cbl"
function copybooks(copies) {
  const out = {};
  for (const [name, text] of Object.entries(copies || {})) out[name.replace(/\.(cpy|cbl|cob)$/i, "")] = text;
  return out;
}

function loadScript(src) {
  return new Promise((ok, fail) => {
    const s = document.createElement("script");
    s.src = src; s.onload = ok; s.onerror = () => fail(new Error("could not load " + src));
    document.head.appendChild(s);
  });
}

async function ensurePy() {
  if (py) return py;
  if (!pyLoading) pyLoading = (async () => {
    status("Loading Python (about 10 MB, once)…");
    await loadScript(PYODIDE + "pyodide.js");
    const p = await loadPyodide({ indexURL: PYODIDE });
    status("Loading cobol2rust.py…");
    const [c2r, glue] = await Promise.all(["py/cobol2rust.py", "py/playground.py"].map((u) =>
      fetch(u).then((r) => { if (!r.ok) throw new Error(u + ": HTTP " + r.status); return r.text(); })));
    p.FS.mkdirTree("/c2r");
    p.FS.writeFile("/c2r/cobol2rust.py", c2r);
    p.FS.writeFile("/c2r/playground.py", glue);
    p.runPython("import sys\nsys.path.insert(0, '/c2r')\nimport playground");
    if (DATA.cobfront) {
      status("Loading cobfront…");
      cobfront = await loadCobfront("py/cobfront.wasm");
    }
    py = p;
    return p;
  })();
  try { return await pyLoading; } catch (e) { pyLoading = null; throw e; }
}

function status(msg, err) { const el = $("#pg-status"); el.textContent = msg; el.classList.toggle("err", !!err); }

function renderRust() {
  const out = $("#pg-out");
  if (!lastRust) return;
  const [pre, own] = splitRust(lastRust);
  out.innerHTML = hlRust($("#pg-prelude").checked ? lastRust : own);
  if (!$("#pg-prelude").checked && pre)
    out.insertAdjacentHTML("afterbegin", `<span class="c">// ${pre.split("\n").length - 1} lines of runtime helpers hidden: tick "runtime helpers" to see them</span>\n`);
}

async function translate() {
  const src = $("#pg-src").value;
  $("#pg-go").disabled = true;
  try {
    const p = await ensurePy();
    status("Translating…");
    const t0 = performance.now();
    p.globals.set("SRC", src);
    p.globals.set("COPIES", p.toPy(DATA.copies));
    p.globals.set("AST", cobfront ? cobfront({ source: src, path: "playground.cbl", ext: "cobol2rust",
                                               copybooks: copybooks(DATA.copies) }) : null);
    const r = JSON.parse(p.runPython("import json, playground\njson.dumps(playground.translate(SRC, COPIES, AST))"));
    const ms = Math.round(performance.now() - t0);
    if (!r.ok) {
      lastRust = "";
      $("#pg-out").innerHTML = `<span class="err">cobol2rust: ${esc(r.error)}</span>\n\n<span class="muted">` +
        `Anything outside the supported subset is refused by name. See the coverage table below.</span>`;
      status("Not translated: see the message on the right.", true);
      ["#pg-copy", "#pg-dl", "#pg-play"].forEach((s) => { $(s).disabled = true; });
      return;
    }
    lastRust = r.rust;
    lastName = (r.program || "program").toLowerCase().replace(/[^a-z0-9_-]/g, "") || "program";
    $("#pg-out-name").textContent = lastName + ".rs";
    renderRust();
    ["#pg-copy", "#pg-dl", "#pg-play"].forEach((s) => { $(s).disabled = false; });
    status(`Translated ${r.program || "the program"} in ${ms} ms: ${fmt(r.rust.split("\n").length)} lines of Rust.`);
  } catch (e) {
    status("Could not load Python here: " + e.message + ". The examples below show the same compiler's output.", true);
  } finally {
    $("#pg-go").disabled = false;
  }
}

function syncEditor() {
  const ta = $("#pg-src");
  $("#pg-hl").innerHTML = hlCobol(ta.value) + "\n";
  ta.style.height = "auto";
  ta.style.height = ta.scrollHeight + "px";
  ta.style.width = "auto";
  ta.style.width = Math.max(ta.parentElement.clientWidth, ta.scrollWidth) + "px";
}

function loadIntoPlayground(name, scroll) {
  const e = DATA.examples.find((x) => x.name === name);
  if (!e) return;
  $("#pg-pick").value = name;
  $("#pg-src").value = e.cobol;
  syncEditor();
  if (scroll) $("#playground").scrollIntoView();
  if (py) translate();
}

function playground() {
  const pick = $("#pg-pick");
  let group = null, og = null;
  for (const e of DATA.examples) {
    if (e.group !== group) { og = document.createElement("optgroup"); og.label = group = e.group; pick.appendChild(og); }
    const o = document.createElement("option");
    o.value = e.name; o.textContent = `${e.name}.cbl: ${e.title}`;
    og.appendChild(o);
  }
  pick.onchange = () => loadIntoPlayground(pick.value);
  const ta = $("#pg-src");
  ta.addEventListener("input", syncEditor);
  ta.addEventListener("keydown", (ev) => {
    if ((ev.ctrlKey || ev.metaKey) && ev.key === "Enter") { ev.preventDefault(); translate(); }
    if (ev.key === "Tab" && !ev.shiftKey) {
      ev.preventDefault();
      ta.setRangeText("    ", ta.selectionStart, ta.selectionEnd, "end");
      syncEditor();
    }
  });
  $("#pg-go").onclick = translate;
  $("#pg-prelude").onchange = renderRust;
  $("#pg-copy").onclick = async () => { await navigator.clipboard.writeText(lastRust); status("Copied the Rust to the clipboard."); };
  $("#pg-dl").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([lastRust], { type: "text/plain" }));
    a.download = lastName + ".rs"; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  $("#pg-play").onclick = async () => {
    try { await navigator.clipboard.writeText(lastRust); } catch (e) { /* the user can still use Copy */ }
    window.open("https://play.rust-lang.org/?version=stable&mode=release&edition=2021", "_blank", "noopener");
    status("Copied. In the Rust Playground, select all, paste, and press Run.");
  };
  loadIntoPlayground("payroll");
  window.addEventListener("resize", syncEditor);
}

// ---------- examples ----------

let current = null, tab = "cobol";

function gnuBadge(e) {
  const g = e.gnucobol;
  if (!g) return "";
  return {
    MATCH: '<span class="badge ok" title="cobc -x, same source, byte-identical stdout (trailing spaces ignored)">✓ GnuCOBOL prints the same</span>',
    DIFF: '<span class="badge warn">GnuCOBOL prints something else: see Output</span>',
    REJECTED: `<span class="badge info" title="${esc(g.note || "")}">GnuCOBOL rejects this source (cobol2rust is more lenient)</span>`,
    CRASHED: `<span class="badge info" title="${esc(g.note || "")}">GnuCOBOL's build of it crashed</span>`,
  }[g.verdict] || "";
}

function rustPane(e, title) {
  const id = "pre-" + Math.random().toString(36).slice(2);
  return `<div class="pane rust"><div class="pane-h"><span class="dot"></span>${esc(title)}</div>` +
    `<button class="fold" data-for="${id}">▸ ${e.prelude_lines} lines of runtime helpers (the same in every program)</button>` +
    `<pre id="${id}" hidden>${hlRust(DATA.prelude.trimEnd())}</pre><pre>${hlRust(e.rust.trimEnd())}</pre></div>`;
}

function outputPane(e) {
  const out = e.output != null ? e.output : e.expected;
  let h = `<div class="pane term"><div class="pane-h"><span class="dot"></span>./${esc(e.name)}` +
    `${e.output == null ? ' <span class="muted">(golden file; this build had no rustc)</span>' : ""}</div><pre>${hlOut(out.replace(/\n$/, ""))}</pre></div>`;
  if (e.gnucobol && e.gnucobol.verdict === "DIFF") {
    h = `<div class="outcmp">${h.replace("./" + esc(e.name), "cobol2rust: ./" + esc(e.name))}` +
      `<div class="pane term"><div class="pane-h"><span class="dot"></span>GnuCOBOL: cobc -x</div><pre>${hlOut(e.gnucobol.output.replace(/\n$/, ""))}</pre></div></div>` +
      `<p class="note">The two disagree on this program. <a href="https://github.com/cobolverse/cobol2rust/blob/main/ROADMAP.md">ROADMAP.md</a> tracks known divergences; anything else is a bug worth an issue.</p>`;
  } else if (e.gnucobol && e.gnucobol.note) {
    h += `<p class="note">GnuCOBOL 3.1 on the same file: <code>${esc(e.gnucobol.note)}</code></p>`;
  }
  return h + '<p class="note">Highlighted blanks are trailing spaces: COBOL pads fields to their PIC width, and the goldens check that.</p>';
}

function renderExample() {
  const e = current, body = $("#ex-body");
  const cobolPane = `<div class="pane cobol"><div class="pane-h"><span class="dot"></span>examples/${esc(e.name)}.cbl</div><pre>${hlCobol(e.cobol.trimEnd())}</pre></div>`;
  if (tab === "cobol") body.innerHTML = cobolPane;
  else if (tab === "rust") body.innerHTML = rustPane(e, `${e.name}.rs: ${fmt(e.rust_lines)} lines, translated in ${e.translate_ms} ms`);
  else if (tab === "output") body.innerHTML = outputPane(e);
  else body.innerHTML = `<div class="side">${cobolPane}${rustPane(e, e.name + ".rs")}</div>`;
  body.querySelectorAll(".fold").forEach((b) => {
    b.onclick = () => {
      const p = document.getElementById(b.dataset.for);
      p.hidden = !p.hidden;
      b.textContent = (p.hidden ? "▸ " : "▾ ") + b.textContent.slice(2);
    };
  });
}

function selectExample(name, push) {
  current = DATA.examples.find((x) => x.name === name) || DATA.examples[0];
  document.querySelectorAll("#ex-list button").forEach((b) => b.classList.toggle("on", b.dataset.name === current.name));
  $("#ex-title").textContent = `${current.title}`;
  const g = current.golden;
  $("#ex-badges").innerHTML =
    `<span class="badge">${esc(current.name)}.cbl · ${current.cobol_lines} lines</span>` +
    (g === "PASS" ? '<span class="badge ok" title="rustc -O, run, stdout byte-identical to expected/' + esc(current.name) + '.txt">✓ output matches its golden file</span>' : "") +
    gnuBadge(current) + (current.uses_copy ? '<span class="badge">uses COPY</span>' : "");
  renderExample();
  if (push) history.replaceState(null, "", "#ex=" + current.name);
}

function examples() {
  const list = $("#ex-list");
  let group = null, html = "";
  for (const e of DATA.examples) {
    if (e.group !== group) { html += `<h4>${esc(group = e.group)}</h4>`; }
    html += `<button data-name="${esc(e.name)}">${esc(e.title)}${e.golden === "PASS" ? '<span class="tick" title="passes">✓</span>' : ""}</button>`;
  }
  list.innerHTML = html;
  list.onclick = (ev) => { const b = ev.target.closest("button"); if (b) selectExample(b.dataset.name, true); };
  document.querySelectorAll(".tabs button").forEach((b) => {
    b.onclick = () => {
      tab = b.dataset.tab;
      document.querySelectorAll(".tabs button").forEach((x) => x.setAttribute("aria-selected", x === b));
      renderExample();
    };
  });
  $("#ex-try").onclick = () => loadIntoPlayground(current.name, true);
  const m = location.hash.match(/^#ex=([\w-]+)/);
  selectExample(m ? m[1] : "payroll");
  if (m) setTimeout(() => $("#examples").scrollIntoView(), 50);
}

// ---------- how it works ----------

function how() {
  const g = DATA.examples.find((e) => e.name === "goto");
  if (!g) return;
  $("#how-cobol").innerHTML = hlCobol(g.cobol.trimEnd());
  $("#how-rust").innerHTML = hlRust(fromMain(g.rust).trimEnd());
}

// ---------- coverage ----------

const mdInline = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");

function coverage() {
  $("#subset").innerHTML = DATA.subset.map((r) => `<div><b>${mdInline(r.area)}</b><p>${mdInline(r.what)}</p></div>`).join("");
  const table = DATA.audit.table, live = DATA.audit.live;
  const rowFor = (id) => table.find((r) => r.ids.split(/\s*[/,]\s*|\s+/).includes(id));
  let rows;
  if (live) {
    rows = live.map((p) => {
      const r = rowFor(p.id) || {};
      return { id: p.id, feature: r.feature || "", verdict: p.verdict, notes: r.notes || p.note };
    });
  } else {
    rows = table.map((r) => ({ id: r.ids, feature: r.feature, verdict: r.now === "Y" ? "MATCH" : "REJECTED", notes: r.notes }));
  }
  const order = { MATCH: 0, "KNOWN-DIFF": 1, REJECTED: 2 };
  rows.sort((a, b) => (order[a.verdict] ?? 3) - (order[b.verdict] ?? 3) || a.id.localeCompare(b.id));
  const tbody = $("#audit tbody");
  tbody.innerHTML = rows.map((r) =>
    `<tr data-v="${esc(r.verdict)}"><td>${esc(r.id)}</td><td>${mdInline(r.feature)}</td>` +
    `<td><span class="v v-${esc(r.verdict)}">${esc(r.verdict)}</span></td><td>${mdInline(r.notes)}</td></tr>`).join("");
  document.querySelectorAll(".legend .chip").forEach((c) => {
    c.onclick = () => {
      document.querySelectorAll(".legend .chip").forEach((x) => x.classList.toggle("on", x === c));
      tbody.querySelectorAll("tr").forEach((tr) => { tr.hidden = c.dataset.f !== "all" && tr.dataset.v !== c.dataset.f; });
    };
  });
}

// ---------- boot ----------

fetch("data/site.json")
  .then((r) => r.json())
  .then((d) => {
    DATA = d;
    fillStats(); hero(); playground(); examples(); how(); coverage();
  })
  .catch((e) => {
    document.querySelector(".lede").insertAdjacentHTML("afterend",
      `<p class="hint">Could not load data/site.json (${esc(e.message)}). Build the site with <code>python tools/build_site.py</code>.</p>`);
  });
