"""`python3 editor.py doctor`: checks everything the editor needs and says how to fix what is missing."""
import json, os, platform, re, shutil, subprocess, sys, tempfile
from importlib import metadata
from pathlib import Path

from support import (ARM, CACHE, FONT_FILES, MAC, MIN_PYTHON, ROOT, EditorError, ffmpeg_filters, font_file, log,
                     memory_gb, run, say)

INSTALLED, WORKING, WARNING, MISSING = "✓ Installed", "✓ Working  ", "⚠ Warning  ", "✗ Missing  "
SETUP_CMD = "./setup.sh"
# package -> (import name, needed for every video?, purpose)
PACKAGES = {"numpy": ("numpy", 1, "numbers"), "pillow": ("PIL", 1, "text measuring"),
            "opencv-python-headless": ("cv2", 1, "pictures and faces"), "onnxruntime": ("onnxruntime", 1, "speech and cut-out models"),
            "faster-whisper": ("faster_whisper.vad", 1, "finding speech and silence"),
            "openai-whisper": ("whisper", 0, "speech in languages other than Burmese"),
            "torch": ("torch", 0, "speech in languages other than Burmese")}
FILES = ["editor.py", "motion.py", "effects.py", "burmese.py", "support.py", "overlay.js", "data/burmese_words.txt.gz"]


class Report:
    def __init__(self):
        self.fixes, self.bad, self.warned = [], 0, 0

    def add(self, state, name, note="", fix=""):
        self.bad += state == MISSING; self.warned += state == WARNING
        say(f"  {state}  {name}{' - ' + note if note else ''}")
        if fix:
            self.fixes.append((state, name, fix))


def version_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def wanted(pkg):
    """The version limits in requirements.txt, so they are written down only once."""
    for line in (ROOT / "requirements.txt").read_text().splitlines():
        m = re.match(rf"{re.escape(pkg)}\b(?![-\w])\s*([<>=!,.\d]*)", line, re.I)
        if m:
            return [(o, version_tuple(v)) for o, v in re.findall(r"(>=|<)([\d.]+)", m[1])]
    return []


def python_part(r):
    v = platform.python_version()
    if sys.version_info < MIN_PYTHON:
        r.add(MISSING, f"Python {v}", f"version {'.'.join(map(str, MIN_PYTHON))} or newer is needed",
              "On a Mac: `brew install python@3.13`. On Linux: install a newer python3. Then run " + SETUP_CMD)
    else:
        r.add(WORKING, f"Python {v}", "project's own .venv" if (ROOT / ".venv") in Path(sys.executable).parents else "")
    # Imported in a separate process: a broken package may crash instead of raising an error
    code = ("import importlib,json,sys\n"
            "for m in sys.argv[1:]:\n"
            " try: importlib.import_module(m); e=''\n"
            " except BaseException as x: e=type(x).__name__+': '+str(x)[:200]\n"
            " print('@@'+json.dumps([m,e]),flush=True)\n")
    p = subprocess.run([sys.executable, "-W", "ignore", "-c", code, *[x[0] for x in PACKAGES.values()]],
                       capture_output=True, text=True, errors="replace")
    log(p.stderr[-3000:])
    got = dict(json.loads(x[2:]) for x in p.stdout.splitlines() if x.startswith("@@"))
    for pkg, (mod, need, why) in PACKAGES.items():
        try:
            ver = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            r.add(MISSING if need else WARNING, pkg, f"not installed; used for {why}", f"Run {SETUP_CMD}")
            continue
        err = got.get(mod, "it crashed while starting")
        if err:
            r.add(MISSING if need else WARNING, f"{pkg} {ver}", f"installed but does not start ({err})",
                  f"Run {SETUP_CMD}. If that does not help, delete the .venv folder (if there is one) and run it again.")
        elif any(not (version_tuple(ver) >= w if o == ">=" else version_tuple(ver) < w) for o, w in wanted(pkg)):
            r.add(MISSING if need else WARNING, f"{pkg} {ver}", "wrong version", f"Run {SETUP_CMD}")
        else:
            r.add(WORKING, f"{pkg} {ver}")


