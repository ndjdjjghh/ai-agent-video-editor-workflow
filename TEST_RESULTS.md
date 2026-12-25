# Test results of V5 (2026-12-25)

PASS = really run, and it worked. FAIL = run, and it failed. NOT TESTED = could not be checked here.
Everything ran on a Linux computer in the cloud. "Pretend Mac" means: Apple's old bash 3.2, stand-ins for the Mac's own commands and
windows, and the Linux versions of the same programs. **That is not a test on a real Mac.**

## Automatic tests (`python3 -m unittest discover tests`)

| Test | Result |
|---|---|
| Shell syntax, in the current bash and in bash 3.2 | PASS |
| Python syntax | PASS |
| Editing engine, 34 tests | PASS |
| Website and its security, 16 tests | PASS |
| Mac package, check and Setup, 18 tests (the 7 dry-run tests also in bash 3.2) | PASS |

The dry-run tests cover: check on a good Mac and with each problem; the check changes no file; Cancel changes nothing; folders, links and apps
of others stay untouched; a changed package is refused; six kinds of failure, each followed by a successful second try; opening a finished Setup again.

## Whole Setup on the pretend Mac, with real downloads

| Test | Result |
|---|---|
| Stopped by force during steps 2, 3 and 4, then opened again until the end | PASS |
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
- The Whisper package inside this Setup (needed only for languages other than Burmese)
- The person cut-out and face effects in this round, because the test picture has no person (the engine is unchanged; its automatic tests pass)
- A malware scan by an outside service
