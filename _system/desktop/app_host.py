#!/usr/bin/env python3
"""Native desktop host for the Study Guides practice app.

Runs a localhost-only API + static asset server backed by SQLite
(`_hub/study_guides.db`) and displays the app inside a native OS window
powered by pywebview (Edge WebView2 on Windows). Falls back to Edge/Chrome
--app= mode if pywebview is unavailable.
"""
from __future__ import annotations

import argparse
import datetime
import functools
import http.server
import json
import mimetypes
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from pathlib import Path

MATERIAL_EXTS = ("*.pdf", "*.pptx", "*.docx", "*.xlsx", "*.xls", "*.ipynb", "*.md", "*.txt")
BAD_COURSE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def resolve_workspace(cli_arg: str | None = None) -> Path:
    if cli_arg:
        return Path(cli_arg).resolve()
    if getattr(sys, "frozen", False):
        here = Path(sys.executable).resolve().parent
        for cand in (here, *here.parents):
            if (cand / "_system").is_dir() or (cand / "Courses").is_dir():
                return cand
        return here
    return Path(__file__).resolve().parents[2]


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


# ---------- merging the changes of two open windows ----------
# Keep in step with mergeEntry and applyChanges in _system/app/app.js.

LISTS = {"log": 3000, "exams": 0, "testHistory": 30}      # how many entries are kept (0 = all)
COUNTERS = ("seen", "correct", "sureWrong", "attempts", "s", "f",
            "xp", "n", "right", "cards", "talks", "tests", "levels", "perfect")


def _num(x) -> float:
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else 0


def merge_entry(section: str, was, mine, now):
    """Add one entry's change (was -> mine) to the saved entry: counters add up, for the rest the newer answer wins."""
    if now is None or was == now or mine == now:
        return mine
    if isinstance(mine, list) and isinstance(now, list):
        return now + [x for x in mine if x not in now]
    if not isinstance(mine, dict) or not isinstance(now, dict):
        return mine
    now_is_newer = _num(now.get("last")) > _num(mine.get("last"))
    if section == "cards":
        return now if now_is_newer else mine
    was = was if isinstance(was, dict) else {}
    newer, older = (now, mine) if now_is_newer else (mine, now)
    out = {}
    for f in [*older, *newer]:
        if f in out:
            continue
        m, n = mine.get(f), now.get(f)
        if f in COUNTERS:
            out[f] = max(0, _num(n) + _num(m) - _num(was.get(f)))
        elif f == "best":
            out[f] = max(_num(m), _num(n))
        elif isinstance(m, dict) and isinstance(n, dict):
            out[f] = merge_entry("", was.get(f), m, n)
        else:
            out[f] = newer[f] if f in newer else older[f]
    return out


def apply_changes(state: dict, changes: dict) -> dict:
    """The saved progress with one window's changes added: {"add": {list: [entries]}, "set": {section: {id: [old, new]} or [old, new]}}."""
    out = dict(state) if isinstance(state, dict) else {}
    for k, keep in LISTS.items():
        fresh = (changes.get("add") or {}).get(k)
        if not fresh:
            continue
        have = out.get(k) if isinstance(out.get(k), list) else []
        have = have + [x for x in fresh if x not in have]
        if k == "log":
            have.sort(key=lambda x: _num(x.get("t")) if isinstance(x, dict) else 0)
        out[k] = have[-keep:] if keep else have
    for k, c in (changes.get("set") or {}).items():
        if isinstance(c, list):
            old, new = c
            now = out.get(k)
            if k == "newToday" and isinstance(now, dict) and isinstance(new, dict) and now.get("day") == new.get("day"):
                before = _num(old.get("n")) if isinstance(old, dict) and old.get("day") == new.get("day") else 0
                out[k] = {"day": new.get("day"), "n": _num(now.get("n")) + _num(new.get("n")) - before}
            else:
                out[k] = new
            continue
        section = dict(out[k]) if isinstance(out.get(k), dict) else {}
        for key, (old, new) in c.items():
            section[key] = merge_entry(k, old, new, section.get(key))
        out[k] = section
    return out


