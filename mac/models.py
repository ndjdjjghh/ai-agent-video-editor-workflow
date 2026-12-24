"""Download the AI models during setup, so that the first video does not have to wait for them."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from support import EditorError, download, memory_gb, sha256      # noqa: E402

try:
    from burmese import MODELS, get_model, model_dir
    from effects import RVM, RVM_FILE, RVM_SHA, RVM_SIZE
    kind = "large" if not memory_gb() or memory_gb() >= 7 else "small"            # the same choice as burmese.Hearing
    for f, sha in ((model_dir(kind) / "model.int8.onnx", MODELS[kind]["model_sha"]), (RVM_FILE, RVM_SHA)):
        if f.exists() and sha256(f) != sha:
            print(f"{f.name} is damaged; fetching it again"); f.unlink()
    get_model(kind)
    download(RVM, RVM_FILE, RVM_SHA, RVM_SIZE, "the person cut-out model")
    print("AI models: ready")
except EditorError as e:
    sys.exit(f"✗ {e}")
