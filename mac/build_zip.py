#!/usr/bin/env python3
"""Make the ZIP for the Mac: python3 mac/build_zip.py NEW-NAME.zip   (never replaces an existing file)

Only the listed files go in: no videos, no website data, no passwords.
"""
import hashlib, re, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOP = "ai-video-editor-mac-v5"
FILES = """editor.py motion.py effects.py burmese.py support.py doctor.py overlay.js setup.sh start-website.command requirements.txt
requirements-web.txt README.md SECURITY_REVIEW.md TEST_RESULTS.md WEBSITE.md MACOS_SETUP.md TROUBLESHOOTING.md PROJECT_STATE.md CLAUDE.md .gitignore
data/burmese_words.txt.gz data/LICENSE-myWord.txt raw/.gitkeep output/.gitkeep music/.gitkeep
.claude/skills/edit-video/SKILL.md""".split()
PROGRAMS = ["mac/Setup.command", "mac/Check-My-Mac.command"]
TO_TOP = PROGRAMS + ["mac/Guide.html", "mac/RECOVERY.html", "SECURITY_REVIEW.md", "TEST_RESULTS.md"]
FOLDERS = ["fonts/*", "web/*.py", "web/static/*", "tests/*.py", "mac/*", "mac/arm64/*", "mac/x86_64/*"]
SECRET = re.compile(rb"(?i)(PRIVATE KEY|sk-[a-z0-9]{16}|gh[pousr]_[A-Za-z0-9]{16}|hf_[A-Za-z]{16}|AKIA[0-9A-Z]{12}|[\w.]+@gmail|scrypt:[\w-]{12})")


def main(name):
    names = FILES + [str(p.relative_to(ROOT)) for g in FOLDERS for p in sorted(ROOT.glob(g)) if p.is_file()]
    out = {f"{TOP}/editor/{n}": ROOT / n for n in names}
    out |= {f"{TOP}/{Path(n).name}": ROOT / n for n in TO_TOP}
    for n, p in out.items():
        if not n.endswith((".gz", ".ttf")) and (m := SECRET.search(p.read_bytes())) and p.parent.name != "tests" and p.name != "build_zip.py":
            sys.exit(f"✗ {n} may contain something private near byte {m.start()}")
    with zipfile.ZipFile(ROOT / name, "x", zipfile.ZIP_DEFLATED) as z:         # "x": fails when the file exists
        for n, p in sorted(out.items()):
            z.write(p, n)
        z.writestr(f"{TOP}/SHA256SUMS", "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {n[len(TOP) + 1:]}\n" for n, p in sorted(out.items())))
    with zipfile.ZipFile(ROOT / name) as z:
        assert z.testzip() is None and all(z.read(n) == p.read_bytes() for n, p in out.items())
        for n in PROGRAMS:
            assert z.getinfo(f"{TOP}/{Path(n).name}").external_attr >> 16 & 0o111, f"{n} must stay a program, or a double-click does nothing"
    print(len(out), "files", (ROOT / name).stat().st_size, hashlib.sha256((ROOT / name).read_bytes()).hexdigest())


if __name__ == "__main__":
    main(sys.argv[1]) if len(sys.argv) == 2 else sys.exit(__doc__)
