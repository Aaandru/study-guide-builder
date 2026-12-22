#!/usr/bin/env python3
"""Helper for the study-guide workspace. Standard library only (Python 3.8+).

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
validate    checks plan.json, formulas.json, question_bank.json and formula IDs in the units
pages       estimated pages per item against its budget, and the total against 100
cheatsheet  writes _guide/cheatsheet.md from _guide/formulas.json
assemble    joins all finished items, in plan order, into "_guide/<Course> - Study Guide.md"
pdf         assembles, then prints "_guide/<Course> - Study Guide.pdf" with Edge or Chrome
            (headless) and reports the real page count
app         builds the offline practice app in _guide/app/ (+ "<Course> - Practice App.html")
export      validate + cheatsheet + pdf + app (+ usage estimate)
merge       joins _guide/formulas/*.json and _guide/bank/*.json into formulas.json and
            question_bank.json, and writes formula-index.md (validate/export do this too)
extract     converts every source PDF to cleaned, page-numbered text in _guide/_text/ (drops running
            headers/footers, folds slide build-ups) and suggests a page budget (needs: pip install pypdf)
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
hub         builds "Study Hub.html": one practice app for every course (no course needed)
schedule    builds planner/study-plan.md and .ics from planner/exams.json (no course needed)
serve       runs a local HTTP server (127.0.0.1); add --app to open a standalone desktop window

Exit code 1 when validate finds errors or the PDF is over 100 pages.
"""
import argparse
import base64
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:  # Romanian diacritics on Windows consoles
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HARD_LIMIT_PAGES = 100
SOFT_LIMIT_PAGES = 95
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
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def load_plan(course_dir: Path):
    path = guide_dir(course_dir) / "plan.json"
    if not path.exists():
        sys.exit(f"No plan found at {path}. Run /study-plan first.")
    try:
        return load_json(path)
    except json.JSONDecodeError as e:
        sys.exit(f"plan.json is not valid JSON: {e}")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


# ---------- page estimate ----------

CHAPTER_OVERHEAD = 0.5   # each item starts on a new page and may end with an answers block
COVER_PAGES = 1


def estimate_pages(md: str, words_per_page: float) -> float:
    """Print estimate for one item, calibrated against the PDF export: prose words plus
    allowances for display math, tables, headings and callouts, plus the page-break overhead."""
    if not md.strip():
        return 0.0
    display_math = len(re.findall(r"\$\$.+?\$\$", md, flags=re.S))
    table_rows = len(re.findall(r"^\s*\|.*\|\s*$", md, flags=re.M))
    headings = len(re.findall(r"^#{1,6}\s", md, flags=re.M))
    callouts = len(re.findall(r"^>\s*\[!", md, flags=re.M))
    text = re.sub(r"\$\$.+?\$\$", " ", md, flags=re.S)
    text = re.sub(r"\$[^$\n]+\$", " x ", text)
    text = re.sub(r"[#>|*_`\[\]()!-]", " ", text)
    words = len(text.split())
    weighted = words + 25 * display_math + 10 * table_rows + 25 * headings + 15 * callouts
    return weighted / words_per_page + CHAPTER_OVERHEAD


