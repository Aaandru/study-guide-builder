#!/usr/bin/env python3
"""Helper for the study-guide workspace. Standard library only (Python 3.10+).

Usage:
  python _system/tools/guide.py status     "Courses/<Course>"
  python _system/tools/guide.py next       "Courses/<Course>"
  python _system/tools/guide.py set-status "Courses/<Course>" C03 in_progress
  python _system/tools/guide.py finish     "Courses/<Course>" C03
  python _system/tools/guide.py validate   "Courses/<Course>" [--unit C03]
  python _system/tools/guide.py pages      "Courses/<Course>" [--unit C03]
  python _system/tools/guide.py cheatsheet "Courses/<Course>"
  python _system/tools/guide.py assemble   "Courses/<Course>"
  python _system/tools/guide.py pdf        "Courses/<Course>"
  python _system/tools/guide.py app        "Courses/<Course>"
  python _system/tools/guide.py export     "Courses/<Course>"
  python _system/tools/guide.py merge      "Courses/<Course>"
  python _system/tools/guide.py extract    "Courses/<Course>"
  python _system/tools/guide.py add-video  "Courses/<Course>" <link> [title]
  python _system/tools/guide.py digest     "Courses/<Course>" C01 S01 | all
  python _system/tools/guide.py coverage   "Courses/<Course>" [C03]
  python _system/tools/guide.py judge      "Courses/<Course>" C03
  python _system/tools/guide.py usage      "Courses/<Course>"
  python _system/tools/guide.py sync-agents
  python _system/tools/guide.py commit     "Courses/<Course>" C03 done
  python _system/tools/guide.py weak       "Courses/<Course>" [progress file]
  python _system/tools/guide.py review-pdf "Courses/<Course>"
  python _system/tools/guide.py hub
  python _system/tools/guide.py open       ["Courses/<Course>"]
  python _system/tools/guide.py desktop-build
  python _system/tools/guide.py schedule
  python _system/tools/guide.py serve      [Courses/<Course>] [port] [--open] [--app]

status      progress table from _guide/plan.json and the next pending item
next        compact JSON manifest for the next pending item, or for the ID you name (avoids reading plan.json)
set-status  updates one item's status in plan.json (pending | in_progress | done)
finish      scoped validate + coverage + pages + mark done + commit in one call
validate    checks plan.json, formulas.json, analogies/, question_bank.json and formula IDs in the units
pages       estimated pages per item against its budget, and the total against the course's page limit, if it has one
cheatsheet  writes _guide/cheatsheet.md from _guide/formulas.json
assemble    joins all finished items, in plan order, into "_guide/<Course> - Study Guide.md" and adds each
            chapter's formulas in simple words (analogies/<ID>.json, PDF only)
pdf         assembles, then prints "_guide/<Course> - Study Guide.pdf" with Edge or Chrome
            (headless) and reports the real page count
app         builds the offline practice app in _guide/app/ and its desktop launcher "<Course> - Practice App"
export      validate + cheatsheet + pdf + app (+ usage estimate)
merge       joins _guide/formulas/*.json and _guide/bank/*.json into formulas.json and
            question_bank.json, and writes formula-index.md (validate/export do this too)
extract     converts every source PDF to cleaned, page-numbered text in _guide/_text/ (drops running
            headers/footers, folds slide build-ups) and suggests a page budget (needs: pip install pypdf)
            Recordings and the links in videos.txt become text with times plus pictures of the slides (video.py)
add-video   puts a video link in the course's videos.txt; extract then reads it
digest      compact summary of finished units (takeaways, formulas, solved answers, app questions used):
            what tests and the exam model are written from
coverage    source pages with content that a chapter never cites (check only those for gaps)
judge       blind check of a chapter's mcq and numeric drills by a second model, then compares
            its answers with the key (run twice: write the sheet, then compare)
usage       estimated tokens read and written per finished item, written to _guide/usage.md
sync-agents regenerates CLAUDE.md, .claude/ and .codex/agents/ from .agents/ and _system/agent-team.json (no course needed)
commit      git save point for one course's guide: guide.py commit "Courses/X" C03 done  (undo: git --git-dir=Courses/.savepoints revert HEAD)
weak        reads the app's exported progress and writes _guide/review/weak-points.md
review-pdf  prints the newest review/R<n>.md as "<Course> - Review R<n>.pdf"
hub         builds the Study Hub: one desktop app for every course (no course needed)
schedule    builds planner/study-plan.md and .ics from planner/exams.json (no course needed)
serve       runs a local HTTP server (127.0.0.1); add --app to open a standalone desktop window

Exit code 1 when validate finds errors or the PDF is over the course's own page_limit (plan.json; none by default).
"""
import argparse
import ast
import base64
import datetime
import hashlib
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arith
import video

try:  # accented letters on Windows consoles
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

def page_limit(plan) -> float:
    """A guide may be as long as its explanations need. "page_limit" in plan.json sets a limit for one course."""
    return float((plan or {}).get("page_limit") or 0) or float("inf")


ITEM_ID = re.compile(r"^(C\d{2}|S\d{2}|T\d+|CHEATSHEET|EXAM)$")
FORMULA_ID = re.compile(r"^F-[CS]\d{2}-\d{2}$")
FORMULA_REF = re.compile(r"\bF-[CS]\d{2}-\d{2}\b")
QUESTION_ID = re.compile(r"^Q-[CS]\d{2}-(F|D|M|R)\d{2}$")
QUESTION_LETTER = {"feynman": "F", "formula_drill": "D", "mcq": "M", "recall": "R"}
KINDS = {"course", "seminar", "test", "cheatsheet", "exam"}
STATUSES = {"pending", "in_progress", "done"}
DRILL_TYPES = {"state", "variables", "when_to_use", "intuition", "derive", "apply"}
MEMORY_AIDS = ("intuition", "mnemonic", "derivation", "chunks", "example")
SYSTEM_DIR = Path(__file__).resolve().parents[1]          # <workspace>/_system


# ---------- loading ----------

def guide_dir(course_dir: Path) -> Path:
    return course_dir / "_guide"


def load_json(path: Path):
    if not path.exists():
        return None
    with path.open(encoding="utf-8-sig") as f:      # -sig: Windows editors may add a byte order mark
        return json.load(f)


def write_whole(path: Path, text: str) -> None:
    """Write a file in one step, so another agent or window never reads it half written."""
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    for wait in (0.1, 0.3, 1, None):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:     # Windows: another program has the file open for a moment
            if wait is None:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(wait)


def file_title(course: str) -> str:
    """The course title as it can stand in a file name: "A/B testing" becomes "A-B testing"."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", str(course)).strip(" .") or "Course"


def load_plan(course_dir: Path):
    path = guide_dir(course_dir) / "plan.json"
    if not path.exists():
        sys.exit(f"No plan found at {path}. Run /study-plan first.")
    try:
        return load_json(path)
    except json.JSONDecodeError as e:
        sys.exit(f"plan.json is not valid JSON: {e}")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig") if path.exists() else ""


# ---------- page estimate ----------

CHAPTER_OVERHEAD = 0.45   # each item starts on a new page, so its last page is on average half empty
COVER_PAGES = 1


def estimate_pages(md: str, words_per_page: float) -> float:
    """Print estimate for one item. The weights come from comparing 117 chapters, tests and formula sheets
    with the pages they took in the exported PDFs (typical error: a third of a page)."""
    if not md.strip():
        return 0.0

    def words(text):
        text = re.sub(r"\$[^$\n]+\$", " x ", re.sub(r"\$\$.+?\$\$", " ", text, flags=re.S))
        return len(re.sub(r"[#>|*_`\[\]()!-]", " ", text).split())
    lines = md.splitlines()
    table = [ln for ln in lines if re.match(r"\s*>?\s*\|.*\|\s*$", ln)]
    table = [ln for ln in table if not re.fullmatch(r"[\s>|:\-]+", ln)]
    in_table = set(table)
    table_words = words("\n".join(table))
    prose_words = words("\n".join(ln for ln in lines if ln not in in_table))
    if table_words > 4 * prose_words:       # a generated formula sheet: small print, one line or two per formula
        weighted = 19.5 * len(table) + 0.62 * table_words
    else:
        weighted = (0.65 * prose_words + 1.4 * table_words
                    + 20 * len(re.findall(r"\$\$.+?\$\$", md, flags=re.S))
                    + 20 * len(re.findall(r"^#{1,6}\s", md, flags=re.M))
                    + 40 * len(re.findall(r"^>\s*\[!", md, flags=re.M)))
    return weighted / words_per_page + CHAPTER_OVERHEAD


def over_budget(it, pages: float) -> bool:
    """More than 15% over the item's budget (and by at least half a page, the precision of the estimate)."""
    budget = float(it.get("pages", 0) or 0)
    return bool(budget) and it.get("kind") != "cheatsheet" and pages > max(1.15 * budget, budget + 0.5)


def item_pages(gdir: Path, it, wpp) -> float:
    """Estimated pages of one plan item. A test also counts the formula sheet printed before it, a chapter its
    formulas in simple words."""
    text = read_text(gdir / it.get("output", ""))
    if it.get("kind") in ("course", "seminar") and text.strip() and (gdir / "analogies" / f"{it.get('id')}.json").exists():
        analogies, _ = load_analogies(gdir.parent)
        text += "\n" + analogies_md({}, it.get("id"), (load_json(gdir / "formulas.json") or {}).get("formulas", []), analogies)
    pages = estimate_pages(text, wpp)
    if it.get("kind") == "test":
        sheet = gdir / "tests" / f"{it.get('id')}-formulas.md"
        if sheet.exists():
            pages += estimate_pages(read_text(sheet), wpp)
    return pages


# ---------- per-chapter data files ----------
# Gemini writes app data per chapter (small files it can read and edit in one go):
#   _guide/formulas/<UNIT>.json  {"unit": "C03", "formulas": [...]}
#   _guide/bank/<UNIT>.json      {"unit": "C03", "items": [...]}
# guide.py merges them into formulas.json / question_bank.json (generated: never edit those)
# and writes formula-index.md, a compact list Gemini reads instead of the full registry.

GENERATED_NOTE = "Generated by guide.py from the per-chapter files in {dir}/. Do not edit this file; edit those."


def merge_parts(course_dir: Path):
    """Merge per-chapter files. Returns (errors, warnings). No-op when there are no part folders."""
    gdir = guide_dir(course_dir)
    plan = load_plan(course_dir)
    order = {it["id"]: n for n, it in enumerate(plan.get("items", []))}
    errors, warnings = [], []

    broken = set()      # chapters whose file cannot be read: their last good version stays in the merged file

    def parts(folder, key):
        files = sorted(folder.glob("*.json"), key=lambda f: (order.get(f.stem, 999), f.stem))
        out = []
        for f in files:
            try:
                d = load_json(f)
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                errors.append(f"{folder.name}/{f.name} is not valid JSON: {e}")
                broken.add(f.stem)
                continue
            if not isinstance(d, dict) or not isinstance(d.get(key, []), list) or not all(isinstance(x, dict) for x in d.get(key, [])):
                errors.append(f'{folder.name}/{f.name} must be {{"unit": "{f.stem}", "{key}": [ {{...}}, ... ]}}')
                broken.add(f.stem)
                continue
            out.append((f, d))
        return out

    def merged(path):
        try:
            d = load_json(path)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}
        return d if isinstance(d, dict) else {}

    fdir, bdir = gdir / "formulas", gdir / "bank"
    if fdir.is_dir():
        f_files = parts(fdir, "formulas")
        f_path = gdir / "formulas.json"
        skip_f = False
        if f_files and f_path.exists():
            existing = merged(f_path)
            if not existing.get("_generated"):
                part_units = {d.get("unit") or f.stem for f, d in f_files}
                extra_units = sorted({x.get("unit") for x in existing.get("formulas", []) if x.get("unit") and x.get("unit") not in part_units})
                if extra_units:
                    errors.append("formulas/ exists alongside a non-generated formulas.json containing other units ("
                                  + ", ".join(extra_units) + "); split existing units into formulas/<ID>.json first to avoid losing them")
                    skip_f = True
        if not skip_f:
            formulas = [x for x in merged(f_path).get("formulas", []) if x.get("unit") in broken]
            for f, d in f_files:
                unit = d.get("unit") or f.stem
                if unit != f.stem:
                    warnings.append(f"formulas/{f.name}: 'unit' is {unit}, expected {f.stem}")
                for x in d.get("formulas", []):
                    x = dict(x)
                    x.setdefault("unit", unit)
                    m = re.match(r"^F-([CS]\d{2})-", str(x.get("id", "")))
                    if m and m.group(1) != f.stem:
                        warnings.append(f"formulas/{f.name}: {x.get('id')} belongs in formulas/{m.group(1)}.json")
                    formulas.append(x)
            write_whole(f_path, json.dumps(
                {"course": plan.get("course"), "_generated": GENERATED_NOTE.format(dir="formulas"), "formulas": formulas},
                ensure_ascii=False, indent=1))
    if bdir.is_dir():
        b_files = parts(bdir, "items")
        b_path = gdir / "question_bank.json"
        skip_b = False
        if b_files and b_path.exists():
            existing = merged(b_path)
            if not existing.get("_generated"):
                part_units = {d.get("unit") or f.stem for f, d in b_files}
                extra_units = sorted({q.get("unit") for q in existing.get("items", []) if q.get("unit") and q.get("unit") not in part_units})
                if extra_units:
                    errors.append("bank/ exists alongside a non-generated question_bank.json containing other units ("
                                  + ", ".join(extra_units) + "); split existing units into bank/<ID>.json first to avoid losing them")
                    skip_b = True
        if not skip_b:
            items = [q for q in merged(b_path).get("items", []) if q.get("unit") in broken]
            for f, d in b_files:
                unit = d.get("unit") or f.stem
                for q in d.get("items", []):
                    q = dict(q)
                    q.setdefault("unit", unit)
                    if q["unit"] != f.stem:
                        warnings.append(f"bank/{f.name}: item {q.get('id')} has unit {q['unit']}, expected {f.stem}")
                    items.append(q)
            write_whole(b_path, json.dumps(
                {"course": plan.get("course"), "version": 1, "_generated": GENERATED_NOTE.format(dir="bank"), "items": items},
                ensure_ascii=False, indent=1))
    write_formula_index(course_dir)
    return errors, warnings


def write_formula_index(course_dir: Path) -> None:
    gdir = guide_dir(course_dir)
    fdata = load_json(gdir / "formulas.json") if (gdir / "formulas.json").exists() else None
    if not fdata:
        return
    lines = ["# Formula index (generated)", "",
             "Read this instead of formulas.json. Reuse an ID by writing it in the text. To change a formula,",
             "edit formulas/<its unit>.json. Format: ID | name | LaTeX | unit", ""]
    for f in fdata.get("formulas", []):
        latex = f.get("latex", "")
        if len(latex) > 90:
            latex = latex[:87] + "..."
        lines.append(f"{f.get('id')} | {f.get('name', '')} | {latex} | {f.get('unit', '')}")
    write_whole(gdir / "formula-index.md", "\n".join(lines) + "\n")


# ---------- formulas shown in place of their codes ----------
# Chapters and questions name a formula by its ID (F-C04-01), so that it can be checked. A reader learns nothing
# from a code, so the PDF and the app print the formula itself: a coloured box after a "Method" line, the formula
# in the sentence elsewhere, and only its name where the student should recall it.

TINTS = ("#1d4ed8", "#c2410c", "#7e22ce", "#0f766e", "#be185d", "#4d7c0f", "#a16207", "#0369a1")   # app.css repeats them for the dark theme
REF_LIST = re.compile(r"F-[CS]\d{2}-\d{2}(?:(?:\s*(?:,|;|/|&|\+|and|și|to|până la|[-–—])\s*)(?:F-[CS]\d{2}-\d{2}|\d{2}(?![\d.,%]*\d|%)))*")
RECALL_HEAD = re.compile(r"drill|self-check|autoevaluare|feynman|before you read|întrebări|variant|to try|propuse|part [a-z]\b|paper|checkpoint|questions?\b|exam model", re.I)
ANSWER_HEAD = re.compile(r"answer|solution|solved|marking|rezolv|răspuns|barem|soluți", re.I)
BOX_LINE = re.compile(r"^\s*(?:[-*]\s+)?\*\*(?:Method|Metod[aă]|Formulas? used|Formule folosite|Uses?)\b|^\s*(?:Formulas? used|Formule folosite)\b", re.I)
EXERCISE_START = re.compile(r"^\s*(?:[-*]\s+)?\*\*(?:E|V|Ex|Exercise|Exerci[tț]iul|Problem|Problema|Example|Exemplul|Q|[A-D])\.?\s?\d+", re.I)


def _tex_tokens(latex: str) -> list:
    """LaTeX cut into commands, whole \\text{...} groups and single characters."""
    return re.findall(r"\\(?:text|mathrm|mathbf|textbf|operatorname|htmlClass)\s*\{[^{}]*\}|\\begin\{[^}]*\}(?:\{[^}]*\})?|\\end\{[^}]*\}"
                      r"|\\[A-Za-z]+|\\.|\s+|.", latex, flags=re.S)


def _symbols(variables) -> list:
    """[(tokens, colour)] of the letters a formula explains, longest first."""
    out = []
    for n, v in enumerate(variables or []):
        sym, depth, cur, parts = str(v.get("symbol", "")), 0, "", []
        for ch in sym:
            depth += (ch in "{([") - (ch in "})]")
            if ch in ",;" and depth <= 0:
                parts.append(cur)
                cur = ""
            else:
                cur += ch
        for p in parts + [cur]:
            toks = [t for t in _tex_tokens(p.strip().rstrip("\\").strip()) if not t.isspace()]
            if toks and not re.fullmatch(r"[\d.,%\s()=+-]*", "".join(toks)):
                out.append((toks, TINTS[n % len(TINTS)]))
    return sorted(out, key=lambda x: -len(x[0]))


def tint_latex(latex: str, variables) -> str:
    """The formula with each letter in its own colour, the one its explanation has below the formula."""
    toks, syms, out, i = _tex_tokens(str(latex or "")), _symbols(variables), [], 0
    known = {"".join(s) for s, _ in syms}
    word = [None] * len(toks)          # "NPV" is one name, not N times P times V, unless its letters are explained one by one
    for m in re.finditer(r"[A-Za-z]{3,}", "".join(t if len(t) == 1 else " " for t in toks)):
        if m.group() not in known and not all(c in known for c in m.group()):
            for k in range(*m.span()):
                word[k] = m.span()
    sub = 0                             # depth of the subscript we are in: "k_E" is one name, its E is not equity
    while i < len(toks):
        t = toks[i]
        if sub:
            sub += (t == "{") - (t == "}")
            out.append(t)
            i += 1
            continue
        hit = None
        prev = next((x for x in reversed(toks[:i]) if not x.isspace()), "")
        if prev != "_" and word[i] is None:
            for s, colour in syms:
                j, k = i, 0
                while j < len(toks) and k < len(s):
                    if toks[j].isspace() and k:
                        j += 1
                    elif toks[j] == s[k]:
                        j, k = j + 1, k + 1
                    else:
                        break
                if k == len(s):
                    piece = "".join(toks[i:j])
                    if piece.count("{") == piece.count("}"):
                        hit = (piece, j, colour)
                        break
        if hit:
            out.append("{\\textcolor{%s}{%s}}" % (hit[2], hit[0]))
            i = hit[1]
            continue
        if t == "_":
            nxt = next((n for n in range(i + 1, len(toks)) if not toks[n].isspace()), None)
            if nxt is not None and toks[nxt] == "{":
                out += toks[i:nxt + 1]
                sub, i = 1, nxt + 1
                continue
            if nxt is not None:
                out += toks[i:nxt + 1]
                i = nxt + 1
                continue
        out.append(t)
        i += 1
    return "".join(out)


def formula_view(f) -> dict:
    """What the PDF and the app need to draw one formula in colour."""
    vs = f.get("variables") or []
    return {"latex": tint_latex(f.get("latex", ""), vs),
            "variables": [dict(v, show="\\textcolor{%s}{%s}" % (TINTS[n % len(TINTS)], v.get("symbol", ""))) for n, v in enumerate(vs)]}


def formula_name(f) -> str:
    return re.sub(r"\s+", " ", str(f.get("name") or f.get("id"))).strip().replace("*", "\\*")


def formula_box(formulas, word: str, quote: str = "", legend: bool = True) -> str:
    """A coloured reminder: name, formula, and what each letter means."""
    lines = []
    for n, f in enumerate(formulas):
        view = formula_view(f)
        lines += [f"> [!formula] {word if not n else ''}{' · ' if not n else ''}{formula_name(f)}" if not n else f"> **{formula_name(f)}**", ">",
                  f"> $${view['latex']}$$", ">"]
        if legend:
            lines += [f"> - ${v['show']}$: {re.sub(chr(92) + 's+', ' ', str(v.get('meaning', '')))}"
                      + (f" ({v['unit']})" if v.get("unit") and str(v["unit"]) not in ("-", "—") else "") for v in view["variables"]] + [">"]
    while lines and lines[-1] == ">":
        lines.pop()
    return "\n".join(quote + ln for ln in lines)


def _ids_in(ref: str) -> list:
    """The IDs of "F-C04-01 to F-C04-03, 05"."""
    out = []
    for m in re.finditer(r"(?:(to|până la|[-–—])\s*)?(?:F-([CS]\d{2})-)?(\d{2})(?!\d)", ref):
        unit = m.group(2) or (out[-1][2:5] if out else "")
        fid = f"F-{unit}-{m.group(3)}"
        if m.group(1) and out and out[-1][2:5] == unit:
            out += [f"F-{unit}-{n:02d}" for n in range(int(out[-1][-2:]) + 1, int(m.group(3)))]
        if fid not in out:
            out.append(fid)
    return out


def _plain_tex(s: str) -> str:
    return re.sub(r"\\(?:left|right|,|;|:|!|quad|qquad|displaystyle|cdot|times)|\\?[dt]?frac|[\s{}$()\[\]*·×]", "", s)


