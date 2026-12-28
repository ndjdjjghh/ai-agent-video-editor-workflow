# Used by Setup.command and site.sh. Everything lives in one folder, and only the tools in it are used.
BASE="$HOME/VideoEditorWebsite"
ENV="$BASE/tools/env"
export PATH="$BASE/bin:$ENV/bin:/usr/bin:/bin:/usr/sbin:/sbin"
# Personal settings for pip, npm, conda, Python or Node.js could make them write to another folder, so they are left out here
unset BASH_ENV
for _v in $(compgen -e | grep -iE '^(pip_|npm_|conda|mamba_|python|node_|playwright_|virtual_env)' | grep -vxE 'PIP_CERT|NODE_EXTRA_CA_CERTS'); do unset "$_v"; done
export LANG=en_US.UTF-8 PYTHONNOUSERSITE=1 PYTHONUTF8=1
export EDITOR_TOOLS=1 EDITOR_VENV=1 EDITOR_DATA="$BASE/data" EDITOR_CACHE="$BASE/models"
# The speech engine (onnxruntime) and the model library would otherwise send usage reports to their makers
export ORT_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1
export XDG_CACHE_HOME="$BASE/models" HF_HOME="$BASE/models/huggingface" PLAYWRIGHT_BROWSERS_PATH="$BASE/browsers"
