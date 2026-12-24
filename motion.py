"""Motion style: moving camera, word-by-word captions, animated title and pop-up graphics."""
import json, os, re, shutil, subprocess
from pathlib import Path

import cv2
import numpy as np

from effects import Matte, add_sfx
from support import EditorError, SETUP, explain, font_file, log, need_space, say

HERE = Path(__file__).resolve().parent


def split_words(text):
    """Words split at spaces or "|" (a break that is not shown). *word* is emphasised."""
    out = []
    for part in text.split(" "):
        for i, w in enumerate(x for x in part.split("|") if x):
            out.append({"t": w.replace("*", ""), "em": "*" in w, "tight": False, "glue": i > 0})
    for a, b in zip(out, out[1:]):
        if b["glue"]:
            a["tight"] = b["tight"] = True
    return out


def heard_times(text_words, start, end, letters):
    """Start time of each word: match the corrected spelling to the letters that were heard."""
    from difflib import SequenceMatcher
    near = [x for x in letters if start - .15 <= x[1] <= end + .1]
    text = "".join(w["t"] for w in text_words)
    if len(near) < 3:
        return None
    m = SequenceMatcher(None, text, "".join(x[0][0] for x in near), autojunk=False)
    pts = [(0, near[0][1])] + [(a + k, near[b + k][1]) for a, b, n in m.get_matching_blocks() if n >= 2 for k in range(n)]
    pts.append((len(text), max(near[-1][1] + .08, pts[-1][1])))
    if len(pts) < 2 + .3 * len(text):         # too little in common to trust
        return None
    xs, ys = zip(*sorted(dict(pts).items()))
    out, pos = [], 0
    for w in text_words:
        out.append(float(np.interp(pos, xs, np.maximum.accumulate(ys)))); pos += len(w["t"])
    return out


def fitter(W, H, size):
    """Returns lines(words): how many lines overlay.js will need for these words (same sizes as there)."""
    from PIL import ImageFont
    u = min(W, H) / 1080
    fonts = [ImageFont.truetype(font_file(f), 200) for f in ("Noto Sans Myanmar", "Noto Sans")]
    known = {}

    def width(w):
        k = (w["t"], w["tight"])
        if k not in known:
            px = sum(fonts[0 if re.match(r"[\u1000-\u109f]", r) else 1].getlength(r)
                     for r in re.findall(r"[\u1000-\u109f]+|[^\u1000-\u109f]+", w["t"]))
            known[k] = px / 200 * 64 * u * size + (16 if w["tight"] else 30) * u
        return known[k]

    def lines(ws):
        n, x = 1, 0
        for w in ws:
            if x and x + width(w) > W * .9:
                n += 1; x = 0
            x += width(w)
        return n
    return lines


def caption_data(plan, keep, out_time, letters=(), max_chars=46, lines=lambda ws: 1):
    caps = []
    for c in plan["captions"]:
        ws = split_words(c["text"])
        n = sum(len(w["t"]) for w in ws)
        if not n:
            continue
        timed = c.get("words") or []
        exact = len(timed) == len(ws)         # untouched speech-to-text words keep their own times
        heard = None if exact else heard_times(ws, c["start"], c["end"], letters)
        pos = 0
        for k, w in enumerate(ws):
            a = c["start"] + (c["end"] - c["start"]) * pos / n; pos += len(w["t"])
            w["a"] = timed[k][0] if exact else heard[k] if heard else a
        groups, size = [[]], 0
        for w in ws:
            if size and (size + len(w["t"]) > max_chars or lines(groups[-1] + [w]) > 2):
                groups.append([]); size = 0
            groups[-1].append(w); size += len(w["t"])
        for g, nxt in zip(groups, groups[1:] + [None]):
            end = nxt[0]["a"] if nxt else c["end"]
            for w, x in zip(g, g[1:] + [None]):
                w["b"] = out_time(keep, x["a"] if x else end)
            for w in g:
                w["a"] = out_time(keep, w["a"])
            if g[-1]["b"] - g[0]["a"] > .08:
                caps.append({"a": g[0]["a"], "b": g[-1]["b"], "words": g})
    for x, y in zip(caps, caps[1:]):          # no flicker in tiny gaps, no overlap
        if y["a"] - x["b"] < .35:
            x["b"] = y["a"]
    return caps


