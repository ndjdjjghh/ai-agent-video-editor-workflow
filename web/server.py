#!/usr/bin/env python3
"""Private website for the AI video editor. One user, one password.

  web/server.py password -    the same, read from a pipe (used by mac/Setup.command)
  web/server.py password      choose the password (typed here, never shown, stored only as a scrypt hash)
  web/server.py               start the website on this computer: http://127.0.0.1:8000

It listens on this computer only. Everything except the login page needs the password.
"""
import asyncio, base64, contextlib, getpass, hashlib, hmac, io, json, os, re, secrets, sys, threading, time, wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
from support import prepare                                                             # noqa: E402

if __name__ == "__main__":
    prepare()                                              # use the project's own Python, like editor.py
try:
    from starlette.applications import Starlette
    from starlette.concurrency import run_in_threadpool
    from starlette.requests import ClientDisconnect
    from starlette.responses import FileResponse, JSONResponse, Response
    from starlette.routing import Route
except ImportError:
    sys.exit("✗ PROBLEM: the website packages are not installed.\n  WHAT TO DO: python3 -m pip install -r requirements-web.txt")
import jobs                                                                             # noqa: E402
from jobs import DATA, Missing, Problem, save                                                    # noqa: E402

COOKIE, SESSION_DAYS = "editor_session", 30
TRIES, LOCK_MINUTES = 5, 15
HTTPS = os.environ.get("EDITOR_HTTPS") == "1"              # must be 1 on the internet: the cookie then travels only over HTTPS
CHUNK = 4 * 1024 * 1024


# ------------------------------------------------------------------ password and login

def make_hash(password):
    salt = secrets.token_bytes(16)
    return "scrypt:" + ":".join(base64.urlsafe_b64encode(x).decode() for x in (salt, scrypt(password, salt)))


def scrypt(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=2 ** 26, dklen=32)