def ffmpeg_part(r):
    fix = "On a Mac: `brew install ffmpeg-full`. On Linux: " + SETUP_CMD
    found = {}
    for tool in ("ffmpeg", "ffprobe"):
        try:
            found[tool] = run([tool, "-version"]).stdout.split()[2]
        except EditorError as e:
            r.add(MISSING, tool, e.what, fix)
    if len(found) < 2:
        return
    try:                                      # a real, tiny video: made, then read back
        with tempfile.TemporaryDirectory() as d:
            f = f"{d}/t.mp4"
            run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=128x128:d=0.4", "-f", "lavfi", "-i", "sine=d=0.4",
                 "-af", "loudnorm,afftdn", "-c:v", "libx264", "-c:a", "aac", "-shortest", f])
            n = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", f]).stdout)["streams"]
            assert len(n) == 2
        r.add(WORKING, f"FFmpeg {found['ffmpeg']}", "made a test video"); r.add(WORKING, f"FFprobe {found['ffprobe']}", "read it back")
    except (EditorError, AssertionError, KeyError) as e:
        r.add(MISSING, f"FFmpeg {found['ffmpeg']}", f"installed, but the test video failed: {e}", fix)
        return
    have = ffmpeg_filters()
    for f, why in (("ass", 'the "simple" caption style'), ("zscale", "colours of HDR videos, such as newer iPhones record")):
        if f in have:
            r.add(INSTALLED, f"FFmpeg part '{f}'", why)
        else:
            r.add(WARNING, f"FFmpeg part '{f}'", f"not in this FFmpeg; needed only for {why}", fix)


def node_part(r):
    fix = "On a Mac: `brew install node`. On Linux: install Node.js 18 or newer. Then run " + SETUP_CMD
    ok = True
    for tool in ("node", "npm"):
        try:
            v = run([tool, "--version"]).stdout.strip().lstrip("v")
        except EditorError as e:
            r.add(MISSING if tool == "node" else WARNING, "Node.js" if tool == "node" else "npm", e.what, fix); ok &= tool != "node"
            continue
        old = tool == "node" and version_tuple(v)[0] < 18
        r.add(MISSING if old else WORKING, f"{'Node.js' if tool == 'node' else 'npm'} {v}", "version 18 or newer is needed" if old else "",
              fix if old else ""); ok &= not old
    if not ok:
        return
    try:                                      # opens the real drawing browser and draws Burmese and an emoji
        d = json.loads(run(["node", ROOT / "overlay.js", "--test"]).stdout.strip().splitlines()[-1])
    except (EditorError, ValueError, IndexError) as e:
        log(getattr(e, "detail", ""))
        r.add(MISSING, "Caption drawing (Playwright + Chromium)", "could not draw a test caption", f"Run {SETUP_CMD}")
        return
    r.add(WORKING, f"Caption drawing (Chromium {d['chromium'].split('.')[0]})", "drew a Burmese test caption")
    if not d["burmese"]:
        r.add(MISSING, "Burmese letters in captions", "they would show as empty boxes", "Restore the fonts/ folder from the project ZIP.")
    if not d["emoji"]:
        r.add(WARNING, "Emoji font", "emoji pop-ups would show as empty boxes",
              "On a Mac: `brew install --cask font-noto-color-emoji`. On Linux: " + SETUP_CMD)


def font_part(r):
    for fam in FONT_FILES:
        try:
            f = font_file(fam)
            from PIL import ImageFont
            ImageFont.truetype(f, 40).getlength("မြန်မာ")
            r.add(WORKING, f"Font {fam}", "" if (ROOT / "fonts") in Path(f).parents else "from this computer")
        except ImportError:
            r.add(INSTALLED, f"Font {fam}")
        except (EditorError, OSError) as e:
            r.add(MISSING, f"Font {fam}", str(e), "Restore the fonts/ folder from the project ZIP.")


def model_part(r, full):
    from burmese import MODELS, model_dir
    from effects import RVM_FILE, RVM_SHA, RVM_SIZE
    from support import sha256
    items = [(f"Burmese speech model ({k})", model_dir(k) / "model.int8.onnx", m["model_size"], m["model_sha"], m["size"], k == "large")
             for k, m in MODELS.items()]
    items += [("Person cut-out model", RVM_FILE, RVM_SIZE, RVM_SHA, RVM_SIZE, True),
              ("Whisper model (other languages)", CACHE / "whisper" / "large-v3-turbo.pt", None, None, 1.62e9, False)]
    letters = {model_dir(k): m["tokens_sha"] for k, m in MODELS.items()}
    for name, f, size, sha, dl, main in items:
        if not f.exists():
            note = f"not downloaded yet; about {dl / 1e6:.0f} MB, once, the first time it is needed"
            if main: r.add(WARNING, name, note, "Nothing to do. Just be connected to the internet for the first video.")
            else: say(f"  · Optional    {name} - {note}")
        elif (size and f.stat().st_size != size) or (full and sha and sha256(f) != sha):
            r.add(MISSING, name, "the file is damaged", f"Delete {f} and run the editor again; it downloads a new copy.")
        elif letters.get(f.parent) and not ((t := f.parent / "tokens.txt").is_file() and sha256(t) == letters[f.parent]):
            r.add(MISSING, name, "its letter list (tokens.txt) is missing or changed", "Run the editor again; it downloads a new copy.")
        else:
            r.add(INSTALLED, name, "contents verified" if full and sha else "")


