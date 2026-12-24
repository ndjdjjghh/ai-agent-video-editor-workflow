---
name: edit-video
description: Edit a raw video end to end (cut silences and mistakes, captions, title, sound, colour, vertical and horizontal export). Use whenever the user sends or points to a raw video, or asks to edit, caption, shorten or reformat one, including in Burmese ("ဗီဒီယို တည်းဖြတ်ပေး").
---

# Edit a raw video

The user is not a video editor and has no time. They send a raw file; you do the rest and
return finished files. Reply in the user's language (usually Burmese). Make editing decisions
yourself; do not send them a list of questions. Use only free, local tools: never spend
credits on a connected paid service unless the user asks for it.

All commands run from the project folder.

1. **Set up** once per session: `./setup.sh`. It ends with the health check, which must say `READY`
   (`python3 editor.py doctor` repeats it). If a command prints PROBLEM, follow its WHAT TO DO line.
2. **Find the video**: newest file in `raw/`, an uploaded attachment, or the path given. Never
   change or delete the original.
3. **Analyze**: `python3 editor.py analyze <file> --lang my` (the spoken language code; leave
   `--lang` out if unknown). Always pass `--lang my` for
   Burmese: it selects a different speech model, because Whisper returns nonsense for Burmese.
   For long files run it in the background. Running it again on the same video writes a new plan; the edited
   one is kept as `plan.backup-<date>.json`, so do not analyze again only to change something.
4. **Review as an editor.** Open `contact_sheet.jpg`, `transcript.txt` and `plan.json` in
   `work/<name>/`, then edit `plan.json`:
   - `keep`: source seconds to keep. Remove false starts, repeated takes (keep the last good
     one), off-topic talk, and the start/stop fumbling. Never cut so that the meaning changes.
   - `captions`: fix spelling and wrongly heard words from context. For Burmese, read and correct every line:
     about one letter in ten is wrong, even in lines without a flag, and English words come out as sounds
     ("အပ်" = App, "ဧအိုင်" = AI). If there is a script, use it, but caption what was really said.
     `"review": true` = the sound was unclear; `unsure` names the words, `heard` is the text before
     automatic spelling. Settle these from context and set `review` to false. Never invent speech: if a
     line stays unclear, leave `review` true, or delete the line, and tell the user its time.
     Other languages: `review` marks lines under 0.6 confidence; those under 0.4 stay in `transcript.txt` only.
     If you change `text` a lot, set `words` to []. Then run `python3 editor.py captions work/<name>`: it lists
     lines still to review, broken or Zawgyi spelling, and text far from what was heard.
   - `style`: "motion" (default: moving camera, word-by-word captions, pop-ups) or "simple".
   - Caption text marks: a space or `|` separates words that light up one by one (`|` shows no
     space, use it inside Burmese phrases); `*word*` is a yellow keyword, about one per caption.
   - `title`: a short honest hook in the video's language, or ""; `|` starts a new line.
   - `camera`: [[source_second, zoom], ...], 1.0 to 1.14, moves on important sentences. Empty = automatic.
   - `stickers`: a few pop-ups that match the words, in empty space away from face and captions:
     {"emoji":"⏰","x":0.8,"y":0.17,"start":15.6,"end":16.4}, {"text":"...", same fields}, or a
     checklist {"y":0.055,"start":..,"end":..,"list":[{"emoji":"✂️","text":"...","start":..}]}.
     Times are source seconds. Keep it to roughly one every 3 seconds.
   - Burmese word highlights sync by themselves: corrected text is matched to `letters.json`, so keep
     each caption's `start`/`end` near the times in `transcript.txt`.
   - `behind`: 1 to 3 giant words behind the speaker's head, on the strongest words only:
     {"text":"AI","y":0.07,"max":0.4,"start":..,"end":..}. `y` is the top, `max` the letter size as a share
     of the width. The head should cover only the bottom of the letters: the word must stay readable.
   - `focus`: "all" keeps the background softly blurred for the whole video (default when a person is
     talking); [] = never. Do not switch it on and off within a video: the user disliked that.
     Use [] when the background matters (a product, a place, a demonstration).
   - `sfx`: 1 = soft sounds matched to the pop-ups, 0 = none, 0.5 = quieter.
   - Vary the look between videos: other accent colour, title wording, pop-ups and moments.
   - `music`: path of a file the user put in `music/`, or null. Do not download
     copyrighted songs.
   - `zoom` (1.0 = none) and `caption_style.bottom` (share of height, e.g. 0.15; null = automatic, which stays
     below the chin when a face was found): use them when captions would cover the mouth or there is a lot of empty space above the head.
   - `crop_to_face`: false if the crop would hide something that matters (a screen, a product).
   - `thumbnail_at`: source second of the best-looking frame.
   - `formats`: vertical, horizontal, square, original.
5. **Render**: `python3 editor.py render work/<name>` (in the background). If it fails, the earlier result in
   `output/` and all working files are still there: fix the cause and run it again.
6. **Check**: the script must say OK for each file. Open every `check_*.jpg` and also one
   full-size frame with a caption. Look for covered faces, bad crops, text off screen. Fix
   `plan.json` and render again until right.
7. **Deliver**: send the files from `output/` to the user, with a suggested post caption and
   hashtags, what was cut, and any caption you were unsure of. Then apply changes they ask for by
   editing `plan.json` and rendering again; no need to analyze again.
