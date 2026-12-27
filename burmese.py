"""Burmese speech to caption text: hearing, careful spelling correction, word breaks, checks.

The order is: sound -> letters with times and certainty -> spelling fixed only where the sound also
supports a real word -> words -> captions. What was heard is always kept next to what was changed.
"""
import gzip, math, re, unicodedata
from functools import lru_cache

import numpy as np

from support import CACHE, ROOT, EditorError, download, log, memory_gb, run, say, sha256

HOST = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
MODELS = {                                    # Meta's Omnilingual speech models (Apache 2.0)
    "large": {"name": "sherpa-onnx-omnilingual-asr-1600-languages-1B-ctc-v2-int8-2026-02-05", "size": 787296506,
              "sha": "f4deae6e6cbf4ca785b89eaa3836156581208bf977ea2e6d7ae84d7efcfc3a40", "model_size": 1032239439,
              "model_sha": "8af72da192fc2c8567c328d4f8059bdf47f182a0369077893c295ef39740c637",
              "tokens_sha": "7d99997ef207ff14c2cfe825f2aa037528ea250113cc3c6392bfe49326884ba6"},
    "small": {"name": "sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-int8-2025-11-12", "size": 292571207,
              "sha": "cdcd0559c7c73efed54209a926e321afc914d046c5fdbf3665f00dc78180e5ed", "model_size": 365352120,
              "model_sha": "e7c4e54ee4c4c47829cc6667d5d00ed8ea7bef1dcfeef0fce766f77752a2726c",
              "tokens_sha": "a7a044c52cb29cbe8b0dc1953e92cefd4ca16b0ed968177b6beab21f9a7d0b31"}}
SURE = .8                                     # below this a quarter or more of the letters are wrong: keep them and ask for a check
FRAME = .02                                   # the model answers 50 times per second
MY = r"\u1000-\u109f"


# ------------------------------------------------------------------ text

def normalize(text):
    """One correct Unicode spelling for letters that look the same but are stored differently."""
    t = unicodedata.normalize("NFC", re.sub("[\u200b\u2060\ufeff\u00ad]", "", text))
    t = re.sub("\u1036([\u102f\u1030])", "\\1\u1036", t)                       # ုံ, not ံု
    t = re.sub("\u1025\u103a", "\u1009\u103a", t)                                # ဉ် written with the vowel ဥ
    t = t.replace("\u1025\u102e", "\u1026")                                       # ဦ
    # the digit zero typed for the letter ဝ: next to letters or signs, and not part of a number
    t = re.sub("(?<![\u1040-\u1049.,])\u1040(?=[\u1000-\u103e])|(?<=[\u1000-\u103f])\u1040(?![\u1040-\u1049])", "\u101d", t)
    t = re.sub("([\u102b-\u103e])\\1+", "\\1", t)                               # the same mark twice
    t = re.sub(r"\s+([။၊])", r"\1", re.sub(r"([။၊])\1+", r"\1", t))               # punctuation
    return re.sub(r"([။၊])(?=[^\s။၊])", r"\1 ", re.sub(r"[ \t]+", " ", t)).strip()


def zawgyi(text):
    """Text typed with the old Zawgyi font: it shows as wrong letters in every modern program."""
    return bool(re.search(f"(?:^|[^{MY}])[\u1031\u103b\u107e-\u1084][\u1000-\u1021]"
                          "|\u1039(?![\u1000-\u1021])|[\u1060-\u1064\u1066-\u106d\u1070-\u1074\u1085-\u1097]", text))


_C, _END = "[\u1000-\u1021]", "\u1037?\u103a[\u1037\u1038]*"
_V = "\u1031?[\u102d-\u1030\u1032]*(?:[\u102b\u102c]\u1037?\u103a?)?[\u1036-\u1038]*"
SYLLABLE = re.compile(f"(?:(?:{_C}|[\u103f\u1023-\u102a\u104e])(?:\u1039{_C})*[\u103b-\u103e]*{_V}"
                      # closing consonants, with stacked letters and the forms ကျွန်ုပ် and ယောက်ျား
                      f"(?:{_C}[\u103b-\u103e]*{_END}(?:\u1039{_C}[\u103b-\u103e]*{_V}|\u102f{_C}{_END}|[\u103b-\u103e]+{_V})?)*"
                      "|[\u1040-\u1049\u104a-\u104f])")