def item_pages(gdir: Path, it, wpp) -> float:
    """Estimated pages of one plan item; a test also counts the formula sheet printed before it."""
    pages = estimate_pages(read_text(gdir / it.get("output", "")), wpp)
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

    def parts(folder):
        files = sorted(folder.glob("*.json"), key=lambda f: (order.get(f.stem, 999), f.stem))
        out = []
        for f in files:
            try:
                out.append((f, load_json(f) or {}))
            except json.JSONDecodeError as e:
                errors.append(f"{folder.name}/{f.name} is not valid JSON: {e}")
        return out

    fdir, bdir = gdir / "formulas", gdir / "bank"
    if fdir.is_dir():
        f_files = parts(fdir)
        f_path = gdir / "formulas.json"
        skip_f = False
        if f_files and f_path.exists():
            existing = load_json(f_path) or {}
            if not existing.get("_generated"):
                part_units = {d.get("unit") or f.stem for f, d in f_files}
                extra_units = sorted({x.get("unit") for x in existing.get("formulas", []) if x.get("unit") and x.get("unit") not in part_units})
                if extra_units:
                    errors.append("formulas/ exists alongside a non-generated formulas.json containing other units ("
                                  + ", ".join(extra_units) + "); split existing units into formulas/<ID>.json first to avoid losing them")
                    skip_f = True
        if not skip_f:
            formulas = []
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
            f_path.write_text(json.dumps(
                {"course": plan.get("course"), "_generated": GENERATED_NOTE.format(dir="formulas"), "formulas": formulas},
                ensure_ascii=False, indent=1), encoding="utf-8")
    if bdir.is_dir():
        b_files = parts(bdir)
        b_path = gdir / "question_bank.json"
        skip_b = False
        if b_files and b_path.exists():
            existing = load_json(b_path) or {}
            if not existing.get("_generated"):
                part_units = {d.get("unit") or f.stem for f, d in b_files}
                extra_units = sorted({q.get("unit") for q in existing.get("items", []) if q.get("unit") and q.get("unit") not in part_units})
                if extra_units:
                    errors.append("bank/ exists alongside a non-generated question_bank.json containing other units ("
                                  + ", ".join(extra_units) + "); split existing units into bank/<ID>.json first to avoid losing them")
                    skip_b = True
        if not skip_b:
            items = []
            for f, d in b_files:
                unit = d.get("unit") or f.stem
                for q in d.get("items", []):
                    q = dict(q)
                    q.setdefault("unit", unit)
                    if q["unit"] != f.stem:
                        warnings.append(f"bank/{f.name}: item {q.get('id')} has unit {q['unit']}, expected {f.stem}")
                    items.append(q)
            b_path.write_text(json.dumps(
                {"course": plan.get("course"), "version": 1, "_generated": GENERATED_NOTE.format(dir="bank"), "items": items},
                ensure_ascii=False, indent=1), encoding="utf-8")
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
    (gdir / "formula-index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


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
    return int(chars / 3.5)     # Romanian/English mix; a little above the English 4 chars/token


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


CLEAN_VERSION = 2   # bump when the cleaning below changes: forces a fresh extract


def _norm_line(line: str) -> str:
    """Key for spotting repeated lines. Digits are ignored only in short lines (page and slide
    numbers in footers), so content lines that differ only in their numbers are never merged."""
    t = re.sub(r"\s+", " ", line).strip().lower()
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
    """Page budget scaled to the material: about 1 guide page per 1,400 source tokens of
    lectures and seminars, plus cheatsheet, tests and exam, capped at the 95-page plan limit."""
    exam_like = re.compile(r"exam|subiect|model|fi[sș]a|syllabus|test", re.I)
    units = [k for k, v in index.items() if v.get("tokens") and not exam_like.search(k)]
    tokens = sum(index[k].get("tokens", 0) for k in units)
    if not units:
        return ""
    content = max(4, round(tokens / 1400))
    tests = 0 if len(units) <= 3 else 1 if len(units) <= 6 else min(5, -(-len(units) // 5))
    cheat = 2 if content < 15 else 4 if content < 40 else 6
    exam = 3 if content < 15 else 5 if content < 40 else 7
    total = content + cheat + round(tests * 3.5) + exam
    if total > SOFT_LIMIT_PAGES:
        content = SOFT_LIMIT_PAGES - cheat - round(tests * 3.5) - exam
        total = SOFT_LIMIT_PAGES
    return (f"Suggested page budget: {total} (chapters {content}, cheatsheet {cheat}, "
            f"{tests} test(s), exam {exam}; {len(units)} source files, ~{tokens:,} text tokens).")


def extract_pptx_pages(path: Path):
    """Extract slide-numbered text from a .pptx file using stdlib zipfile + ElementTree."""
    import zipfile
    import xml.etree.ElementTree as ET
    ns_a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    pages = []
    with zipfile.ZipFile(str(path), "r") as zf:
        slides = []
        for name in zf.namelist():
            m = re.match(r"^ppt/slides/slide(\d+)\.xml$", name)
            if m:
                slides.append((int(m.group(1)), name))
        for num, name in sorted(slides):
            root = ET.fromstring(zf.read(name))
            paras = []
            for p in root.iter(ns_a + "p"):
                txt = "".join(t.text or "" for t in p.iter(ns_a + "t")).strip()
                if txt:
                    paras.append(txt)
            pages.append((num, "\n".join(paras).strip()))
    return pages


def extract_docx_text(path: Path) -> str:
    """Extract paragraph text from a .docx file using stdlib zipfile + ElementTree."""
    import zipfile
    import xml.etree.ElementTree as ET
    ns_w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(str(path), "r") as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
    paras = []
    for p in root.iter(ns_w + "p"):
        txt = "".join(t.text or "" for t in p.iter(ns_w + "t")).strip()
        if txt:
            paras.append(txt)
    return "\n\n".join(paras)


def _excel_col_letter(idx: int) -> str:
    """Convert 1-based column index to Excel column letters (1 -> A, 27 -> AA)."""
    out = []
    n = idx
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out.append(chr(65 + rem))
    return "".join(reversed(out))


def _fmt_excel_cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        if abs(v) < 1e12 and abs(v - round(v)) < 1e-9:
            return str(int(round(v)))
        return f"{v:.6g}"
    s = str(v).replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s.replace("|", "\\|")


def _sheet_rows_to_md(rows, formulas=None) -> str:
    """Render non-empty Excel sheet rows as a Markdown table with optional formula summary."""
    non_empty = []
    max_col = 0
    for rnum, vals in rows:
        # Trim trailing empty strings
        end = len(vals)
        while end > 0 and vals[end - 1] == "":
            end -= 1
        if end == 0:
            continue
        non_empty.append((rnum, vals[:end]))
        if end > max_col:
            max_col = end
    if not non_empty or max_col == 0:
        return "*(empty sheet)*"
    headers = ["Row"] + [_excel_col_letter(c) for c in range(1, max_col + 1)]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for rnum, vals in non_empty:
        padded = vals + [""] * (max_col - len(vals))
        lines.append("| " + str(rnum) + " | " + " | ".join(padded) + " |")
    if formulas:
        lines.append("")
        lines.append("**Key formulas:**")
        shown = formulas[:80]
        lines.append(", ".join(f"`{coord}`: `{fml}`" for coord, fml in shown))
        if len(formulas) > 80:
            lines.append(f"*(+{len(formulas) - 80} more)*")
    return "\n".join(lines)


def extract_excel_sheets(path: Path):
    """Extract sheets from .xlsx (openpyxl) or .xls (xlrd) into [(idx, name, md), ...].
    Returns None if the required optional package is not installed."""
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        try:
            import openpyxl
        except ImportError:
            return None
        wb_val = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
        wb_fml = openpyxl.load_workbook(str(path), data_only=False, read_only=True)
        try:
            out = []
            for idx, sname in enumerate(wb_val.sheetnames, 1):
                ws_val = wb_val[sname]
                ws_fml = wb_fml[sname] if sname in wb_fml.sheetnames else None
                rows = []
                for rnum, row in enumerate(ws_val.iter_rows(values_only=True), 1):
                    rows.append((rnum, [_fmt_excel_cell(v) for v in row]))
                formulas = []
                if ws_fml is not None:
                    for rnum, row in enumerate(ws_fml.iter_rows(values_only=True), 1):
                        for cnum, v in enumerate(row, 1):
                            if isinstance(v, str) and v.startswith("="):
                                formulas.append((f"{_excel_col_letter(cnum)}{rnum}", v.replace("\n", " ").strip()))
                out.append((idx, sname, _sheet_rows_to_md(rows, formulas)))
            return out
        finally:
            wb_val.close()
            wb_fml.close()
    if suffix == ".xls":
        try:
            import xlrd
        except ImportError:
            return None
        wb = xlrd.open_workbook(str(path))
        out = []
        for idx, sh in enumerate(wb.sheets(), 1):
            rows = []
            for r in range(sh.nrows):
                vals = []
                for c in range(sh.ncols):
                    cell = sh.cell(r, c)
                    if cell.ctype == xlrd.XL_CELL_EMPTY:
                        vals.append("")
                    elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                        vals.append("TRUE" if cell.value else "FALSE")
                    elif cell.ctype == xlrd.XL_CELL_ERROR:
                        vals.append("#ERR")
                    else:
                        vals.append(_fmt_excel_cell(cell.value))
                rows.append((r + 1, vals))
            out.append((idx, sh.name, _sheet_rows_to_md(rows)))
        return out
    return None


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
                text = f"# {rel}\n\n{body_txt}\n"
                target.write_text(text, encoding="utf-8")
                entry = {"mtime": src.stat().st_mtime, "pages": None, "chars": len(text),
                         "tokens": est_tokens(len(text)), "cache": target.name, "v": CLEAN_VERSION}
                index[rel] = entry
            rows.append((rel, "-", entry.get("tokens"), "-", "ok"))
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
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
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
    if need_pypdf:
        print("Install the PDF reader once with:  pip install pypdf   (then run extract again)")
        return 1
    return 0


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
DESKTOP_EXE = WORKSPACE / "Study Hub.exe"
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
            "/*/_guide/app/\n/*/_guide/progress/\n/*/_guide/review/weak-points.md\n*.pdf\n*.html\n*.lnk\n", encoding="utf-8")
    subprocess.run(run + ["add", "-A", "--"] + [str(x) for x in paths], capture_output=True)
    r = subprocess.run(run + ["commit", "-m", message], capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode == 0:
        return f"saved: {message}  (undo with: git --git-dir=Courses/.savepoints revert HEAD)"
    if "nothing to commit" in out or "nothing added" in out or "no changes added" in out:
        return "nothing new to save"
    if "tell me who you are" in out.lower() or "user.email" in out:
        return ('git needs your name once. Run: git config --global user.name "Your Name" '
                'and git config --global user.email "you@example.com", then try again')
    return "git commit failed: " + out.strip()[:300]


def cmd_commit(course_dir: Path, extra=()) -> int:
    msg = " ".join(extra).strip() or "study guide update"
    paths = [guide_dir(course_dir)]
    if (WORKSPACE / "planner").exists():
        paths.append(WORKSPACE / "planner")
    print(git_commit(paths, f"{course_dir.name}: {msg}"))
    return 0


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
        return None, None
    import sqlite3
    try:
        conn = sqlite3.connect(str(DB_PATH))
        try:
            for name in course_names:
                if not name:
                    continue
                row = conn.execute("SELECT state_json FROM course_state WHERE course = ?", (name,)).fetchone()
                if row and row[0]:
                    data = json.loads(row[0])
                    if isinstance(data, dict):
                        return data, name
        finally:
            conn.close()
    except Exception:
        return None, None
    return None, None


def cmd_weak(course_dir: Path, extra=()) -> int:
    data = course_app_data(course_dir)
    course = data["course"]
    gdir = guide_dir(course_dir)
    st = None
    if not extra:
        st, matched = load_sqlite_state((course, course_dir.name))
        if st is not None:
            print(f"Loaded live progress for {matched} from {DB_PATH.relative_to(WORKSPACE)}.")
    if st is None:
        pfile = find_progress(course_dir, extra, course=course)
        if not pfile or not pfile.exists():
            print("No progress found. Practice in Study Hub.exe (saves automatically to SQLite),")
            print(f"or export progress JSON in Settings -> Export progress into {gdir / 'progress'} and run this again.")
            return 1
        st = course_state(load_json(pfile) or {}, course)
        if not st:
            print(f"{pfile.name} has no progress for {course}.")
            return 1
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
         f"> From `{pfile.name}` ({datetime.date.fromtimestamp(pfile.stat().st_mtime).isoformat()}). Written by guide.py weak.", "",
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
    return cmd_pdf(course_dir, md_path=r, out=gdir / f"{course} - Review {r.stem}.pdf", title=f"{course} - Review {r.stem}", mode="review")


# ---------- hub: one app for every course ----------

def course_dirs():
    root = WORKSPACE / "Courses"
    return sorted(d for d in root.iterdir() if (d / "_guide" / "plan.json").exists()) if root.exists() else []


def make_windows_shortcut(lnk_path: Path, target: Path, args: str, working_dir: Path,
                          icon: Path = None, description: str = "") -> bool:
    """Create a Windows .lnk shortcut using WScript.Shell (zero third-party deps)."""
    if not sys.platform.startswith("win"):
        return False

    def ps_q(s: str) -> str:
        return "'" + str(s).replace("'", "''") + "'"

    lines = [
        "$sh = New-Object -ComObject WScript.Shell",
        f"$sc = $sh.CreateShortcut({ps_q(str(lnk_path.resolve()))})",
        f"$sc.TargetPath = {ps_q(str(target.resolve()))}",
        f"$sc.Arguments = {ps_q(args)}",
        f"$sc.WorkingDirectory = {ps_q(str(working_dir.resolve()))}",
    ]
    if icon and icon.is_file():
        lines.append(f"$sc.IconLocation = {ps_q(str(icon.resolve()) + ',0')}")
    if description:
        lines.append(f"$sc.Description = {ps_q(description)}")
    lines.append("$sc.Save()")
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "; ".join(lines)],
            capture_output=True, text=True, timeout=30,
        )
        return r.returncode == 0 and lnk_path.is_file()
    except Exception:
        return False


def find_pyinstaller() -> str | None:
    cand = shutil.which("pyinstaller")
    if cand:
        return cand
    beside = Path(sys.executable).parent / ("pyinstaller.exe" if sys.platform.startswith("win") else "pyinstaller")
    return str(beside) if beside.is_file() else None


def cmd_desktop_build(_course_dir=None) -> int:
    """Compile Study Hub.exe (Windows native desktop app via pywebview + SQLite)."""
    host = DESKTOP_DIR / "app_host.py"
    if not host.is_file():
        print(f"Missing desktop host: {host}")
        return 1
    icon = DESKTOP_DIR / "app_icon.ico"
    icon_gen = DESKTOP_DIR / "make_icon.py"
    if not icon.is_file() and icon_gen.is_file():
        subprocess.run([sys.executable, str(icon_gen)], check=False)
    pyi = find_pyinstaller()
    if not pyi:
        print("PyInstaller is not installed. Run: pip install pyinstaller pywebview pillow")
        return 1
    build_root = DESKTOP_DIR / "_build"
    build_root.mkdir(parents=True, exist_ok=True)
    cmd = [
        pyi, "--noconfirm", "--onefile", "--windowed",
        "--name", "Study Hub",
        "--distpath", str(WORKSPACE),
        "--workpath", str(build_root / "work"),
        "--specpath", str(build_root),
        "--collect-all", "webview",
        "--collect-all", "clr_loader",
        "--collect-all", "pythonnet",
    ]
    if icon.is_file():
        cmd += ["--icon", str(icon), "--add-data", f"{icon}{os.pathsep}."]
    cmd.append(str(host))
    print("Building native desktop app (Study Hub.exe)...")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0 or not DESKTOP_EXE.is_file():
        print("PyInstaller build failed:")
        print((r.stderr or r.stdout)[-2000:])
        return 1
    mb = DESKTOP_EXE.stat().st_size / (1024 * 1024)
    print(f"Built {DESKTOP_EXE} ({mb:.1f} MB).")
    return 0


def ensure_desktop_app() -> Path | None:
    if not sys.platform.startswith("win"):
        return None
    host = DESKTOP_DIR / "app_host.py"
    needs_build = (not DESKTOP_EXE.is_file()) or (host.is_file() and host.stat().st_mtime > DESKTOP_EXE.stat().st_mtime)
    if needs_build and find_pyinstaller():
        if cmd_desktop_build() != 0:
            return None
    return DESKTOP_EXE if DESKTOP_EXE.is_file() else None


def write_hub_bundle() -> list:
    courses = []
    for d in course_dirs():
        try:
            courses.append(course_app_data(d))
        except SystemExit:
            continue
    if not courses:
        return []
    sched = load_json(WORKSPACE / "planner" / "study-plan.json") or {}
    data = {"hub": True, "generated": datetime.date.today().isoformat(), "courses": courses, "schedule": sched.get("days", {})}
    hub = WORKSPACE / "_hub"
    copy_assets(hub)
    copy_app_shell(hub)
    (hub / "data.js").write_text("window.APP_DATA = " + script_json(data) + ";\n", encoding="utf-8")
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
    exe = DESKTOP_EXE if DESKTOP_EXE.is_file() else ensure_desktop_app()
    if exe and exe.is_file():
        cmd = [str(exe)]
        if course_name:
            cmd += ["--course", course_name]
        subprocess.Popen(cmd, cwd=str(WORKSPACE), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"Launched {exe.name}" + (f" ({course_name})" if course_name else "") + ".")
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


def cmd_schedule(_course_dir=None, extra=()) -> int:
    cfg_path = WORKSPACE / "planner" / "exams.json"
    cfg = load_json(cfg_path) if cfg_path.exists() else None
    if not cfg or not cfg.get("exams"):
        print(f"Fill in {cfg_path} first (copy planner/exams.example.json). Run /study-schedule to do it with the agent.")
        return 1
    D = datetime.date
    TD = datetime.timedelta
    start = D.fromisoformat(cfg.get("start") or D.today().isoformat())
    mpp = float(cfg.get("minutes_per_page", 12))
    review = int(cfg.get("review_minutes", 30))
    daily = int(cfg.get("daily_minutes", 180))
    per_wd = cfg.get("weekday_minutes", {})
    off = set(cfg.get("days_off", []))
    done = cfg.get("completed", {})
    hh, mm = [int(x) for x in str(cfg.get("study_start_time", "10:00")).split(":")]
    warnings, courses = [], []
    for e in cfg["exams"]:
        exam_day = D.fromisoformat(e["date"])
        if exam_day <= start:
            continue
        plan = load_json(WORKSPACE / "Courses" / e["course"] / "_guide" / "plan.json")
        tasks = []
        fmt = (plan or {}).get("exam_format") or {}
        if not plan:
            warnings.append(f"{e['course']}: no plan.json yet, so only the mock exam and final review are scheduled. Run /study-plan first.")
        for it in (plan or {}).get("items", []):
            if it["id"] in done.get(e["course"], []):
                continue
            k = it["kind"]
            if k in ("course", "seminar"):
                tasks.append({"id": it["id"], "kind": "chapter", "mins": max(20, round(float(it.get("pages", 3)) * mpp)),
                              "label": f"{it['id']} {it.get('title', '')}: read the chapter, redo the solved exercises, then try the exercises",
                              "deadline": exam_day - TD(days=4), "earliest": start})
            elif k == "test":
                tasks.append({"id": it["id"], "kind": "test", "mins": 45,
                              "label": f"{it['id']} checkpoint test: formula sheet first, then the test closed-book, then mark it",
                              "deadline": exam_day - TD(days=4), "earliest": start})
        dur = int(fmt.get("duration_min") or 120)
        tasks.append({"id": "MOCK", "kind": "mock", "mins": dur + 30,
                      "label": f"Timed mock exam ({dur} min) in the app's Mock exam tab, then mark it with the scheme",
                      "deadline": exam_day - TD(days=2), "earliest": exam_day - TD(days=6)})
        tasks.append({"id": "FINAL", "kind": "final", "mins": 90,
                      "label": "Final review: formula sheet, weak points (app Today tab), early night",
                      "deadline": exam_day - TD(days=1), "earliest": exam_day - TD(days=1)})
        courses.append({"name": e["course"], "exam": exam_day, "time": e.get("time"), "tasks": tasks,
                        "duration": dur, "late": 0})
    if not courses:
        print("All exams are before the start date.")
        return 1
    days, last = {}, max(c["exam"] for c in courses)
    day = start
    while day <= last:
        iso = day.isoformat()
        exam_blocks = [
            {"course": c["name"], "label": f"EXAM {c['name']}", "mins": c["duration"], "exam": True, "time": c.get("time")}
            for c in courses if c["exam"] == day
        ]
        if iso in off:
            if exam_blocks:
                for b in exam_blocks:
                    eh, em = [int(x) for x in str(b.get("time") or "09:00").split(":")]
                    b["start"] = datetime.datetime.combine(day, datetime.time(eh, em)).strftime("%H:%M")
                    b["end"] = (datetime.datetime.combine(day, datetime.time(eh, em)) + TD(minutes=b["mins"])).strftime("%H:%M")
                days[iso] = exam_blocks
            day += TD(days=1)
            continue
        cap = int(per_wd.get(WEEKDAYS[day.weekday()], daily))
        active = [c for c in courses if c["exam"] > day]
        blocks = []
        left = cap
        if active and cap >= review + 20:
            blocks.append({"course": "ALL", "label": "Daily review in the Study Hub: due cards + a short mixed test", "mins": review})
            left -= review
        used = {}
        while left >= 20:
            best, best_score = None, 0
            for c in active:
                pending = [t for t in c["tasks"] if t["mins"] > 0]
                if not pending or day < pending[0]["earliest"]:
                    continue
                work = sum(t["mins"] for t in pending if t["kind"] != "final")
                room = max(1, (c["exam"] - day).days - 1)
                score = (work / room + 1) / (1 + used.get(c["name"], 0))
                if score > best_score:
                    best, best_score = c, score
            if not best:
                break
            t = next(t for t in best["tasks"] if t["mins"] > 0)
            if t["mins"] > left and left < 25:
                break
            take = min(t["mins"], left)
            part = " (continued)" if t.get("started") else ""
            if take < t["mins"]:
                part += " (part)"
            blocks.append({"course": best["name"], "label": t["label"] + part, "mins": take, "id": t["id"]})
            if day > t["deadline"]:
                best["late"] += 1
            t["mins"] -= take
            t["started"] = True
            left -= take
            used[best["name"]] = used.get(best["name"], 0) + 1
        for c in courses:
            if c["exam"] == day:
                blocks.append({"course": c["name"], "label": f"EXAM {c['name']}", "mins": c["duration"], "exam": True,
                               "time": c.get("time")})
        if blocks:
            t0 = datetime.datetime.combine(day, datetime.time(hh, mm))
            for b in blocks:
                if b.get("exam"):
                    eh, em = [int(x) for x in str(b.get("time") or "09:00").split(":")]
                    b["start"] = datetime.datetime.combine(day, datetime.time(eh, em)).strftime("%H:%M")
                    b["end"] = (datetime.datetime.combine(day, datetime.time(eh, em)) + TD(minutes=b["mins"])).strftime("%H:%M")
                    continue
                b["start"] = t0.strftime("%H:%M")
                t0 += TD(minutes=b["mins"])
                b["end"] = t0.strftime("%H:%M")
                t0 += TD(minutes=10)
            days[iso] = blocks
        day += TD(days=1)
    for c in courses:
        short = sum(t["mins"] for t in c["tasks"] if t["mins"] > 0)
        if short:
            warnings.append(f"{c['name']}: {short / 60:.1f} h of study did not fit before the exam on {c['exam']}. "
                            "Start earlier, add minutes per day, or drop chapters you already know (\"completed\").")
        if c["late"]:
            warnings.append(f"{c['name']}: {c['late']} block(s) land after their target date (chapters should end 4 days before the exam).")
    pdir = WORKSPACE / "planner"
    pdir.mkdir(exist_ok=True)
    (pdir / "study-plan.json").write_text(json.dumps({"generated": D.today().isoformat(), "days": days},
                                                     ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# Study plan", "", f"> Generated {D.today().isoformat()} from planner/exams.json. Re-run `guide.py schedule` "
          "whenever things change; it starts from the `start` date in exams.json.", ""]
    if warnings:
        md += ["## Warnings", ""] + [f"- {w}" for w in warnings] + [""]
    md += ["## Exams", "", "| Course | Date | Days left (from start) |", "|---|---|---|"]
    for c in sorted(courses, key=lambda c: c["exam"]):
        md.append(f"| {c['name']} | {c['exam'].isoformat()} {c.get('time') or ''} | {(c['exam'] - start).days} |")
    md.append("")
    for iso, blocks in days.items():
        d = D.fromisoformat(iso)
        total = sum(b["mins"] for b in blocks if not b.get("exam"))
        md += [f"### {WEEKDAYS[d.weekday()]} {iso} · {total} min", ""]
        for b in blocks:
            who = "" if b["course"] == "ALL" else f"**{b['course']}** · "
            md.append(f"- {b['start']}-{b['end']} {who}{b['label']}" + ("" if b.get("exam") else f" ({b['mins']} min)"))
        md.append("")
    (pdir / "study-plan.md").write_text("\n".join(md), encoding="utf-8")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Study Guides//Planner//EN", "CALSCALE:GREGORIAN",
           "X-WR-CALNAME:Study plan"]
    n = 0
    for iso, blocks in days.items():
        for b in blocks:
            n += 1
            ds = iso.replace("-", "")
            summary = (f"EXAM: {b['course']}" if b.get("exam")
                       else ("Study Hub review" if b["course"] == "ALL" else f"{b['course']} · {b.get('id', '')}"))
            ics += ["BEGIN:VEVENT", f"UID:{ds}-{n}@study-guides", f"DTSTAMP:{stamp}",
                    f"DTSTART:{ds}T{b['start'].replace(':', '')}00", f"DTEND:{ds}T{b['end'].replace(':', '')}00",
                    ics_fold("SUMMARY:" + ics_escape(summary)), ics_fold("DESCRIPTION:" + ics_escape(b["label"])),
                    "END:VEVENT"]
    ics.append("END:VCALENDAR")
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


SAFE_MATH = {"sum": "sum", "exp": "math.exp", "log": "math.log", "ln": "math.log", "sqrt": "math.sqrt", "abs": "abs",
             "pow": "pow", "min": "min", "max": "max", "round": "round"}


def eval_expr(expr: str, values: dict) -> float:
    """Evaluate a drill formula written in the shared JS/Python subset: + - * / ** ( ),
    numbers, input names and exp, log, ln, sqrt, abs, pow, min, max, round, sum."""
    import math
    if not re.fullmatch(r"[\w\s.+\-*/(),\[\]]*", expr):
        raise ValueError("only + - * / ** ( ) [ ] , numbers, input names and math functions are allowed")
    names = set(re.findall(r"[A-Za-z_]\w*", expr))
    unknown = names - set(values) - set(SAFE_MATH)
    if unknown:
        raise ValueError("unknown names: " + ", ".join(sorted(unknown)))
    def _sum(*args):
        if len(args) == 1 and isinstance(args[0], (list, tuple)):
            return sum(args[0])
        return sum(args)
    env = {"math": math, "abs": abs, "pow": pow, "min": min, "max": max, "round": round, "sum": _sum}
    env.update({k: float(v) if isinstance(v, (int, float)) else v for k, v in values.items()})
    py = re.sub(r"\b(exp|log|ln|sqrt)\b(?=\s*\()", lambda m: SAFE_MATH[m.group(1)], expr)
    return float(eval(py, {"__builtins__": {}}, env))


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


# ---------- judge pass: a second model answers the questions blind ----------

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
    items = [q for q in bank_items if q.get("kind") == "mcq" or
             (q.get("kind") == "formula_drill" and q.get("drill_type") == "apply" and q.get("numeric"))]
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
    got = load_json(ans) or {}
    problems = 0
    for q in items:
        a = got.get(q["id"]) or {}
        given, flag = a.get("answer"), (a.get("flag") or "").strip()
        if q["kind"] == "mcq":
            idx = "ABCD".index(given.strip().upper()[0]) if isinstance(given, str) and given.strip()[:1].upper() in "ABCD" else given
            ok = idx == q["correct"]
            want = "ABCD"[q["correct"]]
        else:
            num = q["numeric"]
            try:
                ok = abs(float(given) - num["answer"]) <= max(num.get("tolerance", 0.01), abs(num["answer"]) * 1e-6)
            except (TypeError, ValueError):
                ok = False
            want = num["answer"]
        if not ok or flag:
            problems += 1
            print(f"CHECK   {q['id']}: key {want}, blind answer {given!r}" + (f", flagged: {flag}" if flag else ""))
    print(f"Judge {uid}: {len(items) - problems}/{len(items)} agree with the key." +
          (" Fix or rewrite every CHECK line (the key, the question or the chapter), then delete the answers file." if problems else ""))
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
            txt = " ".join(ln.lstrip("> ").strip() for ln in m.group(1).splitlines()).strip()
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
    cols = "| Unitate | Capcană |" if ro else "| Unit | Trap |"
    return "\n".join([f"# {title}", "", f"> {note}", "", cols, "|---|---|"] +
                     [f"| {uid} | {txt.replace('|', '/')} |" for uid, txt in uniq]) + "\n"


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
    if budget_total > SOFT_LIMIT_PAGES:
        print(f"WARNING: planned budget {budget_total:.0f} > {SOFT_LIMIT_PAGES} pages.")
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
            plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{uid}: {old} -> {new_status}")
            return 0
    sys.exit(f"Item '{uid}' not found in plan.json.")


def cmd_finish(course_dir: Path, extra=()) -> int:
    """Scoped validate + coverage + pages + mark done + commit in one call."""
    if not extra:
        sys.exit('Usage: guide.py finish "<course>" <ID>')
    uid = extra[0].upper()
    plan = load_plan(course_dir)
    items = plan.get("items", [])
    it = next((x for x in items if str(x.get("id", "")).upper() == uid), None)
    if it is None:
        sys.exit(f"Item '{uid}' not found in plan.json.")
    if cmd_validate(course_dir, extra=[uid]):
        print("Finish aborted: fix validation errors first.")
        return 1
    if it.get("kind") in ("course", "seminar"):
        cmd_coverage(course_dir, extra=[uid])
    pages_rc = cmd_pages(course_dir, extra=[uid])
    cmd_set_status(course_dir, extra=[uid, "done"])
    cmd_commit(course_dir, extra=[uid, "done"])
    nxt = next((x for x in items if str(x.get("id", "")).upper() != uid and x.get("status") != "done"), None)
    print(f"Next: {nxt['id']} - {nxt.get('title', '')}" if nxt else "All items done -> run guide.py export")
    return 1 if pages_rc else 0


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
            if not (course_dir / src).exists():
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
    if sum(float(it.get("pages", 0)) for it in items) > SOFT_LIMIT_PAGES:
        W(f"plan.json: item budgets add up to more than {SOFT_LIMIT_PAGES} pages")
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
            if "$" in f.get("latex", ""):
                E(f"formulas.json {fid}: latex must not contain $ signs")
            for v in f.get("variables", []):
                if not v.get("symbol") or not v.get("meaning"):
                    E(f"formulas.json {fid}: every variable needs symbol and meaning")
            if f.get("unit") and f["unit"] not in unit_ids:
                W(f"formulas.json {fid}: unit '{f['unit']}' is not a lecture/seminar in plan")
            if not f.get("common_mistakes"):
                W(f"formulas.json {fid}: no common_mistakes")
            mem = f.get("memory") or {}
            n_aids = sum(1 for k in MEMORY_AIDS if mem.get(k))
            if n_aids < 3:
                W(f"formulas.json {fid}: only {n_aids} memory aid(s); write at least 3 of {', '.join(MEMORY_AIDS)}")
            for ch in mem.get("chunks", []) or []:
                if not isinstance(ch, dict) or not ch.get("part") or not ch.get("meaning"):
                    E(f"formulas.json {fid}: each memory.chunks entry needs 'part' and 'meaning'")
        for fid, f in formulas.items():
            for rel in f.get("related", []):
                if rel not in formulas:
                    W(f"formulas.json {fid}: related id {rel} not found")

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
                elif not q.get("expected_answer"):
                    W(f"question_bank.json {qid}: drill has no expected_answer")
            elif kind == "mcq":
                opts = q.get("options") or []
                if len(opts) != 4:
                    E(f"question_bank.json {qid}: mcq needs exactly 4 options")
                elif len(set(o.strip() for o in opts)) != 4:
                    E(f"question_bank.json {qid}: mcq options must be distinct")
                if q.get("correct") not in (0, 1, 2, 3):
                    E(f"question_bank.json {qid}: 'correct' must be 0-3")
                for fid in q.get("formula_ids", []) or []:
                    if fdata is not None and fid not in formulas:
                        E(f"question_bank.json {qid}: formula id {fid} not in formulas.json")
                if len(opts) == 4 and q.get("correct") in (0, 1, 2, 3):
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
                if it["kind"] == "course" and c.get("feynman", 0) < 2:
                    W(f"{it['id']}: only {c.get('feynman', 0)} feynman item(s) (aim for 3-5)")
    for fid in formulas:
        if qdata is not None and fid not in drilled:
            W(f"{fid}: no formula_drill in question_bank.json")

    # markdown units
    referenced = set()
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
        if md.count("$$") % 2:
            E(f"{it.get('output')}: unbalanced $$ (odd count)")
        flags += md.count("[!warning] Check")
    for fid in formulas:
        if fid not in referenced:
            W(f"{fid}: in formulas.json but not referenced in any unit")

    for msg in errors:
        print("ERROR   " + msg)
    hidden_w = 0
    for msg in warnings:
        if unit_filter and not re.search(rf"(?<![A-Za-z0-9]){re.escape(unit_filter)}(?![A-Za-z0-9])", msg):
            hidden_w += 1
            continue
        print("WARNING " + msg)
    if hidden_w:
        print(f"(+{hidden_w} warning(s) in other units)")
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
        note = "OVER by >15%: tighten" if budget and actual > 1.15 * budget else ""
        if not unit_filter or str(it.get("id", "")).upper() == unit_filter:
            print(f"{it.get('id', '?'):<11}{budget:>7.0f}{actual:>8.1f}  {note}")
    if total:
        total += COVER_PAGES
    print(f"{'TOTAL':<11}{plan.get('page_budget', 0):>7}{total:>8.1f}")
    if total > HARD_LIMIT_PAGES:
        print(f"ERROR: estimated {total:.1f} pages > {HARD_LIMIT_PAGES}. Cut before continuing.")
        return 1
    if total > SOFT_LIMIT_PAGES:
        print(f"WARNING: estimated {total:.1f} pages, close to the {HARD_LIMIT_PAGES}-page limit.")
    course = plan.get("course", course_dir.name)
    pdf = gdir / f"{course} - Study Guide.pdf"
    if pdf.exists():
        real = pdf_page_count(pdf)
        print(f"Last PDF export: {real} pages (run 'pdf' again after changes).")
        if real > HARD_LIMIT_PAGES:
            print(f"ERROR: the PDF has {real} pages > {HARD_LIMIT_PAGES}.")
            return 1
    else:
        print("Estimate only. Run 'pdf' for the real page count.")
    return 0


def formula_labels(plan) -> dict:
    ro = plan.get("language", "ro") == "ro"
    return {
        "title": "Fișă de formule" if ro else "Formula cheatsheet",
        "pre": "Formule pentru" if ro else "Formulas for",
        "pre_note": ("Recapitulează aceste {n} formule înainte de test. Apoi închide fișa: testul se dă fără ea."
                     if ro else "Review these {n} formulas before the test, then close this sheet: the test is taken without it."),
        "where": "unde" if ro else "where",
        "use": "Se folosește" if ro else "Use when",
        "assume": "Ipoteze" if ro else "Assumptions",
        "mistake": "Atenție" if ro else "Watch out",
    }


def _tex_table_safe(latex: str) -> str:
    """Keep LaTeX safe inside a Markdown table cell (no raw pipe or newline chars)."""
    s = re.sub(r"\s+", " ", str(latex or "")).strip()
    s = s.replace(r"\|", r"\Vert ")
    s = re.sub(r"(?<!\\)\|", r"\\vert ", s)
    return s


def _prose_table_safe(text: str) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    # Replace bare pipes outside $...$ with '/' and inside $...$ with '\vert '
    parts = re.split(r"(\$[^$]*\$)", s)
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 1 and len(part) >= 2:
            out.append("$" + _tex_table_safe(part[1:-1]) + "$")
        else:
            out.append(part.replace("|", "/"))
    return "".join(out)


def _short_vars(variables) -> str:
    parts = []
    total = 0
    for v in variables or []:
        sym = _tex_table_safe(v.get("symbol", ""))
        m = _prose_table_safe(v.get("meaning", ""))
        if not sym or not m:
            continue
        piece = f"${sym}$={m}"
        if parts and total + len(piece) > 130:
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
                lines += ["| ID | Name | Formula |", "|---|---|---|"]
            else:
                lines += ["| ID | Name & Formula | Variables & Use |", "|---|---|---|"]
            in_table = True
        sup = " [S]" if f.get("supplement") else ""
        name = _prose_table_safe(f.get("name", ""))
        ltx = _tex_table_safe(f.get("latex", ""))
        use = _prose_table_safe(f.get("when_to_use", ""))
        if compact:
            lines.append(f"| `{f['id']}` | **{name}**{sup} | ${ltx}$ |")
        else:
            vtxt = _short_vars(f.get("variables", []))
            use_short = use if len(use) <= 95 else use[:92].rsplit(" ", 1)[0] + "…"
            desc = (vtxt + "; " if vtxt else "") + (f"*{use_short}*" if use_short else "")
            lines.append(f"| `{f['id']}` | **{name}**{sup} · ${ltx}$ | {desc} |")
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
                parts.append(demote_headings(traps.strip()))
        toc.append(f"- {it['id']} · {it.get('title', '')}")
        parts.append(demote_headings(read_text(out).strip()))
    if not parts:
        sys.exit("Nothing to assemble yet.")
    today = datetime.date.today().isoformat()
    head = [f"# {course} · Study Guide", "",
            f"> Assembled {today} from {len(parts)} parts · sources: the course files in this folder", "",
            "## Cuprins · Contents", ""] + toc + [""]
    text = "\n".join(head) + "\n\n---\n\n" + "\n\n---\n\n".join(parts) + "\n"
    target = gdir / f"{course} - Study Guide.md"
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
    for name in ("app.css", "ui.css", "ui.js", "app.js"):
        shutil.copy2(SYSTEM_DIR / "app" / name, dest / "assets" / name)


def script_json(obj) -> str:
    """JSON that is safe to put inside a <script> element."""
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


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


def cmd_pdf(course_dir: Path, md_path: Path = None, out: Path = None, title: str = None, mode: str = "guide") -> int:
    plan = load_plan(course_dir)
    gdir = guide_dir(course_dir)
    course = plan.get("course", course_dir.name)
    if md_path is None:
        cmd_assemble(course_dir)
        md_path = gdir / f"{course} - Study Guide.md"
    if not md_path.exists():
        sys.exit("Nothing to print yet.")
    build = gdir / "_build" / "pdf"
    copy_assets(build)
    shutil.copy2(SYSTEM_DIR / "pdf" / "print.css", build / "assets" / "print.css")
    lang = plan.get("language", "ro")
    html = (SYSTEM_DIR / "pdf" / "print.html").read_text(encoding="utf-8")
    html = (html.replace("__LANG__", lang)
                .replace("__MODE__", mode)
                .replace("__TITLE__", title or f"{course} - Study Guide")
                .replace("__MARKDOWN_JSON__", script_json(read_text(md_path))))
    page = build / "print.html"
    page.write_text(html, encoding="utf-8")
    out = out or gdir / f"{course} - Study Guide.pdf"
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
    print(f"Wrote {out} ({pages} pages).")
    if pages > HARD_LIMIT_PAGES:
        print(f"ERROR: {pages} pages > {HARD_LIMIT_PAGES}. Tighten the longest units, then run pdf again.")
        return 1
    return 0


# ---------- practice app ----------

def load_exams() -> dict:
    return load_json(WORKSPACE / "planner" / "exams.json") or {}


def course_app_data(course_dir: Path) -> dict:
    """Everything the practice app needs for one course."""
    plan = load_plan(course_dir)
    merge_parts(course_dir)
    gdir = guide_dir(course_dir)
    course = plan.get("course", course_dir.name)
    fdata = load_json(gdir / "formulas.json") or {"formulas": []}
    qdata = load_json(gdir / "question_bank.json") or {"items": []}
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
                "markdown": read_text(out_path) if out_path.is_file() else "",
            })
    exam = None
    exam_item = next((it for it in plan.get("items", []) if it.get("kind") == "exam"), None)
    if exam_item and (gdir / exam_item.get("output", "")).is_file():
        exam = {"format": plan.get("exam_format") or {}, "markdown": read_text(gdir / exam_item["output"])}
    exam_date = None
    for e in load_exams().get("exams", []):
        if e.get("course") in (course, course_dir.name):
            exam_date = e.get("date")
    return {
        "course": course,
        "language": plan.get("language", "ro"),
        "generated": datetime.date.today().isoformat(),
        "units": units,
        "formulas": fdata.get("formulas", []),
        "items": qdata.get("items", []),
        "exam": exam,
        "examDate": exam_date,
    }


