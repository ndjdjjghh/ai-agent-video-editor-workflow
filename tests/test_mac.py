"""Checks of the Mac setup that work on any computer. They install nothing. The windows and the app itself need a real Mac."""
import hashlib, json, os, re, subprocess, sys, tempfile, time, unittest, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAC = ROOT / "mac"
SCRIPTS = [MAC / "Setup.command", MAC / "site.sh", MAC / "env.sh"]


class Files(unittest.TestCase):
    def test_scripts_are_programs_that_can_be_read(self):
        for f in SCRIPTS:
            self.assertEqual(subprocess.run(["bash", "-n", str(f)]).returncode, 0, f)
        for f in SCRIPTS[:2]:
            self.assertTrue(os.access(f, os.X_OK), f)

    def test_protections_of_the_mac_stay_on(self):
        for f in [*SCRIPTS, MAC / "app.applescript", MAC / "Guide.html", MAC / "models.py"]:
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
        for f in SCRIPTS[:2]:
            code = re.sub(r"\\\n\s*", "", f.read_text(encoding="utf-8"))
            found = re.findall(r'\brm -\w+ ((?:"[^"]*"\S*[ \t]*)+)', code)
            self.assertEqual(len(found), len(re.findall(r"\brm ", code)), "every name must be in quotes")
            for target in " ".join(found).replace("'", "").split():
                self.assertRegex(target, r"""^("\$\{BASE:\?\}"?/(tools|browsers|app-new)[\w./?-]*"?|"\$(BASE/\.setup-pid|STAMP|3\.part|RUN/pid)");?$""", f.name)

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
