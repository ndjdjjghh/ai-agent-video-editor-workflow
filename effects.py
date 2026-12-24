"""Person cut-out (for words behind the head) and soft sound effects made from scratch."""
import wave

import numpy as np

from support import CACHE, download

SR = 48000
RVM = "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx"
RVM_FILE = CACHE / "rvm" / "rvm_mobilenetv3_fp32.onnx"
RVM_SHA = "88d4531297118f595bf2fd60f6f566aec2e559393802d1f436c380f0cbbd2828"
RVM_SIZE = 14975696


class Matte:
    """Robust Video Matting: remembers earlier frames, so edges do not flicker."""

    def __init__(self):
        import onnxruntime as ort
        f = download(RVM, RVM_FILE, RVM_SHA, RVM_SIZE, "the person cut-out model")
        self.net = ort.InferenceSession(str(f), providers=["CPUExecutionProvider"])
        self.reset()

    def reset(self):
        self.r = [np.zeros((1, 1, 1, 1), np.float32)] * 4

    def __call__(self, bgr):
        x = bgr[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
        out = self.net.run(None, {"src": x, **{f"r{i + 1}i": r for i, r in enumerate(self.r)},
                                  "downsample_ratio": np.array([.35], np.float32)})
        self.r = out[2:]
        return self.clean(out[1][0, 0])

    @staticmethod
    def clean(a):
        """Drop scraps of background beside the person: keep the solid body plus a hair-width band."""
        import cv2
        h, w = a.shape; k = w / 1080 / 4
        e = lambda px: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(3, int(px * k)) | 1,) * 2)
        core = cv2.resize((a > .85).astype(np.uint8), (w // 4, h // 4), interpolation=cv2.INTER_AREA)
        core = cv2.morphologyEx(core, cv2.MORPH_OPEN, e(70))
        n, lab, st, _ = cv2.connectedComponentsWithStats(core)
        if n < 2:
            return a
        body = (lab == 1 + st[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)
        wide, tight = cv2.dilate(body, e(64)), cv2.dilate(body, e(16))
        y = st[1 + st[1:, cv2.CC_STAT_AREA].argmax(), cv2.CC_STAT_TOP] + int(.17 * h / 4)
        wide[y:] = tight[y:]                  # loose hair is at the top; ears and shoulders are firm
        band = cv2.GaussianBlur(wide.astype(np.float32), (0, 0), 7 * k + .5)
        band = np.clip(cv2.resize(band, (w, h)) * 2 - .6, 0, 1)
        return np.clip((a - .06) / .9, 0, 1) * band


def _noise(n, lo, hi, seed):
    """Noise limited to a frequency band; everything here stays soft, below about 2.5 kHz."""
    f = np.fft.rfft(np.random.default_rng(seed).standard_normal(n)); fr = np.fft.rfftfreq(n, 1 / SR)
    f *= np.exp(-((np.log(fr + 1) - np.log((lo * hi) ** .5)) / np.log(hi / lo) * 2) ** 2)
    x = np.fft.irfft(f, n); return x / np.abs(x).max()


def sound(kind, seed=0):
    """Returns (samples, moment of the hit in seconds)."""
    if kind == "whoosh":
        t = np.arange(int(.5 * SR)) / SR; p = t / .5
        mix = p[:] ** 1.2
        x = (_noise(len(t), 150, 700, seed) * (1 - mix) + _noise(len(t), 400, 1900, seed + 9) * mix)
        return x * np.sin(np.pi * p ** .8) ** 2 * .6, .22
    if kind == "pop":
        t = np.arange(int(.16 * SR)) / SR
        f = (330 + 60 * (seed % 3)) * (1 + 1.1 * np.exp(-t * 45))
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 32) * np.minimum(1, t / .003), .005
    if kind == "tick":
        t = np.arange(int(.12 * SR)) / SR
        return (np.sin(2 * np.pi * 880 * t) + .5 * np.sin(2 * np.pi * 1320 * t)) * np.exp(-t * 45) * np.minimum(1, t / .003) * .5, .005
    t = np.arange(int(.5 * SR)) / SR                                       # thump
    f = 48 + 70 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) * np.minimum(1, t / .004), .01


def add_sfx(audio, cues, dur, out, volume=1.0):
    """cues: (time, kind, gain). Effects sit well under the voice."""
    n = int(dur * SR)
    if audio:
        with wave.open(str(audio)) as w:
            v = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, w.getnchannels()).astype(np.float32) / 32768
        v = np.pad(v if v.shape[1] == 2 else np.repeat(v[:, :1], 2, 1), ((0, max(0, n - len(v))), (0, 0)))[:n]
    else:
        v = np.zeros((n, 2), np.float32)
    fx, last = np.zeros(n), -1
    for i, (t, kind, g) in enumerate(sorted(cues)):
        if t - last < .12:
            continue
        last = t
        x, hit = sound(kind, i); s = round((t - hit) * SR)
        if s < 0:
            x = x[-s:]; s = 0
        x = x[:max(0, n - s)].copy()
        if len(x):
            k = min(len(x), 280); x[:k] *= np.linspace(0, 1, k); fx[s:s + len(x)] += x * g
    act = lambda a: float(np.sqrt(np.mean(a[np.abs(a) > .01] ** 2))) if (np.abs(a) > .01).any() else 0
    voice, e = act(v), act(fx)
    if e:
        fx *= (voice * .055 if voice else .03) / e * volume
    mix = v + fx[:, None]
    over = np.abs(mix) > .8                     # soft limit instead of clipping
    mix[over] = np.sign(mix[over]) * (.8 + .06 * np.tanh((np.abs(mix[over]) - .8) / .06))
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    return out