def show_formulas(md: str, by_id: dict, ro: bool = False, names_only: bool = False, boxes: bool = True) -> str:
    """Replaces every formula ID by the formula. by_id: {id: formula}."""
    if not FORMULA_REF.search(md or ""):
        return md
    word = "Formula"
    md = re.sub(r"`([^`\n]*F-[CS]\d{2}-\d{2}[^`\n]*)`", lambda m: m.group(1) if not REF_LIST.sub("", m.group(1)).strip(" ,;/&+().") else m.group(0), md)
    md = re.sub(r"\*\*(\(?)(" + REF_LIST.pattern + r")(\)?)\*\*", r"\1\2\3", md)
    out, shown, recall, code = [], set(), names_only, False
    fence_math = False
    for line in md.split("\n"):
        if line.lstrip("> ").startswith("```"):
            code = not code
        head = re.match(r"^#{1,6}\s+(.*)", line)
        if head:
            shown = set()
            if ANSWER_HEAD.search(head.group(1)):
                recall = names_only
            elif re.match(r"^#{1,3}\s", line):
                recall = names_only or bool(RECALL_HEAD.search(head.group(1)))
        elif EXERCISE_START.match(line):
            shown = set()
        single = line.count("$$") % 2 == 1
        in_math, fence_math = fence_math, fence_math != single
        if code or not FORMULA_REF.search(line):
            out.append(line)
            continue
        quoted, table = line.lstrip().startswith(">"), bool(re.match(r"^[\s>]*\|", line))
        hide = (recall and not quoted) or bool(head)
        box_line = boxes and not hide and not quoted and not table and bool(BOX_LINE.match(line))
        here, boxed = _plain_tex(line), []

        def swap(m, line=line, maths=in_math):
            before, after = line[:m.start()], line[m.end():]
            known = [by_id[i] for i in _ids_in(m.group()) if i in by_id]
            if not known:
                return m.group()
            if maths or re.sub(r"\\\$|\$\$", "", before).count("$") % 2 or before.count("$$") % 2:      # inside a formula: only the name fits
                return " / ".join(re.sub(r"[$\\*]", "", formula_name(f)) for f in known)
            alone = before.rstrip().endswith("(") and after.lstrip().startswith(")")
            bits = []
            for f in known:
                name = formula_name(f)
                if table:
                    name = _prose_table_safe(name)
                body = _plain_tex(str(f.get("latex", "")))
                written = body[:14] in here or body.split("=")[-1][:18] in here
                if hide or written or f["id"] in shown:
                    bits.append((name, ""))
                elif box_line or (boxes and not quoted and not table and len(str(f.get("latex", ""))) > 75):
                    boxed.append(f)
                    bits.append((name, ""))
                else:
                    tex_ = tint_latex(f.get("latex", ""), f.get("variables"))
                    bits.append((name, f"${_tex_table_safe(tex_) if table else re.sub(chr(92) + 's+', ' ', tex_)}$"))
                shown.add(f["id"])
            if hide:
                for f in known:
                    shown.discard(f["id"])
            if alone and len(bits) == 1 and bits[0][1]:
                return f"{bits[0][0]}: {bits[0][1]}"
            return "; ".join(f"*{n}*" + (f": {t}" if t else "") for n, t in bits)
        out.append(REF_LIST.sub(swap, line))
        if boxed:
            out += ["", formula_box(boxed, word, legend=len(boxed) <= 4), ""]
    return "\n".join(out)


# ---------- formulas in simple words (PDF only) ----------
# _guide/analogies/<UNIT>.json  {"unit": "C03", "analogies": [{"id", "breakdown", "analogy"}]}
# assemble prints them in the chapter that introduces the formula. They are never merged into
# formulas.json, so the practice app does not show them.

ANALOGY_WORDS = 45      # longest breakdown or analogy, in words


def load_analogies(course_dir: Path):
    """Returns ({formula id: {"breakdown", "analogy"}}, errors)."""
    out, errors = {}, []
    for f in sorted((guide_dir(course_dir) / "analogies").glob("*.json")):
        try:
            d = load_json(f)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            errors.append(f"analogies/{f.name} is not valid JSON: {e}")
            continue
        entries = d.get("analogies") if isinstance(d, dict) else None
        if not isinstance(entries, list) or not all(isinstance(x, dict) for x in entries):
            errors.append(f'analogies/{f.name} must be {{"unit": "{f.stem}", "analogies": [ {{...}}, ... ]}}')
            continue
        for x in entries:
            fid = str(x.get("id", "?"))
            texts = {k: x.get(k) for k in ("breakdown", "analogy")}
            if any(not isinstance(t, str) or not t.strip() for t in texts.values()):
                errors.append(f"analogies/{f.name} {fid}: needs 'breakdown' and 'analogy' (texts)")
            elif fid in out:
                errors.append(f"analogies/{f.name}: duplicate id {fid}")
            else:
                out[fid] = {k: re.sub(r"\s+", " ", t).strip() for k, t in texts.items()}
    return out, errors


def analogies_md(plan, unit: str, formulas, analogies) -> str:
    """The "In simple words" section of one chapter: the formulas it introduces, in registry order."""
    lbl = formula_labels(plan)
    parts = [formula_box([f], "Formula") + f"\n>\n> **{lbl['words']}:** {analogies[f['id']]['breakdown']}\n>\n"
             f"> **{lbl['picture']}:** {analogies[f['id']]['analogy']}"
             for f in formulas if f.get("unit") == unit and f.get("id") in analogies]
    return "\n\n".join([f"## {lbl['simple']}"] + parts) + "\n" if parts else ""


def add_after_formulas(md: str, section: str) -> str:
    """Puts a section after the chapter's formula table, else after its quick recap, else at the end."""
    if not section:
        return md
    heads = [m for m in re.finditer(r"^##\s+(.*)$", md, re.M)]
    drills = re.compile(r"drill|exerci", re.I)
    at = next((n for n, m in enumerate(heads) if re.search(r"formul", m.group(1), re.I) and not drills.search(m.group(1))), None)
    if at is None:
        at = next((n for n, m in enumerate(heads) if re.search(r"recap", m.group(1), re.I)), None)
    end = heads[at + 1].start() if at is not None and at + 1 < len(heads) else len(md)
    return md[:end].rstrip() + "\n\n" + section + "\n" + md[end:]


def cmd_usage_quiet(course_dir: Path) -> None:
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        cmd_usage(course_dir)


def cmd_merge(course_dir: Path) -> int:
    errors, warnings = merge_parts(course_dir)
    for w in warnings:
        print("WARNING " + w)
    for e in errors:
        print("ERROR   " + e)
    gdir = guide_dir(course_dir)
    print(f"Merged. Index: {gdir / 'formula-index.md'}")
    return 1 if errors else 0


# ---------- source text cache ----------

SOURCE_SKIP = {"_guide"}
TOKENS_PER_PDF_PAGE = 2500      # typical cost when a model reads a PDF page directly (text + image)


def est_tokens(chars: int) -> int:
    return int(chars / 3.5)     # a little above the English 4 chars/token, for other languages


def load_pdf_reader():
    """pypdf, else PyPDF2 (same API), else the pdftotext command line tool, else None."""
    try:
        from pypdf import PdfReader
        return PdfReader
    except ImportError:
        pass
    try:
        from PyPDF2 import PdfReader
        return PdfReader
    except ImportError:
        pass
    if shutil.which("pdftotext"):
        class _Page:
            def __init__(self, path, n):
                self.path, self.n = path, n
            def extract_text(self):
                r = subprocess.run(["pdftotext", "-layout", "-f", str(self.n), "-l", str(self.n), self.path, "-"],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                return r.stdout.decode("utf-8", errors="replace")

        class _Reader:
            def __init__(self, path):
                info = subprocess.run(["pdfinfo", path], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode(errors="replace")
                m = re.search(r"Pages:\s+(\d+)", info)
                self.pages = [_Page(path, n) for n in range(1, int(m.group(1)) + 1)] if m else []
        return _Reader if shutil.which("pdfinfo") else None
    return None


def page_is_weak(txt: str) -> bool:
    """Too little text (image-only slide or scan), or text full of broken glyphs (garbled math)."""
    if len(txt.strip()) < 30:      # judged after headers/footers are removed
        return True
    odd = sum(1 for c in txt if c == "\ufffd" or "\ue000" <= c <= "\uf8ff" or (ord(c) < 32 and c not in "\n\t\r"))
    return odd / max(1, len(txt)) > 0.01


def render_pages(pdf: Path, pages, img_dir: Path, stem: str) -> dict:
    """Save the given pages as PNG images. Tries PyMuPDF, then pdftoppm (Poppler), then the page's
    embedded images via pypdf. Returns {page: file name}."""
    if not pages:
        return {}
    img_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    try:
        import fitz  # PyMuPDF: pip install pymupdf
        doc = fitz.open(str(pdf))
        for n in pages:
            name = f"{stem} - p{n}.png"
            doc[n - 1].get_pixmap(dpi=110).save(str(img_dir / name))
            out[n] = name
        return out
    except Exception:
        pass
    if shutil.which("pdftoppm"):
        for n in pages:
            base = img_dir / f"{stem} - p{n}"
            png = Path(str(base) + ".png")      # pdftoppm appends .png itself
            subprocess.run(["pdftoppm", "-r", "110", "-png", "-singlefile", "-f", str(n), "-l", str(n), str(pdf), str(base)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if png.exists():
                out[n] = png.name
        if out:
            return out
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(pdf))
        for n in pages:
            imgs = list(reader.pages[n - 1].images)
            if imgs:
                big = max(imgs, key=lambda im: len(im.data))
                ext = Path(big.name).suffix or ".png"
                name = f"{stem} - p{n}{ext}"
                (img_dir / name).write_bytes(big.data)
                out[n] = name
    except Exception:
        pass
    return out


CLEAN_VERSION = 3   # bump when the cleaning below changes: forces a fresh extract


def _norm_line(line: str) -> str:
    """Key for spotting repeated lines. Digits are ignored only in short lines (page and slide
    numbers in footers), so content lines that differ only in their numbers are never merged."""
    t = re.sub(r"\s+", " ", line).strip().lower()
    if re.search(r"[=%+×*]", t):     # "4712 = 442" is content, not a page number
        return t
    return re.sub(r"\d+", "#", t) if len(t) <= 60 else t


def clean_pages(pages):
    """Shrink the text cache without losing content:
    - squeeze runs of spaces and blank lines;
    - drop running headers/footers (the same line on at least half the pages; digits ignored
      in lines of 60 characters or less);
    - fold slide build-ups: when every line of page n reappears on page n+1, page n becomes
      a pointer "= p. m" to the last page of the build.
    Returns pages as [(n, text)]. fold_builds() then finds the build-ups."""
    out = []
    for n, txt in pages:
        lines = [re.sub(r"[ \t]{2,}", "  ", ln).rstrip() for ln in txt.splitlines()]
        out.append((n, [ln for ln in lines]))
    total = len(out)
    if total >= 4:
        count = {}
        for n, lines in out:
            for key in {_norm_line(ln) for ln in lines if ln.strip()}:
                count[key] = count.get(key, 0) + 1
        cut = max(3, total // 2)
        boiler = {k for k, c in count.items() if c >= cut and len(k) <= 120}
        out = [(n, [ln for ln in lines if _norm_line(ln) not in boiler]) for n, lines in out]
    cleaned = []
    for n, lines in out:
        txt = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
        cleaned.append((n, txt))
    return cleaned


def fold_builds(cleaned, weak) -> dict:
    """{n: m} for slides whose every line reappears on the next page (animation build-ups)."""
    weak = set(weak)
    builds = {}
    for i in range(len(cleaned) - 1):
        n, a = cleaned[i]
        m, b = cleaned[i + 1]
        if n in weak or m in weak or not a.strip():
            continue
        la = {_norm_line(x) for x in a.splitlines() if x.strip()}
        lb = {_norm_line(x) for x in b.splitlines() if x.strip()}
        if la and la <= lb:
            builds[n] = m
    for n in sorted(builds, reverse=True):      # point to the last page of a chain
        while builds[n] in builds:
            builds[n] = builds[builds[n]]
    return builds


def suggest_budget(index: dict) -> str:
    """Page budget scaled to the material: about 1 guide page per 700 source tokens of
    lectures and seminars, plus cheatsheet, tests and exam. There is no page limit: every step is explained."""
    exam_like = re.compile(r"exam|subiect|model|fi[sș]a|syllabus|test", re.I)
    units = [k for k, v in index.items() if v.get("tokens") and not exam_like.search(k)]
    tokens = sum(index[k].get("budget_tokens", index[k].get("tokens", 0)) for k in units)
    if not units:
        return ""
    content = max(6 * len(units), round(tokens / 700))      # a chapter with every step explained needs about 6 pages
    tests = 0 if len(units) <= 3 else 1 if len(units) <= 6 else min(5, -(-len(units) // 5))
    cheat = 2 if content < 15 else 4 if content < 40 else 6
    exam = 5 if content < 30 else 8 if content < 80 else 12
    total = content + cheat + tests * 6 + exam
    return (f"Suggested page budget: {total} (chapters {content}, cheatsheet {cheat}, "
            f"{tests} test(s), exam {exam}; {len(units)} source files, ~{tokens:,} text tokens).")


OMML = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
ACCENTS = {"\u0302": "hat", "\u0303": "tilde", "\u0304": "bar", "\u0305": "bar", "\u203e": "bar", "\u00af": "bar", "\u20d7": "vec",
           "\u0307": "dot", "\u0308": "ddot", "\u02c6": "hat", "^": "hat", "~": "tilde", "\u02dc": "tilde"}
NARY = {"\u2211": r"\sum", "\u220f": r"\prod", "\u222b": r"\int", "\u222c": r"\iint"}
TEX_CHARS = {"\u00d7": r"\times ", "\u00b7": r"\cdot ", "\u22c5": r"\cdot ", "\u2212": "-", "\u00f7": r"\div ", "\u2264": r"\le ", "\u2265": r"\ge ",
             "\u2260": r"\ne ", "\u2248": r"\approx ", "\u221e": r"\infty ", "\u2192": r"\to ", "\u2217": "*", "\u21d4": r"\Leftrightarrow ", "\u21d2": r"\Rightarrow ", "\u00b1": r"\pm ",
             "\u2206": r"\Delta ", "\u0394": r"\Delta ", "\u03b1": r"\alpha ", "\u03b2": r"\beta ", "\u03b3": r"\gamma ", "\u03b4": r"\delta ",
             "\u03b5": r"\varepsilon ", "\u03bb": r"\lambda ", "\u03bc": r"\mu ", "\u03c0": r"\pi ", "\u03c1": r"\rho ", "\u03c3": r"\sigma ",
             "\u03a3": r"\Sigma ", "\u03c4": r"\tau ", "\u03c6": r"\varphi ", "\u03d5": r"\phi ", "\u03a6": r"\Phi ", "\u03b8": r"\theta ",
             "\u03c9": r"\omega ", "\u03a9": r"\Omega ", "\u03c7": r"\chi ", "\u2202": r"\partial ", "\u2208": r"\in ", "%": r"\%", "&": r"\&", "#": r"\#", "$": r"\$", "_": r"\_"}


def omml_tex(el) -> str:
    """LaTeX for one Word/PowerPoint equation (Office Math XML). Unknown parts keep their text."""
    def part(node, name):
        child = node.find(OMML + name)
        return "".join(omml_tex(c) for c in child).strip() if child is not None else ""

    def prop(node, props, name, default=""):
        p = node.find(f"{OMML}{props}/{OMML}{name}")
        return default if p is None else p.get(OMML + "val", "")
    tag = el.tag[len(OMML):] if el.tag.startswith(OMML) else ""
    if tag == "t":
        return "".join(TEX_CHARS.get(c, c) for c in unicodedata.normalize("NFKC", el.text or "") )
    if tag == "f":
        num, den = part(el, "num"), part(el, "den")
        return f"{num}/{den}" if prop(el, "fPr", "type") in ("lin", "skw") else rf"\frac{{{num}}}{{{den}}}"
    if tag == "sSup":
        return f"{{{part(el, 'e')}}}^{{{part(el, 'sup')}}}"
    if tag == "sSub":
        return f"{{{part(el, 'e')}}}_{{{part(el, 'sub')}}}"
    if tag == "sSubSup":
        return f"{{{part(el, 'e')}}}_{{{part(el, 'sub')}}}^{{{part(el, 'sup')}}}"
    if tag == "sPre":
        return f"{{}}_{{{part(el, 'sub')}}}^{{{part(el, 'sup')}}}{{{part(el, 'e')}}}"
    if tag == "rad":
        deg = part(el, "deg")
        return rf"\sqrt[{deg}]{{{part(el, 'e')}}}" if deg else rf"\sqrt{{{part(el, 'e')}}}"
    if tag == "nary":
        sub, sup = part(el, "sub"), part(el, "sup")
        return (NARY.get(prop(el, "naryPr", "chr", "\u222b"), r"\sum") + (f"_{{{sub}}}" if sub else "") + (f"^{{{sup}}}" if sup else "")
                + " " + part(el, "e"))
    if tag == "d":
        esc = {"{": r"\{", "}": r"\}", "": ".", "|": "|"}
        beg, end = prop(el, "dPr", "begChr", "("), prop(el, "dPr", "endChr", ")")
        inner = (prop(el, "dPr", "sepChr", "|") or "").join("".join(omml_tex(c) for c in e).strip() for e in el.findall(OMML + "e"))
        return rf"\left{esc.get(beg, beg)}{inner}\right{esc.get(end, end)}"
    if tag == "func":
        name = part(el, "fName")
        return (rf"\{name}" if name in ("ln", "log", "exp", "min", "max", "sin", "cos", "lim") else name) + " " + part(el, "e")
    if tag in ("limLow", "limUpp"):
        return f"{part(el, 'e')}{'_' if tag == 'limLow' else '^'}{{{part(el, 'lim')}}}"
    if tag == "acc":
        return rf"\{ACCENTS.get(prop(el, 'accPr', 'chr', chr(0x302)), 'hat')}{{{part(el, 'e')}}}"
    if tag == "bar":
        return rf"\{'underline' if prop(el, 'barPr', 'pos') == 'bot' else 'overline'}{{{part(el, 'e')}}}"
    if tag in ("m", "eqArr"):
        rows = el.findall(OMML + "mr") if tag == "m" else [el]
        if tag == "m":
            body = r" \\ ".join(" & ".join("".join(omml_tex(c) for c in e).strip() for e in row.findall(OMML + "e")) for row in rows)
        else:
            body = r" \\ ".join("".join(omml_tex(c) for c in e).strip() for e in el.findall(OMML + "e"))
        return rf"\begin{{matrix}}{body}\end{{matrix}}"
    if tag.endswith("Pr"):
        return ""
    if el.tag.endswith("}br"):      # two equations on two lines of one block
        return r"\quad "
    return "".join(omml_tex(c) for c in el)


def office_text(par, ns: str) -> str:
    """Text of one paragraph with its equations as $LaTeX$."""
    out = []

    def walk(el):
        if el.tag == OMML + "oMath":
            tex = re.sub(r"\s+", " ", omml_tex(el)).strip()
            if tex:
                out.append(f"${tex}$")
        elif el.tag == ns + "t":
            out.append(el.text or "")
        elif el.tag in (ns + "tab", ns + "br"):
            out.append(" ")
        elif not el.tag.endswith("}Fallback") and not el.tag.endswith("}txbxContent"):      # Fallback: the same content once more, as a picture
            for c in el:
                walk(c)
    for c in par:
        walk(c)
    return "".join(out).strip()


def office_blocks(root, ns: str) -> list:
    """Paragraphs and tables of a Word body or a slide, in order; a table row is one line "a | b"."""
    out = []

    def walk(el):
        if el.tag == ns + "p":
            txt = office_text(el, ns)
            if txt:
                out.append(txt)
            for box in el.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}txbxContent"):
                if not any(box in f.iter() for f in el.iter("{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback")):
                    walk(box)
        elif el.tag == ns + "tr":
            cells = [" ".join(office_text(p, ns) for p in tc.iter(ns + "p")).strip() for tc in el.iter(ns + "tc")]
            if any(cells):
                out.append(" | ".join(cells))
        elif not el.tag.endswith("}Fallback"):
            for c in el:
                walk(c)
    walk(root)
    return out


def extract_pptx_pages(path: Path):
    """Slide-numbered text of a .pptx file, equations included, in the order in which the slides are shown."""
    import zipfile
    import xml.etree.ElementTree as ET
    pages = []
    with zipfile.ZipFile(str(path), "r") as zf:
        names = sorted((n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)), key=lambda n: int(re.search(r"\d+", n).group()))
        try:
            rels = {x.get("Id"): "ppt/" + x.get("Target", "").replace("/ppt/", "") for x in ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))}
            rid = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
            shown = [rels.get(x.get(rid)) for x in ET.fromstring(zf.read("ppt/presentation.xml")).iter("{http://schemas.openxmlformats.org/presentationml/2006/main}sldId")]
            if shown and set(shown) <= set(names):
                names = shown
        except (KeyError, ET.ParseError):
            pass
        for num, name in enumerate(names, 1):
            pages.append((num, "\n".join(office_blocks(ET.fromstring(zf.read(name)), "{http://schemas.openxmlformats.org/drawingml/2006/main}"))))
    return pages


def extract_docx_text(path: Path) -> str:
    """Text of a .docx file, tables and equations included."""
    import zipfile
    import xml.etree.ElementTree as ET
    with zipfile.ZipFile(str(path), "r") as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
    return "\n\n".join(office_blocks(root, "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"))


def docx_pictures(path: Path) -> int:
    import zipfile
    with zipfile.ZipFile(str(path), "r") as zf:
        return sum(1 for n in zf.namelist() if re.match(r"^word/media/.+\.(png|jpe?g|gif|bmp|tiff?|emf|wmf)$", n, re.I))


def cmd_extract(course_dir: Path) -> int:
    """Convert every source PDF, PPTX, DOCX, XLSX, XLS to page/sheet-numbered text once, in _guide/_text/, so agents
    read cheap text instead of re-reading binary files. PDF needs: pip install pypdf"""
    gdir = guide_dir(course_dir)
    out_dir = gdir / "_text"
    out_dir.mkdir(parents=True, exist_ok=True)
    index_path = out_dir / "index.json"
    index = load_json(index_path) or {}
    PdfReader = load_pdf_reader()
    rows, need_pypdf = [], False
    for src in sorted(course_dir.rglob("*")):
        if not src.is_file() or any(part in SOURCE_SKIP or part.startswith(".") for part in src.relative_to(course_dir).parts):
            continue
        rel = src.relative_to(course_dir).as_posix()
        target = out_dir / (rel.replace("/", " - ") + ".md")
        suffix = src.suffix.lower()
        entry = index.get(rel, {})
        fresh = target.exists() and entry.get("mtime") == src.stat().st_mtime and entry.get("v", 0) == CLEAN_VERSION
        if suffix == ".pdf":
            if not fresh:
                if PdfReader is None:
                    need_pypdf = True
                    rows.append((rel, "-", "-", "-", "needs pypdf"))
                    continue
                try:
                    reader = PdfReader(str(src))
                    pages = []
                    for n, page in enumerate(reader.pages, 1):
                        try:
                            txt = page.extract_text() or ""
                        except Exception:
                            txt = ""
                        pages.append((n, txt.strip()))
                except Exception as e:
                    rows.append((rel, "-", "-", "-", f"unreadable: {e.__class__.__name__}"))
                    continue
                raw_chars = sum(len(t) for _, t in pages)
                pages = clean_pages(pages)      # weak pages are judged after headers/footers are gone
                weak = [n for n, txt in pages if page_is_weak(txt)]
                images = render_pages(src, weak, out_dir / "img", target.stem)
                builds = fold_builds(pages, weak)
                body = [f"# {rel}", "", f"> Text extracted from the PDF by guide.py. Cite pages as p. N. "
                        "Formulas, tables and figures may be garbled: open the PDF page itself for those.", ""]
                for n, txt in pages:
                    if n in builds:
                        body += [f"## p. {n} = p. {builds[n]}", ""]
                        continue
                    body += [f"## p. {n}", ""]
                    if n in weak:
                        img = images.get(n)
                        body.append(f"> [!warning] Little or garbled text on this page. LOOK AT THE IMAGE: `_text/img/{img}`"
                                    if img else "> [!warning] Little or garbled text on this page: open the PDF at this page.")
                        body.append("")
                    body += [txt, ""] if txt else []
                text = "\n".join(body)
                target.write_text(text, encoding="utf-8")
                entry = {"mtime": src.stat().st_mtime, "pages": len(pages), "chars": len(text),
                         "tokens": est_tokens(len(text)), "raw_tokens": est_tokens(raw_chars), "build_pages": len(builds),
                         "weak_pages": weak, "images": len(images), "cache": target.name, "v": CLEAN_VERSION}
                index[rel] = entry
            status = "ok"
            if entry.get("pages") and len(entry.get("weak_pages", [])) > entry["pages"] / 2:
                status = (f"mostly scanned: {entry.get('images', 0)} page images in _text/img/" if entry.get("images")
                          else "mostly scanned: read the PDF directly (pip install pymupdf saves page images)")
            elif entry.get("weak_pages"):
                status = f"{len(entry['weak_pages'])} page(s) with little/garbled text, {entry.get('images', 0)} saved as images"
            rows.append((rel, entry.get("pages"), entry.get("tokens"), entry.get("pages", 0) * TOKENS_PER_PDF_PAGE, status))
        elif suffix == ".pptx":
            if not fresh:
                try:
                    pages = extract_pptx_pages(src)
                except Exception as e:
                    rows.append((rel, "-", "-", "-", f"unreadable: {e.__class__.__name__}"))
                    continue
                raw_chars = sum(len(t) for _, t in pages)
                pages = clean_pages(pages)
                weak = [n for n, txt in pages if page_is_weak(txt)]
                builds = fold_builds(pages, weak)
                body = [f"# {rel}", "", "> Text extracted from the PPTX by guide.py. Cite slides as p. N.", ""]
                for n, txt in pages:
                    if n in builds:
                        body += [f"## p. {n} = p. {builds[n]}", ""]
                        continue
                    body += [f"## p. {n}", ""]
                    if n in weak:
                        body += ["> [!warning] Little or no text on this slide (maybe an image or diagram).", ""]
                    body += [txt, ""] if txt else []
                text = "\n".join(body)
                target.write_text(text, encoding="utf-8")
                entry = {"mtime": src.stat().st_mtime, "pages": len(pages), "chars": len(text),
                         "tokens": est_tokens(len(text)), "raw_tokens": est_tokens(raw_chars), "build_pages": len(builds),
                         "weak_pages": weak, "images": 0, "cache": target.name, "v": CLEAN_VERSION}
                index[rel] = entry
            status = "ok"
            if entry.get("weak_pages"):
                status = f"{len(entry['weak_pages'])} slide(s) with little/no text"
            rows.append((rel, entry.get("pages"), entry.get("tokens"), "-", status))
        elif suffix == ".docx":
            if not fresh:
                try:
                    body_txt = extract_docx_text(src)
                except Exception as e:
                    rows.append((rel, "-", "-", "-", f"unreadable: {e.__class__.__name__}"))
                    continue
                note = ("> Text extracted from the Word file by guide.py. It has no fixed page numbers: cite the heading, exercise or "
                        "table, e.g. `" + rel + ", Exercise 2`.")
                pics = docx_pictures(src)
                if pics:
                    note += f"\n> The file also holds {pics} picture(s) that are not in this text: open it if something is missing."
                text = f"# {rel}\n\n{note}\n\n{body_txt}\n"
                target.write_text(text, encoding="utf-8")
                entry = {"mtime": src.stat().st_mtime, "pages": None, "chars": len(text),
                         "tokens": est_tokens(len(text)), "cache": target.name, "v": CLEAN_VERSION}
                index[rel] = entry
            rows.append((rel, "-", entry.get("tokens"), "-", "ok"))
        elif suffix == ".txt" and video.links_in(src)[1]:      # only video links: read below, one by one
            if index.pop(rel, None):
                target.unlink(missing_ok=True)
        elif suffix in (".md", ".txt"):
            if not fresh:
                text = src.read_text(encoding="utf-8", errors="replace")
                target.write_text(text, encoding="utf-8")
                entry = {"mtime": src.stat().st_mtime, "pages": None, "chars": len(text),
                         "tokens": est_tokens(len(text)), "cache": target.name, "v": CLEAN_VERSION}
                index[rel] = entry
            rows.append((rel, "-", entry.get("tokens"), "-", "ok"))
        elif suffix in (".xlsx", ".xls"):
            if not fresh:
                try:
                    sheets = extract_excel_sheets(src)
                except Exception as e:
                    rows.append((rel, "-", "-", "-", f"unreadable: {e.__class__.__name__}"))
                    continue
                if sheets is None:
                    pkg = "openpyxl" if suffix == ".xlsx" else "xlrd"
                    rows.append((rel, "-", "-", "-", f"needs {pkg}"))
                    continue
                body = [f"# {rel}", "", "> Extracted from Excel workbook by guide.py. Cite sheets as Sheet N (<name>).", ""]
                for idx, sname, smd in sheets:
                    body += [f"## p. {idx} — Sheet: {sname}", "", smd, ""]
                text = "\n".join(body)
                target.write_text(text, encoding="utf-8")
                entry = {"mtime": src.stat().st_mtime, "pages": len(sheets), "chars": len(text),
                         "tokens": est_tokens(len(text)), "cache": target.name, "v": CLEAN_VERSION}
                index[rel] = entry
            rows.append((rel, entry.get("pages"), entry.get("tokens"), "-", "ok"))
        elif suffix in (".ppt", ".doc"):
            rows.append((rel, "-", "-", "-", "export to PDF, then run extract again"))
        elif suffix in (".png", ".jpg", ".jpeg"):
            rows.append((rel, "-", "-", "-", "image: read directly"))

    def save_index():
        write_whole(index_path, json.dumps(index, ensure_ascii=False, indent=1))

    save_index()
    video_rows, video_needs, offline = video.extract_media(course_dir, out_dir, index, save_index, est_tokens)
    if video_needs and not os.environ.get("STUDY_VIDEO_ENV"):
        try:
            py = video.private_python()
        except Exception as e:
            print(f"The parts that read videos could not be installed: {str(e)[-400:]}")
        else:
            sys.stdout.flush()
            return subprocess.run([str(py), str(Path(__file__).resolve()), "extract", str(course_dir)], env=video.private_environ()).returncode
    rows += video_rows
    print(f"{'file':<44}{'pages':>6}{'text tok':>10}{'PDF tok':>10}  status")
    t_text = t_pdf = 0
    for rel, pages, tok, pdf_tok, status in rows:
        t_text += tok if isinstance(tok, int) else 0
        t_pdf += pdf_tok if isinstance(pdf_tok, int) else 0
        print(f"{rel[:43]:<44}{str(pages):>6}{str(tok):>10}{str(pdf_tok):>10}  {status}")
    print(f"{'TOTAL':<50}{t_text:>10}{t_pdf:>10}")
    t_raw = sum(v.get("raw_tokens", v.get("tokens", 0)) for v in index.values() if v.get("tokens"))
    if t_pdf:
        print(f"Reading the text cache instead of the PDFs saves about {max(0, t_pdf - t_text):,} tokens per full pass.")
    if t_raw > t_text:
        print(f"Cleaning (headers/footers, slide build-ups, spacing) removed ~{t_raw - t_text:,} tokens "
              f"({round(100 * (t_raw - t_text) / t_raw)}%).")
    hint = suggest_budget(index)
    if hint:
        print(hint)
    if video_needs:
        print(f'Install what the videos need once with:  "{sys.executable}" -m pip install ' + " ".join(video_needs) + "   (then run extract again)")
    if need_pypdf:
        print("Install the PDF reader once with:  pip install pypdf   (then run extract again)")
    if offline:
        print("The internet connection was lost, so some videos were not read. Run extract again: it goes on where it stopped.")
    return 1 if need_pypdf or video_needs or offline else 0


# ---------- usage estimate ----------

RUN_OVERHEAD = 4500   # rules, skill, template, plan, formula index per item (style guide once per session)


def cmd_usage(course_dir: Path) -> int:
    """Estimated tokens per finished item (what Gemini read and wrote), written to _guide/usage.md.
    Estimates only: Antigravity's own /usage shows the real quota."""
    plan = load_plan(course_dir)
    gdir = guide_dir(course_dir)
    index = load_json(gdir / "_text" / "index.json") or {}
    by_id = {it["id"]: it for it in plan.get("items", [])}

    def file_tokens(path: Path) -> int:
        return est_tokens(len(read_text(path))) if path.exists() else 0

    rows, tot_in, tot_out = [], 0, 0
    for it in plan.get("items", []):
        if it.get("status") != "done":
            continue
        kind = it.get("kind")
        if kind in ("course", "seminar"):
            src_in = 0
            for s_ in it.get("sources", []):
                e = index.get(s_)
                src_in += e["tokens"] if e else TOKENS_PER_PDF_PAGE * 20
            how = "text cache" if all(s_ in index for s_ in it.get("sources", [])) else "PDF (no cache)"
        elif kind == "test":
            src_in = sum(file_tokens(gdir / by_id[c]["output"]) for c in it.get("covers", []) if c in by_id) // 4
            how = "digest"
        elif kind == "exam":
            src_in = sum(file_tokens(gdir / x["output"]) for x in plan["items"] if x.get("kind") in ("course", "seminar")) // 4
            how = "digest"
        else:
            src_in, how = file_tokens(gdir / "formula-index.md"), "formula index"
        out = file_tokens(gdir / it.get("output", ""))
        out += file_tokens(gdir / "bank" / f"{it['id']}.json") + file_tokens(gdir / "formulas" / f"{it['id']}.json")
        inp = src_in + RUN_OVERHEAD
        tot_in += inp
        tot_out += out
        rows.append(f"| {it['id']} | {kind} | {how} | {inp:,} | {out:,} |")
    lines = [f"# Estimated token use · {plan.get('course')}", "",
             f"> Estimates from file sizes, updated {datetime.date.today().isoformat()}. Output tokens cost more than input "
             "tokens, and thinking tokens are not counted. For the real numbers use /usage in Antigravity.", "",
             "| Item | Kind | Read from | Input (est.) | Output (est.) |", "|---|---|---|---|---|"] + rows + \
            [f"| **Total** | | | **{tot_in:,}** | **{tot_out:,}** |", ""]
    (gdir / "usage.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0


# ---------- agent compatibility ----------

WORKSPACE = SYSTEM_DIR.parent
DESKTOP_DIR = SYSTEM_DIR / "desktop"
DESKTOP_ENV = DESKTOP_DIR / "_build" / "env"      # a private Python environment, so nothing is installed outside this folder
WINDOWS, MAC = sys.platform.startswith("win"), sys.platform == "darwin"
DESKTOP_APP = WORKSPACE / ("Study Hub.exe" if WINDOWS else "Study Hub.app" if MAC else "Study Hub.desktop")
LAUNCHER = ".lnk" if WINDOWS else ".app" if MAC else ".desktop"      # "<Course> - Practice App" + this
DB_PATH = WORKSPACE / "_hub" / "study_guides.db"
TEAM_FILE = SYSTEM_DIR / "agent-team.json"   # which model each agent runs on, per tool
ANTIGRAVITY_ONLY = {"subagent", "mainAgent", "commandExecutionPolicy", "excludeDefaultComponents", "mcpServers"}


def split_frontmatter(text: str):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, flags=re.S)
    if not m:
        return {}, [], text
    lines = m.group(1).splitlines()
    fields = {}
    for line in lines:
        k, _, v = line.partition(":")
        if _ and not line.startswith(" "):
            fields[k.strip()] = v.strip()
    return fields, lines, m.group(2)


def cmd_sync_agents(_course_dir=None) -> int:
    """Generate the files that agents other than Antigravity/Codex/Cursor/Copilot need, from the
    single source in .agents/: Claude Code pointer skills, Claude Code and Codex subagents, CLAUDE.md.
    The model of each agent comes from _system/agent-team.json."""
    team = load_json(TEAM_FILE) or {}
    src_skills = WORKSPACE / ".agents" / "skills"
    written = []
    for skill in sorted(src_skills.glob("*/SKILL.md")):
        fields, _, _body = split_frontmatter(skill.read_text(encoding="utf-8"))
        name = fields.get("name", skill.parent.name)
        desc = fields.get("description", "")
        target = WORKSPACE / ".claude" / "skills" / skill.parent.name / "SKILL.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            f"---\nname: {name}\ndescription: {desc}\n---\n\n"
            f"<!-- Generated by `guide.py sync-agents` from .agents/skills/{skill.parent.name}/SKILL.md. Edit that file, not this one. -->\n\n"
            f"Read `.agents/skills/{skill.parent.name}/SKILL.md` (from the workspace root) and follow it exactly. "
            f"It is the single source of these instructions, shared by every agent.\n", encoding="utf-8")
        written.append(target)
    for agent in sorted((WORKSPACE / ".agents" / "agents").glob("*.md")):
        source = agent.read_text(encoding="utf-8")
        fields, lines, body = split_frontmatter(source)
        jobs = team.get(agent.stem) or {}
        if jobs.get("antigravity"):   # Antigravity reads .agents/agents/ directly
            updated = re.sub(r"(?m)^model:.*$", f"model: {jobs['antigravity']}", source, count=1)
            if updated != source:
                agent.write_text(updated, encoding="utf-8")
                written.append(agent)
        claude = jobs.get("claude") or {}
        out = []
        for line in lines:
            key = line.partition(":")[0].strip()
            if key in ANTIGRAVITY_ONLY:
                continue
            if key == "model":
                line = f"model: {claude.get('model', 'inherit')}"
                if claude.get("effort"):
                    line += f"\neffort: {claude['effort']}"
            out.append(line)
        target = WORKSPACE / ".claude" / "agents" / agent.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("---\n" + "\n".join(out) + "\n---\n\n<!-- Generated by `guide.py sync-agents` from "
                          f".agents/agents/{agent.name}. Edit that file, not this one. -->\n\n" + body.lstrip(), encoding="utf-8")
        written.append(target)
        # Codex: no model is named, so the agent runs on whatever the student's plan has
        codex = [f"# Generated by `guide.py sync-agents` from .agents/agents/{agent.name}. Edit that file, not this one.",
                 f"name = {json.dumps(fields.get('name', agent.stem))}",
                 f"description = {json.dumps(fields.get('description', ''), ensure_ascii=False)}"]
        effort = (jobs.get("codex") or {}).get("effort")
        if effort:
            codex.append(f"model_reasoning_effort = {json.dumps(effort)}")
        codex.append(f"developer_instructions = {json.dumps(body.strip(), ensure_ascii=False)}")
        target = WORKSPACE / ".codex" / "agents" / f"{agent.stem}.toml"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(codex) + "\n", encoding="utf-8")
        written.append(target)
    claude_md = WORKSPACE / "CLAUDE.md"
    claude_md.write_text("@AGENTS.md\n\n<!-- Claude Code reads CLAUDE.md; the line above imports the shared rules. "
                         "Edit AGENTS.md, not this file. -->\n", encoding="utf-8")
    written.append(claude_md)
    for w in written:
        print(f"Wrote {w.relative_to(WORKSPACE)}")
    print("Done. Run this again after you edit anything in .agents/ or _system/agent-team.json.")
    return 0


