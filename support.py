"""Shared basics: computer type, logs, clear errors, safe downloads, fonts.

Only Python's own library is used here, so `editor.py doctor` works even when nothing is installed.
"""
import hashlib, json, os, platform, re, shutil, subprocess, sys, time, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("EDITOR_CACHE") or Path.home() / ".cache")
MAC = sys.platform == "darwin"
ARM = platform.machine().lower() in ("arm64", "aarch64")
MIN_PYTHON = (3, 10)
# onnxruntime and the model library send usage reports to their makers unless this is set before they are loaded
os.environ.update(ORT_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1")
SETUP = "Run ./setup.sh in the project folder, then `python3 editor.py doctor`."
_log = None


class EditorError(Exception):
    """A problem the user can act on: what happened, and what to do next."""

    def __init__(self, what, fix="", detail=""):
        super().__init__(what)
        self.what, self.fix, self.detail = what, fix, detail


# ------------------------------------------------------------------ computer

def prepare():
    """Use the project's private Python if there is one, and find Homebrew's tools on a Mac."""
    if MAC and not os.environ.get("EDITOR_TOOLS"):          # mac/Setup.command brings its own tools
        # Homebrew's plain ffmpeg lacks subtitle and HDR support. ffmpeg-full has both, but is not on PATH.
        path = os.environ.get("PATH", "").split(os.pathsep)
        want = [f"{b}/{d}" for d in ("opt/ffmpeg-full/bin", "bin") for b in ("/opt/homebrew", "/usr/local")]
        os.environ["PATH"] = os.pathsep.join(
            [p for p in want[:2] if Path(p).is_dir()] + path + [p for p in want[2:] if p not in path])
    py = ROOT / ".venv" / "bin" / "python"
    if py.exists() and Path(sys.prefix).resolve() != (ROOT / ".venv").resolve() and not os.environ.get("EDITOR_VENV"):
        os.environ["EDITOR_VENV"] = "1"       # guards against an endless restart
        os.execv(str(py), [str(py), *sys.argv])


def memory_gb():
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
    except (ValueError, OSError, AttributeError):
        return 0


def need_space(path, gb, why):
    free = shutil.disk_usage(path).free / 1e9
    if free < gb:
        raise EditorError(f"Not enough disk space for {why}: {free:.1f} GB free, about {gb:.1f} GB needed.",
                          "Delete files you no longer need, then run the same command again.")


# ------------------------------------------------------------------ logs and errors

def redact(text):
    """Logs may be shared when asking for help, so anything that looks like a secret is removed."""
    text = re.sub(r"(?i)\b([\w-]*(?:api[_-]?key|token|secret|passw(?:or)?d|authorization)[\w-]*)(\"?\s*[=:]\s*\"?)(?:bearer\s+)?[^\s\"'&]+",
                  r"\1\2[hidden]", str(text))
    text = re.sub(r"(https?://)[^/\s:@]+:[^/\s@]+@", r"\1[hidden]@", text)
    return re.sub(r"\b(?:sk-|gh[pousr]_|hf_|AKIA|xox[abp]-)[\w-]{10,}", "[hidden]", text)


def start_log(name):
    global _log
    d = ROOT / "logs"
    try:
        d.mkdir(exist_ok=True)
        for old in sorted(d.glob("*.log"))[:-30]:
            old.unlink()
        _log = d / f"{time.strftime('%Y%m%d-%H%M%S')}-{re.sub(r'[^A-Za-z0-9_-]+', '_', name)[:50]}-{os.getpid()}.log"
        log(f"{' '.join(sys.argv)}\nPython {platform.python_version()} | {platform.platform()} | {os.cpu_count()} CPUs")
    except OSError:
        _log = None                           # a read-only folder must not stop the work


def log(text):
    if _log:
        try:
            with open(_log, "a", encoding="utf-8") as f:
                f.write(f"[{time.strftime('%H:%M:%S')}] {redact(text)}\n")
        except OSError:
            pass


def say(text):
    print(text, flush=True); log(text)


def guard(job):
    """Run a command; turn any failure into a short explanation plus a full technical log."""
    try:
        job()
    except KeyboardInterrupt:
        log("Stopped by the user"); sys.exit("\nStopped. Nothing finished was changed; run the same command to start again.")
    except EditorError as e:
        log(f"{traceback.format_exc()}\n{e.detail}")
        out = [f"\n✗ PROBLEM: {e.what}"]
        if e.fix: out.append(f"  WHAT TO DO: {e.fix}")
    except Exception as e:
        log(traceback.format_exc())
        out = [f"\n✗ PROBLEM: something unexpected went wrong ({type(e).__name__}: {str(e)[:200]})."]
        if isinstance(e, ModuleNotFoundError):
            out = [f"\n✗ PROBLEM: the Python package '{e.name}' is not installed."]
            out.append(f"  WHAT TO DO: {SETUP}")
        elif isinstance(e, PermissionError):
            out.append("  WHAT TO DO: check that you may write to this folder, then run the command again.")
        elif isinstance(e, MemoryError):
            out.append("  WHAT TO DO: close other programs and run the command again.")
        else:
            out.append("  WHAT TO DO: run `python3 editor.py doctor`. If it says READY, give Claude the log file below.")
    else:
        return
    if _log: out.append(f"  TECHNICAL LOG: {_log}")
    print("\n".join(out), file=sys.stderr); sys.exit(1)


# What ffmpeg says -> what it means. First match wins.
MEANING = [
    (r"No space left on device", "The disk is full.", "Free some space, then run the same command again."),
    (r"moov atom not found", "This file is incomplete (the recording or the copy was cut off), or it is not a video.",
     "Copy the video from the phone again and use the new copy."),
    (r"No such filter: '?(\w+)", "This FFmpeg was built without a part the editor needs.",
     "On a Mac run `brew install ffmpeg-full`. On Linux run ./setup.sh."),
    (r"Unknown encoder|Encoder not found", "This FFmpeg cannot write H.264 video.", SETUP),
    (r"Decoder .*not found|Unknown decoder|Could not find codec parameters|unsupported codec|codec not currently supported",
     "This FFmpeg cannot read this kind of video.", "Export the video as MP4 (H.264) on the phone or computer, then use that file."),
    (r"Permission denied", "The computer did not allow reading or writing a file.", "Check the permissions of the file and folder."),
    (r"Cannot allocate memory", "The computer ran out of memory.", "Close other programs and run the command again."),
    (r"Invalid data found|Invalid argument.*input|EBML header parsing failed|could not find sync byte|does not contain any stream",
     "This file is damaged, or it is not a video.", "Open it on the phone or computer. If it does not play there, copy or record it again."),
]


def explain(cmd, code, err):
    tool = Path(str(cmd[0])).name
    detail = f"command: {' '.join(map(str, cmd))}\nexit code: {code}\n{err}"
    if code in (-9, 137):
        return EditorError(f"The computer stopped {tool}, almost always because memory ran out.",
                           "Close other programs and run the same command again.", detail)
    for pat, what, fix in MEANING:
        if re.search(pat, err):
            return EditorError(what, fix, detail)
    last = next((x for x in reversed(err.strip().splitlines()) if x.strip()), "no message")
    return EditorError(f"{tool} failed: {last[:200]}", "Run `python3 editor.py doctor`. If it says READY, give Claude the log file.", detail)


def run(cmd, tries=1):
    cmd = [str(c) for c in cmd]
    for k in range(tries):
        t = time.time()
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        except FileNotFoundError:
            raise EditorError(f"The program '{cmd[0]}' is not installed, or cannot be found.", SETUP) from None
        log(f"$ {' '.join(cmd)[:3000]}\n  exit {p.returncode} in {time.time() - t:.1f}s"
            + (f"\n{p.stderr[-6000:]}" if p.returncode else ""))
        if not p.returncode:
            return p
        e = explain(cmd, p.returncode, p.stderr)
        if k + 1 < tries:
            log("Trying once more"); time.sleep(1)
    raise e


# ------------------------------------------------------------------ downloads

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def download(url, dest, digest, size, what, tries=4):
    """Fetch to a .part file, continue after a dropped connection, and accept only the exact known file."""
    dest = Path(dest); dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if sha256(dest) == digest:
            return dest
        log(f"{dest} is damaged; fetching it again"); dest.unlink()
    part = dest.with_name(dest.name + ".part")
    need_space(dest.parent, size / 1e9 * 1.1 + .2, what)
    say(f"Downloading {what} ({size / 1e6:.0f} MB, first time only)...")
    err = ""
    for k in range(tries):
        if k:
            time.sleep(2 ** k); say(f"  Trying again ({k + 1} of {tries})...")
        try:
            p = subprocess.run(["curl", "-q", "-sSfL", "--proto", "=" + url.split(":")[0], "--connect-timeout", "20", "--speed-limit", "1000", "--speed-time", "60",
                                "-C", "-", "-o", str(part), url], capture_output=True, text=True, errors="replace")
        except FileNotFoundError:
            raise EditorError("The program 'curl' is not installed.", SETUP) from None
        err = p.stderr.strip()
        log(f"download {url} try {k + 1}: exit {p.returncode} {err}")
        if part.exists() and part.stat().st_size >= size:
            if sha256(part) == digest:
                part.replace(dest); return dest
            err = "the downloaded file is not the expected one"; log(err); part.unlink()
        elif p.returncode == 33:              # the server cannot continue a partial file
            part.unlink(missing_ok=True)
        if p.returncode == 23:
            raise EditorError("The download could not be saved to disk.", "Check disk space and folder permissions.", err)
    raise EditorError(f"Could not download {what}.",
                      "Check the internet connection and run the same command again; it continues where it stopped. "
                      f"If a firewall is in use, allow {url.split('/')[2]}.", f"{url}\n{err}")


# ------------------------------------------------------------------ fonts

FONT_FILES = {"Noto Sans Myanmar": "NotoSansMyanmar-Bold.ttf", "Noto Sans": "NotoSans-Bold.ttf"}


def font_file(family):
    """The bold font file. The copies in fonts/ make every computer draw the same letters."""
    f = ROOT / "fonts" / FONT_FILES[family]
    if f.exists():
        return str(f)
    if shutil.which("fc-match"):              # fc-match answers with some other font when it has no match
        got, _, name = run(["fc-match", "-f", "%{file}|%{family}", f"{family}:bold"]).stdout.partition("|")
        if family in name.split(","):
            return got
    raise EditorError(f"The font '{family}' is missing.", f"Restore {f} from the project ZIP.")


def ffmpeg_filters():
    return set(re.findall(r"^\s*[A-Z.|]{2,3}\s+(\w+)\s", run(["ffmpeg", "-hide_banner", "-filters"]).stdout, re.M))
