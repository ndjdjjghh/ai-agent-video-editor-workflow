"""Tests of the private website:  python3 -m unittest tests.test_web

Everything runs in a temporary copy, on this computer only, with a password made for the test.
A stand-in replaces the slow engine; tests/test_editor.py tests the real one.
"""
import http.client, json, os, re, secrets, shutil, socket, subprocess, sys, tempfile, time, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
CODE = ["editor.py", "support.py", "burmese.py", "motion.py", "effects.py", "overlay.js", "data", "fonts", "web"]
FAKE = r'''
import json, sys, time, shutil, subprocess
from pathlib import Path
what, path = sys.argv[1], Path(sys.argv[2]); root = Path.cwd(); name = path.stem
mode = (root / "mode").read_text() if (root / "mode").exists() else ""
print("Listening: part 1 of 5", flush=True)
if mode == "slow":
    c = subprocess.Popen(["sleep", "60"]); (root / "child").write_text(str(c.pid)); c.wait()
if mode == "full":
    print("\n✗ PROBLEM: The disk is full.\n  WHAT TO DO: free space"); sys.exit(1)
work = root / "work" / name
if what == "analyze":
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy(root / "voice.wav", work / "audio.wav")
    caps = [] if mode == "nospeech" else [
        {"start": .1, "end": .9, "text": "စာ|တန်း စမ်း", "words": [[.1, .5, "စာတန်း"], [.5, .9, "စမ်း"]], "confidence": .95, "review": False},
        {"start": 1.2, "end": 2.5, "text": "ဧအိုင်", "words": [], "confidence": .4, "unsure": ["ဧအိုင်"], "review": True}]
    (work / "plan.json").write_text(json.dumps({"source": str(path), "info": {"width": 360, "height": 640, "fps": 24, "duration": 3.0,
        "has_audio": True, "hdr": False}, "formats": ["vertical"], "keep": [[0, 3]], "style": "motion", "title": "", "captions": caps,
        "problems": ["NO CAPTIONS: Turning speech into text failed"] if mode == "nospeech" else [], "faces": [], "focus": "all", "punch_zoom": True,
        "caption_style": {"size": 1.0, "color": "FFFFFF", "accent": "FFD400", "bottom": None}}))
    sys.exit(mode == "nospeech")
plan = json.loads((work / "plan.json").read_text())
for f in plan["formats"]:
    shutil.copy(root / "small.mp4", root / "output" / f"{name}_{f}.mp4")
(root / "output" / f"{name}.srt").write_text("1"); (root / "output" / f"{name}_thumbnail.jpg").write_bytes(b"x")
'''
# The website of a test ends with the test, also when the test is ended by force: its input then closes.
# Left running, it would keep the output open, and whoever started the tests would wait for ever.
RUN = """
import os, signal, sys, threading
sys.path.insert(0, 'web')
import server
threading.Thread(target=lambda: (sys.stdin.buffer.raw.read(1), os.kill(os.getpid(), signal.SIGTERM)), daemon=True).start()
server.serve(server.make_app([sys.executable, 'fake.py']), int(sys.argv[1]), 'critical')
"""