def camera(plan, keep, out_time, frames, fps):
    """Zoom per frame: a slow push in, with quick moves at the planned moments."""
    z = np.ones(frames)
    keys = sorted((out_time(keep, t), v) for t, v in plan.get("camera", []))
    if not keys:                              # default: alternate at every cut
        acc = 0
        for i, (a, b) in enumerate(keep):
            keys.append((acc, 1.08 if i % 2 else 1.0)); acc += b - a
    ts = np.arange(frames) / fps
    for i, (t, v) in enumerate(keys):
        prev = keys[i - 1][1] if i else v
        p = np.clip((ts - t) / .3, 0, 1); p = 1 - (1 - p) ** 3
        after = ts >= t
        end = keys[i + 1][0] if i + 1 < len(keys) else frames / fps
        drift = .035 * np.clip((ts - t) / max(end - t, .1), 0, 1)
        start = z[max(0, int(np.ceil(t * fps)) - 1)] if i else prev
        z[after] = (start + (v - start) * p + drift)[after]
    return z


def sfx_cues(plan, keep, out_time, title, stickers, behind):
    c = [(.05 + .13 * i, "whoosh" if i == 0 else "pop", .8) for i in range(len(title))]
    for s in stickers:
        c += [(r["a"], "tick", .8) for r in s["list"]] if "list" in s else [(s["a"], "pop", .7)]
    c += [(g["a"] + .08, "thump", 1.2) for g in behind]
    keys = plan.get("camera", [])
    c += [(out_time(keep, t) + .08, "whoosh", .45) for (_, p), (t, v) in zip(keys, keys[1:]) if abs(v - p) >= .08]
    return c


def draw_overlay(work, d, n):
    """Four browsers draw the frames. One that fails is started once more before giving up."""
    todo = range(4)
    for attempt in (1, 2):
        ps = []
        for i in todo:
            f = open(work / f"overlay{i}.err", "w+", encoding="utf-8", errors="replace")
            try:
                ps.append((i, f, subprocess.Popen(["node", HERE / "overlay.js", work / "overlay.json", d, str(i), "4"],
                                                  stdout=f, stderr=f)))
            except FileNotFoundError:
                raise EditorError("Node.js is not installed, so captions cannot be drawn.", SETUP) from None
        bad, why = [], ""
        for i, f, p in ps:
            if p.wait() or any(not (d / f"{k:05d}.png").exists() for k in range(i, n, 4)):
                f.seek(0); why = f.read(); bad.append(i); log(f"caption drawing part {i}, attempt {attempt}: exit {p.returncode}\n{why}")
            f.close(); os.unlink(f.name)
        if not bad:
            return
        todo = bad
    if "Cannot find module" in why or "Executable doesn't exist" in why:
        raise EditorError("The browser that draws captions is not installed.", SETUP, why)
    raise EditorError("The captions could not be drawn.", "Close other programs and run the same render command again. "
                      "If it fails again, run `python3 editor.py doctor`.", why)