# ---------- git: save after every chapter ----------

def git_commit(paths, message: str) -> str:
    if not shutil.which("git"):
        return "git is not installed: skipped the save point"
    # Guides are made from course material, so their history stays in a separate local repository,
    # Courses/.savepoints. It is not called .git, so the kit's own repository, which ignores Courses/, never sees it.
    courses = WORKSPACE / "Courses"
    paths = [Path(x).resolve() for x in paths if courses.resolve() in Path(x).resolve().parents]
    if not paths:
        return "only guides inside Courses/ get save points: skipped"
    store = courses / ".savepoints"
    run = ["git", f"--git-dir={store}", f"--work-tree={courses}"]
    if not (store / "HEAD").exists():
        if subprocess.run(run + ["init"], capture_output=True).returncode:
            return "could not create Courses/.savepoints: skipped the save point"
        subprocess.run(run + ["config", "core.worktree", ".."], capture_output=True)
        (store / "info").mkdir(exist_ok=True)
        (store / "info" / "exclude").write_text(
            "# Only the guides are saved, never the course files\n/*/*\n!/*/_guide/\n/*/_guide/_text/\n/*/_guide/_build/\n"
            "/*/_guide/app/\n/*/_guide/progress/\n/*/_guide/review/weak-points.md\n*.pdf\n*.html\n*.lnk\n*.app/\n*.desktop\n", encoding="utf-8")
    subprocess.run(run + ["add", "-A", "--"] + [str(x) for x in paths], capture_output=True)
    r = subprocess.run(run + ["commit", "-m", message], capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode and ("tell me who you are" in out.lower() or "user.email" in out):
        # Git has no name on this computer. Save points stay on it, so sign them with the kit's name, in this repository only.
        for key, value in (("user.name", "Study Guides"), ("user.email", "study-guides@localhost")):
            subprocess.run(run + ["config", key, value], capture_output=True)
        r = subprocess.run(run + ["commit", "-m", message], capture_output=True, text=True)
        out = (r.stdout or "") + (r.stderr or "")
    if r.returncode == 0:
        return f"saved: {message}  (undo with: git --git-dir=Courses/.savepoints revert HEAD)"
    if "nothing to commit" in out or "nothing added" in out or "no changes added" in out:
        return "nothing new to save"
    return "git commit failed: " + out.strip()[:300]


def cmd_commit(course_dir: Path, extra=()) -> int:
    """Returns 1 when nothing could be saved, so a missing undo point is noticed."""
    msg = " ".join(extra).strip() or "study guide update"
    paths = [guide_dir(course_dir)]
    if (WORKSPACE / "planner").exists():
        paths.append(WORKSPACE / "planner")
    result = git_commit(paths, f"{course_dir.name}: {msg}")
    print(result)
    return 0 if result.startswith(("saved:", "nothing new")) else 1


# ---------- weak points from the app's exported progress ----------

def find_progress(course_dir: Path, extra=(), course: str = None):
    """The progress file to analyse: a path given on the command line, else the newest matching .json
    in _guide/progress/, else the newest matching 'progress*.json' in the workspace or Downloads."""
    if extra:
        return Path(" ".join(extra))

    def matches(p: Path, strict: bool) -> bool:
        try:
            data = load_json(p) or {}
        except Exception:
            return False
        if not course:
            return True
        if data.get("hub") and isinstance(data.get("courses"), dict):
            return course in data["courses"]
        if data.get("course"):
            return data["course"] == course
        if not strict:
            return True
        return course.lower() in p.name.lower()

    local = [c for c in (guide_dir(course_dir) / "progress").glob("*.json") if c.is_file() and matches(c, False)]
    if local:
        return max(local, key=lambda c: c.stat().st_mtime)
    cands = list(WORKSPACE.glob("progress*.json"))
    dl = Path.home() / "Downloads"
    if dl.exists():
        cands += list(dl.glob("progress*.json"))
    cands = [c for c in cands if c.is_file() and matches(c, True)]
    return max(cands, key=lambda c: c.stat().st_mtime) if cands else None


def course_state(progress: dict, course: str):
    if progress.get("hub") and isinstance(progress.get("courses"), dict):
        return progress["courses"].get(course)
    if progress.get("course") and progress["course"] != course:
        return None
    return progress


def load_sqlite_state(course_names):
    """Read live course progress directly from the desktop app's SQLite database."""
    if not DB_PATH.is_file():
        return None, None, 0
    import sqlite3
    try:
        conn = sqlite3.connect(str(DB_PATH))
        try:
            for name in course_names:
                if not name:
                    continue
                row = conn.execute("SELECT state_json, updated_at FROM course_state WHERE course = ?", (name,)).fetchone()
                if row and row[0]:
                    data = json.loads(row[0])
                    if isinstance(data, dict):
                        return data, name, datetime.datetime.fromisoformat(row[1]).timestamp()
        finally:
            conn.close()
    except Exception:
        return None, None, 0
    return None, None, 0


def cmd_weak(course_dir: Path, extra=()) -> int:
    try:
        data = course_app_data(course_dir)
    except ValueError as e:
        print(f"ERROR   {e}")
        return 1
    course = data["course"]
    gdir = guide_dir(course_dir)
    st, _, when = load_sqlite_state((course, course_dir.name)) if not extra else (None, None, 0)
    origin = "Study Hub (its saved progress)"
    pfile = find_progress(course_dir, extra, course=course)
    if pfile and pfile.exists() and (st is None or pfile.stat().st_mtime > when):     # the newer of the two
        try:
            exported = course_state(load_json(pfile) or {}, course)
        except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
            exported = None
        if exported:
            st, when, origin = exported, pfile.stat().st_mtime, pfile.name
        elif st is None:
            print(f"{pfile.name} has no progress for {course}.")
            return 1
    if not st:
        print("No progress found. Practice in Study Hub.exe (it saves automatically),")
        print(f"or export the progress (Settings -> Export progress) into {gdir / 'progress'} and run this again.")
        return 1
    print(f"Using the progress for {course} from {origin}.")
    items = {q["id"]: q for q in data["items"]}
    formulas = {f["id"]: f for f in data["formulas"]}
    units = {u["id"]: u for u in data["units"]}
    per_unit = {u: {"seen": 0, "ok": 0, "wrong": 0, "cards": 0, "formulas": 0} for u in units}
    wrong_mcq, weak_cards, weak_f, weak_fey = [], [], [], []
    for qid, m in (st.get("mcq") or {}).items():
        q = items.get(qid)
        if not q:
            continue
        u = per_unit.setdefault(q["unit"], {"seen": 0, "ok": 0, "wrong": 0, "cards": 0, "formulas": 0})
        u["seen"] += m.get("seen", 0)
        u["ok"] += m.get("correct", 0)
        if m.get("seen") and (m.get("correct", 0) / m["seen"] < 0.6 or m.get("lastOk") is False or m.get("sureWrong")):
            wrong_mcq.append((q, m))
            u["wrong"] += 1 + (1 if m.get("sureWrong") else 0)
    for cid, c in (st.get("cards") or {}).items():
        lapses = c.get("lapses", 0)
        if lapses >= 2 or (c.get("reps", 0) >= 3 and (c.get("s") or c.get("interval") or 0) < 2):
            if cid.startswith("fc:"):
                fid = cid[3:]
                if fid in formulas:
                    weak_f.append(fid)
            elif cid in items:
                weak_cards.append((items[cid], c))
                per_unit.setdefault(items[cid]["unit"], {"seen": 0, "ok": 0, "wrong": 0, "cards": 0, "formulas": 0})["cards"] += 1
    for fid, fs in (st.get("formulas") or {}).items():
        r = fs.get("recall") or {}
        if r.get("f", 0) > r.get("s", 0) and fid in formulas and fid not in weak_f:
            weak_f.append(fid)
    for fid in weak_f:
        per_unit.setdefault(formulas[fid].get("unit"), {"seen": 0, "ok": 0, "wrong": 0, "cards": 0, "formulas": 0})["formulas"] += 1
    for qid, fy in (st.get("feynman") or {}).items():
        if qid in items and fy.get("best", 100) < 70:
            weak_fey.append((items[qid], fy))

    def acc(u):
        return f"{round(100 * u['ok'] / u['seen'])}%" if u["seen"] else "not tested"
    scored = sorted(per_unit.items(), key=lambda kv: -(kv[1]["wrong"] * 2 + kv[1]["cards"] + kv[1]["formulas"] * 2
                                                       + (1 - kv[1]["ok"] / kv[1]["seen"] if kv[1]["seen"] else 0) * 3))
    focus = [u for u, v in scored if v["wrong"] or v["cards"] or v["formulas"]][:5]
    L = [f"# Weak points · {course}", "",
         f"> From {origin} ({datetime.date.fromtimestamp(when).isoformat()}). Written by guide.py weak.", "",
         "## Chapters", "", "| Chapter | Test accuracy | Answers | Shaky MCQs | Forgotten cards | Weak formulas |",
         "|---|---|---|---|---|---|"]
    for u, v in scored:
        if u in units and (v["seen"] or v["cards"] or v["formulas"]):
            L.append(f"| {u} · {units[u]['title']} | {acc(v)} | {v['seen']} | {v['wrong']} | {v['cards']} | {v['formulas']} |")
    L += ["", f"**Focus on:** {', '.join(focus) if focus else 'nothing urgent - keep reviewing in the app'}", ""]
    if wrong_mcq:
        # confident errors first: correcting a mistake you were sure of sticks best (hypercorrection)
        wrong_mcq.sort(key=lambda qm: -(qm[1].get("sureWrong", 0)))
        L += ["## Multiple-choice questions you get wrong", "",
              "Questions marked **sure but wrong** come first: fix those misconceptions before anything else.", ""]
        for q, m in wrong_mcq:
            chose = ""
            if isinstance(m.get("lastAnswer"), int) and 0 <= m["lastAnswer"] < len(q.get("options", [])) and m.get("lastOk") is False:
                chose = f" · last time you chose: \"{q['options'][m['lastAnswer']]}\""
            sure = f" · **sure but wrong {m['sureWrong']}x**" if m.get("sureWrong") else ""
            L += [f"### {q['id']} ({q['unit']}) · {m.get('correct', 0)}/{m.get('seen', 0)} correct{sure}{chose}", "",
                  q.get("question", ""), "", f"Correct: {q['options'][q['correct']]}", ""]
    if weak_f:
        L += ["## Formulas you keep missing", ""]
        for fid in weak_f:
            f = formulas[fid]
            fs = (st.get("formulas") or {}).get(fid, {})
            r = fs.get("recall") or {}
            stats = fs.get("aidStats") or {}
            tried = ", ".join(f"{k} {v.get('s', 0)}/{v.get('s', 0) + v.get('f', 0)}" for k, v in stats.items()) or "none recorded"
            have = [k for k in ("intuition", "mnemonic", "derivation", "chunks", "example") if (f.get("memory") or {}).get(k)]
            untried = [k for k in ("intuition", "mnemonic", "derivation", "chunks", "example") if k not in stats]
            card = (st.get("cards") or {}).get("fc:" + fid, {})
            L += [f"### {fid} · {f.get('name', '')} ({f.get('unit')})", "", f"$${f.get('latex', '')}$$", "",
                  f"- Recall: {r.get('s', 0)} right / {r.get('f', 0)} wrong; card lapses: {card.get('lapses', 0)}",
                  f"- Memory aids opened before recalls (successes/tries): {tried}",
                  f"- Aid types in the data: {', '.join(have) or 'none'}; never tried: {', '.join(untried) or 'none'}", ""]
    if weak_cards:
        L += ["## Flashcards you keep forgetting", ""]
        for q, c in weak_cards:
            L.append(f"- {q['id']} ({q['unit']}): {q.get('front', '')} -> {q.get('back', '')} (lapses {c.get('lapses', 0)})")
        L.append("")
    if weak_fey:
        L += ["## Feynman topics below 70%", ""]
        for q, fy in weak_fey:
            L.append(f"- {q['id']} ({q['unit']}): {q.get('concept', '')}: best {fy.get('best', 0)}%; must cover: "
                     + "; ".join(q.get("must_cover", [])))
        L.append("")
    out = gdir / "review" / "weak-points.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")
    n = len(list((gdir / "review").glob("R*.md"))) + 1
    print(f"Wrote {out}: {len(wrong_mcq)} shaky MCQs, {len(weak_f)} weak formulas, {len(weak_cards)} forgotten cards, "
          f"{len(weak_fey)} Feynman topics. Focus: {', '.join(focus) or 'none'}. Next review file: review/R{n}.md")
    return 0


