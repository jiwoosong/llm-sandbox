#!/usr/bin/env bash

NAME="deepseek-v41-flash-1214-552b-a16b-janght-lab"
MODEL="dealignai/DeepSeek-V4.1-Flash-1214-UNCENSORED-JANGHT1.4"
MODEL_REVISION="4fc08f7720407f103a6b0bcafb99a0cc97e3b307"
SERVED_MODEL="$NAME"
ENGINE="janght-cuda"
SOURCE="local/janght-cuda"
UPSTREAM_COMMIT="eb3bbf0d921013ac935c928657fd3cb862fa8748"
SOURCE_URL="https://github.com/jjang-ai/janght-cuda/tree/$UPSTREAM_COMMIT"
PORT="${LAB_PORT:-8021}"
BASE_URL="http://127.0.0.1:$PORT/v1"

RUNTIME="$HOME/.local/share/dgx-eval-1214/janght-cuda"
MODEL_DIR="$HOME/models/${MODEL#*/}"
PACK="$HOME/models/janght-packs/1214-janght14-tp1/rank0.ds41j"
STATE_DIR="$HOME/.cache/llm-sandbox/$NAME"
BENCH_BACKEND="litellm"
BENCH_TOKENIZER="$MODEL_DIR/tokenizer.json"

check_runtime() {
    [[ -x "$RUNTIME/janght-spark" && -x "$RUNTIME/bin/dgx-spark/janght-serve" &&
       -x "$RUNTIME/bin/dgx-spark/ds41j_pack" && -f "$RUNTIME/bin/dgx-spark/libds41j.so" &&
       $(git -C "$RUNTIME" rev-parse HEAD) == "$UPSTREAM_COMMIT" ]] &&
        git -C "$RUNTIME" diff --quiet HEAD -- janght-spark engines/ds41j/scripts bin/dgx-spark || {
        printf 'Need unmodified janght-cuda %s in %s. See %s/CONFIG.md\n' "$UPSTREAM_COMMIT" "$RUNTIME" "$DIR" >&2
        return 1
    }
}

build() {
    if [[ ! -e "$RUNTIME" && ! -L "$RUNTIME" ]]; then
        git clone --depth 1 --filter=blob:none --sparse https://github.com/jjang-ai/janght-cuda.git "$RUNTIME" || return
        git -C "$RUNTIME" fetch --depth 1 origin "$UPSTREAM_COMMIT" || return
        git -C "$RUNTIME" checkout --detach "$UPSTREAM_COMMIT" || return
        git -C "$RUNTIME" sparse-checkout set engines/ds41j bin/dgx-spark scripts || return
    fi
    check_runtime || return
    local libs
    libs=$(LD_LIBRARY_PATH="/usr/local/cuda/targets/sbsa-linux/lib:${LD_LIBRARY_PATH:-}" \
        ldd "$RUNTIME/bin/dgx-spark/"{ds41j_pack,janght-serve,libds41j.so}) || return
    if [[ "$libs" == *"not found"* ]]; then
        printf '%s\n' "$libs" >&2
        return 1
    fi
    printf 'Pinned ARM64 runtime ready. Prepare the weights and TP1 pack as described in %s/CONFIG.md\n' "$DIR"
}

janght() (
    # Keep launcher PID, log and restart state separate from other JANGHT sessions.
    umask 077
    unset DS41J_PID_FILE DS41J_LOG_FILE DS41J_STATE_PORT_FILE DS41J_STATE_HOST_FILE DS41J_STATE_ARGS_FILE
    export DS41J_STATE_DIR="$STATE_DIR" DS41J_BUILD_DIR="$RUNTIME/bin/dgx-spark"
    export DS41J_PF_DENSE_NVFP4=0
    "$RUNTIME/janght-spark" "$@"
)

# Serialize the PID check and start/stop across CLI and NVIDIA Sync processes.
# Close fd 8 in the launcher so a detached server never inherits the lock.
lock_lifecycle() {
    umask 077
    mkdir -p -- "$STATE_DIR" || return
    exec 8>"$STATE_DIR/lifecycle.lock" || return
    flock -n 8 || { printf 'Another start or stop is in progress for %s.\n' "$NAME" >&2; return 1; }
}

up() (
    lock_lifecycle || return
    check_runtime || return
    [[ "$PORT" =~ ^[1-9][0-9]{0,4}$ && "$PORT" -le 65535 ]] || { echo 'Invalid LAB_PORT' >&2; return 1; }
    # The upstream start command can stop an existing instance before launching.
    if python3 "$RUNTIME/engines/ds41j/scripts/spark_pid.py" status \
        "$STATE_DIR/janght-serve.pid" 0 "$RUNTIME/bin/dgx-spark/janght-serve" >/dev/null; then
        printf 'Already started. Use ./lab down %s before restarting.\n' "$NAME" >&2
        return 1
    fi
    python3 - "$PACK" "$MODEL_DIR" "$DIR" <<'PY' || return
from pathlib import Path
import hashlib, struct, sys

pack, model, recipe = map(Path, sys.argv[1:])
for name, size in (("tokenizer.json", 6367257),
                   ("engram/model-00047-of-00048.safetensors", 101535150936),
                   ("engram/model-00048-of-00048.safetensors", 101537926640)):
    path = model / name
    if not path.is_file() or path.stat().st_size != size:
        sys.exit(f"Missing or incomplete {path}. See {recipe}/CONFIG.md")
if hashlib.sha256((model / "tokenizer.json").read_bytes()).hexdigest() != (
    "c90dfa01249db1be4245780a052ede752e1361c612ac6d08e2bdada7d599476b"
):
    sys.exit(f"Tokenizer checksum mismatch. See {recipe}/CONFIG.md")
# ds41j_pack.h at UPSTREAM_COMMIT. The packer writes this header last.
if not pack.is_file() or pack.stat().st_size < 144:
    sys.exit(f"Prepare the TP1 pack first. See {recipe}/CONFIG.md")
with pack.open("rb") as stream:
    magic, version, rank, world, draft, vision, length = struct.unpack("<8s3I12x2I32xQ", stream.read(80))
if (magic, version, rank, world, draft, vision, length) != (b"DS41JHT1", 1, 0, 1, 1, 1, pack.stat().st_size):
    sys.exit(f"Invalid TP1 pack or missing DSpark/vision. See {recipe}/CONFIG.md")
PY
    if ! awk '/^MemAvailable:/ { ok = $2 >= 100 * 1024 * 1024 } END { exit !ok }' /proc/meminfo; then
        echo 'Free at least 100 GiB before starting DeepSeek. Stop other large models first.' >&2
        return 1
    fi
    printf 'Server log: %s/janght-serve.log\n' "$STATE_DIR"
    janght start --profile 1x-1.4 --pack "$PACK" --engram-dir "$MODEL_DIR/engram" \
        --tokenizer "$BENCH_TOKENIZER" --model-name "$SERVED_MODEL" --bind "127.0.0.1:$PORT" \
        --max-slots 1 --kv-tokens 65536 --ram-prefix-gib 0 --vision --no-wait 8>&-
)

down() (
    lock_lifecycle || return
    [[ -e "$STATE_DIR/janght-serve.pid" ]] || return 0
    check_runtime || return
    janght stop 8>&-
)