class StudyDB:
    """Thread-safe SQLite store for progress, settings, and events."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=15)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS course_state (
                    course TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS study_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    course TEXT NOT NULL,
                    ts INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    item_id TEXT,
                    ok INTEGER,
                    extra_json TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_events_course_ts
                    ON study_events(course, ts);
                CREATE TABLE IF NOT EXISTS state_backup (
                    course TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    saved_at TEXT NOT NULL
                );
                """
            )
            try:    # counts the saves, so a window can tell that another one saved in between
                self._conn.execute("ALTER TABLE course_state ADD COLUMN rev INTEGER NOT NULL DEFAULT 0")
            except sqlite3.OperationalError:
                pass    # the column is already there
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except Exception:
                pass

    def get_all_states(self) -> dict:
        out: dict = {}
        with self._lock:
            rows = self._conn.execute("SELECT course, state_json FROM course_state").fetchall()
        for course, raw in rows:
            try:
                out[course] = json.loads(raw)
            except Exception:
                continue
        return out

    def get_state(self, course: str):
        with self._lock:
            row = self._conn.execute(
                "SELECT state_json FROM course_state WHERE course = ?", (course,)
            ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row[0])
        except Exception:
            return None

    def get_revs(self) -> dict:
        with self._lock:
            return dict(self._conn.execute("SELECT course, rev FROM course_state").fetchall())

    def get_backups(self) -> dict:
        """The day on which each course's progress was replaced by an import or a reset."""
        with self._lock:
            rows = self._conn.execute("SELECT course, saved_at FROM state_backup").fetchall()
        return {course: saved_at[:10] for course, saved_at in rows}

    def _write_state(self, course: str, state: dict) -> None:
        self._conn.execute(
            """
            INSERT INTO course_state (course, state_json, updated_at, rev)
            VALUES (?, ?, ?, 1)
            ON CONFLICT(course) DO UPDATE SET
                state_json = excluded.state_json,
                updated_at = excluded.updated_at,
                rev = rev + 1
            """,
            (course, json.dumps(state, ensure_ascii=False), now_iso()),
        )

    def _read_state(self, course: str) -> tuple:
        row = self._conn.execute("SELECT state_json, rev FROM course_state WHERE course = ?", (course,)).fetchone()
        if not row:
            return None, 0
        try:
            return json.loads(row[0]), row[1]
        except Exception:
            return None, row[1]

    def _backup(self, course: str) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO state_backup (course, state_json, saved_at)
            SELECT course, state_json, ? FROM course_state WHERE course = ?
            """,
            (now_iso(), course),
        )

    def _add_events(self, course: str, events: list | None) -> None:
        for ev in events or []:
            if not isinstance(ev, dict):
                continue
            ok_val = ev.get("ok")
            extra = {k: v for k, v in ev.items() if k not in ("t", "kind", "id", "ok")}
            key = (course, int(ev.get("t") or 0), str(ev.get("kind") or ""), str(ev.get("id") or ""))
            if self._conn.execute(
                "SELECT 1 FROM study_events WHERE course = ? AND ts = ? AND kind = ? AND item_id = ?", key
            ).fetchone():
                continue    # a save that was sent twice
            self._conn.execute(
                "INSERT INTO study_events (course, ts, kind, item_id, ok, extra_json) VALUES (?, ?, ?, ?, ?, ?)",
                (*key, None if ok_val is None else (1 if ok_val else 0),
                 json.dumps(extra, ensure_ascii=False) if extra else None),
            )

    def set_state(self, course: str, state: dict, events: list | None = None, backup: bool = False) -> int:
        """Replace a course's progress; with backup, the previous progress is kept for restore(). Returns the revision."""
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            if backup:
                self._backup(course)
            self._write_state(course, state)
            self._add_events(course, events)
            return self._read_state(course)[1]

    def merge_state(self, course: str, changes: dict, events: list | None, client_rev: int) -> tuple:
        """Add one window's changes. Returns (revision, state), where state is None when no other window saved
        since this one last heard from the database."""
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            state, rev = self._read_state(course)
            merged = apply_changes(state or {}, changes)
            self._write_state(course, merged)
            self._add_events(course, events)
            return self._read_state(course)[1], (merged if rev != client_rev else None)

    def restore(self, course: str) -> tuple:
        """Swap the progress with the copy kept at the last import or reset. Returns (state, revision)."""
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            row = self._conn.execute("SELECT state_json FROM state_backup WHERE course = ?", (course,)).fetchone()
            if not row:
                raise ValueError("There is no earlier progress to restore.")
            state = json.loads(row[0])
            self._backup(course)
            self._write_state(course, state)
            return state, self._read_state(course)[1]

    def get_settings(self) -> dict:
        with self._lock:
            row = self._conn.execute(
                "SELECT value_json FROM app_settings WHERE key = 'settings'"
            ).fetchone()
        if not row:
            return {}
        try:
            val = json.loads(row[0])
            return val if isinstance(val, dict) else {}
        except Exception:
            return {}

    def get_theme(self) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT value_json FROM app_settings WHERE key = 'theme'"
            ).fetchone()
        if not row:
            return None
        try:
            val = json.loads(row[0])
            return val if val in ("light", "dark") else None
        except Exception:
            return None

    def set_settings(self, settings: dict | None = None, theme: str | None = None) -> None:
        """Save the given settings; the ones that are not named stay as they are."""
        ts_str = now_iso()
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            if isinstance(settings, dict):
                row = self._conn.execute("SELECT value_json FROM app_settings WHERE key = 'settings'").fetchone()
                try:
                    old = json.loads(row[0]) if row else {}
                except Exception:
                    old = {}
                settings = {**(old if isinstance(old, dict) else {}), **settings}
                self._conn.execute(
                    """
                    INSERT INTO app_settings (key, value_json, updated_at)
                    VALUES ('settings', ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value_json = excluded.value_json,
                        updated_at = excluded.updated_at
                    """,
                    (json.dumps(settings, ensure_ascii=False), ts_str),
                )
            if theme in ("light", "dark"):
                self._conn.execute(
                    """
                    INSERT INTO app_settings (key, value_json, updated_at)
                    VALUES ('theme', ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value_json = excluded.value_json,
                        updated_at = excluded.updated_at
                    """,
                    (json.dumps(theme), ts_str),
                )

    def get_stats(self) -> dict:
        with self._lock:
            n_courses = self._conn.execute("SELECT COUNT(*) FROM course_state").fetchone()[0]
            n_events = self._conn.execute("SELECT COUNT(*) FROM study_events").fetchone()[0]
        return {"courses": int(n_courses), "events": int(n_events)}


