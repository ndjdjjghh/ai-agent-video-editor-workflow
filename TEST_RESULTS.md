# Test results of V5 (2026-12-25, merged candidate 2026-12-27, installation audit 2026-12-28)

PASS = really run, and it worked. FAIL = run, and it failed. NOT TESTED = could not be checked here.
Everything ran on a Linux computer in the cloud. "Pretend Mac" means: Apple's old bash 3.2, stand-ins for the Mac's own commands and
windows, and the Linux versions of the same programs. **That is not a test on a real Mac.**

## Automatic tests (`python3 -m unittest discover tests`)

| Test | Result |
|---|---|
| Shell syntax, in the current bash and in bash 3.2 | PASS |
| Python syntax | PASS |
| Editing engine, 35 tests; Burmese model, 6 tests | PASS |
| Website and its security, 17 tests; also each test by itself, with a limit of 60 seconds | PASS |
| Mac package, check and Setup, 22 tests (the 11 dry-run tests also in bash 3.2) | PASS |

The dry-run tests cover: check on a good Mac and with each problem; the check changes no file; Cancel changes nothing; folders, links and apps
of others stay untouched; a changed package is refused; six kinds of failure, each followed by a successful second try; opening a finished Setup again.

## Website tests: time, and stopping

The whole website suite takes 32 to 38 seconds here, one test 1 to 9 seconds. No test hangs.

| Test | Result |
|---|---|
| Website stopped while an upload is half finished or a download stands still: ends in about 2 seconds, and a running editing job ends too | PASS (FAIL before: it waited until the browser let go. Fixed in `web/server.py`) |
| Website tests ended by force: nothing of theirs keeps running or keeps the caller waiting | PASS (FAIL before: the test's website stayed. Fixed in `tests/test_web.py`) |
| Website suite with uvicorn 0.58.0, the version that Setup installs | PASS |

## Installation audit (2026-12-28)

| Test | Result |
|---|---|
| All 80 automatic tests, one by one, each with its own time limit: engine 35, website 17, Mac 22, model 6 | 80 PASS, 0 FAIL, 0 SKIP |
| The 4 new tests against the older scripts | FAIL, as they should: they show the old faults |
| 153 downloads for Apple chips: fingerprints, and every entry of the archives looked at | PASS |
| Whole Setup on the pretend Mac with hostile settings for pip, npm, conda, curl and Python, stopped by force in step 3 and opened again | PASS: finished, nothing of Setup's written outside its two places, own file untouched, password not in logs or data |
| Website from that installation in Chromium: login, upload, Burmese captions, preview, MP4 download; disguised file refused | PASS |

## Merged candidate (2026-12-27)

The candidate ZIP equals `v5-reviewed-2` except for a new check of the Burmese speech model, its test and two reports. Its idea is kept. Each weakness below was
shown with the candidate's own code first, then fixed. It also held 16 compiled `.pyc` files (they matched their source); this package has none.

| Test | Result |
|---|---|
| All 76 automatic tests, one by one, each with its own time limit: engine 34, website 17, Mac 19, model 6. No skip, no timeout | PASS |
| Fingerprint of `tokens.txt` for both models, taken from the makers' archives, whose own fingerprint was right | PASS |
| `tokens.txt` changed together with the note beside it: noticed | PASS (FAIL in the candidate: accepted). The right value is now written in `burmese.py`, and no note is needed |
| A damaged archive left on the disk: fetched again | PASS (FAIL in the candidate: every start failed). Fixed in `support.py` |
| The smaller model, used when the large one is missing, is checked too | PASS (FAIL in the candidate: a changed one was opened) |
| Good files and no internet: nothing is deleted | PASS (FAIL in the candidate: a good older model was deleted) |
| Real small model: killed while unpacking; one letter of `tokens.txt` changed; one byte of the model changed; half an archive left | PASS, repaired each time |
| Whole website with the internet cut off: login, upload, Burmese captions, preview, MP4 download. Every connection of the program was recorded | PASS, no outside address was tried |

## Where the programs come from (Apple chip lists, compared on 2026-12-25)

| Part | Source | Result |
|---|---|---|
| Python, Node.js: 104 packages and the installer | conda-forge: fingerprints equal to its public list | PASS |
| FFmpeg and 44 other Python packages | PyPI: fingerprints equal to its public list, none withdrawn | PASS |
| Playwright, 2 packages | npm: fingerprints equal to its public list | PASS |
| Chromium | Google's download address: file fetched, fingerprint equal | PASS |
| Person cut-out and Burmese speech models | the makers' GitHub releases: files fetched, fingerprints equal to ours | PASS |
| The same for the Intel lists | | NOT TESTED in this round |
| A wrong fingerprint on purpose: the real conda, pip and npm programs refuse and install nothing | | PASS |

## Whole Setup on the pretend Mac, with real downloads

| Test | Result |
|---|---|
| Stopped by force during steps 2, 3 and 4, then opened again until the end | PASS |
| Only the Setup program killed in step 2 and in step 5, while its download went on alone: a Setup opened at once refuses and touches nothing, the next one finishes | PASS (FAIL in `v5-safe`, fixed) |
| Nothing written outside `VideoEditorWebsite` and `Applications`; no password in logs or data | PASS |
| Check-My-Mac: every file access recorded, no file written | PASS |
| Setup opened while a video is being made: refuses, and the video finishes | PASS |
| New password on a finished installation: old one refused, new one works, videos kept | PASS |

## Website from that installation, in a real browser (Chromium)

Test material: a drawn test picture with public recorded Burmese sentences (FLEURS, CC BY 4.0). No private video was used.

| Test | MP4 | MOV |
|---|---|---|
| Upload | PASS | PASS |
| Silence removed (14.1 s became 8.5 s) | PASS | PASS |
| Burmese speech to text (with some mistakes: every line needs reading) | PASS | PASS |
| Captions with moving highlight drawn into the video | PASS | PASS |
| Progress shown | PASS | PASS |
| Preview plays; MP4 (H.264 and AAC) downloads | PASS | PASS |

| Failure handling | Result |
|---|---|
| Text file; disguised list file: refused with a Burmese message | PASS |
| Robot voice that cannot be understood: goes on without captions | PASS |
| Interrupted upload, cancelled job, broken video, wrong password (automatic tests) | PASS |
| Requests to other addresses while using the website | PASS (none seen from the page) |

## Package

| Test | Result |
|---|---|
| ZIP intact, every file equal to its source and to `SHA256SUMS`, both `.command` files marked as programs | PASS |
| Search for keys, tokens, mail addresses, videos | PASS (none found) |
| V4 as received: double-click on Setup | FAIL (not marked as a program). Fixed in V5 |

## NOT TESTED

- Anything on a real Mac: the security windows, "Open Anyway", the Burmese windows, making and opening the app, sleep, the Apple versions of the programs
- Safari, and Google Chrome on a Mac
- Speed and heat on a MacBook Pro M1
- Intel Macs
- The speech models' fingerprints against a list published by their maker
- Loss of power in the middle of writing to the disk
- The Whisper package inside this Setup (needed only for languages other than Burmese)
- The person cut-out and face effects in this round, because the test picture has no person (the engine is unchanged; its automatic tests pass)
- A malware scan by an outside service
