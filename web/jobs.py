"""The website's projects, and the queue that runs the editing engine for them.

The engine is not changed: `editor.py analyze` and `editor.py render` run as separate programs. Between them the
website changes only work/<id>/plan.json, the same file Claude edits.

Every website video is called web_<12 characters>, so the user's other videos are never touched.
"""
import json, os, queue, re, secrets, shutil, signal, subprocess, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import burmese                                                                          # noqa: E402
from support import log, redact                                                         # noqa: E402

DATA = Path(os.environ.get("EDITOR_DATA") or ROOT / "web_data")
KEEP_DAYS = float(os.environ.get("EDITOR_KEEP_DAYS") or 7)
MAX_MINUTES = float(os.environ.get("EDITOR_MAX_MINUTES") or 10)
MAX_BYTES = int(float(os.environ.get("EDITOR_MAX_GB") or 2) * 1e9)
JOB_HOURS = 3
ID = re.compile(r"web_[0-9a-f]{12}")
TYPES = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".3gp"}
# How a real video of these types begins. A text file that only calls itself .mp4 could be a list that points the video
# reader to other files, so it is refused before anything opens it.
STARTS = re.compile(rb"....(ftyp|moov|mdat|wide|free|skip|pnot)|\x1aE\xdf\xa3|RIFF....AVI ", re.S)
FORMATS = {"auto", "vertical", "horizontal", "square", "original"}
LANGS = {"my", "en", "th", "auto"}
BUSY = {"queued", "analyzing", "rendering"}

# A style only sets fields that plan.json already has. "focus" and "punch_zoom" stay as analyze chose them.
STYLES = {
    "lively": {"style": "motion", "accent": "FFD400", "sfx": 1, "camera": []},
    "calm": {"style": "motion", "accent": "8FE3FF", "sfx": 0, "camera": [[0, 1.0]]},
    "simple": {"style": "simple", "accent": "FFD400", "sfx": 0, "camera": []},
}

# What the engine says -> simple Burmese. First match wins.
SAY = [
    (r"disk space|disk is full", "သိမ်းစရာနေရာ မလောက်တော့ပါ။ Video ဟောင်းတွေကို ဖျက်ပြီး ပြန်စမ်းပါ။"),
    (r"no picture in", "ဒီဖိုင်ထဲမှာ ရုပ်မပါပါ။ အသံဖိုင် ဖြစ်နိုင်ပါတယ်။"),
    (r"is a picture|shorter than half", "ဒါက ဓာတ်ပုံ ဒါမှမဟုတ် အရမ်းတိုတဲ့ video ပါ။ ပိုရှည်တဲ့ video ကို သုံးပါ။"),
    (r"incomplete|damaged|not a video|does not contain", "ဒီဖိုင်က ပျက်နေတာ ဒါမှမဟုတ် video မဟုတ်တာ ဖြစ်နိုင်ပါတယ်။ ဖုန်းထဲမှာ ဖွင့်ကြည့်ပြီး ပြန်တင်ပါ။"),
    (r"cannot read this kind", "ဒီ video အမျိုးအစားကို မဖတ်နိုင်ပါ။ MP4 အနေနဲ့ သိမ်းပြီး ပြန်တင်ပါ။"),
    (r"memory", "ကွန်ပျူတာရဲ့ memory မလောက်ပါ။ ခဏနေမှ ပြန်စမ်းပါ။"),
    (r"[Dd]ownload|internet|connection", "လိုအပ်တဲ့ဖိုင်ကို အင်တာနက်ကနေ မယူနိုင်ပါ။ ခဏနေမှ ပြန်စမ်းပါ။"),
    (r"quality check", "ထွက်လာတဲ့ video က စစ်ဆေးမှု မအောင်ပါ။ ပြန်လုပ်ကြည့်ပါ။"),
    (r"cuts everything", "ဖြတ်လိုက်တာနဲ့ ဘာမှမကျန်တော့ပါ။"),
]
NOTICES = [
    (r"no speech was found", "စကားပြောသံ မတွေ့လို့ ဘာမှမဖြတ်ထားပါ၊ စာတန်းလည်း မပါပါ။"),
    (r"has no sound", "ဒီ video မှာ အသံမပါလို့ စာတန်း မရှိပါ။"),
    (r"NO CAPTIONS", "စကားကို စာအဖြစ် မပြောင်းနိုင်ခဲ့ပါ။ စာတန်းမပါဘဲ ဆက်လုပ်လို့ရပါတယ်။"),
    (r"file may be damaged", "ဖိုင်ရဲ့ တချို့အပိုင်းကို မဖတ်နိုင်ပါ။ ရလဒ်ကို သေချာစစ်ပါ။"),
]


