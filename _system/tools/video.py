"""Videos as course sources, used by `guide.py extract`.

Turns recordings in the course folder, and the video links in its videos.txt, into the same kind of text cache as a PDF:
what is said (with times) and a picture of every slide or board shown. Nothing is sent to an AI service: captions come
from the video itself, and speech without captions is written down on this computer.

Needs faster-whisper, pillow and yt-dlp. If the Python in use lacks them, `extract` installs them once in its own
environment, _system/_video/env, so nothing outside the kit's folder changes.
Settings (environment variables): STUDY_WHISPER_MODEL (tiny, base, small, medium, large-v3-turbo), STUDY_WHISPER_DEVICE
(cpu or cuda).
"""
import functools
import hashlib
import html
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import unicodedata
import urllib.parse
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".wmv"}
AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".ogg", ".opus", ".aac", ".flac", ".wma"}
MEDIA_EXTS = VIDEO_EXTS | AUDIO_EXTS
CAPTION_EXTS = (".vtt", ".srt")
LINKS_FILE = "videos.txt"
LINK_SUFFIX = " (video link)"
VIDEO_VERSION = 1            # bump when the output below changes: forces a fresh extract
RATE = 16000                 # samples per second the speech model expects
CHUNK = 300                  # seconds of speech written down between two saves
STEP = 1.0                   # seconds between two looks at the picture
MAX_STILL = 120              # a picture is kept at least this often while it keeps changing
CAMERA_GAP = 90              # at most one picture of a filmed room or speaker in this many seconds
MAX_SCREENS_PER_HOUR = 200
FLAT_SCREEN = 0.40           # a slide or a drawing app has one colour on at least this share of the picture; a filmed room hasn't
SECTION_MIN, SECTION_MAX = 60, 180      # seconds covered by one "## 12:30-15:10" section
BUDGET_SHARE = 0.4           # speech repeats itself: it counts this much when the page budget is suggested
PIP = {"faster_whisper": "faster-whisper", "av": "faster-whisper", "numpy": "faster-whisper", "PIL": "pillow",
       "yt_dlp": '"yt-dlp[default,deno]"'}
# Tested versions, installed only as finished packages, so that no package runs a program of its own while it installs.
# yt-dlp has no fixed version: video sites change so often that one from a few months ago stops working.
PACKAGES = "faster-whisper==1.2.1 pillow>=12,<14 pypdf==7.4.2 yt-dlp[default,deno]"
URL = re.compile(r"https?://[^\s<>\"']+", re.I)


class Missing(Exception):
    """A package is not installed."""


def need(name: str):
    import importlib
    try:
        return importlib.import_module(name)
    except ImportError:
        raise Missing(PIP[name])


def private_python() -> Path:
    """The Python of the private environment that reads videos, installed on first use. Needs the internet that once."""
    home = Path(__file__).resolve().parents[1] / "_video" / "env"
    py = home / ("Scripts/python.exe" if sys.platform.startswith("win") else "bin/python")
    done, want = home / "ready.txt", f"{sys.version_info[0]}.{sys.version_info[1]} {PACKAGES}"
    ready = py.is_file() and done.is_file() and done.read_text(encoding="utf-8") == want
    if ready and time.time() - done.stat().st_mtime < 30 * 86400:
        return py

    def pip(*what):
        return [str(py), "-m", "pip", "install", "--disable-pip-version-check", "--quiet", "--only-binary", ":all:", *what]

    if ready:       # video sites change often: an old yt-dlp stops working
        say("Updating the part that opens video links...")
        steps = [pip("--upgrade", want.split()[-1])]
    else:
        say("Installing the parts that read videos into this folder (once, about 1-3 minutes)...")
        steps = [[sys.executable, "-m", "venv", "--clear", str(home)], pip(*want.split()[1:])]
    for cmd in steps:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, env=private_environ())
        if r.returncode and not ready:
            raise RuntimeError((r.stderr or r.stdout).strip()[-600:])
    done.write_text(want, encoding="utf-8")
    return py


def private_environ() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
    return {**env, "STUDY_VIDEO_ENV": "1", "PYTHONIOENCODING": "utf-8"}


