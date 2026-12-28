"""Automatic tests. Run all:  python3 -m unittest discover tests
One group:                 python3 -m unittest tests.test_editor.Errors

Everything happens in a temporary copy, so real videos, plans and results are never touched.
"""
import functools, http.server, json, os, re, shutil, stat, subprocess, sys, tempfile, threading, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
CODE = ["editor.py", "support.py", "doctor.py", "burmese.py", "motion.py", "effects.py", "overlay.js", "setup.sh", "requirements.txt"]
sys.path.insert(0, str(HERE))
sys.argv = ["test"]


def ffmpeg(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)


class Copy(unittest.TestCase):
    """A temporary copy of the program with a 3-second test video."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="editor-test-"))
        for f in CODE:
            shutil.copy2(HERE / f, cls.tmp / f)
        for d in ("fonts", "data"):
            shutil.copytree(HERE / d, cls.tmp / d)
        for d in ("node_modules", ".venv"):
            if (HERE / d).exists():
                (cls.tmp / d).symlink_to(HERE / d)
        for d in ("raw", "work", "output", "music"):
            (cls.tmp / d).mkdir()
        cls.video = cls.tmp / "raw" / "test.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=360x640:r=24:d=3", "-f", "lavfi", "-i", "sine=f=300:d=3",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", cls.video)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def cli(self, *a, env=None, code=None):
        p = subprocess.run([sys.executable, "editor.py", *map(str, a)], cwd=self.tmp, capture_output=True, text=True,
                           env={**os.environ, **(env or {})}, timeout=280)
        p.all = p.stdout + p.stderr
        self.assertNotIn("Traceback", p.all)
        if code is not None:
            self.assertEqual(p.returncode, code, p.all)
        return p

    def plan(self, name="demo", **change):
        w = self.tmp / "work" / name; w.mkdir(exist_ok=True)
        plan = {"source": str(self.video), "info": {"width": 360, "height": 640, "fps": 24, "duration": 3.0, "has_audio": True, "hdr": False},
                "formats": ["vertical"], "keep": [[0, 1], [1.5, 3]], "style": "motion", "title": "", "title_seconds": 3,
                "captions": [{"start": .1, "end": .9, "text": "စာတန်း *စမ်းသပ်*|တာ", "words": []},
                             {"start": 1.6, "end": 2.9, "text": "Hello *world*", "words": []}],
                "caption_style": {"size": 1.0, "color": "FFFFFF", "accent": "FFD400", "bottom": None},
                "zoom": 1.0, "focus": [], "punch_zoom": False, "crop_to_face": False, "faces": [], "gamma": 1.0,
                "denoise": True, "music": None, "music_volume": .18, "thumbnail_at": None, **change}
        (w / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        ffmpeg("-i", self.video, "-vn", "-ac", 1, "-ar", 48000, w / "audio.wav")
        return w

    def fake(self, name, script):
        """A folder with a fake program, to put first on PATH."""
        d = self.tmp / f"fake-{name}-{abs(hash(script))}"; d.mkdir(exist_ok=True)
        f = d / name; f.write_text("#!/bin/bash\n" + script); f.chmod(f.stat().st_mode | stat.S_IXUSR)
        return {"PATH": f"{d}:{os.environ['PATH']}"}


class Errors(Copy):
    """Every problem must give a plain explanation, a next step, and exit code 1."""
    def bad(self, *a, says, env=None):
        p = self.cli(*a, env=env, code=1)
        self.assertIn("PROBLEM", p.stderr); self.assertIn("WHAT TO DO", p.stderr); self.assertRegex(p.all, says)
        log = re.search(r"TECHNICAL LOG: (.+)", p.stderr)
        self.assertTrue(log and Path(log[1]).stat().st_size)
        return p

    def test_missing_video(self):
        self.assertIn("test.mp4", self.bad("analyze", "raw/nothing.mp4", says="no video at").all)

    def test_empty_video(self):
        (self.tmp / "raw/empty.mp4").touch(); self.bad("analyze", "raw/empty.mp4", says="empty")

    def test_not_a_video(self):
        (self.tmp / "raw/text.mp4").write_text("this is not a video" * 500)
        self.bad("analyze", "raw/text.mp4", says="damaged|not a video")

    def test_cut_off_copy(self):
        (self.tmp / "raw/cut.mp4").write_bytes(self.video.read_bytes()[:self.video.stat().st_size // 2])
        self.bad("analyze", "raw/cut.mp4", says="incomplete")

    def test_sound_only(self):
        ffmpeg("-i", self.video, "-vn", self.tmp / "raw/sound.m4a"); self.bad("analyze", "raw/sound.m4a", says="(?i)no picture|sound only|no video")

    def test_photo(self):
        ffmpeg("-i", self.video, "-frames:v", 1, self.tmp / "raw/photo.png"); self.bad("analyze", "raw/photo.png", says="(?i)photo|picture|still")

    def test_no_such_work_folder(self):
        self.bad("render", "work/none", says="plan")

    def test_broken_plan(self):
        w = self.plan("broken"); (w / "plan.json").write_text('{"source": "x", ')
        self.bad("render", w, says="plan.json")

    def test_impossible_cut(self):
        self.bad("render", self.plan("cut", keep=[[2, 1]]), says="keep")

    def test_lost_source(self):
        self.bad("render", self.plan("lost", source="/nowhere/gone.mp4"), says="gone.mp4")

    def test_ffmpeg_missing(self):
        d = self.tmp / "few"; d.mkdir(exist_ok=True)
        for t in ("node", "bash", "env"):
            if not (d / t).exists(): (d / t).symlink_to(shutil.which(t))
        self.bad("analyze", "raw/test.mp4", env={"PATH": str(d)}, says="ffprobe|ffmpeg")

    def test_failed_render_keeps_old_result(self):
        w = self.plan("keepold"); old = self.tmp / "output/keepold_vertical.mp4"; old.write_bytes(b"old result")
        env = self.fake("ffmpeg", f'for a in "$@"; do case "$a" in *new_*) echo "No space left on device" >&2; exit 1;; esac; done\nexec {shutil.which("ffmpeg")} "$@"\n')
        self.bad("render", w, env=env, says="disk is full")
        self.assertEqual(old.read_bytes(), b"old result")
        self.assertTrue((w / "plan.json").exists() and (w / "audio.wav").exists())

    def test_drawing_failure(self):
        self.bad("render", self.plan("draw"), env=self.fake("node", "echo broken >&2; exit 1\n"), says="(?i)caption|draw")


class Health(Copy):
    def test_doctor(self):
        p = self.cli("doctor", env={"MY_API_KEY": "sk-verysecretvalue123456", "HTTPS_PROXY": os.environ.get("HTTPS_PROXY", "")})
        self.assertNotIn("verysecret", p.all)
        self.assertRegex(p.stdout, r"(?m)^(NOT )?READY")
        self.assertEqual(p.returncode, 1 if "NOT READY" in p.stdout else 0)

    def test_doctor_without_ffmpeg_and_node(self):
        d = self.tmp / "nothing"; d.mkdir(exist_ok=True)
        p = self.cli("doctor", env={"PATH": str(d)}, code=1)
        self.assertRegex(p.stdout, "✗ Missing +.*(?i:ffmpeg)"); self.assertRegex(p.stdout, "✗ Missing +.*Node")
        self.assertIn("NOT READY", p.stdout); self.assertIn("How to fix", p.stdout)

    def test_doctor_without_packages(self):
        env = {**os.environ, "PYTHONNOUSERSITE": "1"}
        p = subprocess.run([sys.executable, "-S", "editor.py", "doctor"], cwd=self.tmp, capture_output=True, text=True, env=env)
        self.assertNotIn("Traceback", p.stdout + p.stderr)

    def test_secrets_are_hidden(self):
        from support import redact
        for s in ("API_KEY=abcdef123456", "https://me:pass1234@host/x", "token: hf_abcdefghijklmnop", "sk-abcdefghijklmnop"):
            self.assertRegex(redact(s), "hidden"); self.assertNotRegex(redact(s), "abcdef|pass1234")


class Downloads(unittest.TestCase):
    """Uses a small local server that misbehaves like a bad connection."""
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp()); self.data = os.urandom(300000); self.hits = 0; me = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(h):
                me.hits += 1
                if h.path == "/moved":
                    h.send_response(302); h.send_header("Location", "https" + me.url[4:]); h.end_headers(); return
                a = int(re.search(r"\d+", h.headers.get("Range", "0"))[0])
                h.send_response(206 if a else 200)
                h.send_header("Content-Length", str(len(me.data) - a)); h.send_header("Content-Range", f"bytes {a}-{len(me.data) - 1}/{len(me.data)}")
                h.end_headers(); h.wfile.write(me.data[a:a + 100000 if me.hits < 3 else None])
                h.close_connection = True

            def log_message(*a): pass
        self.srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}/f"
        os.environ["no_proxy"] = "127.0.0.1"
        import support, time
        self.sleep, support.time.sleep = time.sleep, lambda s: None

    def tearDown(self):
        import support
        support.time.sleep = self.sleep; self.srv.shutdown(); self.srv.server_close(); shutil.rmtree(self.dir)

    def test_continues_after_dropped_connection(self):
        import hashlib, support
        f = support.download(self.url, self.dir / "f", hashlib.sha256(self.data).hexdigest(), len(self.data), "test file")
        self.assertEqual(f.read_bytes(), self.data); self.assertEqual(self.hits, 3)

    def test_a_redirect_cannot_change_https_to_something_else(self):
        """Checked from http to https, because this server has no certificate; the rule is the same: only the scheme of the address itself."""
        import support
        with self.assertRaises(support.EditorError) as e:
            support.download(self.url[:-1] + "moved", self.dir / "f", "0" * 64, len(self.data), "test file", tries=1)
        self.assertIn("not supported or disabled", e.exception.detail); self.assertEqual(self.hits, 1)

    def test_wrong_file_is_refused(self):
        import support
        with self.assertRaises(support.EditorError):
            support.download(self.url, self.dir / "f", "0" * 64, len(self.data), "test file", tries=4)
        self.assertEqual(list(self.dir.iterdir()), [])


class Burmese(unittest.TestCase):
    def test_same_letters_one_spelling(self):
        from burmese import normalize
        for a, b in (("ရိုက်ရံု", "ရိုက်ရုံ"), ("ဥ\u102e", "ဦ"), ("၀ယ်", "ဝယ်"), ("က\u200bခ", "ကခ"), ("ကိိ", "ကိ"), ("၂၀၂၆", "၂၀၂၆"), ("၁၀", "၁၀"),
                     ("ဟုတ်တယ် ။။ ပြီးပြီ", "ဟုတ်တယ်။ ပြီးပြီ")):
            self.assertEqual(normalize(a), b)

    def test_problems(self):
        from burmese import problems
        for good in ("ကျွန်တော်လည်း အဲဒီလိုပဲ", "ယောက်ျား", "ကျွန်ုပ်", "တက္ကသိုလ်", "အင်္ဂလိပ်", "၎င်းတို့", "App မသုံးတတ်လို့", "Hello"):
            self.assertEqual(problems(good), [], good)
        for bad in ("ေက်းဇူးတင္ပါတယ္", "ျမန္မာ", "ကြီ်း", "ုကို", "\ufffdက"):
            self.assertTrue(problems(bad), bad)

    def test_breaks_only_between_words(self):
        from burmese import units
        t = "ကြည့်ပေးတဲ့အတွက်လည်းကျေးဇူးတင်ပါတယ်"
        u = units(t)
        self.assertEqual("".join(u), t); self.assertGreater(len(u), 1)
        for x in u: self.assertNotRegex(x, "^[\u102b-\u103e]|^[\u1000-\u1021]\u103a")

    def test_spaces_only_between_phrases(self):
        from burmese import caption_text
        w = [[0, .3, "မ"], [.3, .6, "ရှိ"], [.6, .9, "ဘူး"], [.9, 1.2, "ဝယ်"], [1.2, 1.5, "ရင်"], [1.8, 2, "ပြော"], [2, 2.2, "တယ်"], [2.2, 2.4, "လို့"]]
        self.assertEqual(caption_text(w).replace("|", ""), "မရှိဘူး ဝယ်ရင် ပြောတယ်လို့")

    def test_careful_spelling(self):
        """A correction needs support from the sound; clear speech is never changed."""
        import numpy as np
        from burmese import spell
        letters = ["", "", "", "", " "] + list("ကခဂငစဆတထနပဖဘမယရလဝသဟအ") + list("ာိီုူေဲ့း်ျြွှံ")
        k = {c: i for i, c in enumerate(letters)}

        def sound(*moments):                  # each: {letter: probability}
            ids, lp = [], []
            for m in (x for m in moments for x in (m, {"": .999})):   # a short gap after every letter
                m = sorted(m.items(), key=lambda x: -x[1]); rest = [i for i in range(25) if i not in [k[c] if c else 0 for c, _ in m]]
                ids.append(([k[c] if c else 0 for c, _ in m] + rest)[:20]); lp.append(([np.log(p) for _, p in m] + [-20.] * 25)[:20])
            return np.array(ids), np.array(lp), letters
        clear = [{c: .99, "": .01} for c in "မရှိ"]
        self.assertEqual(spell(*sound(*clear)), ("မရှိ", "မရှိ"))
        wrong = [{c: .99, "": .01} for c in "မသုံးတ"] + [{"ထ": .5, "တ": .45, "": .05}, {"်": .99, "": .01}]
        self.assertEqual(spell(*sound(*wrong)), ("မသုံးတထ်", "မသုံးတတ်"))
        sure = [{c: .99, "": .01} for c in "မသုံးတ"] + [{"ထ": .9999, "တ": .00001}, {"်": .99, "": .01}]
        self.assertEqual(spell(*sound(*sure))[1], "မသုံးတထ်")

    def test_long_speech_is_cut_at_a_quiet_moment(self):
        import numpy as np
        from burmese import pieces
        x = np.ones(16000 * 70, np.float32); x[int(25 * 16000):int(25.2 * 16000)] = 0
        p = pieces(x, [[0, 70]])
        self.assertAlmostEqual(p[0][1], 25.1, delta=.2); self.assertTrue(all(b - a <= 30 for a, b in p)); self.assertEqual(p[-1][1], 70)
        self.assertEqual(pieces(x, [[0, 5], [6, 10], [40, 44]]), [[0, 10], [40, 44]])


class Layout(unittest.TestCase):
    def plan(self, faces, **style):
        return {"info": {"width": 1080, "height": 1920}, "faces": faces, "crop_to_face": True, "zoom": 1.0, "punch_zoom": False,
                "style": "motion", "camera": None, "caption_style": {"size": 1.0, "bottom": None, **style}}

    def test_captions_stay_off_the_face(self):
        from editor import caption_bottom
        high = caption_bottom(self.plan([[1, .5, .25, .2]] * 5), 1080, 1920)
        low = caption_bottom(self.plan([[1, .5, .6, .3]] * 5), 1080, 1920)
        self.assertLess(low, high)
        self.assertGreater(low, 0)
        self.assertEqual(caption_bottom(self.plan([[1, .5, .6]] * 5), 1080, 1920), high)     # plans from before Phase 1
        self.assertEqual(caption_bottom(self.plan([[1, .5, .6, .3]] * 5, bottom=.3), 1080, 1920), .3)   # a person's choice wins

    def test_lines_break_between_words(self):
        import editor
        font = editor.load_font(60)
        text = "ဗီဒီယို|တည်းဖြတ်တဲ့ App တွေ *မသုံးတတ်*|လို့ မလုပ်ဖြစ်ခဲ့ဘူး"
        plan = {"captions": [{"start": 0, "end": 6, "text": text}]}
        ev = editor.caption_events(plan, [[0, 6]], font, 700)
        lines = [x for e in ev for x in e[2]]
        for x in lines: self.assertLessEqual(font.getlength(x), 700)
        self.assertEqual("".join(lines).replace(" ", ""), re.sub(r"[|* ]", "", text))
        words = {"ဗီဒီယို", "တည်းဖြတ်တဲ့", "App", "တွေ", "မသုံးတတ်", "လို့", "မလုပ်ဖြစ်ခဲ့ဘူး"}
        for x in lines: self.assertTrue(any(x.startswith(w) for w in words) and any(x.endswith(w) for w in words), lines)
        one = editor.caption_events({"captions": [{"start": 0, "end": 6, "text": "က" * 60}]}, [[0, 6]], font, 700)
        self.assertTrue(all(font.getlength(x) <= 700 for e in one for x in e[2]))
        en = editor.caption_events({"captions": [{"start": 0, "end": 6, "text": "this is a plain English sentence for the test"}]}, [[0, 6]], font, 700)
        self.assertEqual(" ".join(x for e in en for x in e[2]), "this is a plain English sentence for the test")

    def test_long_burmese_text_fits_two_lines(self):
        import motion
        text = "ကြည့်ပေးတဲ့|အတွက်|လည်း|ကျေးဇူးတင်ပါတယ်|ဗီဒီယိုကို|တည်းဖြတ်တဲ့|သူတွေ|အားလုံးကိုလည်း|ကျေးဇူးတင်ပါတယ်"
        fit = motion.fitter(1080, 1920, 1.0)
        got = motion.caption_data({"captions": [{"start": 0, "end": 9, "text": text, "words": []}]}, [[0, 10]], lambda keep, t: t, lines=fit)
        self.assertGreater(len(got), 1)
        self.assertEqual("".join(re.findall("[\u1000-\u109f]", json.dumps(got, ensure_ascii=False))), text.replace("|", ""))


class Making(Copy):
    """Really makes short videos and measures them."""
    def made(self, name, size=(1080, 1920), dur=2.5):
        out = next((self.tmp / "output").glob(f"{name}_*.mp4"))
        d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", out], capture_output=True, text=True).stdout)["streams"]
        v = next(s for s in d if s["codec_type"] == "video"); a = next(s for s in d if s["codec_type"] == "audio")
        self.assertEqual((v["width"], v["height"], v["codec_name"], a["codec_name"]), (*size, "h264", "aac"))
        self.assertAlmostEqual(float(v["duration"]), dur, delta=.1); self.assertAlmostEqual(float(a["duration"]), dur, delta=.15)
        return out

    def test_motion_style(self):
        w = self.plan("motion"); self.cli("render", w, code=0); self.made("motion")
        srt = next((self.tmp / "output").glob("motion*.srt")).read_text(encoding="utf-8")
        self.assertIn("စာတန်း စမ်းသပ်တာ", srt); self.assertNotRegex(srt, r"[|*]")

    def test_simple_style_landscape(self):
        w = self.plan("simple", style="simple", formats=["horizontal"]); self.cli("render", w, code=0); self.made("simple", (1920, 1080))

    def test_analyze_without_speech_then_render(self):
        self.cli("auto", "raw/test.mp4", code=0); self.made("test", dur=3.0)

    def test_video_without_sound(self):
        ffmpeg("-i", self.video, "-an", "-c", "copy", self.tmp / "raw/mute.mp4")
        self.assertIn("has no sound", self.cli("auto", "raw/mute.mp4", code=0).stdout); self.made("mute", dur=3.0)

    def test_second_analyze_keeps_edited_plan(self):
        shutil.copy2(self.video, self.tmp / "raw/twice.mp4")
        self.cli("analyze", "raw/twice.mp4", code=0); f = self.tmp / "work/twice/plan.json"
        f.write_text(f.read_text(encoding="utf-8").replace('"title": ""', '"title": "MY EDIT"'), encoding="utf-8")
        self.cli("analyze", "raw/twice.mp4", code=0)
        self.assertIn("MY EDIT", next(f.parent.glob("plan.backup-*.json")).read_text(encoding="utf-8"))

    def test_captions_command_lists_doubtful_lines(self):
        w = self.plan("doubt"); p = json.loads((w / "plan.json").read_text(encoding="utf-8"))
        p["captions"][0].update(review=True, unsure=["စမ်းသပ်တာ"]); p["captions"][1]["text"] = "ျမန္မာ"
        (w / "plan.json").write_text(json.dumps(p), encoding="utf-8")
        out = self.cli("captions", w).stdout
        self.assertIn("speech unclear", out); self.assertIn("Zawgyi", out); self.assertTrue((w / "review.txt").exists())


if __name__ == "__main__":
    unittest.main()
