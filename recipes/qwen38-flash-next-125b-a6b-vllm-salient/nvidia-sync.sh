#!/usr/bin/env bash
# Backward-compatible Salient shortcut; the general launcher also offers a menu.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
exec bash "$ROOT/scripts/nvidia-sync.sh" qwen38-flash-next-125b-a6b-vllm-salient