def safe_course_name(raw: str) -> str:
    name = (raw or "").strip()
    if not name or name in (".", ".."):
        raise ValueError("Course name cannot be empty.")
    if ".." in name or "/" in name or "\\" in name or BAD_COURSE_CHARS.search(name):
        raise ValueError("Course name contains invalid characters.")
    return name


def safe_course_dir(ws: Path, name: str) -> Path:
    clean = safe_course_name(name)
    root = (ws / "Courses").resolve()
    target = (root / clean).resolve()
    if target.parent != root:
        raise ValueError("Invalid course folder.")
    return target


def list_workspace_courses(ws: Path) -> list[dict]:
    root = ws / "Courses"
    if not root.is_dir():
        return []
    out = []
    for d in sorted(root.iterdir()):
        if not d.is_dir() or d.name.startswith("."):
            continue
        files = sorted(
            f.name for f in d.iterdir()
            if f.is_file() and not f.name.startswith(".")
        )
        gdir = d / "_guide"
        plan_path = gdir / "plan.json"
        course_title = d.name
        if plan_path.is_file():
            try:
                plan = json.loads(plan_path.read_text(encoding="utf-8"))
                course_title = plan.get("course") or d.name
            except Exception:
                pass
        pdfs = sorted(gdir.glob("* - Study Guide.pdf")) if gdir.is_dir() else []
        out.append(
            {
                "name": course_title,
                "folder": d.name,
                "has_plan": plan_path.is_file(),
                "has_pdf": bool(pdfs),
                "pdf_name": pdfs[0].name if pdfs else "",
                "file_count": len(files),
                "files": files[:40],
            }
        )
    return out