def read(name, other):
    try:
        return json.loads((DATA / name).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return other


class Login:
    """Wrong tries and sessions are kept on disk, so a restart neither resets the limit nor logs the user out."""

    def __init__(self):
        self.hash = os.environ.get("EDITOR_PASSWORD_HASH") or read("password.json", {}).get("hash", "")
        if not re.fullmatch(r"scrypt:[\w=-]+:[\w=-]+", self.hash):
            sys.exit("✗ PROBLEM: the website has no password yet, so it will not start.\n  WHAT TO DO: python3 web/server.py password")
        self.lock = threading.Lock()

    def check(self, password):
        """Returns a new session token, None (wrong), or the seconds to wait."""
        with self.lock:                                    # one at a time: parallel guesses cannot pass the limit
            now = time.time()
            wrong = [t for t in read("wrong.json", []) if now - t < LOCK_MINUTES * 60]
            if len(wrong) >= TRIES:
                return int(wrong[-1] + LOCK_MINUTES * 60 - now) + 1
            salt, want = (base64.urlsafe_b64decode(x) for x in self.hash.split(":")[1:])
            if not hmac.compare_digest(scrypt(password, salt), want):
                save(DATA / "wrong.json", wrong + [now]); return None
            save(DATA / "wrong.json", [])
            token = secrets.token_urlsafe(32)
            all_ = {k: v for k, v in read("sessions.json", {}).items() if v > now}
            all_[self.key(token)] = now + SESSION_DAYS * 86400
            save(DATA / "sessions.json", dict(sorted(all_.items(), key=lambda x: -x[1])[:20]))
            return token

    def key(self, token):
        """Only a fingerprint is stored. It includes the password's hash: a new password ends all sessions."""
        return hmac.new(self.hash.encode(), token.encode(), "sha256").hexdigest()

    def ok(self, token):
        return bool(token) and read("sessions.json", {}).get(self.key(token), 0) > time.time()

    def end(self, token):
        with self.lock:
            all_ = read("sessions.json", {}); all_.pop(self.key(token), None); save(DATA / "sessions.json", all_)


# ------------------------------------------------------------------ guard around every request

HEADERS = {
    "content-security-policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; media-src 'self'; "
                               "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "x-content-type-options": "nosniff", "x-frame-options": "DENY", "referrer-policy": "no-referrer",
    "x-robots-tag": "noindex, nofollow", "cross-origin-resource-policy": "same-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
}


class Guard:
    """Closed unless opened: only the names in OPEN can be reached without the password."""
    OPEN = {"/", "/app.js", "/style.css", "/icon.svg", "/api/login"}

    def __init__(self, app, login):
        self.app, self.login = app, login

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        heads = {k.decode("latin1"): v.decode("latin1") for k, v in scope["headers"]}
        # At home only this computer's own names are answered: a web page elsewhere cannot point its name at this website
        if not HTTPS and not re.fullmatch(r"(127\.0\.0\.1|localhost)(:\d+)?", heads.get("host", "")):
            return await fail("ခွင့်မပြုပါ။", 403)(scope, receive, send)

        async def out(m):
            if m["type"] == "http.response.start":
                m["headers"] = [*m["headers"], *((k.encode(), v.encode()) for k, v in HEADERS.items())]
                if scope["path"].startswith("/api/"):
                    m["headers"].append((b"cache-control", b"private, no-store"))
                if HTTPS:
                    m["headers"].append((b"strict-transport-security", b"max-age=31536000"))
            await send(m)
        token = next((c.split("=", 1)[1] for c in re.split(r";\s*", heads.get("cookie", "")) if c.startswith(COOKIE + "=")), "")
        if scope["path"] not in self.OPEN and not self.login.ok(token):
            return await fail("ဝင်ဖို့ password လိုပါတယ်။", 401)(scope, receive, out)
        # Another website cannot add this header, so it cannot act in the user's name
        if scope["method"] not in ("GET", "HEAD") and heads.get("x-editor") != "1":
            return await fail("ခွင့်မပြုပါ။", 403)(scope, receive, out)
        scope.setdefault("state", {})["token"] = token
        await self.app(scope, receive, out)


def fail(text, code=400, **more):
    return JSONResponse({"error": text, **more}, code)


async def body(request, limit=1_000_000):
    data = b""
    async for x in request.stream():
        data += x
        if len(data) > limit:
            raise Problem("ပို့တဲ့ စာ အရမ်းများနေပါတယ်။")
    try:
        d = json.loads(data)
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise Problem("မမှန်ကန်တဲ့ တောင်းဆိုမှုပါ။")
    return d


# ------------------------------------------------------------------ pages

def make_app(engine=None):
    login, store, uploads = Login(), jobs.Store(engine), {}

    def view(p):
        """What the browser may know. No paths."""
        out = {k: p.get(k) for k in ("id", "name", "size", "state", "style", "lang", "format", "title", "check", "notices", "error",
                                     "detail", "seconds", "wide", "stage", "part", "made", "took", "todo")}
        out["received"] = store.raw(p).stat().st_size if p["state"] == "uploading" and store.raw(p).exists() else None
        out["elapsed"] = round(time.time() - p["began"]) if p["state"] in jobs.BUSY else None
        out["files"] = {k: f.stat().st_size for k, f in store.results(p).items()}
        out["planned"] = (store.folder(p) / "plan.json").exists()
        out["days"] = max(0, round(jobs.KEEP_DAYS - (time.time() - p["touched"]) / 86400, 1))
        return out

    def static(name, kind):
        async def page(request):
            return FileResponse(HERE / "static" / name, media_type=kind, headers={"cache-control": "no-cache"})
        return page

    async def sign_in(request):
        d = await body(request, 5000)
        password = d.get("password")
        if not isinstance(password, str) or not 0 < len(password) <= 500:
            return fail("Password ထည့်ပါ။")
        got = await run_in_threadpool(login.check, password)
        if isinstance(got, int):
            return fail(f"အကြိမ်များစွာ မှားသွားလို့ ခဏပိတ်ထားပါတယ်။ {got // 60 + 1} မိနစ်နေမှ ပြန်စမ်းပါ။", 429)
        if not got:
            return fail("Password မမှန်ပါ။", 401)
        r = JSONResponse({"ok": True})
        r.set_cookie(COOKIE, got, max_age=SESSION_DAYS * 86400, httponly=True, secure=HTTPS, samesite="strict", path="/")
        return r

    async def sign_out(request):
        await run_in_threadpool(login.end, request.state.token)
        r = JSONResponse({"ok": True}); r.delete_cookie(COOKIE, path="/")
        return r

    async def projects(request):
        if request.method == "POST":
            d = await body(request)
            return JSONResponse({**view(store.create(d.get("name"), d.get("size"), d.get("modified"))), "chunk": CHUNK})
        rows = sorted(store.all.copy().values(), key=lambda p: -p["created"])
        return JSONResponse({"projects": [view(p) for p in rows], "max_minutes": jobs.MAX_MINUTES, "max_bytes": jobs.MAX_BYTES,
                             "keep_days": jobs.KEEP_DAYS})

    async def project(request):
        p = store.get(request.path_params["pid"])
        if request.method == "DELETE":
            await run_in_threadpool(store.delete, p); uploads.pop(p["id"], None)
            return JSONResponse({"ok": True})
        return JSONResponse(view(p))

    async def data(request):
        """One piece of the upload. The size of the file so far says where to go on, also after a lost connection."""
        p = store.get(request.path_params["pid"])
        async with uploads.setdefault(p["id"], asyncio.Lock()):
            if p["state"] != "uploading":
                return JSONResponse(view(p))
            f = store.raw(p); have = f.stat().st_size
            if request.query_params.get("offset") != str(have):
                return fail("နေရာမကိုက်ပါ", 409, received=have)
            with open(f, "ab") as out:
                got = 0
                try:
                    async for x in request.stream():
                        got += len(x)
                        if got > CHUNK or have + got > p["size"]:
                            out.flush(); out.truncate(have); raise Problem("ဖိုင်အရွယ်အစား မကိုက်ပါ။ ပြန်တင်ပါ။")
                        out.write(x)
                except ClientDisconnect:
                    return fail("ပြတ်သွားပါတယ်", 400)      # what arrived is kept
            p["touched"] = time.time()
            if f.stat().st_size == p["size"]:
                await run_in_threadpool(store.uploaded, p)
            return JSONResponse(view(p))

    async def start(request):
        p, d, what = store.get(request.path_params["pid"]), await body(request), request.path_params["what"]
        if what not in ("analyze", "render"):
            return fail("မရှိပါ။", 404)
        await run_in_threadpool(store.start, p, what, d.get("style"), d.get("format"),
                                d.get("lang") if what == "analyze" else None, d.get("check", True))
        return JSONResponse(view(p))

    async def cancel(request):
        p = store.get(request.path_params["pid"])
        await run_in_threadpool(store.cancel, p)
        return JSONResponse(view(p))

    async def captions(request):
        p = store.get(request.path_params["pid"])
        if request.method == "PUT":
            d = await body(request)
            if not isinstance(d.get("captions"), list) or not isinstance(d.get("title"), list) or not all(isinstance(x, dict) for x in d["captions"]):
                raise Problem("စာတန်းကို မသိမ်းနိုင်ပါ။")
            await run_in_threadpool(store.save_captions, p, d["title"], d["captions"])
        return JSONResponse({"title": p["title"], "captions": await run_in_threadpool(store.captions, p)})

    async def sound(request):
        """The original sound of one caption."""
        p = store.get(request.path_params["pid"])
        rows = store.plan(p)["captions"]; i = request.path_params["i"]
        f = store.folder(p) / "audio.wav"
        if i >= len(rows) or not f.exists():
            return fail("အသံ မရှိပါ။", 404)
        out = io.BytesIO()
        with wave.open(str(f)) as a, wave.open(out, "wb") as b:
            r = a.getframerate(); s = max(0, int((rows[i]["start"] - .15) * r))
            a.setpos(min(s, a.getnframes())); b.setparams(a.getparams())
            b.writeframes(a.readframes(int((rows[i]["end"] + .2) * r) - s))
        return ranged(request, out.getvalue(), "audio/wav")

    async def file(request):
        p = store.get(request.path_params["pid"]); f = store.results(p).get(request.path_params["kind"])
        if not f:
            return fail("ဖိုင် မရှိပါ။", 404)
        p["touched"] = time.time()
        kind = {".mp4": "video/mp4", ".jpg": "image/jpeg", ".srt": "text/plain; charset=utf-8"}[f.suffix]
        save_as = f"{Path(p['name']).stem}_edited{f.suffix}" if "download" in request.query_params else None
        return FileResponse(f, media_type=kind, filename=save_as)

    async def on_problem(request, e):
        return fail(str(e))

    async def on_missing(request, e):
        return fail("ဒီ video မရှိတော့ပါ။", 404)

    @contextlib.asynccontextmanager
    async def life(app):
        async def cleaner():
            while True:
                await asyncio.sleep(3600); await run_in_threadpool(store.clean)
        t = asyncio.create_task(cleaner())
        yield
        t.cancel(); await run_in_threadpool(store.close)

    P = "/api/projects/{pid}"
    app = Starlette(routes=[
        Route("/", static("index.html", "text/html")), Route("/app.js", static("app.js", "text/javascript")),
        Route("/style.css", static("style.css", "text/css")), Route("/icon.svg", static("icon.svg", "image/svg+xml")),
        Route("/api/login", sign_in, methods=["POST"]), Route("/api/logout", sign_out, methods=["POST"]),
        Route("/api/projects", projects, methods=["GET", "POST"]), Route(P, project, methods=["GET", "DELETE"]),
        Route(P + "/data", data, methods=["PUT"]), Route(P + "/captions", captions, methods=["GET", "PUT"]),
        Route(P + "/sound/{i:int}", sound), Route(P + "/file/{kind}", file), Route(P + "/cancel", cancel, methods=["POST"]),
        Route(P + "/{what}", start, methods=["POST"]),
    ], exception_handlers={Problem: on_problem, Missing: on_missing}, lifespan=life)
    app.state.store = store
    return Guard(app, login)


def ranged(request, data, kind):
    """iPhones play sound only from a server that can send a part of it."""
    m = re.fullmatch(r"bytes=(\d+)-(\d*)", request.headers.get("range", ""))
    if not m:
        return Response(data, media_type=kind, headers={"accept-ranges": "bytes"})
    a, b = int(m[1]), min(int(m[2] or len(data)), len(data) - 1)
    if a > b:
        return Response(status_code=416, headers={"content-range": f"bytes */{len(data)}"})
    return Response(data[a:b + 1], 206, media_type=kind, headers={"accept-ranges": "bytes", "content-range": f"bytes {a}-{b}/{len(data)}"})


def choose_password(piped=False):
    """Typed here, or (piped) one line from mac/Setup.command, which asked for it twice in a window."""
    if not piped:
        print("Choose a password of at least 12 characters. It is not shown while you type.")
    a = sys.stdin.readline().rstrip("\n") if piped else getpass.getpass("Password: ")
    if len(a) < 12:
        sys.exit("✗ Too short. Nothing was saved.")
    if not piped and a != getpass.getpass("Again: "):
        sys.exit("✗ The two were different. Nothing was saved.")
    DATA.mkdir(parents=True, exist_ok=True); os.chmod(DATA, 0o700)
    save(DATA / "password.json", {"hash": make_hash(a)}); save(DATA / "wrong.json", [])
    print("Saved. Start the website with: python3 web/server.py")


def serve(app, port, log="warning"):
    """Until stopped. A half-finished upload or a paused video in the browser may delay the stop by 2 seconds only."""
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=port, log_level=log, server_header=False, timeout_graceful_shutdown=2)


if __name__ == "__main__":
    if sys.argv[1:] == ["password"]:
        choose_password()
    elif sys.argv[1:] == ["password", "-"]:
        choose_password(piped=True)
    elif sys.argv[1:]:
        sys.exit(__doc__)
    else:
        app, port = make_app(), int(os.environ.get("PORT") or 8000)
        print(f"Open http://127.0.0.1:{port} in your browser. To stop: Ctrl+C", flush=True)
        serve(app, port)