def say(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def clock(sec: float) -> str:
    s = max(0, int(sec))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def seconds(text: str) -> int:
    n = 0
    for part in text.split(":"):
        n = n * 60 + int(part)
    return n


def save_json(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def load_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# ---------- links ----------

class BadLink(ValueError):
    """A link that does not lead to a public web site."""


@functools.lru_cache(maxsize=512)
def _addresses(host: str) -> tuple:
    try:        # an address in another spelling, such as 2130706433 or 0x7f.1
        return (socket.inet_ntoa(socket.inet_aton(host)),)
    except (OSError, UnicodeError):
        pass
    try:
        return tuple({a[4][0].split("%")[0] for a in socket.getaddrinfo(host, None)})
    except (OSError, UnicodeError):
        return ()       # no internet, or no such name: opening the link says so


def check_link(url: str) -> None:
    """Refuse a link that is not http(s), holds a password, or leads into this computer or the home network. A course from
    someone else can hold any link, and only a public site has a reason to be read."""
    try:
        u = urllib.parse.urlsplit(url)
        host = u.hostname
    except ValueError:
        host = None
    if not host or u.scheme.lower() not in ("http", "https"):
        raise BadLink("only links that start with http:// or https:// are opened")
    if u.username is not None or u.password is not None:
        raise BadLink("the link holds a user name or password")
    for a in _addresses(host):
        ip = ipaddress.ip_address(a)
        ip = getattr(ip, "ipv4_mapped", None) or ip
        # 198.18.0.0/15 is not public either, but some VPN programs answer every name with it
        if not ip.is_global and not (ip.version == 4 and ip in ipaddress.ip_network("198.18.0.0/15")):
            raise BadLink("the link leads into this computer or the local network, not to a public site")


VIDEO_SITE = re.compile(r"https?://(?:[\w-]+\.)*(?:youtube(?:-nocookie)?\.com|youtu\.be|vimeo\.com|dailymotion\.com)/", re.I)


def links_in(path: Path) -> tuple:
    """([(url, title)], nothing else in the file) for a .txt file that lists videos: its name has "video" in it, or every
    line is a link to a video site. Any other file gives ([], False)."""
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8-sig", errors="replace").splitlines()]
    lines = [ln for ln in lines if ln and not ln.startswith("#")]
    found = [(ln, URL.search(ln)) for ln in lines]
    if "video" not in path.stem.lower() and not (lines and all(VIDEO_SITE.search(ln) for ln in lines)):
        return [], False
    return [(m.group(0), ln[:m.start()] + " " + ln[m.end():]) for ln, m in found if m], all(m for _, m in found)


def read_links(course_dir: Path) -> list:
    """[(url, title or '')] from videos.txt and other .txt lists of videos (one link a line, a title may stand before or
    after it; # starts a comment), and from Windows .url shortcuts, anywhere in the course folder."""
    out, seen = [], set()

    def add(url, title=""):
        url = url.rstrip(").,;]")
        if url not in seen:
            seen.add(url)
            out.append((url, re.sub(r"\s+", " ", title).strip(" -–|:·\t")))

    for f in sorted(course_dir.rglob("*.txt")):
        parts = f.relative_to(course_dir).parts
        if f.is_file() and not any(p == "_guide" or p.startswith(".") for p in parts):
            for url, title in links_in(f)[0]:
                add(url, title)
    for f in sorted(course_dir.rglob("*.url")):
        if "_guide" not in f.relative_to(course_dir).parts:
            m = re.search(r"^URL=(https?://\S+)", f.read_text(encoding="utf-8", errors="replace"), re.M | re.I)
            if m:
                add(m.group(1), f.stem)
    return out


def add_link(course_dir: Path, words) -> int:
    """guide.py add-video "<course>" <link> [title]: puts a link in the course's videos.txt."""
    m = URL.fullmatch(words[0]) if words else None
    if not m:
        print('Give a link that starts with http:// or https://, for example: guide.py add-video "Courses/Finance" https://youtu.be/... "Lecture 3"')
        return 1
    try:
        check_link(words[0])
    except BadLink as e:
        print(f"Not added: {e}.")
        return 1
    if any(url == words[0] for url, _ in read_links(course_dir)):
        print("This link is already in the course.")
        return 0
    path = course_dir / LINKS_FILE
    old = path.read_text(encoding="utf-8-sig") if path.exists() else "# Video links for this course, one on each line. A title after the link is optional.\n"
    line = f"{words[0]} {' '.join(words[1:])}".strip()
    path.write_text(old.rstrip("\n") + "\n" + line + "\n", encoding="utf-8")
    print(f"Added to {path.name}: {line}\nRun extract to read it.")
    return 0


def link_at(url: str, sec: float) -> str:
    """The link that opens a YouTube video at this second, else ''."""
    m = re.search(r"(?:youtube(?:-nocookie)?\.com/(?:watch\?(?:[^#]*&)?v=|live/|shorts/|embed/)|youtu\.be/)([\w-]{11})", url or "")
    return f"https://youtu.be/{m.group(1)}?t={int(sec)}" if m else ""


def safe_name(title: str) -> str:
    t = unicodedata.normalize("NFC", title)
    t = re.sub(r'[<>:"/\\|?*#^\[\]`\x00-\x1f]', " ", t)
    return re.sub(r"\s+", " ", t).strip(" .")[:80].strip(" .") or "video"


class _Quiet:
    def debug(self, msg): pass
    info = debug
    def warning(self, msg): pass
    def error(self, msg): pass


def ydl(**opts):
    yt_dlp = need("yt_dlp")
    runtimes = {"deno": {}}
    for name in ("node", "bun"):
        if shutil.which(name):
            runtimes[name] = {}

    class PublicOnly(yt_dlp.YoutubeDL):
        """Every page, playlist and piece of a video goes through here, also those a page points to."""
        def urlopen(self, req):
            check_link(req if isinstance(req, str) else getattr(req, "full_url", None) or req.url)
            answer = super().urlopen(req)
            check_link(getattr(answer, "url", None) or answer.geturl())     # where it was sent on to
            return answer

    return PublicOnly({"quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True, "logger": _Quiet(),
                             "js_runtimes": runtimes, "retries": 5, "socket_timeout": 30, **opts})


def why(e: Exception) -> str:
    t = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).replace("ERROR:", "").strip().splitlines()
    t = re.split(r"; please report|\. Use --cookies|\. Also see|\(caused by", t[0] if t else e.__class__.__name__)[0]
    return re.sub(r"\s+", " ", t)[:170]


OFFLINE = re.compile(r"getaddrinfo|name resolution|resolve host|name or service|nodename|network is (?:unreachable|down)|"
                     r"unreachable (?:network|host)|no route to host|failed to establish a new connection|connection (?:was )?(?:reset|aborted)|"
                     r"timed out|incompleteread|winerror 100(?:50|51|53|54|60|65)", re.I)
WAITS = (15, 30, 60, 120, 180, 300)      # seconds: about 12 minutes in all


class Offline(Exception):
    """The internet did not come back in time."""


def ask(y, url: str, download: bool):
    """Opens or downloads a link. When the internet drops, it waits for it instead of giving up on the video."""
    for wait in (*WAITS, None):
        try:
            return y.extract_info(url, download=download)
        except Exception as e:
            if not OFFLINE.search(str(e)):
                raise
            if wait is None:
                raise Offline("no internet connection")
            say(f"  no connection ({why(e)[:80]}), trying again in {wait} seconds")
            time.sleep(wait)


def expand(url: str) -> list:
    """The videos behind a link: [url], or every video of a playlist."""
    with ydl(extract_flat="in_playlist") as y:
        info = ask(y, url, False)
    if info.get("_type") in ("playlist", "multi_video"):
        return [(e.get("url") or e.get("webpage_url"), e.get("title") or "") for e in info.get("entries") or [] if e]
    return [(url, "")]


def spoken_language(info: dict) -> str:
    """Language of the original sound. A video dubbed by YouTube has many tracks, and info["language"] can name a dub."""
    sound = [f for f in info.get("formats") or [] if f.get("language") and f.get("acodec") != "none"]
    first = [f for f in sound if "original" in (f.get("format_note") or "").lower()]
    best = max(first or sound, key=lambda f: f.get("language_preference") or -1, default=None)
    return ((best or {}).get("language") or info.get("language") or "").lower()


def pick_captions(info: dict):
    """(language, is_automatic) of the best captions in the video's own language, or None. Translated captions are not used."""
    lang = spoken_language(info)
    manual = [k for k in (info.get("subtitles") or {}) if k not in ("live_chat", "rechat", "danmaku", "comments")]
    auto = list(info.get("automatic_captions") or {})
    base = lang.split("-")[0]
    if base:
        same = [k for k in manual if k.lower().split("-")[0] == base]
        if same:
            return same[0], False
    elif len(manual) == 1:
        return manual[0], False
    orig = [k for k in auto if k.endswith("-orig")]
    orig = [k for k in orig if k.lower().split("-")[0] == base] or (orig if len(orig) == 1 else [])
    if orig:
        return orig[0], True
    if base:
        same = [k for k in auto if k.lower() == lang] or [k for k in auto if k.lower() == base]
        if same:
            return same[0], True
    return None


# ---------- captions ----------

def other_script(title: str, text: str) -> bool:
    """English speech is sometimes captioned by YouTube as Hindi, with English words in Hindi letters. The title shows it."""
    def latin(t):
        letters = [c for c in t if c.isalpha()]
        return sum("LATIN" in unicodedata.name(c, "") for c in letters) / max(1, len(letters))
    return latin(title) > 0.9 and latin(text[:20000]) < 0.5


STAMP = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})\s*-->\s*(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")


def read_captions(path: Path) -> list:
    """[[start, end, text]] from a .vtt, .srt or YouTube .json3 file, without the repeated lines of rolling captions."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1250", errors="replace")
    out = []
    if path.suffix == ".json3":
        for ev in json.loads(text).get("events", []):
            t = "".join(s.get("utf8", "") for s in ev.get("segs") or [])
            t = re.sub(r"\s+", " ", t).strip()
            if t:
                a = ev.get("tStartMs", 0) / 1000
                out.append([a, a + ev.get("dDurationMs", 0) / 1000, t])
        return out
    span, last = None, []
    for block in re.split(r"\n[ \t]*\n", text.replace("\r\n", "\n")):
        lines = block.split("\n")
        at = next((i for i, ln in enumerate(lines) if STAMP.search(ln)), None)
        if at is None:
            continue
        g = [int(x or 0) for x in STAMP.search(lines[at]).groups()]
        ms = [int(x.ljust(3, "0")) for x in (STAMP.search(lines[at]).group(4), STAMP.search(lines[at]).group(8))]
        span = (g[0] * 3600 + g[1] * 60 + g[2] + ms[0] / 1000, g[4] * 3600 + g[5] * 60 + g[6] + ms[1] / 1000)
        body = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>|\{\\[^}]*\}", "", ln))).strip() for ln in lines[at + 1:]]
        body = [ln for ln in body if ln]
        new = [ln for ln in body if ln not in last]
        if body:
            last = body
        if new:
            out.append([span[0], span[1], " ".join(new)])
    return out


# ---------- speech ----------

def audio_blocks(media: Path, start: float):
    """The sound from `start` on, as (start second, samples) blocks of about CHUNK seconds, cut where it is quiet."""
    av, np = need("av"), need("numpy")
    buf, have, at = [], 0, 0.0
    skip = int(start * RATE)
    with av.open(str(media)) as box:
        stream = box.streams.audio[0]
        res = av.AudioResampler(format="s16", layout="mono", rate=RATE)

        def pieces():
            for frame in box.decode(stream):
                frame.pts = None
                yield from res.resample(frame)
            yield from res.resample(None)

        for piece in pieces():
            a = piece.to_ndarray().reshape(-1)
            if skip:
                cut = min(skip, len(a))
                skip -= cut
                a = a[cut:]
                if not len(a):
                    continue
            buf.append(a)
            have += len(a)
            if have >= CHUNK * RATE:
                whole = np.concatenate(buf)
                tail = whole[-10 * RATE:].astype(np.float32)
                win = RATE // 4
                loud = [float(np.abs(tail[i:i + win]).mean()) for i in range(0, len(tail) - win, win)]
                cut = len(whole) - len(tail) + loud.index(min(loud)) * win + win // 2
                yield start + at, whole[:cut].astype(np.float32) / 32768
                at += cut / RATE
                buf, have = [whole[cut:]], len(whole) - cut
    if have > RATE // 2:
        yield start + at, np.concatenate(buf).astype(np.float32) / 32768


_models = {}


def model_name(language: str) -> str:
    """English is read well by a small model; other languages (Romanian) need the bigger one."""
    return os.environ.get("STUDY_WHISPER_MODEL") or ("small" if language == "en" else "large-v3-turbo")


def speech_model(name: str):
    if name not in _models:
        fw = need("faster_whisper")
        try:
            fw.download_model(name, local_files_only=True)
            say(f"  loading the speech model '{name}'")
        except Exception:
            say(f"  downloading the speech model '{name}' (only this once)")
        device = os.environ.get("STUDY_WHISPER_DEVICE") or "cpu"
        _models.clear()
        _models[name] = fw.WhisperModel(name, device=device, compute_type="int8" if device == "cpu" else "default")
    return _models[name]


def listen(media: Path, total: float, state: dict, state_path: Path) -> None:
    """Writes down the speech, saving after every block, so a run that is cut off goes on where it stopped."""
    np = need("numpy")
    t0, first = time.time(), state.get("heard", 0.0)
    for start, sound in audio_blocks(media, first):
        if not state.get("language"):
            loud = float(np.abs(sound).max()) > 0.005
            if loud:
                lang, sure, chances = speech_model(os.environ.get("STUDY_WHISPER_MODEL") or "small").detect_language(
                    sound, vad_filter=True, language_detection_segments=4)
                if state.get("maybe_english") and dict(chances).get("en", 0) >= 0.1:
                    lang, sure = "en", 1.0
                if sure >= 0.5:
                    state["language"] = lang
        name = model_name(state.get("language") or "")
        segs, _ = speech_model(name).transcribe(sound, language=state.get("language"), vad_filter=True, beam_size=5,
                                                condition_on_previous_text=False)
        state["speech"] = state.get("speech", []) + [[round(start + s.start, 1), round(start + s.end, 1), s.text.strip()]
                                                     for s in segs if s.text.strip()]
        state["heard"] = start + len(sound) / RATE
        if state["speech"]:
            state["speech_by"] = f"speech model {name}"
        save_json(state_path, state)
        done = state["heard"] - first
        left = (total - state["heard"]) * (time.time() - t0) / max(done, 1)
        say(f"  speech: {clock(state['heard'])} of {clock(total)}" + (f", about {max(1, round(left / 60))} min left" if left > 30 else ""))
    state["speech_done"] = True
    save_json(state_path, state)


# ---------- pictures ----------

def _ink(np, img):
    """Pixels that belong to writing, lines or edges: they differ clearly from a neighbour."""
    d = np.zeros(img.shape, bool)
    a = img.astype(np.int16)
    h, v = np.abs(a[:, 1:] - a[:, :-1]) > 28, np.abs(a[1:] - a[:-1]) > 28
    d[:, 1:] |= h
    d[:, :-1] |= h
    d[1:] |= v
    d[:-1] |= v
    return d


def _lost(np, old, new, still) -> float:
    """Share of the writing on `old` that is gone on `new`, looking only at parts of the picture that normally keep still."""
    ink = _ink(np, old) & still
    n = int(ink.sum())
    if n < 60:
        return 1.0 if int((_ink(np, new) & still).sum()) >= 60 else 0.0
    return float(((np.abs(old.astype(np.int16) - new) > 32) & ink).sum()) / n


def frames(media: Path):
    """(second, frame) about every STEP seconds. Reads only key frames when the file has enough of them (faster)."""
    av = need("av")
    with av.open(str(media)) as box:
        st = box.streams.video[0]
        keys = []
        for p in box.demux(st):
            if p.is_keyframe and p.pts is not None:
                keys.append(float(p.pts * p.time_base))
                if len(keys) > 60 or keys[-1] - keys[0] > 900:
                    break
        gaps = sorted(b - a for a, b in zip(keys, keys[1:]))
    enough = len(gaps) >= 5 and gaps[int(len(gaps) * 0.95)] <= 2.1
    with av.open(str(media)) as box:
        st = box.streams.video[0]
        st.thread_type = "AUTO"
        st.codec_context.skip_frame = "NONKEY" if enough else "NONREF"
        origin = float((st.start_time or 0) * st.time_base)
        nxt = 0.0
        for f in box.decode(st):
            if f.pts is None:
                continue
            t = float(f.pts * f.time_base) - origin
            if t + 0.01 >= nxt:
                yield t, f
                nxt = max(nxt + STEP, t + STEP * 0.6)


def flatness(np, img) -> float:
    """Share of the picture that has the most common brightness. High for slides, boards in an app and documents."""
    n = np.bincount(img.reshape(-1), minlength=256)
    return float(np.convolve(n, np.ones(9, int), "same").max()) / img.size


def look(media: Path, total: float, img_dir: Path, stem: str) -> list:
    """Saves one picture for each slide or full board. [[from, to, file name, is a screen (not a filmed room)]]
    A picture is taken just before writing disappears, so slides that build up and boards that fill are kept complete."""
    np = need("numpy")
    need("PIL")
    img_dir.mkdir(parents=True, exist_ok=True)
    for old in img_dir.glob("*.jpg"):
        if re.fullmatch(re.escape(stem) + r" - \d+m\d\ds\.jpg", old.name):
            old.unlink()
    shots, kept = [], []        # kept: (small picture, name) of screens
    moving = None               # how often each pixel changes lately
    begin = last = small = None
    t = told = 0.0
    camera_at = -1e9            # when the last picture of a filmed room was kept
    everything = np.ones((180, 320), bool)

    def keep(until):
        nonlocal camera_at
        # A picture that was there for a moment is a transition, not a slide
        if small is None or until - begin < STEP * 1.9 or int(_ink(np, small).sum()) < 60:
            return
        still = moving < 0.35
        if still.mean() < 0.3:
            still = everything
        screen = flatness(np, small) >= FLAT_SCREEN
        if not screen and until - camera_at < CAMERA_GAP:
            return
        for old, name in reversed(kept if screen else []):
            if _lost(np, old, small, still) < 0.08 and _lost(np, small, old, still) < 0.08:
                if shots and shots[-1][2] == name:
                    shots[-1][1] = until
                else:
                    shots.append([begin, until, name, True])
                return
        at = begin if screen else max(0.0, until - 1)      # the next slide's picture starts at `until`
        name = f"{stem} - {int(at) // 60}m{int(at) % 60:02d}s.jpg"
        pic = last.to_image()
        if max(pic.size) > 1280:
            pic.thumbnail((1280, 1280))
        pic.save(img_dir / name, quality=80)
        if screen:
            kept.append((small, name))
        else:
            camera_at = until
        shots.append([at, until, name, screen])

    for t, frame in frames(media):
        img = frame.reformat(width=320, height=180, format="gray").to_ndarray()
        if small is None:
            begin, moving = t, np.zeros(img.shape, np.float32)
        else:
            changed = np.abs(img.astype(np.int16) - small) > 32
            still = moving < 0.35
            live = still.mean() < 0.3
            gone = _lost(np, small, img, everything if live else still)
            # A cut between the room and the slides, or between two cameras: most of the picture or of its lines is new
            cut = float(changed.mean()) > 0.45 or (_lost(np, small, img, everything) > 0.6 and _lost(np, img, small, everything) > 0.6)
            if cut or (gone > (0.12 if flatness(np, img) >= FLAT_SCREEN else 0.25) and not live) or t - begin >= MAX_STILL:
                keep(t)
                begin = t
            if cut:
                moving = np.zeros(img.shape, np.float32)
            else:
                moving += 0.15 * (changed - moving)
        last, small = frame, img
        if t - told >= 600:
            told = t
            say(f"  pictures: {clock(t)} of {clock(total)}")
    if small is not None:
        keep(max(total, t))
    names = sorted({s[2] for s in shots if s[3]}, key=lambda n: -sum(s[1] - s[0] for s in shots if s[2] == n))
    drop = set(names[max(40, int(total / 3600 * MAX_SCREENS_PER_HOUR)):])
    for name in drop:
        (img_dir / name).unlink(missing_ok=True)
    return [[round(s[0], 1), round(s[1], 1), s[2], s[3]] for s in shots if s[2] not in drop]


# ---------- one video ----------

def probe(media: Path) -> tuple:
    """(seconds, has a picture, has sound)"""
    av = need("av")
    with av.open(str(media)) as box:
        moving = [s for s in box.streams.video if not (s.disposition & av.stream.Disposition.attached_pic)]
        length = box.duration / 1_000_000 if box.duration else 0.0
        return length, bool(moving), bool(box.streams.audio)


def compose(title: str, url: str, state: dict) -> str:
    total, speech, shots = state["seconds"], state.get("speech", []), state.get("shots", [])
    by = state.get("speech_by", "")
    head = [f"# {title}", "", f"> Video, {clock(total)} long, read by guide.py. Cite times, e.g. `{title}, 12:30-15:10`."]
    if url:
        head.append(f"> Link: {url}" + (" (a section heading's link opens the video at that moment: use it in the citation)" if link_at(url, 0) else ""))
    if speech:
        head.append(f"> Speech from: {by}." + ("" if by == "captions written by people" else
                    " Names, numbers and formulas can be misheard: trust the picture, and check them against other sources."))
    else:
        head.append("> No speech was found.")
    if state.get("speech_error"):
        head.append(f"> [!warning] The speech could not be read: {state['speech_error']}")
    if state.get("picture_error"):
        head.append(f"> [!warning] The picture could not be read: {state['picture_error']}")
    if shots:
        head.append("> `SCREEN` lines are what was shown from that moment. Formulas, tables and graphs are only there: open the "
                    "picture wherever the speech explains one. `CAMERA` lines show the filmed room: open one only when the "
                    "speech is about something written on a board.")
    marks = sorted([(a, 1, f"{'SCREEN' if (more or [True])[0] else 'CAMERA'} {clock(a)}: `_text/img/{n}`") for a, _, n, *more in shots] + [(a, 2, t) for a, _, t in speech])
    sections, cur, start = [], [], 0.0
    for a, kind, text in marks:
        if cur and ((kind == 1 and a - start >= SECTION_MIN) or a - start >= SECTION_MAX):
            sections.append((start, a, cur))
            cur, start = [], a
        cur.append((kind, text))
    if cur:
        sections.append((start, max(total, start + 1), cur))
    body = []
    for a, b, parts in sections:
        at = link_at(url, a)
        body += ["", f"## {clock(a)}-{clock(b)}" + (f" · {at}" if at else ""), ""]
        words = []
        for kind, text in parts:
            if kind == 1:
                if words:
                    body += [" ".join(words), ""]
                    words = []
                body += [text, ""]
            else:
                words.append(text)
        if words:
            body.append(" ".join(words))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(head + body)).strip() + "\n"


def read_media(media: Path, state: dict, state_path: Path, img_dir: Path, stem: str) -> None:
    """Speech (unless there already) and pictures of one file, into state."""
    if "seconds" not in state or not state["seconds"]:
        state["seconds"] = probe(media)[0]
    _, picture, sound = probe(media)
    if not state.get("speech_done"):
        if sound:
            listen(media, state["seconds"], state, state_path)
        else:
            state["speech_done"] = True
    state["seconds"] = max(state["seconds"], state.get("heard", 0))
    if picture and "shots" not in state:
        say("  looking for slides and boards")
        state["shots"] = look(media, state["seconds"], img_dir, stem)
    save_json(state_path, state)


def read_file(src: Path, rel: str, out_dir: Path, stem: str, state: dict, state_path: Path) -> None:
    side = [p for ext in CAPTION_EXTS for p in sorted(src.parent.glob("*" + ext))
            if p.stem == src.stem or re.fullmatch(re.escape(src.stem) + r"\.[\w-]{2,10}", p.stem)]
    if side and not state.get("speech_done"):
        state.update(speech=read_captions(side[0]), speech_by=f"the caption file {side[0].name}", speech_done=True)
    read_media(src, state, state_path, out_dir / "img", stem)


def read_link(info: dict, work: Path, out_dir: Path, stem: str, state: dict, state_path: Path) -> None:
    url = info.get("webpage_url") or info["original_url"]
    state["seconds"] = float(info.get("duration") or 0)
    state.pop("speech_error", None)
    state.pop("picture_error", None)

    def fetch(kind, **opts):
        old = next((p for p in work.glob(kind + ".*") if p.suffix not in (".part", ".ytdl")), None)
        if old is None:
            with ydl(outtmpl=str(work / (kind + ".%(ext)s")), **opts) as y:
                ask(y, url, True)
            old = next((p for p in work.glob(kind + ".*") if p.suffix not in (".part", ".ytdl")), None)
        if old is None:
            raise RuntimeError("nothing was downloaded")
        return old

    if not state.get("speech_done"):
        pick = pick_captions(info)
        if pick:
            try:
                f = fetch("captions", skip_download=True, writesubtitles=not pick[1], writeautomaticsub=pick[1],
                          subtitleslangs=[re.escape(pick[0])], subtitlesformat="json3/vtt/srt")
                lines = read_captions(f)
                if lines and pick[1] and other_script(info.get("title") or "", " ".join(t for *_, t in lines)):
                    say("  the automatic captions spell the speech in another alphabet than the title: listening instead")
                    state["maybe_english"] = True
                elif lines:
                    state.update(speech=lines, speech_done=True, language=pick[0],
                                 speech_by="automatic captions" if pick[1] else "captions written by people")
                    save_json(state_path, state)
            except (Missing, Offline):
                raise
            except Exception as e:
                say(f"  captions failed ({why(e)}), listening to the video instead")
    if not state.get("speech_done"):
        try:
            say("  no captions: downloading the sound")
            sound = fetch("sound", format="bestaudio/best")
            length, _, has_sound = probe(sound)
            state["seconds"] = state["seconds"] or length
            if has_sound:
                listen(sound, state["seconds"], state, state_path)
            else:
                state["speech_done"] = True
        except (Missing, Offline):
            raise
        except Exception as e:
            state["speech_error"] = why(e)
    known = [f.get("vcodec") for f in info.get("formats") or []]
    if known and all(c == "none" for c in known):       # a podcast or another sound-only link
        state["shots"] = []
    if "shots" not in state:
        try:
            say("  downloading the picture (720p at most; deleted afterwards)")
            pic = fetch("picture", format="bv*[height<=720][vcodec^=avc1]/bv*[height<=720]/b[height<=720]/bv*/b")
            state["seconds"] = state["seconds"] or probe(pic)[0]
            say("  looking for slides and boards")
            state["shots"] = look(pic, state["seconds"], out_dir / "img", stem) if probe(pic)[1] else []
        except (Missing, Offline):
            raise
        except Exception as e:
            state["picture_error"] = why(e)
    if not state.get("speech") and not state.get("shots") and (state.get("speech_error") or state.get("picture_error")):
        raise RuntimeError(state.get("speech_error") or state["picture_error"])
    save_json(state_path, state)


def extract_media(course_dir: Path, out_dir: Path, index: dict, save_index, est_tokens) -> tuple:
    """Reads every new or changed recording and link. Returns (rows for extract's table, pip packages that are missing,
    whether the internet was away so that some links were left out)."""
    rows, missing, offline = [], set(), False

    def finish(rel, url, stem, state, mark):
        text = compose(rel[:-len(LINK_SUFFIX)] if url else rel, url, state)
        cache = out_dir / (stem + ".md")
        cache.write_text(text, encoding="utf-8")
        tokens = est_tokens(len(text))
        bad = [w for w, k in (("speech", "speech_error"), ("picture", "picture_error")) if state.get(k)]
        index[rel] = {"kind": "video", "seconds": round(state["seconds"], 1), "pages": None, "chars": len(text), "tokens": tokens,
                      "budget_tokens": int(tokens * BUDGET_SHARE), "images": len({s[2] for s in state.get("shots", [])}),
                      "speech": state.get("speech_by", "none"), "cache": cache.name, "v": VIDEO_VERSION, "incomplete": bad, **mark}
        save_index()

    def row(rel):
        e = index[rel]
        note = f"video {clock(e['seconds'])}, {e['images']} pictures, speech: {e['speech']}"
        if e.get("incomplete"):
            note += f"; {' and '.join(e['incomplete'])} NOT read (run extract again to retry)"
        rows.append((rel, "-", e["tokens"], "-", note))

    def work_dir(key):
        d = out_dir / ".video" / hashlib.sha1(key.encode()).hexdigest()[:12]
        d.mkdir(parents=True, exist_ok=True)
        return d

    def fresh(e):
        return bool(e) and e.get("v") == VIDEO_VERSION and not e.get("incomplete") and (out_dir / e["cache"]).exists()

    def guarded(rel, job):
        try:
            job()
            row(rel)
        except Missing as e:
            missing.add(str(e))
            rows.append((rel, "-", "-", "-", f"needs {e}"))
        except Exception as e:
            rows.append((rel, "-", "-", "-", f"could not read: {why(e)}"))

    for src in sorted(course_dir.rglob("*")):
        parts = src.relative_to(course_dir).parts
        if src.suffix.lower() not in MEDIA_EXTS or not src.is_file() or any(p == "_guide" or p.startswith(".") for p in parts):
            continue
        rel = src.relative_to(course_dir).as_posix()
        stat = src.stat()

        def job():
            if fresh(index.get(rel)) and index[rel].get("mtime") == stat.st_mtime:
                return
            need("av"), need("PIL")
            say(f"{rel}: reading the video")
            work = work_dir(f"{rel}|{stat.st_mtime}|{stat.st_size}|{VIDEO_VERSION}")
            stem = rel.replace("/", " - ")
            state = load_state(work / "state.json")
            read_file(src, rel, out_dir, stem, state, work / "state.json")
            finish(rel, "", stem, state, {"mtime": stat.st_mtime})
            shutil.rmtree(work, ignore_errors=True)

        guarded(rel, job)

    known = {u: rel for rel, e in index.items() for u in (e.get("links") or []) if e.get("url")}
    lists = {u: v for e in index.values() for u, v in (e.get("lists") or {}).items()}
    todo = []
    for url, title in read_links(course_dir):
        if url in known or not re.search(r"[?&/]list=|playlist|/course/|/album|/showcase", url):
            todo.append((url, title, url))
            continue
        if url in lists:        # a playlist that was opened before
            todo += [(u, t, url) for u, t in lists[url]]
            continue
        try:
            todo += [(u, title if u == url else t, url) for u, t in expand(url)]
        except Missing as e:
            missing.add(str(e))
            rows.append((url, "-", "-", "-", f"needs {e}"))
        except Offline as e:
            offline = True
            rows.append((url, "-", "-", "-", f"NOT read: {e}"))
        except Exception as e:
            rows.append((url, "-", "-", "-", f"could not read: {why(e)}"))
    members = {}
    for url, _, origin in todo:
        members.setdefault(origin, []).append(url)
    for url, title, origin in todo:
        rel = known.get(url)
        if rel and fresh(index[rel]):
            row(rel)
            continue

        def job():
            nonlocal rel
            need("yt_dlp"), need("av"), need("PIL")
            say(f"{title or url}: opening the link")
            with ydl() as y:
                info = ask(y, url, False)
            if info.get("entries"):
                info = next(iter(info["entries"]))
            if info.get("is_live") or info.get("live_status") == "is_upcoming":
                raise RuntimeError("the video is live or has not started: try again when the recording is up")
            if rel is None:
                name = safe_name(title or info.get("title") or "video")
                if index.get(name + LINK_SUFFIX):
                    name += f" {safe_name(str(info.get('id') or ''))[:20]}"
                rel = name + LINK_SUFFIX
            say(f"{rel}: {clock(info.get('duration') or 0)} long")
            work = work_dir(f"{url}|{VIDEO_VERSION}")
            state = load_state(work / "state.json")
            read_link(info, work, out_dir, rel, state, work / "state.json")
            page = info.get("webpage_url") or url
            mark = {"url": page, "links": sorted({url, page})}
            if origin != url or len(members[origin]) > 1:
                mark["lists"] = {origin: [[u, t] for u, t, o in todo if o == origin]}
            finish(rel, page, rel, state, mark)
            if not index[rel]["incomplete"]:
                shutil.rmtree(work, ignore_errors=True)

        if offline:
            rows.append((title or url, "-", "-", "-", "NOT read: no internet connection"))
            continue
        try:
            job()
            row(rel)
        except Offline as e:
            offline = True
            rows.append((title or url, "-", "-", "-", f"NOT read: {e}"))
        except Missing as e:
            missing.add(str(e))
            rows.append((title or url, "-", "-", "-", f"needs {e}"))
        except Exception as e:
            rows.append((title or url, "-", "-", "-", f"could not read: {why(e)}"))
    return rows, sorted(missing), offline


# ---------- citations ----------

TIME = r"\d{1,2}(?::\d{2}){1,2}"
TIME_CITE = re.compile(rf"(?<![\d:.])({TIME})(?:\s*[-–]\s*({TIME}))?(?![\d:])")


def cited_times(text: str) -> list:
    """[(from, to)] in seconds for every 12:30 or 12:30-15:10 in the text. Links are left out."""
    out = []
    for a, b in TIME_CITE.findall(re.sub(r"\]\([^)]*\)|https?://\S+", " ", text)):
        a, b = seconds(a), seconds(b or a)
        if b >= a:
            out.append((a, b))
    return out


def sections_of(cache_text: str) -> list:
    """[(from, to, label, text)] of a video's cache file."""
    out = []
    for chunk in re.split(r"^## (?=\d)", cache_text, flags=re.M)[1:]:
        head, _, rest = chunk.partition("\n")
        m = re.match(rf"({TIME})-({TIME})", head)
        if m:
            out.append((seconds(m.group(1)), seconds(m.group(2)), m.group(0), rest))
    return out
