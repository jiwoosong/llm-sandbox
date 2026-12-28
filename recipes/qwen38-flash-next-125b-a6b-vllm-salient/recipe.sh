#!/usr/bin/env bash

NAME="qwen38-flash-next-125b-a6b-vllm-salient"
MODEL="nvidia/Qwen3.8-Flash-Next-NVFP4"
MODEL_REVISION="fc694b54fb0174e0913e6adf86691ef85a4ead47"
SERVED_MODEL="$NAME"
ENGINE="vllm"
SOURCE="community/salient"
UPSTREAM_COMMIT="7432036e7d549ed266d16832c43ea960f2cb7d55"
SOURCE_URL="https://github.com/salient-data/qwen38-next-dgx-recipe/tree/$UPSTREAM_COMMIT"
UPSTREAM_IMAGE="ghcr.io/salient-data/qwen38-next-dgx@sha256:d55a2740651064f6c8aba20bc9ada104ae9df0a793cc87d0c170d312aa052b4d"
IMAGE="lab/$NAME"
PORT="${LAB_PORT:-8006}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
NETWORK="llm-sandbox"
RUNTIME_CACHE_VOLUME="$NAME-runtime"

build() {
    docker build --platform linux/arm64 -t "$IMAGE" "$DIR"
}

up() {
    local hub_cache model_dir available_gib container label rc
    local -a token_args=() args=()
    if ! label=$(docker image inspect --format '{{index .Config.Labels "io.llm-sandbox.upstream"}}' "$IMAGE" 2>/dev/null); then
        printf 'image missing; run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    if [[ "$label" != "salient-data/qwen38-next-dgx-recipe@$UPSTREAM_COMMIT" ]]; then
        printf 'image is outdated; run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    for container in "$NAME" "$NAME-prepare"; do
        if docker container inspect "$container" >/dev/null 2>&1; then
            printf '%s already exists; inspect its logs or run ./lab down %s first\n' "$container" "$NAME" >&2
            return 1
        fi
    done
    available_gib=$(awk '/^MemAvailable:/ {printf "%d", $2/1048576}' /proc/meminfo)
    if (( available_gib < ${MIN_FREE_GIB:-98} )); then
        printf 'only %s GiB available; stop other large models first (need about %s GiB)\n' "$available_gib" "${MIN_FREE_GIB:-98}" >&2
        return 1
    fi
    hub_cache="${HF_HUB_CACHE:-${HF_HOME:-$HOME/.cache/huggingface}/hub}"
    model_dir="$hub_cache/models--${MODEL//\//--}"
    mkdir -p -- "$model_dir"
    # Resolve a moved cache/model directory before mounting. snapshots and blobs
    # remain together, including when the whole repository lives on another disk.
    model_dir=$(realpath -- "$model_dir")
    if python3 "$DIR/prepare.py" --check "$model_dir" "$MODEL_REVISION"; then
        printf 'Pinned NVIDIA weights found and checked locally.\n'
    else
        rc=$?
        # Only absent files trigger a download. Unsafe links and bad checksums stop startup.
        (( rc == 3 )) || return "$rc"
        [[ -n "${HF_TOKEN:-}" ]] && token_args+=(--env HF_TOKEN)
        printf 'Preparing pinned NVIDIA weights (~135 GB on first up; existing files are reused).\n'
        docker run --rm --name "$NAME-prepare" --cpus 4 --memory 4g --memory-swap 4g \
            -v "$model_dir:/hf/hub/models--${MODEL//\//--}" \
            -v "$DIR:/opt/lab:ro" \
            -e HF_HUB_CACHE=/hf/hub "${token_args[@]}" --entrypoint python3 "$IMAGE" \
            /opt/lab/prepare.py "$MODEL" "$MODEL_REVISION" || return
    fi

    mapfile -t args < <(sed '/^[[:space:]]*#/d; /^[[:space:]]*$/d' "$DIR/serve.args")
    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null
    docker run -d --name "$NAME" --network "$NETWORK" --gpus all --ipc=host --shm-size 32g \
        --ulimit memlock=-1:-1 --memory 112g --memory-swap 112g \
        -p "127.0.0.1:$PORT:8000" \
        -v "$model_dir:/hfrepo:ro" -v "$RUNTIME_CACHE_VOLUME:/root/.cache" \
        --env-file "$DIR/serve.env" \
        "$IMAGE" "/hfrepo/snapshots/$MODEL_REVISION" \
        --served-model-name "$SERVED_MODEL" --host 0.0.0.0 --port 8000 "${args[@]}"
}

down() {
    local container
    for container in "$NAME-prepare" "$NAME"; do
        if docker container inspect "$container" >/dev/null 2>&1; then
            docker stop --time 30 "$container" >/dev/null || return
            if docker container inspect "$container" >/dev/null 2>&1; then
                docker rm "$container" >/dev/null || return
            fi
        fi
    done
    printf '%s stopped; model and runtime caches retained\n' "$NAME"
}
