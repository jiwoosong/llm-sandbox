#!/usr/bin/env bash

NAME="mistral5-nano-95b-a7b-basalt-lab"
MODEL_REPO="jesdga/Mistral-5-Nano-Basalt"
MODEL_REVISION="3a5683425369909fd2b9cb48fb8793567c6e156b"
MODEL_FILE="Mistral-5-Nano-Preview-MXFP4.basalt"
MODEL_SHA256="a4112e8130f4ac34979a4e3b41ef93327786e5cb85a8ccc64d8a25a653fcc200"
MODEL="$MODEL_REPO:$MODEL_FILE"
ENGINE="basalt"
BENCH_BACKEND="litellm"
BENCH_TOKENIZER="${LAB_BENCH_TOKENIZER:-mistralai/NemoChonk-Nano-95B-A7B-Preview}"
SERVED_MODEL="$NAME"
SOURCE="local/basalt"
BASALT_VERSION="v0.11.0"
SOURCE_URL="https://github.com/jesdga95/basalt/blob/$BASALT_VERSION/docs/models/mistral5.md"
BASE_IMAGE="nvcr.io/nvidia/cuda:13.0.2-runtime-ubuntu24.04@sha256:bbfc230dfd4c3bb2eadacdc22cb7e2ea3453e93bb3ee40e241357eb0bcd5c6a6"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"
PORT="${LAB_PORT:-8014}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"

build() {
    docker build --platform linux/arm64 --build-arg "BASE_IMAGE=$BASE_IMAGE" \
        --build-arg "BASALT_VERSION=$BASALT_VERSION" --label "io.llm-sandbox.recipe=$NAME" \
        -t "$IMAGE" "$DIR"
}

up() {
    local hub_cache="${HF_HUB_CACHE:-${HF_HOME:-$HOME/.cache/huggingface}/hub}"
    local pack container available_gib user
    if [[ $(docker image inspect --format '{{index .Config.Labels "io.llm-sandbox.basalt"}}' "$IMAGE" 2>/dev/null) != "$BASALT_VERSION" ]]; then
        printf 'missing or outdated image, run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    for container in "$NAME" "$NAME-prepare"; do
        if docker container inspect "$container" >/dev/null 2>&1; then
            printf '%s already exists, check ./lab status %s first\n' "$container" "$NAME" >&2
            return 1
        fi
    done
    available_gib=$(awk '/^MemAvailable:/ {printf "%d", $2/1048576}' /proc/meminfo)
    if (( available_gib < ${MIN_FREE_GIB:-80} )); then
        printf 'only %s GiB available, stop other large workloads first\n' "$available_gib" >&2
        return 1
    fi

    mkdir -p -- "$hub_cache"
    hub_cache=$(realpath -- "$hub_cache")
    user="$(id -u):$(id -g)"
    pack="$hub_cache/models--${MODEL_REPO//\//--}/snapshots/$MODEL_REVISION/$MODEL_FILE"
    if [[ ! -f "$pack" ]]; then
        printf 'Preparing %s (~55.15 GiB) in the Hugging Face cache.\n' "$MODEL_FILE"
        docker run --rm --name "$NAME-prepare" --label "io.llm-sandbox.owner=$NAME" \
            --user "$user" -v "$hub_cache:/hf/hub" -e HF_HUB_CACHE=/hf/hub -e HF_TOKEN \
            --entrypoint /opt/hf/bin/hf "$IMAGE" download "$MODEL_REPO" "$MODEL_FILE" \
            --revision "$MODEL_REVISION" || return
    fi
    pack=$(realpath -e -- "$pack") || return
    printf 'Checking SHA-256 before GPU launch.\n'
    printf '%s  %s\n' "$MODEL_SHA256" "$pack" | sha256sum --check - || return

    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null
    docker run -d --name "$NAME" --label "io.llm-sandbox.owner=$NAME" --network "$NETWORK" \
        --init --gpus all --ulimit memlock=-1 --user "$user" --read-only --tmpfs /tmp \
        -p "127.0.0.1:$PORT:8000" --mount "type=bind,src=$pack,dst=/models/pack.basalt,readonly" \
        "$IMAGE" --model /models/pack.basalt --alias "$SERVED_MODEL" \
        --host 0.0.0.0 --port 8000 --allowed-host "$NAME" --web-host 127.0.0.1 --web-port 8081 \
        --gpu 0 --max-context 131072 --max-running 1 --kv int8 --vision dynamic \
        --vram-reserve-mib 6144 --ram-reserve-mib 4096 --spec 4
}

status() {
    # Basalt lists configured models even during startup and after an unload.
    local response
    response=$(curl -fsS --connect-timeout 1 --max-time 3 "$BASE_URL/models") || return 1
    python3 -c '
import json, sys
rows = json.load(sys.stdin)["data"]
sys.exit(not any(r["id"] == sys.argv[1] and r["status"]["value"] == "loaded" for r in rows))
' "$SERVED_MODEL" <<<"$response"
}

down() {
    local container identity
    for container in "$NAME-prepare" "$NAME"; do
        identity=$(docker container inspect --format '{{.Id}} {{index .Config.Labels "io.llm-sandbox.owner"}}' "$container" 2>/dev/null) || continue
        if [[ ${identity#* } != "$NAME" ]]; then
            printf 'refusing to remove unowned container %s\n' "$container" >&2
            return 1
        fi
        docker rm -f "${identity%% *}" >/dev/null || return
    done
}