def find_course_folder(ws: Path, course_name: str) -> Path:
    """Resolve either a folder name or a plan.json course display title."""
    root = ws / "Courses"
    if not root.is_dir():
        return safe_course_dir(ws, course_name)
    direct = root / course_name
    if direct.is_dir() and not (".." in course_name or "/" in course_name or "\\" in course_name):
        return direct.resolve()
    for d in root.iterdir():
        if not d.is_dir():
            continue
        plan_path = d / "_guide" / "plan.json"
        if plan_path.is_file():
            try:
                plan = json.loads(plan_path.read_text(encoding="utf-8"))
                if plan.get("course") == course_name:
                    return d.resolve()
            except Exception:
                pass
    return safe_course_dir(ws, course_name)


def copy_uploaded_files(course_dir: Path, src_paths: list[str]) -> list[str]:
    course_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for raw in src_paths:
        src = Path(raw)
        if not src.is_file():
            continue
        dest = course_dir / src.name
        n = 1
        while dest.exists():
            dest = course_dir / f"{src.stem} ({n}){src.suffix}"
            n += 1
        shutil.copy2(src, dest)
        copied.append(dest.name)
    return copied


def open_native_path(target: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(str(target))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(target)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(["xdg-open", str(target)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def pick_material_files(window_ref: dict) -> list[str]:
    win = window_ref.get("window")
    if win is not None:
        try:
            import webview  # type: ignore
            dlg_type = getattr(webview, "OPEN_DIALOG", 10)
            if hasattr(webview, "FileDialog"):
                dlg_type = webview.FileDialog.OPEN
            res = win.create_file_dialog(
                dlg_type,
                allow_multiple=True,
                file_types=(
                    "Course materials (*.pdf;*.pptx;*.docx;*.xlsx;*.xls;*.ipynb;*.md;*.txt)",
                    "All files (*.*)",
                ),
            )
            if res:
                return [str(p) for p in res]
            return []
        except Exception:
            pass
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        paths = filedialog.askopenfilenames(
            title="Select course materials to add",
            filetypes=[
                ("Course materials", " ".join(MATERIAL_EXTS)),
                ("PDF files", "*.pdf"),
                ("All files", "*.*"),
            ],
        )
        root.destroy()
        return [str(p) for p in paths]
    except Exception:
        return []


def onboarding_html(boot: dict) -> str:
    boot_json = json.dumps(boot, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Study Hub · Setup</title>
<style>
  body {{ font-family: -apple-system, Segoe UI, sans-serif; background: #0f172a; color: #f1f5f9;
         margin: 0; display: flex; align-items: center; justify-content: center; min-height: 100vh; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 16px; padding: 2rem;
           max-width: 560px; width: 92%; box-shadow: 0 20px 50px rgba(0,0,0,0.4); }}
  h1 {{ margin: 0 0 0.5rem; font-size: 1.5rem; }}
  p {{ color: #94a3b8; line-height: 1.5; }}
  input {{ width: 100%; box-sizing: border-box; padding: 0.7rem 0.9rem; border-radius: 10px;
           border: 1px solid #475569; background: #0f172a; color: #f8fafc; font-size: 1rem; margin: 0.75rem 0; }}
  button {{ background: #0d9488; color: #fff; border: 0; padding: 0.75rem 1.25rem; border-radius: 10px;
            font-weight: 600; cursor: pointer; font-size: 0.95rem; }}
  button:hover {{ background: #0f766e; }}
  #msg {{ margin-top: 1rem; color: #5eead4; font-size: 0.92rem; }}
</style>
<script>window.DESKTOP_BOOT = {boot_json};</script>
</head>
<body>
  <div class="card">
    <h1>Study Hub · Practice App</h1>
    <p>No built courses yet. Create a course folder and upload your lecture/seminar files, then run <code>/study-plan &lt;Course&gt;</code> in your agent to generate the study guide and question database.</p>
    <input id="cname" placeholder="Course name (e.g. Corporate Finance)">
    <button id="go">Create Course &amp; Upload Materials</button>
    <div id="msg"></div>
  </div>
  <script>
    const boot = window.DESKTOP_BOOT;
    document.getElementById("go").addEventListener("click", async () => {{
      const name = document.getElementById("cname").value.trim();
      const msg = document.getElementById("msg");
      if (!name) {{ msg.textContent = "Enter a course name first."; return; }}
      const r1 = await fetch("/api/create-course", {{
        method: "POST", headers: {{ "Content-Type": "application/json", "X-App-Token": boot.token }},
        body: JSON.stringify({{ name }})
      }});
      const j1 = await r1.json();
      if (!j1.ok) {{ msg.textContent = j1.error || "Could not create course."; return; }}
      const r2 = await fetch("/api/upload-materials", {{
        method: "POST", headers: {{ "Content-Type": "application/json", "X-App-Token": boot.token }},
        body: JSON.stringify({{ course: j1.course }})
      }});
      const j2 = await r2.json();
      msg.textContent = j2.copied && j2.copied.length
        ? `Added ${{j2.copied.length}} file(s) to Courses/${{j1.course}}/. Run /study-plan ${{j1.course}} next.`
        : `Created Courses/${{j1.course}}/. No files selected.`;
    }});
  </script>
</body>
</html>"""


def pick_static_root(ws: Path, initial_course: str) -> Path | None:
    hub = ws / "_hub"
    if (hub / "index.html").is_file() and (hub / "data.js").is_file():
        return hub
    if initial_course:
        try:
            cdir = find_course_folder(ws, initial_course)
            app = cdir / "_guide" / "app"
            if (app / "index.html").is_file() and (app / "data.js").is_file():
                return app
        except Exception:
            pass
    root = ws / "Courses"
    if root.is_dir():
        for d in sorted(root.iterdir()):
            app = d / "_guide" / "app"
            if (app / "index.html").is_file() and (app / "data.js").is_file():
                return app
    return None


def make_handler(
    ws: Path,
    db: StudyDB,
    static_root: Path | None,
    initial_course: str,
    token: str,
    window_ref: dict,
):
    def build_boot(include_token: bool = True) -> dict:
        boot = {
            "desktop": True,
            "dbPath": str(db.db_path),
            "workspace": str(ws),
            "initialCourse": initial_course,
            "settings": db.get_settings(),
            "theme": db.get_theme(),
            "revs": db.get_revs(),      # read before the states: at worst a window then merges once more than needed
            "states": db.get_all_states(),
            "backups": db.get_backups(),
            "workspaceCourses": list_workspace_courses(ws),
            "dbStats": db.get_stats(),
        }
        if include_token:
            boot["token"] = token
        else:   # no token asked for, so nothing private: settings can hold an API key
            del boot["settings"], boot["states"]
        return boot

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def _send_json(self, code: int, payload: dict) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _send_html(self, html: str, code: int = 200) -> None:
            raw = html.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _is_local(self) -> bool:
            """Refuse other host names, so a web page cannot reach this server through a name that points here."""
            return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

        def _check_token(self, query: dict) -> bool:
            hdr = self.headers.get("X-App-Token", "")
            qt = (query.get("token") or [""])[0]
            return bool(token) and (secrets.compare_digest(hdr, token) or secrets.compare_digest(qt, token))

        def _read_body_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0:
                return {}
            if length > 25 * 1024 * 1024:
                raise ValueError("Payload too large.")
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:
            if not self._is_local():
                return self.send_error(403)
            parsed = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parsed.path)
            if path == "/api/bootstrap":
                return self._send_json(200, build_boot(include_token=False))
            if path == "/api/courses":
                return self._send_json(200, {"ok": True, "workspaceCourses": list_workspace_courses(ws)})
            if path in ("/", "/index.html"):
                boot = build_boot(include_token=True)
                if static_root is None or not (static_root / "index.html").is_file():
                    return self._send_html(onboarding_html(boot))
                html = (static_root / "index.html").read_text(encoding="utf-8")
                inject = (
                    "<script>window.DESKTOP_BOOT = "
                    + json.dumps(boot, ensure_ascii=False).replace("</", "<\\/")
                    + ";</script>\n"
                )
                html = html.replace("<head>", "<head>\n  " + RELOAD_IF_INCOMPLETE, 1)
                marker = '<script src="assets/app.js">'
                if marker in html:
                    html = html.replace(marker, inject + "  " + marker, 1)
                else:
                    html = html.replace("</body>", inject + "</body>", 1)
                return self._send_html(html)
            if static_root is None:
                return self.send_error(404)
            rel = path.lstrip("/")
            candidate = (static_root / rel).resolve()
            root_resolved = static_root.resolve()
            try:
                candidate.relative_to(root_resolved)
            except ValueError:
                return self.send_error(403)
            if not candidate.is_file():
                return self.send_error(404)
            ctype, _ = mimetypes.guess_type(str(candidate))
            data = candidate.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parsed.path)
            query = urllib.parse.parse_qs(parsed.query)
            if not self._is_local() or not self._check_token(query):
                return self._send_json(403, {"ok": False, "error": "Invalid session token."})
            try:
                body = self._read_body_json()
            except Exception as e:
                return self._send_json(400, {"ok": False, "error": str(e)})

            try:
                if path == "/api/state":
                    course = str(body.get("course") or "").strip()
                    state, changes = body.get("state"), body.get("changes")
                    if not course or not (isinstance(state, dict) or isinstance(changes, dict)):
                        return self._send_json(400, {"ok": False, "error": "Missing course or state."})
                    events = body.get("events") if isinstance(body.get("events"), list) else None
                    newer = None
                    if isinstance(changes, dict):
                        rev, newer = db.merge_state(course, changes, events, int(body.get("rev") or 0))
                    else:
                        rev = db.set_state(course, state, events=events, backup=bool(body.get("replace")))
                    reply = {"ok": True, "rev": rev, "dbStats": db.get_stats()}
                    if newer is not None:
                        reply["state"] = newer
                    return self._send_json(200, reply)

                if path == "/api/restore":
                    state, rev = db.restore(str(body.get("course") or "").strip())
                    return self._send_json(200, {"ok": True, "state": state, "rev": rev})

                if path == "/api/settings":
                    settings = body.get("settings") if isinstance(body.get("settings"), dict) else None
                    theme = body.get("theme") if body.get("theme") in ("light", "dark") else None
                    db.set_settings(settings=settings, theme=theme)
                    return self._send_json(200, {"ok": True})

                if path == "/api/create-course":
                    cdir = safe_course_dir(ws, str(body.get("name") or ""))
                    cdir.mkdir(parents=True, exist_ok=True)
                    return self._send_json(
                        200,
                        {"ok": True, "course": cdir.name, "workspaceCourses": list_workspace_courses(ws)},
                    )

                if path == "/api/upload-materials":
                    cdir = find_course_folder(ws, str(body.get("course") or ""))
                    selected = pick_material_files(window_ref)
                    copied = copy_uploaded_files(cdir, selected) if selected else []
                    return self._send_json(
                        200,
                        {
                            "ok": True,
                            "course": cdir.name,
                            "copied": copied,
                            "workspaceCourses": list_workspace_courses(ws),
                        },
                    )

                if path == "/api/open-pdf":
                    cdir = find_course_folder(ws, str(body.get("course") or ""))
                    pdfs = sorted((cdir / "_guide").glob("* - Study Guide.pdf"))
                    if not pdfs:
                        return self._send_json(404, {"ok": False, "error": "Study Guide PDF not found. Run /study-export first."})
                    open_native_path(pdfs[0])
                    return self._send_json(200, {"ok": True, "opened": str(pdfs[0])})

                if path == "/api/open-folder":
                    cdir = find_course_folder(ws, str(body.get("course") or ""))
                    if not cdir.is_dir():
                        return self._send_json(404, {"ok": False, "error": "Course folder not found."})
                    open_native_path(cdir)
                    return self._send_json(200, {"ok": True, "opened": str(cdir)})

                return self._send_json(404, {"ok": False, "error": f"Unknown endpoint: {path}"})
            except Exception as e:
                return self._send_json(500, {"ok": False, "error": str(e)})

    return Handler


def find_fallback_browser() -> str | None:
    env = os.environ.get("STUDY_BROWSER")
    if env and Path(env).exists():
        return env
    for p in (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ):
        if Path(p).exists():
            return p
    for n in ("msedge", "google-chrome", "chromium", "chrome"):
        found = shutil.which(n)
        if found:
            return found
    return None


# If a script or style of the page could not be loaded, load the page again (at most 3 times) instead of leaving it blank.
RELOAD_IF_INCOMPLETE = """<script>
  (function () {
    var key = "incompleteLoads", failed = false;
    addEventListener("error", function (e) {
      if (failed || !e.target || !/^(SCRIPT|LINK)$/.test(e.target.tagName || "")) return;
      failed = true;
      var n = +sessionStorage.getItem(key) || 0;
      if (n < 3) { sessionStorage.setItem(key, n + 1); setTimeout(function () { location.reload(); }, 300); }
    }, true);
    addEventListener("load", function () { if (!failed) sessionStorage.removeItem(key); });
  })();
  </script>"""


class AppServer(http.server.ThreadingHTTPServer):
    """A window asks for a dozen files at once. With Python's default queue of 5, Windows refuses some of them and the page stays blank."""
    request_queue_size = 128


def run_headless_check(url: str, token: str, ws: Path, db: StudyDB, out_path: str | None) -> int:
    import urllib.request

    res: dict = {"ok": False, "workspace": str(ws), "db_path": str(db.db_path)}
    try:
        import webview  # noqa: F401
        res["pywebview_available"] = True
    except Exception as e:
        res["pywebview_available"] = False
        res["pywebview_error"] = str(e)

    with urllib.request.urlopen(url + "/", timeout=5) as resp:
        html = resp.read().decode("utf-8")
        res["index_status"] = resp.status
        res["desktop_boot_injected"] = "window.DESKTOP_BOOT =" in html
        res["reload_guard"] = "incompleteLoads" in html

    with urllib.request.urlopen(url + "/api/bootstrap", timeout=5) as resp:
        boot = json.loads(resp.read().decode("utf-8"))
        res["bootstrap_status"] = resp.status
        res["initialCourse"] = boot.get("initialCourse", "")
        res["workspace_course_count"] = len(boot.get("workspaceCourses") or [])

    # Test SQLite write round-trip strictly on a temporary database so real user data is never polluted
    with tempfile.TemporaryDirectory() as td:
        tdb = StudyDB(Path(td) / "test.db")
        sample = {"mcq": {"Q-T1-M01": {"seen": 1, "correct": 0, "lastOk": False}}}
        tdb.set_state("_selftest", sample, events=[{"t": 123456, "kind": "mcq", "id": "Q-T1-M01", "ok": False}])
        got = tdb.get_state("_selftest")
        tdb.set_settings({"newPerDay": 15}, theme="dark")
        res["sqlite_roundtrip_ok"] = (
            got == sample
            and tdb.get_settings().get("newPerDay") == 15
            and tdb.get_theme() == "dark"
            and tdb.get_stats().get("events") == 1
        )
        # Two windows that both started from revision 1: the second save must add to the first, not replace it
        tdb.merge_state("_selftest", {"add": {}, "set": {"cards": {"a": [None, {"last": 1}]}}}, None, 1)
        _, both = tdb.merge_state("_selftest", {"add": {}, "set": {"cards": {"b": [None, {"last": 2}]}}}, None, 1)
        res["two_windows_ok"] = both is not None and sorted(both.get("cards", {})) == ["a", "b"] and both.get("mcq") == sample["mcq"]
        tdb.close()

    # Verify authenticated POST rejection without token
    req_bad = urllib.request.Request(
        url + "/api/settings",
        data=b'{"theme":"light"}',
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        urllib.request.urlopen(req_bad, timeout=5)
        res["auth_guard_ok"] = False
    except urllib.error.HTTPError as he:
        res["auth_guard_ok"] = he.code == 403

    res["ok"] = bool(
        res.get("desktop_boot_injected")
        and res.get("bootstrap_status") == 200
        and res.get("sqlite_roundtrip_ok")
        and res.get("two_windows_ok")
        and res.get("auth_guard_ok")
    )
    text = json.dumps(res, ensure_ascii=False, indent=2)
    if out_path:
        op = Path(out_path)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if res["ok"] else 1


def find_icon_path(ws: Path) -> Path | None:
    if getattr(sys, "frozen", False):
        bundle_dir = Path(getattr(sys, "_MEIPASS", ""))
        cand = bundle_dir / "app_icon.ico"
        if cand.is_file():
            return cand
    for cand in (ws / "_system" / "desktop" / "app_icon.ico", Path(__file__).resolve().parent / "app_icon.ico"):
        if cand.is_file():
            return cand
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Study Guides practice app")
    parser.add_argument("--workspace", help="Path to Study Guides workspace root")
    parser.add_argument("--course", default="", help="Course name or folder to open immediately")
    parser.add_argument("--headless-check", action="store_true", help="Verify server, injection, and SQLite without opening a GUI")
    parser.add_argument("--check-out", help="Optional JSON path to write headless check results")
    args = parser.parse_args()

    ws = resolve_workspace(args.workspace)
    db_path = ws / "_hub" / "study_guides.db"
    db = StudyDB(db_path)
    token = secrets.token_urlsafe(24)
    static_root = pick_static_root(ws, args.course)
    window_ref: dict = {"window": None}

    handler = make_handler(ws, db, static_root, args.course, token, window_ref)
    server = AppServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}"
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()

    try:
        if args.headless_check:
            return run_headless_check(url, token, ws, db, args.check_out)

        title = f"{args.course} · Practice App" if args.course else "Study Hub · Practice App"
        icon_path = find_icon_path(ws)

        try:
            import webview  # type: ignore

            win = webview.create_window(
                title,
                url + "/",
                width=1360,
                height=900,
                min_size=(960, 640),
                text_select=True,
            )
            window_ref["window"] = win
            start_kwargs: dict = {}
            if sys.platform.startswith("win"):
                start_kwargs["gui"] = "edgechromium"
            if icon_path is not None:
                start_kwargs["icon"] = str(icon_path)
            try:
                webview.start(**start_kwargs)
            except TypeError:
                start_kwargs.pop("icon", None)
                webview.start(**start_kwargs)
            return 0
        except Exception:
            browser = find_fallback_browser()
            if not browser:
                import webbrowser
                webbrowser.open(url + "/")
                try:
                    threading.Event().wait()
                except KeyboardInterrupt:
                    pass
                return 0
            profile = ws / "_hub" / f"app_profile_{port}"      # its own, or a second window would join the first and lose its server
            profile.mkdir(parents=True, exist_ok=True)
            cmd = [
                browser,
                f"--app={url}/",
                f"--user-data-dir={profile}",
                "--window-size=1360,900",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-mode",
            ]
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            proc.wait()
            shutil.rmtree(profile, ignore_errors=True)
            return 0
    finally:
        server.shutdown()
        server.server_close()
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