class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="web-test-"))
        for f in CODE:
            (shutil.copytree if (HERE / f).is_dir() else shutil.copy2)(HERE / f, cls.tmp / f)
        if (HERE / ".venv").exists():
            (cls.tmp / ".venv").symlink_to(HERE / ".venv")
        (cls.tmp / "fake.py").write_text(FAKE)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=360x640:r=24:d=3", "-f", "lavfi", "-i", "sine=f=300:d=3",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", cls.tmp / "small.mp4"], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", cls.tmp / "small.mp4", "-ac", "1", "-ar", "48000", cls.tmp / "voice.wav"], check=True)
        cls.video = (cls.tmp / "small.mp4").read_bytes()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def setUp(self):
        self.password = secrets.token_urlsafe(16)
        out = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0,'web'); import server; print(server.make_hash(sys.stdin.read()))"],
                             input=self.password, cwd=self.tmp, capture_output=True, text=True, check=True).stdout.strip()
        self.env = {**os.environ, "EDITOR_PASSWORD_HASH": out, "EDITOR_HTTPS": "0"}
        for d in ("web_data", "raw", "work", "output"):
            shutil.rmtree(self.tmp / d, ignore_errors=True)
        (self.tmp / "mode").unlink(missing_ok=True)
        self.cookie = ""; self.addCleanup(self.halt); self.boot()                 # a cleanup runs also when the start fails

    def boot(self, **env):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); self.port = s.getsockname()[1]
        self.server = subprocess.Popen([sys.executable, "-c", RUN, str(self.port)], cwd=self.tmp, env={**self.env, **env}, stdin=subprocess.PIPE)
        for _ in range(100):
            try:
                self.call("GET", "/"); return
            except OSError:
                time.sleep(.1)
        self.fail("the website did not start")

    def halt(self):
        self.server.terminate()
        try:
            self.server.wait(15)
        finally:
            self.server.kill(); self.server.wait(); self.server.stdin.close()

    def call(self, method, path, data=None, raw=None, head=None, cookie=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        c.request(method, path, raw if raw is not None else json.dumps(data) if data is not None else None,
                  {"X-Editor": "1", "Cookie": self.cookie if cookie is None else cookie, **(head or {})})
        r = c.getresponse(); b = r.read(); c.close()
        r.json = json.loads(b) if r.getheader("content-type", "").startswith("application/json") else None
        r.body = b
        return r

    def login(self):
        r = self.call("POST", "/api/login", {"password": self.password})
        self.assertEqual(r.status, 200)
        self.cookie = r.getheader("set-cookie").split(";")[0]
        return r

    def upload(self, name="my clip.mp4"):
        v = self.video
        p = self.call("POST", "/api/projects", {"name": name, "size": len(v), "modified": 1}).json
        r = self.call("PUT", f"/api/projects/{p['id']}/data?offset=0", raw=v)
        self.assertEqual((r.status, r.json["state"]), (200, "ready"))
        return "/api/projects/" + p["id"]

    def wait(self, path, *states):
        for _ in range(150):
            p = self.call("GET", path).json
            if p["state"] in states:
                return p
            time.sleep(.1)
        self.fail(f"still {p['state']}")

    def edit(self, path, what="analyze", **kw):
        return self.call("POST", f"{path}/{what}", {"style": "lively", "format": "auto", "lang": "my", "check": True, **kw})


class Privacy(Site):
    def test_nothing_without_the_password(self):
        self.login(); p = self.upload(); self.edit(p, check=False); self.wait(p, "done")
        paths = [("GET", "/api/projects"), ("POST", "/api/projects"), ("GET", p), ("DELETE", p), ("PUT", p + "/data?offset=0"), ("GET", p + "/captions"),
                 ("PUT", p + "/captions"), ("GET", p + "/sound/0"), ("GET", p + "/file/vertical"), ("GET", p + "/file/picture"), ("POST", p + "/render"),
                 ("POST", p + "/cancel"), ("POST", "/api/logout"), ("GET", "/web_data/password.json"), ("GET", "/anything")]
        for bad in ("", "editor_session=", "editor_session=guess", "other=" + self.cookie.split("=", 1)[1]):
            for m, path in paths:
                self.assertEqual(self.call(m, path, {}, cookie=bad).status, 401, (bad, m, path))
        self.assertEqual(self.call("GET", p + "/file/vertical").body, self.video)

    def test_wrong_passwords_are_limited_even_after_a_restart(self):
        self.assertEqual([self.call("POST", "/api/login", {"password": f"wrong{i}"}).status for i in range(6)], [401] * 5 + [429])
        self.assertEqual(self.call("POST", "/api/login", {"password": self.password}).status, 429)
        self.halt(); self.boot()
        self.assertEqual(self.call("POST", "/api/login", {"password": self.password}).status, 429)

    def test_cookie_logout_and_new_password(self):
        r = self.login()
        for x in ("HttpOnly", "SameSite=strict"):
            self.assertIn(x.lower(), r.getheader("set-cookie").lower())
        old = self.cookie
        self.halt(); self.boot(EDITOR_HTTPS="1")
        self.assertEqual(self.call("GET", "/api/projects").status, 200)          # a restart does not log out
        self.assertIn("secure", self.login().getheader("set-cookie").lower())
        self.call("POST", "/api/logout", {}, cookie=old)
        self.assertEqual(self.call("GET", "/api/projects", cookie=old).status, 401)
        self.halt(); self.env["EDITOR_PASSWORD_HASH"] = "scrypt:AAAA:AAAA"; self.boot()
        self.assertEqual(self.call("GET", "/api/projects").status, 401)          # a new password ends every session

    def test_other_websites_cannot_act_for_the_user(self):
        self.login()
        self.assertEqual(self.call("POST", "/api/projects", {}, head={"X-Editor": ""}).status, 403)
        r = self.call("GET", "/")
        self.assertIn("frame-ancestors 'none'", r.getheader("content-security-policy")); self.assertIn("noindex", r.getheader("x-robots-tag"))

    def test_no_secret_is_stored_or_sent(self):
        self.login()
        stored = "".join(f.read_text() for f in (self.tmp / "web_data").rglob("*.json"))
        self.assertNotIn(self.password, stored); self.assertNotIn(self.cookie.split("=", 1)[1], stored)
        for f in (self.tmp / "web_data").glob("*.json"):
            self.assertEqual(f.stat().st_mode & 0o077, 0)
        for f in ("/", "/app.js", "/style.css"):
            self.assertNotRegex(self.call("GET", f).body.decode(), r"(?i)scrypt|sk-ant|api[_-]?key|PASSWORD_HASH")

    def test_will_not_start_without_a_password(self):
        env = {k: v for k, v in self.env.items() if k != "EDITOR_PASSWORD_HASH"}
        p = subprocess.run([sys.executable, "web/server.py"], cwd=self.tmp, env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 1); self.assertIn("no password yet", p.stderr)


class Upload(Site):
    def test_continues_after_a_lost_connection(self):
        self.login(); v = self.video; d = {"name": "a.mov", "size": len(v), "modified": 5}
        p = self.call("POST", "/api/projects", d).json; u = f"/api/projects/{p['id']}/data?offset="
        self.assertEqual(self.call("PUT", u + "0", raw=v[:1000]).json["received"], 1000)
        s = socket.create_connection(("127.0.0.1", self.port))                   # breaks off in the middle of a piece
        s.sendall(f"PUT {u}1000 HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Editor: 1\r\nCookie: {self.cookie}\r\nContent-Length: 5000\r\n\r\n".encode() + v[1000:1500]); time.sleep(.3); s.close(); time.sleep(.3)
        r = self.call("PUT", u + "0", raw=v[:1000]); self.assertEqual((r.status, r.json["received"]), (409, 1500))
        self.halt(); self.boot()
        again = self.call("POST", "/api/projects", d).json
        self.assertEqual((again["id"], again["received"]), (p["id"], 1500))
        self.assertEqual(self.call("PUT", u + "1500", raw=v[1500:]).json["state"], "ready")
        self.assertEqual((self.tmp / "raw" / (p["id"] + ".mov")).read_bytes(), v)

    def test_refuses_what_it_cannot_use(self):
        self.login(); new = lambda **k: self.call("POST", "/api/projects", {"name": "a.mp4", "size": 10, "modified": 1, **k})
        for bad in ({"name": "a.exe"}, {"size": 0}, {"size": "x"}, {"size": 10 ** 13}, {"name": None}):
            r = new(**bad); self.assertEqual(r.status, 400, bad); self.assertRegex(r.json["error"], "[\u1000-\u109f]")
        p = new().json; r = self.call("PUT", f"/api/projects/{p['id']}/data?offset=0", raw=b"x" * 11)
        self.assertEqual(r.status, 400)
        r = self.call("PUT", f"/api/projects/{p['id']}/data?offset=0", raw=b"not a video"[:10])
        self.assertEqual(r.status, 400); self.assertEqual(list((self.tmp / "raw").iterdir()), [])
        # A text list that would point the video reader to another file, dressed up as a video
        for text in (b"ffconcat version 1.0\nfile web_other.mp4\n", b"#EXTM3U\n#EXT-X-TARGETDURATION:9\n#EXTINF:9,\nfile:///etc/hosts\n"):
            p = new(size=len(text)).json; r = self.call("PUT", f"/api/projects/{p['id']}/data?offset=0", raw=text)
            self.assertEqual(r.status, 400); self.assertEqual(list((self.tmp / "raw").iterdir()), [])
        p = new(name="../../evil\x00.mp4").json; self.assertRegex(p["id"], r"^web_[0-9a-f]{12}$"); self.assertNotIn("/", p["name"])


class Editing(Site):
    def test_whole_way(self):
        self.login(); p = self.upload(); self.edit(p)
        self.assertEqual(self.wait(p, "review")["title"], ["", ""])
        d = self.call("GET", p + "/captions").json
        self.assertEqual([(c["text"], c["review"]) for c in d["captions"]], [("စာတန်း စမ်း", False), ("ဧအိုင်", True)])
        r = self.call("GET", p + "/sound/1", head={"Range": "bytes=0-1"})
        self.assertEqual((r.status, r.body), (206, b"RI")); self.assertGreater(len(self.call("GET", p + "/sound/1").body), 48000 * 2)
        rows = [{"i": 0, "text": "စာတန်း စမ်း", "review": False}, {"i": 1, "text": "*AI* က ကူညီတယ်", "review": False}]
        self.assertEqual(self.call("PUT", p + "/captions", {"title": ["ပထမ", "ဒုတိယ|"], "captions": rows}).status, 200)
        self.edit(p, "render", style="calm", format="square"); done = self.wait(p, "done", "failed")
        self.assertEqual(set(done["files"]), {"square", "srt", "picture"})
        f = self.tmp / "work" / p.split("/")[-1] / "plan.json"; plan = json.loads(f.read_text())
        self.assertEqual((plan["title"], plan["sfx"], plan["formats"], plan["focus"], plan["punch_zoom"]), ("ပထမ|ဒုတိယ", 0, ["square"], "all", True))
        self.assertEqual(plan["captions"][0]["text"], "စာ|တန်း စမ်း"); self.assertTrue(plan["captions"][0]["words"])     # untouched line keeps its times
        self.assertEqual((plan["captions"][1]["text"], plan["captions"][1]["first"]), ("*AI* က ကူညီတယ်", "ဧအိုင်"))
        self.edit(p, "render"); self.assertIn("vertical", self.wait(p, "done")["files"])                                     # another shape replaces the old one
        self.assertNotIn("square", self.call("GET", p).json["files"])
        r = self.call("GET", p + "/file/vertical?download", head={"Range": "bytes=5-9"})
        self.assertEqual((r.status, r.body), (206, self.video[5:10])); self.assertIn("my%20clip_edited.mp4", r.getheader("content-disposition").replace(" ", "%20"))

    def test_captions_that_are_not_valid(self):
        self.login(); p = self.upload(); self.edit(p); self.wait(p, "review")
        for bad in ([{"i": 9, "text": "a"}], [{"i": True, "text": "a"}], [{"i": 0, "text": 5}], [{"i": 0, "text": "a" * 501}], ["x"], "x"):
            self.assertEqual(self.call("PUT", p + "/captions", {"title": [], "captions": bad}).status, 400, bad)
        self.call("PUT", p + "/captions", {"title": [], "captions": [{"i": 1, "text": " ", "review": True}]})
        c = self.call("GET", p + "/captions").json["captions"][1]; self.assertEqual((c["text"], c["first"], c["review"]), ("", "ဧအိုင်", False))
        self.assertEqual(self.edit(p, "render", style="nice").status, 400); self.assertEqual(self.edit(p, "hack").status, 404)

    def test_problems_in_burmese(self):
        self.login(); p = self.upload(); (self.tmp / "mode").write_text("full"); self.edit(p)
        f = self.wait(p, "failed"); self.assertIn("နေရာ မလောက်", f["error"]); self.assertFalse(f["planned"])
        (self.tmp / "mode").write_text("nospeech"); self.edit(p)
        self.assertIn("စာတန်းမပါဘဲ", self.wait(p, "review")["notices"][0])
        self.edit(p, "render"); self.wait(p, "done")

    def test_stop_kills_everything_and_restart_recovers(self):
        self.login(); p = self.upload(); (self.tmp / "mode").write_text("slow")
        child = self.tmp / "child"
        def alive():
            try: return "Z" not in Path(f"/proc/{child.read_text()}/stat").read_text().split(")")[1][:3]
            except (FileNotFoundError, ProcessLookupError): return False
        def begin():
            child.unlink(missing_ok=True); self.edit(p)
            for _ in range(80):
                if child.exists() and child.read_text(): return
                time.sleep(.1)
        begin(); self.assertEqual(self.edit(p).status, 400)                       # not twice at once
        self.assertEqual(self.call("POST", p + "/cancel", {}).json["state"], "ready"); time.sleep(.5); self.assertFalse(alive())
        begin(); self.halt(); self.assertFalse(alive()); self.boot()
        self.assertIn(self.call("GET", p).json["state"], ("failed",)); (self.tmp / "mode").unlink(); self.edit(p); self.wait(p, "review")

    def test_stops_although_a_connection_hangs(self):
        self.login(); done, busy = self.upload("a.mp4"), self.upload("b.mp4"); self.edit(done, check=False); self.wait(done, "done")
        with open(self.tmp / "output" / (done.split("/")[-1] + "_vertical.mp4"), "ab") as f: f.truncate(80_000_000)
        (self.tmp / "mode").write_text("slow"); (self.tmp / "child").unlink(missing_ok=True); self.edit(busy); time.sleep(1.5)
        new = self.call("POST", "/api/projects", {"name": "c.mp4", "size": 9999, "modified": 1}).json["id"]
        def hang(line, more=""):
            s = socket.create_connection(("127.0.0.1", self.port)); self.addCleanup(s.close)
            s.sendall(f"{line} HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Editor: 1\r\nCookie: {self.cookie}\r\n{more}".encode()); return s
        hang(f"PUT /api/projects/{new}/data?offset=0", "Content-Length: 9999\r\n\r\nabc")
        hang(f"GET {done}/file/vertical", "\r\n").recv(99)                         # like a paused video: takes the start, then nothing
        pid = int((self.tmp / "child").read_text()); os.kill(pid, 0); time.sleep(.3)
        t = time.time(); self.halt(); self.assertLess(time.time() - t, 8)        # mac/site.sh waits 12 seconds, then uses force
        for _ in range(20):
            if not Path(f"/proc/{pid}").exists() or ") Z " in Path(f"/proc/{pid}/stat").read_text(): break
            time.sleep(.1)
        else:
            self.fail("the editing work went on")

    def test_delete_and_old_videos(self):
        self.login()
        mine = [self.tmp / "raw" / "IMG_1.mp4", self.tmp / "output" / "IMG_1_vertical.mp4", self.tmp / "work" / "IMG_1" / "plan.json"]
        mine[2].parent.mkdir()
        for f in mine: f.write_text("keep")
        a, b = self.upload("a.mp4"), self.upload("b.mp4")
        for p in (a, b): self.edit(p, check=False); self.wait(p, "done")
        self.assertEqual(self.call("DELETE", a).status, 200); self.assertEqual(self.call("GET", a).status, 404)
        self.halt(); f = self.tmp / "web_data" / "projects" / (b.split("/")[-1] + ".json")
        d = json.loads(f.read_text()); d["touched"] -= 8 * 86400; f.write_text(json.dumps(d)); self.boot()
        self.assertEqual(self.call("GET", "/api/projects").json["projects"], [])
        self.assertEqual([str(x) for x in self.tmp.rglob("web_*") if x.name != "web_data"], [])
        self.assertTrue(all(f.read_text() == "keep" for f in mine))


SCREEN = r"""
const {chromium} = require('playwright'), fs = require('fs'), assert = require('assert');
(async () => { const [url, video, key] = [process.argv[2], process.argv[3], fs.readFileSync(0, 'utf8')], b = await chromium.launch(), p = await b.newPage({viewport: {width: 390, height: 800}}), errors = [];
p.setDefaultTimeout(15000); p.on('pageerror', e => errors.push(e.stack)); p.on('dialog', d => d.accept());
p.on('console', m => /Content.Security/.test(m.text()) && errors.push(m.text()));
await p.goto(url); await p.fill('#pw', key); await p.click('button.go'); await p.setInputFiles('.drop input', video);
await p.click('text=အေးဆေး'); await p.click('button.go');
assert.equal(await p.locator('.cap').nth(1).locator('textarea').inputValue(), 'ဧအိုင်'); assert.equal(await p.locator('.cap.look').count(), 1);
await p.locator('.cap textarea').nth(1).fill('<img src=x onerror=alert(1)> *AI*'); await p.locator('.cap .tick input').check();
await p.locator('main input[type=text]').first().fill('ခေါင်းစဉ်'); await p.click('.foot button');
await p.waitForSelector('video'); assert(!(await p.innerText('main')).includes('[object'));
const [d] = await Promise.all([p.waitForEvent('download'), p.click('a.go')]); assert(fs.readFileSync(await d.path()).equals(fs.readFileSync(video)));
await p.click('text=စာတန်း၊ ခေါင်းစဉ် ပြင်မယ်'); assert.equal(await p.locator('.cap textarea').nth(1).inputValue(), '<img src=x onerror=alert(1)> *AI*'); assert.equal(await p.locator('.cap.look').count(), 0);
assert.equal(await p.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
await p.click('text=ဒီ video ကို ဖျက်မယ်'); await p.waitForSelector('.drop'); assert.equal(await p.locator('.list a').count(), 0);
assert.deepEqual(errors, []); await b.close(); })().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which("node") and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0,
                     "needs node with playwright")
class InTheBrowser(Site):
    def test_only_names_of_this_computer(self):
        def status(host):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            c.putrequest("GET", "/", skip_host=True)
            if host:
                c.putheader("Host", host)
            c.endheaders(); s = c.getresponse().status; c.close(); return s
        for host in ("127.0.0.1", f"127.0.0.1:{self.port}", f"localhost:{self.port}"):
            self.assertEqual(status(host), 200, host)
        for host in ("bad.example", f"bad.example:{self.port}", "127.0.0.1.bad.example", "localhost.bad.example:80", "192.168.1.5"):
            self.assertEqual(status(host), 403, host)

    def test_other_computers_cannot_connect(self):
        code = (HERE / "web/server.py").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'host="([^"]*)"', code), ["127.0.0.1"])

    def test_from_login_to_download(self):
        (self.tmp / "screen.js").write_text(SCREEN)
        r = subprocess.run(["node", "screen.js", f"http://127.0.0.1:{self.port}/", str(self.tmp / "small.mp4")], cwd=self.tmp,
                           input=self.password, capture_output=True, text=True, timeout=90)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