def computer_part(r):
    for d in ("raw", "work", "output", "music", "logs"):
        p = ROOT / d
        try:
            p.mkdir(exist_ok=True)
            with tempfile.TemporaryFile(dir=p):
                pass
            r.add(WORKING, f"Folder {d}/", "can be read and written")
        except OSError as e:
            r.add(MISSING, f"Folder {d}/", f"cannot be written ({e.strerror})", f"Run: chmod u+rwx '{p}'  (or move the project into your home folder)")
    lost = [f for f in FILES if not (ROOT / f).exists()]
    r.add(MISSING if lost else INSTALLED, "Project files", "missing: " + ", ".join(lost) if lost else "", "Restore them from the project ZIP." if lost else "")
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        ok = os.access(CACHE, os.W_OK)
    except OSError:
        ok = False
    if not ok:
        r.add(MISSING, f"Model folder {CACHE}", "cannot be written", f"Run: chmod u+rwx '{CACHE}'")
    free = shutil.disk_usage(ROOT).free / 1e9
    r.add(MISSING if free < 2 else WARNING if free < 8 else WORKING, "Disk space", f"{free:.0f} GB free",
          "Delete files you no longer need. A short video needs about 2 GB, and the models about 1.5 GB." if free < 8 else "")
    m = memory_gb()
    if m:
        r.add(WARNING if m < 7 else WORKING, "Memory", f"{m:.0f} GB",
              "The editor will use the smaller, less accurate Burmese model. Close other programs while it works." if m < 7 else "")
    if shutil.which("curl"):
        r.add(INSTALLED, "curl", "used for downloads")
    else:
        r.add(MISSING, "curl", "needed to download the models", "On Linux: `sudo apt-get install curl`. A Mac already has it.")
    # Names only. Values can contain passwords.
    names = [k for k in ("HTTPS_PROXY", "HTTP_PROXY", "SSL_CERT_FILE", "PLAYWRIGHT_BROWSERS_PATH", "PYTHONPATH") if os.environ.get(k)]
    r.add(INSTALLED, "Environment settings", "no API key or password is needed" + (f"; in use: {', '.join(names)} (values hidden)" if names else ""))


def doctor(full=False):
    r = Report()
    system = f"macOS {platform.mac_ver()[0]}" if MAC else f"{platform.system()} {platform.release().split('-')[0]}"
    say(f"AI Video Editor - health check\n{system}, {'Apple Silicon' if MAC and ARM else platform.machine()}")
    if MAC and not ARM and "1" in subprocess.run(["sysctl", "-n", "sysctl.proc_translated"], capture_output=True, text=True).stdout:
        r.add(WARNING, "Python", "it is the Intel version, so everything runs slowly on this Apple Silicon Mac",
              "Install Homebrew in /opt/homebrew, delete the .venv folder, then run " + SETUP_CMD)
    elif not MAC and sys.platform != "linux":
        r.add(WARNING, "Operating system", "only macOS and Linux are supported", "On Windows, use WSL (Ubuntu) and run " + SETUP_CMD)
    for title, part in (("Python", python_part), ("Video tools", ffmpeg_part), ("Caption drawing", node_part), ("Fonts", font_part),
                        ("Speech and picture models", lambda x: model_part(x, full)), ("Computer and folders", computer_part)):
        say(f"\n{title}")
        try:
            part(r)
        except Exception as e:                # one broken check must not hide the others
            log(repr(e)); r.add(MISSING, title, f"this check could not run ({type(e).__name__}: {str(e)[:120]})", f"Run {SETUP_CMD}")
    if r.fixes:
        say("\nHow to fix")
        for state, name, fix in r.fixes:
            say(f"  {state[0]} {name}: {fix}")
    say(f"\n{'NOT READY' if r.bad else 'READY'}" + (f" - {r.bad} problem(s) to fix first" if r.bad else
        f" - {r.warned} warning(s), nothing that stops the editor" if r.warned else " - everything works"))
    return not r.bad
