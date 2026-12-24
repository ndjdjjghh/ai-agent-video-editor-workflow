# Troubleshooting

Start here. It names every problem and how to fix it:

```bash
python3 editor.py doctor
```

Each failed command prints three things: **PROBLEM** (what happened), **WHAT TO DO**, and **TECHNICAL LOG** (a file in `logs/`
to give to Claude). Logs hide passwords and keys, and only the newest 30 are kept. They do contain file names and paths.

| What you see | What to do |
|---|---|
| `NOT READY` | Do what is listed under "How to fix", then run doctor again |
| "is not installed, or cannot be found" | Run `./setup.sh` |
| "This file is incomplete ... or it is not a video" | Copy the video from the phone again |
| "This file is damaged, or it is not a video" | Check that it plays on the phone, then copy it again |
| "cannot read this kind of video" | Export it as MP4 (H.264), then use that file |
| "Could not download ..." | Check the internet and run the same command. It continues where it stopped |
| "Burmese speech model" cannot be downloaded | The network must allow `github.com` and `release-assets.githubusercontent.com` |
| "NO CAPTIONS" after analyze | The cuts were saved. Fix the reason shown, then run analyze again |
| "The disk is full" | Free some space and repeat the command |
| "stopped ... memory ran out" | Close other programs and repeat the command |
| "Permission denied" on `./setup.sh` | Run `bash setup.sh` |
| No sound in the result | The original has no sound. Analyze reports this |
| Captions show boxes or wrong letters | The text may be old Zawgyi. Run `python3 editor.py captions work/<name>` |
| Captions cover the face | Set `caption_style.bottom` in `plan.json` to a smaller number, such as `0.12`, and render again |

## Nothing is lost when something fails
- The original video is never changed.
- **Render fails:** the earlier finished video stays in `output/`. A new one replaces it only after it passes the checks. The plan and working files stay in `work/<name>/`, so just run render again.
- **Analyze again:** the earlier plan is kept as `plan.backup-<date>.json`. To go back, rename it to `plan.json`.
- **`plan.json` has a typing mistake:** the message gives the line. Fix it, or go back to a backup.

## Burmese captions are wrong
Automatic Burmese text always needs checking. Lines the computer was unsure of are marked `"review": true` in `plan.json`,
and this lists them with the reason:

```bash
python3 editor.py captions work/<name>
```

After correcting a line, set its `"review"` to `false`.

## If nothing helps
Give Claude the newest file in `logs/` and say what you were doing.