def write_one_file_app(app: Path, out: Path) -> None:
    """The same app as a single HTML file (styles, scripts and fonts inside), for a phone or to send on its own."""
    def css(m):
        p = app / m.group(1)
        text = re.sub(r',url\([^)]*\.(?:woff|ttf)\) format\("[a-z]+"\)', "", p.read_text(encoding="utf-8"))
        text = re.sub(r"url\(([^)]*\.woff2)\)", lambda k: "url(data:font/woff2;base64,"
                      + base64.b64encode((p.parent / k.group(1).strip("\"'")).read_bytes()).decode() + ")", text)
        return "<style>" + text + "</style>"
    html = (app / "index.html").read_text(encoding="utf-8")
    html = re.sub(r'<link rel="stylesheet" href="([^"]+)">', css, html)
    html = re.sub(r'<script src="([^"]+)"></script>', lambda m: "<script>"
                  + (app / m.group(1)).read_text(encoding="utf-8").replace("</script", "<\\/script") + "</script>", html)
    out.write_text(html, encoding="utf-8")


def cmd_app(course_dir: Path) -> int:
    gdir = guide_dir(course_dir)
    data = course_app_data(course_dir)
    course = data["course"]
    units = data["units"]
    app = gdir / "app"
    copy_assets(app)
    copy_app_shell(app)
    (app / "data.js").write_text("window.APP_DATA = " + script_json(data) + ";\n", encoding="utf-8")
    write_one_file_app(app, gdir / f"{course} - Practice App (one file).html")
    write_hub_bundle()
    kinds = {}
    for q in data["items"]:
        kinds[q.get("kind")] = kinds.get(q.get("kind"), 0) + 1
    print(f"Wrote {app / 'index.html'}: {len(units)} chapters, {len(data['formulas'])} formulas, "
          + ", ".join(f"{v} {k}" for k, v in sorted(kinds.items())))
    legacy_html = gdir / f"{course} - Practice App.html"
    exe = ensure_desktop_app()
    if exe:
        lnk = gdir / f"{course} - Practice App.lnk"
        icon = DESKTOP_DIR / "app_icon.ico"
        ok = make_windows_shortcut(
            lnk, exe, f'--course "{course}"', WORKSPACE,
            icon=icon if icon.is_file() else None,
            description=f"{course} · practice app",
        )
        if ok:
            if legacy_html.exists():
                legacy_html.unlink()
            print(f"Open the desktop app by double-clicking: {lnk}")
            return 0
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
    cmd_app(course_dir)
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

    class LocalOnly(http.server.SimpleHTTPRequestHandler):
        def send_head(self):
            if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                return self.send_error(403)
            return super().send_head()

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
    if (WORKSPACE / "Study Hub.html").exists():
        urls.append(("Study Hub", f"{base}/" + urllib.parse.quote("Study Hub.html")))
    for d in course_dirs():
        gdir = guide_dir(d)
        for app_html in sorted(gdir.glob("* - Practice App.html")):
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
        print(f"  (No built apps yet. Root: {base}/)")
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
                                            "export", "merge", "extract", "usage", "sync-agents",
                                            "commit", "weak", "review-pdf", "hub", "open", "desktop-build", "schedule", "serve", "digest", "judge", "coverage"])
    parser.add_argument("course_dir", nargs="?", help='e.g. "Courses/Investitii directe" (not needed for sync-agents, hub, open, desktop-build, schedule, serve)')
    parser.add_argument("extra", nargs="*", help="set-status: ID status; finish/validate/pages: ID; commit: message; weak: progress file; review-pdf: R1; digest: unit IDs or all; serve: [port] [--open]")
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
    unit_extra = [args.unit] if args.unit else list(args.extra)
    if args.command in ("commit", "weak", "review-pdf", "digest", "judge", "coverage", "set-status", "finish", "next"):
        return {"commit": cmd_commit, "weak": cmd_weak, "review-pdf": cmd_review_pdf,
                "digest": cmd_digest, "judge": cmd_judge, "coverage": cmd_coverage,
                "set-status": cmd_set_status, "finish": cmd_finish, "next": cmd_next}[args.command](course_dir, args.extra)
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
