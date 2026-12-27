#!/usr/bin/env bash

NAME="hy41-flash-220b-a12b-warpgrid-cglab"
MODEL="cglab-org/Hy4.1-flash-FITQ2-3.05bpw"
MODEL_REVISION="1675547d07c8fe11a415fd1ede8b1b2259fe11d2"
SERVED_MODEL="$NAME"
ENGINE="warpgrid"
# tool-eval-bench 2.5.1 only accepts a fixed set of OpenAI-compatible labels.
BENCH_BACKEND="litellm"
PORT="${LAB_PORT:-8017}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
SOURCE="official/cglab"
UPSTREAM_COMMIT="85b1c4dfdcb60afbbde892a70452f09ef8c8943d"
SOURCE_URL="https://github.com/cglab-public/warpgrid/blob/$UPSTREAM_COMMIT/recipes/hy41-flash/dgx-spark-fitq2.sh"
BASE_IMAGE="nvidia/cuda:13.0.2-runtime-ubuntu24.04@sha256:bbfc230dfd4c3bb2eadacdc22cb7e2ea3453e93bb3ee40e241357eb0bcd5c6a6"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"

build() {
    docker build --platform linux/arm64 -t "$IMAGE" "$DIR"
}

up() {
    local hub_cache="${HF_HUB_CACHE:-${HF_HOME:-$HOME/.cache/huggingface}/hub}"
    local container available_gib
    local -a token_args=()
    if [[ "$(docker image inspect --format '{{index .Config.Labels "io.llm-sandbox.upstream"}}' "$IMAGE" 2>/dev/null)" != "cglab-public/warpgrid@$UPSTREAM_COMMIT" ]]; then
        printf 'image missing or outdated; run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    for container in "$NAME" "$NAME-prepare"; do
        if docker container inspect "$container" >/dev/null 2>&1; then
            printf '%s exists; inspect it or run ./lab down %s first\n' "$container" "$NAME" >&2
            return 1
        fi
    done
    available_gib=$(awk '/^MemAvailable:/ {printf "%d", $2/1048576}' /proc/meminfo)
    if (( available_gib < 100 )); then
        printf 'Only %s GiB available. Free at least 100 GiB before starting Hy4.1 Flash.\n' "$available_gib" >&2
        return 1
    fi

    mkdir -p -- "$hub_cache"
    hub_cache=$(realpath -- "$hub_cache")
    [[ -n "${HF_TOKEN:-}" ]] && token_args+=(--env HF_TOKEN)
    printf 'Preparing pinned Hy4.1 Flash FITQ2 (~90 GB). Existing HF snapshots are reused.\n'
    docker run --rm --name "$NAME-prepare" --label "io.llm-sandbox.owner=$NAME" --cpus 4 --memory 4g --memory-swap 4g \
        --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$hub_cache:/hf/hub" \
        "${token_args[@]}" --entrypoint /opt/hf/bin/python "$IMAGE" -c '
import sys
from pathlib import Path
from huggingface_hub import snapshot_download
root = Path(snapshot_download(sys.argv[1], revision=sys.argv[2], cache_dir="/hf/hub", max_workers=4))
files = ["config.json", "tokenizer.json", "fitq_manifest.json", "model.safetensors.index.json"]
for name in files + [f"fitq2-{i:05d}.safetensors" for i in range(1, 54)]:
    if not (root / name).is_file():
        sys.exit(f"Incomplete Hy4.1 snapshot: missing {name}")
' "$MODEL" "$MODEL_REVISION" || return

    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null
    # Retain the repo's blobs/ directory so the snapshot's relative links resolve.
    docker run -d --name "$NAME" --label "io.llm-sandbox.owner=$NAME" --network "$NETWORK" --gpus all \
        -p "127.0.0.1:$PORT:8000" -v "$hub_cache/models--${MODEL//\//--}:/model:ro" \
        "$IMAGE" --model "/model/snapshots/$MODEL_REVISION" \
        --served-model-name "$SERVED_MODEL" --host 0.0.0.0 --port 8000 \
        --max-slots 4 --max-seq 262144 --max-chunk 2048 --kv-dtype fp8 \
        --draft-k 3 --reserve-answer-tokens 128
}

status() {
    # WarpGrid still lists its model when the worker is unhealthy.
    curl -fsS --max-time 2 "${BASE_URL%/v1}/health" >/dev/null || return
    curl -fsS --max-time 2 "$BASE_URL/models" |
        python3 -c 'import json, sys; sys.exit(not any(m["id"] == sys.argv[1] for m in json.load(sys.stdin)["data"]))' "$SERVED_MODEL"
}

down() {
    local container identity id
    for container in "$NAME-prepare" "$NAME"; do
        identity=$(docker container inspect --format '{{.Id}} {{index .Config.Labels "io.llm-sandbox.owner"}}' "$container" 2>/dev/null) || continue
        if [[ ${identity#* } != "$NAME" ]]; then
            printf 'refusing to remove unowned container %s\n' "$container" >&2
            return 1
        fi
        id=${identity%% *}
        docker stop --time 30 "$id" >/dev/null || return
        # Preparation uses --rm and may already have disappeared.
        if docker container inspect "$id" >/dev/null 2>&1; then
            docker rm "$id" >/dev/null || return
        fi
    done
}
