# Security review of V5 (2026-12-25, installation audit 2026-12-28)

Reviewed: every file of this package, by reading it and by the tests in `TEST_RESULTS.md`. The reviewer is the AI that also wrote most of
it, so this is not an independent audit. **Passed checks do not prove that the package or the downloaded programs are free of malware.**

## What was found and changed

| Found | Seriousness | Now |
|---|---|---|
| V4 ZIP: no file was marked as a program, so a double-click on `Setup.command` could not start it | high (did not work) | Fixed. The packer refuses to build a ZIP without the mark |
| V4: after an interruption, Setup refused its own unfinished folder, while its messages said "open it again" | high (dead end) | Fixed. It goes on from the last complete part |
| V4: two different copies of Setup in one ZIP; a forgotten password could not be replaced | medium | Fixed |
| V5, second review: when Setup was ended by force, a download it had started could go on alone. A Setup opened again would have deleted and rebuilt the same folder under it | medium (rare; only the editor's own program folder, no files of yours) | Fixed. Setup stops with a message until that download has ended |
| Website: a text file renamed to `.mp4` could be a "list" that points the video reader to other video files | medium (login needed) | Fixed. The first bytes must be those of a real MP4, MOV, WebM, MKV or AVI |

## Installation audit (2026-12-28)

Confirmed: each was shown on the pretend Mac first, then fixed, and has an automatic test that fails with the older package.

| Confirmed | Seriousness | Now |
|---|---|---|
| Personal settings for pip, npm, conda or Python (`PIP_TARGET`, `CONDA_PKGS_DIRS`, `.npmrc`...) could make Setup write outside its folder or fail. Fingerprints were still checked | low: only on a Mac that has such settings | Fixed. Setup drops them and gives these tools an empty home, so saved logins (`.netrc`) are not read either |
| `~/.curlrc` could switch off the check of the secure connection or write a trace file. Fingerprints were still checked | low | Fixed (`curl -q`) |
| Check and Setup called the package complete although the `editor` folder held an extra file or a link. Python would run an added `editor/json.py` | low to medium: somebody must first change the unpacked folder | Fixed. Both stop. Somebody who can change that folder could also change the check itself |
| A link planted inside an unfinished `VideoEditorWebsite/tools` made a download land in the linked folder. Nothing there was deleted | low: that folder is open only to your own Mac user | Fixed. Setup stops at such a link |
| A download of an AI model would have followed a redirect to an unprotected `http` address. The fingerprint was still checked | low | Fixed |

Checked without a finding: all 153 files that Setup downloads for Apple chips (104 conda, 44 Python, the installer, the browser, 2 npm, Whisper) equal their
fingerprints; none of their 35,636 entries leads outside its folder, and none is a device or has special rights. One package (gdk-pixbuf) runs a small
script at installation; it refreshes a list inside the program folder.

Not verified, so still a risk:

- Known weaknesses of the 104 conda programs, looked up on osv.dev (this paragraph is newer than the one in `ai-video-editor-mac-v5-audited.zip`). The lists know 52 of them; for
  the other 52, mostly fonts and small helpers, nothing can be said. Open entries exist for Python 3.13.18, SQLite 3.55.0, Expat 2.11.0, libxml2 2.15.4, zlib 1.3.2 and
  dbus 1.16.2. No newer conda build with a fix existed on 2026-12-28. The editor's own code does not call SQLite, XML or dbus; whether a part of another program could be reached
  through a specially made video was not proven. None was listed for Node.js 22.24.0, OpenSSL or FFmpeg (for FFmpeg the lists are weak).
- The browser that draws captions is Chrome 153; the current one is 159. Newer versions fix weaknesses. Here it opens only the editor's own caption page with
  your caption text, never a website, but Playwright starts it without Chrome's own sandbox.
- macOS puts no quarantine mark on files that Setup's own tools download, so Gatekeeper does not ask about them. Setup removes no mark. The installer (micromamba) and the
  caption browser carry only an "ad-hoc" signature, without a maker's name. For these only the fingerprint tells that they are the chosen files.

## Point by point

- **Network requests.** Setup downloads from: conda.anaconda.org, pypi.org / files.pythonhosted.org, registry.npmjs.org, the browser address (storage.googleapis.com) in
  `editor/mac/<chip>/browser.txt`, github.com and its release host, and on Apple chips openaipublic.azureedge.net later, only if a language other than
  Burmese is used for the first time. Like every website, these see the internet address of the Mac. After that, editing needs no internet.
  Videos, sound and captions are not sent anywhere. Usage reports of two components are switched off.
- **Supply chain.** Every program has a fixed version and a fingerprint (sha256; the caption packages sha512), checked before use. No script from
  the internet is run. npm install scripts are off. Whisper is built from its fingerprinted source text, which runs its own build step.
- **Files.** Written: only `~/VideoEditorWebsite` and `~/Applications/My Video Editor.app`. Another version's folder, a link, or a foreign app
  stops Setup before anything is written. Deleted: only its own unfinished downloads. A finished installation is never replaced.
- **Rights.** No `sudo`, no Mac password, no change to Gatekeeper, no removal of the quarantine mark, nothing that starts by itself at login.
- **Password.** Typed into a hidden window, passed through a pipe, kept only as a salted scrypt value (file mode 0600). Not in the log or on a command line.
  Five wrong tries lock the login for 15 minutes. The session cookie is HttpOnly and SameSite=strict.
- **Website.** Listens on 127.0.0.1 only and refuses other host names. Everything except the login page needs the session. Changes need an extra
  header, which stops other websites from sending them.
- **Uploads.** MP4/MOV and three similar types; limits for size (2 GB), and length (10 minutes); first bytes checked, then read by ffprobe.
- **Paths.** File names of the user are never used as paths. The server makes its own ids, and other ids are refused.
- **Commands.** Programs are started with argument lists, never through a shell. The edit jobs get an environment without the password data.
- **Temporary files and private videos.** They stay in `~/VideoEditorWebsite`, readable only by your Mac user. A video that is not opened for 7 days is deleted.
- **Secrets.** The packer searches for keys, tokens and mail addresses, and packs only listed files. No videos are in the ZIP.

## Every delete in Setup

All 12 lines with `rm` were read. Each one names a fixed place inside `VideoEditorWebsite`. In every `rm -rf`, `${BASE:?}` stops Setup if that name were ever empty. A home
folder of `/`, with a space, or a linked folder is refused, and a link is removed as a link, never followed. What can be deleted: unfinished copies (`app.new`,
`browsers.new`, `tools/node.new`, `app-new.*`), used-up downloads (`tools/pack-*`, `*.part`, two archives), its own number file, and `tools/env` only
with the mark `.env-unfinished`. Never deleted by Setup: `data`, `models`, `logs`, videos, an older `app` (kept as `app-before-*`).
A model is replaced only if its fingerprint is wrong. The Burmese model and its `tokens.txt` are checked every time they are used. The website itself deletes videos on your click, or 7 days after they were last opened.

## Risks that remain

1. **Not signed or notarised by Apple.** macOS will warn, and that warning is right: Apple does not know this file. `SHA256SUMS` finds damage or a
   changed file, but someone who changes the whole ZIP could also change that list. Take the ZIP only from the chat.
2. **Trust in the makers** of about 45 Python packages, Node.js, FFmpeg, Playwright's browser and the AI models. A fingerprint proves "the same
   file that was chosen", not "a harmless file".
3. **One known advisory:** pillow 13.0.0, GHSA-rr9w-vmjp-9cg9, in its ImageMath part. This editor does not use that part. No fixed version was listed on 2026-12-25.
4. **Video files are complicated.** A specially made video could attack FFmpeg. Only open videos you filmed or trust.
5. **No updates by themselves.** Fixes for later problems need a new package.
6. **Other programs running under your Mac user** can read the videos. They are encrypted on the disk only if FileVault is on.
7. The connection inside the Mac is plain `http`. It does not leave the Mac.
8. **Never run on a real Mac yet.** See `TEST_RESULTS.md`.