class Problem(Exception):
    """Shown to the user as it is, in Burmese."""


class Missing(Exception):
    """There is no such video."""


def burmese_text(pairs, text, other):
    return next((my for pat, my in pairs if re.search(pat, text)), other)


def save(path, data):
    """Completely or not at all, and readable only by this user."""
    tmp = path.with_name(path.name + ".tmp")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    tmp.replace(path)


# ------------------------------------------------------------------ caption text

def shown(text):
    """Caption as the user reads it: without the engine's invisible word marks."""
    return re.sub(r"(?<=\S)\*( ?)\*(?=\S)", r"\1", text.replace("|", ""))


def marked(text):
    """The user's text with the marks back: "|" between Burmese words, *...* around every highlighted word."""
    text = re.sub(r"\s+", " ", text.replace("|", "")).strip()
    out = []
    for i, part in enumerate(text.split("*")):
        lit = i % 2 and i < text.count("*")               # a lone * without a partner highlights nothing
        words = []
        for w in part.split(" "):
            w = re.sub(f"[{burmese.MY}]+", lambda m: "|".join(burmese.units(m[0])), w)
            words.append("|".join(f"*{x}*" if lit else x for x in w.split("|")) if w else "")
        s = " ".join(words)
        if out and s and out[-1] and not out[-1].endswith(" ") and not s.startswith(" "):
            s = "|" + s
        out.append(s)
    return "".join(out)


# ------------------------------------------------------------------ projects