def cmd_review_pdf(course_dir: Path, extra=()) -> int:
    gdir = guide_dir(course_dir)
    plan = load_plan(course_dir)
    reviews = sorted((gdir / "review").glob("R*.md"), key=lambda x: int(re.sub(r"\D", "", x.stem) or 0))
    if extra:
        reviews = [gdir / "review" / (extra[0] if extra[0].endswith(".md") else extra[0] + ".md")]
    if not reviews or not reviews[-1].exists():
        print("No review file yet. Run /study-review first.")
        return 1
    r = reviews[-1]
    course = plan.get("course", course_dir.name)
    return cmd_pdf(course_dir, md_path=r, out=gdir / f"{file_title(course)} - Review {r.stem}.pdf", title=f"{course} - Review {r.stem}", mode="review")


# ---------- hub: one app for every course ----------

def course_dirs():
    root = WORKSPACE / "Courses"
    return sorted(d for d in root.iterdir() if (d / "_guide" / "plan.json").exists()) if root.exists() else []


# IShellLinkW keeps every letter of a name. The simpler WScript.Shell loses those outside the computer's own code page (ț, ş, ł, 中).
SHORTCUT_PS = r"""
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System; using System.Text; using System.Runtime.InteropServices; using System.Runtime.InteropServices.ComTypes;
[ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IShellLinkW {
  void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder f, int n, IntPtr d, uint flags);
  void GetIDList(out IntPtr l); void SetIDList(IntPtr l);
  void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n); void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s);
  void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n); void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
  void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n); void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s);
  void GetHotkey(out short k); void SetHotkey(short k); void GetShowCmd(out int c); void SetShowCmd(int c);
  void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n, out int i); void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i);
  void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, uint r); void Resolve(IntPtr w, uint f); void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
}
[ComImport, Guid("00021401-0000-0000-C000-000000000046")] class ShellLink {}
public static class Shortcut {
  public static void Save(string file, string target, string args, string dir, string icon, string about) {
    var l = (IShellLinkW)new ShellLink();
    l.SetPath(target); l.SetArguments(args); l.SetWorkingDirectory(dir); l.SetDescription(about);
    if (icon != "") l.SetIconLocation(icon, 0);
    ((IPersistFile)l).Save(file, true);
  }
}
'@
[Shortcut]::Save($env:SG_FILE, $env:SG_TARGET, $env:SG_ARGS, $env:SG_DIR, "$env:SG_ICON", $env:SG_ABOUT)
"""


def make_windows_shortcut(lnk_path: Path, target: Path, args: str, working_dir: Path,
                          icon: Path = None, description: str = "") -> bool:
    """Create a Windows .lnk shortcut. The values travel as environment variables, so no letter or quote needs escaping."""
    values = {"SG_FILE": lnk_path.resolve(), "SG_TARGET": target.resolve(), "SG_ARGS": args, "SG_DIR": working_dir.resolve(),
              "SG_ICON": icon.resolve() if icon and icon.is_file() else "", "SG_ABOUT": description}
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand",
             base64.b64encode(SHORTCUT_PS.encode("utf-16-le")).decode()],
            capture_output=True, timeout=60, env={**os.environ, **{k: str(v) for k, v in values.items()}},
        )
        return r.returncode == 0 and lnk_path.is_file()
    except Exception:
        return False


def make_mac_launcher(app: Path, course: str) -> bool:
    """A small app that opens Study Hub.app straight in one course."""
    import plistlib
    import shlex
    try:
        run = app / "Contents" / "MacOS" / "open-course"
        (app / "Contents" / "Resources").mkdir(parents=True, exist_ok=True)
        run.parent.mkdir(exist_ok=True)
        run.write_text(f"#!/bin/sh\nexec /usr/bin/open -n {shlex.quote(str(DESKTOP_APP))} --args --course {shlex.quote(course)}\n", encoding="utf-8")
        run.chmod(0o755)
        info = {"CFBundleName": app.stem, "CFBundleExecutable": run.name, "CFBundlePackageType": "APPL", "LSUIElement": True,
                "CFBundleIdentifier": "study-guides.course." + hashlib.sha256(course.encode("utf-8")).hexdigest()[:12]}
        icon = next(iter(DESKTOP_APP.glob("Contents/Resources/*.icns")), None)
        if icon:
            shutil.copyfile(icon, app / "Contents" / "Resources" / "icon.icns")
            info["CFBundleIconFile"] = "icon.icns"
        (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))
        return True
    except OSError:
        return False


def make_linux_launcher(path: Path, name: str, course: str = "") -> bool:
    """A .desktop file that opens the app in its own window (Chrome, Edge or Chromium without the browser's bars)."""
    def text(x) -> str:         # a line break would start an entry of its own
        return re.sub(r"[\x00-\x1f\x7f]+", " ", str(x))

    # The desktop entry format unescapes twice, first the line and then the quoted argument: a backslash is written as four
    # and a dollar sign gets two in front (its section "The Exec key" asks for exactly that).
    def quoted(x) -> str:
        return '"' + re.sub(r'(["`$\\])', r"\\\1", text(x)).replace("\\", "\\\\").replace("%", "%%") + '"'

    def plain(x) -> str:
        return text(x).replace("\\", "\\\\")
    cmd = [sys.executable, DESKTOP_DIR / "app_host.py"] + (["--course", course] if course else [])
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"[Desktop Entry]\nType=Application\nName={plain(name)}\nExec={' '.join(quoted(x) for x in cmd)}\n"
                        f"Icon={plain(DESKTOP_DIR / 'app_icon.ico')}\nTerminal=false\nCategories=Education;\n", encoding="utf-8")
        path.chmod(0o755)
        return True
    except OSError:
        return False


def make_launcher(path: Path, course: str) -> bool:
    if WINDOWS:
        return make_windows_shortcut(path, DESKTOP_APP, subprocess.list2cmdline(["--course", course]), WORKSPACE,
                                     icon=DESKTOP_DIR / "app_icon.ico", description=f"{course} · practice app")
    return make_mac_launcher(path, course) if MAC else make_linux_launcher(path, path.stem, course)


def desktop_env() -> Path:
    """The Python of the private environment that builds the app, installed on first use. Needs the internet that once."""
    py = DESKTOP_ENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
    done = DESKTOP_ENV / "ready.txt"
    want = f"{sys.version_info[0]}.{sys.version_info[1]} pyinstaller pywebview pillow"
    if py.is_file() and done.is_file() and done.read_text(encoding="utf-8") == want:
        return py
    print("Installing the desktop app's parts into this folder (once, about 1-3 minutes)...", flush=True)
    for cmd in ([sys.executable, "-m", "venv", "--clear", str(DESKTOP_ENV)],
                [str(py), "-m", "pip", "install", "--disable-pip-version-check", "--quiet", *want.split()[1:]]):
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        if r.returncode:
            raise RuntimeError((r.stderr or r.stdout).strip()[-600:])
    done.write_text(want, encoding="utf-8")
    return py


