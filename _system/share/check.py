#!/usr/bin/env python3
"""Leak check: stops course material, personal data and keys from entering this repository.

  python _system/share/check.py             files Git would commit (tracked and new, not ignored)
  python _system/share/check.py --staged    what is staged now (used by the pre-commit hook)
  python _system/share/check.py --history   every version of every file in every commit (used by pre-push and CI)

A file passes only if it is listed in _system/share/allowed-files.txt AND nothing in it looks private.
Binary files are listed with their SHA-256, so a changed one has to be looked at and listed again.
Private words of your own (your name, your courses) go in .private-words.txt, one per line. Git ignores that file.
"""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIST = "_system/share/allowed-files.txt"
MAX_BYTES = 1_000_000
# Never allowed, even if somebody adds them to the list.
BANNED = re.compile(
    r"^(Courses|_hub|_backups)/(?!README\.md$)|^planner/(?!exams\.example\.json$)|(^|/)(_text|_video|_build|progress|review|kobra|node_modules|__pycache__)/"
    r"|(^|/)(\.env[^/]*|settings\.local\.json|\.private-words\.txt|weak-points\.md|progress[^/]*\.json)$"
    r"|\.(pdf|pptx?|docx?|xlsx?|zip|rar|7z|tar|tgz|exe|lnk|db|sqlite3?|db-wal|db-shm|pem|key|pyc|jpe?g|gif|mp4|mkv|webm|mov|m4v|avi|wmv|mp3|m4a|wav|ogg|opus|aac|flac|wma|srt|vtt)$"
    r"|^(?!docs/images/).*\.png$", re.I)     # pictures for the README, made from the sample course only
PRIVATE = {
    "an email address": re.compile(r"[\w.+-]+@(?:[a-z0-9-]+\.)+[a-z]{2,}", re.I),
    "a personal folder path": re.compile(r"(?:[a-z]:[\\/]+Users[\\/]+|/Users/|/home/)[\w.-]+", re.I),
    "an API key or token": re.compile(
        r"\bsk-[\w-]{20,}|\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}|\bAIza[\w-]{30,}|\bAKIA[A-Z0-9]{16}\b|\bxox[abprs]-[\w-]{10,}"
        r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|\"apiKey\"\s*:\s*\"[^\"]+\""),
    "code that may not be republished (Kobra)": re.compile(r"kobra", re.I),
}
EMAIL_OK = re.compile(r"(@example\.com|@users\.noreply\.github\.com|^noreply@anthropic\.com)$", re.I)
SELF = {"_system/share/check.py", ".gitignore"}     # these two name the patterns they block


def git(*args) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True).stdout


def parse_list(text: str) -> dict:
    allowed = {}
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            path, _, digest = line.partition("  sha256:")
            allowed[path.strip()] = digest.strip()
    return allowed


def private_words() -> list:
    f = ROOT / ".private-words.txt"
    if not f.exists():
        return []
    return [w.strip() for w in f.read_text(encoding="utf-8").splitlines() if w.strip() and not w.startswith("#")]


def problems(path: str, data: bytes, allowed: dict, words) -> list:
    out = []
    if BANNED.search(path):
        out.append("this kind of file never goes in the repository")
    if path not in allowed:
        out.append(f"not listed in {LIST}")
    if len(data) > MAX_BYTES:
        out.append(f"larger than {MAX_BYTES // 1000} KB")
    if b"\0" in data:
        if allowed.get(path) != hashlib.sha256(data).hexdigest():
            out.append(f"binary file whose sha256 is not the one in {LIST}")
        return out
    text = data.decode("utf-8", "replace")
    for n, line in enumerate(text.splitlines(), 1):
        for what, rx in PRIVATE.items():
            if path in SELF and "Kobra" in what:
                continue
            for m in rx.finditer(line):
                if what == "an email address" and (path == "THIRD_PARTY.md" or EMAIL_OK.search(m.group())):   # licence texts name their authors
                    continue
                out.append(f"line {n}: {what}")
                break
        for w in words:
            if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", line, re.I):
                out.append(f"line {n}: a word from your .private-words.txt")
    for w in words:
        if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", path, re.I):
            out.append("file name has a word from your .private-words.txt")
    return out


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("", "--staged", "--history"):
        sys.exit(__doc__)
    words, bad, seen, count = private_words(), [], set(), 0

    def look(label, path, data, allowed):
        nonlocal count
        count += 1
        bad.extend(f"{label}{path}: {p}" for p in problems(path, data, allowed, words))

    if mode == "--history":
        for commit in git("rev-list", "--all").decode().split():
            # read the list as it was in that commit, so renaming a file later does not fail old commits
            r = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{LIST}"], capture_output=True)
            allowed = parse_list(r.stdout.decode("utf-8")) if r.returncode == 0 else {}
            message = git("show", "-s", "--format=%B", commit).decode("utf-8", "replace")
            for what, rx in PRIVATE.items():
                if any(not EMAIL_OK.search(m.group()) for m in rx.finditer(message)):
                    bad.append(f"{commit[:8]} commit message: {what}")
            if any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", message, re.I) for w in words):
                bad.append(f"{commit[:8]} commit message: a word from your .private-words.txt")
            for row in git("ls-tree", "-r", "-z", commit).decode("utf-8").split("\0"):
                if not row:
                    continue
                meta, path = row.split("\t", 1)
                kind, blob = meta.split()[1:3]
                if (path, blob) in seen:
                    continue
                seen.add((path, blob))
                if kind != "blob":
                    bad.append(f"{commit[:8]} {path}: links to another repository")
                    continue
                look(commit[:8] + " ", path, git("cat-file", "blob", blob), allowed)
    elif mode == "--staged":
        allowed = parse_list(git("show", f":{LIST}").decode("utf-8"))
        for path in git("diff", "--cached", "--name-only", "--diff-filter=d", "-z").decode("utf-8").split("\0"):
            if path:
                look("", path, git("show", f":{path}"), allowed)
    else:
        allowed = parse_list((ROOT / LIST).read_text(encoding="utf-8"))
        for path in git("ls-files", "-co", "--exclude-standard", "-z").decode("utf-8").split("\0"):
            if path and (ROOT / path).is_file():
                look("", path, (ROOT / path).read_bytes().replace(b"\r\n", b"\n") if not b"\0" in (ROOT / path).read_bytes()
                     else (ROOT / path).read_bytes(), allowed)
        for path in allowed:
            if not (ROOT / path).is_file():
                bad.append(f"{path}: listed in {LIST} but missing")
    # Git skips a hook that is not executable, without failing the commit.
    for row in git("ls-files", "-s", ".githooks").decode().splitlines():
        if not row.startswith("100755"):
            bad.append(f"{row.split(chr(9))[1]}: not executable, so Git would skip it (git update-index --chmod=+x)")
    for b in bad:
        print("STOP  " + b)
    print(f"{count} file version(s) checked, {len(bad)} problem(s)." + ("" if words else " (No .private-words.txt here.)"))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
