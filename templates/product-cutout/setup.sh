#!/usr/bin/env bash
# One-time setup for cutout.py. Everything lands in ~/.cache/product-cutout so
# nothing is built inside vendor/ (a dirty vendor copy fails the next Pantheon build).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CACHE="$HOME/.cache/product-cutout"
mkdir -p "$CACHE"

[[ "$(uname)" == Darwin ]] || { echo "macOS only: step 1 is Apple Vision"; exit 1; }
command -v uv >/dev/null || brew install uv

# rembg/onnxruntime lag new Pythons; pin 3.12 rather than whatever brew's python3 is.
[[ -x "$CACHE/.venv/bin/python" ]] || uv venv --python 3.12 "$CACHE/.venv"
uv pip install --python "$CACHE/.venv" "rembg[cpu]" opencv-python-headless scipy \
    torch torchvision transformers timm kornia einops huggingface_hub requests

swiftc -O "$HERE/vision.swift" -o "$CACHE/vision"

# Main model: BiRefNet_HR, loaded with trust_remote_code from a LOCAL copy only.
# Pinned to the revision whose birefnet.py was reviewed (no network, process or
# file calls; eval() only on its own class names; weights are safetensors). A new
# revision means re-reviewing birefnet.py before bumping this.
HR_REV=a7a562f6fd16021180f2f4348f4de003a2d3d1e1
"$CACHE/.venv/bin/python" -c "from huggingface_hub import snapshot_download as s; s('ZhengPeng7/BiRefNet_HR', revision='$HR_REV', local_dir='$CACHE/models/BiRefNet_HR')"
# Second opinion (enclosed holes): the 1024 BiRefNet via rembg, ~1 GB into ~/.rembg.
"$CACHE/.venv/bin/python" -c "from rembg import new_session; new_session('birefnet-general')"
echo "ready: $CACHE/.venv/bin/python $HERE/cutout.py SRC OUT_DIR --white"