def build_desktop_app() -> None:
    """Build Study Hub.exe or Study Hub.app with pywebview and SQLite. Linux gets a launcher and an entry in the app menu."""
    if not (WINDOWS or MAC):
        if not find_browser():
            raise RuntimeError("on Linux the app needs Chrome, Edge or Chromium for its window. Install one")
        menu = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "applications" / "study-guides-hub.desktop"
        if not make_linux_launcher(DESKTOP_APP, "Study Hub"):
            raise RuntimeError(f"could not write {DESKTOP_APP}")
        make_linux_launcher(menu, "Study Hub")
        return
    py = desktop_env()
    build_root = DESKTOP_DIR / "_build"
    icon = DESKTOP_DIR / "app_icon.ico"
    cmd = [str(py), "-m", "PyInstaller", "--noconfirm", "--windowed", "--name", "Study Hub", "--distpath", str(build_root / "dist"),
           "--workpath", str(build_root / "work"), "--specpath", str(build_root), "--collect-all", "webview"]
    if WINDOWS:
        cmd += ["--onefile", "--collect-all", "clr_loader", "--collect-all", "pythonnet"]
    else:
        cmd += ["--osx-bundle-identifier", "study-guides.hub"]
    if icon.is_file():
        cmd += ["--icon", str(icon), "--add-data", f"{icon}{os.pathsep}."]
    print(f"Building {DESKTOP_APP.name} (about 1 minute)...", flush=True)
    r = subprocess.run(cmd + [str(DESKTOP_DIR / "app_host.py")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    built = build_root / "dist" / DESKTOP_APP.name
    if r.returncode or not built.exists():
        raise RuntimeError((r.stderr or r.stdout).strip()[-1500:])
    if DESKTOP_APP.is_dir():
        shutil.rmtree(DESKTOP_APP)
    try:
        shutil.move(str(built), str(DESKTOP_APP)) if MAC else os.replace(built, DESKTOP_APP)
    except PermissionError:
        raise RuntimeError(f"{DESKTOP_APP.name} is open. Close it, then run: guide.py desktop-build") from None


def cmd_desktop_build(_course_dir=None) -> int:
    """Install or rebuild the desktop app: Study Hub.exe, Study Hub.app or, on Linux, Study Hub.desktop."""
    try:
        build_desktop_app()
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        print(f"The desktop app could not be built: {e}")
        return 1
    print(f"Built {DESKTOP_APP}")
    return 0


DESKTOP_TRIED = False


def ensure_desktop_app() -> Path | None:
    """The desktop app, built first if it is missing or older than its source. None if that is impossible on this computer."""
    global DESKTOP_TRIED
    host = DESKTOP_DIR / "app_host.py"
    old = not DESKTOP_APP.exists() or (host.is_file() and host.stat().st_mtime > DESKTOP_APP.stat().st_mtime)
    if old and not DESKTOP_TRIED:
        DESKTOP_TRIED = True        # once per run: export asks for the app twice
        if cmd_desktop_build():
            print("WARNING The " + ("older desktop app is still there and works" if DESKTOP_APP.exists() else "browser version is used for now")
                  + ". Fix the reason above, then run: guide.py desktop-build")
    return DESKTOP_APP if DESKTOP_APP.exists() else None


def built_app_data(course_dir: Path):
    """The course's data as it was when its app was last built, or None."""
    m = re.match(r"window\.APP_DATA = (.*);\s*$", read_text(guide_dir(course_dir) / "app" / "data.js"), re.S)
    try:
        return json.loads(m.group(1)) if m else None
    except json.JSONDecodeError:
        return None


def write_hub_bundle() -> list:
    courses = []
    for d in course_dirs():
        try:
            courses.append(course_app_data(d))
        except (SystemExit, Exception) as e:
            old = built_app_data(d)
            print(f"WARNING {d.name}: {e}. " + ("The Study Hub keeps its last built version." if old else "Left out of the Study Hub."))
            if old:
                courses.append(old)
    if not courses:
        return []
    try:
        sched = load_json(WORKSPACE / "planner" / "study-plan.json") or {}
    except json.JSONDecodeError:
        sched = {}
    data = {"hub": True, "generated": datetime.date.today().isoformat(), "courses": courses, "schedule": sched.get("days", {})}
    hub = WORKSPACE / "_hub"
    copy_assets(hub)
    copy_app_shell(hub)
    write_whole(hub / "data.js", "window.APP_DATA = " + script_json(data) + ";\n")
    return courses


def cmd_hub(_course_dir=None, extra=()) -> int:
    courses = write_hub_bundle()
    if not courses:
        print("No course has a plan yet.")
        return 1
    exe = ensure_desktop_app()
    legacy_html = WORKSPACE / "Study Hub.html"
    if exe:
        if legacy_html.exists():
            legacy_html.unlink()
        print(f"Wrote the Study Hub with {len(courses)} course(s): " + ", ".join(c["course"] for c in courses))
        print(f"Open the desktop app by double-clicking: {exe}")
    else:
        legacy_html.write_text('<!DOCTYPE html><meta charset="utf-8"><meta http-equiv="refresh" '
                               'content="0; url=_hub/index.html"><a href="_hub/index.html">Open the Study Hub</a>\n', encoding="utf-8")
        print(f"Wrote the Study Hub with {len(courses)} course(s): " + ", ".join(c["course"] for c in courses))
        print(f"Open it by double-clicking: {legacy_html}")
    return 0


def cmd_open(_course_dir=None, extra=()) -> int:
    """Launch the Study Hub native desktop app (optionally straight into one course)."""
    course_name = ""
    if extra:
        cdir = Path(" ".join(extra))
        if cdir.is_dir() and (cdir / "_guide" / "plan.json").is_file():
            plan = load_json(cdir / "_guide" / "plan.json") or {}
            course_name = plan.get("course") or cdir.name
        else:
            course_name = " ".join(extra)
    if not (WORKSPACE / "_hub" / "data.js").is_file():
        write_hub_bundle()
    app = ensure_desktop_app()
    if app and (WINDOWS or MAC):
        args = ["--course", course_name] if course_name else []
        cmd = [str(app)] + args if WINDOWS else ["/usr/bin/open", "-n", str(app)] + (["--args"] + args if args else [])
        subprocess.Popen(cmd, cwd=str(WORKSPACE), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"Launched {app.name}" + (f" ({course_name})" if course_name else "") + ".")
        return 0
    host = DESKTOP_DIR / "app_host.py"
    py = Path(sys.executable)
    pyw = py.parent / "pythonw.exe"
    runner = str(pyw if pyw.is_file() else py)
    cmd = [runner, str(host)]
    if course_name:
        cmd += ["--course", course_name]
    subprocess.Popen(cmd, cwd=str(WORKSPACE), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("Launched desktop app host" + (f" ({course_name})" if course_name else "") + ".")
    return 0


# ---------- study planner around exam dates ----------

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def ics_escape(t: str) -> str:
    return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics_fold(line: str) -> str:
    out, b = [], line.encode("utf-8")
    while len(b) > 74:
        cut = 74
        while cut > 0 and (b[cut] & 0xC0) == 0x80:
            cut -= 1
        out.append(b[:cut].decode("utf-8"))
        b = b" " + b[cut:]
    out.append(b.decode("utf-8"))
    return "\r\n".join(out)


def read_date(text) -> datetime.date:
    """2027-01-25, or the way it is written in Romania: 25.01.2027, 25/01/2027."""
    t = str(text or "").strip()
    m = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", t)
    try:
        return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else datetime.date.fromisoformat(t)
    except ValueError:
        raise ValueError(f"'{t}' is not a date. Write it as 2027-01-25") from None


def read_time(text) -> datetime.time:
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:.](\d{2}))?\s*", str(text))
    if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
        raise ValueError(f"'{text}' is not a time. Write it as 09:00")
    return datetime.time(int(m.group(1)), int(m.group(2) or 0))


DAY_END = 23 * 60            # nothing is planned after 23:00
BREAK = 10                   # minutes between two blocks
BEFORE_EXAM, AFTER_EXAM = 120, 60        # minutes kept free around an exam


def cmd_schedule(_course_dir=None, extra=()) -> int:
    cfg_path = WORKSPACE / "planner" / "exams.json"
    try:
        cfg = load_json(cfg_path)
    except json.JSONDecodeError as e:
        print(f"{cfg_path} is not valid JSON: {e}")
        return 1
    if not cfg or not cfg.get("exams"):
        print(f"Fill in {cfg_path} first (copy planner/exams.example.json). Run /study-schedule to do it with the agent.")
        return 1
    try:
        return build_schedule(cfg)
    except (ValueError, KeyError, TypeError) as e:
        print(f"ERROR   planner/exams.json: {'missing ' + str(e) if isinstance(e, KeyError) else e}")
        return 1


def build_schedule(cfg: dict) -> int:
    D, TD = datetime.date, datetime.timedelta
    start = max(read_date(cfg["start"]) if cfg.get("start") else D.today(), D.today())
    mpp = float(cfg.get("minutes_per_page", 12))
    review = int(cfg.get("review_minutes", 30))
    daily = int(cfg.get("daily_minutes", 180))
    per_wd = cfg.get("weekday_minutes") or {}
    off = {read_date(d) for d in cfg.get("days_off") or []}
    done = cfg.get("completed") or {}
    t = read_time(cfg.get("study_start_time", "10:00"))
    day_start = t.hour * 60 + t.minute
    warnings, courses = [], []
    folders = {}
    for d in course_dirs():
        try:
            folders[load_json(d / "_guide" / "plan.json").get("course", d.name)] = d
        except (json.JSONDecodeError, AttributeError):
            pass
        folders[d.name] = d
    for e in cfg["exams"]:
        name, exam_day = e["course"], read_date(e["date"])
        if exam_day < start:
            warnings.append(f"{name}: the exam on {exam_day} has passed, so it is not planned.")
            continue
        folder = folders.get(name)
        plan = load_json(folder / "_guide" / "plan.json") if folder else None
        if not plan:
            warnings.append(f"{name}: no plan in Courses/{name} yet, so only the mock exam and final review are scheduled. "
                            "Check the name, or run /study-plan first.")
        finished = set(done.get(name, [])) | set(done.get(folder.name, []) if folder else [])
        tasks = []
        for it in (plan or {}).get("items", []):
            if it["id"] in finished:
                continue
            if it["kind"] in ("course", "seminar"):
                tasks.append({"id": it["id"], "mins": max(20, round(float(it.get("pages", 3)) * mpp)),
                              "label": f"{it['id']} {it.get('title', '')}: read the chapter, redo the solved exercises, then try the exercises"})
            elif it["kind"] == "test":
                tasks.append({"id": it["id"], "mins": 45,
                              "label": f"{it['id']} checkpoint test: formula sheet first, then the test closed-book, then mark it"})
        dur = int(((plan or {}).get("exam_format") or {}).get("duration_min") or 120)
        if e.get("time"):
            at = read_time(e["time"])
        else:
            at = datetime.time(9, 0)
            warnings.append(f"{name}: no exam time given, 09:00 is assumed.")
        courses.append({"name": name, "exam": exam_day, "at": at.hour * 60 + at.minute, "tasks": tasks, "duration": dur, "late": 0})
    if not courses:
        print("There is no exam on or after the start date.")
        return 1
    courses.sort(key=lambda c: (c["exam"], c["at"]))

    # Free time of each day, in minutes from midnight, with the exams cut out
    n_days = (courses[-1]["exam"] - start).days + 1
    cap, free, blocks = {}, {}, {}
    for day in (start + TD(days=n) for n in range(n_days)):
        slots = [(day_start, DAY_END)]
        for c in courses:
            if c["exam"] == day:
                a, b = c["at"] - BEFORE_EXAM, c["at"] + c["duration"] + AFTER_EXAM
                slots = [x for lo, hi in slots for x in ((lo, min(hi, a)), (max(lo, b), hi)) if x[1] - x[0] >= 20]
        minutes = 0 if day in off else int(per_wd.get(WEEKDAYS[day.weekday()], daily))
        cap[day], free[day], blocks[day] = min(minutes, sum(hi - lo for lo, hi in slots)), slots, []

    def left(day) -> int:
        """Minutes that can still be planned on this day."""
        return min(cap[day], sum(hi - lo for lo, hi in free[day]))

    def place(day, minutes, whole=False) -> tuple:
        """Take up to `minutes` from the day's free time: (start, length), or None. whole: in one piece or not at all."""
        for n, (lo, hi) in enumerate(free[day]):
            take = min(minutes, hi - lo)
            if take < (minutes if whole else min(minutes, 20)):
                continue
            free[day][n:n + 1] = [(lo + take + BREAK, hi)] if hi - lo - take - BREAK >= 20 else []
            cap[day] -= take
            return lo, take
        return None

    def add(day, spot, course, label, **more):
        blocks[day].append({"course": course, "label": label, "mins": spot[1], "at": spot[0], **more})

    # The mock exam and the final review come first: they are never squeezed out by chapters
    for c in courses:
        before = [d for d in sorted(cap, reverse=True) if d < c["exam"] and cap[d] >= 20]
        c["reserved"] = []
        if before:
            c["reserved"].append((before[0], "FINAL", min(90, cap[before[0]]),
                                  "Final review: formula sheet, exam traps, weak points (the app's Dashboard shows them), early night"))
        else:
            warnings.append(f"{c['name']}: no study day left before the exam, so there is no final review.")
        need = c["duration"] + 30
        rest = [d for d in before[1:] if (c["exam"] - d).days <= 7] or before[1:]
        taken = {d for x in courses if x is not c for d, i, *_ in x.get("reserved", []) if i == "MOCK"}
        rest = [d for d in rest if any(hi - lo >= need for lo, hi in free[d])]
        fits = [d for d in rest if d not in taken and cap[d] >= need] or [d for d in rest if d not in taken]
        if fits:
            day = fits[0] if cap[fits[0]] >= need else max(fits, key=lambda d: cap[d])
            if cap[day] < need:
                warnings.append(f"{c['name']}: the mock exam needs {need} min in one go, more than you planned for {day}.")
                cap[day] = need
            c["reserved"].append((day, "MOCK", need,
                                  f"Timed mock exam ({c['duration']} min): in the app, Timed Tests -> written exam, then mark it with the scheme"))
        elif before:
            warnings.append(f"{c['name']}: no day before the exam has {need} free minutes in one piece, so there is no mock exam.")
    for day in sorted(cap):
        fixed = sorted((x for c in courses for x in [(i != "MOCK", c["name"], i, m, label) for d, i, m, label in c["reserved"] if d == day]))
        held = sum(x[3] for x in fixed)
        if left(day) - held >= review + (BREAK if held else 0) and cap[day] >= review + 20 and any(c["exam"] >= day for c in courses):
            spot = place(day, review)
            if spot:
                add(day, spot, "ALL", "Daily review in the Study Hub: due cards + a short mixed test")
        for final, name, tid, mins, label in fixed:
            if final:
                continue
            spot = place(day, mins, whole=True)
            if spot:
                add(day, spot, name, label, id=tid)
            else:
                warnings.append(f"{name}: no free {mins} min in one piece on {day} for the mock exam.")
        held = sum(x[3] for x in fixed if x[0])
        used = {}
        while left(day) - held - (BREAK if held else 0) >= 20:
            best, best_score = None, 0
            for c in courses:
                pending = [t for t in c["tasks"] if t["mins"] > 0]
                if not pending or c["exam"] <= day:
                    continue
                room = max(1, (c["exam"] - day).days - 1)
                score = (sum(t["mins"] for t in pending) / room + 1) / (1 + used.get(c["name"], 0))
                if score > best_score:
                    best, best_score = c, score
            if not best:
                break
            task = next(t for t in best["tasks"] if t["mins"] > 0)
            spot = place(day, min(task["mins"], left(day) - held - (BREAK if held else 0)))
            if not spot:
                break
            part = (" (continued)" if task.get("started") else "") + (" (part)" if spot[1] < task["mins"] else "")
            add(day, spot, best["name"], task["label"] + part, id=task["id"])
            best["late"] += day > best["exam"] - TD(days=4)
            task["mins"] -= spot[1]
            task["started"] = True
            used[best["name"]] = used.get(best["name"], 0) + 1
        for final, name, tid, mins, label in fixed:
            spot = place(day, mins) if final else None
            if spot:
                add(day, spot, name, label, id=tid)
        for c in courses:
            if c["exam"] == day:
                add(day, (c["at"], c["duration"]), c["name"], f"EXAM {c['name']}", exam=True)
        blocks[day].sort(key=lambda b: b["at"])

    def clock(m):
        return f"{m // 60 % 24:02d}:{m % 60:02d}"
    days = {}
    for day, bs in blocks.items():
        for b in bs:
            at = b.pop("at")
            b["start"], b["end"] = clock(at), clock(at + b["mins"])
            b["_from"] = datetime.datetime.combine(day, datetime.time()) + TD(minutes=at)
        if bs:
            days[day.isoformat()] = bs
    for c in courses:
        short = sum(t["mins"] for t in c["tasks"] if t["mins"] > 0)
        if short:
            warnings.append(f"{c['name']}: {short / 60:.1f} h of study did not fit before the exam on {c['exam']}. "
                            "Start earlier, add minutes per day, or drop chapters you already know (\"completed\").")
        if c["late"]:
            warnings.append(f"{c['name']}: {c['late']} block(s) land in the last 3 days before the exam, which are better kept for practice.")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Study Guides//Planner//EN", "CALSCALE:GREGORIAN", "X-WR-CALNAME:Study plan"]
    n = 0
    for iso, bs in days.items():
        for b in bs:
            n += 1
            begin = b.pop("_from")
            summary = (f"EXAM: {b['course']}" if b.get("exam")
                       else ("Study Hub review" if b["course"] == "ALL" else f"{b['course']} · {b.get('id', '')}"))
            ics += ["BEGIN:VEVENT", f"UID:{iso.replace('-', '')}-{n}@study-guides", f"DTSTAMP:{stamp}",
                    f"DTSTART:{begin:%Y%m%dT%H%M%S}", f"DTEND:{begin + TD(minutes=b['mins']):%Y%m%dT%H%M%S}",
                    ics_fold("SUMMARY:" + ics_escape(summary)), ics_fold("DESCRIPTION:" + ics_escape(b["label"])),
                    "END:VEVENT"]
    ics.append("END:VCALENDAR")
    pdir = WORKSPACE / "planner"
    pdir.mkdir(exist_ok=True)
    write_whole(pdir / "study-plan.json", json.dumps({"generated": D.today().isoformat(), "days": days}, ensure_ascii=False, indent=1))
    md = ["# Study plan", "", f"> Generated {D.today().isoformat()} from planner/exams.json. Run `guide.py schedule` again "
          "whenever things change; it plans from today, or from the `start` date in exams.json if that is later.", ""]
    if warnings:
        md += ["## Warnings", ""] + [f"- {w}" for w in warnings] + [""]
    md += ["## Exams", "", "| Course | Date | Days left (from start) |", "|---|---|---|"]
    md += [f"| {c['name']} | {c['exam'].isoformat()} {clock(c['at'])} | {(c['exam'] - start).days} |" for c in courses] + [""]
    for iso, bs in days.items():
        total = sum(b["mins"] for b in bs if not b.get("exam"))
        md += [f"### {WEEKDAYS[D.fromisoformat(iso).weekday()]} {iso} · {total} min", ""]
        for b in bs:
            who = "" if b["course"] == "ALL" else f"**{b['course']}** · "
            md.append(f"- {b['start']}-{b['end']} {who}{b['label']}" + ("" if b.get("exam") else f" ({b['mins']} min)"))
        md.append("")
    write_whole(pdir / "study-plan.md", "\n".join(md))
    (pdir / "study-plan.ics").write_text("\r\n".join(ics) + "\r\n", encoding="utf-8", newline="")
    print(f"Wrote planner/study-plan.md and planner/study-plan.ics ({n} events over {len(days)} days).")
    for w in warnings:
        print("WARNING " + w)
    return 0


# ---------- question quality: item-writing flaws and varied numeric drills ----------

ABOVE = re.compile(r"\b(all|none|both) of the above\b|\btoate (variantele|răspunsurile) de mai sus\b|\bniciuna (dintre|din) (variantele )?de mai sus\b", re.I)
ABSOLUTE = re.compile(r"\b(always|never|only|all|none|mereu|niciodată|întotdeauna|doar|numai)\b", re.I)


def item_flaws(q) -> list:
    """Rule-based checks for common multiple-choice item-writing flaws (cues that let a student
    guess without knowing): answer is the longest option, 'all/none of the above',
    absolute words only in distractors, a negative stem that is not emphasised."""
    opts = [str(o) for o in q["options"]]
    c = q["correct"]
    out = []
    lens = [len(re.sub(r"\$[^$]*\$", "xx", o)) for o in opts]
    others = [l for i, l in enumerate(lens) if i != c]
    if lens[c] > 25 and lens[c] >= 1.5 * max(others):
        out.append("the right option is much longer than the others (a guessing cue)")
    if any(ABOVE.search(o) for o in opts):
        out.append("avoid 'all/none of the above'")
    abs_wrong = sum(1 for i, o in enumerate(opts) if i != c and ABSOLUTE.search(o))
    if abs_wrong >= 2 and not ABSOLUTE.search(opts[c]):
        out.append("absolute words (always/never/only) appear only in wrong options (a guessing cue)")
    stem = str(q.get("question", ""))
    if re.search(r"\b(which|care)\b.*\b(not|except|nu|cu excepția)\b", stem, flags=re.I | re.S) and "**" not in stem:
        out.append("negative stem ('which is NOT…'): put the negation in bold, e.g. **NOT**")
    return out


def _round(x, digits=0):
    return round(x, int(digits))


def _items(args):
    return args[0] if len(args) == 1 and isinstance(args[0], list) else args


# name: (function, how many numbers it takes at most; None: any number of them, or one list)
SAFE_MATH = {"exp": (math.exp, 1), "sqrt": (math.sqrt, 1), "abs": (abs, 1), "ln": (math.log, 1), "log": (math.log, 2),
             "pow": (lambda x, y: x ** y, 2), "round": (_round, 2),
             "min": (lambda *a: min(_items(a)), None), "max": (lambda *a: max(_items(a)), None), "sum": (lambda *a: sum(_items(a)), None)}


def eval_expr(expr: str, values: dict) -> float:
    """Evaluate a drill formula: + - * / ** ( ) [ ], numbers, input names and exp, log, ln, sqrt, abs, pow, min, max,
    round, sum. It is worked out step by step and never run as Python. Keep in step with evalExpr in _system/app/app.js."""
    if len(expr) > 1000 or not re.fullmatch(r"[\w\s.+\-*/(),\[\]]*", expr) or re.search(r"(?<!\w)\d+[A-DF-Za-df-z_]", expr):
        raise ValueError("only + - * / ** ( ) [ ] , numbers, input names and math functions are allowed")

    def number(x) -> float:
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise ValueError("a number is missing")
        return float(x)

    def work(n):
        if isinstance(n, ast.Constant):
            return number(n.value)
        if isinstance(n, ast.Name):
            if n.id not in values:
                raise ValueError(f"unknown names: {n.id}")
            v = values[n.id]
            return [number(x) for x in v] if isinstance(v, list) else number(v)
        if isinstance(n, ast.List):
            return [number(work(x)) for x in n.elts]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            x = number(work(n.operand))
            return -x if isinstance(n.op, ast.USub) else x
        if isinstance(n, ast.BinOp):
            x, y = number(work(n.left)), number(work(n.right))
            if isinstance(n.op, ast.Add):
                return x + y
            if isinstance(n.op, ast.Sub):
                return x - y
            if isinstance(n.op, ast.Mult):
                return x * y
            if isinstance(n.op, ast.Div):
                return x / y
            if isinstance(n.op, ast.Pow):
                return number(x ** y)
        if isinstance(n, ast.Subscript):
            x, i = work(n.value), number(work(n.slice))
            if isinstance(x, list) and i == int(i):
                return x[int(i)]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in SAFE_MATH and not n.keywords:
            fn, most = SAFE_MATH[n.func.id]
            args = [work(x) for x in n.args]
            if args and (most is None or (len(args) <= most and all(isinstance(x, float) for x in args))):
                return number(fn(*args))
            raise ValueError(f"wrong use of {n.func.id}")
        raise ValueError("only + - * / ** ( ) [ ] , numbers, input names and math functions are allowed")

    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except (SyntaxError, MemoryError, RecursionError):
        raise ValueError("not a complete formula") from None
    return number(work(tree.body))


def check_numeric_expr(num) -> list:
    """numeric.expr must reproduce numeric.answer from numeric.inputs, and stay finite over
    numeric.vary ranges (including mixed min/max corners), so the app can serve fresh numbers."""
    import itertools
    import random
    out = []
    try:
        val = eval_expr(num["expr"], num.get("inputs", {}))
    except Exception as e:
        return [f"numeric.expr cannot be evaluated: {e}"]
    tol = num.get("tolerance", 0.01)
    if abs(val - num["answer"]) > max(tol, abs(num["answer"]) * 1e-6):
        out.append(f"numeric.expr gives {val:.6g} but numeric.answer is {num['answer']}")
    for name, rng in (num.get("vary") or {}).items():
        if name not in num.get("inputs", {}):
            out.append(f"numeric.vary.{name} is not an input")
        elif not (isinstance(rng, list) and len(rng) in (2, 3) and rng[0] < rng[1]):
            out.append(f"numeric.vary.{name} must be [min, max] or [min, max, step]")
    if not out and num.get("vary"):
        vary_items = list(num["vary"].items())
        combos = []
        if len(vary_items) <= 4:
            for bits in itertools.product((0, 1), repeat=len(vary_items)):
                vals = dict(num["inputs"])
                for (name, rng), b in zip(vary_items, bits):
                    vals[name] = rng[b]
                combos.append(vals)
        else:
            for b in (0, 1):
                vals = dict(num["inputs"])
                for name, rng in vary_items:
                    vals[name] = rng[b]
                combos.append(vals)
            rg = random.Random(42)
            for _ in range(16):
                vals = dict(num["inputs"])
                for name, rng in vary_items:
                    step = rng[2] if len(rng) == 3 and rng[2] else (1 if isinstance(rng[0], int) and isinstance(rng[1], int) else 0.01)
                    n = max(0, int((rng[1] - rng[0]) / step + 1e-9))
                    vals[name] = round(rng[0] + step * rg.randint(0, n), 6)
                combos.append(vals)
        for vals in combos:
            try:
                v = eval_expr(num["expr"], vals)
                if v != v or abs(v) == float("inf"):
                    raise ValueError
            except Exception:
                out.append(f"numeric.expr fails within numeric.vary range (inputs: {vals})")
                break
    return out


PLACEHOLDER = re.compile(r"\{\{([^{}|]+)(?:\|(%?)(\d*))?\}\}")


def filled_steps(q) -> str:
    """The worked steps of a drill with the stored numbers in place of the placeholders."""
    inputs = (q.get("numeric") or {}).get("inputs") or {}

    def number(m):
        try:
            v = eval_expr(m.group(1), inputs) * (100 if m.group(2) else 1)
        except Exception:
            return "0"  # check_steps reports it
        s = f"{v:.{int(m.group(3))}f}" if m.group(3) else f"{v:.6f}".rstrip("0").rstrip(".")
        return f"({s})" if v < 0 else s
    return "\n\n".join(PLACEHOLDER.sub(number, t) for t in q.get("steps") or [] if isinstance(t, str))


def check_steps(q) -> list:
    """The worked steps of a drill: every placeholder can be computed, for new numbers too, and the last one is the answer."""
    steps, num = q.get("steps"), q.get("numeric") or {}
    if steps is None:
        return []
    if not isinstance(steps, list) or not steps or any(not isinstance(x, str) or not x.strip() for x in steps):
        return ["'steps' must be a list of texts"]
    out, last = [], None
    inputs = num.get("inputs") or {}
    sets = [inputs] + [dict(inputs, **{k: r[i] for k, r in (num.get("vary") or {}).items()}) for i in (0, 1)]
    for text in steps:
        rest = PLACEHOLDER.sub("", text)
        if "{{" in re.sub(r"\\[A-Za-z]+\{\{", "", rest) and re.search(r"\{\{[^{}]*\}\}", rest):
            out.append("a {{placeholder}} in 'steps' is not written correctly: " + rest[max(0, rest.find("{{") - 10):][:60])
        for m in PLACEHOLDER.finditer(text):
            try:
                vals = [eval_expr(m.group(1), v) for v in sets]
                if any(v != v or abs(v) == float("inf") for v in vals):
                    raise ValueError("not a finite number")
                last = vals[0] * (100 if m.group(2) else 1)
            except Exception as e:
                out.append(f"steps: {m.group(0)} cannot be computed: {e}")
    if num.get("vary") and num.get("expr") and not out:
        if last is None:
            out.append("steps have no {{placeholders}}, so they would not match the new numbers the app draws")
        elif abs(last - num["answer"]) > max(num.get("tolerance", 0.01), abs(num["answer"]) * 1e-3):
            out.append(f"the last placeholder of 'steps' gives {last:.6g}, the answer is {num['answer']}")
    return out


# ---------- judge pass: a second model answers the questions blind ----------

def questions_mark(items) -> str:
    """Short fingerprint of the questions and their keys, to see later whether they changed after the blind check.
    A better explanation does not change the question, so only what the blind check looks at counts."""
    items = [[q.get(k) for k in ("id", "question", "options", "correct", "student_prompt")] +
             [{k: v for k, v in (q.get("numeric") or {}).items() if k in ("inputs", "answer", "tolerance")}] for q in items]
    return hashlib.sha256(json.dumps(items, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def judged_items(items) -> list:
    return [q for q in items if q.get("kind") == "mcq" or
            (q.get("kind") == "formula_drill" and q.get("drill_type") == "apply" and q.get("numeric"))]


def blind_check_state(course_dir: Path, plan, bank) -> str:
    """One line on which finished chapters were answered blind by a second model (guide.py judge)."""
    try:
        log = load_json(guide_dir(course_dir) / "judge-log.json") or {}
    except json.JSONDecodeError:
        log = {}
    done, stale, never = [], [], []
    for it in plan.get("items", []):
        qs = judged_items([q for q in bank if q.get("unit") == it.get("id")])
        if it.get("status") != "done" or not qs:
            continue
        rec = log.get(it["id"])
        (never if not rec else done if rec.get("checked") == questions_mark(qs) else stale).append(it["id"])
    return "; ".join(f"{label}: {', '.join(ids)}" for label, ids in
                     (("done", done), ("questions changed since", stale), ("not recorded", never)) if ids)


def cmd_judge(course_dir: Path, extra=()) -> int:
    """guide.py judge "<course>" C03
    No answers file yet: writes _guide/_build/judge-C03.md, the chapter's mcq and apply drills
    WITHOUT the key, for the question-checker subagent. After it writes
    _guide/_build/judge-C03.answers.json, run again to compare with the key."""
    if not extra:
        sys.exit('Usage: guide.py judge "<course>" <unit ID>')
    uid = extra[0].upper()
    gdir = guide_dir(course_dir)
    bank_path = gdir / "bank" / f"{uid}.json"
    if bank_path.exists():
        bank_items = (load_json(bank_path) or {}).get("items", [])
    else:
        bank_items = [q for q in (load_json(gdir / "question_bank.json") or {}).get("items", []) if q.get("unit") == uid]
    items = judged_items(bank_items)
    if not items:
        print(f"No mcq or apply drills in bank/{uid}.json.")
        return 1
    build = gdir / "_build"
    build.mkdir(parents=True, exist_ok=True)
    sheet, ans = build / f"judge-{uid}.md", build / f"judge-{uid}.answers.json"
    if not ans.exists():
        L = [f"# Blind check · {uid}", "",
             "Answer every question yourself, using only the chapter. Do not look at bank files.",
             f'Write `{ans.as_posix()}` as {{"<id>": {{"answer": "<letter, or the number>", '
             '"flag": "" | "ambiguous" | "two correct" | "not in chapter" | "error in question"}}}}.'.replace("}}}}", "}}"), ""]
        for q in items:
            if q["kind"] == "mcq":
                L += [f"## {q['id']}", "", q["question"], ""] + [f"{'ABCD'[i]}. {o}" for i, o in enumerate(q["options"])] + [""]
            else:
                L += [f"## {q['id']} (give a number)", "", q.get("student_prompt", ""),
                      "Inputs: " + json.dumps(q["numeric"].get("inputs", {}), ensure_ascii=False), ""]
        sheet.write_text("\n".join(L), encoding="utf-8")
        print(f"Wrote {sheet} ({len(items)} questions, ~{est_tokens(len(chr(10).join(L))):,} tokens). "
              f"Hand it to the question-checker subagent, then run this again.")
        return 0
    try:
        got = load_json(ans)
    except json.JSONDecodeError as e:
        print(f"{ans.name} is not valid JSON: {e}. Correct it, then run this again.")
        return 1
    got = {k: v if isinstance(v, dict) else {"answer": v} for k, v in got.items()} if isinstance(got, dict) else {}
    problems = 0
    for q in items:
        a = got.get(q["id"]) or {}
        given, flag = a.get("answer"), str(a.get("flag") or "").strip()
        if q["kind"] == "mcq":
            idx = "ABCD".index(given.strip()[0].upper()) if isinstance(given, str) and re.match(r"\s*[A-Da-d]\b", given) else given
            ok = idx == q["correct"]
            want = "ABCD"[q["correct"]]
        else:
            num = q["numeric"]
            try:
                given = float(re.sub(r"[\s,]|%$", "", given)) if isinstance(given, str) else float(given)
                ok = abs(given - num["answer"]) <= max(num.get("tolerance", 0.01), abs(num["answer"]) * 1e-6)
            except (TypeError, ValueError):
                ok = False
            want = num["answer"]
        if not ok or flag:
            problems += 1
            print(f"CHECK   {q['id']}: key {want}, blind answer {given!r}" + (f", flagged: {flag}" if flag else ""))
    print(f"Judge {uid}: {len(items) - problems}/{len(items)} agree with the key." +
          (" Fix or rewrite every CHECK line (the key, the question or the chapter), then delete the answers file." if problems else ""))
    log_path = gdir / "judge-log.json"
    try:
        log = load_json(log_path) or {}
    except json.JSONDecodeError:
        log = {}
    log[uid] = {"date": datetime.date.today().isoformat(), "questions": len(items), "agreed": len(items) - problems,
                "checked": questions_mark(items)}
    write_whole(log_path, json.dumps(log, ensure_ascii=False, indent=1) + "\n")
    if problems == 0 and ans.exists():
        ans.unlink()
        print(f"(removed {ans.name})")
    return 1 if problems else 0


# ---------- coverage: source pages the chapter never cites ----------

CITE = re.compile(r"\b(?:slides?|p\.|pp\.|pag\.|pagina|paginile|page|pages)\s*(\d+)(?:\s*[-–]\s*(\d+))?", re.I)


def cmd_coverage(course_dir: Path, extra=()) -> int:
    """Lists source pages with real content that a finished chapter never cites inline, so the
    agent checks only those pages for anything it missed (a page-coverage gate)."""
    plan = load_plan(course_dir)
    gdir = guide_dir(course_dir)
    index = load_json(gdir / "_text" / "index.json") or {}
    want = {x.upper() for x in extra}
    total = 0
    for it in plan.get("items", []):
        if it.get("kind") not in ("course", "seminar") or (want and it["id"] not in want):
            continue
        out = gdir / it.get("output", "")
        if not out.is_file():
            continue
        body = "\n".join(ln for ln in read_text(out).splitlines() if not ln.startswith(">") or "Source" not in ln and "Sursa" not in ln)
        cited = set()
        for a, b in CITE.findall(body):
            a, b = int(a), int(b or a)
            cited |= set(range(a, min(b, a + 60) + 1))
        for src in it.get("sources", []):
            e = index.get(src)
            if not e:
                continue
            text = read_text(gdir / "_text" / e["cache"])
            if e.get("kind") == "video":
                times = video.cited_times(body)
                gaps = [label for a, b, label, rest in video.sections_of(text)
                        if len(rest.strip()) >= 100 and not any(x < b and y >= a for x, y in times)]
                if gaps:
                    total += len(gaps)
                    print(f"{it['id']} · {src}: times never cited: {', '.join(gaps)}")
                continue
            pages = re.split(r"^## p\. ", text, flags=re.M)[1:]
            missing = []
            for chunk in pages:
                head, _, rest = chunk.partition("\n")
                m = re.match(r"(\d+)(?: = p\. (\d+))?", head)
                if not m or m.group(2):
                    continue
                n = int(m.group(1))
                if n not in cited and len(rest.strip()) >= 100:
                    missing.append(n)
            if missing:
                total += len(missing)
                print(f"{it['id']} · {src}: pages never cited: {', '.join(map(str, missing))}")
    if not total:
        print("Every content page is cited at least once.")
    else:
        print("Open only those pages in _text/. Add what matters (and cite it), or ignore admin/repeat pages.")
    return 0


# ---------- exam traps: every common mistake in one page ----------

def exam_traps_md(course_dir: Path, plan) -> str:
    gdir = guide_dir(course_dir)
    ro = (plan.get("language") or "").lower() == "ro"
    rows = []
    for it in plan.get("items", []):
        if it.get("kind") not in ("course", "seminar"):
            continue
        md = read_text(gdir / it.get("output", ""))
        for m in re.finditer(r"^>\s*\[!warning\][^\n]*\n((?:>[^\n]*\n?)+)", md, flags=re.M):
            head = md[m.start():m.start() + 80].lower()
            if "check" in head:
                continue
            lines = []
            for ln in m.group(1).splitlines():
                if re.match(r"^[>\s]*\[!", ln):     # the next callout starts here
                    break
                lines.append(ln.lstrip("> ").strip())
            txt = " ".join(lines).strip()
            if txt:
                rows.append((it["id"], txt))
    fdata = load_json(gdir / "formulas.json") or {"formulas": []}
    for f in fdata.get("formulas", []):
        cms = f.get("common_mistakes") or []
        if cms:
            rows.append((f.get("id"), cms[0]))
    seen, uniq = [], []
    for uid, txt in rows:
        key = re.sub(r"\W+", " ", txt.lower()).strip()
        if key and not any(key in k or k in key for k in seen):     # skip repeats, even when reworded shorter
            seen.append(key)
            uniq.append((uid, txt))
    if len(uniq) > 40:
        # Keep every chapter warning trap first, then trim formula traps evenly across units
        kept, per_unit = [], {}
        for uid, txt in uniq:
            if not str(uid).startswith("F-"):
                kept.append((uid, txt))
        for uid, txt in uniq:
            if len(kept) >= 40:
                break
            if str(uid).startswith("F-"):
                u = uid.split("-")[1] if "-" in uid else uid
                if per_unit.get(u, 0) < 3:
                    kept.append((uid, txt))
                    per_unit[u] = per_unit.get(u, 0) + 1
        uniq = kept
    if len(uniq) < 5:
        return ""
    title = "Capcane de examen · Exam traps" if ro else "Exam traps"
    note = ("Citește lista înainte de examen: fiecare rând este o greșeală pe care studenții o fac des."
            if ro else "Read this before the exam: each line is a mistake students often make.")
    cols = "| Unitate sau formulă | Capcană |" if ro else "| Chapter or formula | Trap |"
    names = {f.get("id"): f"**{_prose_table_safe(f.get('name', ''))}** ({f.get('unit', '')})" for f in fdata.get("formulas", [])}
    return "\n".join([f"# {title}", "", f"> {note}", "", cols, "|---|---|"] +
                     [f"| {names.get(uid, uid)} | {_prose_table_safe(txt)} |" for uid, txt in uniq]) + "\n"


# ---------- digest: what tests and the exam read instead of whole chapters ----------

TAKEAWAY_HEAD = re.compile(r"^##\s+.*(takeaway|trebuie s[aă] [sș]tii|key points|de re[tț]inut)", re.I | re.M)
ANSWER_LINE = re.compile(r"^\*\*(Answer|R[aă]spuns|Rezultat)[^*]*:\*\*\s*(.+)$", re.I | re.M)
EXERCISE_LINE = re.compile(r"^\*\*((E|V)\d+)\*\*[^\n]*", re.M)


def unit_digest(gdir: Path, it, by_formula) -> list:
    md = read_text(gdir / it.get("output", ""))
    L = [f"## {it['id']} · {it.get('title', '')}"]
    src = next((ln for ln in md.splitlines() if ln.startswith(">")), "")
    if src:
        L.append(src)
    m = TAKEAWAY_HEAD.search(md)
    if m:
        block = md[m.end():].split("\n## ", 1)[0]
        L += [ln for ln in block.splitlines() if ln.strip().startswith(("-", "*", "1", "2", "3", "4", "5", "6"))]
    fs = by_formula.get(it["id"], [])
    if fs:
        L.append("Formulas: " + "; ".join(f"{f.get('id')} {f.get('name', '')}" for f in fs))
    used = FORMULA_REF.findall(md)
    other = sorted({x for x in used if not x.startswith(f"F-{it['id']}-")})
    if other:
        L.append("Also uses: " + ", ".join(other))
    heads = [(h.start(), h.group(1).strip()) for h in re.finditer(r"^#{2,3}\s+(.+)$", md, flags=re.M)]
    solved = []
    for a in ANSWER_LINE.finditer(md):
        head = [t for pos, t in heads if pos < a.start()]
        solved.append(f"- {head[-1] if head else 'Example'} → {a.group(2).strip()[:140]}")
    if solved:
        L.append("Solved in the guide (do not reuse):")
        L += solved
    tries = [x.group(0)[:150] for x in EXERCISE_LINE.finditer(md)]
    if tries:
        L.append("Exercises to try already in the guide:")
        L += [f"- {t}" for t in tries]
    bank_path = gdir / "bank" / f"{it['id']}.json"
    if bank_path.exists():
        bank_items = (load_json(bank_path) or {}).get("items", [])
    else:
        bank_items = [q for q in (load_json(gdir / "question_bank.json") or {}).get("items", []) if q.get("unit") == it["id"]]
    stems = [q.get("question") or q.get("student_prompt") or "" for q in bank_items
             if q.get("kind") == "mcq" or q.get("drill_type") == "apply"]
    if stems:
        L.append("App questions already used:")
        L += ["- " + re.sub(r"\s+", " ", q)[:110] for q in stems]
    return L + [""]


def cmd_digest(course_dir: Path, extra=()) -> int:
    """Compact digest of finished units for writing tests and the exam model: key takeaways,
    formula IDs, solved exercises with their answers, and questions already used. Reading this
    replaces reading the full chapters (often 5-10x fewer tokens)."""
    plan = load_plan(course_dir)
    gdir = guide_dir(course_dir)
    merge_parts(course_dir)
    fdata = load_json(gdir / "formulas.json") or {"formulas": []}
    by_formula = {}
    for f in fdata.get("formulas", []):
        by_formula.setdefault(f.get("unit"), []).append(f)
    units = [it for it in plan.get("items", []) if it.get("kind") in ("course", "seminar")]
    want = [x.upper() for x in extra]
    if not want or "ALL" in want:
        chosen = units
    else:
        chosen = [it for it in units if it["id"] in want]
        missing = [w for w in want if w not in {it["id"] for it in units}]
        if missing:
            print("Unknown unit IDs: " + ", ".join(missing))
    chosen = [it for it in chosen if (gdir / it.get("output", "")).is_file()]
    if not chosen:
        print("No finished units to digest.")
        return 1
    L = [f"# Digest · {plan.get('course')} · {', '.join(it['id'] for it in chosen)}", "",
         "> Generated by guide.py digest. Write tests and the exam from this, not from the unit files.", ""]
    for it in chosen:
        L += unit_digest(gdir, it, by_formula)
    text = "\n".join(L)
    out = gdir / "_build" / "digest.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    full = sum(est_tokens(len(read_text(gdir / it["output"]))) for it in chosen)
    print(text)
    print(f"\n(~{est_tokens(len(text)):,} tokens instead of ~{full:,} for the full chapters; saved to {out})")
    return 0


# ---------- commands ----------

def cmd_status(course_dir: Path) -> int:
    plan = load_plan(course_dir)
    gdir = guide_dir(course_dir)
    wpp = plan.get("words_per_page", 450)
    items = plan.get("items", [])
    print(f"Course: {plan.get('course')} | language: {plan.get('language')} | "
          f"approved: {plan.get('approved')}")
    print(f"{'ID':<11}{'kind':<11}{'status':<12}{'budget':>7}{'actual':>8}  title")
    budget_total = actual_total = 0.0
    next_item = None
    drift = []
    for it in items:
        out = gdir / it.get("output", "")
        actual = item_pages(gdir, it, wpp) if out.is_file() else 0.0
        if it.get("status") == "pending" and out.is_file() and read_text(out).strip():
            drift.append(f"{it.get('id')} ({it.get('output')})")
        budget_total += float(it.get("pages", 0))
        actual_total += actual
        if next_item is None and it.get("status") != "done":
            next_item = it
        print(f"{it.get('id', '?'):<11}{it.get('kind', '?'):<11}{it.get('status', '?'):<12}"
              f"{it.get('pages', 0):>7}{actual:>8.1f}  {it.get('title', '')}")
    if actual_total:
        actual_total += COVER_PAGES
    print(f"{'TOTAL':<34}{budget_total:>7.0f}{actual_total:>8.1f}")
    if budget_total > page_limit(plan):
        print(f"WARNING: planned budget {budget_total:.0f} > {page_limit(plan):.0f} pages.")
    if drift:
        print("WARNING: marked pending in plan.json but output file already exists: " + ", ".join(drift))
    if plan.get("could_not_read"):
        print("Could not read: " + ", ".join(plan["could_not_read"]))
    print(f"Next: {next_item['id']} - {next_item.get('title', '')}" if next_item
          else "All items done. Run 'assemble' if you have not yet.")
    return 0


def _unit_arg(extra=()) -> str:
    """Return an optional unit ID from extra (supports 'C03' or ['--unit', 'C03'])."""
    args = [a for a in (extra or ()) if a]
    if not args:
        return ""
    if args[0] == "--unit" and len(args) >= 2:
        return args[1].upper()
    return args[0].upper() if not args[0].startswith("-") else ""


def cmd_next(course_dir: Path, extra=()) -> int:
    """Print a compact JSON manifest for the next item to write (saves reading the full plan.json)."""
    plan = load_plan(course_dir)
    if not plan.get("approved"):
        print("NOT APPROVED: run /study-plan and get approval first.")
        return 1
    gdir = guide_dir(course_dir)
    index = load_json(gdir / "_text" / "index.json") or {}
    items = plan.get("items", [])
    if extra:
        item = next((it for it in items if str(it.get("id", "")).upper() == extra[0].upper()), None)
        if item is None:
            sys.exit(f"No item '{extra[0]}' in plan.json")
    else:
        item = next((it for it in items if it.get("status") == "in_progress"), None)
        if item is None:
            item = next((it for it in items if it.get("status") == "pending"), None)
    if item is None:
        print("ALL DONE")
        return 0
    caches = []
    for src in item.get("sources", []) or []:
        e = index.get(src)
        caches.append(f"_guide/_text/{e['cache']}" if e and e.get("cache") else f"{src}: missing — run extract")
    payload = {
        "course": plan.get("course", course_dir.name),
        "language": plan.get("language", "en"),
        "item": item,
        "text_cache": caches,
        "remaining": sum(1 for it in items if it.get("status") != "done"),
    }
    if plan.get("exam_focus"):
        payload["exam_focus"] = plan["exam_focus"]
    if item.get("kind") == "exam" and plan.get("exam_format"):
        payload["exam_format"] = plan["exam_format"]
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def cmd_set_status(course_dir: Path, extra=()) -> int:
    """Update a single item's status in plan.json without loading the whole file into an agent."""
    if len(extra) < 2:
        sys.exit('Usage: guide.py set-status "<course>" <ID> <pending|in_progress|done>')
    uid, new_status = extra[0].upper(), extra[1].lower()
    if new_status not in STATUSES:
        sys.exit(f"Bad status '{new_status}'. Expected one of: {', '.join(sorted(STATUSES))}")
    plan_path = guide_dir(course_dir) / "plan.json"
    plan = load_plan(course_dir)
    for it in plan.get("items", []):
        if str(it.get("id", "")).upper() == uid:
            old = it.get("status", "?")
            it["status"] = new_status
            write_whole(plan_path, json.dumps(plan, ensure_ascii=False, indent=2) + "\n")
            print(f"{uid}: {old} -> {new_status}")
            return 0
    sys.exit(f"Item '{uid}' not found in plan.json.")


def cmd_finish(course_dir: Path, extra=()) -> int:
    """Scoped validate + coverage + pages + mark done + commit in one call. Refuses a missing or too long item."""
    if not extra:
        sys.exit('Usage: guide.py finish "<course>" <ID>')
    uid = extra[0].upper()
    plan = load_plan(course_dir)
    items = plan.get("items", [])
    it = next((x for x in items if str(x.get("id", "")).upper() == uid), None)
    if it is None:
        sys.exit(f"Item '{uid}' not found in plan.json.")
    text = read_text(guide_dir(course_dir) / it.get("output", "")).strip()
    if not text:
        print(f"Finish aborted: {it.get('output')} does not exist or is empty. Write {uid} first.")
        return 1
    if cmd_validate(course_dir, extra=[uid]):
        print("Finish aborted: fix validation errors first.")
        return 1
    if it.get("kind") in ("course", "seminar"):
        cmd_coverage(course_dir, extra=[uid])
    cmd_pages(course_dir, extra=[uid])
    pages = estimate_pages(text, plan.get("words_per_page", 450))
    if over_budget(it, pages) and "--over" not in extra:
        print(f"Finish aborted: {uid} is about {pages:.1f} pages, its budget is {float(it['pages']):g} (+15% at most). Cut repetition, "
              f"never solved steps, and run finish again. If nothing can go, accept the length: finish \"{course_dir}\" {uid} --over")
        return 1
    cmd_set_status(course_dir, extra=[uid, "done"])
    if cmd_commit(course_dir, extra=[uid, "done"]):
        print(f"WARNING {uid} is done, but it has no undo point (reason above). Tell the student.")
    nxt = next((x for x in items if str(x.get("id", "")).upper() != uid and x.get("status") != "done"), None)
    print(f"Next: {nxt['id']} - {nxt.get('title', '')}" if nxt else "All items done -> run guide.py export")
    return 0


# How a drill's text states a number. Keep in step with numbersIn, readNumber and varyPlan in _system/app/app.js.
NUMBER = re.compile(r"(?<![\w.,\-])(\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*)(\s?\\?%)?(?![\w]*[-_]\d)")
NOT_DATA = re.compile(r"`F-[^`]*`|\bF-[A-Z]+\d*-\d+|\(e\.g\.[^)]*\)|\b\d+(?:[- ])(?:decimals?|decimal places|day year|day)\b|\bout of 10\b")


def number_readings(tok: str, pct: bool) -> list:
    t = re.sub(r"\s", "", tok)
    vals = []
    for text in (t.replace(",", ""), t.replace(".", "").replace(",", ".") if "," in t else t.replace(".", "")):
        try:
            vals.append(float(text))
        except ValueError:
            pass
    return vals + ([v / 100 for v in vals] if pct else [])


def drill_text_problem(q) -> str:
    """The app draws new numbers for a varied drill and writes them into its text. Says why it could not, or ""."""
    num, text = q.get("numeric") or {}, str(q.get("student_prompt") or "")
    if not num.get("expr") or not num.get("vary") or num.get("free_text"):
        return ""
    hidden = NOT_DATA.sub(lambda m: re.sub(r"\d", "x", m.group()), text)
    toks = [(m.start(1), number_readings(m.group(1), bool(m.group(2)))) for m in NUMBER.finditer(hidden)]
    inputs = {k: v for k, v in num.get("inputs", {}).items() if isinstance(v, (int, float))}
    hits = {k: {at for at, vals in toks if any(abs(x - v) <= max(1e-9, abs(v) * 1e-9) for x in vals)} for k, v in inputs.items()}
    missing = [k for k in num["vary"] if not hits.get(k)]
    for k in num["vary"]:
        clash = [o for o in inputs if o != k and hits.get(k, set()) & hits[o]]
        if clash:
            return f"the text states {k} and {clash[0]} with the same number, so the app cannot tell which one to change: use different values"
    if missing and len(toks) > len(set().union(*hits.values()) if hits else set()):
        return (f"the text states numbers, but not {', '.join(missing)} as in numeric.inputs, so they would contradict the new ones. "
                "Write every varied input in the text with its value")
    return ""


SOURCE_PAGE = re.compile(r"\b(?:slides?|pp?\.|pag\.|paginile|pagina|pages?)\s*(\d+)(?:\s*[-–]\s*(\d+))?", re.I)


def page_problems(text: str, index: dict, sources) -> list:
    """Cited pages that the cited file does not have. Only citations whose file is certain are judged."""
    out = []
    names = sorted((n for n, e in index.items() if e.get("pages")), key=len, reverse=True)
    for line in text.splitlines():
        here = [n for n in names if Path(n).name in line or (len(Path(n).stem) > 5 and Path(n).stem in line)]
        here = [n for n in here if not any(n != o and Path(n).stem in Path(o).stem for o in here)]
        if len(here) == 1:
            last, what = index[here[0]]["pages"], Path(here[0]).name
        elif not here and len(sources) == 1 and index.get(sources[0], {}).get("pages") and re.search(r"(Source|Surs[aă])\s*:", line):
            last, what = index[sources[0]]["pages"], Path(sources[0]).name
        else:
            continue
        for a, b in SOURCE_PAGE.findall(line.split(what)[-1]):
            page = int(b or a)
            if page > last:
                out.append(f"cites page/slide {page} of {what}, which has {last}")
    films = {n: e for n, e in index.items() if e.get("kind") == "video"}
    for line in text.splitlines() if films else ():
        here = [n for n in films if n.replace(video.LINK_SUFFIX, "") in line]
        here = [n for n in here if not any(n != o and n.replace(video.LINK_SUFFIX, "") in o for o in here)]
        if len(here) == 1:
            name = here[0].replace(video.LINK_SUFFIX, "")
            late = [b for _, b in video.cited_times(line.split(name)[-1]) if b > films[here[0]]["seconds"] + 2]
            if late:
                out.append(f"cites {video.clock(late[0])} of {name}, which is {video.clock(films[here[0]]['seconds'])} long")
    return out


def render_problems(course_dir: Path, texts: list):
    """Draw every formula and text with the renderer of the PDF and the app. Returns [(where, problem)], or None without a browser."""
    browser = find_browser()
    if not browser:
        return None
    build = guide_dir(course_dir) / "_build" / "check"
    copy_assets(build)
    shutil.copy2(SYSTEM_DIR / "lib" / "check.js", build / "assets" / "check.js")
    page = build / "check.html"
    page.write_text('<!DOCTYPE html><meta charset="utf-8"><script src="assets/katex/katex.min.js"></script>'
                    '<script src="assets/marked/marked.min.js"></script><script src="assets/mdrender.js"></script>'
                    f'<pre id="out"></pre><script>window.CHECK = {script_json(texts)};</script><script src="assets/check.js"></script>',
                    encoding="utf-8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        args = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", f"--user-data-dir={profile}",
                "--virtual-time-budget=60000", "--dump-dom", page.resolve().as_uri()]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            args.insert(1, "--no-sandbox")
        try:
            dom = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=120).stdout.decode("utf-8", "replace")
        except (subprocess.TimeoutExpired, OSError):
            return None
    m = re.search(r'<pre id="out">(.*?)</pre>', dom, re.S)
    try:
        return [tuple(x) for x in json.loads(html.unescape(m.group(1)))] if m else None
    except json.JSONDecodeError:
        return None


def app_texts(where: str, obj, key: str = "") -> list:
    """Every text of a formula or question that the app shows, as (where, "tex" or "md", text)."""
    if isinstance(obj, str):
        if key in ("id", "unit", "source", "formula_id", "formula_ids", "related", "drill_type", "kind", "expr", "topic") or not obj.strip():
            return []
        return [(where, "tex" if key in ("latex", "symbol", "part") else "md", obj)]
    if isinstance(obj, list):
        return [t for x in obj for t in app_texts(where, x, key)]
    if isinstance(obj, dict):
        return [t for k, x in obj.items() for t in app_texts(where, x, k)]
    return []


def cmd_validate(course_dir: Path, extra=()) -> int:
    unit_filter = _unit_arg(extra)
    gdir = guide_dir(course_dir)
    plan = load_plan(course_dir)
    errors, warnings = merge_parts(course_dir)
    E, W = errors.append, warnings.append

    # plan.json
    items = plan.get("items", [])
    ids = [it.get("id") for it in items]
    for key in ("course", "language", "approved", "page_budget", "items"):
        if key not in plan:
            E(f"plan.json: missing '{key}'")
    if file_title(plan.get("course", "")) != plan.get("course", ""):
        W(f"plan.json: the course title '{plan.get('course')}' has characters that file names cannot hold; the files will be called "
          f"'{file_title(plan.get('course', ''))}'")
    if len(ids) != len(set(ids)):
        E("plan.json: duplicate item IDs")
    for it in items:
        iid = it.get("id", "?")
        if not ITEM_ID.match(str(iid)):
            E(f"plan.json: bad item id '{iid}'")
        if it.get("kind") not in KINDS:
            E(f"plan.json {iid}: bad kind '{it.get('kind')}'")
        if it.get("status") not in STATUSES:
            E(f"plan.json {iid}: bad status '{it.get('status')}'")
        for key in ("title", "output", "pages"):
            if key not in it:
                E(f"plan.json {iid}: missing '{key}'")
        for src in it.get("sources", []):
            if not (course_dir / src).exists() and not (load_json(gdir / "_text" / "index.json") or {}).get(src, {}).get("url"):
                E(f"plan.json {iid}: source file not found: {src}")
        for cov in it.get("covers", []):
            if cov not in ids:
                E(f"plan.json {iid}: covers unknown item {cov}")
        if it.get("status") == "done" and not (gdir / it.get("output", "")).is_file():
            E(f"plan.json {iid}: marked done but {it.get('output')} does not exist")
        if it.get("status") == "pending" and (gdir / it.get("output", "")).is_file() and read_text(gdir / it.get("output", "")).strip():
            W(f"plan.json {iid}: marked pending but {it.get('output')} already exists")
    if "CHEATSHEET" not in ids:
        W("plan.json: no CHEATSHEET item")
    if "EXAM" not in ids:
        W("plan.json: no EXAM item")
    if sum(float(it.get("pages", 0)) for it in items) > page_limit(plan):
        W(f"plan.json: item budgets add up to more than page_limit ({page_limit(plan):.0f})")
    unit_ids = {i for i in ids if i and i[0] in "CS" and i != "CHEATSHEET"}

    # formulas.json
    formulas = {}
    fdata = None
    try:
        fdata = load_json(gdir / "formulas.json")
    except json.JSONDecodeError as e:
        E(f"formulas.json is not valid JSON: {e}")
    if fdata is not None:
        for f in fdata.get("formulas", []):
            fid = f.get("id", "?")
            if not FORMULA_ID.match(str(fid)):
                E(f"formulas.json: bad id '{fid}' (expected F-C03-01)")
            if fid in formulas:
                E(f"formulas.json: duplicate id {fid}")
            formulas[fid] = f
            for key in ("name", "latex", "variables", "when_to_use", "unit", "source"):
                if not f.get(key):
                    E(f"formulas.json {fid}: missing '{key}'")
            if "$" in str(f.get("latex", "")):
                E(f"formulas.json {fid}: latex must not contain $ signs")
            for v in f.get("variables", []) or []:
                if not isinstance(v, dict) or not v.get("symbol") or not v.get("meaning"):
                    E(f"formulas.json {fid}: every variable needs symbol and meaning")
                elif FORMULA_REF.search(str(v["meaning"])):
                    W(f"formulas.json {fid}: the meaning of {v['symbol']} has a formula ID, which the student would see: use the formula's name")
            if f.get("unit") and f["unit"] not in unit_ids:
                W(f"formulas.json {fid}: unit '{f['unit']}' is not a lecture/seminar in plan")
            if not f.get("common_mistakes"):
                W(f"formulas.json {fid}: no common_mistakes")
            mem = f.get("memory") or {}
            if not isinstance(mem, dict):
                E(f"formulas.json {fid}: 'memory' must be an object")
                mem = {}
            for key in ("derivation", "chunks"):
                if mem.get(key) and not isinstance(mem[key], list):
                    E(f"formulas.json {fid}: memory.{key} must be a list, one entry per step" if key == "derivation"
                      else f"formulas.json {fid}: memory.chunks must be a list")
            n_aids = sum(1 for k in MEMORY_AIDS if mem.get(k))
            if n_aids < 3:
                W(f"formulas.json {fid}: only {n_aids} memory aid(s); write at least 3 of {', '.join(MEMORY_AIDS)}")
            for ch in mem.get("chunks") if isinstance(mem.get("chunks"), list) else []:
                if not isinstance(ch, dict) or not ch.get("part") or not ch.get("meaning"):
                    E(f"formulas.json {fid}: each memory.chunks entry needs 'part' and 'meaning'")
        for fid, f in formulas.items():
            for rel in f.get("related", []):
                if rel not in formulas:
                    W(f"formulas.json {fid}: related id {rel} not found")

    # analogies (PDF only)
    analogies, problems = load_analogies(course_dir)
    errors += problems
    for fid, a in analogies.items():
        if fid not in formulas:
            E(f"analogies: {fid} is not in formulas.json")
        for key, text in a.items():
            if len(text.split()) > ANALOGY_WORDS:
                W(f"analogies {fid}: {key} is longer than {ANALOGY_WORDS} words")
    for u in sorted({f.get("unit") or "" for fid, f in formulas.items() if fid not in analogies}):
        gone = [fid for fid, f in formulas.items() if (f.get("unit") or "") == u and fid not in analogies]
        W(f"{u}: no simple breakdown with an analogy for {', '.join(gone)} (analogies/{u}.json)")

    # question_bank.json
    qdata = None
    try:
        qdata = load_json(gdir / "question_bank.json")
    except json.JSONDecodeError as e:
        E(f"question_bank.json is not valid JSON: {e}")
    drilled = set()
    if qdata is not None:
        if qdata.get("version") != 1:
            E("question_bank.json: 'version' must be 1")
        seen = set()
        pos_by_unit = {}
        for q in qdata.get("items", []):
            qid = q.get("id", "?")
            if not QUESTION_ID.match(str(qid)):
                E(f"question_bank.json: bad id '{qid}' (expected Q-C03-F01 or Q-C03-D01)")
            if qid in seen:
                E(f"question_bank.json: duplicate id {qid}")
            seen.add(qid)
            kind = q.get("kind")
            if kind not in QUESTION_LETTER:
                E(f"question_bank.json {qid}: kind must be one of {sorted(QUESTION_LETTER)}")
                continue
            m = QUESTION_ID.match(str(qid))
            if m and m.group(1) != QUESTION_LETTER[kind]:
                E(f"question_bank.json {qid}: a {kind} id must use the letter {QUESTION_LETTER[kind]} (Q-C03-{QUESTION_LETTER[kind]}01)")
            needed = {
                "feynman": ("unit", "concept", "student_prompt", "must_cover", "source"),
                "formula_drill": ("unit", "formula_id", "drill_type", "student_prompt", "source"),
                "mcq": ("unit", "question", "options", "correct", "explanation", "source"),
                "recall": ("unit", "front", "back", "source"),
            }[kind]
            for key in needed:
                if key not in q or q[key] in ("", [], None):
                    E(f"question_bank.json {qid}: missing '{key}'")
            if "difficulty" in q and q.get("difficulty") not in (1, 2, 3):
                E(f"question_bank.json {qid}: difficulty must be 1, 2 or 3")
            if q.get("unit") and q["unit"] not in unit_ids:
                W(f"question_bank.json {qid}: unit '{q['unit']}' not in plan")
            if kind == "feynman" and len(q.get("must_cover", [])) < 3:
                E(f"question_bank.json {qid}: feynman must_cover needs at least 3 points")
            elif kind == "formula_drill":
                fid = q.get("formula_id")
                if fid and fdata is not None and fid not in formulas:
                    E(f"question_bank.json {qid}: formula_id {fid} not in formulas.json")
                drilled.add(fid)
                if q.get("drill_type") not in DRILL_TYPES:
                    E(f"question_bank.json {qid}: drill_type must be one of {sorted(DRILL_TYPES)}")
                if q.get("drill_type") == "apply":
                    num = q.get("numeric") or {}
                    if "inputs" not in num or not isinstance(num.get("answer"), (int, float)):
                        E(f"question_bank.json {qid}: 'apply' drill needs numeric.inputs and a numeric answer")
                    elif num.get("expr"):
                        for msg in check_numeric_expr(num):
                            E(f"question_bank.json {qid}: {msg}")
                        msg = drill_text_problem(q)
                        if msg:
                            W(f"question_bank.json {qid}: no fresh numbers in the app: {msg}")
                    for msg in check_steps(q):
                        E(f"question_bank.json {qid}: {msg}")
                    if not q.get("steps"):
                        W(f"question_bank.json {qid}: no worked 'steps' (_system/worked-steps.md)")
                elif not q.get("expected_answer"):
                    W(f"question_bank.json {qid}: drill has no expected_answer")
            elif kind == "mcq":
                opts = q.get("options") if isinstance(q.get("options"), list) else []
                if any(not isinstance(o, str) for o in opts):
                    E(f"question_bank.json {qid}: write every option as text, in quotes (also numbers)")
                opts = [str(o) for o in opts]
                if len(opts) != 4:
                    E(f"question_bank.json {qid}: mcq needs exactly 4 options")
                elif len(set(o.strip() for o in opts)) != 4:
                    E(f"question_bank.json {qid}: mcq options must be distinct")
                if q.get("correct") not in (0, 1, 2, 3):
                    E(f"question_bank.json {qid}: 'correct' must be 0-3")
                for fid in q.get("formula_ids", []) or []:
                    if fdata is not None and fid not in formulas:
                        E(f"question_bank.json {qid}: formula id {fid} not in formulas.json")
                if len(opts) == 4 and q.get("correct") in (0, 1, 2, 3) and q.get("question"):
                    for msg in item_flaws(q):
                        W(f"question_bank.json {qid}: {msg}")
                    pos_by_unit.setdefault(q.get("unit"), []).append(q["correct"])
        for u, pos in pos_by_unit.items():
            if len(pos) >= 4 and len(set(pos)) == 1:
                W(f"{u}: every mcq has the right answer in position {pos[0]}; vary 'correct'")
        counts = {}
        for q in qdata.get("items", []):
            counts.setdefault(q.get("unit"), {}).setdefault(q.get("kind"), 0)
            counts[q.get("unit")][q.get("kind")] += 1
        for it in items:
            if it.get("kind") in ("course", "seminar") and it.get("status") == "done":
                c = counts.get(it["id"], {})
                if c.get("mcq", 0) < 4:
                    W(f"{it['id']}: only {c.get('mcq', 0)} mcq item(s) for the app (aim for 8-12 lecture / 10-15 seminar)")
                if c.get("recall", 0) < 4:
                    W(f"{it['id']}: only {c.get('recall', 0)} recall card(s) for the app (aim for 8-12 lecture / 6-10 seminar)")
                if it["kind"] == "seminar" and not c.get("formula_drill") and FORMULA_REF.search(read_text(gdir / it.get("output", ""))):
                    W(f"{it['id']}: no formula drills, though the seminar uses formulas (drills may use the formulas of its lecture)")
                if it["kind"] == "course" and c.get("feynman", 0) < 2:
                    W(f"{it['id']}: only {c.get('feynman', 0)} feynman item(s) (aim for 3-5)")
    for fid in formulas:
        if qdata is not None and fid not in drilled:
            W(f"{fid}: no formula_drill in question_bank.json")

    # markdown units
    referenced = set()
    index = load_json(gdir / "_text" / "index.json") or {}
    flags = 0
    for it in items:
        out = gdir / it.get("output", "")
        if not out.is_file():
            continue
        md = read_text(out)
        refs = set(FORMULA_REF.findall(md))
        referenced |= refs
        for ref in sorted(refs):
            if ref not in formulas:
                E(f"{it.get('output')}: uses {ref}, which is not in formulas.json")
        if it.get("kind") in ("course", "seminar"):
            head = "\n".join(md.splitlines()[:6])
            if not re.search(r"(Source|Sursa|Sursă)\s*:", head):
                W(f"{it.get('output')}: no 'Source:' line under the heading")
            for msg in page_problems(md, index, it.get("sources") or []):
                E(f"{it.get('output')}: {msg}")
        if md.count("$$") % 2:
            E(f"{it.get('output')}: unbalanced $$ (odd count)")
        if not unit_filter or it.get("id") == unit_filter:
            for msg in arith.arithmetic_problems(md):
                W(f"{it.get('output')}: calculation to look at: {msg}")
        flags += md.count("[!warning] Check")
    for fid in formulas:
        if fid not in referenced:
            W(f"{fid}: in formulas.json but not referenced in any unit")

    sources_of = {it.get("id"): it.get("sources") or [] for it in items}
    for name, entries in (("formulas.json", formulas.values()), ("question_bank.json", (qdata or {}).get("items", []))):
        for x in entries:
            for msg in page_problems(str(x.get("source") or ""), index, sources_of.get(x.get("unit"), [])):
                W(f"{name} {x.get('id')}: {msg}")

    # what the PDF and the app would show broken
    texts = []
    for it in items:
        # the cheat sheet is written from formulas.json, which is checked below
        if it.get("kind") != "cheatsheet" and it.get("output") != "cheatsheet.md" and (gdir / it.get("output", "")).is_file() \
                and (not unit_filter or it.get("id") == unit_filter):
            texts.append((it.get("output"), "md", show_formulas(read_text(gdir / it["output"]), formulas)))
    for name, entries in (("formulas.json", formulas.values()), ("question_bank.json", (qdata or {}).get("items", []))):
        for x in entries:
            if not unit_filter or x.get("unit") == unit_filter:
                texts += app_texts(f"{name} {x.get('id')}", dict(x, steps=[filled_steps(x)]) if x.get("steps") else x)
                for msg in arith.arithmetic_problems(str(x.get("explanation") or "") + "\n\n" + filled_steps(x)):
                    W(f"{name} {x.get('id')}: calculation to look at: {msg}")
    for fid, a in analogies.items():
        if not unit_filter or (formulas.get(fid) or {}).get("unit") == unit_filter:
            texts += [(f"analogies {fid}", "md", t) for t in a.values()]
    drawn = render_problems(course_dir, texts) if texts else []
    for where, msg in drawn or []:
        E(f"{where}: {msg}")

    def elsewhere(msg):
        """Is the message about another chapter than the one asked for? Then it does not stop that chapter."""
        if not unit_filter or re.search(rf"(?<![A-Za-z0-9]){re.escape(unit_filter)}(?![A-Za-z0-9])", msg):
            return False
        return bool(re.search(r"(?<![A-Za-z0-9])(?:[CS]\d{2}|T\d+|EXAM|CHEATSHEET)(?![A-Za-z0-9])", msg)) or None
    other_e = [m for m in errors if elsewhere(m)]
    errors = [m for m in errors if not elsewhere(m)]
    other_w = [m for m in warnings if elsewhere(m) is not False]
    for msg in errors:
        print("ERROR   " + msg)
    for msg in warnings:
        if msg not in other_w:
            print("WARNING " + msg)
    if other_e or other_w:
        print(f"(+{len(other_e)} error(s) and {len(other_w)} warning(s) in other units)")
    if drawn is None:
        print("INFO    no Edge or Chrome found: formulas were not test-drawn")
    checked = blind_check_state(course_dir, plan, (qdata or {}).get("items", []))
    if checked and not unit_filter:
        print(f"INFO    blind check of the questions: {checked}")
    if flags:
        print(f"INFO    {flags} '[!warning] Check' flag(s) need the student's attention")
    print(f"Result: {len(errors)} error(s), {len(warnings)} warning(s), "
          f"{len(formulas)} formula(s), {len(qdata.get('items', [])) if qdata else 0} question(s)")
    return 1 if errors else 0


def cmd_pages(course_dir: Path, extra=()) -> int:
    unit_filter = _unit_arg(extra)
    plan = load_plan(course_dir)
    gdir = guide_dir(course_dir)
    wpp = plan.get("words_per_page", 450)
    total = 0.0
    print(f"{'ID':<11}{'budget':>7}{'actual':>8}  note")
    for it in plan.get("items", []):
        out = gdir / it.get("output", "")
        if not out.is_file():
            continue
        actual = item_pages(gdir, it, wpp)
        total += actual
        budget = float(it.get("pages", 0))
        own = estimate_pages(read_text(out), wpp)      # printed extras (formula sheet, simple words) do not count here
        note = f"over its estimate by >15%: fine if it is explanation, cut repetition (the text alone is {own:.1f})" if over_budget(it, own) else ""
        if not unit_filter or str(it.get("id", "")).upper() == unit_filter:
            print(f"{it.get('id', '?'):<11}{budget:>7g}{actual:>8.1f}  {note}")
    if total:
        traps = estimate_pages(read_text(gdir / "exam-traps.md"), wpp)
        if traps and not unit_filter:
            print(f"{'exam traps':<11}{'':>7}{traps:>8.1f}  printed before the exam model")
        total += COVER_PAGES + traps
    print(f"{'TOTAL':<11}{plan.get('page_budget', 0):>7}{total:>8.1f}")
    limit = page_limit(plan)
    if total > limit:
        print(f"WARNING: about {total:.0f} pages, over this course's limit of {limit:.0f}. The estimate can be off by a few pages: "
              "the PDF gives the exact number.")
    course = plan.get("course", course_dir.name)
    pdf = gdir / f"{file_title(course)} - Study Guide.pdf"
    if pdf.exists():
        real = pdf_page_count(pdf)
        print(f"Last PDF export: {real} pages (run 'pdf' again after changes).")
        if real > limit:
            print(f"ERROR: the PDF has {real} pages > {limit:.0f}.")
            return 1
    else:
        print("Estimate only. Run 'pdf' for the real page count.")
    return 0


def formula_labels(plan) -> dict:
    ro = plan.get("language", "en") == "ro"
    return {
        "title": "Fișă de formule" if ro else "Formula cheatsheet",
        "pre": "Formule pentru" if ro else "Formulas for",
        "pre_note": ("Recapitulează aceste {n} formule înainte de test. Apoi închide fișa: testul se dă fără ea."
                     if ro else "Review these {n} formulas before the test, then close this sheet: the test is taken without it."),
        "where": "unde" if ro else "where",
        "use": "Se folosește" if ro else "Use when",
        "assume": "Ipoteze" if ro else "Assumptions",
        "mistake": "Atenție" if ro else "Watch out",
        "simple": "Formulele pe înțelesul tuturor" if ro else "Formulas in simple words",
        "picture": "Imaginează-ți" if ro else "Picture it",
        "words": "Pe scurt" if ro else "In words",
    }


def _tex_table_safe(latex: str) -> str:
    """Keep LaTeX safe inside a Markdown table cell (no raw pipe or newline chars)."""
    s = re.sub(r"\s+", " ", str(latex or "")).strip()
    s = s.replace(r"\|", r"\Vert ")
    s = re.sub(r"(?<!\\)\|", r"\\vert ", s)
    return s


def _prose_table_safe(text: str) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    # Escape bare pipes outside $...$ and replace those inside $...$ with '\vert '
    parts = re.split(r"(\$[^$]*\$)", s)
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 1 and len(part) >= 2:
            out.append("$" + _tex_table_safe(part[1:-1]) + "$")
        else:
            part = re.sub(r"(?<!\\)\|", r"\\|", part)
            star = r"(?<![*\\])\*(?!\*)"
            if len(re.findall(star, part)) % 2:     # an unpaired star ("P* measure") would start italics
                part = re.sub(star, r"\\*", part)
            out.append(part)
    return "".join(out)


def _short_vars(variables) -> str:
    parts = []
    total = 0
    for n, v in enumerate(variables or []):
        sym = _tex_table_safe(v.get("symbol", ""))
        m = _prose_table_safe(v.get("meaning", ""))
        if not sym or not m:
            continue
        piece = f"$\\textcolor{{{TINTS[n % len(TINTS)]}}}{{{sym}}}$={m}"
        if parts and total + len(piece) > 330:
            parts.append("…")
            break
        parts.append(piece)
        total += len(piece) + 2
    return "; ".join(parts)


def formula_sheet_md(formulas, lbl, title, note, compact=False) -> str:
    """Compact table Markdown for formula sheets (final cheatsheet & pre-test sheets)."""
    lines = [f"# {title}", "", f"> {note}", ""]
    current = None
    in_table = False
    for f in formulas:
        section = f.get("unit") or f.get("topic") or ""
        if section != current:
            if in_table:
                lines.append("")
            current = section
            lines += [f"## {section}", ""]
            if compact:
                lines += ["| Name | Formula |", "|---|---|"]
            else:
                lines += ["| Name & Formula | Variables & Use |", "|---|---|"]
            in_table = True
        sup = " [S]" if f.get("supplement") else ""
        name = _prose_table_safe(f.get("name", ""))
        ltx = _tex_table_safe(tint_latex(f.get("latex", ""), f.get("variables")))
        use = _prose_table_safe(f.get("when_to_use", ""))
        if compact:
            lines.append(f"| **{name}**{sup} | ${ltx}$ |")
        else:
            vtxt = _short_vars(f.get("variables", []))
            use_short = use if len(use) <= 160 else use[:157].rsplit(" ", 1)[0] + "…"
            desc = (vtxt + "; " if vtxt else "") + (f"*{use_short}*" if use_short else "")
            lines.append(f"| **{name}**{sup}<br>${ltx}$ | {desc} |")
    lines.append("")
    return "\n".join(lines)


def ordered_formulas(plan, fdata):
    order = {it["id"]: n for n, it in enumerate(plan.get("items", []))}
    return sorted(fdata.get("formulas", []), key=lambda f: (order.get(f.get("unit"), 999), f.get("id", "")))


def test_formula_sheet(course_dir: Path, plan, item):
    """Writes _guide/tests/<T>-formulas.md: every formula introduced in, or used by, the units a
    checkpoint test covers. Returns the file path, or None when there is nothing to list."""
    gdir = guide_dir(course_dir)
    fdata = load_json(gdir / "formulas.json") or {}
    covers = set(item.get("covers", []))
    by_id = {it["id"]: it for it in plan.get("items", [])}
    used = set()
    for uid in covers:
        it = by_id.get(uid)
        if it:
            used |= set(FORMULA_REF.findall(read_text(gdir / it.get("output", ""))))
    chosen = [f for f in ordered_formulas(plan, fdata) if f.get("unit") in covers or f.get("id") in used]
    if not chosen:
        return None
    lbl = formula_labels(plan)
    md = formula_sheet_md(chosen, lbl, f"{lbl['pre']} {item['id']} · {item.get('title', '')}",
                          lbl["pre_note"].format(n=len(chosen)) + f" ({', '.join(sorted(covers))})", compact=True)
    out = gdir / "tests" / f"{item['id']}-formulas.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    return out


def cmd_cheatsheet(course_dir: Path) -> int:
    plan = load_plan(course_dir)
    merge_parts(course_dir)
    gdir = guide_dir(course_dir)
    fdata = load_json(gdir / "formulas.json")
    if not fdata or not fdata.get("formulas"):
        sys.exit("formulas.json is missing or empty.")
    formulas = ordered_formulas(plan, fdata)
    lbl = formula_labels(plan)
    md = formula_sheet_md(formulas, lbl, f"{lbl['title']} · {plan.get('course', '')}",
                          f"{len(formulas)} formulas · generated from formulas.json · sources in brackets")
    out = gdir / "cheatsheet.md"
    out.write_text(md, encoding="utf-8")
    print(f"Wrote {out} ({len(formulas)} formulas).")
    for it in plan.get("items", []):
        if it.get("kind") == "test" and it.get("covers"):
            sheet = test_formula_sheet(course_dir, plan, it)
            if sheet:
                print(f"Wrote {sheet} (formula sheet before {it['id']}).")
    return 0


def demote_headings(md: str) -> str:
    """Push every heading down one level, except inside code fences and $$ blocks."""
    out, in_code, in_math = [], False, False
    for line in md.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
        elif not in_code and stripped.count("$$") % 2 == 1:
            in_math = not in_math
        if not in_code and not in_math and re.match(r"^#{1,5}\s", line):
            line = "#" + line
        out.append(line)
    return "\n".join(out)


def cmd_assemble(course_dir: Path) -> int:
    plan = load_plan(course_dir)
    merge_parts(course_dir)
    gdir = guide_dir(course_dir)
    course = plan.get("course", course_dir.name)
    analogies, problems = load_analogies(course_dir)
    for msg in problems:
        print("WARNING " + msg)
    formulas = ordered_formulas(plan, load_json(gdir / "formulas.json") or {})
    by_id = {f.get("id"): f for f in formulas}
    parts, toc, missing = [], [], []
    for it in plan.get("items", []):
        out = gdir / it.get("output", "")
        if not out.is_file():
            missing.append(it.get("id", "?"))
            continue
        if it.get("kind") == "test" and it.get("covers"):
            sheet = test_formula_sheet(course_dir, plan, it)
            if sheet:
                parts.append(demote_headings(read_text(sheet).strip()))
        if it.get("kind") == "exam":
            traps = exam_traps_md(course_dir, plan)
            if traps:
                (gdir / "exam-traps.md").write_text(traps, encoding="utf-8")
                parts.append(demote_headings(show_formulas(traps.strip(), by_id, names_only=True)))
        toc.append(f"- {it['id']} · {it.get('title', '')}")
        text = show_formulas(read_text(out).strip(), by_id, plan.get("language") == "ro")
        parts.append(demote_headings(add_after_formulas(text, analogies_md(plan, it["id"], formulas, analogies)).strip()))
    if not parts:
        sys.exit("Nothing to assemble yet.")
    today = datetime.date.today().isoformat()
    head = [f"# {course} · Study Guide", "",
            f"> Assembled {today} from {len(parts)} parts · sources: the course files in this folder", "",
            "## Cuprins · Contents", ""] + toc + [""]
    text = "\n".join(head) + "\n\n---\n\n" + "\n\n---\n\n".join(parts) + "\n"
    target = gdir / f"{file_title(course)} - Study Guide.md"
    target.write_text(text, encoding="utf-8")
    wpp = plan.get("words_per_page", 450)
    print(f"Wrote {target} (~{estimate_pages(text, wpp):.1f} pages).")
    if missing:
        print("Not yet written (left out): " + ", ".join(missing))
    return 0


# ---------- shared assets ----------

def copy_assets(dest: Path) -> None:
    assets = dest / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    stale_fonts = assets / "katex" / "fonts" / "fonts"
    if stale_fonts.exists():
        shutil.rmtree(stale_fonts, ignore_errors=True)
    shutil.copytree(SYSTEM_DIR / "vendor" / "katex", assets / "katex", dirs_exist_ok=True)
    shutil.copytree(SYSTEM_DIR / "vendor" / "marked", assets / "marked", dirs_exist_ok=True)
    shutil.copy2(SYSTEM_DIR / "lib" / "mdrender.js", assets / "mdrender.js")


def copy_app_shell(dest: Path) -> None:
    """The page, its engine and the interface components. ui.js / ui.css hold the Bencho, Libraries.dev
    and shadcn/ui components prebuilt from _system/ui, so exporting needs no Node and no network."""
    shutil.copy2(SYSTEM_DIR / "app" / "index.html", dest / "index.html")
    for name in ("app.css", "ui.css", "game.css", "ui.js", "pets.js", "game.js", "app.js"):
        shutil.copy2(SYSTEM_DIR / "app" / name, dest / "assets" / name)


def script_json(obj) -> str:
    """JSON that is safe to put inside a <script> element."""
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")


# ---------- PDF ----------

BROWSER_PATHS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    str(Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "Application" / "chrome.exe"),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]
BROWSER_NAMES = ["msedge", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"]


def find_browser():
    env = os.environ.get("STUDY_BROWSER")
    if env and Path(env).exists():
        return env
    for p in BROWSER_PATHS:
        if Path(p).exists():
            return p
    for n in BROWSER_NAMES:
        found = shutil.which(n)
        if found:
            return found
    return None


def pdf_page_count(path: Path) -> int:
    data = path.read_bytes()
    counts = [int(c) for c in re.findall(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)", data)]
    counts += [int(c) for c in re.findall(rb"/Count\s+(\d+)[^>]*?/Type\s*/Pages\b", data)]
    if counts:
        return max(counts)
    return len(re.findall(rb"/Type\s*/Page(?![s\w])", data))


PRINT_SCALES = (1, 0.95, 0.9, 0.85)   # tried in turn while the PDF is over the course's page_limit


def cmd_pdf(course_dir: Path, md_path: Path = None, out: Path = None, title: str = None, mode: str = "guide",
            scale: float = 1) -> int:
    plan = load_plan(course_dir)
    gdir = guide_dir(course_dir)
    course = plan.get("course", course_dir.name)
    if md_path is None:
        cmd_assemble(course_dir)
        md_path = gdir / f"{file_title(course)} - Study Guide.md"
    if not md_path.exists():
        sys.exit("Nothing to print yet.")
    build = gdir / "_build" / "pdf"
    copy_assets(build)
    shutil.copy2(SYSTEM_DIR / "pdf" / "print.css", build / "assets" / "print.css")
    lang = plan.get("language", "en")
    if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", str(lang)):
        lang = "en"
    page_html = (SYSTEM_DIR / "pdf" / "print.html").read_text(encoding="utf-8")
    page_html = (page_html.replace("__LANG__", lang)
                .replace("__MODE__", mode).replace("__SCALE__", str(scale))
                .replace("__TITLE__", html.escape(title or f"{course} - Study Guide"))
                .replace("__MARKDOWN_JSON__", script_json(read_text(md_path))))
    page = build / "print.html"
    page.write_text(page_html, encoding="utf-8")
    out = out or gdir / f"{file_title(course)} - Study Guide.pdf"
    browser = find_browser()
    if not browser:
        print("No Edge or Chrome found. Open this file in a browser and print it to PDF (Ctrl+P, Save as PDF):")
        print(f"  {page.resolve()}")
        print("Or set the STUDY_BROWSER environment variable to the browser's .exe path.")
        return 0
    before = out.stat().st_mtime if out.exists() else 0
    with tempfile.TemporaryDirectory() as profile:
        args = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
                f"--user-data-dir={profile}", "--no-pdf-header-footer", "--print-to-pdf-no-header",
                "--run-all-compositor-stages-before-draw", "--virtual-time-budget=30000",
                f"--print-to-pdf={out.resolve()}", page.resolve().as_uri()]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            args.insert(1, "--no-sandbox")
        try:
            subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        except subprocess.TimeoutExpired:
            print("The browser timed out while printing. Try again, or print print.html by hand:")
            print(f"  {page.resolve()}")
            return 1
    if not out.exists() or out.stat().st_mtime <= before:
        print("The browser did not produce a PDF. Print this file by hand (Ctrl+P, Save as PDF):")
        print(f"  {page.resolve()}")
        return 1
    pages = pdf_page_count(out)
    limit = page_limit(plan)
    smaller = next((x for x in PRINT_SCALES if x < scale and pages * x * x / scale / scale <= limit), None)
    if pages > limit and smaller:
        print(f"{pages} pages at {scale:.0%} size, over the limit of {limit:.0f}: printing again at {smaller:.0%}.")
        return cmd_pdf(course_dir, md_path, out, title, mode, smaller)
    print(f"Wrote {out} ({pages} pages{'' if scale == 1 else f', text at {scale:.0%} size'}).")
    if pages > limit:
        print(f"ERROR: {pages} pages > {limit:.0f}. Tighten the longest units, then run pdf again.")
        return 1
    return 0


# ---------- practice app ----------

def load_exams() -> dict:
    return load_json(WORKSPACE / "planner" / "exams.json") or {}


def course_app_data(course_dir: Path) -> dict:
    """Everything the practice app needs for one course."""
    plan = load_plan(course_dir)
    errors, _ = merge_parts(course_dir)
    if errors:
        raise ValueError("; ".join(errors))
    gdir = guide_dir(course_dir)
    course = plan.get("course", course_dir.name)
    fdata = load_json(gdir / "formulas.json") or {"formulas": []}
    qdata = load_json(gdir / "question_bank.json") or {"items": []}
    by_id = {f.get("id"): f for f in fdata.get("formulas", [])}
    ro = plan.get("language", "en") == "ro"
    units = []
    for it in plan.get("items", []):
        if it.get("kind") in ("course", "seminar"):
            out_path = gdir / it.get("output", "")
            units.append({
                "id": it["id"],
                "title": it.get("title", ""),
                "kind": it["kind"],
                "pages": float(it.get("pages", 3)),
                "pairs_with": it.get("pairs_with"),
                "source_files": list(it.get("sources", []) or []),
                "markdown": show_formulas(read_text(out_path), by_id, ro) if out_path.is_file() else "",
            })
    exam = None
    exam_item = next((it for it in plan.get("items", []) if it.get("kind") == "exam"), None)
    if exam_item and (gdir / exam_item.get("output", "")).is_file():
        exam = {"format": plan.get("exam_format") or {}, "markdown": show_formulas(read_text(gdir / exam_item["output"]), by_id, ro)}
    exam_date = None
    for e in load_exams().get("exams", []):
        if e.get("course") in (course, course_dir.name):
            exam_date = e.get("date")
    return {
        "course": course,
        "language": plan.get("language", "en"),
        "generated": datetime.date.today().isoformat(),
        "units": units,
        "formulas": [app_formula(f, by_id) for f in fdata.get("formulas", [])],
        "items": [app_item(q, by_id) for q in qdata.get("items", [])],
        "exam": exam,
        "examDate": exam_date,
    }


def _without_codes(obj, by_id, names_only: bool, skip=()):
    if isinstance(obj, str):
        return show_formulas(obj, by_id, names_only=names_only, boxes=False)
    if isinstance(obj, list):
        return [_without_codes(x, by_id, names_only) for x in obj]
    if isinstance(obj, dict):
        return {k: x if k in skip else _without_codes(x, by_id, names_only) for k, x in obj.items()}
    return obj


def app_formula(f, by_id) -> dict:
    out = _without_codes(f, by_id, True, ("id", "unit", "source", "latex", "variables", "related"))
    out["show"] = formula_view(f)
    return out


def app_item(q, by_id) -> dict:
    """A question as the app shows it: names instead of codes where the student must answer, formulas in the answers.
    The app draws the formula itself, from formula_ids, above every solution."""
    fixed = ("id", "kind", "unit", "source", "formula_id", "formula_ids", "drill_type", "numeric", "review")
    answers = ("back", "expected_answer", "must_cover", "misconceptions")
    out = {k: x if k in fixed else _without_codes(x, by_id, k not in answers) for k, x in q.items()}
    if out.get("numeric") and out.get("student_prompt") != q.get("student_prompt") and not drill_text_problem(q) and drill_text_problem(out):
        out["numeric"] = dict(q["numeric"], free_text=True)      # the formula's name has a number in it, not the drill
    return out


# What a page of the app may do, whatever a course's text holds: run only its own scripts, and talk only to the AI
# providers (keep in step with askAI in _system/app/app.js) and to Study Hub on this computer.
APP_POLICY = ("default-src 'none'; script-src {scripts}; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
              "connect-src https://generativelanguage.googleapis.com https://api.openai.com https://api.anthropic.com "
              "http://127.0.0.1:47615; base-uri 'none'; form-action 'none'")


def write_one_file_app(app: Path, out: Path) -> None:
    """The same app as a single HTML file (styles, scripts and fonts inside), for a phone or to send on its own."""
    marks = []

    def script(m):
        text = (app / m.group(1)).read_text(encoding="utf-8").replace("</script", "<\\/script")
        marks.append("'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode() + "'")
        return "<script>" + text + "</script>"

    def css(m):
        p = app / m.group(1)
        text = re.sub(r',url\([^)]*\.(?:woff|ttf)\) format\("[a-z]+"\)', "", p.read_text(encoding="utf-8"))
        text = re.sub(r"url\(([^)]*\.woff2)\)", lambda k: "url(data:font/woff2;base64,"
                      + base64.b64encode((p.parent / k.group(1).strip("\"'")).read_bytes()).decode() + ")", text)
        return "<style>" + text + "</style>"
    page_html = (app / "index.html").read_text(encoding="utf-8")
    page_html = re.sub(r'<link rel="stylesheet" href="([^"]+)">', css, page_html)
    page_html = re.sub(r'<script src="([^"]+)"></script>', script, page_html)
    page_html = page_html.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n  <meta http-equiv="Content-Security-Policy" content="'
                                  + APP_POLICY.format(scripts=" ".join(marks)) + '">', 1)
    out.write_text(page_html, encoding="utf-8")


def cmd_app(course_dir: Path) -> int:
    gdir = guide_dir(course_dir)
    try:
        data = course_app_data(course_dir)
    except ValueError as e:
        print(f"ERROR   {e}\nThe app was not rebuilt. Fix this and run it again.")
        return 1
    course = data["course"]
    name = file_title(course)
    units = data["units"]
    app = gdir / "app"
    copy_assets(app)
    copy_app_shell(app)
    write_whole(app / "data.js", "window.APP_DATA = " + script_json(data) + ";\n")
    write_one_file_app(app, gdir / f"{name} - Practice App (one file).html")
    write_hub_bundle()
    kinds = {}
    for q in data["items"]:
        kinds[q.get("kind")] = kinds.get(q.get("kind"), 0) + 1
    print(f"Wrote {app / 'index.html'}: {len(units)} chapters, {len(data['formulas'])} formulas, "
          + ", ".join(f"{v} {k}" for k, v in sorted(kinds.items())))
    legacy_html = gdir / f"{name} - Practice App.html"
    launcher = gdir / f"{name} - Practice App{LAUNCHER}"
    if ensure_desktop_app():
        if make_launcher(launcher, course):
            if legacy_html.exists():
                legacy_html.unlink()
            print(f"Open the desktop app by double-clicking: {launcher}")
            return 0
        print(f"WARNING could not make {launcher.name}. The course is still in the Study Hub.")
    legacy_html.write_text('<!DOCTYPE html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=app/index.html">'
                           '<a href="app/index.html">Open the practice app</a>\n', encoding="utf-8")
    print(f"Open it by double-clicking: {legacy_html}")
    return 0


def cmd_export(course_dir: Path) -> int:
    """validate, cheatsheet, assemble, pdf and app in one go."""
    code = cmd_validate(course_dir)
    if code:
        print("Fix the validation errors above before exporting.")
        return code
    gdir = guide_dir(course_dir)
    if (gdir / "formulas.json").exists():
        cmd_cheatsheet(course_dir)
    code = cmd_pdf(course_dir)
    code = cmd_app(course_dir) or code
    try:
        cmd_hub()
    except Exception as e:
        print(f"(hub not rebuilt: {e})")
    try:
        cmd_usage_quiet(course_dir)
    except Exception:
        pass
    return code


def cmd_serve(_course_dir=None, extra=()) -> int:
    """Serve the workspace on 127.0.0.1 so Study Hub and course apps share localStorage in every browser.
    Supports: guide.py serve [Courses/<Course>] [port] [--open] [--app]."""
    import functools
    import http.server
    import urllib.parse
    import webbrowser
    args = list(extra or ())
    open_browser = "--open" in args
    app_mode = "--app" in args
    rest = [a for a in args if a not in ("--open", "--app")]
    target_course = None
    port = 8765
    for a in rest:
        if a.isdigit():
            port = int(a)
        elif Path(a).is_dir():
            target_course = Path(a).resolve()

    # Only the built apps are given out: their page, data.js and assets. Never the course files, the database or a list of files.
    app_file = re.compile(r"/(?:_hub|Courses/[^/]+/_guide/app)/(?:index\.html|data\.js|assets/[^\x00]+)")

    class LocalOnly(http.server.SimpleHTTPRequestHandler):
        def send_head(self):
            if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                return self.send_error(403)
            path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            if path == "/" and urls:
                self.send_response(302)
                self.send_header("Location", urls[0][1][len(base):])
                self.send_header("Content-Length", "0")
                return self.end_headers()
            target = Path(self.translate_path(self.path)).resolve()
            root = WORKSPACE.resolve()
            real = "/" + target.relative_to(root).as_posix() if target.is_relative_to(root) else ""
            if not app_file.fullmatch(path) or not app_file.fullmatch(real) or not target.is_file():
                return self.send_error(404)
            return super().send_head()

        def end_headers(self):
            for name, value in (("Content-Security-Policy", APP_POLICY.format(scripts="'self'")), ("X-Content-Type-Options", "nosniff"),
                                ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin")):
                self.send_header(name, value)
            super().end_headers()

    handler = functools.partial(LocalOnly, directory=str(WORKSPACE))
    server = None
    for p in range(port, port + 11):
        try:
            server = http.server.ThreadingHTTPServer(("127.0.0.1", p), handler)
            port = p
            break
        except OSError:
            continue
    if server is None:
        print(f"Could not bind any port in {port}-{port + 10}.")
        return 1
    base = f"http://127.0.0.1:{port}"
    urls = []
    if (WORKSPACE / "_hub" / "index.html").exists():
        urls.append(("Study Hub", f"{base}/_hub/index.html"))
    for d in course_dirs():
        gdir = guide_dir(d)
        for app_html in sorted(gdir.glob("app/index.html")):
            rel = app_html.relative_to(WORKSPACE).as_posix()
            label = d.name
            if target_course and d.resolve() == target_course:
                urls.insert(0, (label, f"{base}/" + urllib.parse.quote(rel)))
            else:
                urls.append((label, f"{base}/" + urllib.parse.quote(rel)))
    print(f"Serving Study Guides on {base} (127.0.0.1 only).")
    for label, url in urls:
        print(f"  {label}: {url}")
    if not urls:
        print("  (No built apps yet. Export a course first.)")
    print("Press Ctrl+C to stop.")
    if urls and app_mode:
        browser = find_browser()
        if browser:
            profile = WORKSPACE / "_hub" / "app_profile"
            profile.mkdir(parents=True, exist_ok=True)
            cmd = [
                browser,
                f"--app={urls[0][1]}",
                f"--user-data-dir={profile}",
                "--window-size=1360,900",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-mode",
            ]
            subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            webbrowser.open(urls[0][1])
    elif urls and open_browser:
        webbrowser.open(urls[0][1])
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["status", "next", "set-status", "finish", "validate", "pages", "cheatsheet", "assemble", "pdf", "app",
                                            "export", "merge", "extract", "add-video", "usage", "sync-agents",
                                            "commit", "weak", "review-pdf", "hub", "open", "desktop-build", "schedule", "serve", "digest", "judge", "coverage"])
    parser.add_argument("course_dir", nargs="?", help='e.g. "Courses/Finance" (not needed for sync-agents, hub, open, desktop-build, schedule, serve)')
    parser.add_argument("extra", nargs="*", help="set-status: ID status; finish/validate/pages: ID; commit: message; weak: progress file; review-pdf: R1; digest: unit IDs or all; serve: [port] [--open]")
    parser.add_argument("--over", action="store_true", help="finish: accept an item that is over its page budget")
    parser.add_argument("--unit", help="Filter validate/pages output to one unit ID")
    args = parser.parse_args()
    if args.command == "serve":
        serve_extra = ([args.course_dir] if args.course_dir else []) + list(args.extra)
        return cmd_serve(extra=serve_extra)
    if args.command == "open":
        open_extra = ([args.course_dir] if args.course_dir else []) + list(args.extra)
        return cmd_open(extra=open_extra)
    if args.command in ("sync-agents", "hub", "desktop-build", "schedule"):
        return {"sync-agents": lambda: cmd_sync_agents(), "hub": lambda: cmd_hub(),
                "desktop-build": lambda: cmd_desktop_build(), "schedule": lambda: cmd_schedule()}[args.command]()
    if not args.course_dir:
        parser.error("this command needs a course folder")
    course_dir = Path(args.course_dir)
    if not course_dir.is_dir():
        sys.exit(f"Course folder not found: {course_dir}")
    if args.command == "add-video":
        return video.add_link(course_dir, args.extra)
    unit_extra = [args.unit] if args.unit else list(args.extra)
    if args.command in ("commit", "weak", "review-pdf", "digest", "judge", "coverage", "set-status", "finish", "next"):
        return {"commit": cmd_commit, "weak": cmd_weak, "review-pdf": cmd_review_pdf,
                "digest": cmd_digest, "judge": cmd_judge, "coverage": cmd_coverage,
                "set-status": cmd_set_status, "finish": cmd_finish, "next": cmd_next}[args.command](
                    course_dir, args.extra + (["--over"] if args.over else []))
    if args.command == "validate":
        return cmd_validate(course_dir, unit_extra)
    if args.command == "pages":
        return cmd_pages(course_dir, unit_extra)
    return {
        "status": cmd_status,
        "cheatsheet": cmd_cheatsheet, "assemble": cmd_assemble,
        "pdf": cmd_pdf, "app": cmd_app, "export": cmd_export,
        "merge": cmd_merge, "extract": cmd_extract, "usage": cmd_usage,
    }[args.command](course_dir)


if __name__ == "__main__":
    sys.exit(main())
