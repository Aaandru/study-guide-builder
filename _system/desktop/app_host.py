#!/usr/bin/env python3
"""Native desktop host for the Study Guides practice app.

Runs a localhost-only API + static asset server backed by SQLite
(`_hub/study_guides.db`) and displays the app inside a native OS window
powered by pywebview (Edge WebView2 on Windows). Falls back to Edge/Chrome
--app= mode if pywebview is unavailable.
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import datetime
import hashlib
import functools
import http.server
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

MATERIAL_EXTS = ("*.pdf", "*.pptx", "*.docx", "*.xlsx", "*.xls", "*.ipynb", "*.md", "*.txt",
                 "*.mp4", "*.mkv", "*.webm", "*.mov", "*.m4v", "*.avi", "*.wmv", "*.mp3", "*.m4a", "*.wav", "*.srt", "*.vtt")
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


# ---------- linked browser copies ----------
# A practice app opened as a file in a browser keeps its progress in that browser. Once linked, it sends its changes here
# and gets everything else back. Keep in step with the "linked to Study Hub" part of _system/app/app.js.

LINK_PORT = 47615       # fixed, so that a page opened as a file can find the open Study Hub
ASK_SECONDS = 180       # how long a request to link waits for an answer
PET_KEYS = ("quests", "goal", "game")       # with every "pet:..." setting, the settings a linked copy shares


def _shared_part(mine, now):
    """What two copies of the same entry have in common, so that adding them up does not count it twice."""
    if isinstance(mine, dict) and isinstance(now, dict):
        return {f: _shared_part(mine[f], now[f]) for f in mine if f in now}
    if _num(mine) and _num(now):
        return min(mine, now)
    return None


def join_first(state: dict, changes: dict) -> dict:
    """The changes of a copy that is linked for the first time, made safe to add. If both hold some of the same answers
    (progress that was exported and imported before), the counters are not added up twice. The hub's own choices stay."""
    changes = {"add": dict(changes.get("add") or {}), "set": dict(changes.get("set") or {})}
    known = {json.dumps(x, sort_keys=True) for x in state.get("log") or []}
    copied = any(json.dumps(x, sort_keys=True) in known for x in changes["add"].get("log") or [])
    for k, c in list(changes["set"].items()):
        now = state.get(k)
        if isinstance(c, list):
            if k == "newToday":
                if copied and isinstance(now, dict) and isinstance(c[1], dict) and now.get("day") == c[1].get("day"):
                    changes["set"][k] = [{"day": now["day"], "n": min(_num(now.get("n")), _num(c[1].get("n")))}, c[1]]
            elif isinstance(now, dict) and any(now.values()):
                del changes["set"][k]
        elif copied and isinstance(now, dict):
            changes["set"][k] = {i: [_shared_part(v[1], now.get(i)), v[1]] for i, v in c.items()}
    return changes