class Store:
    def __init__(self, engine=None):
        self.engine = engine or [sys.executable, str(ROOT / "editor.py")]
        self.lock, self.todo = threading.RLock(), queue.Queue()
        self.running = self.proc = None
        self.closing = False
        (DATA / "projects").mkdir(parents=True, exist_ok=True); os.chmod(DATA, 0o700)
        for d in ("raw", "work", "output"):
            (ROOT / d).mkdir(exist_ok=True)
        self.all = {}
        for f in (DATA / "projects").glob("web_*.json"):
            try:
                p = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                continue
            if p["state"] in BUSY:                         # the website was closed in the middle of the work
                p.update(state="failed", error="Website ရပ်သွားလို့ အလုပ် မပြီးခဲ့ပါ။ ပြန်စလို့ရပါတယ်။")
            self.all[p["id"]] = p
        self.clean()
        threading.Thread(target=self.work, daemon=True).start()

    def get(self, pid):
        with self.lock:
            if pid not in self.all:
                raise Missing(pid)
            return self.all[pid]

    def change(self, p, **kv):
        with self.lock:
            p.update(kv)
            if p["id"] in self.all:                        # not when it was deleted meanwhile
                save(DATA / "projects" / f"{p['id']}.json", p)

    def raw(self, p):
        return ROOT / "raw" / (p["id"] + p["ext"])

    def folder(self, p):
        return ROOT / "work" / p["id"]

    def results(self, p):
        """Finished files, by a short name the browser may ask for."""
        out = {}
        for fmt in FORMATS - {"auto"}:
            out[fmt] = ROOT / "output" / f"{p['id']}_{fmt}.mp4"
        out["srt"], out["picture"] = ROOT / "output" / f"{p['id']}.srt", ROOT / "output" / f"{p['id']}_thumbnail.jpg"
        return {k: f for k, f in out.items() if f.is_file()}

    def create(self, name, size, modified):
        name = re.sub(r"[\x00-\x1f/\\]", "", str(name)).strip()[-120:] or "video"
        ext = Path(name).suffix.lower()
        if ext not in TYPES:
            raise Problem("ဒါက video ဖိုင် မဟုတ်ပါ။ MP4 ဒါမှမဟုတ် MOV ဖိုင်ကို ရွေးပါ။")
        if not isinstance(size, int) or size <= 0:
            raise Problem("ဒီဖိုင်က အလွတ်ဖြစ်နေပါတယ်။")
        if size > MAX_BYTES:
            raise Problem(f"ဖိုင် အရမ်းကြီးပါတယ်။ {MAX_BYTES / 1e9:g} GB အထိပဲ ရပါတယ်။")
        with self.lock:
            for p in self.all.values():                    # the same file again: go on where it stopped
                if p["state"] == "uploading" and (p["name"], p["size"], p["modified"]) == (name, size, modified):
                    return p
            if shutil.disk_usage(ROOT).free < size * 2 + 3e9:
                raise Problem(SAY[0][1])
            p = {"id": "web_" + secrets.token_hex(6), "name": name, "ext": ext, "size": size, "modified": modified,
                 "created": time.time(), "touched": time.time(), "state": "uploading", "style": "lively", "lang": "my",
                 "format": "auto", "check": True, "title": ["", ""], "notices": [], "error": ""}
            self.all[p["id"]] = p
            self.raw(p).touch(mode=0o600); self.change(p)
            return p

    def uploaded(self, p):
        """Look at the finished upload before any work is started."""
        from editor import probe
        from support import EditorError
        with open(self.raw(p), "rb") as f:
            start = f.read(12)
        try:
            if not STARTS.match(start):
                raise EditorError("The file is damaged, or it is not a video.")
            info = probe(self.raw(p))
        except EditorError as e:
            why = burmese_text(SAY, e.what, "ဒီ video ကို မဖတ်နိုင်ပါ။ တခြားဖိုင်နဲ့ စမ်းကြည့်ပါ။")
            self.delete(p); raise Problem(why) from None
        if info["duration"] > MAX_MINUTES * 60:
            self.delete(p); raise Problem(f"Video အရမ်းရှည်ပါတယ်။ {MAX_MINUTES:g} မိနစ်အထိပဲ ရပါတယ်။")
        self.change(p, state="ready", seconds=round(info["duration"], 1), wide=info["width"] > info["height"], touched=time.time())

    # -------------------------------------------------------------- captions

    def plan(self, p):
        try:
            return json.loads((self.folder(p) / "plan.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            raise Problem("ဒီ video ရဲ့ စာတန်းတွေ မရှိသေးပါ။") from None

    def captions(self, p):
        out = []
        for i, c in enumerate(self.plan(p)["captions"]):
            text = shown(c["text"])
            out.append({"i": i, "start": c["start"], "end": c["end"], "text": text, "first": c.get("first", text),
                        "review": bool(c.get("review")), "unsure": c.get("unsure") or [],
                        "spelling": bool(burmese.problems(text.replace("*", "")))})
        return out

    def save_captions(self, p, title, rows):
        with self.lock:
            if p["state"] in BUSY:
                raise Problem("အလုပ်လုပ်နေတုန်း စာတန်းကို ပြင်လို့မရပါ။")
            plan = self.plan(p)
            title = [re.sub(r"[|\s]+", " ", str(x)).strip()[:60] for x in (list(title) + ["", ""])[:2]]
            plan["title"] = "|".join(x for x in title if x)
            for r in rows:
                i, text = r.get("i"), r.get("text")
                if type(i) is not int or not 0 <= i < len(plan["captions"]) or not isinstance(text, str) or len(text) > 500:
                    raise Problem("စာတန်းကို မသိမ်းနိုင်ပါ။ စာမျက်နှာကို ပြန်ဖွင့်ပြီး စမ်းပါ။")
                c = plan["captions"][i]
                now = shown(c["text"])
                if text.strip() != now:                    # untouched lines keep their exact word times
                    c.setdefault("first", now)
                    c["text"], c["words"] = marked(text), []
                c["review"] = bool(r.get("review")) and bool(text.strip())
            save(self.folder(p) / "plan.json", plan)
            self.change(p, title=title, touched=time.time())

    def apply(self, p):
        """Write the chosen style and shape into the plan."""
        plan = self.plan(p)
        s = STYLES[p["style"]]
        plan["style"], plan["sfx"], plan["camera"] = s["style"], s["sfx"], s["camera"]
        plan["caption_style"]["accent"] = s["accent"]
        i = plan["info"]
        plan["formats"] = [p["format"] if p["format"] != "auto" else "vertical" if i["height"] >= i["width"] else "horizontal"]
        plan["title"] = "|".join(x for x in p["title"] if x)
        save(self.folder(p) / "plan.json", plan)

    # -------------------------------------------------------------- work

    def start(self, p, what, style, fmt, lang=None, check=True):
        if style not in STYLES or fmt not in FORMATS or lang is not None and lang not in LANGS:
            raise Problem("ရွေးထားတာ မမှန်ပါ။ စာမျက်နှာကို ပြန်ဖွင့်ပြီး စမ်းပါ။")
        with self.lock:
            if p["state"] in BUSY:
                raise Problem("ဒီ video ကို လုပ်နေပြီးသားပါ။")
            if p["state"] == "uploading":
                raise Problem("Video တင်လို့ မပြီးသေးပါ။")
            if what == "render":
                self.plan(p)
            self.change(p, state="queued", todo=what, style=style, format=fmt, lang=lang or p["lang"], check=bool(check),
                        error="", detail="", stage="wait", part=0, touched=time.time(), began=time.time())
        self.todo.put(p["id"])

    def work(self):
        while True:
            pid = self.todo.get()
            with self.lock:
                p = self.all.get(pid)
                if not p or p["state"] != "queued" or self.closing:
                    continue
                self.running = pid
            try:
                if p["todo"] == "analyze":
                    self.analyze(p)
                    if p["state"] == "review" and not p["check"]:
                        self.change(p, state="queued", todo="render", stage="wait", part=0)
                if p["todo"] == "render" and p["state"] == "queued":
                    self.render(p)
            except Problem as e:
                self.change(p, state="failed", error=str(e))
            except Exception as e:                         # one bad video must never stop the queue
                log(repr(e))
                self.change(p, state="failed", error="မမျှော်လင့်တဲ့ ပြဿနာ ဖြစ်သွားပါတယ်။ ပြန်စမ်းကြည့်ပါ။", detail=redact(repr(e))[:500])
            finally:
                with self.lock:
                    self.running = self.proc = None

    def analyze(self, p):
        self.change(p, state="analyzing", stage="listen", part=0)
        f = self.folder(p) / "plan.json"
        before = f.stat().st_mtime_ns if f.exists() else 0
        lang = ["--lang", p["lang"]] if p["lang"] != "auto" else []
        code, text = self.run(p, ["analyze", str(self.raw(p)), *lang])
        if p["state"] != "analyzing":                      # cancelled
            return
        # Without captions the engine reports a failure but has still saved the cuts: the work can go on
        if code and not (f.exists() and f.stat().st_mtime_ns != before):
            return self.failed(p, text)
        plan = self.plan(p)
        notices = [burmese_text(NOTICES, x, "") for x in plan["problems"]]
        self.change(p, state="review", notices=[x for x in notices if x], touched=time.time())

    def render(self, p):
        self.apply(p)
        self.change(p, state="rendering", stage="cut", part=0)
        t = time.time()
        code, text = self.run(p, ["render", str(self.folder(p))])
        if p["state"] != "rendering":
            return
        if code:
            return self.failed(p, text)
        fmt = self.plan(p)["formats"][0]
        for k, f in self.results(p).items():               # results in a shape chosen earlier are out of date now
            if k in FORMATS and k != fmt:
                f.unlink()
        self.change(p, state="done", made=round(time.time()), took=round(time.time() - t), touched=time.time())

    def failed(self, p, text):
        m = re.search(r"PROBLEM: (.+)", text)
        what = m[1] if m else text.strip()[-300:]
        self.change(p, state="failed", error=burmese_text(SAY, what, "တည်းဖြတ်လို့ မရခဲ့ပါ။ ပြန်စမ်းကြည့်ပါ။"),
                    detail=redact(what).replace(str(ROOT), "")[:500])

    def run(self, p, args):
        """Run the engine; follow what it prints and the files it makes, to show progress."""
        env = {k: v for k, v in os.environ.items() if not re.search(r"(?i)password|secret|token|api_?key", k)}
        with self.lock:
            if self.closing or p["state"] not in BUSY:
                return 1, ""
            self.proc = proc = subprocess.Popen([*self.engine, *args], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                                start_new_session=True, env=env)
        lines, total, overlay = [], [0], self.folder(p) / "overlay"

        def read():
            for line in proc.stdout:
                lines.append(line)
                if m := re.search(r"part (\d+) of (\d+)", line):
                    p.update(stage="listen", part=(int(m[1]) - 1) / int(m[2]))
                elif "Downloading" in line:
                    p.update(stage="download", part=0)
                elif m := re.search(r"Drawing captions \((\d+) frames", line):
                    total[0] = int(m[1]); p.update(stage="draw", part=0)
                elif "Building the picture" in line:
                    total[0] = 0; p.update(stage="build", part=0)
        reader = threading.Thread(target=read, daemon=True); reader.start()
        end = time.time() + JOB_HOURS * 3600
        while proc.poll() is None:
            if total[0]:
                p["part"] = min(1, sum(1 for _ in overlay.glob("[0-9]*.png")) / total[0])
            if time.time() > end:
                self.kill(proc); lines.append("PROBLEM: took too long")
            time.sleep(.5)
        reader.join(5)
        return proc.returncode, "".join(lines)

    @staticmethod
    def kill(proc):
        """The engine starts FFmpeg and browsers; they share its process group, so all of them stop."""
        for sig, wait in ((signal.SIGTERM, 4), (signal.SIGKILL, 4)):
            try:
                os.killpg(proc.pid, sig); proc.wait(wait)
            except ProcessLookupError:
                return
            except subprocess.TimeoutExpired:
                continue

    def cancel(self, p):
        with self.lock:
            if p["state"] not in BUSY:
                return
            back = "review" if p["todo"] == "render" else "ready"
            proc = self.proc if self.running == p["id"] else None
            self.change(p, state=back, stage="", part=0)
        if proc:
            self.kill(proc)

    def delete(self, p):
        self.cancel(p)
        with self.lock:
            pid = p["id"]
            if not ID.fullmatch(pid):
                raise Missing(pid)
            self.all.pop(pid, None)
        self.wipe(pid)

    @staticmethod
    def wipe(pid):
        for f in [*(ROOT / "raw").glob(f"{pid}.*"), *(ROOT / "output").glob(f"{pid}[._]*"), *(ROOT / "logs").glob(f"*-{pid}-*.log")]:
            f.unlink(missing_ok=True)
        shutil.rmtree(ROOT / "work" / pid, ignore_errors=True)
        (DATA / "projects" / f"{pid}.json").unlink(missing_ok=True)

    def clean(self):
        """Delete videos nobody opened or changed for KEEP_DAYS."""
        with self.lock:
            old = [p for p in self.all.values() if p["state"] not in BUSY and p["touched"] < time.time() - KEEP_DAYS * 86400]
        for p in old:
            self.delete(p)

    def close(self):
        self.closing = True
        if self.proc:
            self.kill(self.proc)