def compose(parts_list, audio, out, plan, keep, W, H, fps, dur, work, bottom, out_time):
    n = round(dur * fps)
    lf = work / "letters.json"
    letters = json.loads(lf.read_text()) if lf.exists() else []
    title = [x for x in plan["title"].split("|") if x.strip()]
    stickers = []
    for s in plan.get("stickers", []):
        s = json.loads(json.dumps(s)); s["a"], s["b"] = out_time(keep, s["start"]), out_time(keep, s["end"])
        for r in s.get("list", []):
            r["a"] = out_time(keep, r["start"])
        stickers.append(s)
    behind = [{"text": g["text"], "y": g.get("y", .1), "max": g.get("max", .5),
               "a": out_time(keep, g["start"]), "b": out_time(keep, g["end"])} for g in plan.get("behind", [])]
    focus = [(out_time(keep, a), out_time(keep, b)) for a, b in (plan["focus"] if isinstance(plan.get("focus"), list) else [])]
    portrait = plan.get("focus") == "all"     # same soft background from first frame to last
    cuts, acc = set(), 0
    for a, b in keep:
        cuts.add(round(acc * fps)); acc += b - a
    if plan.get("sfx", 1):
        audio = add_sfx(audio, sfx_cues(plan, keep, out_time, title, stickers, behind), dur, work / "with_sfx.wav",
                        plan.get("sfx", 1))
    st = plan["caption_style"]
    data = {"W": W, "H": H, "fps": fps, "frames": n, "size": st["size"], "accent": "#" + st["accent"],
            "bottom": bottom,
            "title": {"lines": title, "b": plan["title_seconds"]},
            "caps": caption_data(plan, keep, out_time, letters, lines=fitter(W, H, st["size"])), "stickers": stickers, "behind": behind}
    d = work / "overlay"; shutil.rmtree(d, ignore_errors=True); d.mkdir()
    (work / "overlay.json").write_text(json.dumps(data, ensure_ascii=False))
    need_space(d, n * .45e-3 + .5, "the caption pictures")
    say(f"  Drawing captions ({n} frames)...")
    draw_overlay(work, d, n)
    say("  Building the picture...")
    zoom = camera(plan, keep, out_time, n, fps)
    cx, cy = plan.get("camera_center", [.5, .45])
    errs = [open(work / f"{x}.err", "w+", encoding="utf-8", errors="replace") for x in ("read", "write")]
    rd = subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-f", "concat", "-safe", "0", "-i", parts_list,
                           "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, stderr=errs[0])
    wr = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                           "-r", str(fps), "-i", "-", *(["-i", audio, "-c:a", "aac", "-b:a", "192k"] if audio else []),
                           "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-colorspace", "bt709",
                           "-color_primaries", "bt709", "-color_trc", "bt709", "-c:v", "libx264", "-preset", "veryfast",
                           "-crf", "20", "-t", f"{dur:.4f}", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE, stderr=errs[1])

    def fail(p, f, what):
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait()
        f.seek(0); err = f.read()
        for q in (rd, wr):
            q.kill()
        e = explain(p.args, p.returncode, err)
        return EditorError(f"{what} {e.what}", e.fix, e.detail)
    matte, rested = (Matte() if behind or focus or portrait else None), True
    for i in range(n):
        buf = rd.stdout.read(W * H * 3)
        if len(buf) == W * H * 3:
            im = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        elif i < n - 3:                       # a frame or two short at the very end is normal
            raise fail(rd, errs[0], f"The picture stopped early, at {i / fps:.1f} of {dur:.1f} seconds.")
        z = zoom[i]
        z0 = zoom[i - 1] if i else z
        fast = abs(z - z0) > .004             # real motion blur while the camera moves quickly
        base, alpha, t = im, None, i / fps
        amount = max([min(1, (t - a) / .35, (b - t) / .35) for a, b in focus if a <= t < b] + [0])
        amount = 1 if portrait else max(0, amount)
        back = d / f"b{i:05d}.png"
        soon = portrait or any(g["a"] - .3 <= t < g["b"] for g in behind) or any(a - .3 <= t < b for a, b in focus)
        if soon:
            if rested or i in cuts:           # new shot: forget the old outline, settle on this one
                matte.reset(); rested = False
                matte(im); matte(im)
            alpha = matte(im)[..., None]
            if amount > 0:                    # background out of focus, person sharp
                sm = cv2.resize(im, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
                al = cv2.resize(alpha, (W // 4, H // 4), interpolation=cv2.INTER_AREA)[..., None]
                k = (0, 0); sg = 1 + 5 * amount
                num = cv2.GaussianBlur(sm * (1 - al), k, sg); den = cv2.GaussianBlur(1 - al, k, sg)[..., None]
                bg = cv2.resize(num / np.maximum(den, .02), (W, H)) * (1 - .08 * amount)
                w1 = alpha + (1 - alpha) * (1 - min(1, amount * 3))
                base = np.clip(im * w1 + bg * (1 - w1), 0, 255).astype(np.uint8)
        else:
            rested = True

        def warp(src, z=z):
            M = np.float32([[z, 0, cx * W * (1 - z)], [0, z, cy * H * (1 - z)]])
            return cv2.warpAffine(src, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        if fast:
            fr = np.mean([warp(base, z0 + (z - z0) * q).astype(np.float32) for q in (.4, .6, .8, 1)], 0).astype(np.uint8)
        else:
            fr = warp(base)
        if back.exists() and alpha is not None:
            o = cv2.imread(str(back), cv2.IMREAD_UNCHANGED).astype(np.float32)
            a = o[:, :, 3:] / 255 * (1 - np.clip(warp(alpha), 0, 1)[..., None])
            fr = (o[:, :, :3] * a + fr * (1 - a) + .5).astype(np.uint8)
        ov = cv2.imread(str(d / f"{i:05d}.png"), cv2.IMREAD_UNCHANGED)
        if ov is None or ov.shape[2] != 4:
            raise EditorError(f"Caption picture {i} is damaged.", "Run the same render command again.")
        x, y, w, h = cv2.boundingRect(ov[:, :, 3])
        if w:
            o = ov[y:y + h, x:x + w]; al = o[:, :, 3:].astype(np.float32) / 255
            r = fr[y:y + h, x:x + w]
            fr[y:y + h, x:x + w] = (o[:, :, :3] * al + r * (1 - al) + .5).astype(np.uint8)
        try:
            wr.stdin.write(fr.tobytes())
        except OSError:                       # the writer has stopped; its own message says why
            wr.wait(); raise fail(wr, errs[1], "Writing the video stopped.") from None
    try:
        wr.stdin.close()
    except OSError:
        pass
    rd.stdout.close(); rd.wait()
    if wr.wait():
        raise fail(wr, errs[1], "Writing the video failed.")
    for f in errs:
        f.close(); os.unlink(f.name)
    shutil.rmtree(d)
