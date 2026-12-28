"""Checks of the Mac setup that work on any computer. They install nothing. The windows and the app itself need a real Mac."""
import hashlib, importlib.util, io, json, os, re, subprocess, sys, tarfile, tempfile, time, unittest, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAC = ROOT / "mac"
CHECK = MAC / "Check-My-Mac.command"
SCRIPTS = [MAC / "Setup.command", CHECK, MAC / "site.sh", MAC / "env.sh"]


class Files(unittest.TestCase):
    def test_scripts_are_programs_that_can_be_read(self):
        for f in SCRIPTS:
            self.assertEqual(subprocess.run(["bash", "-n", str(f)]).returncode, 0, f)
        for f in SCRIPTS[:3]:
            self.assertTrue(os.access(f, os.X_OK), f)

    def test_protections_of_the_mac_stay_on(self):
        for f in [*SCRIPTS, MAC / "app.applescript", MAC / "Guide.html", MAC / "RECOVERY.html", MAC / "models.py"]:
            code = re.sub(r"(?m)^\s*#.*$", "", f.read_text(encoding="utf-8"))
            self.assertNotRegex(code, r"spctl|xattr|csrutil|master-disable|administrator privileges|\bsudo -|curl[^\n]*\|\s*(ba)?sh", f.name)

    def test_names_before_burmese_letters_have_braces(self):
        # bash 3.2 of macOS takes such letters for a part of the name
        for f in SCRIPTS:
            self.assertNotRegex(f.read_text(encoding="utf-8"), r"\$[A-Za-z_]+[^\x00-\x7f]", f.name)

    def test_every_download_has_a_fingerprint(self):
        for chip in ("arm64", "x86_64"):
            d = MAC / chip
            self.assertRegex((d / "installer.txt").read_text(), r"^https://conda\.anaconda\.org/\S+ [0-9a-f]{64}\n$")
            first, *tools = (d / "tools.lock").read_text().split()
            self.assertEqual(first, "@EXPLICIT"); self.assertGreater(len(tools), 50)
            for t in tools:
                self.assertRegex(t, r"^https://conda\.anaconda\.org/conda-forge/(osx-64|osx-arm64|noarch)/[^#]+#sha256:[0-9a-f]{64}$")
            for f in d.glob("*.lock"):
                for p in re.split(r"(?m)^(?=[a-z])", f.read_text())[1:] if f.name != "tools.lock" else ():
                    self.assertRegex(p, r"^[\w-]+==\S+ \\\n\s+--hash=sha256:[0-9a-f]{64}")
            # The browser version must be the one that this Playwright version looks for (its browsers.json)
            self.assertRegex((d / "browser.txt").read_text(), r"^https://storage\.googleapis\.com/chrome-for-testing-public/153\.0\.8010\.12/"
                             + {"arm64": "mac-arm64", "x86_64": "mac-x64"}[chip] + r"/\S+\.zip [0-9a-f]{64} chromium_headless_shell-1243\n$")
        packs = json.loads((MAC / "package-lock.json").read_text())["packages"]
        self.assertTrue(all(p.get("integrity", "").startswith("sha512-") for n, p in packs.items() if n))
        self.assertEqual(packs["node_modules/playwright"]["version"], "1.63.0", "a new version needs a new browser.txt")
        self.assertNotIn("playwright/cli.js", (MAC / "Setup.command").read_text(encoding="utf-8"), "its downloads have no fingerprint")

    def test_only_folders_of_this_project_are_deleted(self):
        for f in SCRIPTS[:3]:
            code = re.sub(r"\\\n\s*", "", f.read_text(encoding="utf-8"))
            found = re.findall(r'\brm -\w+ ((?:"[^"]*"\S*[ \t]*)+)', code)
            self.assertEqual(len(found), len(re.findall(r"\brm ", code)), "every name must be in quotes")
            for target in " ".join(found).replace("'", "").split():
                self.assertRegex(target, r"""^("\$\{BASE:\?\}"?/(tools/(env|node\.new|pack-\w+|installer\.tar\.bz2|browser\.zip)|browsers\.new|app\.new|app-new\.\?{6})"?|"\$(BASE/\.setup-pid|STAMP|HALF|3\.part|RUN/pid)");?$""", f.name)

    def test_the_check_only_looks(self):
        code = re.sub(r"(?m)^\s*#.*$", "", CHECK.read_text(encoding="utf-8"))
        self.assertNotRegex(code, r"\b(rm|mv|cp|mkdir|touch|ln|chmod|chown|tee|open|installer|brew|defaults|launchctl|python3?|killall|kill)\s+[\"$~/-]")
        self.assertEqual(set(re.findall(r">+\s*([^\s;)&]+)", re.sub(r'"[^"]*"', '""', code))), {"/dev/null"}, "it writes to no file")
        self.assertNotIn("<<", code, "bash 3.2 keeps such text in a temporary file")
        for line in re.findall(r".*\bcurl .*https.*", code):
            self.assertIn("curl -q -sI ", line, "headers only")

    def test_no_usage_reports(self):
        env = {k: v for k, v in os.environ.items() if k != "ORT_DISABLE_TELEMETRY"}
        r = subprocess.run([sys.executable, "-c", "import support, os; print(os.environ['ORT_DISABLE_TELEMETRY'])"], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(r.stdout, "1\n", r.stderr)
        self.assertIn("ORT_DISABLE_TELEMETRY=1", (MAC / "env.sh").read_text())

    def test_broken_downloads(self):
        """The fetch function of Setup.command with a stand-in for curl: only the exact known file is ever accepted."""
        code = re.search(r"(?ms)^same\(\).*?^\}\n", (MAC / "Setup.command").read_text(encoding="utf-8"))[0]
        good = b"the real program" * 1000; sha = hashlib.sha256(good).hexdigest()
        # start of the .part file, what the stand-in does, accepted?, .part kept for the next time?
        for part, curl, ok, kept in ((None, "whole", True, False), (good[:500], "whole", True, False), (good, "fail", True, False),
                                     (good[:500], "drop", False, True), (b"x" * 99999, "whole", True, False), (None, "wrong", False, False)):
            with self.subTest(curl=curl, part=part and len(part)), tempfile.TemporaryDirectory() as t:
                f = Path(t) / "f"; Path(t, "good").write_bytes(good)
                if part is not None:
                    Path(t, "f.part").write_bytes(part)
                fake = '''curl() { for a; do case "$a" in -C) C=1;; esac; done
                  if [ $CURL = fail ]; then return 7; elif [ $CURL = drop ]; then return 18; elif [ $CURL = wrong ]; then echo bad >f.part; return 0; fi
                  n=0; [ "$C" != 1 ] || n=$(cat f.part 2>/dev/null | wc -c); C=; [ $n -le 16000 ] || return 22; tail -c +$((n + 1)) good >>f.part; }\n'''
                r = subprocess.run(["bash", "-c", f'LOG=log\n{fake}{code}fetch https://example.invalid/f {sha} f'], cwd=t, env={**os.environ, "CURL": curl})
                self.assertEqual(r.returncode == 0, ok); self.assertEqual(f.exists(), ok); self.assertEqual(Path(t, "f.part").exists(), kept)
                if ok:
                    self.assertEqual(f.read_bytes(), good)

    def test_the_lists_have_everything_the_editor_asks_for(self):
        need = re.findall(r"(?m)^([\w-]+)(.*)", (ROOT / "requirements.txt").read_text() + "\n" + (ROOT / "requirements-web.txt").read_text())
        for chip in ("arm64", "x86_64"):
            have = "".join((MAC / chip / f).read_text() for f in ("python.lock", "whisper.lock") if (MAC / chip / f).exists())
            for name, rest in need:
                if chip == "arm64" or "arm64" not in rest:
                    self.assertRegex(have, rf"(?m)^{name}==", f"{name} for {chip}")


FAKES = {
    "uname": 'case "$1" in -s) echo ${OS:-Darwin};; *) echo arm64;; esac', "id": "echo ${ID:-501}", "sw_vers": "echo ${MACOS:-26.7.3}",
    "sysctl": 'case "$2" in hw.memsize) echo 17179869184;; hw.optional.arm64) echo ${ARM:-1};; *) echo "Apple M1";; esac',
    "df": 'printf "x\\nx x x ${FREE:-73000000} x\\n"', "pmset": "echo \"Now drawing from 'AC Power'\"", "caffeinate": ":", "open": 'echo "$*" >>"$FAKE/opened"',
    "osacompile": 'mkdir "$3" && cp "$4" "$3/text"', "osadecompile": 'cat "$1/text"',
    # plays the user: Install, a password twice
    "osascript": 'for a; do last2=$last; last=$a; done; case "$*" in *"Cancel|Install"*) echo ${ANSWER:-Install};; *"Cancel|New password"*) echo "New password";;'
                 ' *"New password|Keep"*) echo Keep;; *"|"*) ;; *) echo "$*" | grep -q OK || echo "zebra-Quartz-4417";; esac; echo "$*" >>"$FAKE/windows"',
    "curl": 'echo "$*" >>"$FAKE/curl"; [ -z "$OFFLINE" ] || exit 6; case "$2" in -sI) echo 200; exit;; esac; [ "$FAIL" != curl ] || exit 18\n'
            'while [ $# -gt 0 ]; do [ "$1" != -o ] || out=$2; url=$1; shift; done; cp "$FAKE/files/${url##*/}" "$out"',
}
MAMBA = r"""#!/bin/sh
[ "$FAIL" != env ] || { while [ "$1" != -p ]; do shift; done; mkdir -p "$2/bin"; exit 1; }
while [ "$1" != -p ]; do shift; done; mkdir -p "$2/bin"; cp "$FAKE"/tools/* "$2/bin/"
"""
TOOLS = {
    "python": 'echo "python $*" >>"$FAKE/python"\ncase "$*" in *pip*) [ "$FAIL" != pip ];; -c*) echo "$FAKE/tools/node";; */mac/models.py) [ "$FAIL" != models ];;'
              ' *doctor) [ "$FAIL" != doctor ];; *"password -") read -r p; echo "$p" | wc -c >"$EDITOR_DATA/password.json";; esac',
    "node": ":", "npm": '[ "$FAIL" != npm ] && mkdir -p node_modules/playwright && echo {} >node_modules/playwright/package.json',
}


class Setup(unittest.TestCase):
    """The whole Setup and the check, with stand-ins for the Mac's own commands and for every download. Nothing real is installed."""
    @classmethod
    def setUpClass(cls):
        cls.t = tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.t.cleanup); t = Path(cls.t.name)
        spec = importlib.util.spec_from_file_location("build_zip", MAC / "build_zip.py"); b = importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
        out, sys.stdout = sys.stdout, io.StringIO()
        try:
            b.main(t / "p.zip")
        finally:
            sys.stdout = out
        subprocess.run(["unzip", "-q", str(t / "p.zip"), "-d", str(t / "un packed 2")], check=True)      # a space, like Safari's "folder 2"
        cls.pack = t / "un packed 2" / b.TOP; cls.fake = t / "fake"
        (cls.fake / "files").mkdir(parents=True); (cls.fake / "tools").mkdir(); (cls.fake / "bin").mkdir()
        for d, files in (("bin", FAKES), ("tools", TOOLS)):
            for n, x in files.items():
                (cls.fake / d / n).write_text(f"#!/bin/sh\n{x}\n"); (cls.fake / d / n).chmod(0o755)
        import zipfile
        with tarfile.open(cls.fake / "files/mamba.tar.bz2", "w:bz2") as z:
            i = tarfile.TarInfo("bin/micromamba"); i.size = len(MAMBA); i.mode = 0o755; z.addfile(i, io.BytesIO(MAMBA.encode()))
        with zipfile.ZipFile(cls.fake / "files/shell.zip", "w") as z:
            z.writestr("shell", "x")
        sha = lambda f: hashlib.sha256((cls.fake / "files" / f).read_bytes()).hexdigest()
        lock = cls.pack / "editor/mac/arm64"
        (lock / "installer.txt").write_text(f"https://example.invalid/mamba.tar.bz2 {sha('mamba.tar.bz2')}\n")
        (lock / "browser.txt").write_text(f"https://example.invalid/shell.zip {sha('shell.zip')} chromium-1\n")
        for f in (cls.pack / "Check-My-Mac.command", cls.pack / "editor/mac/env.sh"):
            f.write_text(f.read_text(encoding="utf-8").replace("/usr/bin:/bin", f"{cls.fake}/bin:/usr/bin:/bin", 1), encoding="utf-8")
        cls.sums()

    @classmethod
    def sums(cls):
        names = [x[66:] for x in (cls.pack / "SHA256SUMS").read_text().splitlines()]
        (cls.pack / "SHA256SUMS").write_text("".join(f"{hashlib.sha256((cls.pack / n).read_bytes()).hexdigest()}  {n}\n" for n in names))

    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.home = Path(t.name) / "home"; self.home.mkdir()
        self.base = self.home / "VideoEditorWebsite"; self.app = self.home / "Applications/My Video Editor.app"
        for n in ("windows", "opened", "curl", "python"):
            (self.fake / n).write_text("")

    def run_it(self, name="Setup.command", *args, **env):
        return subprocess.run([os.environ.get("TEST_BASH", "/bin/bash"), str(self.pack / name), *args], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL,
                              env={"HOME": str(self.home), "FAKE": str(self.fake), "PATH": f"{self.fake}/bin:/usr/bin:/bin", **env})

    def look(self, folder=None):
        folder = folder or self.home
        return {str(p.relative_to(folder)): (p.lstat().st_mode, p.lstat().st_mtime_ns, p.read_bytes() if p.is_file() else b"") for p in folder.rglob("*")}

    def check(self, **env):
        before, pack = self.look(), self.look(self.pack)
        r = self.run_it("Check-My-Mac.command", **env)
        self.assertEqual(self.look(), before, "the check changed something"); self.assertEqual(self.look(self.pack), pack)
        return r

    def install(self, **env):
        return self.run_it(**env)

    def test_check_on_a_good_mac(self):
        r = self.check(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn("RESULT: PASS", r.stdout); self.assertEqual(r.stderr, "")
        self.assertIn("NOT VERIFIED", r.stdout); self.assertTrue(all(x.startswith("-q -sI ") for x in (self.fake / "curl").read_text().splitlines()))
        self.assertIn("PASS", (self.fake / "windows").read_text())

    def test_check_finds_problems(self):
        for env, level, text in (({"MACOS": "13.6"}, "FAIL", "14 or newer"), ({"FREE": "5000000"}, "FAIL", "8 GB is needed"), ({"FREE": "9000000"}, "WARNING", "little for videos"),
                                 ({"ARM": "0"}, "WARNING", "Intel"), ({"OFFLINE": "1"}, "FAIL", "No answer from: example.invalid"), ({"ID": "0"}, "FAIL", "sudo"), ({"OS": "Linux"}, "FAIL", "for a Mac")):
            with self.subTest(env):
                r = self.check(**env); self.assertRegex(r.stdout, f"(?m)^  {level} .*{text}"); self.assertEqual(r.returncode, level == "FAIL")
        f = self.pack / "editor/editor.py"; old = f.read_bytes(); self.addCleanup(f.write_bytes, old); f.write_bytes(old + b"#")
        r = self.check(); self.assertRegex(r.stdout, "FAIL .*damaged"); self.assertEqual(r.returncode, 1)
        self.assertNotEqual(self.install().returncode, 0); self.assertFalse(self.base.exists(), "a changed package must not be installed")

    def test_check_finds_files_that_were_not_packed(self):
        """Setup copies the whole editor folder, and Python would run an added json.py."""
        f = self.pack / "editor/support.py"; old = f.read_bytes(); away = self.home.parent / "away.py"; away.write_bytes(old)
        def added(): (self.pack / "editor/json.py").write_text("")
        def hidden(): (self.pack / "editor/web/.x").write_text("")
        def link(): f.unlink(); f.symlink_to(away)
        def folder(): (self.pack / "editor/lib").symlink_to(self.home.parent)
        def back():
            for x in ("json.py", "web/.x", "lib"): (self.pack / "editor" / x).unlink(missing_ok=True)
            f.unlink(); f.write_bytes(old)
        self.addCleanup(back)
        for make in (added, hidden, link, folder):
            with self.subTest(make.__name__):
                make(); r = self.check(); self.assertRegex(r.stdout, "(?m)^  FAIL .*was not packed"); self.assertEqual(r.returncode, 1)
                self.assertNotEqual(self.install().returncode, 0); self.assertFalse(self.base.exists()); back()
        self.addCleanup((self.pack / "editor/.DS_Store").unlink); (self.pack / "editor/.DS_Store").write_text("Finder makes this")
        self.assertEqual(self.check().returncode, 0)

    def test_links_inside_an_unfinished_setup_are_not_followed(self):
        for name in ("tools/installer.tar.bz2", "tools/env", "tools/.done", "logs/x.log", "data/password.json", "app.new"):
            with self.subTest(name):
                self.setUp(); self.install(FAIL="curl"); mine = self.home / "mine"; mine.mkdir(); (mine / "a.mp4").write_text("mine")
                (self.base / name).unlink(missing_ok=True); (self.base / name).symlink_to(mine); before = self.look()
                r = self.install(); self.assertEqual(r.returncode, 1); self.assertIn("is a link", r.stdout); self.assertEqual(self.look(), before)

    def test_personal_settings_cannot_move_the_installation(self):
        out = str(self.home / "elsewhere")
        bad = ("PIP_TARGET", "PIP_PREFIX", "PIP_LOG", "pip_index_url", "npm_config_prefix", "NPM_CONFIG_CACHE", "CONDA_PKGS_DIRS", "MAMBA_ROOT_PREFIX", "PYTHONPATH",
               "PYTHONPYCACHEPREFIX", "NODE_OPTIONS", "PLAYWRIGHT_DOWNLOAD_HOST", "BASH_ENV")
        keep = {"PIP_CERT": "/c.pem", "NODE_EXTRA_CA_CERTS": "/c.pem", "HTTPS_PROXY": "http://proxy:1"}
        r = subprocess.run([os.environ.get("TEST_BASH", "/bin/bash"), "-c", f'. "{MAC}/env.sh"; env'], capture_output=True, text=True,
                           env={"HOME": str(self.home), "PATH": "/usr/bin:/bin", **dict.fromkeys(bad, out), **keep})
        got = dict(x.split("=", 1) for x in r.stdout.splitlines() if "=" in x)
        self.assertEqual({k for k, v in got.items() if v == out}, set()); self.assertEqual({k: got.get(k) for k in keep}, keep); self.assertEqual(got["PYTHONNOUSERSITE"], "1")
        code = (MAC / "Setup.command").read_text(encoding="utf-8")
        for tool in ("micromamba\" create", "python -m pip install", "npm ci"):
            self.assertRegex(code, rf'(?m)^.*HOME="\$T/pack-home".*{re.escape(tool)}', "an empty home: no .netrc, .npmrc, .condarc")
        for f in (ROOT / "support.py", *SCRIPTS):
            for line in re.findall(r"(?m)^(?!\s*#).*\bcurl\W+-.*", f.read_text(encoding="utf-8")):
                self.assertRegex(line, r'curl\W+-q\b', f"{f.name}: ~/.curlrc must not matter")

    def test_things_of_the_user_are_never_touched(self):
        def folder(): self.base.mkdir(); (self.base / "my.mp4").write_text("mine")
        def older(): folder(); (self.base / ".made-by-video-editor-setup").write_text("")          # made by v2
        def link(): (self.home / "other").mkdir(); self.base.symlink_to(self.home / "other")
        def inner(): self.base.mkdir(); (self.base / ".made-by-video-editor-setup").write_text("v5\n"); (self.home / "o").mkdir(); (self.base / "tools").symlink_to(self.home / "o")
        def app(): self.app.mkdir(parents=True); (self.app / "text").write_text("another program")
        def applink(): self.app.parent.mkdir(); self.app.symlink_to(self.home)
        for make in (folder, older, link, inner, app, applink):
            with self.subTest(make.__name__):
                self.setUp(); make(); before = self.look()
                if make is not inner:
                    r = self.check(); self.assertEqual(r.returncode, 1, r.stdout)
                r = self.install(); self.assertEqual(r.returncode, 1, r.stdout); self.assertEqual(self.look(), before)

    def test_cancel_changes_nothing(self):
        r = self.install(ANSWER="Cancel"); self.assertEqual(r.returncode, 0); self.assertEqual(self.look(), {})

    def test_whole_setup_then_opened_again(self):
        r = self.install(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn("Finished", r.stdout)
        self.assertTrue((self.base / ".finished").exists()); self.assertTrue(self.app.is_dir()); self.assertEqual(self.base.stat().st_mode & 0o777, 0o700)
        self.assertEqual({p.name for p in self.home.iterdir()}, {"VideoEditorWebsite", "Applications"})
        self.assertEqual([p.name for p in self.base.rglob("*") if re.search(r"\.new|pack-|app-new|\.part$|env-unfinished|setup-pid", p.name)], [], "nothing half-made stays")
        self.assertNotIn("zebra-Quartz", "".join(p.read_text(errors="replace") for p in self.base.rglob("*") if p.is_file() and "tests" not in p.parts))
        mine = self.base / "app/output/web_1_vertical.mp4"; mine.write_text("a finished video"); before = self.look()
        self.assertIn("already installed", self.check().stdout)
        r = self.install(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn("new password is saved", r.stdout)
        changed = {k for k, v in self.look().items() if before.get(k) != v}
        self.assertEqual({k for k in changed if not re.search(r"/(logs|data)(/|$)|/run$|Website$|/\.made-by-[\w-]+$", k)}, set(), "only the password and the logs")

    def test_goes_on_after_every_kind_of_failure(self):
        for bad in ("curl", "env", "pip", "npm", "models", "doctor"):
            with self.subTest(bad):
                self.setUp(); r = self.install(FAIL=bad); self.assertEqual(r.returncode, 1); self.assertIn("RECOVERY", r.stdout)
                self.assertFalse(self.app.exists()); self.assertFalse((self.base / ".finished").exists())
                (self.base / "models/keep").write_text("x"); (self.base / "mine.txt").write_text("x")
                self.assertIn("not finished", self.check().stdout)
                r = self.install(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertTrue(self.app.is_dir())
                self.assertTrue((self.base / "models/keep").exists() and (self.base / "mine.txt").exists())
                self.assertTrue(list((self.base / "logs").glob("setup-*.log")))

    def test_waits_for_a_download_that_outlived_its_setup(self):
        for left in ("{base}/tools/bin/micromamba", "{base}/app/mac/models.py"):
            with self.subTest(left):
                self.setUp(); self.install(FAIL="env"); (self.base / "tools/env/live").write_text("x")
                p = subprocess.Popen(["sh", "-c", "sleep 60; :", left.format(base=self.base)], start_new_session=True)
                try:
                    r = self.install(); self.assertEqual(r.returncode, 1); self.assertIn("still running", r.stdout)
                    self.assertTrue((self.base / "tools/env/live").exists(), "deleted under a running program"); self.assertFalse((self.base / ".finished").exists())
                finally:
                    os.killpg(p.pid, 9); p.wait()
                r = self.install(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertFalse((self.base / "tools/env/live").exists())

    def test_unknown_program_folder_is_not_deleted(self):
        self.install(FAIL="curl"); (self.base / "tools/.env-unfinished").unlink(); (self.base / "tools/env").mkdir(); (self.base / "tools/env/x").write_text("x")
        r = self.install(); self.assertEqual(r.returncode, 1); self.assertTrue((self.base / "tools/env/x").exists())


class Site(unittest.TestCase):
    """Start, open again, stop: with a made-up home folder."""
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.home = Path(t.name); self.base = b = self.home / "VideoEditorWebsite"
        for d in ("bin", "tools/env/bin", "app/web"):
            (b / d).mkdir(parents=True)
        for d in ("mac", "support.py", "editor.py"):
            (b / "app" / d).symlink_to(ROOT / d)
        for f in ("server.py", "jobs.py", "static"):
            (b / "app/web" / f).symlink_to(ROOT / "web" / f)
        for name, text in (("open", 'echo "$1" >>"$HOME/opened"'), ("python", f'exec "{sys.executable}" "$@"')):
            (b / "bin" / name).write_text(f"#!/bin/bash\n{text}\n"); (b / "bin" / name).chmod(0o755)
        self.addCleanup(self.site, "stop")

    def site(self, what):
        return subprocess.run(["bash", str(self.base / "app/mac/site.sh"), what], env={"HOME": str(self.home), "PATH": os.environ["PATH"]},
                              capture_output=True, text=True, timeout=90)

    def test_without_a_password_it_does_not_start(self):
        r = self.site("start")
        self.assertEqual(r.returncode, 1); self.assertIn("Setup", r.stderr); self.assertFalse((self.base / "run/pid").exists())

    def test_start_open_again_and_stop(self):
        env = {**os.environ, "EDITOR_DATA": str(self.base / "data")}
        pw = [sys.executable, str(ROOT / "web/server.py"), "password", "-"]
        self.assertNotEqual(subprocess.run(pw, input="short\n", env=env, capture_output=True, text=True).returncode, 0)
        r = subprocess.run(pw, input="a made-up pass မြန်မာ\n", env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertNotIn("made-up", r.stdout + (self.base / "data/password.json").read_text())
        self.base.joinpath("run").mkdir(); (self.base / "run/pid").write_text(str(os.getpid()))      # an old number, now another program
        r = self.site("start"); self.assertEqual(r.returncode, 0, r.stderr)
        pid, port = [(self.base / "run" / f).read_text().strip() for f in ("pid", "port")]
        self.assertNotEqual(pid, str(os.getpid()))
        self.assertEqual(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/", timeout=5).status, 200)
        self.assertEqual(self.site("busy").stdout, "")
        self.assertEqual(self.site("start").returncode, 0)
        self.assertEqual((self.base / "run/pid").read_text().strip(), pid, "a second click must not start a second website")
        self.assertEqual((self.home / "opened").read_text().split(), [f"http://127.0.0.1:{port}/"] * 2)
        self.assertEqual(self.site("stop").returncode, 0); time.sleep(.2)
        with self.assertRaises(OSError):
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/", timeout=5)


if __name__ == "__main__":
    unittest.main()