def broken(text):
    """Parts that are not possible Burmese syllables, such as a vowel sign with no letter."""
    return re.findall(f"[{MY}]+", SYLLABLE.sub(" ", text))


def problems(text):
    out = []
    if zawgyi(text):
        out.append("looks like old Zawgyi text; type it again in Unicode")
    elif broken(text):
        out.append(f"has an impossible letter combination near '{broken(text)[0]}'")
    if "\ufffd" in text:
        out.append("has a damaged character")
    return out


@lru_cache(1)
def lexicon():
    with gzip.open(ROOT / "data" / "burmese_words.txt.gz", "rt", encoding="utf-8") as f:
        words = {w: int(c) for w, c in (x.rstrip("\n").split("\t") for x in f)}
    total = sum(words.values())
    return {w: math.log(c / total) for w, c in words.items()}, max(map(len, words))


@lru_cache(50000)
def words(text):
    """The most likely split into dictionary words: (how natural it is, [words])."""
    lex, longest = lexicon()
    n = len(text); best, back = [0.] + [-1e9] * n, [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(max(0, j - longest), j):
            s = lex.get(text[i:j])
            if s is None:
                if j - i > 8: continue
                s = -13 - 4.5 * (j - i)       # an unknown word is possible, but costs a lot
            if best[i] + s > best[j]:
                best[j], back[j] = best[i] + s, i
    out = []
    while n:
        out.append(text[back[n]:n]); n = back[n]
    return best[-1], out[::-1]


def syllables(text):
    return len(re.findall("(?<!\u1039)[\u1000-\u1021](?!\u1037?[\u103a\u1039])|[\u1023-\u102a\u103f]", text))


# Endings that belong to the word before them
ENDINGS = set("""တယ် ပါတယ် တဲ့ တဲ့အခါ ဘူး ပါဘူး မယ် ပါမယ် မလား လား လဲ လေ နော် ပါ ပြီ ပါပြီ ဖို့ လို့ ရင် တော့ တော့လည်း လည်း ပဲ ပဲလေ ကို က
မှာ မှ တောင် တွေ များ နဲ့ ရဲ့ ထဲ ထဲမှာ ကြ ခဲ့ တာ တာတွေ တာပါ တာပဲ တာကို သည် သော ၏ ၍ နှင့် ဖြင့် အား တွင် သို့ မှု ကြောင့် အတွက် ရော စေ
လိုက် ပေး ပေးပါ နေ နိုင် ချင် ရုံ မျိုး ကြီး လေး ရ ဆို ဆိုရင်""".split())


def units(text):
    """Groups of whole words, about two to five syllables: what lights up together, and where a line may break."""
    out = []
    for part in re.findall(f"[{MY}]+|[^{MY}\\s]+", text):
        if not re.match(f"[{MY}]", part):
            out.append(part); continue
        fresh, ended, join = True, False, False
        for w in words(part)[1]:
            end = w in ENDINGS
            size = 0 if fresh else syllables(out[-1]) + syllables(w)
            # A word cannot start with a sign that belongs to the letter before it
            sign = re.match("[\u102b-\u103e]|[\u1000-\u1021]\u1037?[\u103a\u1039]", w)
            if not fresh and (sign or join or end and size <= 5 or not ended and size <= 3 and w[0] != "\u1019"):
                out[-1] += w
            else:
                out.append(w)
            fresh, ended, join = False, end, w == "\u1019"      # မ ("not") belongs to the word after it
    return out


# ------------------------------------------------------------------ hearing

def model_dir(kind):
    return CACHE / "omnilingual" / MODELS[kind]["name"]


def model_verified(kind, d=None):
    """Both files are exactly the known ones. A right size alone proves nothing."""
    m, d = MODELS[kind], d or model_dir(kind)
    f, t = d / "model.int8.onnx", d / "tokens.txt"
    return (t.is_file() and sha256(t) == m["tokens_sha"]
            and f.is_file() and f.stat().st_size == m["model_size"] and sha256(f) == m["model_sha"])


def get_model(kind):
    """Download once, unpack to a temporary folder, and use it only when it is complete and exactly the known one."""
    m, d = MODELS[kind], model_dir(kind)
    if model_verified(kind):
        return d
    import shutil, tarfile
    if d.exists():
        log(f"{d} is incomplete or changed; fetching it again")
    pack = download(f"{HOST}{m['name']}.tar.bz2", d.parent / f"{kind}.tar.bz2", m["sha"], m["size"], "the Burmese speech model")
    say("Unpacking the Burmese speech model...")
    tmp = d.parent / f"unpack-{kind}"; shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir()
    try:
        with tarfile.open(pack) as t:         # only the two files that are used, never other paths
            for x in ("model.int8.onnx", "tokens.txt"):
                src = t.extractfile(f"{m['name']}/{x}")
                with open(tmp / x, "wb") as out:
                    shutil.copyfileobj(src, out, 1 << 20)
        if not model_verified(kind, tmp):
            raise EditorError("The Burmese speech model is damaged after unpacking.", "Check the free disk space, then run the same command again.")
        if d.exists():
            shutil.rmtree(d)                  # only now that its replacement is ready
        tmp.rename(d)
    except OSError as e:
        raise EditorError("The Burmese speech model could not be unpacked.", "Check that there is 2 GB of free disk space, then run the same command again.", repr(e)) from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    pack.unlink()
    return d


class Hearing:
    def __init__(self):
        import onnxruntime as ort
        # The large model makes about a third fewer mistakes but needs more memory
        kind = "large" if not memory_gb() or memory_gb() >= 7 else "small"
        try:
            d = get_model(kind)
        except EditorError:
            if kind == "small" or not model_verified("small"):
                raise
            say("WARNING: the better Burmese model is not available; using the smaller one that is already here.")
            d = model_dir("small")
        o = ort.SessionOptions(); o.intra_op_num_threads = 4
        self.net = ort.InferenceSession(str(d / "model.int8.onnx"), o, providers=["CPUExecutionProvider"])
        self.letters = [x.rstrip("\n").rsplit(" ", 1)[0] for x in (d / "tokens.txt").read_text(encoding="utf-8").split("\n") if x]

    def __call__(self, x):
        """The 20 most likely letters for every moment, with their log-probabilities."""
        x = (x - x.mean()) / np.sqrt(x.var() + 1e-5)
        p = self.net.run(None, {"x": x[None].astype(np.float32)})[0][0]
        top = p.max(-1, keepdims=True)
        p = p - top - np.log(np.exp(p - top).sum(-1, keepdims=True))
        i = np.argpartition(-p, 20, 1)[:, :20]; i = np.take_along_axis(i, np.argsort(-np.take_along_axis(p, i, 1), 1), 1)
        return i, np.take_along_axis(p, i, 1)


def spoken_parts(best, space=4):
    """Stretches between the spaces the model hears: [first frame, end frame]."""
    out, cur = [], None
    for t, i in enumerate(best):
        if i == space:
            if cur: out.append(cur)
            cur = None
        elif i > space:
            cur = [cur[0] if cur else max(0, t - 1), t + 2]
    return out + ([cur] if cur else [])


def alternatives(ids, logp, letters, width=40, top=8, floor=-7):
    """What else the same sound could spell: {text: log-probability} (CTC prefix beam search)."""
    none = -1e9

    def add(a, b):
        return b if a < -1e8 else a if b < -1e8 else max(a, b) + math.log1p(math.exp(-abs(a - b)))
    beam = {"": (0., none)}                   # text -> (ends in a gap, ends in a letter)
    for t in range(len(ids)):
        new = {}

        def put(text, gap, letter):
            a, b = new.get(text, (none, none)); new[text] = (add(a, gap), add(b, letter))
        for text, (gap, letter) in beam.items():
            both = add(gap, letter)
            for i, p in zip(ids[t][:top].tolist(), logp[t][:top].tolist()):
                if p < floor:
                    break
                if i <= 4:
                    put(text, both + p, none)
                elif text.endswith(letters[i]):
                    put(text, none, letter + p); put(text + letters[i], none, gap + p)
                else:
                    put(text + letters[i], none, both + p)
        beam = dict(sorted(new.items(), key=lambda x: -add(*x[1]))[:width])
    out = {}
    for text, v in beam.items():
        text = normalize(text); out[text] = add(out.get(text, none), add(*v))
    return out


# How strongly real words count against the sound, and how much less likely the sound may make a correction.
# Tried on half of 89 recorded sentences and confirmed on the other half. Stronger settings make slightly
# fewer mistakes there, but change more words that were right (see PROJECT_STATE.md).
WORD_WEIGHT, MARGIN = .1, 2


def certainty(ids, logp):
    """0-1: the average probability of the letters that were heard."""
    p, last = [], -1
    for i, v in zip(ids[:, 0].tolist(), logp[:, 0].tolist()):
        if i > 4:
            if i == last: p[-1] = max(p[-1], v)
            else: p.append(v)
        last = i
    return math.exp(sum(p) / len(p)) if p else 0.


def spell(ids, logp, letters):
    """(what was heard, best spelling). They differ only where the sound itself also allows the correction."""
    heard, last = "", -1
    for i in ids[:, 0].tolist():
        if i != last and i > 4:
            heard += letters[i]
        last = i
    heard = normalize(heard)
    if not re.search(f"[{MY}]", heard) or certainty(ids, logp) < SURE:
        return heard, heard                   # unclear sound: never guess
    options = alternatives(ids, logp, letters)
    if not options:
        return heard, heard
    best = max(options.values())
    pick = max((t for t, p in options.items() if t and p > best - MARGIN),
               key=lambda t: options[t] + WORD_WEIGHT * words(t)[0], default=heard)
    return heard, heard if problems(pick) and not problems(heard) else pick


FINAL = {"တယ်", "ပါတယ်", "ဘူး", "ပါဘူး", "မယ်", "ပါမယ်", "လား", "မလား", "လဲ", "မလဲ", "ပြီ", "ပါပြီ"}   # can end a sentence


def caption_text(parts):
    """The model hears a space between almost all words. Burmese is written with spaces only between phrases:
    at a small pause, and after a finished sentence. "|" marks where a line may break; it is never drawn."""
    phrases = []
    for i, p in enumerate(parts):
        before = parts[i - 1] if i else None
        if before and p[0] - before[1] < .075 and not (before[2] in FINAL and p[2] not in ENDINGS):
            phrases[-1] += p[2]
        else:
            phrases.append(p[2])
    return " ".join("|".join(units(x)) for x in phrases)


def pieces(wav16, speech, longest=30):
    """Speech grouped into pieces of up to 30 s: with very short clips the model may guess the wrong language."""
    out = []
    for a, b in speech:
        while b - a > longest:                # no pause for 30 s: cut at the quietest moment
            x = np.abs(wav16[int((a + 20) * 16000):int((a + longest) * 16000)])
            x = x[:len(x) // 1600 * 1600].reshape(-1, 1600).mean(1)
            cut = a + 20 + (int(x.argmin()) + .5) / 10
            out.append([a, cut]); a = cut
        if out and b - out[-1][0] <= longest:
            out[-1][1] = b
        else:
            out.append([a, b])
    return out


def transcribe(wav16, speech, hearing=None):
    hearing = hearing or Hearing()
    parts, letters = [], []                   # parts: [start, end, text, heard, certainty]
    todo = pieces(wav16, speech)
    for n, (a, b) in enumerate(todo):
        if len(todo) > 3:
            say(f"Listening: part {n + 1} of {len(todo)}")
        t0 = max(0, a - .3)
        ids, logp = hearing(wav16[int(t0 * 16000):int((b + .3) * 16000)])
        for i, j in spoken_parts(ids[:, 0].tolist()):
            heard, text = spell(ids[i:j], logp[i:j], hearing.letters)
            times, last = [], -1
            for k in range(i, j):
                c = int(ids[k, 0])
                if c != last and c > 4:
                    times.append(round(t0 + k * FRAME, 2)); letters.append([hearing.letters[c], times[-1]])
                last = c
            if text and times:
                parts.append([times[0], round(times[-1] + .1, 2), text, heard, certainty(ids[i:j], logp[i:j])])
    lines = []
    for p in parts:                           # a new line at each pause
        if lines and p[0] - lines[-1][-1][1] < .22 and p[1] - lines[-1][0][0] < 6:
            lines[-1].append(p)
        else:
            lines.append([p])
    segs = []
    for ps in lines:
        s = {"start": ps[0][0], "end": ps[-1][1], "text": caption_text(ps),
             "words": [[p[0], p[1], p[2]] for p in ps],
             "confidence": round(sum(p[4] * len(p[2]) for p in ps) / sum(len(p[2]) for p in ps), 2)}
        if not re.search(f"[{MY}]", s["text"]):
            s["confidence"] = 0.0
        heard = " ".join(p[3] for p in ps)
        if heard != " ".join(p[2] for p in ps):
            s["heard"] = heard
        if any(p[4] < SURE for p in ps):
            s["unsure"] = [p[2] for p in ps if p[4] < SURE]
        segs.append(s)
    return {"language": "my", "segments": segs, "letters": letters}
