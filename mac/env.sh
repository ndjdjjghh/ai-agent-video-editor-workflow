# Used by Setup.command and site.sh. Everything lives in one folder, and only the tools in it are used.
BASE="$HOME/VideoEditorWebsite"
ENV="$BASE/tools/env"
unset PYTHONPATH PYTHONHOME NODE_OPTIONS NODE_PATH VIRTUAL_ENV
export PATH="$BASE/bin:$ENV/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export LANG=en_US.UTF-8 PYTHONNOUSERSITE=1 PYTHONUTF8=1
export EDITOR_TOOLS=1 EDITOR_VENV=1 EDITOR_DATA="$BASE/data" EDITOR_CACHE="$BASE/models"
# The speech engine (onnxruntime) and the model library would otherwise send usage reports to their makers
export ORT_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1
export XDG_CACHE_HOME="$BASE/models" HF_HOME="$BASE/models/huggingface" PLAYWRIGHT_BROWSERS_PATH="$BASE/browsers"
