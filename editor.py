#!/usr/bin/env python3
"""AI video editor engine.

  editor.py analyze raw/clip.mp4 [--lang my] [--model large-v3-turbo]
  editor.py render  work/clip            (after reviewing work/clip/plan.json)
  editor.py auto    raw/clip.mp4         (both, no review)
  editor.py captions work/clip           (list captions that still need a person to look at them)
  editor.py doctor [--full]              (is everything installed and working?)
"""
import argparse, json, os, re, shutil, sys, time, warnings, wave
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

from support import (ARM, ROOT, SETUP, EditorError, ffmpeg_filters, font_file, guard, log, need_space, prepare, run, say,
                     start_log)

if __name__ == "__main__":
    prepare()                             # before numpy: this may switch to the project's own Python
if sys.argv[1:2] != ["doctor"]:           # the health check must work even when numpy is missing
    try:
        import numpy as np
    except ImportError as e:
        sys.exit(f"✗ PROBLEM: the Python packages are not installed ({e}).\n  WHAT TO DO: {SETUP}")

SR = 48000
SIZES = {"vertical": (1080, 1920), "horizontal": (1920, 1080), "square": (1080, 1080)}
MIN_CONFIDENCE = 0.4                    # below this the text is usually nonsense
SURE = 0.6                              # below this a caption is marked for review
FILLERS = {"um", "uh", "uhm", "umm", "erm", "hmm", "mmm"}


def ff(*args, tries=1):
    return run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *args], tries)


def probe(path):
    d = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                        "-of", "json", path]).stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    if not v:
        raise EditorError(f"There is no picture in {Path(path).name}; it may be a sound file.", "Use a video file, such as .mp4 or .mov.")
    rot = 0
    for sd in v.get("side_data_list", []):
        rot = int(sd.get("rotation", rot))
    w, h = v["width"], v["height"]
    if abs(rot) % 180 == 90:
        w, h = h, w
    rate = v.get("avg_frame_rate", "0/0")
    fps = Fraction(rate) if not rate.endswith("/0") and Fraction(rate) > 0 else Fraction(30)
    dur = float(d["format"].get("duration") or v.get("duration") or 0)
    if not dur:                               # browser and screen recordings may not store their length
        t = re.findall(r"time=(\d+):(\d+):([\d.]+)", ff("-i", path, "-map", "0:v:0", "-c", "copy", "-f", "null", "-").stderr)
        dur = sum(float(x) * k for x, k in zip(t[-1], (3600, 60, 1))) if t else 0
    if dur < .5 or v.get("codec_name") in ("mjpeg", "png", "webp") and v.get("nb_frames") in ("1", None) and dur < 1:
        raise EditorError(f"{Path(path).name} is a picture, or is shorter than half a second.", "Use a longer video.")
    # Common rates only; phones record variable rates such as 29.87
    fps = min([24, 25, 30, 50, 60], key=lambda f: abs(f - fps))
    return {"width": w, "height": h, "fps": fps, "duration": dur,
            "has_audio": any(s["codec_type"] == "audio" for s in d["streams"]),
            "hdr": v.get("color_transfer") in ("smpte2084", "arib-std-b67")}


def read_wav(path):
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def write_wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


# ------------------------------------------------------------------ analyze

def detect_speech(wav16):
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    opts = VadOptions(min_silence_duration_ms=400, speech_pad_ms=0, min_speech_duration_ms=200)
    return [[t["start"] / 16000, t["end"] / 16000] for t in get_speech_timestamps(wav16, opts)]


def confidence(s, lang):
    """0-1. Whisper is sometimes sure of nonsense, so repeated or wrong-script text scores 0."""
    if s["compression_ratio"] > 2.4 or "\ufffd" in s["text"]:
        return 0.0
    if lang == "my" and not re.search(r"[\u1000-\u109fA-Za-z0-9]", s["text"]):
        return 0.0
    return round(float(np.exp(s["avg_logprob"])), 2)


def transcribe(wav16, model, lang, speech):
    """OpenAI Whisper, run locally. The model file downloads once, from OpenAI's own host."""
    try:
        import torch, whisper
    except Exception as e:                    # also "wrong kind of file" errors from a broken install
        raise EditorError("The speech program (Whisper) is not installed correctly.", SETUP, repr(e)) from None
    try:
        m = whisper.load_model(model, device="cpu")
    except RuntimeError as e:
        what = str(e)
        if "not found; available" in what:
            raise EditorError(f"There is no speech model called '{model}'.", "Leave out --model, or use one of: " + ", ".join(whisper.available_models())) from None
        raise EditorError(f"The speech model '{model}' could not be loaded.", f"Run the same command again; it downloads the model again if the file is damaged. {SETUP}", what) from None
    except OSError as e:
        raise EditorError(f"The speech model '{model}' could not be downloaded.", "Check the internet connection and free disk space, then run the same command again.", repr(e)) from None
    # 8-bit weights: same text in testing, about 1.6x faster on a CPU. Some torch versions and Macs do not have it.
    warnings.filterwarnings("ignore", module="torch|editor|__main__")
    try:
        if "qnnpack" in torch.backends.quantized.supported_engines and ARM:
            torch.backends.quantized.engine = "qnnpack"
        for x in m.modules():
            if type(x) is whisper.model.Linear:
                x.__class__ = torch.nn.Linear
        torch.ao.quantization.quantize_dynamic(m, {torch.nn.Linear}, torch.qint8, inplace=True)
    except Exception as e:
        log(f"8-bit mode is not available ({e!r}); loading the model again at normal speed")
        m = whisper.load_model(model, device="cpu")
    r = m.transcribe(wav16, language=lang, word_timestamps=True, fp16=False,
                     temperature=(0, .4), condition_on_previous_text=False)
    out = []
    for s in r["segments"]:
        a, b, text = float(s["start"]), float(s["end"]), s["text"].strip()
        # Whisper invents text in silence: keep only lines that overlap detected speech
        if not text or sum(max(0, min(b, y) - max(a, x)) for x, y in speech) < .1:
            continue
        out.append({"start": round(a, 2), "end": round(b, 2), "text": text,
                    "confidence": confidence(s, r["language"]),
                    "words": [[round(float(w["start"]), 2), round(float(w["end"]), 2), w["word"]]
                              for w in s.get("words", [])]})
    return {"language": r["language"], "segments": out}