def merge_pet(saved: dict, changes: dict, first: bool) -> dict:
    """The settings to change for a linked copy's pet, quests and goal: {key: [old, new]} -> {key: value}."""
    has_pet = any(k.startswith("pet:") for k in saved)
    changes = {k: v for k, v in changes.items() if k.startswith("pet:") or k in PET_KEYS}
    if first:   # two pets meet: the one more seeds were spent on stays (as takePet in game.js does)
        theirs = not has_pet or _num((changes.get("pet:spent") or [0, 0])[1]) > _num(saved.get("pet:spent"))
        # every purchase and meal is a key of its own ("pet:own:<item>"), so those of both pets are kept
        return {k: new for k, (_, new) in changes.items() if (theirs if k.startswith("pet:") and k.count(":") == 1 else k not in saved)}
    out = {}
    for k, (old, new) in changes.items():
        if k == "pet:spent":
            new = max(0, _num(saved.get(k)) + _num(new) - _num(old))
        elif k in ("pet:owned", "pet:names", "pet:frozen") and isinstance(saved.get(k), dict) and isinstance(new, dict):
            new = {**saved[k], **new}
        out[k] = new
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
        self._conn.execute("PRAGMA secure_delete=ON;")      # what is deleted is overwritten, not only marked as free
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
                CREATE TABLE IF NOT EXISTS links (
                    key_hash TEXT PRIMARY KEY,
                    made_at TEXT NOT NULL,
                    used_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS link_seen (
                    id TEXT PRIMARY KEY,
                    ts REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS link_info (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL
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

    # ----- the AI key. Only its encrypted form is ever saved here; see AiKey.

    def get_sealed_key(self) -> str:
        with self._lock:
            row = self._conn.execute("SELECT value_json FROM app_settings WHERE key = 'ai_key'").fetchone()
        return str(json.loads(row[0])) if row else ""

    def set_sealed_key(self, sealed: str) -> None:
        with self._lock, self._conn:
            if sealed:
                self._conn.execute("INSERT OR REPLACE INTO app_settings (key, value_json, updated_at) VALUES ('ai_key', ?, ?)",
                                   (json.dumps(sealed), now_iso()))
            else:
                self._conn.execute("DELETE FROM app_settings WHERE key = 'ai_key'")

    def take_plain_key(self) -> str:
        """The readable key that versions before 1.9 kept among the settings. It is removed from the file."""
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            row = self._conn.execute("SELECT value_json FROM app_settings WHERE key = 'settings'").fetchone()
            try:
                settings = json.loads(row[0]) if row else {}
            except Exception:
                settings = {}
            if not isinstance(settings, dict) or "apiKey" not in settings:
                return ""
            key = settings.pop("apiKey")
            self._conn.execute("UPDATE app_settings SET value_json = ? WHERE key = 'settings'", (json.dumps(settings, ensure_ascii=False),))
        with self._lock:
            for clean in ("VACUUM", "PRAGMA wal_checkpoint(TRUNCATE)"):     # old copies of the row in free pages and in the log file
                try:
                    self._conn.execute(clean).fetchall()
                except sqlite3.OperationalError:
                    pass    # another window is open; what is deleted was overwritten all the same
        return key if isinstance(key, str) else ""

    # ----- linked browser copies. All of it is in the database, because each window is a program of its own.

    def _info(self, key: str):
        row = self._conn.execute("SELECT value_json FROM link_info WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def _set_info(self, key: str, value) -> None:
        self._conn.execute("INSERT OR REPLACE INTO link_info (key, value_json) VALUES (?, ?)", (key, json.dumps(value)))

    def hub_id(self) -> str:
        """Tells this Study Hub apart from one in another folder."""
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO link_info (key, value_json) VALUES ('hub_id', ?)", (json.dumps(secrets.token_hex(8)),))
            return self._info("hub_id")

    def open_links(self) -> None:
        """The student pressed "Link a browser copy": for a few minutes, one page may ask. Nobody can ask at another time."""
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM link_info WHERE key = 'ask'")
            self._set_info("open", time.time())

    def links_wanted(self) -> bool:
        """Whether browser copies have any business here: one is linked, was linked, or may ask now."""
        with self._lock:
            opened = self._info("open")
            return bool(self._info("linked") or self._info("ask") or (opened and 0 <= time.time() - opened < ASK_SECONDS)
                        or self._conn.execute("SELECT 1 FROM links LIMIT 1").fetchone())

    def ask_link(self) -> dict | None:
        """A page's request to link. None unless the student opened the linking; each opening is good for one request."""
        ask = {"id": secrets.token_urlsafe(18), "code": f"{secrets.randbelow(10000):04d}", "ts": time.time(), "ok": None}
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            opened = self._info("open")
            if not opened or not 0 <= time.time() - opened < ASK_SECONDS:
                return None
            self._conn.execute("DELETE FROM link_info WHERE key = 'open'")
            self._set_info("ask", ask)
        return ask

    def open_ask(self) -> dict | None:
        """The request that still waits for the student's answer."""
        with self._lock:
            ask = self._info("ask")
        return ask if ask and ask["ok"] is None and 0 <= time.time() - ask["ts"] < ASK_SECONDS else None

    def answer_ask(self, code: str, ok: bool) -> bool:
        ask = self.open_ask()
        if not ask or ask["code"] != code:
            return False
        with self._lock, self._conn:
            self._set_info("ask", {**ask, "ok": bool(ok)})
        return True

    def ask_result(self, ask_id: str) -> dict:
        """What the asking page gets: waiting, no, gone, or yes with its key. The key is given once and only its hash is kept."""
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            ask = self._info("ask")
            if not ask or not secrets.compare_digest(str(ask["id"]).encode(), ask_id.encode()) or not 0 <= time.time() - ask["ts"] < ASK_SECONDS:
                return {"answer": "gone"}
            if ask["ok"] is None:
                return {"answer": "waiting"}
            self._conn.execute("DELETE FROM link_info WHERE key = 'ask'")
            if not ask["ok"]:
                return {"answer": "no"}
            self._set_info("linked", True)
            key = secrets.token_urlsafe(32)
            self._conn.execute("INSERT INTO links (key_hash, made_at, used_at) VALUES (?, ?, ?)",
                               (hashlib.sha256(key.encode()).hexdigest(), now_iso(), now_iso()))
            return {"answer": "yes", "key": key}

    def link_ok(self, key: str) -> bool:
        with self._lock, self._conn:
            return self._conn.execute("UPDATE links SET used_at = ? WHERE key_hash = ?",
                                      (now_iso(), hashlib.sha256(key.encode()).hexdigest())).rowcount > 0

    def count_links(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM links").fetchone()[0])

    def remove_links(self, key: str | None = None) -> None:
        with self._lock, self._conn:
            if key is None:
                self._conn.execute("DELETE FROM links")
            else:
                self._conn.execute("DELETE FROM links WHERE key_hash = ?", (hashlib.sha256(key.encode()).hexdigest(),))

    def _seen(self, sync_id: str) -> bool:
        """True if these changes were added before (the answer got lost and the page sent them again)."""
        if self._conn.execute("SELECT 1 FROM link_seen WHERE id = ?", (sync_id,)).fetchone():
            return True
        self._conn.execute("DELETE FROM link_seen WHERE ts < ?", (time.time() - 400 * 86400,))
        self._conn.execute("INSERT INTO link_seen (id, ts) VALUES (?, ?)", (sync_id, time.time()))
        return False

    def link_sync(self, course: str, rev: int, sync_id: str, changes: dict | None, first: bool) -> dict:
        """Add a linked copy's changes to a course. Returns the revision, and the whole progress if the copy does not have it yet."""
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            state, now_rev = self._read_state(course)
            if changes and sync_id and not self._seen(sync_id):
                state = state or {}
                if first:
                    changes = join_first(state, changes)
                if state.get("log") and "days" not in state:    # progress from before there was XP: the app works the days out from the log
                    changes = {"add": changes.get("add"), "set": {k: v for k, v in (changes.get("set") or {}).items() if k != "days"}}
                self._write_state(course, apply_changes(state, changes))
                self._add_events(course, (changes.get("add") or {}).get("log"))
                state, now_rev = self._read_state(course)
            return {"rev": now_rev, "state": state} if now_rev != rev else {"rev": now_rev}

    def link_pet(self, sync_id: str, changes: dict, first: bool) -> dict:
        """Add a linked copy's pet, quests and goal, and return the ones saved here."""
        saved = self.get_settings()
        new = {}
        if changes and sync_id:
            with self._lock, self._conn:
                seen = self._seen(sync_id)
            new = {} if seen else merge_pet(saved, changes, first)
            if new:
                self.set_settings(new)
        return {k: v for k, v in {**saved, **new}.items() if k.startswith("pet:") or k in PET_KEYS}

    def get_stats(self) -> dict:
        with self._lock:
            n_courses = self._conn.execute("SELECT COUNT(*) FROM course_state").fetchone()[0]
            n_events = self._conn.execute("SELECT COUNT(*) FROM study_events").fetchone()[0]
        return {"courses": int(n_courses), "events": int(n_events)}


# ---------- the AI key ----------

class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _windows_seal(data: bytes, seal: bool) -> bytes:
    """Encrypt or decrypt with the key Windows keeps for this Windows account (DPAPI)."""
    def blob(raw: bytes):
        buf = ctypes.create_string_buffer(raw, len(raw))
        return _Blob(len(raw), ctypes.cast(buf, ctypes.c_void_p)), buf
    crypt, kernel = ctypes.WinDLL("crypt32"), ctypes.WinDLL("kernel32")
    call = crypt.CryptProtectData if seal else crypt.CryptUnprotectData
    call.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_Blob)]
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    source, keep = blob(data)
    extra, keep2 = blob(b"study-guides ai key")
    out = _Blob()
    if not call(ctypes.byref(source), None, ctypes.byref(extra), None, None, 1, ctypes.byref(out)):     # 1: never ask on screen
        raise OSError("Windows could not " + ("encrypt" if seal else "decrypt") + " the key.")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel.LocalFree(out.data)


class AiKey:
    """The student's AI key, kept by the system: encrypted for the Windows account, in the Mac's keychain or in the Linux
    keyring. Where none of them works it stays in memory until Study Hub is closed. It is never written down readable."""
    SERVICE = "Study Guides AI key"

    def __init__(self, db: StudyDB, account: str | None = None):
        self.db = db
        self.account = account or db.hub_id()
        self.memory = ""
        self._saved, self._looked = False, float("-inf")
        plain = db.take_plain_key()
        if plain and not self.get():
            try:
                self.set(plain)
            except ValueError:
                pass    # not a key

    def _run(self, *cmd, text: str = "") -> str:
        r = subprocess.run(cmd, input=text, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        return r.stdout.strip() if r.returncode == 0 else ""

    def _load(self) -> str:
        try:
            if sys.platform.startswith("win"):
                sealed = self.db.get_sealed_key()
                return _windows_seal(base64.b64decode(sealed), False).decode("utf-8") if sealed else ""
            if sys.platform == "darwin":
                return self._run("/usr/bin/security", "find-generic-password", "-a", self.account, "-s", self.SERVICE, "-w")
            return self._run("secret-tool", "lookup", "service", self.SERVICE, "account", self.account)
        except (OSError, ValueError, subprocess.SubprocessError):
            return ""       # no keyring here, or the folder came from another computer or account

    def _save(self, key: str) -> None:
        """The key goes to the system's tools through their input, because other programs can read a command line."""
        try:
            if sys.platform.startswith("win"):
                self.db.set_sealed_key(base64.b64encode(_windows_seal(key.encode("utf-8"), True)).decode() if key else "")
            elif sys.platform == "darwin":
                who = f'-a "{self.account}" -s "{self.SERVICE}"'
                self._run("/usr/bin/security", "-i", text=f'add-generic-password -U {who} -w "{key}"\n' if key else f"delete-generic-password {who}\n")
            elif key:
                self._run("secret-tool", "store", f"--label={self.SERVICE}", "service", self.SERVICE, "account", self.account, text=key)
            else:
                self._run("secret-tool", "clear", "service", self.SERVICE, "account", self.account)
        except (OSError, subprocess.SubprocessError):
            pass

    def get(self) -> str:
        return self.memory or self._load()

    def set(self, key: str) -> None:
        key = key.strip()
        if key and not re.fullmatch(r"[A-Za-z0-9_.:/+=~\-]{8,500}", key):
            raise ValueError("That does not look like an API key.")
        self.memory = ""
        self._save(key)
        if self._load() != key:
            self.memory = key
        self._looked = float("-inf")

    def status(self) -> dict:
        """Looked up at most once a minute: every open window asks for it every few seconds."""
        if time.monotonic() - self._looked > 60:
            self._saved, self._looked = bool(self.get()), time.monotonic()
        return {"saved": self._saved, "kept": not self.memory}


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
    if not course_name.strip(" ."):     # "." is the Courses folder itself, and Windows reads ". " and "..." the same way
        raise ValueError("Course name cannot be empty.")
    direct = root / course_name
    if direct.is_dir() and not BAD_COURSE_CHARS.search(course_name) and direct.resolve().parent == root.resolve():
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
                    "Course materials (" + ";".join(MATERIAL_EXTS) + ")",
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


def script_json(obj) -> str:
    """JSON that is safe to put inside a <script> element."""
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")


# The addresses the Live AI may talk to. Keep in step with ai() in _system/app/app.js and APP_POLICY in _system/tools/guide.py.
AI_HOSTS = "https://generativelanguage.googleapis.com https://api.openai.com https://api.anthropic.com"


def page_policy(html: str) -> str:
    """The page may run only its own scripts and talk only to this app and the AI providers, whatever a course's text holds."""
    inline = [base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode() for s in re.findall(r"<script>(.*?)</script>", html, re.S)]
    return ("default-src 'none'; script-src 'self' " + " ".join(f"'sha256-{h}'" for h in inline)
            + "; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
            f"connect-src 'self' {AI_HOSTS}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Access:
    """What a program needs to reach this window. The page is at an address nobody can guess. A browser gets a ticket that
    opens it once, because other users of the computer can read a program's command line."""

    def __init__(self):
        self.token = secrets.token_urlsafe(24)      # for the requests of the page
        self.page = secrets.token_urlsafe(24)       # the folder the page is in
        self._tickets: set = set()

    def ticket(self) -> str:
        t = secrets.token_urlsafe(24)
        self._tickets.add(t)
        return t

    def use(self, ticket: str) -> bool:
        try:
            self._tickets.remove(ticket)
            return True
        except KeyError:
            return False


def onboarding_html(boot: dict) -> str:
    boot_json = script_json(boot)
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
    access: Access,
    window_ref: dict,
    ai_key: AiKey,
):
    link_opened = window_ref.setdefault("link_opened", threading.Event())

    def build_boot() -> dict:
        return {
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
            "links": db.count_links(),
            "aiKey": ai_key.status(),   # whether there is one, never the key
            "token": access.token,
        }

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def end_headers(self) -> None:
            for name, value in (("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                                ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin")):
                self.send_header(name, value)
            super().end_headers()

        def _send_json(self, code: int, payload: dict) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_html(self, html: str, code: int = 200) -> None:
            raw = html.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", page_policy(html))
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _is_local(self) -> bool:
            """Refuse other host names, so a web page cannot reach this server through a name that points here."""
            return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

        def _check_token(self, query: dict) -> bool:
            given = self.headers.get("X-App-Token") or (query.get("token") or [""])[0]
            return secrets.compare_digest(given.encode("utf-8", "replace"), access.token.encode())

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
            if path.startswith("/open/"):
                if not access.use(path[len("/open/"):]):
                    return self.send_error(403)
                self.send_response(302)
                self.send_header("Location", f"/{access.page}/")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            if path in ("/api/bootstrap", "/api/courses"):
                if not self._check_token(urllib.parse.parse_qs(parsed.query)):
                    return self._send_json(403, {"ok": False, "error": "Invalid session token."})
                return self._send_json(200, build_boot() if path == "/api/bootstrap" else {"ok": True, "workspaceCourses": list_workspace_courses(ws)})
            first, slash, rel = path.lstrip("/").partition("/")
            if not slash or not secrets.compare_digest(first.encode("utf-8", "replace"), access.page.encode()):
                return self.send_error(404)
            if rel in ("", "index.html"):
                boot = build_boot()
                if static_root is None or not (static_root / "index.html").is_file():
                    return self._send_html(onboarding_html(boot))
                html = (static_root / "index.html").read_text(encoding="utf-8")
                inject = (
                    "<script>window.DESKTOP_BOOT = "
                    + script_json(boot)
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
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parsed.path)
            query = urllib.parse.parse_qs(parsed.query)
            if not self._is_local() or not self._check_token(query):
                self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1 << 20))     # unread, Windows drops the answer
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

                if path == "/api/sync":     # what other windows and linked browser copies saved since this window last asked
                    have = body.get("revs") if isinstance(body.get("revs"), dict) else {}
                    revs = db.get_revs()
                    settings = db.get_settings()
                    sig = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()
                    reply = {"ok": True, "revs": revs, "settingsSig": sig, "links": db.count_links(), "aiKey": ai_key.status(),
                             "states": {c: db.get_state(c) for c, r in revs.items() if have.get(c) != r}}
                    if body.get("settingsSig") != sig:
                        reply["settings"] = settings
                    ask = db.open_ask()
                    if ask:
                        reply["ask"] = ask["code"]
                    return self._send_json(200, reply)

                if path == "/api/ai-key":       # {"key": ...} saves it ("" removes it); without one, the page gets it for a call to the AI
                    if "key" in body:
                        ai_key.set(str(body["key"] or ""))
                        return self._send_json(200, {"ok": True, "aiKey": ai_key.status()})
                    return self._send_json(200, {"ok": True, "key": ai_key.get()})

                if path == "/api/link-open":
                    db.open_links()
                    link_opened.set()
                    return self._send_json(200, {"ok": True, "seconds": ASK_SECONDS})

                if path == "/api/link-answer":
                    return self._send_json(200, {"ok": db.answer_ask(str(body.get("code") or ""), body.get("allow") is True)})

                if path == "/api/unlink":
                    db.remove_links()
                    return self._send_json(200, {"ok": True})

                if path == "/api/restore":
                    state, rev = db.restore(str(body.get("course") or "").strip())
                    return self._send_json(200, {"ok": True, "state": state, "rev": rev})

                if path == "/api/settings":
                    settings = body.get("settings") if isinstance(body.get("settings"), dict) else None
                    theme = body.get("theme") if body.get("theme") in ("light", "dark") else None
                    if settings and "apiKey" in settings:       # a page built before 1.9
                        ai_key.set(str(settings.pop("apiKey") or ""))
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


def make_link_handler(ws: Path, db: StudyDB):
    """The part of Study Hub that practice apps opened as files in a browser can reach. Without a key, which only the student
    can give out, a page can do nothing here but ask for one, and only in the minutes after the student pressed "Link a browser
    copy" in Study Hub. A web site can pass for a page opened as a file, so any other request gets an answer it cannot read:
    to the page it looks as if Study Hub were closed."""
    hub_id = db.hub_id()

    class LinkHandler(http.server.BaseHTTPRequestHandler):
        timeout = 20

        def log_message(self, format, *args):  # noqa: A002
            return

        def _allowed(self) -> bool:
            """Only pages opened as a file ("null") or served from this computer; never a web site."""
            origin = self.headers.get("Origin", "")
            local = urllib.parse.urlsplit(origin).hostname in ("127.0.0.1", "localhost") if origin.startswith("http://") else False
            return (local or origin in ("null", "file://")) and self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

        def _reply(self, code: int, payload: dict | None = None, readable: bool = True) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else b""
            self.send_response(code)
            if readable and self._allowed():
                self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Methods", "POST")
                self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Vary", "Origin")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_OPTIONS(self) -> None:
            self._reply(204 if self._allowed() else 403)

        def do_POST(self) -> None:
            if not self._allowed() or not self.headers.get("Content-Type", "").startswith("application/json"):
                return self._reply(403, {"ok": False})
            linked = False
            try:
                length = int(self.headers.get("Content-Length") or "0")
                if not 0 < length <= 25 * 1024 * 1024:
                    raise ValueError("Wrong size.")
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                path = urllib.parse.urlsplit(self.path).path
                if path == "/link/ask":
                    if body.get("id"):
                        got = db.ask_result(str(body["id"]))
                        return self._reply(200, {"ok": True, **({"hub": hub_id} if "key" in got else {}), **got}, readable=got["answer"] != "gone")
                    ask = db.ask_link()
                    if ask is None:
                        return self._reply(403, {"ok": False, "waiting": True} if db.open_ask() else None, readable=bool(db.open_ask()))
                    return self._reply(200, {"ok": True, "id": ask["id"], "code": ask["code"]})
                key = str(body.get("key") or "")
                if not db.link_ok(key):
                    # a copy whose link was ended names the hub it knew, and is told so
                    if secrets.compare_digest(str(body.get("hub") or "").encode("utf-8", "replace"), hub_id.encode()):
                        return self._reply(403, {"ok": False, "hub": hub_id})
                    return self._reply(403, readable=False)
                linked = True
                if path == "/link/remove":
                    db.remove_links(key)
                    return self._reply(200, {"ok": True})
                known = {c["name"] for c in list_workspace_courses(ws)} | set(db.get_revs())
                if path == "/link/replace":     # an import or a reset in the linked copy
                    course, state = body.get("course"), body.get("state")
                    if course not in known or not isinstance(state, dict):
                        raise ValueError("Unknown course.")
                    return self._reply(200, {"ok": True, "rev": db.set_state(course, state, backup=True)})
                if path == "/link/sync":
                    out = {}
                    for c in body.get("courses") or []:
                        if c.get("course") in known:
                            changes = c.get("changes") if isinstance(c.get("changes"), dict) else None
                            out[c["course"]] = db.link_sync(c["course"], int(c.get("rev") or 0), str(c.get("id") or ""), changes, c.get("first") is True)
                    p = body.get("pet") if isinstance(body.get("pet"), dict) else {}
                    pet = db.link_pet(str(p.get("id") or ""), p.get("changes") or {}, p.get("first") is True)
                    return self._reply(200, {"ok": True, "hub": hub_id, "courses": out, "pet": pet})
                return self._reply(404, {"ok": False})
            except Exception as e:
                return self._reply(400, {"ok": False, "error": str(e)} if linked else None, readable=linked)

    return LinkHandler


class LinkServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not sys.platform.startswith("win")    # on Windows this would let two programs share the port

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def serve_links(ws: Path, db: StudyDB, stop: threading.Event, opened: threading.Event, port: int = LINK_PORT) -> None:
    """Answer linked browser copies. Only one window can have the port; the others wait to take over when it closes.
    Until the student links a copy for the first time, nothing listens there at all."""
    handler = make_link_handler(ws, db)
    while not stop.is_set() and not db.links_wanted():
        opened.wait(5)
        opened.clear()
    while not stop.is_set():
        try:
            server = LinkServer(("127.0.0.1", port), handler)
        except OSError:
            stop.wait(5)
            continue
        threading.Thread(target=server.serve_forever, daemon=True).start()
        stop.wait()
        server.shutdown()
        server.server_close()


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


def run_headless_check(url: str, access: Access, ws: Path, db: StudyDB, out_path: str | None) -> int:
    import urllib.request

    def refused(path: str) -> bool:
        try:
            urllib.request.urlopen(url + path, timeout=5)
            return False
        except urllib.error.HTTPError as he:
            return he.code in (403, 404)

    res: dict = {"ok": False, "workspace": str(ws), "db_path": str(db.db_path)}
    try:
        import webview  # noqa: F401
        res["pywebview_available"] = True
    except Exception as e:
        res["pywebview_available"] = False
        res["pywebview_error"] = str(e)

    ticket = "/open/" + access.ticket()
    with urllib.request.urlopen(url + ticket, timeout=5) as resp:
        html = resp.read().decode("utf-8")
        res["index_status"] = resp.status
        res["desktop_boot_injected"] = "window.DESKTOP_BOOT =" in html
        res["reload_guard"] = "incompleteLoads" in html

    # Another program on this computer: without the page's address or the token it gets nothing, and a ticket works once
    res["private_ok"] = all(refused(p) for p in (ticket, "/", "/index.html", "/data.js", "/api/bootstrap", "/api/courses", "/api/bootstrap?token=x"))

    with urllib.request.urlopen(url + "/api/bootstrap?token=" + access.token, timeout=5) as resp:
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
        # A browser copy: nothing without the student's yes, then its changes are added once, also when they are sent twice
        closed = tdb.ask_link() is None and not tdb.links_wanted()
        tdb.open_links()
        ask = tdb.ask_link()
        closed = closed and tdb.ask_link() is None      # one request each time the student opens the linking
        waits = tdb.ask_result(ask["id"])["answer"] == "waiting" and not tdb.link_ok("")
        tdb.answer_ask(ask["code"], True)
        key = tdb.ask_result(ask["id"]).get("key", "")
        more = {"add": {}, "set": {"mcq": {"Q-T1-M01": [{"seen": 1, "correct": 0}, {"seen": 2, "correct": 1}]}}}
        for _ in range(2):
            linked = tdb.link_sync("_selftest", 0, "sync-1", more, False)
        res["browser_link_ok"] = closed and waits and tdb.link_ok(key) and linked["state"]["mcq"]["Q-T1-M01"]["seen"] == 2
        # The AI key an older version saved readable: it still works, and the file no longer holds it
        plain = "selftest-" + secrets.token_hex(12)
        tdb.set_settings({"apiKey": plain, "goal": 3})
        kept = AiKey(tdb, account="selftest-" + secrets.token_hex(4))
        res["ai_key_kept_by_system"] = kept.status()["kept"]
        moved = kept.get() == plain and tdb.get_settings().get("goal") == 3
        res["ai_key_ok"] = moved and not any(plain.encode() in p.read_bytes() for p in Path(td).iterdir())
        kept.set("")
        res["ai_key_ok"] = res["ai_key_ok"] and not kept.get()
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
        and res.get("browser_link_ok")
        and res.get("auth_guard_ok")
        and res.get("private_ok")
        and res.get("ai_key_ok")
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
    ai_key = AiKey(db)
    access = Access()
    static_root = pick_static_root(ws, args.course)
    window_ref: dict = {"window": None}

    handler = make_handler(ws, db, static_root, args.course, access, window_ref, ai_key)
    server = AppServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}"
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()
    stop_links = threading.Event()

    try:
        if args.headless_check:
            return run_headless_check(url, access, ws, db, args.check_out)
        threading.Thread(target=serve_links, args=(ws, db, stop_links, window_ref["link_opened"]), daemon=True).start()

        title = f"{args.course} · Practice App" if args.course else "Study Hub · Practice App"
        icon_path = find_icon_path(ws)

        try:
            import webview  # type: ignore

            win = webview.create_window(
                title,
                f"{url}/{access.page}/",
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
                webbrowser.open(f"{url}/open/{access.ticket()}")
                try:
                    threading.Event().wait()
                except KeyboardInterrupt:
                    pass
                return 0
            profile = ws / "_hub" / f"app_profile_{port}"      # its own, or a second window would join the first and lose its server
            profile.mkdir(parents=True, exist_ok=True)
            cmd = [
                browser,
                f"--app={url}/open/{access.ticket()}",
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
        stop_links.set()
        window_ref["link_opened"].set()
        server.shutdown()
        server.server_close()
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
