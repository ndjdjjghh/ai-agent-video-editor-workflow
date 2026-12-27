"""The Burmese speech model is used only when it is exactly the known one. Tiny pretend models, no internet."""
import contextlib, hashlib, io, re, sys, tarfile, tempfile, types, unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import burmese, support                                                                 # noqa: E402

sha = lambda b: hashlib.sha256(b).hexdigest()
TOKENS = b"a 0\n"


class ModelIntegrity(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.dir, self.packs, self.calls, self.online = Path(t.name), {}, [], True
        real = support.subprocess.run

        def curl(a, **k):
            if a[0] != "curl":
                return real(a, **k)
            self.calls.append(a[-1])
            if self.online:
                Path(a[a.index("-o") + 1]).write_bytes(self.packs[a[-1].split("/")[-1].split(".")[0]])
            return types.SimpleNamespace(returncode=0 if self.online else 6, stderr="")
        ort = types.SimpleNamespace(SessionOptions=types.SimpleNamespace, InferenceSession=lambda p, *a, **k: Path(p).read_bytes())
        out = contextlib.redirect_stdout(io.StringIO()); out.__enter__(); self.addCleanup(out.__exit__, None, None, None)
        for p in (patch.dict(burmese.MODELS, {k: self.make(k) for k in ("large", "small")}), patch.object(burmese, "CACHE", self.dir),
                  patch.object(support.subprocess, "run", curl), patch.object(support, "need_space"), patch.object(support, "log"), patch.object(burmese, "log"),
                  patch.object(support.time, "sleep"), patch.object(burmese, "memory_gb", lambda: 16), patch.dict(sys.modules, onnxruntime=ort)):
            p.start(); self.addCleanup(p.stop)

    def make(self, kind, tokens=TOKENS):
        model, b = b"GOOD" + kind.encode(), io.BytesIO()
        with tarfile.open(fileobj=b, mode="w:bz2") as t:
            for n, x in (("model.int8.onnx", model), ("tokens.txt", tokens)):
                i = tarfile.TarInfo(f"{kind}/{n}"); i.size = len(x); t.addfile(i, io.BytesIO(x))
        self.packs[kind] = b.getvalue()
        return {"name": kind, "size": len(b.getvalue()), "sha": sha(b.getvalue()), "model_size": len(model), "model_sha": sha(model), "tokens_sha": sha(TOKENS)}

    def test_real_fingerprints_are_complete(self):
        text = Path(burmese.__file__).read_text(encoding="utf-8")
        for key in ("sha", "model_sha", "tokens_sha"):
            self.assertEqual(len(re.findall(f'"{key}": "[0-9a-f]{{64}}"', text)), 2, key)

    def test_changed_files_are_noticed_and_replaced(self):
        d = burmese.get_model("large"); self.assertEqual(len(self.calls), 1)
        burmese.get_model("large"); self.assertEqual(len(self.calls), 1)          # a good one is not fetched again
        for name, bad in (("model.int8.onnx", b"EVILlarge"), ("tokens.txt", b"b 0\n"), ("tokens.txt", b"")):
            good = (d / name).read_bytes(); (d / name).write_bytes(bad)
            self.assertFalse(burmese.model_verified("large"), (name, bad))
            burmese.get_model("large"); self.assertEqual((d / name).read_bytes(), good)
        (d / "tokens.txt").unlink(); self.assertFalse(burmese.model_verified("large"))

    def test_a_note_beside_the_model_cannot_make_it_trusted(self):
        d = burmese.get_model("large"); (d / "tokens.txt").write_bytes(b"b 0\n"); (d / "tokens.sha256").write_text(sha(b"b 0\n"))
        self.assertFalse(burmese.model_verified("large"))

    def test_damaged_pack_left_by_an_interruption(self):
        d = burmese.model_dir("large"); d.parent.mkdir(parents=True)
        (d.parent / "large.tar.bz2").write_bytes(self.packs["large"][:40])
        burmese.get_model("large"); self.assertTrue(burmese.model_verified("large")); self.assertEqual([x.name for x in d.parent.iterdir()], ["large"])

    def test_wrong_contents_are_never_put_in_place(self):
        burmese.MODELS["large"] = self.make("large", b"other 0\n")
        with self.assertRaises(support.EditorError): burmese.get_model("large")
        self.assertFalse(burmese.model_dir("large").exists())

    def test_without_internet_nothing_is_deleted_and_no_changed_model_is_used(self):
        small = burmese.get_model("small"); large = burmese.get_model("large"); (large / "tokens.txt").write_bytes(b""); self.online = False
        self.assertEqual(burmese.Hearing().net, b"GOODsmall")                     # the smaller one, because it is good
        self.assertTrue((large / "model.int8.onnx").exists())
        (small / "model.int8.onnx").write_bytes(b"EVILsmall")
        with self.assertRaises(support.EditorError): burmese.Hearing()


if __name__ == "__main__":
    unittest.main()