def analyze_frames(src, info, work, n=16):
    """Sample frames: contact sheet for the agent, brightness, and face positions."""
    import cv2
    casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    d = work / "frames"; d.mkdir(exist_ok=True)
    times = [info["duration"] * (i + .5) / n for i in range(n)]
    for old in d.glob("*.jpg"):
        old.unlink()

    def grab(*a):                             # one unreadable moment must not stop the whole job
        try:
            ff(*a)
        except EditorError as e:
            log(e.detail)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda it: grab("-ss", f"{it[1]:.3f}", "-i", src, "-frames:v", 1, "-vf",
                                  "scale=640:640:force_original_aspect_ratio=decrease", "-update", 1,
                                  d / f"{it[0]:02d}.jpg"), enumerate(times)))
    faces, luma, thumbs, unreadable = [], [], [], 0
    for i, t in enumerate(times):
        im = cv2.imread(str(d / f"{i:02d}.jpg"))
        if im is None:
            unreadable += 1; continue
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        luma.append(float(g.mean()))
        found = casc.detectMultiScale(g, 1.1, 7, minSize=(g.shape[0] // 12,) * 2)
        if len(found):
            x, y, w, h = max(found, key=lambda f: f[2] * f[3])
            faces.append([round(t, 2), round((x + w / 2) / g.shape[1], 3),
                          round((y + h / 2) / g.shape[0], 3), round(h / g.shape[0], 3)])
        th = cv2.copyMakeBorder(im, 0, max(0, 640 - im.shape[0]), 0, max(0, 640 - im.shape[1]),
                                cv2.BORDER_CONSTANT)
        th = cv2.resize(th, (320, 320))
        cv2.putText(th, f"{t:.1f}s", (6, 312), cv2.FONT_HERSHEY_SIMPLEX, .8, (0, 255, 255), 2)
        thumbs.append(th)
    if unreadable > n / 4:
        raise EditorError(f"This video is damaged: {unreadable} of {n} checked moments cannot be read.",
                          "Copy the video from the phone again and use the new copy.")
    while len(thumbs) % 4:
        thumbs.append(np.zeros((320, 320, 3), np.uint8))
    cv2.imwrite(str(work / "contact_sheet.jpg"),
                np.vstack([np.hstack(thumbs[i:i + 4]) for i in range(0, len(thumbs), 4)]))
    return faces, float(np.mean(luma)), len(times), unreadable


def make_keep(speech, dur, words, pad=0.14):
    """Kept ranges = speech plus a little air, minus filler words."""
    if sum(e - s for s, e in speech) < 0.15 * dur:
        return [[0, round(dur, 3)]]          # not a talking video: do not cut
    keep = []
    for s, e in speech:
        s, e = max(0, s - pad), min(dur, e + pad)
        if keep and s - keep[-1][1] < 0.1:
            keep[-1][1] = e
        else:
            keep.append([s, e])
    for ws, we, w in words:
        if re.sub(r"\W", "", w).lower() in FILLERS:
            keep = [r for s, e in keep for r in
                    ([[s, ws], [we, e]] if s < ws and we < e else [[s, e]])]
    return [[round(s, 3), round(e, 3)] for s, e in keep if e - s >= 0.25]


def analyze(src, lang=None, model="large-v3-turbo", formats=None):
    src = Path(src).resolve()
    if not src.is_file():
        near = ", ".join(sorted(p.name for p in (ROOT / "raw").glob("*.*") if p.name != ".gitkeep")[:8])
        raise EditorError(f"There is no video at {src}", "Check the file name. " + (f"In raw/ there is: {near}" if near else "Put the video in the raw/ folder."))
    if not os.access(src, os.R_OK):
        raise EditorError(f"{src.name} may not be read.", f"Run: chmod u+r '{src}'")
    if not src.stat().st_size:
        raise EditorError(f"{src.name} is empty (0 bytes).", "Copy the video again.")
    info = probe(src)
    work = work_folder(src, info)
    need_space(work, info["duration"] * .4e-3 + .3, "the sound and working files")
    speech, tr, problems, failed = [], None, [], None
    if info["has_audio"]:
        err = ff("-i", src, "-vn", "-ac", 1, "-af", f"aresample={SR}:async=1:first_pts=0", work / "audio.wav").stderr
        if re.search(r"partial file|Invalid data|corrupt|Error (?:submitting|while decoding)", err, re.I):
            problems.append("Parts of the sound could not be read; the file may be damaged. Check the result carefully.")
            log(err[-3000:])
        ff("-i", work / "audio.wav", "-ar", 16000, work / "audio16.wav")
        wav16 = read_wav(work / "audio16.wav")
        speech = detect_speech(wav16)
        if speech:
            try:
                import burmese
                tr = burmese.transcribe(wav16, speech) if lang == "my" else transcribe(wav16, model, lang, speech)
            except (Exception, EditorError) as e:   # the cuts are still useful: save them, then report it below
                failed = e if isinstance(e, EditorError) else EditorError(f"Turning speech into text failed ({type(e).__name__}: {str(e)[:160]}).", SETUP)
                log(repr(e)); log(getattr(e, "detail", ""))
                problems.append("NO CAPTIONS: " + failed.what)
    if not speech:
        problems.append("NO CAPTIONS: " + ("no speech was found, so nothing was cut." if info["has_audio"] else "this video has no sound."))
    faces, luma, n, unreadable = analyze_frames(src, info, work)
    if unreadable:
        problems.append(f"{unreadable} of {n} checked moments could not be read; the file may be damaged.")
    segs = tr["segments"] if tr else []
    words = [w for s in segs for w in s["words"]]
    sure = [s for s in segs if s["confidence"] >= MIN_CONFIDENCE or lang == "my" and s["confidence"] > 0]
    if len(sure) < len(segs):
        say(f"WARNING: {len(segs) - len(sure)} of {len(segs)} lines were too unclear to use as captions. "
              "They are in transcript.txt only.")
    plan = {
        "source": str(src), "info": info,
        "formats": formats or (["vertical"] if info["height"] > info["width"] else ["vertical", "horizontal"]),
        "keep": make_keep(speech, info["duration"], words),
        "style": "motion",                    # or "simple"
        "title": "", "title_seconds": 3,
        # "review": a person or Claude must compare this line with the sound before it is trusted
        "captions": [{**{k: s[k] for k in ("start", "end", "text", "words", "confidence")},
                      **{k: s[k] for k in ("heard", "unsure") if s.get(k)}, "review": s["confidence"] < SURE or bool(s.get("unsure"))} for s in sure],
        "problems": problems,
        "caption_style": {"size": 1.0, "color": "FFFFFF", "accent": "FFD400", "bottom": None},
        "zoom": 1.0,
        "focus": "all" if len(faces) >= 0.4 * n else [],
        "punch_zoom": len(faces) >= 0.4 * n,
        "crop_to_face": len(faces) >= 0.4 * n, "faces": faces,
        "gamma": round(float(np.clip((115 / max(luma, 1)) ** .5, 1.0, 1.3)), 2),
        "denoise": True, "music": None, "music_volume": 0.18, "thumbnail_at": None,
    }
    pf = work / "plan.json"
    if pf.exists():                           # it may hold captions that were corrected by hand
        old = work / f"plan.backup-{time.strftime('%Y%m%d-%H%M%S')}.json"
        shutil.copy2(pf, old); say(f"NOTE: the earlier plan was kept as {old.name}")
    save(pf, json.dumps(plan, ensure_ascii=False, indent=1))
    if tr:
        if tr.get("letters"):                 # heard letters with times: keeps highlights in sync
            save(work / "letters.json", json.dumps(tr["letters"], ensure_ascii=False))
        save(work / "transcript.txt", "\n".join(
            f"[{s['start']:.2f}-{s['end']:.2f}] ({s['confidence']}) {s['text'].replace('|', '')}" for s in segs))
    kept = sum(e - s for s, e in plan["keep"])
    say(f"{info['width']}x{info['height']} {info['fps']}fps {info['duration']:.1f}s | "
          f"keep {kept:.1f}s in {len(plan['keep'])} parts | faces {len(faces)}/{n} | "
          f"captions {len(sure)} | language {tr['language'] if tr else '-'}")
    flagged = sum(c["review"] for c in plan["captions"])
    if flagged:
        say(f"NOTE: {flagged} of {len(sure)} captions are marked \"review\": the speech was not clear enough to be sure.")
    for p in problems:
        say(f"WARNING: {p}")
    say(f"Review: {work}/plan.json, {'transcript.txt, ' if tr else ''}contact_sheet.jpg")
    if failed:
        raise EditorError(f"There are no captions. {failed.what}", f"{failed.fix} Then run analyze again. The cuts were saved in {pf}; "
                          "to make the video without captions, run render now.", failed.detail)
    return work


def save(path, text):
    """Write completely or not at all, so a crash cannot leave half a file."""
    tmp = path.with_name(path.name + ".tmp"); tmp.write_text(text, encoding="utf-8"); tmp.replace(path)


def work_folder(src, info):
    """work/<name>, or work/<name>_2 when that belongs to a different video with the same name."""
    for k in range(1, 100):
        d = ROOT / "work" / (src.stem if k == 1 else f"{src.stem}_{k}")
        try:
            old = json.loads((d / "plan.json").read_text(encoding="utf-8"))
            if Path(old["source"]).name == src.name and abs(old["info"]["duration"] - info["duration"]) < .1:
                return d
        except FileNotFoundError:
            d.mkdir(parents=True, exist_ok=True); return d
        except (ValueError, KeyError, TypeError):
            return d                          # unreadable plan: analyze() keeps a copy before replacing it
    raise EditorError(f"There are too many videos called {src.stem}.", "Rename the video file.")


# ------------------------------------------------------------------ captions

BREAK = "\u200b"                         # invisible mark: a line may break here


def bare(text):
    return text.replace(BREAK, "").strip()


def breaks(text):
    """Mark where lines may break. Myanmar has no spaces between words: use the "|" marks, or find the words."""
    import burmese
    if "|" in text:
        return text.replace("|", BREAK)
    return re.sub(r"[\u1000-\u109f]+", lambda m: BREAK.join(burmese.units(m[0])), text)


def tokens(text, font, width):
    """Words. One that is wider than the whole line is split between syllables."""
    out = []
    for t in re.split(BREAK + r"|(?<=\s)", text):
        if font.getlength(t.strip()) > width:
            t = re.sub(r"((?<!\u1039)[\u1000-\u1021](?![\u103a\u1039\u1037])|[\u1023-\u102a\u103f\u104c-\u104f]"
                       r"|(?<![\u1040-\u1049])[\u1040-\u1049])", BREAK + "\\1", t)
        out += [x for x in t.split(BREAK) if x]
    return out


def wrap(text, font, width):
    lines, cur = [], []
    for t in tokens(text, font, width):
        if cur and font.getlength("".join(cur + [t]).rstrip()) > width:
            lines.append(BREAK.join(cur)); cur = [t]
        else:
            cur.append(t)
    return lines + ([BREAK.join(cur)] if "".join(cur).strip() else [])


def balance(lines, font, width):
    """Re-split a two-line caption evenly, preferring a real space to a mid-phrase break."""
    if len(lines) == 2:
        t, best = tokens(BREAK.join(lines), font, width), None
        for i in range(1, len(t)):
            a, b = "".join(t[:i]), "".join(t[i:])
            wa, wb = font.getlength(a.strip()), font.getlength(b.strip())
            if max(wa, wb) <= width:
                cost = abs(wa - wb) - (width * .35 if a.endswith(" ") else 0)
                if best is None or cost < best[0]:
                    best = (cost, [a.strip(), b.strip()])
        if best:
            return best[1]
    return [bare(x) for x in lines]


def out_time(keep, t):
    """Source time -> output time (clamped to the nearest kept moment)."""
    acc = 0
    for s, e in keep:
        if t < s:
            return acc
        if t <= e:
            return acc + t - s
        acc += e - s
    return acc


def caption_events(plan, keep, font, width):
    ev = []
    for c in plan["captions"]:
        lines = wrap(breaks(c["text"].replace("*", "")), font, width)
        if not lines:
            continue
        chunks = [balance(lines[i:i + 2], font, width) for i in range(0, len(lines), 2)]
        total, pos = sum(len("".join(x)) for x in chunks), 0
        words = c.get("words") or []
        chars = sum(len(w[2]) for w in words)

        def at(frac):
            # Use word timing where there is one, else spread evenly
            if 0 < frac < 1 and chars:
                n = 0
                for w in words:
                    n += len(w[2])
                    if n > frac * chars:
                        return w[0]
            return c["start"] + frac * (c["end"] - c["start"])
        for ch in chunks:
            a = at(pos / total); pos += len("".join(ch)); b = at(pos / total)
            a, b = out_time(keep, a), out_time(keep, b)
            if b - a > 0.08:                  # dropped when its speech was cut out
                ev.append([a, b, ch])
    for x, y in zip(ev, ev[1:]):
        x[1] = min(max(x[1], x[0] + .6), y[0]) if y[0] > x[0] else x[1]
    return ev


def stamp(t, sep="."):
    cs = max(0, round(t * (100 if sep == "." else 1000)))
    unit = 100 if sep == "." else 1000
    s, r = divmod(cs, unit)
    h, m, s = s // 3600, s // 60 % 60, s % 60
    return f"{h}:{m:02d}:{s:02d}.{r:02d}" if sep == "." else f"{h:02d}:{m:02d}:{s:02d},{r:03d}"


def load_font(px, family="Noto Sans Myanmar"):
    from PIL import ImageFont
    return ImageFont.truetype(font_file(family), px)


def ass_size(px, family):
    """libass sizes text by ascent+descent, which differs per font; convert from em size."""
    return round(px * sum(load_font(1000, family).getmetrics()) / 1000)


def build_ass(plan, keep, W, H, path, dur, bottom):
    st = plan["caption_style"]
    size = int(min(W, H) * 0.058 * st["size"])
    bgr = lambda c: "&H00" + c[4:6] + c[2:4] + c[0:2]

    def esc(ls, px):
        # Latin text gets its own font and size so it matches the Myanmar letters beside it
        t = r"\N".join(x.replace("{", "(").replace("}", ")").replace("\\", "/") for x in ls)
        lat = f"{{\\fnNoto Sans\\fs{ass_size(px * .92, 'Noto Sans')}}}"
        mm = f"{{\\fnNoto Sans Myanmar\\fs{ass_size(px, 'Noto Sans Myanmar')}}}"
        return re.sub(r"(?<!\\)[A-Za-z0-9][^\u1000-\u109f\\]*", lambda m: lat + m[0] + mm, t)
    # Bottom margin keeps text clear of the TikTok/Reels buttons on tall video
    mv = int(H * bottom)
    tsize = int(size * 1.35)
    style = lambda n, s, c, al, m: (f"Style: {n},Noto Sans Myanmar,{s},{bgr(c)},&H0,&H00101010,&H80000000,"
                                    f"-1,0,0,0,100,100,0,0,1,{max(2, s // 14)},{max(1, s // 30)},{al},60,60,{m},1")
    # Keep the title off the face: when the face is high, stack the title just above the captions
    ys = [f[2] for f in plan["faces"]]
    t_al, t_mv = 8, int(H * .07)
    if ys and np.median(ys) < .4:
        t_al, t_mv = 2, mv + int(2.1 * ass_size(size, "Noto Sans Myanmar"))
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 2\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,"
            "Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,"
            f"MarginR,MarginV,Encoding\n{style('Cap', ass_size(size, 'Noto Sans Myanmar'), st['color'], 2, mv)}\n"
            f"{style('Title', ass_size(tsize, 'Noto Sans Myanmar'), st['accent'], t_al, t_mv)}\n\n[Events]\n"
            "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    ev = caption_events(plan, keep, load_font(size), W * .84)
    rows = [f"Dialogue: 0,{stamp(a)},{stamp(b)},Cap,,0,0,0,,{{\\fad(60,40)}}{esc(ls, size)}" for a, b, ls in ev]
    if plan["title"].strip():
        tf = load_font(tsize)
        ls = balance(wrap(plan["title"].replace("|", ""), tf, W * .84), tf, W * .84)
        rows.append(f"Dialogue: 1,0:00:00.00,{stamp(min(plan['title_seconds'], dur))},Title,,0,0,0,,"
                    f"{{\\fad(200,300)}}{esc(ls, tsize)}")
    path.write_text(head + "\n".join(rows) + "\n")
    return ev


# ------------------------------------------------------------------ render

def crop_box(w, h, ar, cx, cy, z):
    """The part of the original picture that is shown: width, height, left, top."""
    cw, ch = (h * ar, h) if w / h > ar else (w, w / ar)
    cw, ch = int(cw / z) // 2 * 2, int(ch / z) // 2 * 2
    return cw, ch, int(np.clip(cx * w - cw / 2, 0, w - cw)), int(np.clip(cy * h - ch * .42, 0, h - ch))


def caption_bottom(plan, W, H):
    """Height of the captions above the bottom edge, lowered when they would cover the face."""
    st, motion = plan["caption_style"], plan.get("style") == "motion"
    if st.get("bottom"):
        return st["bottom"]                   # chosen by hand
    usual = (.2 if motion else .22) if H > W else (.06 if motion else .07)
    i = plan["info"]; w, h = i["width"], i["height"]
    faces = [f for f in plan["faces"] if len(f) > 3]        # older plans did not store the face height
    if not faces or abs(w / h / (W / H) - 1) > .02 and (not plan["crop_to_face"] or W / H > 2 * w / h):
        return usual
    cx, cy = np.median([f[1] for f in faces]), np.median([f[2] for f in faces])
    _, ch, _, y = crop_box(w, h, W / H, cx, cy, plan.get("zoom", 1))
    chin = np.percentile([((f[2] + f[3] * .5) * h - y) / ch for f in faces], 90)
    if motion:
        chin = .45 + (chin - .45) * 1.06      # the camera moves in a little
    two_lines = min(W, H) / 1080 * 230 * st["size"] / H
    lowest = .1 if H > W else .03             # below this the phone app's own buttons cover it
    best = round(float(np.clip(1 - chin - two_lines - .01, lowest, usual)), 3)
    if 1 - chin - two_lines < lowest:
        say(f"  WARNING: the face is so large that captions may touch the chin. Look at the check image; "
            f"a smaller caption_style.size than {st['size']} helps.")
    return best


def video_filter(plan, fmt, W, H, seg, idx):
    i = plan["info"]; w, h = i["width"], i["height"]
    f = []
    if i["hdr"]:
        f.append("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
                 "zscale=t=bt709:m=bt709:r=tv")
    f.append(f"fps={i['fps']}")
    if plan["gamma"] != 1:
        f.append(f"eq=gamma={plan['gamma']}:saturation=1.05")
    pre = ",".join(f)
    src_ar, ar = w / h, W / H
    if abs(src_ar / ar - 1) > .02 and (not plan["crop_to_face"] or ar > 2 * src_ar):
        # No clear person to follow: show everything over a blurred background
        return (f"{pre},split[a][b];[a]scale={W//4}:{H//4}:force_original_aspect_ratio=increase,"
                f"crop={W//4}:{H//4},gblur=12,eq=brightness=-0.12,scale={W}:{H}[bg];"
                f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p")
    cx, cy = .5, .5
    if plan["faces"]:
        near = [p for p in plan["faces"] if seg[0] - 1 <= p[0] <= seg[1] + 1] or \
               [min(plan["faces"], key=lambda p: abs(p[0] - sum(seg) / 2))]
        cx, cy = np.median([p[1] for p in near]), np.median([p[2] for p in near])
    z = plan.get("zoom", 1) * (1.08 if plan["punch_zoom"] and plan.get("style") != "motion" and idx % 2 else 1.0)   # hides jump cuts
    cw, ch, x, y = crop_box(w, h, ar, cx, cy, z)
    crisp = ",cas=0.4" if W > 1.3 * cw else ""             # enlarged footage looks soft
    return f"{pre},crop={cw}:{ch}:{x}:{y},scale={W}:{H}:flags=lanczos{crisp},setsar=1,format=yuv420p"


def build_audio(plan, frames, work, dur):
    """Cut on the same frame grid as the picture, so sound never drifts."""
    fps, x = plan["info"]["fps"], read_wav(work / "audio.wav")
    out, fade = [], int(SR * .008)
    for a, n in frames:
        s, ln = round(a * SR / fps), round(n * SR / fps)
        c = x[s:s + ln]; c = np.pad(c, (0, ln - len(c))).copy()
        r = np.linspace(0, 1, fade); c[:fade] *= r; c[-fade:] *= r[::-1]
        out.append(c)
    write_wav(work / "cut.wav", np.concatenate(out))
    voice = "highpass=f=80," + ("afftdn=nr=12:nf=-40," if plan["denoise"] else "") + \
            "acompressor=threshold=-20dB:ratio=2.5:attack=8:release=150:makeup=1.5"
    if plan["music"]:
        ff("-i", work / "cut.wav", "-stream_loop", -1, "-i", plan["music"], "-filter_complex",
           f"[0:a]{voice},aformat=channel_layouts=stereo,asplit[v][k];"
           f"[1:a]aresample={SR},aformat=channel_layouts=stereo,volume={plan['music_volume']},"
           f"afade=t=out:st={max(0, dur - 2)}:d=2[m];"
           "[m][k]sidechaincompress=threshold=0.02:ratio=6:attack=20:release=400[d];"
           "[v][d]amix=inputs=2:duration=first:normalize=0", "-t", f"{dur:.3f}", work / "mix.wav")
    else:
        ff("-i", work / "cut.wav", "-af", voice + ",aformat=channel_layouts=stereo", work / "mix.wav")
    err = ff("-i", work / "mix.wav", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-").stderr
    m = json.loads(err[err.rindex("{"):err.rindex("}") + 1])
    if m["input_i"] == "-inf" or float(m["input_i"]) < -65:
        return work / "mix.wav"               # silent recording
    ff("-i", work / "mix.wav", "-af",
       f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
       f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']},"
       f"aresample={SR}", work / "final.wav")
    return work / "final.wav"


def render(work, only=None):
    work = Path(work).resolve()
    plan = load_plan(work)
    info, src = plan["info"], plan["source"]
    need_space(work, info["duration"] * .03 + 1, "making the video")
    have = ffmpeg_filters()
    if info["hdr"] and "zscale" not in have:
        raise EditorError("This is an HDR video, and this FFmpeg cannot convert its colours.",
                          "On a Mac run `brew install ffmpeg-full`. On Linux run ./setup.sh.")
    if plan["style"] != "motion" and "ass" not in have:
        raise EditorError('This FFmpeg cannot draw the "simple" caption style.',
                          'On a Mac run `brew install ffmpeg-full`, or set "style": "motion" in plan.json.')
    notes = check_captions(plan, work)
    if notes:
        say(f"NOTE: {len(notes)} caption(s) need a look; see {work / 'review.txt'}")
    fps = info["fps"]
    last = 0; frames = []                      # (first frame, frame count) per kept part
    for s, e in sorted(plan["keep"]):
        a, b = max(last, round(s * fps)), round(min(e, info["duration"]) * fps)
        if b - a >= 3:
            frames.append((a, b - a)); last = b
    if not frames:
        raise EditorError("The plan cuts everything away.", 'Put at least one part back in "keep" in plan.json.')
    keep = [[a / fps, (a + n) / fps] for a, n in frames]
    dur = sum(n for _, n in frames) / fps
    audio = build_audio(plan, frames, work, dur) if info["has_audio"] else None
    outdir = ROOT / "output"; outdir.mkdir(exist_ok=True)
    name, ok = work.name, True
    for fmt in only or plan["formats"]:
        if fmt == "original":
            r = min(1, 1920 / max(info["width"], info["height"]))
            W, H = (int(v * r) // 2 * 2 for v in (info["width"], info["height"]))
        else:
            W, H = SIZES[fmt]
        parts = work / f"parts_{fmt}"; parts.mkdir(exist_ok=True)
        for old in parts.glob("*.mp4"):
            old.unlink()

        def seg(it):
            i, (a, n) = it
            ff("-ss", f"{a / fps:.4f}", "-i", src, "-filter_complex",
               f"[0:v:0]{video_filter(plan, fmt, W, H, keep[i], i)},tpad=stop_mode=clone:stop_duration=1[o]",
               "-map", "[o]", "-an", "-frames:v", n, "-c:v", "libx264", "-preset", "ultrafast", "-crf", 14,
               "-threads", 2, "-video_track_timescale", 90000, parts / f"{i:04d}.mp4", tries=2)
        with ThreadPoolExecutor(3) as ex:
            list(ex.map(seg, enumerate(frames)))
        say(f"{fmt}: cutting {len(frames)} parts...")
        (parts / "list.txt").write_text("".join(f"file '{i:04d}.mp4'\n" for i in range(len(frames))))
        ass = work / f"{fmt}.ass"
        bottom = caption_bottom(plan, W, H)
        ev = build_ass(plan, keep, W, H, ass, dur, bottom)
        # Made in the work folder and moved only when it passes the check: a failure never harms a finished video
        out, final = work / f"new_{fmt}.mp4", outdir / f"{name}_{fmt}.mp4"
        # Escaped twice: once for the filter's option, once for the filter graph
        p = str(ass).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
        p = re.sub(r"([\\'\[\],; ])", r"\\\1", p)
        if plan.get("style") == "motion":
            import motion
            motion.compose(parts / "list.txt", audio, out, plan, keep, W, H, fps, dur, work, bottom, out_time)
        else:
            fonts = re.sub(r"([\\'\[\],;: ])", r"\\\1", str(ROOT / "fonts"))
            ff("-f", "concat", "-safe", 0, "-i", parts / "list.txt", *(["-i", audio] if audio else []),
               "-vf", f"ass={p}:fontsdir={fonts}", "-map", "0:v", *(["-map", "1:a", "-c:a", "aac", "-b:a", "192k"] if audio else []),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", 20, "-pix_fmt", "yuv420p", "-r", fps,
               "-t", f"{dur:.4f}", "-movflags", "+faststart", out)
        good = check(out, dur, W, H, bool(audio), work / f"check_{fmt}.jpg", final.name)
        ok &= good
        if not good:
            continue                          # everything stays in work/ for inspection
        os.replace(out, final)
        for old in parts.glob("*.mp4"):
            old.unlink()
        if ev:
            save(outdir / f"{name}.srt", "".join(
                f"{i}\n{stamp(a, ',')} --> {stamp(b, ',')}\n" + "\n".join(ls) + "\n\n"
                for i, (a, b, ls) in enumerate(ev, 1)))
    if not ok:
        raise EditorError("The finished video did not pass the quality check (see BAD above).",
                          f"The new file and all parts are kept in {work}; earlier finished videos were not changed. Run the same render command again.")
    if plan["thumbnail_at"] is not None:
        t = plan["thumbnail_at"]
    else:
        t = plan["faces"][0][0] if plan["faces"] else sum(keep[0]) / 2
    if plan["title"].strip() and plan["thumbnail_at"] is None:
        src, t = outdir / f"{name}_{(only or plan['formats'])[0]}.mp4", min(.8, dur / 2)   # shows the title
    ff("-ss", f"{t:.3f}", "-i", src, "-frames:v", 1, "-update", 1, "-q:v", 2, outdir / f"{name}_thumbnail.jpg")
    say(f"Finished: {outdir}")


DEFAULTS = {"formats": ["vertical"], "style": "motion", "title": "", "title_seconds": 3, "captions": [], "zoom": 1.0,
            "focus": [], "punch_zoom": False, "crop_to_face": False, "faces": [], "gamma": 1, "denoise": True,
            "music": None, "music_volume": .18, "thumbnail_at": None}
LOOK = {"size": 1.0, "color": "FFFFFF", "accent": "FFD400", "bottom": None}


def load_plan(work):
    """Read plan.json, find the video again if the project was moved, and explain mistakes in it."""
    f = work / "plan.json"
    if not f.exists():
        done = ", ".join(sorted(p.parent.name for p in (ROOT / "work").glob("*/plan.json"))) or "nothing yet"
        raise EditorError(f"There is no plan in {work}", f"Run `python3 editor.py analyze <video>` first. Already analyzed: {done}")
    try:
        plan = json.loads(f.read_text(encoding="utf-8"))
    except ValueError as e:
        raise EditorError(f"plan.json has a typing mistake: {e}", f"Correct that line in {f}, often a missing comma or quote.") from None
    try:
        plan = {**DEFAULTS, **plan}; plan["caption_style"] = {**LOOK, **plan.get("caption_style", {})}
        {k: plan["info"][k] for k in ("width", "height", "fps", "duration", "has_audio", "hdr")}
        for s, e in plan["keep"]:
            if not 0 <= s < e:
                raise EditorError(f'"keep" in plan.json has an impossible part: {s} to {e} seconds.', "Each part is [start, end], with start first.")
        for i, c in enumerate(plan["captions"], 1):
            if not isinstance(c["text"], str) or not c["start"] < c["end"]:
                raise EditorError(f"Caption {i} in plan.json has impossible times: {c['start']} to {c['end']}.", "The start must come before the end.")
        for x in plan["formats"]:
            if x not in (*SIZES, "original"):
                raise EditorError(f'Unknown format "{x}" in plan.json.', f"Use: {', '.join([*SIZES, 'original'])}.")
    except (KeyError, TypeError, ValueError) as e:
        raise EditorError(f"plan.json is incomplete or has a wrong value ({type(e).__name__}: {e}).", f"Correct it in {f}, or run analyze again; the old plan is kept as a copy.") from None
    if not Path(plan["source"]).is_file():
        here = ROOT / "raw" / Path(plan["source"]).name
        if not here.is_file():
            raise EditorError(f"The original video is missing: {plan['source']}", f"Put {here.name} back in {here.parent}, then run the same command.")
        log(f"source moved: using {here}"); plan["source"] = str(here)
    if plan["music"] and not Path(plan["music"]).is_file():
        here = ROOT / "music" / Path(plan["music"]).name
        if not here.is_file():
            raise EditorError(f"The music file is missing: {plan['music']}", 'Put it in music/, or set "music": null in plan.json.')
        plan["music"] = str(here)
    return plan


def check_captions(plan, work):
    """Everything about the captions a person should look at. Also written to work/<name>/review.txt."""
    import burmese
    from difflib import SequenceMatcher
    lf = work / "letters.json"
    letters = json.loads(lf.read_text(encoding="utf-8")) if lf.exists() else []
    notes = []
    for i, c in enumerate(plan["captions"]):
        text, why = re.sub(r"[|*]", "", c["text"]), []
        if c.get("review"):
            why.append("speech unclear" + (f", least sure of: {' '.join(c['unsure'])}" if c.get("unsure") else ""))
        why += burmese.problems(text)
        if i and c["start"] < plan["captions"][i - 1]["end"] - .05:
            why.append("starts before the caption above ends")
        heard = "".join(x[0] for x in letters if c["start"] - .15 <= x[1] <= c["end"] + .1)
        mine = re.sub(r"[^\u1000-\u109f]", "", text)
        if letters and len(mine) > 7 and SequenceMatcher(None, mine, heard, autojunk=False).ratio() < .4:
            why.append(f"very different from what was heard ({heard or 'nothing'}); make sure these words were really said")
        if why:
            notes.append(f"{c['start']:.1f}-{c['end']:.1f}s  {text}\n    " + "\n    ".join(why))
    save(work / "review.txt", "\n".join(notes) + "\n" if notes else "Nothing to review.\n")
    return notes


def check(out, dur, W, H, audio, sheet, name):
    d = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", out]).stdout)["streams"]
    v = next(s for s in d if s["codec_type"] == "video")
    a = next((s for s in d if s["codec_type"] == "audio"), None)
    err = ff("-i", out, "-vf", "blackdetect=d=0.5:pix_th=0.05",
             *(["-af", "ebur128=peak=true"] if audio else []), "-f", "null", "-").stderr
    ff("-i", out, "-vf", f"fps={16 / dur:.6f},scale=-2:360,tile=8x2", "-frames:v", 1, "-update", 1, sheet)
    bad = []
    if abs(float(v["duration"]) - dur) > .1: bad.append(f"picture {v['duration']}s, expected {dur:.2f}s")
    if (v["width"], v["height"]) != (W, H): bad.append("wrong size")
    if audio and (not a or abs(float(a["duration"]) - float(v["duration"])) > .1): bad.append("sound/picture length differ")
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    black = err.count("black_start")
    say(f"{name}: {W}x{H} {dur:.1f}s {out.stat().st_size / 1e6:.1f}MB loudness {lufs[-1] if lufs else '-'} LUFS "
          f"black parts {black} -> {'OK' if not bad else 'BAD: ' + ', '.join(bad)} | look at {sheet}")
    return not bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["analyze", "render", "auto", "captions", "doctor"])
    ap.add_argument("path", nargs="?")
    ap.add_argument("--full", action="store_true", help="doctor: also verify the contents of the downloaded models")
    ap.add_argument("--lang", help="spoken language, e.g. my, en, th (default: detect)")
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--formats", nargs="+", choices=[*SIZES, "original"])
    a = ap.parse_args()
    if a.command != "doctor" and not a.path:
        ap.error(f"{a.command} needs a {'video file' if a.command in ('analyze', 'auto') else 'work folder, such as work/myvideo'}")

    def job():
        if a.command == "doctor":
            from doctor import doctor
            sys.exit(0 if doctor(a.full) else 1)
        elif a.command == "render":
            render(a.path, a.formats)
        elif a.command == "captions":
            w = Path(a.path).resolve(); notes = check_captions(load_plan(w), w)
            say("\n".join(notes) or "Nothing to review.")
        else:
            w = analyze(a.path, a.lang, a.model, a.formats)
            if a.command == "auto":
                render(w)
    start_log(f"{a.command}-{Path(a.path).stem if a.path else ''}")
    guard(job)
