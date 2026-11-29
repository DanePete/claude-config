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
uv pip install --python "$CACHE/.venv" "rembg[cpu]" opencv-python-headless scipy

swiftc -O "$HERE/vision.swift" -o "$CACHE/vision"

# First run downloads BiRefNet (~1 GB) into ~/.rembg; do it now, not mid-batch.
"$CACHE/.venv/bin/python" -c "from rembg import new_session; new_session('birefnet-general')"
echo "ready: $CACHE/.venv/bin/python $HERE/cutout.py SRC OUT_DIR --white"
